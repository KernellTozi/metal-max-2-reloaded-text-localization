"""Translator tools of step 18 (progress, repeats, glossary) on synthetic records: no game data needed."""
import importlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
M = importlib.import_module('18_traducao')

F = 'pak/a/001_TEST.MSG'
RECORDS = {F: {
    'k1': dict(categoria='dialogos', texto='Tank', info={}),
    'k2': dict(categoria='dialogos', texto='Tank', info={}),
    'k3': dict(categoria='dialogos', texto='Hello', info={}),
    'k4': dict(categoria='tabelas', texto='Wolf', info={}),
    'k5': dict(categoria='tabelas', texto='Same', info={}),
}}


class TranslatorTools(unittest.TestCase):
    def test_progress(self):
        entries = {(F, 'k1'): ('Tanque', set()), (F, 'k2'): ('Carro', {'fuzzy'}), (F, 'k5'): ('Same', set())}
        rows = {r['category']: r for r in M.cmd_progress(RECORDS, entries)}
        self.assertEqual((rows['dialogos']['done'], rows['dialogos']['fuzzy'], rows['dialogos']['pending']), (1, 1, 1))
        self.assertEqual(rows['tabelas']['same_as_original'], 1)
        self.assertEqual(rows['ALL']['total'], 5)

    def test_repeats(self):
        entries = {(F, 'k1'): ('Tanque', set()), (F, 'k2'): ('Carro', set())}
        rows = M.cmd_repeats(RECORDS, entries)
        self.assertEqual({r['translation'] for r in rows}, {'Tanque', 'Carro'})
        entries = {(F, 'k1'): ('Tanque', set())}
        rows = M.cmd_repeats(RECORDS, entries)
        self.assertTrue(any('NOT TRANSLATED HERE' in r['examples'] for r in rows))

    def test_glossary_check(self):
        entries = {(F, 'k1'): ('Tanque', set()), (F, 'k2'): ('Carro', set())}
        rows = M.cmd_glossary_check(RECORDS, entries, [('Tank', 'Tanque')])
        self.assertEqual([r['key'] for r in rows], ['k2'])

    def test_read_glossary_needs_columns(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'g.tsv'
            p.write_text('src\tdst\nTank\tTanque\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                M.read_glossary(p)
            p.write_text('source\ttarget\nTank\tTanque\n', encoding='utf-8')
            self.assertEqual(M.read_glossary(p), [('Tank', 'Tanque')])

    def test_speaker_from_label(self):
        spk = {F: [('C01_ETN_N2', 'Shop'), ('C01_ETN', 'Guard')]}
        self.assertEqual(M.speaker_of(spk, F, 'C01_ETN_N2_MSG10'), ('C01_ETN_N2', 'Shop'))
        self.assertEqual(M.speaker_of(spk, F, 'C01_ETN_MSG3'), ('C01_ETN', 'Guard'))
        self.assertEqual(M.speaker_of(spk, F, 'X_MSG1'), ('', ''))


if __name__ == '__main__':
    unittest.main()
