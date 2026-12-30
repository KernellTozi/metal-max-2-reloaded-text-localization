"""Rebuild a Nintendo DS ROM from replaced files, addressed by the SAME paths as the extraction (step 00):

    rom/sys/arm9.bin                      ARM9 (decompressed image)
    rom/sys/overlay9/overlay9_NNNN.bin    ARM9 overlays (decompressed)
    rom/sys/banner.bin                    banner (0x2400 bytes as extracted)
    rom/<NitroFS path>                    plain files
    pak/<NitroFS path of the .pak>/<idx>_<name>[/<idx>_<name>...]   PAK members (nested PAKs too), as stored
    child/...                             the same, inside the Download Play ROM child.srl

What is written where (nothing else in the ROM changes; verified at the end):
- ARM9: recompressed with BLZ to EXACTLY its original stored size, with at least its original raw prefix
  (so the first 0x4000 bytes, i.e. the secure area and its header checksum, stay identical). Error if it does
  not fit (has not happened with in-place text edits: the compressor here beats the original by several KiB).
- Overlays: recompressed to their original size when possible (flags untouched); otherwise stored
  uncompressed (flag bit 24 cleared, size field 0) as a resized file.
- Files whose size changes are written after the used area, on 0x200 boundaries, and their FAT entry is updated.
  Then: header 0x80 (used size), 0x14 (capacity), 0x15E (header CRC16).
- This game fills its 64 MiB chip almost completely (about 674 KiB free): when the moved files would pass the size
  of the original ROM, they are placed again using the room that they left as well (place_files). Only if they still
  do not fit does the ROM grow past the original size; the report then says so (`larger_than_the_original_chip`).
- child.srl: rebuilt the same way, then stored as a resized file. Its RSA signature (the 0x88 bytes after the
  used size, needed for DS Download Play on real hardware) cannot be recomputed and is kept as it was.
"""
from __future__ import annotations

import struct

from mm2rdoc.nds import Rom
from kit import lz, pak as P
from textdoc.compressao import blz as blz_decompress


def crc16(data, crc=0xFFFF):
    for x in data:
        crc ^= x
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc


def place_files(sizes: dict, old_used: int, limit: int, freed: list, align: int = 0x200):
    """Where to write the files that changed size: {id: start}.
    sizes = {id: new size}; old_used = end of the used area; limit = size of the original ROM; freed = [(start, end)]
    ranges that those files occupied (up to the next file). First choice: one after the other after the used area, so
    that nothing that was there changes. If that passes `limit`: the largest file first, each one into the smallest
    hole where it fits (freed ranges and the end of the ROM); what does not fit goes after everything else."""
    def up(x):
        return -(-x // align) * align
    pos, plain = up(old_used), {}
    for k, n in sizes.items():
        plain[k] = pos
        pos = up(pos + n)
    if not sizes or max(plain[k] + n for k, n in sizes.items()) <= limit:
        return plain
    holes = []
    for a, z in sorted(freed) + [(old_used, limit)]:
        if holes and a <= holes[-1][1]:
            holes[-1][1] = max(z, holes[-1][1])
        else:
            holes.append([a, z])
    out, late = {}, []
    for k, n in sorted(sizes.items(), key=lambda x: -x[1]):
        fit = [h for h in holes if up(h[0]) + n <= h[1]]
        if not fit:
            late.append(k)
            continue
        h = min(fit, key=lambda h: h[1] - up(h[0]) - n)
        out[k] = up(h[0])
        h[0] = out[k] + n
    pos = max([old_used, limit] + [out[k] + sizes[k] for k in out])
    for k in late:
        out[k] = up(pos)
        pos = out[k] + sizes[k]
    return out


class Build:
    def __init__(self, data: bytes):
        self.data = data
        self.rom = Rom(data)
        self.by_path = {a['caminho']: a for a in self.rom.arquivos}
        self.ov_by_file = {o['arquivo']: o for o in self.rom.overlays['9']}
        self.changes: dict[str, bytes] = {}
        self.child = None
        self.report = []
        self._cache = {}

    # -------------------------------------------------------------- reading (same view as the extraction)
    def get(self, path: str) -> bytes:
        if path in self.changes:
            return self.changes[path]
        if path in self._cache:
            return self._cache[path]
        if path.startswith('child/'):
            return self._child().get(path[6:])
        if path == 'rom/sys/arm9.bin':
            r = self.rom.arm9()[0]
        elif path.startswith('rom/sys/overlay9/'):
            o = self._overlay(path)
            r = self.rom.overlay(o)[0]
        elif path == 'rom/sys/banner.bin':
            r = self.data[self.rom.banner:self.rom.banner + 0x2400]
        elif path.startswith('rom/'):
            r = self.rom.conteudo(self.by_path[path[4:]])
        elif path.startswith('pak/'):
            pak_path, chain = self._split_pak(path)
            d = self.rom.conteudo(self.by_path[pak_path])
            for idx in chain:
                m = P.members(d)[idx]
                d = d[m['offset']:m['offset'] + m['size']]
            r = d
        else:
            raise KeyError(path)
        self._cache[path] = r
        return r

    def put(self, path: str, data: bytes):
        if path.startswith('child/'):
            self._child().put(path[6:], data)
            return
        if data == self.get(path):
            self.changes.pop(path, None)
            return
        self.changes[path] = data

    def _child(self):
        if self.child is None:
            srl = next(a for a in self.rom.arquivos if a['caminho'].lower().endswith('.srl'))
            self.child = Build(self.rom.conteudo(srl))
            self.child_path = srl['caminho']
        return self.child

    def _overlay(self, path):
        n = int(path.rsplit('_', 1)[1].split('.')[0])
        return next(o for o in self.rom.overlays['9'] if o['id'] == n)

    def _split_pak(self, path):
        parts = path[4:].split('/')
        for i in range(len(parts)):
            if '/'.join(parts[:i + 1]) in self.by_path and parts[i].lower().endswith('.pak'):
                pak_path = '/'.join(parts[:i + 1])
                chain = [int(p.split('_', 1)[0]) for p in parts[i + 1:]]
                return pak_path, chain
        raise KeyError(path)

    # -------------------------------------------------------------- writing
    def result(self) -> bytes:
        file_repl: dict[int, bytes] = {}        # FAT id -> stored bytes
        ovt = bytearray(self.rom.regiao('ovt9'))
        out = bytearray(self.data)
        in_place = []                           # (start, end) ranges allowed to differ
        # PAK members, innermost first
        paks: dict[str, dict] = {}
        for path, data in self.changes.items():
            if path.startswith('pak/'):
                pak_path, chain = self._split_pak(path)
                node = paks.setdefault(pak_path, {})
                for idx in chain[:-1]:
                    node = node.setdefault(('sub', idx), {})
                node[chain[-1]] = data

        def build_pak(d, node):
            repl = {}
            ms = P.members(d)
            for k, v in node.items():
                if isinstance(k, tuple):
                    m = ms[k[1]]
                    repl[k[1]] = build_pak(d[m['offset']:m['offset'] + m['size']], v)
                else:
                    repl[k] = v
            return P.rebuild(d, repl)
        for pak_path, node in paks.items():
            a = self.by_path[pak_path]
            file_repl[a['id']] = build_pak(self.rom.conteudo(a), node)
        for path, data in self.changes.items():
            if path == 'rom/sys/arm9.bin':
                r = self.rom.reg['arm9']
                stored = self.rom.regiao('arm9')
                params = self.rom.parametros_modulo()
                cend = struct.unpack_from('<I', stored, params + 0x14)[0] if params is not None else 0
                if len(data) != len(self.rom.arm9()[0]):
                    raise ValueError('the ARM9 image changed size (only in-place edits are supported)')
                if cend:
                    clen = cend - r['ram']
                    hdr_info = struct.unpack_from('<I', stored, clen - 8)[0]
                    raw_prefix = clen - (hdr_info & 0xFFFFFF)
                    comp = lz.compress_blz_exact(data, clen, raw_prefix)
                    new = comp + stored[clen:]
                else:
                    new = data
                if new[:0x4000] != stored[:0x4000]:
                    raise ValueError('ARM9 edit inside the first 0x4000 bytes (secure area): not supported')
                out[r['ini']:r['ini'] + len(new)] = new
                in_place.append((r['ini'], r['ini'] + len(new)))
                self.report.append(dict(path=path, how='BLZ recompressed to the original size' if cend else 'in place'))
            elif path.startswith('rom/sys/overlay9/'):
                o = self._overlay(path)
                stored = self.rom.conteudo(self.rom.arquivos[o['arquivo']])
                idx = self.rom.overlays['9'].index(o)
                if o['flags'] >> 24 & 1:
                    size = o['flags'] & 0xFFFFFF
                    try:
                        comp = lz.compress_blz_exact(data, size, 0)
                        file_repl[o['arquivo']] = comp + stored[size:]
                        how = 'BLZ recompressed to the original size'
                    except ValueError:
                        file_repl[o['arquivo']] = data
                        struct.pack_into('<I', ovt, idx * 32 + 28, o['flags'] & ~0x1FFFFFF)
                        how = 'stored uncompressed (flag cleared)'
                else:
                    file_repl[o['arquivo']] = data
                    how = 'uncompressed overlay replaced'
                self.report.append(dict(path=path, how=how))
            elif path == 'rom/sys/banner.bin':
                b0 = self.rom.banner
                out[b0:b0 + len(data)] = data
                in_place.append((b0, b0 + len(data)))
                self.report.append(dict(path=path, how='in place'))
            elif path.startswith('rom/'):
                file_repl[self.by_path[path[4:]]['id']] = data
        if self.child is not None and self.child.child_changes():
            child_bytes = self.child.result()
            file_repl[self.by_path[self.child_path]['id']] = child_bytes
            self.report.append(dict(path='child', how='Download Play ROM rebuilt', details=self.child.report))
        # overlay table
        o0 = self.rom.reg['ovt9']['ini']
        if bytes(ovt) != self.rom.regiao('ovt9'):
            out[o0:o0 + len(ovt)] = ovt
            in_place.append((o0, o0 + len(ovt)))
        # files: same size in place, otherwise appended after the used area
        fat = self.rom.reg['fat']['ini']
        old_used = struct.unpack_from('<I', self.data, 0x80)[0]
        tail = self.data[old_used:]
        moved, sizes, freed = [], {}, []
        # everything that occupies the ROM: a freed file leaves room up to the next one
        starts = sorted({a['ini'] for a in self.rom.arquivos if a['tam']} | {old_used} |
                        {r['ini'] for r in self.rom.reg.values() if r['tam']} | ({self.rom.banner} - {0}))
        for fid, data in sorted(file_repl.items()):
            a = self.rom.arquivos[fid]
            if len(data) == a['tam']:
                out[a['ini']:a['ini'] + a['tam']] = data
                in_place.append((a['ini'], a['ini'] + a['tam']))
            else:
                sizes[fid] = len(data)
                end = a['ini'] + a['tam']
                nxt = next((s for s in starts if s >= end), end)
                if a['tam'] and len(set(self.data[end:nxt])) <= 1 and \
                        not any(b is not a and b['tam'] and b['ini'] < end and a['ini'] < b['ini'] + b['tam']
                                for b in self.rom.arquivos):
                    freed.append((a['ini'], nxt))
        if sizes:
            # what follows the used area and is not padding is written again after everything: keep its room
            limit = len(self.data) - (len(tail) if len(set(tail)) > 1 else 0)
            place = place_files(sizes, old_used, limit, freed)
            del out[old_used:]
            for a0, z0 in freed:
                if any(a0 <= s < z0 for s in place.values()):       # this room is used again: clear the old file
                    out[a0:z0] = b'\xFF' * (z0 - a0)
                    in_place.append((a0, z0))
            for fid, start in sorted(place.items(), key=lambda x: x[1]):
                data, a = file_repl[fid], self.rom.arquivos[fid]
                if len(out) < start + len(data):
                    out += b'\xFF' * (start + len(data) - len(out))
                out[start:start + len(data)] = data
                in_place.append((start, start + len(data)))
                struct.pack_into('<II', out, fat + 8 * fid, start, start + len(data))
                in_place.append((fat + 8 * fid, fat + 8 * fid + 8))
                moved.append(dict(file=a['caminho'], old=a['ini'], new=start, old_size=a['tam'], new_size=len(data)))
            struct.pack_into('<I', out, 0x80, len(out))
            # what followed the used area: anything but padding is kept (a Download Play RSA signature, now invalid
            # if the ROM changed); uniform padding is dropped (the result is a 'trimmed' ROM)
            if tail and len(set(tail)) > 1:
                out += tail
            cap = out[0x14]
            while 0x20000 << cap < len(out):
                cap += 1
            out[0x14] = cap
            in_place += [(0x14, 0x15), (0x80, 0x84)]
            self.report.append(dict(moved_files=moved, larger_than_the_original_chip=len(out) > len(self.data)))
        if bytes(out[:0x15E]) != self.data[:0x15E]:
            struct.pack_into('<H', out, 0x15E, crc16(out[:0x15E]))
            in_place.append((0x15E, 0x160))
        res = bytes(out)
        self._verify(res, file_repl, in_place)
        return res

    def child_changes(self):
        return bool(self.changes) or (self.child is not None and self.child.child_changes())

    def _verify(self, res, file_repl, in_place):
        new = Build(res)
        for path, data in self.changes.items():
            if new.get(path) != data:
                raise ValueError(f'readback mismatch: {path}')
        ends = 0
        for i, f, z in sorted((f['ini'], f['id'], f['ini'] + f['tam']) for f in new.rom.arquivos if f['tam']):
            old = self.rom.arquivos[f]
            if i < ends and (i, z) != (old['ini'], old['ini'] + old['tam']):
                raise ValueError(f'file {new.rom.arquivos[f]["caminho"]} overlaps another one')
            ends = max(ends, z)
        # every original byte outside the allowed ranges is unchanged (up to the old used size)
        used = min(struct.unpack_from('<I', self.data, 0x80)[0], len(res))
        end = len(self.data)
        if len(res) > end:
            # past the end of the original there is no original byte to compare with: everything there must be a file of
            # the FAT or 0xFF padding (until 2.1.2 the alignment padding was reported as an unexpected change)
            pos = end
            for a, z in sorted((f['ini'], f['ini'] + f['tam']) for f in new.rom.arquivos if f['ini'] + f['tam'] > end):
                if res[pos:a].strip(b'\xFF'):
                    raise ValueError(f'bytes that belong to no file at 0x{pos:X}..0x{a:X}, past the end of the original')
                pos = max(pos, z)
            old_used = struct.unpack_from('<I', self.data, 0x80)[0]
            tail = self.data[old_used:]                    # a signature after the used area is kept at the end
            rest = res[pos:-len(tail)] if len(set(tail)) > 1 and res.endswith(tail) else res[pos:]
            if rest.strip(b'\xFF'):
                raise ValueError(f'bytes that belong to no file after 0x{pos:X}, past the end of the original')
        cur = 0
        for a, z in sorted(in_place):
            a = min(a, end)
            if res[cur:min(a, len(res))] != self.data[cur:min(a, len(res))]:
                raise ValueError(f'unexpected change between 0x{cur:X} and 0x{a:X}')
            cur = max(cur, z)
        if res[cur:used] != self.data[cur:used]:
            raise ValueError('unexpected change near the end of the original data')
