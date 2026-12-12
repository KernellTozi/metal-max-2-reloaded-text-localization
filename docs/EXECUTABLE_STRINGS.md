# Strings in the executables: references and relocation

The game program has 1,852 strings outside the data files:

| Program | Strings | Encoding |
|---|---:|---|
| ARM9 (main executable, BLZ-compressed) | 1,343 | UTF-16LE; a few Shift-JIS |
| ARM9 overlays 0–8 (all load at `0x02274CC0`) | 107 | UTF-16LE |
| Download Play child ARM9 | 402 | UTF-16LE; Shift-JIS frog-race names |

They are exported by `tools/02_exportar.py` (category `executavel`). `tools/05_verificacao_profunda.py` tells how
the code reaches each one. `kit/exepack.py` lets a translation make a string **longer** in some cases.

## 1. How a string is reached

`kit/exerefs.py` indexes the whole program: the ARM9 plus every overlay (or the child ARM9 alone). For a string
starting at address *A*, it looks for:

| Kind | What it is | Counted as a pointer the tools may rewrite |
|---|---|---|
| `direct` | an aligned 32-bit word equal to *A*: tables of string pointers and literal pools loaded with `LDR` (ARM or Thumb) | yes |
| `adr_arm` | an ARM `ADD/SUB Rd, PC, #imm` that computes *A* | no |
| `direct_unaligned` | the 32-bit value *A* at an odd position | no |
| `adr_thumb` | a Thumb `ADR Rd, #imm` that computes *A* | no |
| `inside_block` | no reference to *A*; the first string of its contiguous block is referenced: base + offset, or a fixed-size record | no |
| `none` | nothing found | no |

Result on the Japanese ROM (step 05): **1,835 `direct`, 16 `inside_block`, 1 `none`.**
7 of the 1,835 strings also have another kind of reference (step 05 column `todos_os_tipos`); they are never moved.
The 17 strings without a direct reference carry `info.referencia = sem_ponteiro_direto` in the export.

> Version 2.0 reported 410 strings without a direct pointer. That was wrong. 394 of them do have one: the older
> reader missed pointers to strings that follow an ASCII identifier ending in a single NUL byte (for example
> `ShopInn\0`).

A string that has no pointer the tools can find **is not proven unused**. It can be reached by an address computed
at run time. Those strings are kept where they are.

## 2. Writing a translation

| Case | What happens | Status |
|---|---|---|
| The new string fits the bytes of the old one | written in place; the rest is filled with zero bytes; nothing else moves | proven (step 16, every string) |
| It is longer, without `--allow-exe-repack` | refused by steps 14 and 15 | — |
| It is longer, with `--allow-exe-repack` | its **run** (the strings stored one after the other around it) is laid out again in the same bytes, and every `direct` pointer to a moved string is rewritten, in every file of the program | proven by test, see §3; in-game effect **pending** |

Before anything is written, every string of a run that holds a change is checked against the bytes really in the
file: the address is inside the file, the bytes there are the exported text in its own encoding, the terminator
follows, a UTF-16 string starts on an even address, and no other exported string overlaps it. A record that does
not match (an export of another ROM version, a wrong offset) stops the build. Each string is written in its own
encoding: a run that mixes UTF-16 and Shift-JIS can change in place, but is never laid out again.

The run keeps its start and end. Strings stay in their original order. Alignment is 4 when every string of the
run started on a multiple of 4, otherwise 2 for UTF-16 and 1 for Shift-JIS. If the run does not have room, the tool
says how many bytes are needed and how many are available: shorten other strings of the same run.

A run is **never** laid out again when:

1. one of its strings is reached by anything other than a `direct` pointer (`adr_*`, unaligned, `inside_block`,
   `none`), **also when it has a `direct` pointer as well**: only direct pointers can be rewritten
   (`Program.kinds()` lists every kind; 2.1.0 looked only at the strongest one, fixed in 2.1.1). A reference whose
   holder lies inside the bytes of an exported string is ignored: those bytes are text, and any halfword
   `0xA0xx`–`0xA7xx` of a text decodes as a Thumb `ADR`;
2. a pointer points into the middle of a string of the run;
3. one of its strings is flagged suspicious (`info.suspeito`: one character, or mixed with ASCII letters; may be
   data);
4. it is in an overlay and a pointer to it is in another overlay. All overlays load at the same address, so that
   pointer may belong to a different overlay;
5. there are non-zero bytes between its strings, or it mixes encodings;
6. a pointer word that would be rewritten lies inside a run being rewritten (string bytes that look like an
   address).

Not done on purpose:

- moving a string to free space elsewhere;
- making the ARM9 bigger. The ARM9 must still compress to its original size with BLZ; the overlays follow it in
  memory.

Each of those needs knowledge of the memory map that data alone cannot give.

### The risk that remains

A 32-bit data word can equal a string address by coincidence: a number, a colour, a pair of halfwords. Such a word
would be rewritten too. The tools reduce the risk (only aligned words, only runs with no
other kind of reference), but cannot remove it. Every relocated string must be seen in game.

## 3. Evidence

On the Japanese ROM, part C of `tools/16_ida_e_volta.py` does the following:

1. In every run of at least two strings that has no blocker, it makes the **first string longer** and the others
   shorter.
2. It rebuilds the program and recompresses the ARM9 with BLZ.
3. It follows every pointer and checks every byte.

| Result | Value |
|---|---:|
| Runs laid out again | 72 (1,021 strings) |
| Pointers rewritten | 775 (ARM9 + overlays), 468 (child) |
| Pointers followed after the rebuild that reach the expected text | 1,438 of 1,438 |
| Bytes changed outside the rewritten runs and pointer words | 0 |
| Runs refused by a blocker | 25 |
| Runs where the test's own longer text did not fit | 3 |
| ROM rebuilt (ARM9 BLZ into its original size), files read back identical | yes |

Synthetic tests: `tools/testes/test_exepack.py` (fits in place, needs the flag, run laid out again, no room, pointer
into the middle, suspicious string, no pointer) and `tools/testes/test_consolidation.py` (a direct pointer plus an
ARM `ADR` to the same string, Thumb look-alikes inside text, mixed encodings, original bytes, terminator, alignment,
overlap, characters that the encoding cannot hold).

Version 2.1.0 relocated 87 runs (1,092 strings, 1,525 pointers). In 2.1.1 one more run is blocked: step 05 now
lists every kind of reference, and 6 strings have a direct pointer **and** another kind (an `ADR` or an unaligned
reference), which 2.1.0 did not see. 2.1.2 knows 29 more strings, so the runs are longer and some have other
blockers: the table above is the result of this version.

**Pending (gameplay):** whether the screens that show relocated strings display them, and whether any rewritten
word was data rather than a pointer.
