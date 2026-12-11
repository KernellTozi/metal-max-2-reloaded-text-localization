"""Minimal PNG reader/writer (standard library only) for the graphics tools.

write_indexed: 8-bit palette PNG with tRNS (exact indices survive a round trip through any editor that keeps the
palette). write_rgba: 8-bit RGBA. read: non-interlaced PNG, colour types 0/2/3/4/6 at bit depth 8 (and 1/2/4 for
palette/grey). Returns Image(width, height, pixels as RGBA tuples, indices or None, palette or None).
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

SIG = b'\x89PNG\r\n\x1a\n'


@dataclass
class Image:
    width: int
    height: int
    rgba: list            # row-major list of (r, g, b, a)
    indices: list | None  # row-major palette indices for palette PNGs
    palette: list | None  # [(r, g, b, a)]


def _chunk(t, d):
    return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xFFFFFFFF)


def write_indexed(path, width, height, indices, palette):
    """palette: [(r, g, b, a)] up to 256 entries."""
    if len(palette) > 256:
        raise ValueError('more than 256 colours')
    raw = b''.join(b'\0' + bytes(indices[y * width:(y + 1) * width]) for y in range(height))
    plte = b''.join(bytes(c[:3]) for c in palette) or b'\0\0\0'
    alpha = bytes(c[3] for c in palette)
    out = SIG + _chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 3, 0, 0, 0)) + _chunk(b'PLTE', plte)
    if any(a != 255 for a in alpha):
        out += _chunk(b'tRNS', alpha.rstrip(b'\xff') or alpha[:1])
    out += _chunk(b'IDAT', zlib.compress(raw, 9)) + _chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(out)


def write_rgba(path, width, height, rgba):
    raw = b''.join(b'\0' + b''.join(bytes(p) for p in rgba[y * width:(y + 1) * width]) for y in range(height))
    with open(path, 'wb') as f:
        f.write(SIG + _chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
                + _chunk(b'IDAT', zlib.compress(raw, 9)) + _chunk(b'IEND', b''))


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else (b if pb <= pc else c)


def read(path) -> Image:
    with open(path, 'rb') as f:
        d = f.read()
    if d[:8] != SIG:
        raise ValueError(f'{path}: not a PNG file')
    i, idat, pal, trns = 8, b'', None, None
    while i < len(d):
        n, t = struct.unpack_from('>I4s', d, i)
        body = d[i + 8:i + 8 + n]
        if t == b'IHDR':
            w, h, depth, ctype, _, _, inter = struct.unpack('>IIBBBBB', body)
        elif t == b'PLTE':
            pal = [tuple(body[k:k + 3]) for k in range(0, n, 3)]
        elif t == b'tRNS':
            trns = body
        elif t == b'IDAT':
            idat += body
        elif t == b'IEND':
            break
        i += 12 + n
    if inter:
        raise ValueError(f'{path}: interlaced PNG is not supported (save without interlacing)')
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    if depth != 8 and not (depth in (1, 2, 4) and ctype in (0, 3)):
        raise ValueError(f'{path}: bit depth {depth} not supported (use 8-bit)')
    bpp_bits = channels * depth
    stride = (w * bpp_bits + 7) // 8
    fb = max(1, bpp_bits // 8)
    raw = zlib.decompress(idat)
    rows, prev, p = [], bytearray(stride), 0
    for _ in range(h):
        f = raw[p]
        line = bytearray(raw[p + 1:p + 1 + stride])
        p += 1 + stride
        for x in range(stride):
            a = line[x - fb] if x >= fb else 0
            b = prev[x]
            c = prev[x - fb] if x >= fb else 0
            line[x] = (line[x] + (0, a, b, (a + b) // 2, _paeth(a, b, c))[f]) & 0xFF
        rows.append(line)
        prev = line
    vals = []
    for line in rows:
        if depth == 8:
            vals.append(line)
        else:
            per = 8 // depth
            vals.append([line[x // per] >> (8 - depth * (x % per + 1)) & ((1 << depth) - 1) for x in range(w)])
    rgba, idx, palette = [], None, None
    if ctype == 3:
        alpha = list(trns or b'') + [255] * (len(pal) - len(trns or b''))
        palette = [c + (alpha[k],) for k, c in enumerate(pal)]
        idx = [v for line in vals for v in line[:w]]
        rgba = [palette[v] if v < len(palette) else (0, 0, 0, 0) for v in idx]
    elif ctype == 0:
        scale = 255 // ((1 << depth) - 1)
        rgba = [(v * scale,) * 3 + (255,) for line in vals for v in line[:w]]
    else:
        for line in vals:
            for x in range(w):
                px = line[x * channels:(x + 1) * channels]
                if ctype == 2:
                    rgba.append(tuple(px) + (255,))
                elif ctype == 4:
                    rgba.append((px[0],) * 3 + (px[1],))
                else:
                    rgba.append(tuple(px))
    return Image(w, h, rgba, idx, palette)
