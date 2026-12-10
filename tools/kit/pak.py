"""PAK packages: rebuild with replaced members (any size, empty members included).

Layout (see docs/FILE_FORMATS.md): u16 count, u16 member-table offset, u16 name-pool offset, u16 name-trie offset,
name pool, trie, member table of (u32 size, u32 offset), then the member data. Only the member table and the data
area change; the names are kept byte for byte.

rebuild() re-lays the data area in the original order of the members, keeping each original gap (padding) and
alignment. With no replacement it returns the original bytes exactly (tested on every package of the game).
"""
from __future__ import annotations

import struct


def members(d: bytes):
    if len(d) < 8:
        raise ValueError('truncated PAK')
    n, tab = struct.unpack_from('<HH', d)
    if n == 0:
        return []
    end = tab + n * 8
    if tab < 8 or end > len(d):
        raise ValueError('bad PAK member table')
    out = []
    for i in range(n):
        size, off = struct.unpack_from('<II', d, tab + 8 * i)
        if off < end or off + size > len(d):
            raise ValueError(f'PAK member {i} out of bounds')
        out.append(dict(index=i, offset=off, size=size))
    return out


def _alignment(off: int) -> int:
    a = 1
    while a < 0x800 and off % (a * 2) == 0:
        a *= 2
    return a


def rebuild(d: bytes, replacements: dict[int, bytes]) -> bytes:
    ms = members(d)
    if not ms:
        if replacements:
            raise ValueError('empty PAK has no members to replace')
        return d
    if set(replacements) - {m['index'] for m in ms}:
        raise ValueError('unknown PAK member index')
    n, tab = struct.unpack_from('<HH', d)
    data_start = min(m['offset'] for m in ms)
    order = sorted(ms, key=lambda m: (m['offset'], m['size'] > 0, m['index']))
    out = bytearray(d[:data_start])
    new_off = {}
    prev_end_old = data_start
    for m in order:
        gap = m['offset'] - prev_end_old
        if gap < 0:
            raise ValueError('overlapping PAK members')
        # keep the gap if it was uniform alignment padding (re-align); otherwise copy it as it was
        a = _alignment(m['offset']) if m['size'] else 1
        pad_bytes = d[prev_end_old:m['offset']]
        if gap and gap < a and len(set(pad_bytes)) == 1:
            out += pad_bytes[:1] * (-len(out) % a)
        else:
            out += pad_bytes
        new_off[m['index']] = len(out)
        body = replacements.get(m['index'], d[m['offset']:m['offset'] + m['size']])
        out += body
        prev_end_old = m['offset'] + m['size']
    tail = d[prev_end_old:]
    A = _alignment(len(d))
    if tail and len(tail) < A and len(set(tail)) == 1:
        out += tail[:1] * (-len(out) % A)
    else:
        out += tail
    for m in ms:
        size = len(replacements[m['index']]) if m['index'] in replacements else m['size']
        struct.pack_into('<II', out, tab + 8 * m['index'], size, new_off[m['index']])
    res = bytes(out)
    check = members(res)
    for m, c in zip(ms, check):
        want = replacements.get(m['index'], d[m['offset']:m['offset'] + m['size']])
        if res[c['offset']:c['offset'] + c['size']] != want:
            raise ValueError('PAK readback mismatch')
    return res
