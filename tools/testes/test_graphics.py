"""Synthetic tests of the graphics writer (kit/gfx.py) and the PNG reader/writer (kit/png.py). No game data.

Run from the tools folder:  python -X utf8 -B -m unittest discover -s testes -v
"""
import contextlib
import importlib
import io
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kit import gfx, lz, png   # noqa: E402

PAL16 = [(0, 0, 0), (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255), (8, 8, 8), (16, 16, 16), (24, 24, 24),
         (33, 33, 33), (41, 41, 41), (49, 49, 49), (57, 57, 57), (66, 66, 66), (74, 74, 74), (82, 82, 82), (90, 90, 90)]


def pal_bytes(cols):
    return b''.join(struct.pack('<H', gfx.to555(c + (255,))) for c in cols)


def chunk(tag, body, compress=None):
    if compress == 'lz11':
        stored = lz.compress_lz11(body)
    elif compress == 'rle':
        stored = lz.compress_rle(body)
    else:
        stored = body
    return b'CHNK' + struct.pack('<I4sI', len(body) if compress else 0, tag, len(stored)) + stored


def make_tex(fmt, w, h, pixels: bytes, pal, transparent=False, idx=None, compress=None):
    s = {8: 0, 16: 1, 32: 2, 64: 3, 128: 4, 256: 5}[w]
    param = fmt | s << 3 | (1 << 29 if transparent else 0)
    txif = struct.pack('<IIIIHHHH', param, len(pixels), len(idx or b''), len(pal), w, h, 1, 0)
    out = chunk(b'TXIF', txif) + chunk(b'TXIM', pixels, compress)
    if idx is not None:
        out += chunk(b'TX4I', idx)
    return out + chunk(b'TXPL', pal)


def nitro(magic, tag, body):
    sec = tag[::-1] + struct.pack('<I', 8 + len(body)) + body
    return magic + struct.pack('<HHIHH', 0xFEFF, 0x0101, 16 + len(sec), 16, 1) + sec


def make_ncgr(tiles, bpp=4, tw=2):
    data = b''.join(bytes(t[k] | t[k + 1] << 4 for k in range(0, 64, 2)) if bpp == 4 else bytes(t) for t in tiles)
    th = -(-len(tiles) // tw)
    body = struct.pack('<HHIIIII', th, tw, 3 if bpp == 4 else 4, 0, 0, len(data), 0x18) + data
    return nitro(b'RGCN', b'CHAR', body)


def make_nscr(w, h, entries):
    raw = b''.join(struct.pack('<H', e) for e in entries)
    return nitro(b'RCSN', b'SCRN', struct.pack('<HHII', w, h, 0, len(raw)) + raw)


def make_nclr(cols):
    raw = pal_bytes(cols)
    return nitro(b'RLCN', b'PLTT', struct.pack('<IIII', 3, 0, len(raw), 0x10) + raw)


class Png(unittest.TestCase):
    def test_indexed_and_rgba_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'a.png'
            pal = [c + (255,) for c in PAL16]
            pal[0] = (0, 0, 0, 0)
            idx = [(x + y) % 16 for y in range(5) for x in range(7)]
            png.write_indexed(p, 7, 5, idx, pal)
            im = png.read(p)
            self.assertEqual(im.indices, idx)
            self.assertEqual(im.rgba[0], (0, 0, 0, 0))
            rgba = [(x * 30, y * 40, 7, 255 if x else 0) for y in range(5) for x in range(7)]
            png.write_rgba(p, 7, 5, rgba)
            self.assertEqual(png.read(p).rgba, rgba)


class Textures(unittest.TestCase):
    def check_format(self, fmt, pixels, compress=None, idx=None):
        t0 = make_tex(fmt, 8, 4, pixels, pal_bytes(PAL16), transparent=True, idx=idx, compress=compress)
        t = gfx.Tex(t0)
        self.assertEqual(t.build(), t0)                      # identity
        rgba, _ = t.decode()
        t.encode(rgba)
        self.assertEqual(t.build(), t0)                      # unchanged pixels keep their stored values
        new = list(rgba)
        new[0], new[9] = gfx.rgb555(gfx.to555((0, 0, 255, 255))), gfx.rgb555(gfx.to555((0, 255, 0, 255)))
        t.encode(new)
        back, _ = gfx.Tex(t.build()).decode()
        self.assertEqual(back, new)
        with self.assertRaises(ValueError):
            gfx.Tex(t0).encode(rgba[:-1])                    # size is kept
        return t

    def test_palette_formats(self):
        self.check_format(2, bytes(range(8)))                # 4 colours, 2 bpp
        self.check_format(3, bytes(range(16)), compress='lz11')
        self.check_format(4, bytes(k % 16 for k in range(32)), compress='rle')

    def test_alpha_and_direct_formats(self):
        self.check_format(1, bytes((k % 8) << 5 | k % 16 for k in range(32)))   # A3I5
        self.check_format(6, bytes((k % 32) << 3 | k % 8 for k in range(32)))   # A5I3
        d = b''.join(struct.pack('<H', 0x8000 | k * 997 % 0x7FFF) for k in range(32))
        t = gfx.Tex(make_tex(7, 8, 4, d, b''))
        rgba, _ = t.decode()
        rgba[3] = (255, 0, 0, 255)
        t.encode(rgba)
        self.assertEqual(gfx.Tex(t.build()).decode()[0], rgba)

    def test_colour_not_in_palette(self):
        t = gfx.Tex(make_tex(3, 8, 4, bytes(range(16)), pal_bytes(PAL16)))
        rgba, _ = t.decode()
        rgba[5] = (200, 100, 50, 255)
        with self.assertRaises(ValueError):
            t.encode(rgba)
        t.encode(rgba, nearest=True)

    def test_4x4_compressed(self):
        # 8x4 texture = two 4x4 blocks; block 0 mode 2 (4 colours from base 0), block 1 mode 3 (interpolated)
        bits = struct.pack('<II', 0xE4E4E4E4, 0x1B1B1B1B)
        idx = struct.pack('<HH', 0 | 2 << 14, 2 | 3 << 14)
        t0 = make_tex(5, 8, 4, bits, pal_bytes(PAL16), idx=idx)
        t = gfx.Tex(t0)
        rgba, _ = t.decode()
        # swap the two blocks: interpolated colours of block 1 move to block 0
        new = list(rgba)
        for y in range(4):
            for x in range(4):
                new[y * 8 + x], new[y * 8 + x + 4] = rgba[y * 8 + x + 4], rgba[y * 8 + x]
        t.encode(new)
        self.assertEqual(gfx.Tex(t.build()).decode()[0], new)


class Screens(unittest.TestCase):
    def setUp(self):
        self.tiles = [[0] * 64, [1] * 64, [k % 2 + 1 for k in range(64)]]
        self.ncgr = make_ncgr(self.tiles)
        self.nscr = make_nscr(16, 16, [1, 2, 2 | 1 << 10, 0])
        self.cols = [c + (255,) for c in PAL16] * 2

    def test_identity_and_render(self):
        for raw, cls in ((self.ncgr, gfx.Ncgr), (self.nscr, gfx.Nscr), (make_nclr(PAL16), gfx.Nclr)):
            self.assertEqual(cls(raw).build(), raw)
            packed = lz.pack_ncps(raw)
            self.assertEqual(cls(packed).build(), packed)
        g, s = gfx.Ncgr(self.ncgr), gfx.Nscr(self.nscr)
        rgba, idx = gfx.render_screen(g, self.cols, s)
        self.assertEqual(rgba[0], self.cols[1])
        self.assertEqual(rgba[8 * 16 + 8], (0, 0, 0, 0))     # cell 3 = tile 0 = transparent

    def test_import_reuses_flips_and_appends(self):
        g, s = gfx.Ncgr(self.ncgr), gfx.Nscr(self.nscr)
        rgba, _ = gfx.render_screen(g, self.cols, s)
        new = list(rgba)
        for y in range(8):                          # cell 3 (bottom right) = tile 2 flipped vertically
            for x in range(8):
                new[(8 + y) * 16 + 8 + x] = self.cols[self.tiles[2][(7 - y) * 8 + x]]
        r = gfx.import_screens(g, self.cols, [(s, new)])
        self.assertEqual(r['tiles_after'], 3)                # reused with a flip, no new tile
        new[0] = self.cols[3]                                # a pixel that no tile has
        g2, s2 = gfx.Ncgr(self.ncgr), gfx.Nscr(self.nscr)
        r = gfx.import_screens(g2, self.cols, [(s2, new)])
        self.assertGreater(r['tiles_after'], 3)
        back, _ = gfx.render_screen(gfx.Ncgr(g2.build()), self.cols, gfx.Nscr(s2.build()))
        self.assertEqual(back, new)

    def test_refuses_appending_when_a_screen_reads_past_the_end(self):
        g = gfx.Ncgr(self.ncgr)
        other = gfx.Nscr(make_nscr(16, 16, [1, 5, 0, 0]))   # uses tile 5: another tile set follows in VRAM
        s = gfx.Nscr(self.nscr)
        rgba, _ = gfx.render_screen(g, self.cols, s)
        rgba[0] = self.cols[3]
        with self.assertRaises(ValueError):
            gfx.import_screens(g, self.cols, [(s, rgba), (other, None)])

    def test_palette_bank_and_sheet(self):
        g = gfx.Ncgr(self.ncgr)
        w, h, rgba, idx = gfx.render_tiles(g, self.cols, width_tiles=2)
        rgba[8] = self.cols[4]
        gfx.import_tiles(g, self.cols, rgba, w)
        self.assertEqual(g.tiles[1][0], 4)
        n = gfx.Nclr(make_nclr(PAL16))
        cols = n.colors
        cols[1] = (0, 0, 255, 255)
        n.set_colors(cols)
        self.assertEqual(gfx.Nclr(n.build()).colors[1], (0, 0, 255, 255))


class Step17(unittest.TestCase):
    """export -> edit -> import through the command, on a small made-up package."""
    KEY = 'pak/a.pak/'

    def setUp(self):
        self.g17 = importlib.import_module('17_graficos')
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        pack = self.dir / 'src/a.pak'
        pack.mkdir(parents=True)
        tiles = [[0] * 64, [1] * 64, [k % 3 for k in range(64)]]         # value 0 = transparent
        # the first colour of the palette is not black: the PNG keeps it for transparent pixels
        (pack / '000_S.NCLR').write_bytes(make_nclr([(0, 255, 0)] + PAL16[1:]))
        (pack / '001_S.NCGR').write_bytes(make_ncgr(tiles))
        (pack / '002_S.NSCR').write_bytes(make_nscr(16, 16, [1, 2, 2 | 1 << 10, 0]))
        for name, value in (('fontes', lambda: {'pak': self.dir / 'src'}), ('manifesto', lambda fs: {}),
                            ('proveniencia', lambda fs: {}),
                            ('similar', lambda name, names: names[0] if names else None)):
            m = mock.patch.object(self.g17, name, value)
            m.start()
            self.addCleanup(m.stop)
        self.assertEqual(self.run17('cmd_export', ['pak/*'], {'--to': self.dir / 'png'}), 0)

    def run17(self, command, args, opt):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = getattr(self.g17, command)(args, opt)
        self.out = out.getvalue()
        return code

    def paint(self, name, at, color):
        p = self.dir / 'png' / (self.KEY + name + '.png')
        im = png.read(p)
        im.rgba[at] = color + (255,)
        png.write_rgba(p, im.width, im.height, im.rgba)

    def imported(self):
        to = self.dir / 'new'
        code = self.run17('cmd_import', [str(self.dir / 'png')], {'--to': to})
        return code, sorted(p.name for p in to.rglob('*') if p.is_file() and p.suffix != '.json')

    def test_nothing_edited_rebuilds_nothing(self):
        self.assertEqual(self.imported(), (0, []))

    def test_edited_screen(self):
        self.paint('002_S.NSCR', 0, (255, 255, 255))
        self.assertEqual(self.imported(), (0, ['001_S.NCGR', '002_S.NSCR']))

    def test_edited_sheet_leaves_the_screens_alone(self):
        self.paint('001_S.NCGR', 8, (255, 255, 255))
        self.assertEqual(self.imported(), (0, ['001_S.NCGR']))

    def test_sheet_and_screen_both_edited_is_refused(self):
        self.paint('001_S.NCGR', 8, (255, 255, 255))
        self.paint('002_S.NSCR', 0, (255, 255, 255))
        self.assertEqual(self.imported(), (1, []))
        self.assertIn('both edited', self.out)


if __name__ == '__main__':
    unittest.main()
