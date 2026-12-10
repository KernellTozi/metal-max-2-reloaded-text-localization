"""Synthetic tests of the rebuild toolkit. No game data: every fixture is built here.

Run from the tools folder:  python -X utf8 -B -m unittest discover -s testes -v
"""
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kit import lz, nftr, pak, patch, textfmt as F, translation as T   # noqa: E402
from textdoc.compressao import blz                                    # noqa: E402

U = 'utf-16le'
JP = '\u3053\u3093\u306b\u3061\u306f'     # a Japanese greeting, written as escapes
CODES = r'\$[A-Z_][0-9A-Z]|@w[0-9]+|%[0-9]*d'


def pool(*ss):
    return b''.join(s.encode(U) + b'\0\0' for s in ss)


def make_msg(groups, names=None, npct=None):
    """groups: [(key, [pages])] (a page '' = extra NUL)."""
    text, tcrc = bytearray(), bytearray()
    for key, pages in groups:
        tcrc += struct.pack('<II', key, len(text))
        text += pool(*pages)
    out = b'TCRC' + struct.pack('<I', len(tcrc)) + tcrc + b'TEXT' + struct.pack('<I', len(text)) + text
    if names is not None:
        nb = pool(*names)
        out += b'NPCT' + struct.pack('<I', len(npct)) + npct + b'NAME' + struct.pack('<I', len(nb)) + nb
    return out


def npct_rec(name_off, text_off, label=b'NPC_A'):
    return struct.pack('<II', name_off, 7) + label.ljust(16, b'\0') + struct.pack('<II', text_off, name_off)


class Msg(unittest.TestCase):
    def setUp(self):
        names = ['', 'Bob', 'Ana']
        g = [(0xAAAA0001, ['Hello', 'Second page', '']), (0xAAAA0002, ['Bye $_1', ''])]
        # text offset of group 2 = 2*(5+1) + 2*(11+1) + 2 = 38
        self.d = make_msg(g, names, npct_rec(2, 38) + npct_rec(10, 0))

    def test_keys_and_identity(self):
        s = F.msg_strings(self.d)
        self.assertEqual(s['AAAA0001:p0'], 'Hello')
        self.assertEqual(s['AAAA0001:p1'], 'Second page')
        self.assertEqual(s['AAAA0002:p0'], 'Bye $_1')
        self.assertEqual(s['NAME@2'], 'Bob')
        self.assertEqual(F.msg_rebuild(self.d, {})[0], self.d)

    def test_longer_text_and_names_move_references(self):
        new, _ = F.msg_rebuild(self.d, {'AAAA0001:p0': 'Olá, aventureiro!\nLinha 2', 'NAME@2': 'Roberto'})
        s = F.msg_strings(new)
        self.assertEqual(s['AAAA0001:p0'], 'Olá, aventureiro!\nLinha 2')
        self.assertEqual(s['AAAA0002:p0'], 'Bye $_1')
        sec, _ = F._msg_sections(new)
        n0, = struct.unpack_from('<I', sec[b'NPCT'], 0)
        t24, = struct.unpack_from('<I', sec[b'NPCT'], 24)
        self.assertEqual(F._split_pool(sec[b'NAME'][n0:])[0], 'Roberto')
        self.assertEqual(F._split_pool(sec[b'TEXT'][t24:])[0], 'Bye $_1')
        n1, = struct.unpack_from('<I', sec[b'NPCT'], 32)
        self.assertEqual(F._split_pool(sec[b'NAME'][n1:])[0], 'Ana')

    def test_errors(self):
        with self.assertRaises(F.FormatError):
            F.msg_rebuild(self.d, {'AAAA0001:p0': ''})            # would delete a page
        with self.assertRaises(F.FormatError):
            F.msg_rebuild(self.d, {'FFFFFFFF:p0': 'x'})           # unknown key
        with self.assertRaises(F.FormatError):
            F.msg_rebuild(self.d, {'AAAA0001:p0': 'a\0b'})        # NUL inside
        with self.assertRaises(F.FormatError):
            F.msg_strings(self.d[:-3])                             # truncated file


class Nam(unittest.TestCase):
    def setUp(self):
        self.d = pool('', 'Sword', 'Shield', 'Helmet')

    def test_identity_and_keys(self):
        self.assertEqual(F.nam_strings(self.d), {'c1': 'Sword', 'c7': 'Shield', 'c14': 'Helmet'})
        self.assertEqual(F.nam_rebuild(self.d, {})[0], self.d)

    def test_in_place_and_append(self):
        refs = {2, 14, 28}
        new, rep = F.nam_rebuild(self.d, {'c1': 'Gun', 'c7': 'Escudo grande'}, referenced=refs)
        self.assertEqual(new[2:14], 'Gun'.encode(U) + b'\0' * 6)
        self.assertIn(14, rep['moved'])
        at = rep['moved'][14]
        self.assertEqual(F._split_pool(new[at:])[0], 'Escudo grande')
        self.assertEqual(new[14:26], 'Shield'.encode(U))                 # old slot kept

    def test_unreferenced_string_cannot_grow(self):
        with self.assertRaises(F.FormatError):
            F.nam_rebuild(self.d, {'c7': 'Escudo grande'}, referenced={2})
        new, _ = F.nam_rebuild(self.d, {'c7': 'Esc'}, referenced={2})     # shorter: space padding
        self.assertEqual(F._split_pool(new[14:])[0], 'Esc   ')

    def test_repack_when_append_overflows(self):
        refs = {2, 14, 28}
        new, rep = F.nam_rebuild(self.d, {'c1': 'Espadas'}, referenced=refs, max_start=41)
        self.assertTrue(rep['strategy'].startswith('repack'))
        self.assertEqual(F._split_pool(new), ['', 'Espadas', 'Shield', 'Helmet'])


    def test_no_repack_when_a_field_is_disputed(self):
        with self.assertRaises(F.FormatError):
            F.nam_rebuild(self.d, {'c1': 'Espadas'}, referenced={2, 14, 28}, max_start=41, allow_repack=False)


class SetArrStaffNutBanner(unittest.TestCase):
    def test_set(self):
        body = pool('Desc A', 'Desc B')
        d = b'SETU' + struct.pack('<I', 3) + struct.pack('<3I', 20, 0, 34) + body + b'/* trailer */'
        self.assertEqual(F.setu_strings(d), {'0': 'Desc A', '2': 'Desc B'})
        self.assertEqual(F.setu_rebuild(d, {})[0], d)
        new, _ = F.setu_rebuild(d, {'0': 'Descrição muito maior'})
        self.assertEqual(F.setu_strings(new), {'0': 'Descrição muito maior', '2': 'Desc B'})
        self.assertTrue(new.endswith(b'/* trailer */'))

    def test_name_arr(self):
        p = pool('Town', 'Ville')
        d = struct.pack('<I', 2) + struct.pack('<II', 0x1111, 0) + struct.pack('<II', 0x2222, 5) + p
        self.assertEqual(F.arrn_strings(d), {'00001111': 'Town', '00002222': 'Ville'})
        self.assertEqual(F.arrn_rebuild(d, {})[0], d)
        new, _ = F.arrn_rebuild(d, {'00001111': 'Cidade'})
        self.assertEqual(F.arrn_strings(new), {'00001111': 'Cidade', '00002222': 'Ville'})

    def test_staff(self):
        n = 1
        poolb = pool('Director', 'Someone', '')
        base = 2 + 14 * n
        d = struct.pack('<H', n) + struct.pack('<7H', 1, base, base + 18, base + 34, base + 34, base + 34, base + 34) + poolb
        self.assertEqual(F.staff_rebuild(d, {})[0], d)
        new, _ = F.staff_rebuild(d, {'0.0': 'Direção'})
        self.assertEqual(F.staff_strings(new)['0.0'], 'Direção')
        self.assertEqual(F.staff_strings(new)['0.1'], 'Someone')

    def test_nut(self):
        lit = lambda b: F.OT_STRING + struct.pack('<I', len(b)) + b
        d = b'\xfa\xfaRIQS' + b'\0' * 4 + lit(b'main') + lit(JP.encode('cp932')) + lit(b'x') + b'END'
        self.assertEqual(F.nut_strings(d), {'L1': JP})
        self.assertEqual(F.nut_rebuild(d, {})[0], d)
        new, _ = F.nut_rebuild(d, {'L1': 'Hello there'})
        self.assertEqual([r for _, _, r in F._nut_literals(new)], [b'main', b'Hello there', b'x'])
        with self.assertRaises(F.FormatError):
            F.nut_rebuild(d, {'L1': 'Olá'})                       # 'á' is not Shift-JIS
        with self.assertRaises(F.FormatError):
            F.nut_rebuild(d, {'L1': 'x'}, protected_crc={zlib.crc32(JP.encode('cp932'))})

    def test_banner(self):
        d = bytearray(0x840)
        d[0] = 1
        d[0x240:0x240 + 8] = 'Game'.encode(U)
        new, _ = F.banner_rebuild(bytes(d), {'titulo_japones': 'Jogo\nSub'})
        self.assertEqual(F.banner_strings(new)['titulo_japones'], 'Jogo\nSub')
        self.assertEqual(struct.unpack_from('<H', new, 2)[0], F._crc16(new[0x20:0x840]))
        with self.assertRaises(F.FormatError):
            F.banner_rebuild(bytes(d), {'titulo_japones': 'x' * 200})

    def test_exe_fixed_slot(self):
        d = b'\x01\x02' + 'Attack'.encode(U) + b'\0\0' + b'\xff' * 4
        new, _ = F.exe_rebuild(d, {'k': (2, 'Attack', 'utf-16le')}, {'k': 'Ataca'})
        self.assertEqual(new, b'\x01\x02' + 'Ataca'.encode(U) + b'\0\0' + b'\0\0' + b'\xff' * 4)
        with self.assertRaises(F.FormatError):
            F.exe_rebuild(d, {'k': (2, 'Attack', 'utf-16le')}, {'k': 'Atacar já'})


class Compression(unittest.TestCase):
    def test_lz11_ncps(self):
        for data in (b'', b'a', b'abcabcabcabc' * 50, bytes(range(256)) * 20, 'Olá mundo! '.encode(U) * 300):
            self.assertEqual(lz.unpack_ncps(lz.pack_ncps(data)), data)

    def test_blz_exact_size(self):
        img = bytes(range(256)) * 16 + ('texto de teste ' * 400).encode(U)
        toks, _ = lz._blz_tokens(img, 0x100)
        # the smallest total the compressor can reach, then a slightly larger exact target
        full = lz.compress_blz_exact(img, len(img), 0x100)
        self.assertEqual(len(full), len(img))
        self.assertEqual(blz(full), img)
        self.assertEqual(full[:0x100], img[:0x100])
        with self.assertRaises(ValueError):
            lz.compress_blz_exact(img, 64, 0x100)                     # cannot fit


class Pak(unittest.TestCase):
    def make(self, members):
        n = len(members)
        tab = 8
        data_start = (tab + 8 * n + 0x1F) & ~0x1F
        out = bytearray(struct.pack('<HHHH', n, tab, 0, 0) + b'\0' * (data_start - 8))
        offs = []
        for m in members:
            out += b'\0' * (-len(out) % 0x20)
            offs.append(len(out))
            out += m
        out += b'\0' * (-len(out) % 0x20)
        for i, (m, o) in enumerate(zip(members, offs)):
            struct.pack_into('<II', out, tab + 8 * i, len(m), o)
        return bytes(out)

    def test_identity_and_growth(self):
        d = self.make([b'A' * 40, b'', b'C' * 7])
        self.assertEqual(pak.rebuild(d, {}), d)
        new = pak.rebuild(d, {0: b'X' * 100, 1: b'new member'})
        ms = pak.members(new)
        self.assertEqual(new[ms[0]['offset']:ms[0]['offset'] + ms[0]['size']], b'X' * 100)
        self.assertEqual(new[ms[1]['offset']:ms[1]['offset'] + ms[1]['size']], b'new member')
        self.assertEqual(new[ms[2]['offset']:ms[2]['offset'] + ms[2]['size']], b'C' * 7)
        with self.assertRaises(ValueError):
            pak.rebuild(d, {9: b'x'})
        with self.assertRaises(ValueError):
            pak.members(d[:6])


class Patches(unittest.TestCase):
    def test_bps_and_vcdiff(self):
        import random
        rnd = random.Random(7)
        src = bytes(rnd.getrandbits(8) for _ in range(20000))
        dst = src[:500] + b'changed' + src[507:15000] + src[100:3000] + b'end'
        for make, apply in ((patch.make_bps, patch.apply_bps), (patch.make_vcdiff, patch.apply_vcdiff)):
            p = make(src, dst)
            self.assertEqual(apply(src, p), dst)
        with self.assertRaises(ValueError):
            patch.apply_bps(src[:-1] + b'x', patch.make_bps(src, dst))   # wrong source file


class Font(unittest.TestCase):
    def make_font(self):
        """1bpp 4x4 font with glyphs for 'A' (index 0) and 'e' (index 1), one direct CMAP block per char."""
        w = h = 4
        cell = 2
        glyphs = bytes([0b01101001, 0b11111001]) + bytes([0b01101111, 0b10000110])
        cglp = b'PLGC' + struct.pack('<I', 16 + len(glyphs)) + struct.pack('<BBHBBBB', w, h, cell, 0, 0, 1, 0) + glyphs
        cwdh = b'HDWC' + struct.pack('<IHHI', 16 + 8, 0, 1, 0) + bytes([0, 4, 5, 0, 4, 5]) + b'\0\0'
        def cmapb(lo, first, nxt):
            return b'PAMC' + struct.pack('<IHHHHI', 24, lo, lo, 0, 0, nxt) + struct.pack('<HH', first, 0)
        finf_size = 0x20
        pos_finf, pos_cglp = 16, 16 + finf_size
        pos_cwdh = pos_cglp + len(cglp)
        pos_c1 = pos_cwdh + len(cwdh)
        pos_c2 = pos_c1 + 24
        finf = b'FNIF' + struct.pack('<IBBHBBBBIII', finf_size, 0, 4, 0, 0, 0, 0, 0, pos_cglp + 8, pos_cwdh + 8, pos_c1 + 8) + b'\0' * 4
        body = finf + cglp + cwdh + cmapb(ord('A'), 0, pos_c2 + 8) + cmapb(ord('e'), 1, 0)
        head = b'RTFN' + struct.pack('<HHIHH', 0xFEFF, 0x0100, 16 + len(body), 16, 5)
        return head + body

    def test_add_glyph(self):
        d = self.make_font()
        self.assertEqual(nftr.reachable(d), {ord('A'), ord('e')})
        new = nftr.add_glyphs(d, {'é': dict(rows=['.1..', '.11.', '1...', '.11.'], left=0, width=4, advance=5)})
        self.assertEqual(nftr.lookup(new, ord('é')), 2)
        self.assertEqual(nftr.lookup(new, ord('A')), 0)
        self.assertEqual(nftr.decode_glyph(new, 2)[0], [0, 1, 0, 0])
        with self.assertRaises(ValueError):
            nftr.add_glyphs(d, {'x': dict(rows=['..'], left=0, width=2, advance=3)})


class Translation(unittest.TestCase):
    def test_po_reader_and_checks(self):
        po = '''msgid ""
msgstr ""
"X-Origem: pak\\n"
"X-Arquivo: a/b.MSG\\n"

msgctxt "AAAA0001:p0"
msgid "Hello $_1"
msgstr ""
"Olá $_1\\n"
"linha 2"

#, fuzzy
msgctxt "AAAA0001:p1"
msgid "Skip"
msgstr "Pulado"

msgctxt "AAAA0002:p0"
msgid "Bye"
msgstr ""
'''
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'x.po'
            p.write_text(po, encoding='utf-8')
            e = T.read_po(p)
        self.assertEqual(e, [('pak', 'a/b.MSG', 'AAAA0001:p0', 'Hello $_1', 'Olá $_1\nlinha 2')])
        recs = {'pak/a/b.MSG': {'AAAA0001:p0': dict(texto='Hello $_1', info={})}}
        self.assertEqual([x for x in T.check(e, recs, CODES) if x[0] == 'error'], [])
        bad = [('pak', 'a/b.MSG', 'AAAA0001:p0', 'Hello $_1', 'Olá'),          # code lost
               ('pak', 'a/b.MSG', 'ZZZ:p0', None, 'x')]                         # unknown key
        errs = [x for x in T.check(bad, recs, CODES) if x[0] == 'error']
        self.assertEqual(len(errs), 2)
        fonts = {'f': {ord(c) for c in 'Hel $_1'}}
        errs = [x for x in T.check(e, recs, CODES, fonts) if x[0] == 'error']
        self.assertTrue(any('missing from every game font' in x[3] for x in errs))


if __name__ == '__main__':
    unittest.main()
