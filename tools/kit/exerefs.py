"""How the code reaches a string of an executable (ARM9 / overlays / child ARM9): evidence, not proof.

For a string at address A of a program (`group` of projeto.EXECUTAVEIS: the main ROM or the Download Play child),
every executable file of the same program is searched for:

| kind              | what was found                                                                  | strength |
|-------------------|---------------------------------------------------------------------------------|----------|
| direct            | an aligned u32 == A (a literal pool entry of ARM/Thumb code, or a data table)   | strong   |
| direct_unaligned  | a u32 == A at an address that is not a multiple of 4 (packed data)              | weak     |
| adr_arm           | an ARM `ADD/SUB Rd, PC, #imm` whose result is A                                  | strong   |
| adr_thumb         | a Thumb `ADR Rd, #imm` (`ADD Rd, PC, #imm`) whose result is A                    | weak (any halfword 0xA0xx-0xA7xx decodes as one) |
| inside_block      | no reference to A, but a direct reference to an earlier string of the same      | calculated: base + offset (HYPOTHESIS) |
|                   | contiguous run of strings (the code may add an offset to the run's start)       |          |
| table_base        | a direct reference that the code also uses to read past the end of the string   | the string must not move |
| code_word         | an aligned u32 == A inside the code that no LDR loads: probably instructions    | not a pointer |
| none              | nothing of the above                                                            | NOT proof that the string is unused |

Overlays of this game all load at the same address, so a value that points into the overlay area may belong to any
overlay that is loaded at that moment: `holders` lists where each reference sits; which overlay is resident is a
run-time fact (gameplay).
"""
from __future__ import annotations

import collections
import struct


def _ror(v, r):
    return ((v >> r) | (v << (32 - r))) & 0xFFFFFFFF if r else v


class Program:
    """files = [(name, data, load address)] of one program; code_end = {name: offset where its code ends and only data
    follows} (projeto.EXECUTAVEIS, codigo_ate), for the two kinds that need it (table_base, code_word)."""

    def __init__(self, files, code_end=None):
        self.files = files
        self.code_end = {k: v for k, v in (code_end or {}).items() if v}
        self._literals = {}
        self.direct = collections.defaultdict(list)
        self.unaligned = collections.defaultdict(list)
        self.adr_arm = collections.defaultdict(list)
        self.adr_thumb = collections.defaultdict(list)
        for name, d, base in files:
            n = len(d) // 4 * 4
            for pos, (v,) in zip(range(0, n, 4), struct.iter_unpack('<I', d[:n])):
                self.direct[v].append((name, pos))
                # ARM data processing, immediate operand, Rn = PC: ADD (0x028F....) / SUB (0x024F....), S = 0
                op = v & 0x0FFF0000
                if op in (0x028F0000, 0x024F0000) and v >> 28 != 0xF:
                    imm = _ror(v & 0xFF, 2 * ((v >> 8) & 0xF))
                    tgt = base + pos + 8 + (imm if op == 0x028F0000 else -imm)
                    self.adr_arm[tgt & 0xFFFFFFFF].append((name, pos))
            for pos in range(0, len(d) - 1, 2):
                h = d[pos] | d[pos + 1] << 8
                if h & 0xF800 == 0xA000:                       # ADR Rd, #imm8*4
                    tgt = ((base + pos + 4) & ~3) + (h & 0xFF) * 4
                    self.adr_thumb[tgt].append((name, pos))
            for k in (1, 2, 3):
                m = (len(d) - k) // 4 * 4
                for pos, (v,) in zip(range(k, k + m, 4), struct.iter_unpack('<I', d[k:k + m])):
                    if 0x02000000 <= v < 0x02400000:          # main RAM only: keeps the index small
                        self.unaligned[v].append((name, pos))

    def kinds(self, addr: int, length: int = 0) -> dict:
        """{kind: holders} of EVERY kind of reference found for addr (direct, adr_arm, direct_unaligned,
        adr_thumb). classify() gives only the strongest one; code that MOVES a string must look at all of them: a
        direct pointer can be rewritten, the other kinds cannot. Two more kinds come from looking at who holds a direct
        reference, only in files whose code/data limit is known (code_end):
        - table_base: with length = bytes of the string, a literal that the code uses to read BEYOND the string
          (`LDR Rx, =A` then `LDR Ry, [Rx, #n]`, n >= length): the compiler reused the address of a string as the base of a
          table that follows it. Moving the string breaks that table;
        - code_word: an aligned word of the code area that no PC-relative LDR loads: most likely two instructions."""
        out = {}
        for kind, idx in (('direct', self.direct), ('adr_arm', self.adr_arm),
                          ('direct_unaligned', self.unaligned), ('adr_thumb', self.adr_thumb)):
            if idx.get(addr):
                out[kind] = list(idx[addr])
        for name, pos in self.direct.get(addr, ()):
            if pos >= self.code_end.get(name, 0):
                continue
            if pos not in self.literals(name):
                out.setdefault('code_word', []).append((name, pos))
            elif length and self._reads_beyond(name, pos, length):
                out.setdefault('table_base', []).append((name, pos))
        return out

    def literals(self, name):
        """{offset in the file: [offsets of the LDR instructions that load it]} for the code area of one file."""
        if name not in self._literals:
            d, base = next((d, b) for n, d, b in self.files if n == name)
            end, out = self.code_end.get(name, 0), collections.defaultdict(list)
            for p in range(0, min(end, len(d) - 1), 2):
                h = d[p] | d[p + 1] << 8
                if h & 0xF800 == 0x4800:                                        # Thumb LDR Rd, [PC, #imm8*4]
                    out[((base + p + 4) & ~3) + (h & 0xFF) * 4 - base].append(p)
                if p % 4 == 0 and p + 4 <= len(d):
                    w = struct.unpack_from('<I', d, p)[0]
                    if w & 0x0F7F0000 == 0x051F0000:                            # ARM LDR Rd, [PC, #+-imm12]
                        out[p + 8 + (w & 0xFFF) * (1 if w & 0x800000 else -1)].append(p | 1)
            self._literals[name] = out
        return self._literals[name]

    def _reads_beyond(self, name, pos, length):
        """A Thumb LDR of this literal is followed (12 instructions, same register, no branch) by a load at an offset
        past the end of the string."""
        d = next(d for n, d, _ in self.files if n == name)
        for p in self.literals(name)[pos]:
            if p & 1:
                continue                                                        # ARM code: not looked at
            r = d[p + 1] & 7
            for q in range(p + 2, min(p + 26, len(d) - 1), 2):
                i = d[q] | d[q + 1] << 8
                op, n = i >> 12, i >> 6 & 31
                if op in (6, 7, 8) and i >> 3 & 7 == r and n * {6: 4, 7: 1, 8: 2}[op] >= length:
                    return True
                if op in (0xB, 0xD, 0xE, 0xF) or (op in (6, 7, 8) and i & 0x800 or op in (0, 1)) and i & 7 == r \
                        or op in (2, 3, 4) and i >> 11 != 5 and i >> 8 & 7 == r:
                    break                                                       # a branch, or the register changed
        return False

    def classify(self, addr: int, block_start: int | None = None):
        """(strongest kind, holders) for a string at virtual address addr; block_start = address of the first string
        of the contiguous run of strings that holds it (None = not in a run). Other kinds may exist too: kinds()."""
        for kind, idx in (('direct', self.direct), ('adr_arm', self.adr_arm)):
            if idx.get(addr):
                return kind, idx[addr]
        if self.unaligned.get(addr):
            return 'direct_unaligned', self.unaligned[addr]
        if self.adr_thumb.get(addr):
            return 'adr_thumb', self.adr_thumb[addr]
        if block_start is not None and block_start != addr and self.direct.get(block_start):
            return 'inside_block', self.direct[block_start]
        return 'none', []


def runs(spans, max_gap=4):
    """{start offset of a string: start offset of its run}. spans = sorted [(start, end)] of the strings of a file;
    strings separated by at most max_gap bytes (NUL terminators and alignment padding) form one run."""
    out, run_start, prev_end = {}, None, None
    for s, e in sorted(spans):
        if prev_end is None or s - prev_end > max_gap:
            run_start = s
        out[s] = run_start
        prev_end = e
    return out
