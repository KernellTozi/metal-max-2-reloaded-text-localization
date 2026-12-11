"""Executable string relocation (kit/exepack.py) on a synthetic ARM9 image: no game data needed."""
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from kit import exepack as X  # noqa: E402

BASE = 0x02000000
KEY = 'rom/sys/arm9.bin'


def image(strings, gap=0):
    """Code area (pointer table at 0x100), then UTF-16 strings from 0x400 (4-aligned)."""
    data = bytearray(0x400)
    recs, pos = {}, 0x400
    for n, s in enumerate(strings):
        pos += -pos % 4
        recs[f'0x{BASE + pos:08X}'] = dict(texto=s, deslocamento=pos, info={'codificacao': 'utf-16le'})
        struct.pack_into('<I', data, 0x100 + 4 * n, BASE + pos)
        b = s.encode('utf-16-le') + b'\0\0'
        data[len(data):] = b'\0' * (pos - len(data)) + b
        pos += len(b) + gap
    data += b'\0' * 16
    return bytes(data), recs


def strings_via_pointers(data, n):
    out = []
    for k in range(n):
        p = struct.unpack_from('<I', data, 0x100 + 4 * k)[0] - BASE
        e = p
        while data[e:e + 2] != b'\0\0':
            e += 2
        out.append(data[p:e].decode('utf-16-le'))
    return out


class ExeRepack(unittest.TestCase):
    def setUp(self):
        self.orig = ['Attack', 'Defend', 'Items', 'Run away', 'Status', 'Tank menu']
        self.data, self.recs = image(self.orig)
        self.keys = list(self.recs)

    def repack(self, changes, allow=True, data=None):
        return X.repack_program({KEY: data or self.data}, {KEY: BASE}, {KEY: self.recs}, {KEY: changes}, allow)

    def test_fits_in_place(self):
        new, rep, n = self.repack({self.keys[0]: 'Hit'})
        self.assertEqual(n, 0)
        self.assertEqual(strings_via_pointers(new[KEY], 6)[0], 'Hit')

    def test_longer_needs_permission(self):
        with self.assertRaises(X.RepackError):
            self.repack({self.keys[0]: 'Attack now'}, allow=False)

    def test_run_is_laid_out_again(self):
        ch = {self.keys[0]: 'Attack now', self.keys[3]: 'Run', self.keys[5]: 'Tank'}
        new, rep, n = self.repack(ch)
        want = ['Attack now', 'Defend', 'Items', 'Run', 'Status', 'Tank']
        self.assertEqual(strings_via_pointers(new[KEY], 6), want)
        self.assertEqual(len(new[KEY]), len(self.data))
        self.assertGreater(n, 0)

    def test_no_room(self):
        with self.assertRaises(X.RepackError) as e:
            self.repack({self.keys[0]: 'A' * 80})
        self.assertIn('bytes needed', str(e.exception))

    def test_pointer_into_the_middle_blocks(self):
        d = bytearray(self.data)
        struct.pack_into('<I', d, 0x180, BASE + int(self.recs[self.keys[1]]['deslocamento']) + 4)
        with self.assertRaises(X.RepackError) as e:
            self.repack({self.keys[0]: 'Attack now', self.keys[3]: 'Run'}, data=bytes(d))
        self.assertIn('points into the run', str(e.exception))

    def test_suspicious_blocks(self):
        self.recs[self.keys[2]]['info']['suspeito'] = True
        with self.assertRaises(X.RepackError):
            self.repack({self.keys[0]: 'Attack now', self.keys[3]: 'Run'})

    def test_no_pointer_blocks(self):
        d = bytearray(self.data)
        d[0x100 + 4 * 4:0x100 + 4 * 5] = b'\0\0\0\0'         # 'Status' loses its pointer
        with self.assertRaises(X.RepackError) as e:
            self.repack({self.keys[0]: 'Attack now', self.keys[3]: 'Run'}, data=bytes(d))
        self.assertIn('reached by', str(e.exception))


if __name__ == '__main__':
    unittest.main()
