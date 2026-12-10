"""NFTR fonts (Nintendo DS): read the character map, draw glyphs, and ADD new glyphs (accents, other scripts).

Blocks: 'RTFN' header, FNIF (font info, with pointers to the first CGLP/CWDH/CMAP), PLGC (glyph bitmaps),
HDWC (per-glyph left, width, advance), PAMC (character map; modes 0 direct, 1 table, 2 sparse pairs; chained).
Tags are stored byte-reversed in the file (FINF -> 'FNIF').

add_glyphs() appends bitmaps and metrics after the existing ones and maps the new characters; it never changes
an existing bitmap, metric or mapping (checked), and re-validates every linked pointer.
Glyph definitions are plain text, so a translator can draw them (see docs/REINSERTION.md):
    {"é": {"rows": ["..33..", ...], "left": 0, "width": 6, "advance": 7}}   pixels 0-3 ('.' = 0)
compose_accent() builds an accented letter from the font's own base letter (é from e), as a starting point.
"""
from __future__ import annotations

import struct
import unicodedata
from bisect import bisect_left


def u32(d, o):
    return struct.unpack_from('<I', d, o)[0]


def blocks(data):
    if data[:4] != b'RTFN' or u32(data, 8) != len(data):
        raise ValueError('not a complete NFTR')
    pos = struct.unpack_from('<H', data, 12)[0]
    out = []
    while pos < len(data):
        size = u32(data, pos + 4)
        if size < 8 or pos + size > len(data):
            raise ValueError('bad NFTR block length')
        out.append((pos, data[pos:pos + size]))
        pos += size
    return out


def cmap(data) -> dict[int, int]:
    maps = {}
    for pos, b in blocks(data):
        if b[:4] != b'PAMC':
            continue
        lo, hi, mode = struct.unpack_from('<HHH', b, 8)
        if mode == 0:
            start = struct.unpack_from('<H', b, 20)[0]
            for code in range(lo, hi + 1):
                maps.setdefault(code, start + code - lo)
        elif mode == 1:
            for i, (v,) in enumerate(struct.iter_unpack('<H', b[20:20 + 2 * (hi - lo + 1)])):
                if v != 0xFFFF:
                    maps.setdefault(lo + i, v)
        elif mode == 2:
            n = struct.unpack_from('<H', b, 20)[0]
            for code, v in struct.iter_unpack('<HH', b[22:22 + 4 * n]):
                maps.setdefault(code, v)
        else:
            raise ValueError('unknown CMAP mode')
    return maps   # union of all blocks; use reachable() for what the game draws


def glyph_info(data):
    bs = blocks(data)
    gl = [b for _, b in bs if b[:4] == b'PLGC']
    if len(gl) != 1:
        raise ValueError('expected one CGLP block')
    g = gl[0]
    width, height, cell = struct.unpack_from('<BBH', g, 8)
    bpp = g[14]
    if bpp not in (1, 2, 4) or g[15] != 0 or cell != (width * height * bpp + 7) // 8:
        raise ValueError('only unrotated packed 1/2/4 bpp fonts are supported')
    metrics = {}
    for _, b in bs:
        if b[:4] == b'HDWC':
            lo, hi = struct.unpack_from('<HH', b, 8)
            for i in range(lo, hi + 1):
                metrics[i] = b[16 + 3 * (i - lo):19 + 3 * (i - lo)]
    count = (len(g) - 16) // cell
    return dict(width=width, height=height, cell=cell, bpp=bpp, count=count, cglp=g, metrics=metrics)


def advance(data, code, info=None, maps=None) -> int | None:
    info = info or glyph_info(data)
    maps = maps or cmap(data)
    i = maps.get(code)
    if i is None or i not in info['metrics']:
        return None
    return struct.unpack('<bBb', info['metrics'][i])[2]


def decode_glyph(data, index):
    gi = glyph_info(data)
    w, h, cell, bpp, g = gi['width'], gi['height'], gi['cell'], gi['bpp'], gi['cglp']
    b = g[16 + index * cell:16 + (index + 1) * cell]
    mask = (1 << bpp) - 1
    return [[(b[((y * w + x) * bpp) // 8] >> (8 - bpp - ((y * w + x) * bpp) % 8)) & mask for x in range(w)]
            for y in range(h)]


def encode_pixels(rows, cell, bpp):
    out = bytearray(cell)
    for i, v in enumerate(v for r in rows for v in r):
        if not 0 <= v < 1 << bpp:
            raise ValueError(f'pixel value {v} too large for {bpp} bpp')
        bit = i * bpp
        out[bit // 8] |= v << (8 - bpp - bit % 8)
    return bytes(out)


def parse_rows(rows: list[str]):
    return [[0 if c == '.' else int(c) for c in r] for r in rows]


ACCENTS = {'́': [(1, 0), (0, 1)], '̀': [(-1, 0), (0, 1)], '̂': [(0, 0), (-1, 1), (1, 1)],
           '̃': [(-2, 0), (-1, 0), (2, 0), (0, 1), (1, 1)], '̈': [(-1, 1), (1, 1)]}


def compose_accent(data, char):
    """A starting point for an accented letter drawn from the base letter of the same font (rows, metrics).
    Review it visually (step 15 writes a preview); small fonts usually need hand touches."""
    base, *marks = unicodedata.normalize('NFD', char)
    maps = cmap(data)
    gi = glyph_info(data)
    top_val = (1 << gi['bpp']) - 1
    rows = [r[:] for r in decode_glyph(data, maps[ord(base)])]
    left, width, adv = struct.unpack('<bBb', gi['metrics'][maps[ord(base)]])
    ink = [(x, y) for y, r in enumerate(rows) for x, v in enumerate(r) if v]
    if not ink or len(marks) != 1:
        raise ValueError(f'cannot compose {char!r}')
    mark = marks[0]
    xs = [x for x, _ in ink]
    cx = (min(xs) + max(xs)) // 2
    top = min(y for _, y in ink)
    bottom = max(y for _, y in ink)
    h = len(rows)
    if mark == '̧':                                  # cedilla
        if bottom + 2 >= h:
            raise ValueError('no room for a cedilla')
        rows[bottom + 1][min(cx + 1, len(rows[0]) - 1)] = top_val
        rows[bottom + 2][cx] = top_val
    else:
        if mark not in ACCENTS:
            raise ValueError(f'unsupported accent in {char!r}')
        if base in 'ij':
            for y in range(top, top + 2):
                rows[y] = [0] * len(rows[0])
        if top < 3:                                       # squeeze tall letters below the accent
            orig = [r[:] for r in rows]
            rows = [[0] * len(orig[0]) for _ in range(h)]
            for y in range(3, bottom + 1):
                rows[y] = orig[top + round((y - 3) * (bottom - top) / max(1, bottom - 3))][:]
        for dx, dy in ACCENTS[mark]:
            x = min(max(cx + dx, 0), len(rows[0]) - 1)
            rows[dy][x] = top_val
    return rows, dict(left=left, width=width, advance=adv)


def _block(tag, payload):
    payload += b'\0' * (-len(payload) % 4)
    return tag + struct.pack('<I', 8 + len(payload)) + payload


def add_glyphs(data: bytes, glyphs: dict[str, dict]) -> bytes:
    """glyphs: char -> dict(rows=[[...]] or ['..3..'], left, width, advance). Existing chars are remapped
    to the new glyph (their old bitmap stays, unused)."""
    maps = cmap(data)
    gi = glyph_info(data)
    cell, bpp, count, g = gi['cell'], gi['bpp'], gi['count'], gi['cglp']
    w, h = gi['width'], gi['height']
    adds, mets, pairs = [], bytearray(), {}
    for ch, spec in glyphs.items():
        rows = spec['rows']
        rows = parse_rows(rows) if rows and isinstance(rows[0], str) else rows
        if len(rows) != h or any(len(r) != w for r in rows):
            raise ValueError(f'{ch!r}: glyph must be {w}x{h} pixels')
        adds.append(encode_pixels(rows, cell, bpp))
        mets += struct.pack('<bBb', spec['left'], spec['width'], spec['advance'])
        pairs[ord(ch)] = count + len(adds) - 1
    old = blocks(data)
    new_g = _block(b'PLGC', g[8:16] + g[16:16 + count * cell] + b''.join(adds))
    new_w = _block(b'HDWC', struct.pack('<HHI', count, count + len(adds) - 1, 0) + bytes(mets))
    # CMAP: the game takes the FIRST block of the chain whose range holds the code (and stops there), so each
    # new code goes into that block; codes no block covers go into a new sparse block at the END of the chain.
    chain = _cmap_chain(data)
    per_block, leftover = {}, {}
    for c, i in pairs.items():
        for o in chain:
            lo, hi = struct.unpack_from('<HH', data, o + 8)
            if lo <= c <= hi:
                per_block.setdefault(o, {})[c] = i
                break
        else:
            leftover[c] = i
    updated = []
    for o, b in old:
        if b[:4] == b'PLGC':
            b = new_g
        elif b[:4] == b'PAMC' and o in per_block:
            lo, hi, mode = struct.unpack_from('<HHH', b, 8)
            nxt = u32(b, 16)
            ov = per_block[o]
            if mode in (0, 1):
                if mode == 0:
                    first = struct.unpack_from('<H', b, 20)[0]
                    idx = [first + c - lo for c in range(lo, hi + 1)]
                else:
                    idx = list(struct.unpack_from(f'<{hi - lo + 1}H', b, 20))
                for c, i in ov.items():
                    idx[c - lo] = i
                b = _block(b'PAMC', struct.pack('<HHHHI', lo, hi, 1, 0, nxt) + struct.pack(f'<{len(idx)}H', *idx))
            else:
                n = struct.unpack_from('<H', b, 20)[0]
                tab = dict(struct.iter_unpack('<HH', b[22:22 + 4 * n]))
                tab.update(ov)
                b = _block(b'PAMC', struct.pack('<HHHHIH', lo, hi, 2, 0, nxt, len(tab)) +
                           b''.join(struct.pack('<HH', *x) for x in sorted(tab.items())))
        updated.append(bytearray(b))
    loc, pos = {}, 16
    for (o, _), b in zip(old, updated):
        loc[o + 8] = pos + 8
        pos += len(b)
    w_ptr = pos + 8
    extra = [new_w]
    m_ptr = None
    if leftover:
        m_ptr = w_ptr + len(new_w)
        extra.append(_block(b'PAMC', struct.pack('<HHHHIH', min(leftover), max(leftover), 2, 0, 0, len(leftover)) +
                            b''.join(struct.pack('<HH', *x) for x in sorted(leftover.items()))))
    last_map = chain[-1] + 8 if chain else None
    first_map = next(o for o, b in old if b[:4] == b'PAMC') + 8
    for (o, _), b in zip(old, updated):
        if b[:4] == b'FNIF':
            for field in (16, 20, 24):
                p = u32(b, field)
                if field == 24 and p == first_map - 4:          # pointer 4 bytes early (seen in some fonts)
                    p = first_map
                struct.pack_into('<I', b, field, loc[p])
        elif b[:4] == b'HDWC':
            p = u32(b, 12)
            struct.pack_into('<I', b, 12, loc[p] if p else w_ptr)
        elif b[:4] == b'PAMC':
            p = u32(b, 16)
            if o + 8 == last_map and m_ptr:
                struct.pack_into('<I', b, 16, m_ptr)
            else:
                struct.pack_into('<I', b, 16, loc[p] if p else 0)
    res = bytearray(data[:16]) + b''.join(updated) + b''.join(extra)
    struct.pack_into('<I', res, 8, len(res))
    struct.pack_into('<H', res, 14, len(updated) + len(extra))
    res = bytes(res)
    gi2 = glyph_info(res)
    if gi2['cglp'][16:16 + count * cell] != g[16:16 + count * cell]:
        raise ValueError('existing bitmaps changed')
    if any(gi2['metrics'].get(i) != m for i, m in gi['metrics'].items()):
        raise ValueError('existing metrics changed')
    for c in maps:
        if c not in pairs and lookup(res, c) != lookup(data, c):
            raise ValueError(f'existing mapping of U+{c:04X} changed')
    for c, i in pairs.items():
        if lookup(res, c) != i:
            raise ValueError(f'new glyph U+{c:04X} not reachable')
    return res


def _cmap_chain(data):
    bs = dict((o + 8, b) for o, b in blocks(data))
    finf = next(b for b in bs.values() if b[:4] == b'FNIF')
    p, out = u32(finf, 24), []
    if p not in bs and p + 4 in bs:
        p += 4
    while p:
        if p in out or p not in bs or bs[p][:4] != b'PAMC':
            raise ValueError('bad CMAP chain')
        out.append(p)
        p = u32(bs[p], 16)
    return [x - 8 for x in out]


def lookup(data, code):
    """First block of the CMAP chain whose range holds the code decides (None = no glyph)."""
    for o in _cmap_chain(data):
        lo, hi, mode = struct.unpack_from('<HHH', data, o + 8)
        if lo <= code <= hi:
            if mode == 0:
                return struct.unpack_from('<H', data, o + 20)[0] + code - lo
            if mode == 1:
                v = struct.unpack_from('<H', data, o + 20 + 2 * (code - lo))[0]
                return None if v == 0xFFFF else v
            n = struct.unpack_from('<H', data, o + 20)[0]
            prs = list(struct.iter_unpack('<HH', data[o + 22:o + 22 + 4 * n]))
            i = bisect_left(prs, (code, 0))
            return prs[i][1] if i < n and prs[i][0] == code else None
    return None


def reachable(data) -> set[int]:
    """Codes the game can actually draw (following the chain like the game)."""
    return {c for c in cmap(data) if lookup(data, c) is not None}
