"""Executable strings: in-place replacement, and (opt-in: --allow-exe-repack) repacking a run of strings.

An executable string cannot grow in place. But strings sit in runs (one after the other, separated only by their
NUL and alignment padding); when a translation makes some strings longer and others shorter, the run can be laid out
again in the SAME bytes, and every pointer to a string that moved is rewritten.

Before anything is written, every string of a run that holds a change is checked against the bytes really found
(`verify_slot`): address inside the file, original bytes equal to the exported text in its own encoding, terminator,
UTF-16 alignment, no overlap with another exported string. A record that does not match the file (an export of
another version, a wrong offset) stops the build. Each string is written in its OWN encoding (a run may mix UTF-16
and Shift-JIS; such a run can still change in place, but is never repacked).

A run is repacked only when all of this holds (otherwise the build stops and names the blocker):
- every string of the run is reached by a DIRECT pointer (an aligned u32 holding its address), and by no other kind
  of reference (ARM/Thumb ADR, unaligned u32: kit/exerefs.py `Program.kinds`), because only direct pointers can be
  rewritten. References whose holder lies inside the bytes of an exported string are ignored: those bytes are text,
  not code (any halfword 0xA0xx-0xA7xx of a text decodes as a Thumb ADR);
- no direct pointer points INTO the run at an address that is not a string start;
- the bytes between the strings are zero (padding, not data);
- in an overlay, every pointer to the run is in that same overlay (overlays share one address range, so a pointer
  from elsewhere could mean another overlay);
- no literal holding its address is also the base of a table that the code reads past the string, and no word of the code
  area equals its address without being loaded by an LDR (kit/exerefs.py: table_base, code_word; need codigo_ate);
- no pointer to the run is in the secure area (the first 0x4000 bytes of the ARM9);
- no string of the run is flagged as suspicious (may be data); the run uses one encoding.
Residual risk (HYPOTHESIS, not verified without gameplay): a u32 that equals a string address by coincidence and is
not a pointer would be changed too; code that reaches a string by base + offset of an earlier string is not seen.
The run keeps its total size, so nothing else in the file moves.
"""
from __future__ import annotations

import bisect
import struct

from kit.exerefs import Program, runs

SECURE_AREA = 0x4000       # first bytes of the ARM9: encrypted in the cartridge, covered by a header checksum, never rewritten


class RepackError(ValueError):
    pass


def _enc(rec):
    return rec['info'].get('codificacao', 'utf-16le')


def _codec(enc):
    return ('cp932', 1) if enc == 'shift_jis' else ('utf-16-le', 2)


def _encode(key, k, text, enc):
    codec, _ = _codec(enc)
    if text == '' or '\0' in text:
        raise RepackError(f'{key} {k}: empty or NUL')
    try:
        return text.encode(codec)
    except UnicodeEncodeError as e:
        raise RepackError(f'{key} {k}: {text[e.start]!r} cannot be written in {enc}')


def string_spans(recs):
    """[(start, end incl. terminator, key, record)] of the strings of one executable, sorted."""
    out = []
    for k, r in recs.items():
        o = int(str(r['deslocamento']), 0)
        codec, z = _codec(_enc(r))
        try:
            n = len(r['texto'].encode(codec))
        except UnicodeEncodeError:
            n = -1                               # caught by verify_slot
        out.append((o, o + max(n, 0) + z, k, r))
    return sorted(out, key=lambda x: x[0])


def verify_slot(key, data, a, b, k, r):
    """The record must describe the bytes really found in the file: address, original bytes, encoding,
    terminator, alignment. Raises RepackError naming what does not match."""
    enc = _enc(r)
    codec, z = _codec(enc)
    if not 0 <= a < b <= len(data):
        raise RepackError(f'{key} {k}: offset 0x{a:X}..0x{b:X} is outside the file ({len(data)} bytes)')
    if z == 2 and a % 2:
        raise RepackError(f'{key} {k}: UTF-16 string at an odd offset 0x{a:X}')
    try:
        ob = r['texto'].encode(codec)
    except UnicodeEncodeError:
        raise RepackError(f'{key} {k}: the exported text is not valid {enc} (wrong encoding in the record)')
    if bytes(data[a:a + len(ob)]) != ob:
        raise RepackError(f'{key} {k}: original bytes at 0x{a:X} do not match the export (other ROM version or '
                          f'stale export?)')
    if any(data[a + len(ob):b]):
        raise RepackError(f'{key} {k}: no {enc} terminator after the string at 0x{a + len(ob):X}')


def _overlaps(key, spans, items):
    """Exported strings of the file that overlap a string of this run."""
    starts = [s[0] for s in spans]
    for a, b, k, _ in items:
        i = bisect.bisect_left(starts, b)
        for a2, b2, k2, _ in spans[max(0, bisect.bisect_left(starts, a) - 1):i]:
            if k2 != k and a2 < b and a < b2:
                raise RepackError(f'{key} {k}: overlaps the exported string {k2} (0x{a2:X}..0x{b2:X})')


def run_blockers(prog: Program, key, data, base, items, text_spans=None):
    """Reasons why this run cannot be repacked ([] = it can). text_spans = {file: sorted [(start, end)]} of exported
    strings: a reference whose holder lies inside one of them is text, not code, and is ignored."""
    def in_text(holder):
        f, pos = holder
        sp = (text_spans or {}).get(f, ())
        i = bisect.bisect_right(sp, (pos, float('inf'))) - 1
        return i >= 0 and sp[i][0] <= pos < sp[i][1]
    out = []
    size = {n: len(d) for n, d, _ in prog.files}
    starts = {base + a for a, _, _, _ in items}
    for a, b, k, r in items:
        kinds = {kd: [h for h in hs if kd == 'direct' or not in_text(h)] for kd, hs in
                 prog.kinds(base + a, b - a).items()}
        kinds = {kd: hs for kd, hs in kinds.items() if hs}
        if 'direct' not in kinds:
            out.append(f'{k}: reached by {", ".join(kinds) or "no known reference"}, not by a direct pointer')
        other = sorted(kd for kd in kinds if kd != 'direct')
        if other and 'direct' in kinds:
            h = kinds[other[0]][0]
            out.append(f'{k}: also reached by {", ".join(other)} (at {h[0].rsplit("/", 1)[-1]}@0x{h[1]:X}), '
                       f'which cannot be rewritten')
        low = [h for h in kinds.get('direct', ()) if h[0].endswith('sys/arm9.bin') and h[1] < SECURE_AREA < size[h[0]]]
        if low:
            out.append(f'{k}: its pointer at 0x{low[0][1]:X} is in the secure area of the ARM9, which cannot be rewritten')
        if 'direct' in kinds and 'overlay9_' in key and any(h[0] != key for h in kinds['direct']):
            out.append(f'{k}: pointer outside this overlay ({kinds["direct"][0][0].rsplit("/", 1)[-1]})')
        if r['info'].get('suspeito'):
            out.append(f'{k}: suspicious string')
    first, last = items[0][0], items[-1][1]
    for v in range(base + first, base + last):
        if v not in starts and prog.direct.get(v):
            out.append(f'a pointer points into the run at 0x{v:08X}')
            break
    if len({_enc(r) for *_, r in items}) > 1:
        out.append('mixed encodings')
    prev = first
    for a, b, k, r in items:
        if any(data[prev:a]):
            out.append(f'non-zero bytes between strings before {k}')
            break
        prev = b
    return out


def repack_program(files: dict, cfg: dict, records: dict, changes: dict, allow=True, code_end=None):
    """files = {key: bytes} of every executable of ONE program; cfg = {key: base}; records/changes per key.
    Strings that fit stay in place; runs holding a string that does not fit are laid out again.
    Returns ({key: new bytes}, report, pointers rewritten). Raises RepackError naming the blocker."""
    prog = Program([(k, d, cfg[k]) for k, d in files.items()], code_end)
    out = {k: bytearray(d) for k, d in files.items()}
    all_spans = {k: string_spans(records.get(k, {})) for k in files}
    text_spans = {k: [(a, b) for a, b, _, _ in sp] for k, sp in all_spans.items()}
    report = []
    patches = {}                               # (file, pos) -> (old value, new value)
    rewritten = []                             # (file, start, end) of repacked runs
    for key, ch in changes.items():
        base, data = cfg[key], files[key]
        spans = all_spans[key]
        unknown = set(ch) - {k for _, _, k, _ in spans}
        if unknown:
            raise RepackError(f'{key}: unknown executable key {sorted(unknown)[0]}')
        run_of = runs([(a, b) for a, b, _, _ in spans])
        by_run = {}
        for s in spans:
            by_run.setdefault(run_of[s[0]], []).append(s)
        for start, items in sorted(by_run.items()):
            mine = {k: ch[k] for _, _, k, _ in items if k in ch}
            if not mine:
                continue
            for a, b, k, r in items:
                verify_slot(key, data, a, b, k, r)
            _overlaps(key, spans, items)
            new_bytes = {k: _encode(key, k, mine[k], _enc(r)) if k in mine else r['texto'].encode(_codec(_enc(r))[0])
                         for _, _, k, r in items}
            fits = all(len(new_bytes[k]) <= len(r['texto'].encode(_codec(_enc(r))[0])) for _, _, k, r in items)
            if fits:
                for a, b, k, r in items:
                    if k in mine:
                        nb = new_bytes[k]
                        out[key][a:b] = nb + b'\0' * (b - a - len(nb))
                continue
            if not allow:
                raise RepackError(f'{key}: a string does not fit its slot (--allow-exe-repack lays out its run again)')
            why = run_blockers(prog, key, data, base, items, text_spans)
            if why:
                raise RepackError(f'{key} run at 0x{base + start:08X} cannot be repacked: ' + '; '.join(why[:3]))
            z = _codec(_enc(items[0][3]))[1]
            align = 4 if all(a % 4 == 0 for a, *_ in items) else z
            end = items[-1][1]
            buf, pos, moved = bytearray(), start, []
            for a, b, k, r in items:
                pad = -pos % align
                buf += b'\0' * pad
                pos += pad
                nb = new_bytes[k] + b'\0' * z
                if pos != a:
                    moved.append((a, pos))
                buf += nb
                pos += len(nb)
            if pos > end:
                raise RepackError(f'{key} run at 0x{base + start:08X}: {pos - start} bytes needed, '
                                  f'{end - start} available (shorten other strings of the run)')
            out[key][start:end] = buf + b'\0' * (end - pos)
            rewritten.append((key, start, end))
            for a, na in moved:
                for hk, hp in prog.direct[base + a]:
                    patches[(hk, hp)] = (base + a, base + na)
            report.append(dict(file=key, run=f'0x{base + start:08X}', strings=len(items), moved=len(moved),
                               bytes_used=pos - start, bytes_available=end - start))
    for (hk, hp), (old, new) in patches.items():
        if any(hk == k and a <= hp < b for k, a, b in rewritten):
            raise RepackError(f'{hk}@0x{hp:X}: a pointer lies inside a repacked run (string bytes that look like '
                              f'an address): refused')
        if struct.unpack_from('<I', files[hk], hp)[0] != old:
            raise RepackError(f'{hk}@0x{hp:X}: pointer value changed unexpectedly')
        struct.pack_into('<I', out[hk], hp, new)
    return {k: bytes(v) for k, v in out.items() if bytes(v) != files[k]}, report, len(patches)
