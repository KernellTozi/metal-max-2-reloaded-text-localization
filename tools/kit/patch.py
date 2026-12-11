"""Patch files from an original ROM to a translated ROM: BPS and VCDIFF (RFC 3284, the format of xdelta3).

Both encoders are pure Python and check themselves by applying the patch they made (decoders below).
- BPS: one file, CRC32 of source, target and patch inside; applied by common patchers (Flips, beat,
  web ROM patchers). Supports files over 16 MiB (unlike IPS).
- VCDIFF: plain RFC 3284 (no secondary compression, no application checksum), windows of 8 MiB of target.
  The decoder here implements the RFC default code table. The tests decode every patch with a second, separately
  written decoder; the Linux CI job also applies them with the xdelta3 program (`xdelta3 -d`), except an empty
  target, which xdelta3 refuses to write.
"""
from __future__ import annotations

import struct
import zlib

BLOCK = 32


def _source_index(src: bytes):
    """Hash of every aligned BLOCK-byte chunk of the source -> first position."""
    idx = {}
    for p in range(0, len(src) - BLOCK + 1, BLOCK):
        idx.setdefault(src[p:p + BLOCK], p)
    return idx


def _ops(src: bytes, dst: bytes):
    """Yield ('src_same', length) | ('copy', src_pos, length) | ('add', bytes) covering dst in order."""
    idx = None
    i, n = 0, len(dst)
    lit_start = None
    while i < n:
        # same position in the source (most of a ROM)
        if i < len(src) and src[i] == dst[i]:
            j = i
            step = 4096
            while j < n and j < len(src):
                k = min(j + step, n, len(src))
                if src[j:k] == dst[j:k]:
                    j = k
                    continue
                while j < k and src[j] == dst[j]:
                    j += 1
                break
            if j - i >= 8 or (lit_start is None and j - i >= 1 and j >= n):
                if lit_start is not None:
                    yield ('add', dst[lit_start:i])
                    lit_start = None
                yield ('src_same', i, j - i)
                i = j
                continue
        # moved data: look it up in the source
        if n - i >= BLOCK:
            if idx is None:
                idx = _source_index(src)
            p = idx.get(dst[i:i + BLOCK])
            if p is not None:
                j, q = i + BLOCK, p + BLOCK
                while j < n and q < len(src):
                    k = min(4096, n - j, len(src) - q)
                    if src[q:q + k] == dst[j:j + k]:
                        j += k
                        q += k
                        continue
                    while j < n and q < len(src) and src[q] == dst[j]:
                        j += 1
                        q += 1
                    break
                if lit_start is not None:
                    yield ('add', dst[lit_start:i])
                    lit_start = None
                yield ('copy', p, j - i)
                i = j
                continue
        if lit_start is None:
            lit_start = i
        i += 1
    if lit_start is not None:
        yield ('add', dst[lit_start:])


# ------------------------------------------------------------------ BPS
def _bps_num(x):
    out = bytearray()
    while True:
        b = x & 0x7F
        x >>= 7
        if x == 0:
            out.append(0x80 | b)
            return bytes(out)
        out.append(b)
        x -= 1


def _bps_read(d, p):
    x, shift = 0, 1
    while True:
        b = d[p]
        p += 1
        x += (b & 0x7F) * shift
        if b & 0x80:
            return x, p
        shift <<= 7
        x += shift


def make_bps(src: bytes, dst: bytes, metadata: bytes = b'') -> bytes:
    out = bytearray(b'BPS1' + _bps_num(len(src)) + _bps_num(len(dst)) + _bps_num(len(metadata)) + metadata)
    src_rel = 0
    for op in _ops(src, dst):
        if op[0] == 'src_same':
            _, pos, ln = op
            out += _bps_num((ln - 1) << 2 | 0)
        elif op[0] == 'add':
            out += _bps_num((len(op[1]) - 1) << 2 | 1) + op[1]
        else:
            _, p, ln = op
            out += _bps_num((ln - 1) << 2 | 2)
            delta = p - src_rel
            out += _bps_num(abs(delta) << 1 | (1 if delta < 0 else 0))
            src_rel = p + ln
    out += struct.pack('<II', zlib.crc32(src), zlib.crc32(dst))
    out += struct.pack('<I', zlib.crc32(out))
    patch = bytes(out)
    if apply_bps(src, patch) != dst:
        raise ValueError('BPS self-check failed')
    return patch


def apply_bps(src: bytes, patch: bytes) -> bytes:
    if patch[:4] != b'BPS1':
        raise ValueError('not BPS')
    if zlib.crc32(patch[:-4]) != struct.unpack_from('<I', patch, len(patch) - 4)[0]:
        raise ValueError('BPS: patch CRC mismatch')
    p = 4
    ss, p = _bps_read(patch, p)
    ts, p = _bps_read(patch, p)
    ms, p = _bps_read(patch, p)
    p += ms
    if ss != len(src) or zlib.crc32(src) != struct.unpack_from('<I', patch, len(patch) - 12)[0]:
        raise ValueError('BPS: wrong source file')
    out = bytearray()
    src_rel = tgt_rel = 0
    end = len(patch) - 12
    while p < end:
        x, p = _bps_read(patch, p)
        cmd, ln = x & 3, (x >> 2) + 1
        if cmd == 0:
            out += src[len(out):len(out) + ln]
        elif cmd == 1:
            out += patch[p:p + ln]
            p += ln
        else:
            y, p = _bps_read(patch, p)
            delta = -(y >> 1) if y & 1 else y >> 1
            if cmd == 2:
                src_rel += delta
                out += src[src_rel:src_rel + ln]
                src_rel += ln
            else:
                tgt_rel += delta
                for _ in range(ln):
                    out.append(out[tgt_rel])
                    tgt_rel += 1
    if len(out) != ts or zlib.crc32(out) != struct.unpack_from('<I', patch, len(patch) - 8)[0]:
        raise ValueError('BPS: result CRC mismatch')
    return bytes(out)


# ------------------------------------------------------------------ VCDIFF (RFC 3284)
def _vint(x):
    out = [x & 0x7F]
    x >>= 7
    while x:
        out.append(0x80 | (x & 0x7F))
        x >>= 7
    return bytes(reversed(out))


def _rvint(d, p):
    x = 0
    while True:
        b = d[p]
        p += 1
        x = x << 7 | (b & 0x7F)
        if not b & 0x80:
            return x, p


WINDOW = 8 << 20


def make_vcdiff(src: bytes, dst: bytes) -> bytes:
    ops = list(_ops(src, dst))
    out = bytearray(b'\xD6\xC3\xC4\x00\x00')
    # split the op list into target windows of at most WINDOW bytes
    windows, cur, size = [], [], 0
    for op in ops:
        while True:
            ln = len(op[1]) if op[0] == 'add' else op[2]
            room = WINDOW - size
            if ln <= room:
                cur.append(op)
                size += ln
                break
            if op[0] == 'add':
                cur.append(('add', op[1][:room]))
                op = ('add', op[1][room:])
            else:
                cur.append((op[0], op[1], room))
                op = (op[0], op[1] + room, ln - room)
            windows.append(cur)
            cur, size = [], 0
    if cur:
        windows.append(cur)
    for w in windows:
        copies = [(o[1], o[1] + o[2]) for o in w if o[0] in ('copy', 'src_same')]
        seg_lo = min((a for a, _ in copies), default=0)
        seg_hi = max((z for _, z in copies), default=0)
        data, inst, addr = bytearray(), bytearray(), bytearray()
        tlen = 0
        for o in w:
            if o[0] == 'add':
                inst += b'\x01' + _vint(len(o[1]))
                data += o[1]
                tlen += len(o[1])
            else:
                inst += b'\x13' + _vint(o[2])          # COPY, size follows, mode 0 (VCD_SELF)
                addr += _vint(o[1] - seg_lo)
                tlen += o[2]
        body = _vint(tlen) + b'\x00' + _vint(len(data)) + _vint(len(inst)) + _vint(len(addr)) + data + inst + addr
        if copies:
            out += b'\x01' + _vint(seg_hi - seg_lo) + _vint(seg_lo)
        else:
            out += b'\x00'
        out += _vint(len(body)) + body
    patch = bytes(out)
    if apply_vcdiff(src, patch) != dst:
        raise ValueError('VCDIFF self-check failed')
    return patch


def _default_code_table():
    """RFC 3284 section 5.6: list of 256 (type1, size1, mode1, type2, size2, mode2); types 0 NOOP 1 ADD 2 RUN 3 COPY."""
    t = [(2, 0, 0, 0, 0, 0)]
    t += [(1, s, 0, 0, 0, 0) for s in range(0, 18)]
    for m in range(9):
        t += [(3, 0, m, 0, 0, 0)] + [(3, s, m, 0, 0, 0) for s in range(4, 19)]
    for m in range(6):
        for a in range(1, 5):
            for c in range(4, 7):
                t.append((1, a, 0, 3, c, m))
    for m in range(6, 9):
        for a in range(1, 5):
            t.append((1, a, 0, 3, 4, m))
    for m in range(9):
        t.append((3, 4, m, 1, 1, 0))
    assert len(t) == 256
    return t


CODE_TABLE = _default_code_table()


def apply_vcdiff(src: bytes, patch: bytes) -> bytes:
    if patch[:3] != b'\xD6\xC3\xC4':
        raise ValueError('not VCDIFF')
    hi = patch[4]
    p = 5
    if hi & 0x01 or hi & 0x02:
        raise ValueError('secondary compression / custom code table not supported')
    if hi & 0x04:
        n, p = _rvint(patch, p)
        p += n
    out = bytearray()
    while p < len(patch):
        wi = patch[p]
        p += 1
        seg = b''
        if wi & 0x03:
            sl, p = _rvint(patch, p)
            sp, p = _rvint(patch, p)
            seg = src[sp:sp + sl] if wi & 0x01 else bytes(out[sp:sp + sl])
        _, p = _rvint(patch, p)                      # delta encoding length
        tlen, p = _rvint(patch, p)
        di = patch[p]
        p += 1
        if di:
            raise ValueError('compressed VCDIFF sections not supported')
        dl, p = _rvint(patch, p)
        il, p = _rvint(patch, p)
        al, p = _rvint(patch, p)
        if wi & 0x04:
            p += 4                                    # xdelta3 Adler-32 extension
        data = patch[p:p + dl]; p += dl
        inst = patch[p:p + il]; p += il
        addr = patch[p:p + al]; p += al
        t = bytearray()
        dp = ip = ap = 0
        near, same = [0] * 4, [0] * (3 * 256)
        ni = 0
        while ip < len(inst):
            code = CODE_TABLE[inst[ip]]
            ip += 1
            for typ, size, mode in ((code[0], code[1], code[2]), (code[3], code[4], code[5])):
                if typ == 0:
                    continue
                if size == 0:
                    size, ip = _rvint(inst, ip)
                if typ == 1:
                    t += data[dp:dp + size]; dp += size
                elif typ == 2:
                    t += data[dp:dp + 1] * size; dp += 1
                else:
                    here = len(seg) + len(t)
                    if mode == 0:
                        a, ap = _rvint(addr, ap)
                    elif mode == 1:
                        a, ap = _rvint(addr, ap); a = here - a
                    elif mode < 6:
                        a, ap = _rvint(addr, ap); a += near[mode - 2]
                    else:
                        a = same[(mode - 6) * 256 + addr[ap]] ; ap += 1
                    near[ni] = a; ni = (ni + 1) % 4
                    same[a % (3 * 256)] = a
                    for k in range(size):
                        x = a + k
                        t.append(seg[x] if x < len(seg) else t[x - len(seg)])
        if len(t) != tlen:
            raise ValueError('VCDIFF window size mismatch')
        out += t
    return bytes(out)
