"""Regression tests of the 2.1.1 consolidation round (E01-E10). Synthetic fixtures only: no game data.

Each test reproduces a defect that was confirmed in 2.1.0 and now checks the fix.
"""
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

from kit import codes as C, exepack as X, translation as T, widths as W   # noqa: E402
from kit.exerefs import Program                                            # noqa: E402

BASE = 0x02000000
KEY = 'rom/sys/arm9.bin'


def image(strings, start=0x400):
    """Pointer table at 0x100, then 4-aligned strings from `start`. strings = [(text, encoding)]."""
    data = bytearray(start)
    recs, pos = {}, start
    for n, (s, enc) in enumerate(strings):
        pos += -pos % 4
        codec, z = ('cp932', 1) if enc == 'shift_jis' else ('utf-16-le', 2)
        recs[f'0x{BASE + pos:08X}'] = dict(texto=s, deslocamento=pos, info={'codificacao': enc})
        struct.pack_into('<I', data, 0x100 + 4 * n, BASE + pos)
        b = s.encode(codec) + b'\0' * z
        data[len(data):] = b'\0' * (pos - len(data)) + b
        pos += len(b)
    data += b'\0' * 16
    return data, recs


def repack(data, recs, changes, allow=True):
    return X.repack_program({KEY: bytes(data)}, {KEY: BASE}, {KEY: recs}, {KEY: changes}, allow)


def arm_add_pc(pos, target):
    """ARM `ADD R0, PC, #imm` at file offset pos whose result is target (imm < 256, no rotation)."""
    imm = target - (BASE + pos + 8)
    assert 0 <= imm < 256
    return 0xE28F0000 | imm


class E01SimultaneousReferences(unittest.TestCase):
    def setUp(self):
        self.data, self.recs = image([(s, 'utf-16le') for s in ('Attack', 'Defend', 'Items', 'Run away')])
        self.keys = list(self.recs)

    def test_all_kinds_are_reported(self):
        a1 = BASE + self.recs[self.keys[1]]['deslocamento']
        struct.pack_into('<I', self.data, 0x380, arm_add_pc(0x380, a1))
        prog = Program([(KEY, bytes(self.data), BASE)])
        self.assertEqual(prog.classify(a1)[0], 'direct')                  # the strongest kind still comes first
        self.assertEqual(sorted(prog.kinds(a1)), ['adr_arm', 'direct'])    # but no kind hides another

    def test_direct_pointer_does_not_hide_an_adr(self):
        a1 = BASE + self.recs[self.keys[1]]['deslocamento']
        struct.pack_into('<I', self.data, 0x380, arm_add_pc(0x380, a1))
        with self.assertRaises(X.RepackError) as e:                       # 2.1.0 moved it and left the ADR stale
            repack(self.data, self.recs, {self.keys[0]: 'Attack now!', self.keys[3]: 'Run'})
        self.assertIn('adr_arm', str(e.exception))

    def test_thumb_inside_string_bytes_is_not_a_reference(self):
        # a halfword 0xA0xx inside the text of a string decodes as a Thumb ADR: text, not code
        new, rep, n = repack(self.data, self.recs, {self.keys[0]: 'Attack now!', self.keys[3]: 'Run'})
        self.assertGreater(n, 0)


class E02MixedEncodings(unittest.TestCase):
    def test_each_string_keeps_its_encoding(self):
        data, recs = image([('Hello', 'utf-16le'), ('Abc', 'shift_jis')])
        k = list(recs)
        new, rep, n = repack(data, recs, {k[1]: 'Xyz'})
        o = recs[k[1]]['deslocamento']
        self.assertEqual(new[KEY][o:o + 4], b'Xyz\0')                     # 2.1.0 wrote it as UTF-16

    def test_mixed_run_fit_check_uses_own_encoding(self):
        data, recs = image([('Hello', 'utf-16le'), ('Abcd', 'shift_jis')])
        k = list(recs)
        with self.assertRaises(X.RepackError):                            # 5 bytes do not fit a 4-byte slot
            repack(data, recs, {k[1]: 'Abcde'}, allow=False)


class E03OriginalBytes(unittest.TestCase):
    def setUp(self):
        self.data, self.recs = image([('Attack', 'utf-16le'), ('Defend', 'utf-16le')])
        self.keys = list(self.recs)

    def test_record_that_does_not_match_the_bytes_is_refused(self):
        self.recs[self.keys[0]]['texto'] = 'Attach'                       # export of another version
        with self.assertRaises(X.RepackError) as e:
            repack(self.data, self.recs, {self.keys[0]: 'Hit'})
        self.assertIn('original bytes', str(e.exception))

    def test_missing_terminator_is_refused(self):
        o = self.recs[self.keys[0]]['deslocamento']
        self.data[o + 12:o + 14] = b'X\0'                                 # the NUL after 'Attack' is gone
        with self.assertRaises(X.RepackError) as e:
            repack(self.data, self.recs, {self.keys[0]: 'Hit'})
        self.assertIn('terminator', str(e.exception))

    def test_misaligned_utf16_and_out_of_range(self):
        self.recs[self.keys[0]]['deslocamento'] = len(self.data) + 8
        with self.assertRaises(X.RepackError):
            repack(self.data, self.recs, {self.keys[0]: 'Hit'})

    def test_overlapping_records_are_refused(self):
        o = self.recs[self.keys[0]]['deslocamento']
        self.recs['extra'] = dict(texto='ttack', deslocamento=o + 2, info={'codificacao': 'utf-16le'})
        with self.assertRaises(X.RepackError) as e:
            repack(self.data, self.recs, {self.keys[0]: 'Hit'})
        self.assertIn('overlap', str(e.exception))

    def test_unencodable_character_is_a_clear_error(self):
        data, recs = image([('Abc', 'shift_jis')])
        with self.assertRaises(X.RepackError) as e:
            repack(data, recs, {list(recs)[0]: 'é'})                 # e-acute: not in Shift-JIS
        self.assertIn('cannot be written', str(e.exception))


class E04ConditionBranches(unittest.TestCase):
    def test_variables_cannot_change_branch(self):
        self.assertTrue(C.compare('$?s($_0,$_1)', '$?s($_1,$_0)'))        # 2.1.0 accepted this
        self.assertTrue(C.compare('a $?s($_0,b)', 'a $_0 $?s(x,b)'))      # out of its branch

    def test_safe_reorderings_still_pass(self):
        self.assertEqual(C.compare('$?s(a $_0,b)', '$?s($_0 x,y)'), [])  # inside the same branch
        self.assertEqual(C.compare('$_0 a $?s(b,c) $_1', '$_1 $?s(x,y) $_0'), [])
        self.assertEqual(C.compare('$?r(a$?s($_0,b),c)', '$?r(x$?s($_0,y),z)'), [])

    def test_nested_branch_structure(self):
        self.assertTrue(C.compare('$?r(a$?s(b,c),d)', '$?r(a,d$?s(b,c))'))   # nested condition moved branch

    def test_choice_options_keep_their_variables(self):
        self.assertTrue(C.compare('$WSB($_0,b)', '$WSB(b,$_0)'))
        self.assertEqual(C.compare('$WSB($_0 a,b)', '$WSB(x $_0,y)'), [])


class E05TsvProvenance(unittest.TestCase):
    def write(self, text):
        d = tempfile.mkdtemp()
        p = Path(d) / 't.tsv'
        p.write_text(text, encoding='utf-8')
        return p

    def test_plain_tsv_still_works_and_is_marked_unverified(self):
        p = self.write('origem\tarquivo\tchave\ttraducao\npak\ta.MSG\tk\tx\n')
        entries, sources = T.read_translations(p)
        self.assertEqual(entries, [('pak', 'a.MSG', 'k', None, 'x')])
        self.assertIsNone(sources[str(p)])

    def test_optional_column(self):
        p = self.write('origem\tarquivo\tchave\ttraducao\tsource_sha256\npak\ta.MSG\tk\tx\tabc\n')
        self.assertEqual(T.read_translations(p)[1][str(p)], 'abc')

    def test_optional_sidecar(self):
        p = self.write('origem\tarquivo\tchave\ttraducao\npak\ta.MSG\tk\tx\n')
        p.with_name(p.name + '.source.json').write_text(json.dumps({'rom_sha256': 'def'}), encoding='utf-8')
        self.assertEqual(T.read_translations(p)[1][str(p)], 'def')

    def test_two_sources_in_one_table_is_an_error(self):
        p = self.write('origem\tarquivo\tchave\ttraducao\tsource_sha256\npak\ta.MSG\tk\tx\tabc\npak\ta.MSG\tj\ty\tdef\n')
        with self.assertRaises(ValueError):
            T.read_translations(p)


class E10WidestBranch(unittest.TestCase):
    def test_substitution_branch_counts(self):
        # literal 'xx' vs a substitution: with ~30 px per substitution the substitution branch is the widest
        got = list(W.lines('$?s(xx,$_0)', font_width=lambda s: 5 * len(s), sub_px=30))
        self.assertEqual(got, [(0, 0, '', 1)])                             # 2.1.0 chose 'xx' (10 px)
        got = list(W.lines('$?s(xxxxxxxx,$_0)', font_width=lambda s: 5 * len(s), sub_px=30))
        self.assertEqual(got, [(0, 0, 'xxxxxxxx', 0)])


def _tmp():
    return Path(tempfile.mkdtemp())


def _manifest(root, sha, files=()):
    root.mkdir(parents=True, exist_ok=True)
    (root / 'manifesto.json').write_text(json.dumps(dict(
        sha256=sha, codigo='TEST', titulo='T', overlays=[], membros_pak=[],
        arquivos=[dict(saida='rom/' + f) for f in files])), encoding='utf-8')


class E06MixedExtractions(unittest.TestCase):
    def setUp(self):
        import comum
        self.comum = comum

    def test_folders_from_different_roms(self):
        a, b = _tmp(), _tmp()
        _manifest(a, 'aaa'); _manifest(b, 'bbb')
        (a / 'rom').mkdir(); (b / 'pak').mkdir()
        m = self.comum.manifesto({'rom': a / 'rom', 'pak': b / 'pak'})
        self.assertTrue(any('different ROMs' in x for x in m['mixed']))     # 2.1.0 returned the first one

    def test_folder_without_manifest(self):
        a, b = _tmp(), _tmp()
        _manifest(a, 'aaa')
        (a / 'rom').mkdir(); (b / 'pak').mkdir()
        m = self.comum.manifesto({'rom': a / 'rom', 'pak': b / 'pak'})
        self.assertTrue(any('no extraction manifest' in x for x in m['mixed']))

    def test_same_extraction_is_not_mixed(self):
        a = _tmp()
        _manifest(a, 'aaa')
        (a / 'rom').mkdir(); (a / 'pak').mkdir()
        self.assertNotIn('mixed', self.comum.manifesto({'rom': a / 'rom', 'pak': a / 'pak'}))

    def test_leftover_files_are_found_not_deleted(self):
        a = _tmp()
        _manifest(a, 'aaa', files=['data/x.bin'])
        for f in ['rom/data/x.bin', 'rom/data/old.bin'] + list(self.comum.SYS_FILES):
            (a / f).parent.mkdir(parents=True, exist_ok=True)
            (a / f).write_bytes(b'1')
        r = self.comum.conferir_extracao({'rom': a / 'rom'})
        self.assertEqual(r, dict(extra=['rom/data/old.bin'], missing=[]))
        self.assertTrue((a / 'rom/data/old.bin').exists())

    def test_extraction_refuses_a_used_folder(self):
        import subprocess
        a = _tmp()
        (a / 'rom').mkdir()
        (a / 'rom/keep.txt').write_text('mine')
        fake = a / 'x.nds'
        fake.write_bytes(b'\0' * 512)
        r = subprocess.run([sys.executable, '-X', 'utf8', '-B', str(TOOLS / '00_extrair_rom.py'), str(fake), str(a)],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('refusing to extract', r.stdout + r.stderr)
        self.assertEqual((a / 'rom/keep.txt').read_text(), 'mine')


class E08StaleReports(unittest.TestCase):
    def test_failure_replaces_the_old_report(self):
        import importlib
        V = importlib.import_module('14_validar_traducao')
        out = _tmp()
        (out / 'validacao').mkdir()
        (out / 'validacao/problemas.tsv').write_text('old run\n')
        (out / 'validacao/resumo.json').write_text('{"errors": 0}')
        old_saida, old_run = V.SAIDA, V._run

        def boom(*a):
            raise KeyError('unexpected')
        V.SAIDA, V._run = out, boom
        try:
            with self.assertRaises(KeyError):
                V.run(['t.po'])
        finally:
            V.SAIDA, V._run = old_saida, old_run
        r = json.loads((out / 'validacao/resumo.json').read_text(encoding='utf-8'))
        self.assertEqual(r['status'], 'failed')
        self.assertIn('unexpected', r['error'])
        self.assertFalse((out / 'validacao/problemas.tsv').exists())


class E09PartialDelivery(unittest.TestCase):
    def setUp(self):
        import importlib
        self.B = importlib.import_module('15_montar_rom')
        self.d = _tmp()
        self.tmp = self.d / 'stage'
        self.tmp.mkdir()
        self.outs = {'rom': self.d / 'new.nds', 'bps': self.d / 'new.bps', 'report': self.d / 'new.report.json'}
        self.staged = {k: self.tmp / p.name for k, p in self.outs.items()}
        for p in self.staged.values():
            p.write_bytes(b'x')

    def test_all_or_nothing(self):
        self.staged['report'].unlink()                      # the last move fails
        with self.assertRaises(OSError):
            self.B.publish(self.staged, self.outs)
        self.assertEqual(sorted(p.name for p in self.d.iterdir()), ['stage'])   # nothing half delivered

    def test_report_is_moved_last_and_nothing_is_overwritten(self):
        self.outs['bps'].write_bytes(b'user file')
        with self.assertRaises(ValueError):
            self.B.publish(self.staged, self.outs)
        self.assertEqual(self.outs['bps'].read_bytes(), b'user file')
        self.assertFalse(self.outs['rom'].exists())
        self.outs['bps'].unlink()
        self.B.publish(self.staged, self.outs)
        self.assertTrue(all(p.exists() for p in self.outs.values()))


if __name__ == '__main__':
    unittest.main()
