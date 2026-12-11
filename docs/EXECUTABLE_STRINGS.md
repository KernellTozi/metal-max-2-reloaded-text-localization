# Strings in the executables: references and relocation

The game program has 1,823 strings outside the data files:

| Program | Strings | Encoding |
|---|---:|---|
| ARM9 (main executable, BLZ-compressed) | 1,330 | UTF-16LE; a few Shift-JIS |
| ARM9 overlays 0–8 (all load at `0x02274CC0`) | 94 | UTF-16LE |
| Download Play child ARM9 | 399 | UTF-16LE; Shift-JIS frog-race names |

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

Result on the Japanese ROM (step 05): **1,807 `direct`, 14 `inside_block`, 2 `none`.**
The 16 strings without a direct reference carry `info.referencia = sem_ponteiro_direto` in the export.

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

The run keeps its start and end. Strings stay in their original order. Alignment is 4 when every string of the
run started on a multiple of 4, otherwise 2 for UTF-16 and 1 for Shift-JIS. If the run does not have room, the tool
says how many bytes are needed and how many are available: shorten other strings of the same run.

A run is **never** laid out again when:

1. one of its strings is reached by anything other than a `direct` pointer (`adr_*`, unaligned, `inside_block`,
   `none`);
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
| Runs laid out again | 87 (1,092 strings) |
| Pointers rewritten | 837 (ARM9 + overlays), 470 (child) |
| Pointers followed after the rebuild that reach the expected text | 1,525 of 1,525 |
| Bytes changed outside the rewritten runs and pointer words | 0 |
| Runs refused by a blocker | 21 |
| Runs where the test's own longer text did not fit | 3 |
| ROM rebuilt (ARM9 BLZ into its original size), files read back identical | yes |

Synthetic tests: `tools/testes/test_exepack.py` (fits in place, needs the flag, run laid out again, no room, pointer
into the middle, suspicious string, no pointer).

**Pending (gameplay):** whether the screens that show relocated strings display them, and whether any rewritten
word was data rather than a pointer.
