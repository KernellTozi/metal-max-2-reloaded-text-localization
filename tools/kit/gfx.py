"""Graphics of Metal Max 2: Reloaded: decode to pixels and write back (standard library only).

Formats
- TEX: the game's CHNK container of Nitro textures (TXIF parameters, TXIM pixels, TX4I 4x4 index, TXPL palette,
  TXPI palette index; TXIM/TX4I/TXPL stored raw, LZ11 or RLE). Texture formats 1 A3I5, 2 4-colour, 3 16-colour,
  4 256-colour, 5 4x4-compressed, 6 A5I3, 7 direct colour. Size and format are kept; the palette may be edited.
- NCLR (RLCN/PLTT): palettes, RGB555. NCGR (RGCN/CHAR): 4/8 bpp tiles (tiled or linear). NSCR (RCSN/SCRN): screen
  maps, 16-bit entries (tile, H/V flip, palette bank) or 8-bit affine entries. The 2D files are usually stored in
  the NCPS (LZ11) wrapper; the writer keeps the wrapper of the original.

Principle: a pixel that did not change keeps its original stored value (index, alpha, 4x4 block), so an unedited
image rebuilds to the identical file. Edited pixels must use colours of the palette (exact match, or nearest with
nearest=True); a texture/screen never changes size.
"""
from __future__ import annotations

import struct

from kit import lz

# --------------------------------------------------------------------------------------------------- helpers


def rgb555(v, alpha=255):
    return ((v & 31) * 255 // 31, (v >> 5 & 31) * 255 // 31, (v >> 10 & 31) * 255 // 31, alpha)


def to555(c):
    r, g, b = c[:3]
    return (r * 31 + 127) // 255 | ((g * 31 + 127) // 255) << 5 | ((b * 31 + 127) // 255) << 10


def palette_of(b: bytes):
    return [rgb555(v) for (v,) in struct.iter_unpack('<H', b[:len(b) // 2 * 2])]


def _unwrap(d: bytes):
    if d[:4] == b'NCPS':
        return lz.unpack_ncps(d), True
    return d, False


def _wrap(d: bytes, packed: bool):
    return lz.pack_ncps(d) if packed else d


def _lz11(d: bytes):
    if d[:1] != b'\x11':
        return None
    from textdoc.compressao import lz11
    return lz11(d)


def _packed_same_size(stored, usize):
    """A compressed chunk whose stored size equals its decompressed size: the two sizes alone do not show it. It is LZ11
    only if its own header gives that size and the whole chunk decodes to it."""
    if stored[:1] != b'\x11' or len(stored) < 5 or int.from_bytes(stored[1:4], 'little') != usize:
        return False
    try:
        body = _lz11(stored)
    except (ValueError, IndexError):
        return False
    return body is not None and len(body) == usize


def _dist(a, b):
    return sum((x - y) * (x - y) for x, y in zip(a, b))


class ColorMatcher:
    """Palette index of an RGBA colour: exact match first; nearest only if allowed."""

    def __init__(self, palette, nearest=False, transparent=None):
        self.pal = palette
        self.nearest = nearest
        self.transparent = transparent
        self.exact = {}
        for i, c in enumerate(palette):
            if transparent is not None and i in transparent:
                continue
            self.exact.setdefault(c[:3], i)

    def index(self, c):
        if c[3] < 128 and self.transparent:
            return min(self.transparent)
        i = self.exact.get(c[:3])
        if i is not None:
            return i
        if not self.nearest:
            raise ValueError(f'colour {c[:3]} is not in the palette (use only palette colours, or nearest=True)')
        return min(self.exact.values(), key=lambda k: _dist(self.pal[k][:3], c[:3]))


# --------------------------------------------------------------------------------------------------- TEX
BPP = {1: 8, 2: 2, 3: 4, 4: 8, 5: 2, 6: 8, 7: 16}


class Tex:
    """The CHNK container. chunks = [[tag, stored bytes, decompressed size field, data]]."""

    def __init__(self, data: bytes):
        self.raw = data
        d, self.packed = _unwrap(data)
        self.chunks = []
        i = 0
        while i + 16 <= len(d):
            if d[i:i + 4] != b'CHNK':
                raise ValueError('TEX: chunk without CHNK')
            usize, tag, size = struct.unpack_from('<I4sI', d, i + 4)
            stored = d[i + 16:i + 16 + size]
            body = stored
            if usize and (usize != size or _packed_same_size(stored, usize)):
                body = _lz11(stored) if stored[:1] == b'\x11' else lz.rle_decompress(stored)
                if body is None or len(body) != usize:
                    raise ValueError(f'TEX {tag!r}: only raw, LZ11 or RLE chunks are supported')
            self.chunks.append([tag.decode('ascii'), stored, usize, body])
            i += 16 + size
        if i != len(d):
            raise ValueError('TEX: trailing bytes after the last chunk')
        self.param = struct.unpack_from('<I', self.get('TXIF'))[0]
        self.fmt = self.param & 7
        self.width = 8 << (self.param >> 3 & 7)
        self.color0_transparent = bool(self.param >> 29 & 1)
        if self.fmt not in BPP:
            raise ValueError(f'TEX: unknown texture format {self.fmt}')
        px = self.get('TXIM')
        self.height = len(px) * 8 // (self.width * BPP[self.fmt])
        if self.fmt == 5:
            self.height = self.height // 4 * 4

    def get(self, tag):
        for c in self.chunks:
            if c[0] == tag:
                return c[3]
        return b''

    def set(self, tag, body):
        for c in self.chunks:
            if c[0] == tag:
                if len(body) != len(c[3]):
                    raise ValueError(f'TEX {tag}: size would change ({len(c[3])} -> {len(body)})')
                if body != c[3]:
                    c[3] = body
                    if c[2] and (c[2] != len(c[1]) or _packed_same_size(c[1], c[2])):   # compressed: same method again
                        c[1] = lz.compress_lz11(body) if c[1][:1] == b'\x11' else lz.compress_rle(body)
                    else:
                        c[1] = body
                return
        raise KeyError(tag)

    def build(self) -> bytes:
        out = bytearray()
        for tag, stored, usize, body in self.chunks:
            us = len(body) if usize else usize
            out += b'CHNK' + struct.pack('<I4sI', us, tag.encode('ascii'), len(stored)) + stored
        return _wrap(bytes(out), self.packed) if out != _unwrap(self.raw)[0] else self.raw

    @property
    def palette(self):
        return palette_of(self.get('TXPL'))

    # -- decoding: (rgba list, stored value list) row-major, width x height
    def decode(self):
        fmt, w, h, px = self.fmt, self.width, self.height, self.get('TXIM')
        pal = self.palette
        bad = (255, 0, 255, 255)

        def col(i):
            return pal[i] if i < len(pal) else bad
        rgba, vals = [], []
        if fmt in (2, 3, 4):
            bpp = BPP[fmt]
            per = 8 // bpp
            for k in range(w * h):
                v = px[k // per] >> (bpp * (k % per)) & ((1 << bpp) - 1)
                vals.append(v)
                rgba.append((0, 0, 0, 0) if v == 0 and self.color0_transparent else col(v))
        elif fmt in (1, 6):
            bi = 5 if fmt == 1 else 3
            amax = (1 << (8 - bi)) - 1
            for k in range(w * h):
                v = px[k]
                vals.append(v)
                rgba.append(col(v & ((1 << bi) - 1))[:3] + ((v >> bi) * 255 // amax,))
        elif fmt == 7:
            for k in range(w * h):
                v = struct.unpack_from('<H', px, 2 * k)[0]
                vals.append(v)
                rgba.append(rgb555(v, 255 if v & 0x8000 else 0))
        else:
            rgba, vals = self._decode4x4(col)
        return rgba, vals

    def _block_colors(self, e, col):
        base, mode = (e & 0x3FFF) * 2, e >> 14
        c = [col(base + j) for j in range(4)]
        if mode == 0:
            c[3] = (0, 0, 0, 0)
        elif mode == 1:
            c[2] = tuple((a + b) // 2 for a, b in zip(c[0], c[1]))
            c[3] = (0, 0, 0, 0)
        elif mode == 3:
            c[2] = tuple((5 * a + 3 * b) // 8 for a, b in zip(c[0], c[1]))
            c[3] = tuple((3 * a + 5 * b) // 8 for a, b in zip(c[0], c[1]))
        return c

    def _decode4x4(self, col):
        w, h, px, idx = self.width, self.height, self.get('TXIM'), self.get('TX4I')
        rgba = [(0, 0, 0, 0)] * (w * h)
        bw = w // 4
        blocks = []
        for blk in range(min(len(px) // 4, len(idx) // 2, bw * (h // 4))):
            bits = struct.unpack_from('<I', px, 4 * blk)[0]
            e = struct.unpack_from('<H', idx, 2 * blk)[0]
            blocks.append((bits, e))
            c = self._block_colors(e, col)
            bx, by = blk % bw * 4, blk // bw * 4
            for t in range(16):
                rgba[(by + t // 4) * w + bx + t % 4] = c[bits >> (2 * t) & 3]
        return rgba, blocks

    # -- encoding
    def encode_indices(self, indices):
        """Write palette indices (formats 2, 3 and 4), row-major. Colours are not looked at: a palette may hold the same
        colour twice (a transparent and an opaque black, for example), and only the index says which one is meant."""
        if self.fmt not in (2, 3, 4):
            raise ValueError(f'format {self.fmt} does not store plain palette indices')
        if len(indices) != self.width * self.height:
            raise ValueError(f'image must be {self.width}x{self.height} (the texture size)')
        bpp = BPP[self.fmt]
        px = bytearray(self.get('TXIM'))
        used = (len(indices) * bpp + 7) // 8
        px[:used] = bytes(used)
        for k, v in enumerate(indices):
            if not 0 <= v < 1 << bpp:
                raise ValueError(f'palette index {v} does not fit format {self.fmt} ({1 << bpp} colours)')
            px[k * bpp // 8] |= v << k * bpp % 8
        self.set('TXIM', bytes(px))

    def encode(self, rgba, nearest=False, palette=None):
        """Write new pixels (row-major RGBA, same size). palette: optional new palette (same number of colours)."""
        w, h = self.width, self.height
        if len(rgba) != w * h:
            raise ValueError(f'image must be {w}x{h} (the texture size)')
        old_rgba, old_vals = self.decode()
        if palette is not None:
            if len(palette) != len(self.palette):
                raise ValueError('palette must keep its number of colours')
            self.set('TXPL', b''.join(struct.pack('<H', to555(c)) for c in palette))
            old_rgba, _ = self.decode()          # same stored values, new colours
        pal = self.palette
        fmt = self.fmt
        if fmt == 5:
            return self._encode4x4(rgba, old_rgba, old_vals, nearest)
        out_vals = list(old_vals)
        if fmt in (2, 3, 4):
            n = 1 << BPP[fmt]
            m = ColorMatcher(pal[:n], nearest, {0} if self.color0_transparent else None)
            for k, c in enumerate(rgba):
                if c != old_rgba[k] and not (c[3] < 128 and old_rgba[k][3] == 0):
                    out_vals[k] = m.index(c)
            bpp = BPP[fmt]
            per = 8 // bpp
            px = bytearray(len(self.get('TXIM')))
            for k, v in enumerate(out_vals):
                px[k // per] |= v << (bpp * (k % per))
        elif fmt in (1, 6):
            bi = 5 if fmt == 1 else 3
            amax = (1 << (8 - bi)) - 1
            m = ColorMatcher(pal[:1 << bi], nearest)
            for k, c in enumerate(rgba):
                if c != old_rgba[k]:
                    a = (c[3] * amax + 127) // 255
                    out_vals[k] = (a << bi) | (m.index(c[:3] + (255,)) if a else 0)
            px = bytearray(self.get('TXIM'))
            px[:len(out_vals)] = bytes(out_vals)
        else:
            for k, c in enumerate(rgba):
                if c != old_rgba[k]:
                    out_vals[k] = to555(c) | (0x8000 if c[3] >= 128 else 0)
            px = bytearray(self.get('TXIM'))
            for k, v in enumerate(out_vals):
                struct.pack_into('<H', px, 2 * k, v)
        self.set('TXIM', bytes(px))

    def _encode4x4(self, rgba, old_rgba, blocks, nearest):
        """Blocks with unchanged pixels keep their data. A changed block gets the best (palette base, mode) among the
        palette positions near its colours; interpolated colours (modes 1 and 3) count. The palette is not changed."""
        w = self.width
        pal = self.palette
        npal = len(pal)
        bw = w // 4
        px, idx = bytearray(self.get('TXIM')), bytearray(self.get('TX4I'))
        near_cache = {}

        def near(c, k=3):
            r = near_cache.get(c)
            if r is None:
                r = sorted(range(npal), key=lambda i: _dist(pal[i][:3], c))[:k]
                near_cache[c] = r
            return r
        colour_cache = {}

        def block_cols(ent):
            r = colour_cache.get(ent)
            if r is None:
                r = colour_cache[ent] = self._block_colors(ent, lambda i: pal[i] if i < npal else (255, 0, 255, 255))
            return r
        # entries of the original blocks that draw each colour (interpolated colours exist only there)
        seen = {}
        for _, e in blocks:
            for c in block_cols(e):
                if c[3]:
                    s_ = seen.setdefault(c[:3], [])
                    if len(s_) < 48 and e not in s_:
                        s_.append(e)
        changed = 0
        for blk, (bits, e) in enumerate(blocks):
            bx, by = blk % bw * 4, blk // bw * 4
            pos = [(by + t // 4) * w + bx + t % 4 for t in range(16)]
            if all(rgba[p] == old_rgba[p] for p in pos):
                continue
            changed += 1
            target = [rgba[p] for p in pos]
            distinct = {(c[:3] if c[3] >= 128 else None) for c in target}
            cand = {e & 0x3FFF}
            for c in distinct:
                if c is None:
                    continue
                cand.update(x & 0x3FFF for x in seen.get(c, ()))
                for i in near(c):
                    for b in range(max(0, i - 3), i + 1):
                        if b % 2 == 0:
                            cand.add(b // 2)
            best = None
            for base in sorted(cand):
                for mode in range(4):
                    if base * 2 + (3 if mode == 2 else 2 if mode == 0 else 1) >= npal:
                        continue
                    ent = base | mode << 14
                    cols = block_cols(ent)
                    choice, err = {}, 0
                    for c in distinct:
                        if c is None:
                            opts = [j for j in range(4) if cols[j][3] == 0]
                            if not opts:
                                err += 10 ** 6
                                choice[c] = 0
                            else:
                                choice[c] = opts[0]
                            continue
                        j = min((j for j in range(4) if cols[j][3]), key=lambda j: _dist(cols[j][:3], c))
                        choice[c] = j
                        err += _dist(cols[j][:3], c) * sum(1 for t in target if t[3] >= 128 and t[:3] == c)
                    if best is None or err < best[0]:
                        best = (err, ent, choice)
                if best[0] == 0:
                    break
            if best[0] and not nearest:
                raise ValueError(f'4x4 block at ({bx},{by}) cannot be drawn exactly with the palette '
                                 f'(error {best[0]}); use colours of the original image or nearest=True')
            code = 0
            for t, c in enumerate(target):
                code |= best[2][c[:3] if c[3] >= 128 else None] << (2 * t)
            struct.pack_into('<I', px, 4 * blk, code)
            struct.pack_into('<H', idx, 2 * blk, best[1])
        self.set('TXIM', bytes(px))
        self.set('TX4I', bytes(idx))
        return changed


# --------------------------------------------------------------------------------------------------- Nitro 2D
class Nitro:
    """Generic Nitro file (RGCN/RCSN/RLCN): header + sections, in an optional NCPS wrapper."""

    def __init__(self, data: bytes):
        self.raw = data
        d, self.packed = _unwrap(data)
        self.magic = d[:4]
        self.head = bytearray(d[:struct.unpack_from('<H', d, 12)[0]])
        n = struct.unpack_from('<H', d, 14)[0]
        self.sections, i = [], len(self.head)
        for _ in range(n):
            tag, size = struct.unpack_from('<4sI', d, i)
            self.sections.append([tag, bytearray(d[i + 8:i + size])])
            i += size
        self.tail = d[i:]

    def section(self, name):
        for tag, body in self.sections:
            if tag[::-1] == name.encode():
                return body
        raise KeyError(name)

    def build(self) -> bytes:
        body = b''.join(tag + struct.pack('<I', 8 + len(b)) + bytes(b) for tag, b in self.sections)
        head = bytearray(self.head)
        struct.pack_into('<I', head, 8, len(head) + len(body) + len(self.tail))
        d = bytes(head) + body + self.tail
        return self.raw if d == _unwrap(self.raw)[0] else _wrap(d, self.packed)


class Nclr(Nitro):
    @property
    def colors(self):
        p = self.section('PLTT')
        size = struct.unpack_from('<I', p, 8)[0]
        return palette_of(bytes(p[16:16 + size]))

    @property
    def bpp(self):
        return 4 if struct.unpack_from('<I', self.section('PLTT'), 0)[0] == 3 else 8

    def set_colors(self, colors):
        p = self.section('PLTT')
        size = struct.unpack_from('<I', p, 8)[0]
        if len(colors) != size // 2:
            raise ValueError(f'palette has {size // 2} colours, got {len(colors)}')
        p[16:16 + size] = b''.join(struct.pack('<H', to555(c)) for c in colors)


class Ncgr(Nitro):
    def __init__(self, data):
        super().__init__(data)
        c = self.section('CHAR')
        self.th, self.tw, depth, _, self.linear = struct.unpack_from('<HHIII', c, 0)
        self.bpp = 4 if depth == 3 else 8
        size, off = struct.unpack_from('<II', c, 16)
        self.data_off = off
        pixels = bytes(c[off:off + size])
        self.tiles = []
        tb = 8 * self.bpp
        if self.linear:
            # linear (bitmap) graphics: rows of tw*8 pixels; cut into 8x8 tiles for a uniform view
            row = self.tw * 8
            vals = self._unpack(pixels)
            for ty in range(self.th):
                for tx in range(self.tw):
                    self.tiles.append([vals[(ty * 8 + y) * row + tx * 8 + x] for y in range(8) for x in range(8)])
        else:
            for t in range(len(pixels) // tb):
                self.tiles.append(self._unpack(pixels[t * tb:(t + 1) * tb]))

    def _unpack(self, b):
        if self.bpp == 8:
            return list(b)
        return [b[k // 2] >> (4 * (k % 2)) & 15 for k in range(len(b) * 2)]

    def _pack(self, vals):
        if self.bpp == 8:
            return bytes(vals)
        return bytes(vals[k] | vals[k + 1] << 4 for k in range(0, len(vals), 2))

    def set_tiles(self, tiles):
        if self.linear:
            if len(tiles) != self.tw * self.th:
                raise ValueError('a linear (bitmap) NCGR keeps its size')
            row = self.tw * 8
            vals = [0] * (row * self.th * 8)
            for t, tile in enumerate(tiles):
                tx, ty = t % self.tw, t // self.tw
                for p, v in enumerate(tile):
                    vals[(ty * 8 + p // 8) * row + tx * 8 + p % 8] = v
            pixels = self._pack(vals)
        else:
            if len(tiles) != len(self.tiles):
                if self.tw in (0, 0xFFFF):
                    pass
                else:
                    th = -(-len(tiles) // self.tw)
                    tiles = tiles + [[0] * 64] * (th * self.tw - len(tiles))
                    self.th = th
            pixels = b''.join(self._pack(t) for t in tiles)
        c = self.section('CHAR')
        struct.pack_into('<HH', c, 0, self.th, self.tw)
        struct.pack_into('<I', c, 16, len(pixels))
        c[self.data_off:] = pixels
        self.tiles = [list(t) for t in tiles]


class Nscr(Nitro):
    def __init__(self, data):
        super().__init__(data)
        s = self.section('SCRN')
        self.w, self.h, self.kind, size = struct.unpack_from('<HHII', s, 0)
        cells = (self.w // 8) * (self.h // 8)
        self.affine = size == cells and size != 2 * cells
        raw = bytes(s[12:12 + size])
        self.entries = list(raw) if self.affine else [v for (v,) in struct.iter_unpack('<H', raw)]

    def set_entries(self, entries):
        if len(entries) != len(self.entries):
            raise ValueError('the screen keeps its size')
        s = self.section('SCRN')
        raw = bytes(entries) if self.affine else b''.join(struct.pack('<H', e) for e in entries)
        s[12:12 + len(raw)] = raw
        self.entries = list(entries)


def _flip(tile, hf, vf):
    return [tile[(7 - p // 8 if vf else p // 8) * 8 + (7 - p % 8 if hf else p % 8)] for p in range(64)]


def render_screen(ncgr: Ncgr, colors, nscr: Nscr):
    """(rgba, palette indices) of a screen. Index = bank * 16 + value for 4 bpp; value 0 is transparent."""
    w, h = nscr.w, nscr.h
    cw = w // 8
    rgba = [(0, 0, 0, 0)] * (w * h)
    idx = [0] * (w * h)
    for k, e in enumerate(nscr.entries):
        t, hf, vf, pb = (e, 0, 0, 0) if nscr.affine else (e & 0x3FF, e >> 10 & 1, e >> 11 & 1, e >> 12)
        if t >= len(ncgr.tiles):
            continue
        tile = _flip(ncgr.tiles[t], hf, vf)
        x0, y0 = k % cw * 8, k // cw * 8
        for p, v in enumerate(tile):
            i = pb * 16 + v if ncgr.bpp == 4 else v
            pos = (y0 + p // 8) * w + x0 + p % 8
            idx[pos] = i
            rgba[pos] = (colors[i] if i < len(colors) else (255, 0, 255, 255)) if v else (0, 0, 0, 0)
    return rgba, idx


def import_screens(ncgr: Ncgr, colors, screens, nearest=False, max_tiles=1024):
    """Rewrite the tiles and maps of every screen that uses this tile set.
    screens = [(Nscr, new rgba or None for unchanged)]. Original tiles stay at their indices (other screens and
    code may use them); a changed cell first keeps its original map entry if it still draws the same, then reuses
    any equal tile (with flips and, for 4 bpp, any palette bank), else a new tile is appended.
    Appending tiles makes the NCGR larger: whether the game's video memory slot has room for it is NOT verified
    (check in game). Returns {'tiles_before', 'tiles_after', 'cells_changed'}."""
    tiles = [list(t) for t in ncgr.tiles]
    beyond = max((e if s.affine else e & 0x3FF) for s, _ in screens for e in s.entries) if screens else -1
    # A screen that uses tile numbers past the end of this tile set also shows tiles loaded after it in video
    # memory (another file): appending tiles here would overwrite those. Then only existing tiles may be reused.
    can_append = beyond < len(tiles)
    index = {}

    def key_variants(tile):
        for hf in (0, 1):
            for vf in (0, 1):
                yield tuple(_flip(tile, hf, vf)), hf, vf
    for t, tile in enumerate(tiles):
        for k, hf, vf in key_variants(tile):
            index.setdefault(k, (t, hf, vf))
    changed = 0
    results = []
    for nscr, new in screens:
        old_rgba, old_idx = render_screen(ncgr, colors, nscr)
        if new is None:
            results.append(None)
            continue
        if len(new) != nscr.w * nscr.h:
            raise ValueError(f'screen image must be {nscr.w}x{nscr.h}')
        m = ColorMatcher(colors[:256], nearest, {0})       # 8 bpp: index 0 is transparent
        entries = list(nscr.entries)
        cw = nscr.w // 8
        for k, e in enumerate(entries):
            x0, y0 = k % cw * 8, k // cw * 8
            pos = [(y0 + p // 8) * nscr.w + x0 + p % 8 for p in range(64)]
            if all(new[p] == old_rgba[p] for p in pos):
                continue
            changed += 1
            opaque = [new[p] for p in pos if new[p][3] >= 128]
            if ncgr.bpp == 4:
                bank = None
                for b in range(len(colors) // 16 or 1):
                    sub = ColorMatcher(colors[b * 16:b * 16 + 16], False, {0})
                    try:
                        [sub.index(c) for c in opaque]
                        bank = b
                        break
                    except ValueError:
                        continue
                if bank is None:
                    if not nearest:
                        raise ValueError(f'cell ({x0},{y0}) of a {nscr.w}x{nscr.h} screen: its colours are not all in '
                                         f'one 16-colour palette bank')
                    bank = (e >> 12) if not nscr.affine else 0
                sub = ColorMatcher(colors[bank * 16:bank * 16 + 16], nearest, {0})
                tile = [sub.index(new[p]) if new[p][3] >= 128 else 0 for p in pos]
            else:
                bank = 0
                tile = [m.index(new[p]) if new[p][3] >= 128 else 0 for p in pos]
            hit = index.get(tuple(tile))
            if hit is None:
                if not can_append:
                    raise ValueError(f'cell ({x0},{y0}) needs a new tile, but a screen of this tile set uses tile '
                                     f'{beyond} past its end ({len(ncgr.tiles)} tiles): another tile set follows it in '
                                     f'video memory. Redraw using existing tiles only, or edit that other tile set')
                if len(tiles) >= max_tiles:
                    raise ValueError(f'more than {max_tiles} tiles needed')
                tiles.append(tile)
                for kk, hf, vf in key_variants(tile):
                    index.setdefault(kk, (len(tiles) - 1, hf, vf))
                hit = (len(tiles) - 1, 0, 0)
            t, hf, vf = hit
            if nscr.affine:
                if hf or vf or t > 255:
                    raise ValueError('affine screens cannot flip tiles or use more than 256 tiles')
                entries[k] = t
            else:
                entries[k] = t | hf << 10 | vf << 11 | bank << 12
        results.append(entries)
    before = len(ncgr.tiles)
    if len(tiles) != before:
        ncgr.set_tiles(tiles)
    for (nscr, _), entries in zip(screens, results):
        if entries is not None:
            nscr.set_entries(entries)
    return dict(tiles_before=before, tiles_after=len(ncgr.tiles), cells_changed=changed)


def import_tiles(ncgr: Ncgr, colors, rgba, width, bank=0, nearest=False):
    """A tile sheet (as exported without a screen: tiles in rows of width/8) back into the NCGR, same tile count."""
    cols = width // 8
    n = len(ncgr.tiles)
    tiles = []
    base = bank * 16 if ncgr.bpp == 4 else 0
    m = ColorMatcher(colors[base:base + (16 if ncgr.bpp == 4 else 256)], nearest, {0})
    for t in range(n):
        x0, y0 = t % cols * 8, t // cols * 8
        tiles.append([m.index(rgba[(y0 + p // 8) * width + x0 + p % 8]) if rgba[(y0 + p // 8) * width + x0 + p % 8][3] >= 128
                      else 0 for p in range(64)])
    old = [list(t) for t in ncgr.tiles]
    tiles = [o if _sheet_same(o, tiles[k], colors, base) else tiles[k] for k, o in enumerate(old)]
    ncgr.set_tiles(tiles)


def _sheet_same(old, new, colors, base):
    return all((o == 0 and n == 0) or (o and n and colors[base + o][:3] == colors[base + n][:3]) for o, n in zip(old, new))


def render_tiles(ncgr: Ncgr, colors, width_tiles=32, bank=0):
    n = len(ncgr.tiles)
    w, h = width_tiles * 8, max(1, -(-n // width_tiles)) * 8
    rgba, idx = [(0, 0, 0, 0)] * (w * h), [0] * (w * h)
    base = bank * 16 if ncgr.bpp == 4 else 0
    for t, tile in enumerate(ncgr.tiles):
        x0, y0 = t % width_tiles * 8, t // width_tiles * 8
        for p, v in enumerate(tile):
            pos = (y0 + p // 8) * w + x0 + p % 8
            idx[pos] = base + v
            rgba[pos] = colors[base + v] if v and base + v < len(colors) else (0, 0, 0, 0)
    return w, h, rgba, idx
