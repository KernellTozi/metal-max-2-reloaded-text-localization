"""Synthetic tests of defects that a complete translation built with these tools brought to light. No game data.

Run from the tools folder:  python -X utf8 -B -m unittest discover -s testes -v
"""
import collections
import importlib
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from comum import L, P                                        # noqa: E402
from kit import codes as C, exepack as X, gfx, lz, png, widths      # noqa: E402
from kit.exerefs import Program                               # noqa: E402
from kit.rombuild import Build                                # noqa: E402
from textdoc import varredura as V                            # noqa: E402
from test_exepack import image                                # noqa: E402
from test_graphics import PAL16, make_tex, pal_bytes          # noqa: E402
from test_patches import make_rom                             # noqa: E402

BASE, KEY = 0x02000000, 'rom/sys/arm9.bin'
KANA = '\u3053\u3093\u306b\u3061\u306f'


class Codes(unittest.TestCase):
    def test_step_back_is_a_free_number(self):
        a, b = 'Yes@x012No', 'Certainly@x054No'
        self.assertEqual([p.control for p in C.parse(a)], [p.control for p in C.parse(b)])
        self.assertEqual(len(C.step_changes(a, b)), 1)
        self.assertIn('kept', C.step_changes(a, 'Certainly@x012No')[0])
        self.assertEqual(C.step_changes(a, a), [])
        self.assertNotEqual([p.control for p in C.parse(a)], [p.control for p in C.parse('CertainlyNo')])   # not removable

    def test_ascii_percent(self):
        self.assertIsNone(C.percent_changes('HP %d', '%d HP'))
        self.assertIn('U+FF05', C.percent_changes(KANA, '50% off'))
        self.assertIsNone(C.percent_changes(KANA, '50\uff05 off'))


class Widths(unittest.TestCase):
    """The drawing rule of the program: a gap after every character, and a fixed step for the space."""
    def setUp(self):
        class Fake(widths.Font):
            def __init__(self, data):
                self.widest = 12

            def advance(self, code):
                return {0x20: 3, 0x3000: 12}.get(code, 5 if code < 0x80 else 12)
        m = mock.patch.object(widths, 'Font', Fake)
        m.start()
        self.addCleanup(m.stop)

    def checker(self, draw, text='\u3042' * 4):
        self.rec = dict(texto=text, chave='0')
        return widths.Checker({'F': b''}, [('g', lambda f, r: True, 'F', 'error', draw)], {'f': {'0': self.rec}})

    def test_gap_and_space(self):
        ck = self.checker(dict(gap=1, space=6))
        self.assertEqual(ck.limits['g', 'F'], 4 * 13 - 1)                  # nothing is drawn after the last one
        self.assertEqual([w for _, _, w, _ in ck.measure(('g', 'F'), 'ab c')], [6 + 6 + 6 + 5])
        self.assertEqual(self.checker(None).limits['g', 'F'], 4 * 12)

    def test_rules_with_three_and_four_elements(self):
        for rule in (('g', lambda f, r: True, 'F'), ('g', lambda f, r: True, 'F', 'warning')):
            ck = widths.Checker({'F': b''}, [rule], {'f': {'0': dict(texto='ab', chave='0')}})
            self.assertEqual(ck.levels['g', 'F'], (*rule, 'error')[3])

    def test_window(self):
        ck = self.checker(dict(gap=1, space=6, window=100), 'a' * 30)      # an original line wider than the window
        self.assertEqual(ck.limits['g', 'F'], 0)
        self.assertIn('the window', ck.check('f', self.rec, 'b' * 20)[0][1])


class Executable(unittest.TestCase):
    def setUp(self):
        self.data, self.recs = image(['Attack', 'Defend', 'Items'])
        self.key = list(self.recs)

    def program(self, code):
        """code = {offset: halfword}, placed before the pointer table at 0x100."""
        d = bytearray(self.data)
        for p, h in code.items():
            struct.pack_into('<H', d, p, h)
        return bytes(d), Program([(KEY, bytes(d), BASE)], {KEY: 0x200})

    def ldr(self, at, literal, reg=0):
        return {at: 0x4800 | reg << 8 | (literal - (at + 4 & ~3)) // 4}

    def test_literal_is_an_ordinary_pointer(self):
        _, prog = self.program({p: h for n in range(3) for p, h in self.ldr(0x20 + 2 * n, 0x100 + 4 * n).items()})
        a = self.recs[self.key[0]]['deslocamento']
        self.assertEqual(set(prog.kinds(BASE + a, 14)), {'direct'})

    def test_base_of_a_table_that_follows_the_string(self):
        load = self.ldr(0x20, 0x100)
        for offset, expected in ((4, {'direct'}), (0x40, {'direct', 'table_base'})):
            _, prog = self.program({**load, 0x22: 0x6800 | offset // 4 << 6 | 1})      # LDR r1, [r0, #offset]
            self.assertEqual(set(prog.kinds(BASE + 0x400, 14)), expected)
        _, prog = self.program({**load, 0x22: 0x4770, 0x24: 0x6800 | 16 << 6 | 1})     # another register in between
        self.assertIn('table_base', prog.kinds(BASE + 0x400, 14))
        _, prog = self.program({**load, 0x22: 0xE000, 0x24: 0x6800 | 16 << 6 | 1})     # a branch ends the search
        self.assertEqual(set(prog.kinds(BASE + 0x400, 14)), {'direct'})

    def test_word_that_no_instruction_loads(self):
        d, prog = self.program(self.ldr(0x20, 0x100))
        self.assertIn('code_word', prog.kinds(BASE + self.recs[self.key[1]]['deslocamento'], 14))
        # without the limit between code and data nothing can be said, and nothing changes
        self.assertEqual(set(Program([(KEY, d, BASE)]).kinds(BASE + self.recs[self.key[1]]['deslocamento'], 14)), {'direct'})

    def test_both_stop_the_move(self):
        code = {p: h for n in range(3) for p, h in self.ldr(0x20 + 8 * n, 0x100 + 4 * n).items()}
        d, _ = self.program(code)
        change = {self.key[0]: 'A longer one', self.key[1]: 'D', self.key[2]: 'I'}
        room = ({KEY: BASE}, {KEY: self.recs}, {KEY: change}, True)
        X.repack_program({KEY: d}, *room, code_end={KEY: 0x200})
        for extra, word in (({0x22: 0x6800 | 16 << 6 | 1}, 'table_base'), ({0x20: 0}, 'code_word')):
            d, _ = self.program({**code, **extra})
            with self.assertRaisesRegex(X.RepackError, word):
                X.repack_program({KEY: d}, *room, code_end={KEY: 0x200})

    def test_pointer_in_the_secure_area(self):
        change = {self.key[0]: 'A longer one', self.key[1]: 'D', self.key[2]: 'I'}
        for size, blocked in ((len(self.data), False), (0x8000, True)):     # an ARM9 is always larger than the area
            d = bytes(self.data) + bytes(size - len(self.data))
            args = ({KEY: d}, {KEY: BASE}, {KEY: self.recs}, {KEY: change}, True)
            if blocked:
                with self.assertRaisesRegex(X.RepackError, 'secure area'):
                    X.repack_program(*args)
            else:
                X.repack_program(*args)


class Reader(unittest.TestCase):
    def test_one_letter_words_checked_by_hand(self):
        d = bytearray(64) + '\u72ac\0'.encode('utf-16-le') + '\u5927\0'.encode('utf-16-le') + bytes(8)
        name = 'rom/sys/arm9.bin'
        with mock.patch.object(L, '_ponteiros', lambda g: {BASE + 64, BASE + 68}), mock.patch.object(P, 'EXE_RUIDO', {}), \
                mock.patch.object(P, 'EXE_ACEITAR', {}), mock.patch.object(P, 'EXE_ACEITAR_SJIS', {}, create=True), \
                mock.patch.object(P, 'EXE_CONFIRMADOS', {name: (64,)}, create=True):
            r = {x.deslocamento: x.info for x in L.ler_executavel('rom', 'sys/arm9.bin', bytes(d))}
        self.assertNotIn('suspeito', r[64])
        self.assertTrue(r[64]['revisado_a_mao'] and r[68]['suspeito'])

    def test_reviewed_offsets(self):
        d = bytearray(64) + 'HP'.encode('utf-16-le') + b'\0\0' + bytes(11) + 'C\u5e97'.encode('cp932') + bytes(16)
        name = 'rom/sys/arm9.bin'
        with mock.patch.object(L, '_ponteiros', lambda g: {BASE + 64, BASE + 81}), mock.patch.object(P, 'EXE_RUIDO', {}), \
                mock.patch.object(P, 'EXE_ACEITAR', {name: (64, len(d) + 8)}), \
                mock.patch.object(P, 'EXE_ACEITAR_SJIS', {name: (81,)}, create=True):
            r = {x.deslocamento: x for x in L.ler_executavel('rom', 'sys/arm9.bin', bytes(d))}
        self.assertEqual((r[64].texto, r[81].texto, r[81].info['codificacao']), ('HP', 'C\u5e97', 'shift_jis'))
        self.assertTrue(r[64].info['sem_japones'])
        self.assertNotIn('sem_japones', r[81].info)

    def test_pointed_text_out_of_the_export(self):
        d = bytearray(64) + (KANA + '\0').encode('utf-16-le') + 'gold\0'.encode('utf-16-le') + bytes(8)
        ptr = {BASE + 64: [('a', 0)], BASE + 76: [('a', 4)], BASE + 4: [('a', 8)]}
        out = V.apontados_fora([('a', bytes(d), BASE)], {'a': [(64, 76)]}, ptr)
        self.assertEqual([(i, t) for _, i, _, t, _ in out], [(76, 'gold')])


class NamReferences(unittest.TestCase):
    """Step 13: a field decided by hand is accepted only when the bytes prove it."""
    def run_rule(self, rule, tables, data, texts=('one', 'two', 'six')):
        g13 = importlib.import_module('13_referencias_nam')
        pool = '\0' + ''.join(t + '\0' for t in texts)
        pool = pool.encode('utf-16-le')
        m = {'x/P.NAM': dict(tables=[dict(t, file=KEY) for t in tables], ambiguous_fields=[f'{KEY}@0x12'])}
        with mock.patch.object(P, 'NAM_AJUSTES', {'x/P.NAM': [rule]}, create=True), \
                mock.patch.object(P, 'EXECUTAVEIS', {KEY: dict(base=BASE)}):
            done = g13.ajustar(m, {KEY: bytes(data)}, {'x/P.NAM': pool})
        return len(done), m['x/P.NAM']

    def test_start_of_a_contiguous_array(self):
        d = bytearray(0x40)
        struct.pack_into('<4H', d, 0x10, 0, 2, 10, 18)
        t = [dict(first=0x14, stride=2, count=2, width='u16', unit='byte')]
        n, m = self.run_rule(('add', KEY, 0x12, 1), t, d)
        self.assertEqual((n, m['tables'][0]['first'], m['tables'][0]['count'], m['ambiguous_fields']), (1, 0x12, 3, []))
        struct.pack_into('<H', d, 0x10, 2)                           # the field before it is not 0: not proved
        n, m = self.run_rule(('add', KEY, 0x12, 1), t, d)
        self.assertEqual((n, m['tables'][0]['first']), (0, 0x14))

    def test_first_record_of_a_table(self):
        d = bytearray(0x40)
        struct.pack_into('<2H', d, 0x10, 2, 10)                      # record 0 (6 bytes): name, then 10 = also a string start
        struct.pack_into('<H', d, 0x16, 10)
        t = [dict(first=0x16, stride=6, count=1, width='u16', unit='byte')]
        rule = ('own', KEY, 0x10, 1, 6)
        self.assertEqual(self.run_rule(rule, t, d)[0], 0)            # nothing in the program holds its address
        struct.pack_into('<I', d, 0, BASE + 0x10)
        n, m = self.run_rule(rule, t, d)
        self.assertEqual((n, m['tables'][0]['first'], m['tables'][0]['count']), (1, 0x10, 2))
        self.assertEqual(m['ambiguous_fields'], [])                  # 0x12 is another field of that record

    def test_table_that_runs_into_the_next_list(self):
        d = bytearray(0x80)
        struct.pack_into('<4H', d, 0x10, 2, 10, 18, 2)
        struct.pack_into('<16I', d, 0x16 + 2, *[2] * 16)
        t = [dict(first=0x10, stride=2, count=5, width='u16', unit='byte')]
        rule = ('drop_last', KEY, 0x10, 4, 0x18, 38)
        self.assertEqual(self.run_rule(rule, t, d)[0], 0)            # no pointer leads to the list
        struct.pack_into('<I', d, 0, BASE + 0x18)
        n, m = self.run_rule(rule, t, d)
        self.assertEqual((n, m['tables'][0]['count']), (1, 4))


class Graphics(unittest.TestCase):
    def test_compressed_chunk_of_the_same_size(self):
        """LZ11 that saves nothing: both sizes of the chunk are equal, and only its header tells it is compressed."""
        for n in range(1, 40):                                       # find a drawing that compresses to its own size
            pixels = bytes((k * 7919 >> 3) % 256 for k in range(n)) + bytes(128 - n)
            if len(lz.compress_lz11(pixels)) == 128:
                break
        else:
            pixels = None
            for n in range(60, 128):
                p = bytes((k * k * 31 + k) % 256 for k in range(n)) + bytes(128 - n)
                if len(lz.compress_lz11(p)) == 128:
                    pixels = p
                    break
        self.assertIsNotNone(pixels)
        raw = make_tex(3, 16, 16, pixels, pal_bytes(PAL16), compress='lz11')
        t = gfx.Tex(raw)
        self.assertEqual(t.build(), raw)
        self.assertEqual(t.decode()[1], [n for b in pixels for n in (b & 15, b >> 4)])

    def test_palette_index_is_kept(self):
        """Two palette entries with the same colour: the index chosen in the PNG is the one that is stored."""
        g17 = importlib.import_module('17_graficos')
        pal = [(0, 0, 0), (0, 0, 0)] + PAL16[2:]
        t = gfx.Tex(make_tex(3, 8, 8, bytes(32), pal_bytes(pal)))
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'a.png'
            png.write_indexed(p, 8, 8, [1] * 64, [(*c[:3], 255) for c in t.palette])
            im = png.read(p)
        self.assertTrue(g17.by_index(t, im, None))
        t.encode_indices(im.indices)
        self.assertEqual(gfx.Tex(t.build()).decode()[1], [1] * 64)
        im.palette = im.palette[::-1]                                # an editor reordered it: colours are matched instead
        self.assertFalse(g17.by_index(t, im, None))


class Rom(unittest.TestCase):
    def test_only_files_may_grow_past_the_old_end(self):
        rom = make_rom({'a.txt': b'A' * 0x500, 'b.txt': b'B' * 0x100}, 0x1000)
        b = Build(rom)
        b.put('rom/a.txt', b'x' * 0x3000)
        new = b.result()
        self.assertGreater(len(new), len(rom))
        self.assertEqual(Build(new).get('rom/a.txt'), b'x' * 0x3000)


if __name__ == '__main__':
    unittest.main()
