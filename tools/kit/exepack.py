"""Longer executable strings: repack a run of strings and move their pointers (opt-in: --allow-exe-repack).

An executable string cannot grow in place. But strings sit in runs (one after the other, separated only by their
NUL and alignment padding); when a translation makes some strings longer and others shorter, the run can be laid out
again in the SAME bytes, and every pointer to a string that moved is rewritten.

A run is repacked only when all of this holds (otherwise the build stops and names the blocker):
- every string of the run is reached by a DIRECT pointer (an aligned u32 holding its address) and by nothing else
  that is known (no ARM/Thumb ADR, no unaligned u32, no base + offset: kit/exerefs.py);
- no direct pointer points INTO the run at an address that is not a string start;
- the bytes between the strings are zero (padding, not data);
- in an overlay, every pointer to the run is in that same overlay (overlays share one address range, so a pointer
  from elsewhere could mean another overlay);
- no string of the run is flagged as suspicious (may be data).
Residual risk (HYPOTHESIS, not verified without gameplay): a u32 that equals a string address by coincidence and is
not a pointer would be changed too. The run keeps its total size, so nothing else in the file moves.
"""
from __future__ import annotations

import struct

from kit.exerefs import Program, runs


class RepackError(ValueError):
    pass


def _enc(rec):
    return rec['info'].get('codificacao', 'utf-16le')


def _codec(enc):
    return 'cp932' if enc == 'shift_jis' else 'utf-16-le'


def string_spans(recs):
    """[(start, end incl. NUL, key, record)] of the strings of one executable, sorted."""
    out = []
    for k, r in recs.items():
        o = int(str(r['deslocamento']), 0)
        enc = _enc(r)
        out.append((o, o + len(r['texto'].encode(_codec(enc))) + (1 if enc == 'shift_jis' else 2), k, r))
    return sorted(out, key=lambda x: x[0])


def run_blockers(prog: Program, key, data, base, items):
    """Reasons why this run cannot be repacked ([] = it can)."""
    out = []
    starts = {base + a for a, _, _, _ in items}
    for a, _, k, r in items:
        kind, holders = prog.classify(base + a)
        if kind != 'direct':
            out.append(f'{k}: reached by {kind}')
        elif 'overlay9_' in key and any(h[0] != key for h in holders):
            out.append(f'{k}: pointer outside this overlay ({holders[0][0].rsplit("/", 1)[-1]})')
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


def repack_program(files: dict, cfg: dict, records: dict, changes: dict, allow=True):
    """files = {key: bytes} of every executable of ONE program; cfg = {key: base}; records/changes per key.
    Strings that fit stay in place; runs holding a string that does not fit are laid out again.
    Returns ({key: new bytes}, report). Raises RepackError naming the blocker."""
    prog = Program([(k, d, cfg[k]) for k, d in files.items()])
    out = {k: bytearray(d) for k, d in files.items()}
    report = []
    patches = {}                               # (file, pos) -> (old value, new value)
    rewritten = []                             # (file, start, end) of repacked runs
    for key, ch in changes.items():
        base, data = cfg[key], files[key]
        spans = string_spans(records[key])
        run_of = runs([(a, b) for a, b, _, _ in spans])
        by_run = {}
        for s in spans:
            by_run.setdefault(run_of[s[0]], []).append(s)
        for start, items in sorted(by_run.items()):
            mine = {k: ch[k] for _, _, k, _ in items if k in ch}
            if not mine:
                continue
            enc = _enc(items[0][3])
            codec, z = _codec(enc), (1 if enc == 'shift_jis' else 2)
            new_text = {k: mine.get(k, r['texto']) for _, _, k, r in items}
            for k, t in mine.items():
                if t == '' or '\0' in t:
                    raise RepackError(f'{key} {k}: empty or NUL')
            fits = all(len(new_text[k].encode(codec)) <= len(r['texto'].encode(codec)) for _, _, k, r in items)
            if fits:
                for a, b, k, r in items:
                    if k in mine:
                        nb = mine[k].encode(codec)
                        out[key][a:b] = nb + b'\0' * (b - a - len(nb))
                continue
            if not allow:
                raise RepackError(f'{key}: a string does not fit its slot (--allow-exe-repack lays out its run again)')
            why = run_blockers(prog, key, data, base, items)
            if why:
                raise RepackError(f'{key} run at 0x{base + start:08X} cannot be repacked: ' + '; '.join(why[:3]))
            align = 4 if all(a % 4 == 0 for a, *_ in items) else z
            end = items[-1][1]
            buf, pos, moved = bytearray(), start, []
            for a, b, k, r in items:
                pad = -pos % align
                buf += b'\0' * pad
                pos += pad
                nb = new_text[k].encode(codec) + b'\0' * z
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
