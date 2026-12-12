"""BPS and VCDIFF patches checked by decoders that do not share code with kit/patch.py.

- spec_bps / spec_vcdiff below were written separately, straight from the format documents (BPS: byuu's beat spec;
  VCDIFF: RFC 3284, including the address cache modes and the default code table, which kit/patch.py does not use).
- If the xdelta3 program is on PATH (the Linux CI job installs it with apt), every VCDIFF patch is also applied with
  `xdelta3 -d` and the result is compared. Synthetic data only: no ROM is needed.
"""
import hashlib
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from kit import patch  # noqa: E402


# ---------------------------------------------------------------- BPS, from the spec
def spec_bps(source, p):
    def number(i):
        data, shift = 0, 1
        while True:
            x = p[i]
            i += 1
            data += (x & 0x7f) * shift
            if x & 0x80:
                return data, i
            shift <<= 7
            data += shift
    assert p[:4] == b'BPS1'
    assert int.from_bytes(p[-4:], 'little') == zlib.crc32(p[:-4]), 'patch checksum'
    i = 4
    source_size, i = number(i)
    target_size, i = number(i)
    meta, i = number(i)
    i += meta
    assert source_size == len(source)
    assert int.from_bytes(p[-12:-8], 'little') == zlib.crc32(source), 'source checksum'
    target = bytearray(target_size)
    out = src_off = tgt_off = 0
    while i < len(p) - 12:
        data, i = number(i)
        command, length = data & 3, (data >> 2) + 1
        if command == 0:                                     # SourceRead
            target[out:out + length] = source[out:out + length]
            out += length
        elif command == 1:                                   # TargetRead
            target[out:out + length] = p[i:i + length]
            i += length
            out += length
        else:
            d, i = number(i)
            d = -(d >> 1) if d & 1 else d >> 1
            if command == 2:                                 # SourceCopy
                src_off += d
                target[out:out + length] = source[src_off:src_off + length]
                src_off += length
                out += length
            else:                                            # TargetCopy (may overlap)
                tgt_off += d
                for _ in range(length):
                    target[out] = target[tgt_off]
                    out += 1
                    tgt_off += 1
    assert out == target_size
    assert int.from_bytes(p[-8:-4], 'little') == zlib.crc32(target), 'target checksum'
    return bytes(target)


# ---------------------------------------------------------------- VCDIFF, from RFC 3284
def _table():
    # section 5.6: (inst1, size1, mode1, inst2, size2, mode2); 0 NOOP, 1 ADD, 2 RUN, 3 COPY
    rows = [(2, 0, 0, 0, 0, 0)] + [(1, s, 0, 0, 0, 0) for s in range(18)]
    for mode in range(9):
        rows += [(3, 0, mode, 0, 0, 0)] + [(3, s, mode, 0, 0, 0) for s in range(4, 19)]
    for mode in range(6):
        rows += [(1, a, 0, 3, c, mode) for a in range(1, 5) for c in range(4, 7)]
    for mode in range(6, 9):
        rows += [(1, a, 0, 3, 4, mode) for a in range(1, 5)]
    rows += [(3, 4, mode, 1, 1, 0) for mode in range(9)]
    return rows


def spec_vcdiff(source, p):
    def integer(i):
        v = 0
        while True:
            b = p[i]
            i += 1
            v = (v << 7) | (b & 0x7f)
            if b < 0x80:
                return v, i
    assert p[:3] == b'\xd6\xc3\xc4' and p[3] == 0
    hdr = p[4]
    i = 5
    assert not hdr & 1, 'secondary compressor not supported here'
    assert not hdr & 2, 'custom code table not supported here'
    if hdr & 4:
        n, i = integer(i)
        i += n
    table = _table()
    target = bytearray()
    while i < len(p):
        win = p[i]
        i += 1
        seg = b''
        if win & 3:
            seg_len, i = integer(i)
            seg_pos, i = integer(i)
            seg = source[seg_pos:seg_pos + seg_len] if win & 1 else bytes(target[seg_pos:seg_pos + seg_len])
        _, i = integer(i)                         # length of the delta encoding
        tlen, i = integer(i)
        delta_ind = p[i]
        i += 1
        assert delta_ind == 0, 'compressed sections not supported here'
        ld, i = integer(i)
        li, i = integer(i)
        la, i = integer(i)
        if win & 4:
            i += 4                                # adler32 (xdelta extension)
        data, inst, addr = p[i:i + ld], p[i + ld:i + ld + li], p[i + ld + li:i + ld + li + la]
        i += ld + li + la
        win_out = bytearray()
        near, near_i, same = [0] * 4, 0, [0] * (256 * 3)
        dp = ip = ap = 0

        def read_addr(mode, here):
            nonlocal ap, near_i
            q = ap
            if mode == 0:
                a, q = _int(addr, q)
            elif mode == 1:
                v, q = _int(addr, q)
                a = here - v
            elif mode < 6:
                v, q = _int(addr, q)
                a = near[mode - 2] + v
            else:
                a = same[(mode - 6) * 256 + addr[q]]
                q += 1
            ap = q
            near[near_i] = a
            near_i = (near_i + 1) % 4
            same[a % (256 * 3)] = a
            return a

        while ip < len(inst):
            code = inst[ip]
            ip += 1
            row = table[code]
            for typ, size, mode in (row[:3], row[3:]):
                if typ == 0:
                    continue
                if size == 0:
                    size, ip = _int(inst, ip)
                if typ == 1:
                    win_out += data[dp:dp + size]
                    dp += size
                elif typ == 2:
                    win_out += data[dp:dp + 1] * size
                    dp += 1
                else:
                    here = len(seg) + len(win_out)
                    a = read_addr(mode, here)
                    for k in range(size):
                        x = a + k
                        win_out.append(seg[x] if x < len(seg) else win_out[x - len(seg)])
        assert len(win_out) == tlen
        target += win_out
    return bytes(target)


def _int(buf, i):
    v = 0
    while True:
        b = buf[i]
        i += 1
        v = (v << 7) | (b & 0x7f)
        if b < 0x80:
            return v, i


def cases():
    rnd = random.Random(7)
    out = []
    for _ in range(14):
        src = bytes(rnd.randrange(256) for _ in range(rnd.choice([0, 1, 100, 5000, 70000])))
        dst = bytearray(src)
        for _ in range(rnd.randrange(0, 30)):
            if not dst:
                dst += bytes(rnd.randrange(256) for _ in range(rnd.randrange(1, 50)))
                continue
            i, op = rnd.randrange(len(dst)), rnd.randrange(4)
            if op == 0:
                dst[i] = rnd.randrange(256)
            elif op == 1:
                dst[i:i] = bytes(rnd.randrange(256) for _ in range(rnd.randrange(1, 300)))
            elif op == 2:
                del dst[i:i + rnd.randrange(1, 200)]
            else:
                j = rnd.randrange(len(dst))
                dst[i:i] = dst[j:j + rnd.randrange(1, 500)]
        out.append((src, bytes(dst)))
    out.append((b'A' * 10000, b'A' * 20000 + b'B'))
    out.append((bytes(range(256)) * 40, b''.join(bytes(range(256))[::-1] for _ in range(40))))
    out.append((b'', b''))
    big = bytes(rnd.randrange(256) for _ in range(1 << 16)) * 150          # ~9.8 MB: more than one VCDIFF window
    out.append((big, big[:3000000] + b'translated' + big[3000000:]))
    return out


class Patches(unittest.TestCase):
    def test_spec_tables_match(self):
        self.assertEqual(_table(), patch._default_code_table())

    def test_bps_with_independent_decoder(self):
        for n, (src, dst) in enumerate(cases()):
            with self.subTest(case=n):
                self.assertEqual(spec_bps(src, patch.make_bps(src, dst)), dst)

    def test_vcdiff_with_independent_decoder(self):
        for n, (src, dst) in enumerate(cases()):
            with self.subTest(case=n):
                self.assertEqual(spec_vcdiff(src, patch.make_vcdiff(src, dst)), dst)

    def test_hand_made_vectors(self):
        # BPS by hand: target = source[2:4] + b'Z' (SourceCopy len 2 from +2, TargetRead 'Z')
        src = b'abcd'
        body = b'BPS1' + bytes([0x84, 0x83, 0x80]) + bytes([(1 << 2 | 2) | 0x80, (2 << 1) | 0x80, 0x81]) + b'Z'
        body += zlib.crc32(src).to_bytes(4, 'little') + zlib.crc32(b'cdZ').to_bytes(4, 'little')
        p = body + zlib.crc32(body).to_bytes(4, 'little')
        self.assertEqual(patch.apply_bps(src, p), b'cdZ')
        self.assertEqual(spec_bps(src, p), b'cdZ')
        # VCDIFF by hand (RFC 3284 example style): window copies 'bcd' from the source, then adds 'XY'
        inst = bytes([0x13, 3, 0x01, 2])          # COPY size 3 mode 0 ; ADD size 2  (code 0x01 = ADD, size follows)
        body = bytes([5]) + b'\x00' + bytes([2, len(inst), 1]) + b'XY' + inst + bytes([0])
        v = b'\xd6\xc3\xc4\x00\x00' + bytes([1, 3, 1]) + bytes([len(body)]) + body
        self.assertEqual(spec_vcdiff(b'abcd', v), b'bcdXY')
        self.assertEqual(patch.apply_vcdiff(b'abcd', v), b'bcdXY')

    def test_bps_rejects_wrong_source(self):
        p = patch.make_bps(b'hello world', b'hello there')
        with self.assertRaises(ValueError):
            patch.apply_bps(b'hello WORLD', p)

    @unittest.skipUnless(shutil.which('xdelta3'), 'xdelta3 not installed (the Linux CI job installs it)')
    def test_vcdiff_with_xdelta3(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            for n, (src, dst) in enumerate(cases()):
                if not dst:   # xdelta3 refuses to write an empty output ("nothing to output"); our decoder covers it
                    continue
                with self.subTest(case=n):
                    (t / 's').write_bytes(src)
                    (t / 'p').write_bytes(patch.make_vcdiff(src, dst))
                    out = t / f'o{n}'
                    r = subprocess.run(['xdelta3', '-d', '-f', '-s', str(t / 's'), str(t / 'p'), str(out)],
                                       capture_output=True, text=True)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertEqual(hashlib.sha256(out.read_bytes()).digest(), hashlib.sha256(dst).digest())
                    os.remove(out)


def make_rom(files, size=0x4000, code=b'TEST'):
    """A tiny DS ROM: header, empty ARM9/ARM7, FNT and FAT, files one after the other on 0x200 boundaries."""
    names = list(files)
    fnt = struct.pack('<IHH', 8, 0, 1) + b''.join(bytes([len(n)]) + n.encode() for n in names) + b'\0'
    rom = bytearray(b'\xFF' * size)
    rom[:0x200] = bytes(0x200)
    rom[:16] = b'SYNTHETIC\0\0\0' + code
    fat_at = 0x200 + (len(fnt) + 3 & ~3)
    pos, fat = 0x400, b''
    rom[0x200:0x200 + len(fnt)] = fnt
    for n in names:
        rom[pos:pos + len(files[n])] = files[n]
        fat += struct.pack('<II', pos, pos + len(files[n]))
        end = pos + len(files[n])
        pos = end + 0x1FF & ~0x1FF
    rom[fat_at:fat_at + len(fat)] = fat
    struct.pack_into('<4I', rom, 0x40, 0x200, len(fnt), fat_at, len(fat))
    struct.pack_into('<I', rom, 0x80, end)
    rom[0x14] = 0
    struct.pack_into('<4I', rom, 0x20, 0x400, 0, 0x02000000, 0)
    struct.pack_into('<4I', rom, 0x30, 0x400, 0, 0x03800000, 0)
    return bytes(rom)


class RomBuild(unittest.TestCase):
    """kit/rombuild.py: where files that changed size go, on a synthetic ROM."""
    FILES = {'a.txt': b'A' * 0x500, 'b.txt': b'B' * 0x100, 'c.txt': b'C' * 0x700, 'd.txt': b'D' * 0x80}

    def build(self, size, changes):
        from kit.rombuild import Build
        rom = make_rom(self.FILES, size)
        b = Build(rom)
        for k, v in changes.items():
            b.put(f'rom/{k}', v)
        new = b.result()
        back = Build(new)
        for k, v in {**self.FILES, **changes}.items():
            self.assertEqual(back.get(f'rom/{k}'), v)
        return rom, new, next(r for r in b.report if 'moved_files' in r) if b.report else None

    def test_no_change_is_identical(self):
        from kit.rombuild import Build
        rom = make_rom(self.FILES)
        self.assertEqual(Build(rom).result(), rom)

    def test_with_room_files_go_after_the_used_area(self):
        rom, new, rep = self.build(0x8000, {'a.txt': b'x' * 0x900})
        self.assertEqual(new[0x400:0x900], rom[0x400:0x900])              # the old copy is untouched
        self.assertFalse(rep['larger_than_the_original_chip'])

    def test_full_rom_reuses_the_room_that_was_freed(self):
        # the used area ends at 0x1480 of 0x1800: the two new files fit only if the old room of a and b is used again
        rom, new, rep = self.build(0x1800, {'a.txt': b'x' * 0x300, 'b.txt': b'y' * 0x380})
        self.assertLessEqual(len(new), len(rom))
        self.assertFalse(rep['larger_than_the_original_chip'])

    def test_too_much_data_grows_and_says_so(self):
        rom, new, rep = self.build(0x1800, {'a.txt': b'x' * 0x3000})
        self.assertGreater(len(new), len(rom))
        self.assertTrue(rep['larger_than_the_original_chip'])

    def test_placement_never_overlaps(self):
        import random
        from kit.rombuild import place_files
        rnd = random.Random(5)
        for _ in range(300):
            sizes = {k: rnd.randrange(1, 0x1800) for k in range(rnd.randrange(1, 7))}
            freed, p = [], 0x400
            for k in sizes:
                q = p + rnd.randrange(1, 8) * 0x200
                freed.append((p, q))
                p = q + rnd.choice((0, 0, 0x400))
            place = place_files(sizes, p, p + rnd.randrange(0, 0x2000), freed)
            self.assertEqual(set(place), set(sizes))
            spans = sorted((a, a + sizes[k]) for k, a in place.items())
            for (a, z), (a2, _) in zip(spans, spans[1:]):
                self.assertLessEqual(z, a2)
            for a, z in spans:
                self.assertEqual(a % 0x200, 0)
                inside = any(x <= a and z <= y for x, y in merge(freed + [(p, 1 << 30)]))
                self.assertTrue(inside, (hex(a), hex(z)))


def merge(ranges):
    out = []
    for a, z in sorted(ranges):
        if out and a <= out[-1][1]:
            out[-1][1] = max(z, out[-1][1])
        else:
            out.append([a, z])
    return out


if __name__ == '__main__':
    unittest.main()
