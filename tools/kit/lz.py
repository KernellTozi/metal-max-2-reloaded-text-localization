"""Compressors for the formats the game uses, and their exact inverses (decompressors live in textdoc.compressao).

- LZ11 (+ the NCPS container): scripts (.NUT) and graphics members of the PAK packages.
- BLZ ("backwards LZ"): the ARM9 executable. compress_blz_exact() produces a stream of an EXACT total size, so
  the ARM9 can be rebuilt without moving anything in the ROM and without touching the first 0x4000 bytes
  (the secure area, whose header checksum cannot be recomputed without the console key).

Every compressor is checked by decompressing its own output before returning (ValueError on mismatch).
Standard library only.
"""
from __future__ import annotations

import struct

from textdoc.compressao import blz as blz_decompress, lz11 as lz11_decompress


# ------------------------------------------------------------------ match finder
def _longest_matches(data: bytes, min_len: int, max_len: int, min_dist: int, max_dist: int, chain: int = 48):
    """For every position: (length, distance) of the longest earlier match (length 0 when none).
    Hash chains on 3-byte prefixes; 'chain' bounds the work per position."""
    n = len(data)
    head: dict[int, int] = {}
    prev = [-1] * n
    best_len = [0] * n
    best_dist = [0] * n
    for i in range(n - 2):
        key = data[i] | data[i + 1] << 8 | data[i + 2] << 16
        j = head.get(key, -1)
        bl = bd = 0
        lim = min(max_len, n - i)
        steps = 0
        while j >= 0 and steps < chain:
            d = i - j
            if d > max_dist:
                break
            if d >= min_dist:
                k = 3
                while k < lim and data[j + k] == data[i + k]:
                    k += 1
                if k > bl:
                    bl, bd = k, d
                    if k == lim:
                        break
            j = prev[j]
            steps += 1
        if bl >= min_len:
            best_len[i], best_dist[i] = bl, bd
        prev[i] = head.get(key, -1)
        head[key] = i
    return best_len, best_dist


def _optimal_parse(data: bytes, min_len: int, max_len: int, min_dist: int, max_dist: int, match_bits):
    """Minimum-size parse: list of tokens (literal byte as int, or (length, distance))."""
    n = len(data)
    bl, bd = _longest_matches(data, min_len, max_len, min_dist, max_dist)
    INF = float('inf')
    cost = [INF] * (n + 1)
    choice = [0] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        ch = 1
        L = bl[i]
        for k in range(min_len, L + 1):
            cc = cost[i + k] + match_bits(k)
            if cc < c:
                c, ch = cc, k
        cost[i] = c
        choice[i] = ch
    toks, i = [], 0
    while i < n:
        k = choice[i]
        if k == 1:
            toks.append(data[i])
            i += 1
        else:
            toks.append((k, bd[i]))
            i += k
    return toks


# ------------------------------------------------------------------ LZ11 / NCPS
def _lz11_match_bits(k):
    return 8 + (16 if k <= 16 else 24 if k <= 0x110 else 32)


def compress_lz11(data: bytes) -> bytes:
    n = len(data)
    # 24-bit size; 0 in those bits means 'a u32 size follows' (needed for 0 and for >= 16 MiB)
    out = bytearray([0x11, n & 0xFF, n >> 8 & 0xFF, n >> 16 & 0xFF]) if 0 < n < 1 << 24 else \
        bytearray(b'\x11\0\0\0' + struct.pack('<I', n))
    toks = _optimal_parse(data, 3, 0x10110, 1, 0x1000, _lz11_match_bits)
    for g in range(0, len(toks), 8):
        flag_pos = len(out)
        out.append(0)
        flag = 0
        for b, t in enumerate(toks[g:g + 8]):
            if isinstance(t, int):
                out.append(t)
                continue
            flag |= 0x80 >> b
            k, d = t
            d -= 1
            if k <= 16:
                out += bytes([(k - 1) << 4 | d >> 8, d & 0xFF])
            elif k <= 0x110:
                k -= 0x11
                out += bytes([k >> 4, (k & 0xF) << 4 | d >> 8, d & 0xFF])
            else:
                k -= 0x111
                out += bytes([0x10 | k >> 12, k >> 4 & 0xFF, (k & 0xF) << 4 | d >> 8, d & 0xFF])
        out[flag_pos] = flag
    out += b'\0' * (-len(out) % 4)
    if lz11_decompress(bytes(out)) != data:
        raise ValueError('LZ11 self-check failed')
    return bytes(out)


def pack_ncps(data: bytes) -> bytes:
    """'NCPS', u32 decompressed size, u32 0, u32 stream size, LZ11 stream (layout of every NCPS file in the game)."""
    s = compress_lz11(data)
    return b'NCPS' + struct.pack('<III', len(data), 0, len(s)) + s


def unpack_ncps(d: bytes) -> bytes:
    if d[:4] != b'NCPS':
        raise ValueError('not NCPS')
    size, zero, slen = struct.unpack_from('<III', d, 4)
    r = lz11_decompress(d[16:16 + slen])
    if r is None or len(r) != size:
        raise ValueError('bad NCPS stream')
    return r


# ------------------------------------------------------------------ BLZ (ARM9)
def _blz_match_bits(k):
    return 17


def _blz_tokens(image: bytes, keep_raw: int):
    """Tokens of the reversed image above keep_raw, in decompression order."""
    rev = image[keep_raw:][::-1]
    return _optimal_parse(rev, 3, 18, 3, 0x1002, _blz_match_bits), len(rev)


def compress_blz_exact(image: bytes, total: int, min_raw: int, tokens=None) -> bytes:
    """BLZ-compress 'image' into exactly 'total' bytes, keeping at least image[:min_raw] stored raw.

    Layout (read backwards by the decompressor): raw prefix | compressed bytes | 0xFF padding | footer
    footer = u32 (header_len << 24 | compressed_len) , u32 (decompressed_size - stored_size).
    The cut between raw and compressed is chosen where decompressing IN PLACE is safe (the writer never
    overtakes the reader) and where the total can be made exact with the padding (header_len 8..255).
    Raises ValueError when the data cannot be squeezed into 'total' bytes."""
    if tokens is None:
        tokens, _ = _blz_tokens(image, min_raw)
    L = len(image)
    # walk the tokens: after each one, j = image bytes covered (from the end), c = stream bytes so far
    j = c = 0
    best_high = None
    cand = []
    for t_i, t in enumerate(tokens):
        if t_i % 8 == 0:
            c += 1                      # flag byte
        if isinstance(t, int):
            j += 1
            c += 1
        else:
            j += t[0]
            c += 2
        # In-place safety: decompression writes downward from the top while reading downward below it. The
        # writer stays above the reader iff no PREFIX of the token list expands more than the whole list does,
        # i.e. the cut is taken where (produced - consumed) reaches a new running maximum.
        produced_minus_consumed = j - c
        if best_high is None or produced_minus_consumed >= best_high:
            best_high = produced_minus_consumed
            size = (L - j) + c
            hdr = total - size
            if 8 <= hdr <= 255:
                cand.append((t_i + 1, j, c, hdr))
    if not cand:
        raise ValueError('BLZ: the image does not fit in the original compressed size')
    n_tok, j, c, hdr = cand[-1]          # the deepest cut that fits (most compressed)
    # serialize the first n_tok tokens in read order, then reverse
    s = bytearray()
    for g in range(0, n_tok, 8):
        flag_pos = len(s)
        s.append(0)
        flag = 0
        for b, t in enumerate(tokens[g:min(g + 8, n_tok)]):
            if isinstance(t, int):
                s.append(t)
            else:
                flag |= 0x80 >> b
                k, d = t
                cod = (k - 3) << 12 | (d - 3)
                s += bytes([cod >> 8, cod & 0xFF])
        s[flag_pos] = flag
    if len(s) != c:
        raise ValueError('BLZ: internal size mismatch')
    raw = image[:L - j]
    enc_len = c + hdr
    footer = struct.pack('<II', hdr << 24 | enc_len, j - enc_len)
    out = raw + bytes(reversed(s)) + b'\xFF' * (hdr - 8) + footer
    if len(out) != total:
        raise ValueError('BLZ: wrong total size')
    if blz_decompress(out) != image:
        raise ValueError('BLZ self-check failed')
    return out


# ---------------------------------------------------------------- RLE (BIOS type 0x30), used by TEX chunks
def rle_decompress(d: bytes) -> bytes | None:
    if len(d) < 4 or d[0] != 0x30:
        return None
    size = int.from_bytes(d[1:4], 'little')
    out, i = bytearray(), 4
    try:
        while len(out) < size:
            f = d[i]
            i += 1
            if f & 0x80:
                out += bytes([d[i]]) * ((f & 0x7F) + 3)
                i += 1
            else:
                n = (f & 0x7F) + 1
                out += d[i:i + n]
                i += n
    except IndexError:
        return None
    return bytes(out[:size])


def compress_rle(data: bytes) -> bytes:
    """Runs of 3..130 equal bytes, literals of 1..128 bytes (BIOS RLUncomp format), padded to 4 bytes."""
    if len(data) >= 1 << 24:
        raise ValueError('RLE: data too large')
    out = bytearray([0x30]) + len(data).to_bytes(3, 'little')
    i, lit = 0, bytearray()

    def flush():
        for k in range(0, len(lit), 128):
            part = lit[k:k + 128]
            out.append(len(part) - 1)
            out.extend(part)
        lit.clear()
    while i < len(data):
        j = i
        while j < len(data) and j - i < 130 and data[j] == data[i]:
            j += 1
        if j - i >= 3:
            flush()
            out += bytes([0x80 | (j - i - 3), data[i]])
            i = j
        else:
            lit.append(data[i])
            i += 1
    flush()
    out += b'\0' * (-len(out) % 4)
    if rle_decompress(bytes(out)) != data:
        raise ValueError('RLE self-check failed')
    return bytes(out)
