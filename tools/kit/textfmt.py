"""Text containers of the game: read the strings with the SAME keys as the extraction (leitores.py) and write
them back with new text.

Every format has two functions:
    strings(data)                  -> {key: text}
    rebuild(data, changes, **kw)   -> (new_bytes, report)     changes = {key: new_text}
rebuild(data, {}) returns the original bytes exactly (re-serialized, not short-circuited: tested on every file).

Strategy per format (CONFIRMED = the format itself carries a complete index of its strings):
    MSG    full repack of TEXT and NAME; TCRC, NPCT +0/+24/+28 rewritten.             CONFIRMED index
    SET    full repack; offset table rewritten.                                       CONFIRMED index
    NAME_NPC/NAME_TOWN.ARR  full repack; hashes kept, character offsets rewritten.    CONFIRMED index
    STAFF_LIST.ARR  full repack; u16 absolute byte offsets rewritten (file < 64 KiB).  CONFIRMED index
    NAM    the pool has NO index of its own (other files point into it). A string that fits its old slot is
           written in place (NUL padding); a longer one is APPENDED at the end of the pool and the caller must
           update every known reference (kit.namrefs). Strings with no known reference must fit their slot.
    NUT    Squirrel literal replaced (u32 length prefix); Shift-JIS; NAME-key literals refused.
    executables / banner: in place only (fixed slots), see kit.exe and kit.banner.
"""
from __future__ import annotations

import re
import struct
import zlib

UTF16 = 'utf-16le'


class FormatError(ValueError):
    pass


def _need(c, msg):
    if not c:
        raise FormatError(msg)


def _enc16(t: str) -> bytes:
    b = t.encode(UTF16)
    _need('\0' not in t, 'NUL inside a string')
    return b


def _split_pool(b: bytes) -> list[str]:
    """Every NUL-terminated UTF-16 string of a pool, empties included, in order."""
    _need(len(b) % 2 == 0, 'odd UTF-16 pool')
    out, i = [], 0
    while i < len(b):
        j = i
        while j + 2 <= len(b) and b[j:j + 2] != b'\0\0':
            j += 2
        _need(j + 2 <= len(b), f'unterminated string at 0x{i:X}')
        out.append(b[i:j].decode(UTF16))
        i = j + 2
    return out


def _starts(items: list[str]) -> list[int]:
    o, out = 0, []
    for t in items:
        out.append(o)
        o += 2 * len(t) + 2
    return out


# ------------------------------------------------------------------ MSG
def _msg_sections(b: bytes):
    s, order, i = {}, [], 0
    while i < len(b):
        _need(i + 8 <= len(b), 'truncated MSG section')
        tag, size = struct.unpack_from('<4sI', b, i)
        _need(tag not in s and i + 8 + size <= len(b), 'repeated/truncated MSG section')
        s[tag] = b[i + 8:i + 8 + size]
        order.append(tag)
        i += 8 + size
    _need(tuple(order) in ((b'TCRC', b'TEXT'), (b'TCRC', b'TEXT', b'NPCT', b'NAME')), f'unknown MSG layout {order}')
    return s, order


def _msg_model(b: bytes):
    s, order = _msg_sections(b)
    tcrc = list(struct.iter_unpack('<II', s[b'TCRC']))
    text = s[b'TEXT']
    offs = sorted({o for _, o in tcrc})
    _need(not text or (offs and offs[0] == 0), 'TEXT prefix without key')
    groups = []                       # [(offset, [strings incl. empties])]
    for k, o in enumerate(offs):
        lim = offs[k + 1] if k + 1 < len(offs) else len(text)
        groups.append((o, _split_pool(text[o:lim])))
    first_key = {}
    for key, o in tcrc:
        first_key.setdefault(o, f'{key:08X}')
    keys = {}                          # key -> (group index, item index) or ('NAME', item index)
    for gi, (o, items) in enumerate(groups):
        page = 0
        for ii, t in enumerate(items):
            if t:
                keys[f'{first_key[o]}:p{page}'] = (gi, ii)
                page += 1
    names = []
    if b'NAME' in s:
        names = _split_pool(s[b'NAME'])
        for ii, (o, t) in enumerate(zip(_starts(names), names)):
            if t:
                keys[f'NAME@{o}'] = ('NAME', ii)
    return s, order, tcrc, groups, names, keys


def msg_strings(b: bytes) -> dict[str, str]:
    _, _, _, groups, names, keys = _msg_model(b)
    return {k: (names[i] if g == 'NAME' else groups[g][1][i]) for k, (g, i) in keys.items()}


def msg_rebuild(b: bytes, changes: dict[str, str]):
    """NAME keys ('NAME@<byte offset>') refer to the ORIGINAL file: after a rebuild the offsets change."""
    s, order, tcrc, groups, names, keys = _msg_model(b)
    _need(not set(changes) - set(keys), f'unknown MSG keys {sorted(set(changes) - set(keys))[:5]}')
    groups = [(o, list(items)) for o, items in groups]
    names = list(names)
    for k, t in changes.items():
        _need(t != '', f'{k}: empty translation would remove a page')
        _enc16(t)
        g, i = keys[k]
        if g == 'NAME':
            names[i] = t
        else:
            groups[g][1][i] = t
    # TEXT
    text = bytearray()
    new_group = {}
    for o, items in groups:
        new_group[o] = len(text)
        for t in items:
            text += t.encode(UTF16) + b'\0\0'
    tcrc_b = b''.join(struct.pack('<II', key, new_group[o]) for key, o in tcrc)
    out = {b'TCRC': tcrc_b, b'TEXT': bytes(text)}
    if b'NAME' in s:
        old_starts = _starts(_split_pool(s[b'NAME']))
        new_starts = _starts(names)
        name_map = dict(zip(old_starts, new_starts))
        name_b = b''.join(t.encode(UTF16) + b'\0\0' for t in names)
        npct = bytearray(s[b'NPCT'])
        _need(len(npct) % 32 == 0, 'NPCT size')
        for p in range(0, len(npct), 32):
            n0, _, = struct.unpack_from('<II', npct, p)
            t24, n28 = struct.unpack_from('<II', npct, p + 24)
            _need(n0 in name_map, f'NPCT record {p // 32}: NAME offset is not a string start')
            _need(t24 == 0 or t24 in new_group, f'NPCT record {p // 32}: TEXT offset is not a group start')
            struct.pack_into('<I', npct, p, name_map[n0])
            # +28 is a NAME offset in 4,718 of the 4,723 records of the game (it equals +0 or is 0); the other 5
            # (one debug map) hold 1, which is not a string start: left untouched.
            if n28 in name_map:
                struct.pack_into('<I', npct, p + 28, name_map[n28])
            if t24:
                struct.pack_into('<I', npct, p + 24, new_group[t24])
        out[b'NPCT'] = bytes(npct)
        out[b'NAME'] = name_b
    res = b''.join(tag + struct.pack('<I', len(out[tag])) + out[tag] for tag in order)
    # structural readback (NAME keys are byte offsets, so they move: compare by position)
    _, _, tcrc2, groups2, names2, _ = _msg_model(res)
    _need([items for _, items in groups2] == [items for _, items in groups], 'MSG readback mismatch (TEXT)')
    _need(names2 == names, 'MSG readback mismatch (NAME)')
    gi_old = {o: i for i, (o, _) in enumerate(_msg_model(b)[3])}
    gi_new = {o: i for i, (o, _) in enumerate(groups2)}
    _need([(k, gi_new[o]) for k, o in tcrc2] == [(k, gi_old[o]) for k, o in tcrc], 'MSG readback mismatch (TCRC)')
    return res, dict(strategy='repack', grew=len(res) - len(b))


# ------------------------------------------------------------------ NAM (pool without index)
def nam_is_text(b: bytes) -> bool:
    return not (b[:1] == b'\x00' and b[1:2].isalpha())          # MAP_INFOA.NAM: ASCII ids


def nam_strings(b: bytes) -> dict[str, str]:
    items = _split_pool(b)
    return {f'c{o // 2}': t for o, t in zip(_starts(items), items) if t}


def nam_rebuild(b: bytes, changes: dict[str, str], referenced: set[int] | None = None, max_start: int = 0xFFFF, allow_repack=True):
    """referenced = byte offsets of the strings that have known reference fields (they may be moved).
    Returns (bytes, report); report['moved'] = {old byte offset: new byte offset} for the caller to apply to
    every known reference field.

    1. 'in place / append' (preferred, smallest change): a string that fits its slot stays where it is; a longer
       one is appended at the end and the old slot is left untouched (an unknown reference still finds text).
    2. 'repack' (only when 1 would push a string start past max_start AND every non-empty string of the pool has
       a known reference): the whole pool is rewritten without gaps and every string may move."""
    items = _split_pool(b)
    starts = _starts(items)
    by_key = {f'c{o // 2}': (o, t) for o, t in zip(starts, items) if t}
    _need(not set(changes) - set(by_key), f'unknown NAM keys {sorted(set(changes) - set(by_key))[:5]}')
    for k, t in changes.items():
        _need(t != '', f'{k}: empty translation')
        _enc16(t)
    try:
        res, rep = _nam_append(b, by_key, changes, referenced, max_start)
    except FormatError as e:
        full = allow_repack and referenced is not None and all(o in referenced for o, _ in by_key.values())
        if 'range of its offsets' not in str(e) or not full:
            raise
        res, rep = _nam_repack(items, starts, by_key, changes, max_start)
    # readback: every string where the report says it is
    for k, (o, t) in by_key.items():
        at = rep['moved'].get(o, o)
        want = changes.get(k, t)
        j = at
        while res[j:j + 2] != b'\0\0':
            j += 2
        got = res[at:j].decode(UTF16)
        _need(got == want or (k in changes and space_padded(got, want)), f'NAM readback {k}')
    return res, rep


def space_padded(got: str, want: str) -> bool:
    """True when 'got' is 'want' followed only by padding spaces (in-place strings without known references)."""
    return got.startswith(want) and not got[len(want):].strip(' ')


def _nam_append(b, by_key, changes, referenced, max_start):
    out = bytearray(b)
    moved, inplace = {}, 0
    for k, t in sorted(changes.items(), key=lambda kv: by_key[kv[0]][0]):
        o, old = by_key[k]
        nb = t.encode(UTF16)
        known = referenced is not None and o in referenced
        if len(nb) <= len(old) * 2:
            # Shorter: NUL padding when the string is reached by offset. Otherwise pad with spaces, so that a
            # reader that counts strings (n-th NUL) still finds the same number of strings.
            pad = b'\0' if known else ' '.encode(UTF16)
            body = nb + pad * ((len(old) * 2 - len(nb)) // len(pad))
            out[o:o + len(body)] = body
            inplace += 1
        else:
            _need(known, f'{k}: {len(t)} chars do not fit the {len(old)}-char slot and this string has no known '
                         f'reference table, so it cannot be moved')
            _need(len(out) <= max_start, f'{k}: pool would exceed the {max_start + 1}-byte range of its offsets')
            moved[o] = len(out)
            out += nb + b'\0\0'
    return bytes(out), dict(strategy='in place / append', in_place=inplace, moved=moved)


def _nam_repack(items, starts, by_key, changes, max_start):
    new_items = list(items)
    idx = {o: i for i, o in enumerate(starts)}
    for k, t in changes.items():
        new_items[idx[by_key[k][0]]] = t
    new_starts = _starts(new_items)
    _need(max(new_starts) <= max_start, f'pool would exceed the {max_start + 1}-byte range of its offsets even '
                                         f'when repacked: shorten the translations of this file')
    moved = {o: n for o, n in zip(starts, new_starts) if o != n}
    res = b''.join(t.encode(UTF16) + b'\0\0' for t in new_items)
    return res, dict(strategy='repack (every string may move)', in_place=0, moved=moved)


# ------------------------------------------------------------------ SET (SETU)
def _setu(b: bytes):
    _need(b[:4] == b'SETU', 'no SETU signature')
    n = struct.unpack_from('<I', b, 4)[0]
    _need(8 + 4 * n <= len(b), 'truncated SETU table')
    offs = list(struct.unpack_from(f'<{n}I', b, 8))
    return n, offs


def setu_strings(b: bytes) -> dict[str, str]:
    n, offs = _setu(b)
    out, seen = {}, set()
    for i, o in enumerate(offs):
        if not o or o in seen:
            continue
        j = o
        while b[j:j + 2] != b'\0\0':
            j += 2
        t = b[o:j].decode(UTF16)
        if t:
            seen.add(o)
            out[str(i)] = t
    return out


def setu_rebuild(b: bytes, changes: dict[str, str]):
    n, offs = _setu(b)
    cur = setu_strings(b)
    _need(not set(changes) - set(cur), 'unknown SET keys')
    body_start = 8 + 4 * n
    # strings from the end of the table to the end of the last string; after it the converter left an ASCII
    # comment ('/* HasWrite :True ... */'), kept byte for byte
    end = body_start
    for o in offs:
        if o:
            j = o
            while b[j:j + 2] != b'\0\0':
                j += 2
            end = max(end, j + 2)
    items = _split_pool(b[body_start:end])
    trailer = b[end:]
    starts = [body_start + o for o in _starts(items)]
    _need(all(o == 0 or o in starts for o in offs), 'SET offset not at a string start')
    new_items = list(items)
    for k, t in changes.items():
        _need(t != '', f'{k}: empty translation')
        _enc16(t)
        o = offs[int(k)]
        new_items[starts.index(o)] = t
    new_starts = [body_start + o for o in _starts(new_items)]
    m = dict(zip(starts, new_starts))
    res = b[:8] + struct.pack(f'<{n}I', *[m[o] if o else 0 for o in offs]) + \
        b''.join(t.encode(UTF16) + b'\0\0' for t in new_items) + trailer
    want = dict(cur)
    want.update(changes)
    _need(setu_strings(res) == want, 'SET readback mismatch')
    return res, dict(strategy='repack')


# ------------------------------------------------------------------ NAME_NPC / NAME_TOWN .ARR
def arrn_strings(b: bytes) -> dict[str, str]:
    n = struct.unpack_from('<I', b)[0]
    pool = 4 + 8 * n
    items = _split_pool(b[pool:])
    at = dict(zip(_starts(items), items))
    out = {}
    for i in range(n):
        h, c = struct.unpack_from('<II', b, 4 + 8 * i)
        _need(c * 2 in at, f'record {i}: not a string start')
        out[f'{h:08X}'] = at[c * 2]
    return out


def arrn_rebuild(b: bytes, changes: dict[str, str]):
    n = struct.unpack_from('<I', b)[0]
    pool = 4 + 8 * n
    items = _split_pool(b[pool:])
    starts = _starts(items)
    recs = [struct.unpack_from('<II', b, 4 + 8 * i) for i in range(n)]
    cur = arrn_strings(b)
    _need(not set(changes) - set(cur), 'unknown NAME_*.ARR keys')
    users = {}
    for h, c in recs:
        users.setdefault(c * 2, []).append(f'{h:08X}')
    new_items = list(items)
    for k, t in changes.items():
        _need(t != '', f'{k}: empty translation')
        _enc16(t)
        c = dict((f'{h:08X}', c) for h, c in recs)[k]
        others = [u for u in users[c * 2] if u != k and changes.get(u, t) != t]
        _need(not others, f'{k}: shares its string with {others} but gets a different translation')
        new_items[starts.index(c * 2)] = t
    m = dict(zip(starts, _starts(new_items)))
    res = b[:4] + b''.join(struct.pack('<II', h, m[c * 2] // 2) for h, c in recs) + \
        b''.join(t.encode(UTF16) + b'\0\0' for t in new_items)
    want = dict(cur)
    want.update(changes)
    _need(arrn_strings(res) == want, 'NAME_*.ARR readback mismatch')
    return res, dict(strategy='repack (hash keys kept)')


# ------------------------------------------------------------------ STAFF_LIST.ARR (credits)
def _staff(b: bytes):
    n = struct.unpack_from('<H', b)[0]
    pool = 2 + 14 * n
    recs = [list(struct.unpack_from('<7H', b, 2 + 14 * r)) for r in range(n)]
    return n, pool, recs


def staff_strings(b: bytes) -> dict[str, str]:
    n, pool, recs = _staff(b)
    items = _split_pool(b[pool:])
    at = {pool + o: t for o, t in zip(_starts(items), items)}
    out = {}
    for r, (tipo, *campos) in enumerate(recs):
        seen = {}
        for c, o in enumerate(campos):
            _need(o in at, f'credits record {r} field {c}: not a string start')
            seen.setdefault(o, c)
        for o, c in seen.items():
            if at[o]:
                out[f'{r}.{c}'] = at[o]
    return out


def staff_rebuild(b: bytes, changes: dict[str, str]):
    n, pool, recs = _staff(b)
    items = _split_pool(b[pool:])
    starts = [pool + o for o in _starts(items)]
    cur = staff_strings(b)
    _need(not set(changes) - set(cur), 'unknown credits keys')
    new_items = list(items)
    for k, t in changes.items():
        _enc16(t)
        r, c = map(int, k.split('.'))
        o = recs[r][1 + c]
        new_items[starts.index(o)] = t
    new_starts = [pool + o for o in _starts(new_items)]
    _need(new_starts[-1] < 0x10000, 'credits pool exceeds 64 KiB (u16 offsets)')
    m = dict(zip(starts, new_starts))
    res = b[:2] + b''.join(struct.pack('<7H', r[0], *[m[o] for o in r[1:]]) for r in recs) + \
        b''.join(t.encode(UTF16) + b'\0\0' for t in new_items)
    # a string shared by several fields changes for all of them: report it
    want = staff_strings(res)
    for k, t in changes.items():
        _need(want[k] == t, f'credits readback {k}')
    return res, dict(strategy='repack')


# ------------------------------------------------------------------ NUT (Squirrel 3 bytecode)
OT_STRING = b'\x10\x00\x00\x08'


def _nut_literals(b: bytes):
    """[(literal index, offset of the u32 length, raw bytes)] for every string literal."""
    _need(b[:6] == b'\xfa\xfaRIQS', 'not compiled Squirrel')
    out, i, n = [], b.find(OT_STRING), 0
    while i >= 0:
        if i + 8 <= len(b):
            size = struct.unpack_from('<I', b, i + 4)[0]
            if size < 0x10000 and i + 8 + size <= len(b):
                out.append((n, i + 4, b[i + 8:i + 8 + size]))
                n += 1
        i = b.find(OT_STRING, i + 4)
    return out


def nut_strings(b: bytes) -> dict[str, str]:
    return {f'L{n}': raw.decode('cp932') for n, _, raw in _nut_literals(b) if any(c >= 0x80 for c in raw)}


def nut_rebuild(b: bytes, changes: dict[str, str], protected_crc: set[int] = frozenset()):
    """protected_crc: CRC32 values of literals that are lookup keys (NAME_NPC/NAME_TOWN hashes): refused."""
    lits = {f'L{n}': (p, raw) for n, p, raw in _nut_literals(b)}
    _need(not set(changes) - set(lits), 'unknown NUT keys')
    edits = []
    for k, t in changes.items():
        p, raw = lits[k]
        _need(zlib.crc32(raw) not in protected_crc,
              f'{k}: this literal is a lookup key (its CRC32 is a NAME_NPC/NAME_TOWN hash); translating it breaks the lookup')
        try:
            nb = t.encode('cp932')
        except UnicodeEncodeError as e:
            raise FormatError(f'{k}: character {t[e.start]!r} cannot be written in Shift-JIS (script literals)')
        _need(b'\0' not in nb, f'{k}: NUL in literal')
        edits.append((p, p + 4 + len(raw), struct.pack('<I', len(nb)) + nb))
    edits.sort()
    out, cur = bytearray(), 0
    for a, z, r in edits:
        out += b[cur:a] + r
        cur = z
    out += b[cur:]
    res = bytes(out)
    after = {f'L{n}': raw for n, _, raw in _nut_literals(res)}
    _need(len(after) == len(lits), 'NUT literal count changed')
    for k, (_, raw) in lits.items():
        want = changes[k].encode('cp932') if k in changes else raw
        _need(after[k] == want, f'NUT readback mismatch {k}')
    return res, dict(strategy='literal replace', grew=len(res) - len(b))


# ------------------------------------------------------------------ banner
BANNER_LANGS = ['japones', 'ingles', 'frances', 'alemao', 'italiano', 'espanhol', 'chines', 'coreano']


def _crc16(data, crc=0xFFFF):
    for x in data:
        crc ^= x
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc


BANNER_CRC = {1: [(0x02, 0x20, 0x840)], 2: [(0x02, 0x20, 0x840), (0x04, 0x20, 0x940)],
              3: [(0x02, 0x20, 0x840), (0x04, 0x20, 0x940), (0x06, 0x20, 0xA40)]}


def banner_strings(b: bytes) -> dict[str, str]:
    v = struct.unpack_from('<H', b)[0]
    n = {1: 6, 2: 7, 3: 8}.get(v, 8)
    out = {}
    for i in range(n):
        o = 0x240 + 0x100 * i
        if o + 0x100 <= len(b):
            t = b[o:o + 0x100].decode(UTF16).split('\0', 1)[0]
            if t:
                out[f'titulo_{BANNER_LANGS[i]}'] = t
    return out


def banner_rebuild(b: bytes, changes: dict[str, str]):
    out = bytearray(b)
    for k, t in changes.items():
        i = BANNER_LANGS.index(k.split('_', 1)[1])
        nb = _enc16(t)
        _need(len(nb) <= 0x100 - 2, f'{k}: banner titles hold at most 127 characters')
        _need(t.count('\n') <= 2, f'{k}: banner titles have at most 3 lines')
        o = 0x240 + 0x100 * i
        out[o:o + 0x100] = nb + b'\0' * (0x100 - len(nb))
    v = struct.unpack_from('<H', out)[0]
    for pos, a, z in BANNER_CRC.get(v, []):
        if z <= len(out):
            struct.pack_into('<H', out, pos, _crc16(out[a:z]))
    res = bytes(out)
    want = banner_strings(b)
    want.update(changes)
    _need(banner_strings(res) == want, 'banner readback mismatch')
    return res, dict(strategy='in place, CRC16 updated')


# ------------------------------------------------------------------ executables (fixed slots)
def exe_rebuild(b: bytes, slots: dict[str, tuple[int, str, str]], changes: dict[str, str]):
    """slots: key -> (file offset, original text, encoding 'utf-16le' | 'shift_jis').
    The new string must fit the original bytes (+ its NUL); the rest of the slot is filled with NUL."""
    out = bytearray(b)
    for k, t in changes.items():
        _need(k in slots, f'unknown executable key {k}')
        o, old, enc = slots[k]
        codec = 'cp932' if enc == 'shift_jis' else UTF16
        ob = old.encode(codec)
        _need(b[o:o + len(ob)] == ob, f'{k}: original text not found at 0x{o:X}')
        try:
            nb = t.encode(codec)
        except UnicodeEncodeError as e:
            raise FormatError(f'{k}: {t[e.start]!r} cannot be written in {enc}')
        _need(t != '' and '\0' not in t, f'{k}: empty or NUL')
        _need(len(nb) <= len(ob), f'{k}: {len(nb)} bytes > {len(ob)}-byte slot (executable strings cannot grow)')
        out[o:o + len(ob)] = nb + b'\0' * (len(ob) - len(nb))
    return bytes(out), dict(strategy='fixed slot')


_KIND_RULES = [
    (re.compile(r'sys/banner\.bin$'), 'banner'),
    (re.compile(r'\.MSG$', re.I), 'msg'),
    (re.compile(r'\.NAM$', re.I), 'nam'),
    (re.compile(r'\.SET$', re.I), 'set'),
    (re.compile(r'NAME_(NPC|TOWN)\.ARR$'), 'arrn'),
    (re.compile(r'STAFF_LIST\.ARR$', re.I), 'staff'),
    (re.compile(r'\.NUT$', re.I), 'nut'),
    (re.compile(r'(^|/)sys/(arm9|overlay9/overlay9_\d+)\.bin$'), 'exe'),
]


def kind(path: str) -> str | None:
    return next((k for rx, k in _KIND_RULES if rx.search(path)), None)


READERS = dict(msg=msg_strings, nam=nam_strings, set=setu_strings, arrn=arrn_strings, staff=staff_strings,
               nut=nut_strings, banner=banner_strings)
