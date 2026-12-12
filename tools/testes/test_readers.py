"""Synthetic tests of the executable reader (tools/leitores.py): strings that are easy to miss, and bytes that are not
text. No game data: every fixture is built here.

Run from the tools folder:  python -X utf8 -B -m unittest discover -s testes -v
"""
import struct
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from comum import L, P                                # noqa: E402

U = 'utf-16-le'
BASE = 0x02000000
HELLO = '\u3053\u3093\u306b\u3061\u306f'             # five kana
FULL = '\uff2e\uff2f\u3000\uff24\uff21\uff34\uff21'   # full-width letters only: no kana, no kanji


def z(s):
    return s.encode(U) + b'\0\0'


class Executable(unittest.TestCase):
    """Strings that a plain 'text after a NUL' rule does not see."""
    def read(self, data, pointers):
        # the hand-reviewed offsets of projeto.py belong to the real ARM9, not to this one
        with mock.patch.object(L, '_ponteiros', lambda grupo: {BASE + p for p in pointers}), \
                mock.patch.object(P, 'EXE_ACEITAR', {}), mock.patch.object(P, 'EXE_RUIDO', {}):
            return {x.deslocamento: x for x in L.ler_executavel('rom', 'sys/arm9.bin', bytes(data))}

    def test_string_right_after_a_field(self):
        # u16 field, then the string: no NUL before it, only a direct pointer to its first character
        d = bytearray(64) + struct.pack('<H', 0x0105) + z(HELLO) + bytes(16)
        self.assertEqual(self.read(d, [66])[66].texto, HELLO)

    def test_string_after_an_ascii_name(self):
        d = bytearray(64) + b'ShopInn\0' + z(HELLO) + bytes(16)       # one NUL byte, not two
        self.assertEqual(self.read(d, [72])[72].texto, HELLO)

    def test_full_width_letters_count_as_text(self):
        d = bytearray(64) + z(FULL) + bytes(16)
        r = self.read(d, [64])
        self.assertEqual(r[64].texto, FULL)
        self.assertTrue(L._largura_cheia(FULL))
        self.assertFalse(L._largura_cheia('ABC'))

    def test_string_without_pointer_is_marked(self):
        d = bytearray(64) + z(HELLO) + bytes(16)
        self.assertEqual(self.read(d, [])[64].info.get('referencia'), 'sem_ponteiro_direto')

    def test_pointer_into_a_longer_text_does_not_cut_it(self):
        # overlays share one address range: a pointer of another overlay can fall in the middle of a text of this one
        d = bytearray(64) + z(HELLO + HELLO) + bytes(16)
        found = self.read(d, [64 + 6])
        self.assertEqual([x.texto for x in found.values()], [HELLO + HELLO])

    def test_machine_code_is_not_a_development_message(self):
        # bytes that happen to decode as Shift-JIS: ASCII and two or three Japanese characters, no pointer
        code = '*\u6804Ix\u718a'.encode('cp932')
        real = ('X:' + HELLO + ' %d').encode('cp932')
        d = bytearray(64) + code + b'\0' + real + b'\0' * 9
        found = self.read(d, [])
        self.assertNotIn(64, found)
        self.assertEqual(found[65 + len(code)].info['codificacao'], 'shift_jis')


if __name__ == '__main__':
    unittest.main()
