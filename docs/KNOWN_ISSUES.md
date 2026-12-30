# Known issues and limits

## How claims are classified

| Word | Meaning |
|---|---|
| **proven** | seen in every file, or shown by a test whose result is recorded here |
| **estimated** | reviewed by sampling or by format, not item by item |
| **internal** | text that exists in the data but is not meant for players (debug, keys, notes) |
| **potentially visible** | text that may reach the screen; nobody has checked where or whether it does |
| **gameplay-confirmed** | seen on screen in a build made with these tools |
| **hypothesis** | a reasoned guess |
| **pending** | needs a check in game or in the code |

**One complete translation (Japanese to Brazilian Portuguese) was built with these tools and played by its translator.** It also
changes the program, which the toolkit does not do. What was seen on screen is marked *seen* in
[IN_GAME_LIMITS.md](IN_GAME_LIMITS.md); everything else here is as confirmed as its own line says. Playing one translation does not prove every screen, nor
another language.

How each tool and module is rated (validated, reviewed, experimental, maintainer): [TOOLS_MAP.md](TOOLS_MAP.md) and
[MODULES.md](MODULES.md). Validation levels of a translation (text, structural, dry run, build, patches verified;
gameplay is never automated) are written by step 14 in `saida/validacao/resumo.json` (`level`, `not_checked`).
A check without the original ROM is the text level only: it does not show that the build works.

## Coverage of the text

| Claim | Class |
|---|---|
| 32,705 texts exported. Each is read back at its offset with the same bytes. | proven (step 12) |
| 611 files are fully covered by the exported byte ranges | proven (step 12) |
| 241 binary files (collision, camera, animation, map, model data) have byte pairs that only look like kanji | estimated (reviewed by format); 27 short ARM9 spans reviewed one by one |
| 1,487 raw-scan candidates kept apart | estimated noise (reviewed) |
| Debug menus, development notes (25), script keys (263), the internal map-ID list (826) | internal |
| Script literals (`.NUT`) other than keys and debug | potentially visible; which ones appear is pending |
| Executable strings without a direct pointer (17: 16 reached as base + offset, 1 with no reference found) | potentially visible; pending |
| Executable strings with a direct pointer and another kind of reference (8) | proven (step 05); never relocated |
| `0x02106B40`: a string whose address the code also uses as the base of the table after it | proven in the code and seen: moved without that care, the prize shop stops the game. Never relocated since 2.2.0 |
| Executable strings flagged suspicious (33: one character, or mixed with ASCII) | hypothesis: some are labels, some are data. 5 words of one letter that the game does show are no longer in this list since 2.2.0; refused unless `--allow-suspicious` |
| Text drawn in images: 245 images with text (138 Japanese) | estimated: visual review of all 12,498 images, corrected in 2.2.0 by two comparisons; a few may still be missing |

A byte scan has blind spots. Until 2.1.1 the export missed 36 strings of the executables: those that
follow a data field with no NUL in between, and texts made only of full-width letters and digits. They were found by
comparing the result with other evidence, not by the scan itself, and are now covered by tests. Until 2.1.2 it missed 38
more: labels already in Latin letters or signs in the original, and texts of one to three kanji with no kana. Step 05 now follows every
pointer of the programs and lists pointed text that is not in the export. The list of images was also incomplete: 121 more with text were found
by comparing it with the list of another game of the series and with the images redrawn for a translation. Another kind may exist.
If you find a text that is not in [`data/mapa_de_textos.tsv`](../data/mapa_de_textos.tsv), please report it.

## What a translation can and cannot do today

| # | Limit | Class | Effect | Way around |
|---|---|---|---|---|
| 1 | Executable strings longer than their slot | tool limit | Allowed only with `--allow-exe-repack`, only inside their run, only when every string of the run is reached by direct pointers and by no other kind of reference (2.1.0 looked only at the strongest kind: fixed in 2.1.1). Blocked runs: see [EXECUTABLE_STRINGS.md](EXECUTABLE_STRINGS.md) (pointer into the middle, ADR or unaligned reference, suspicious string, base + offset access, pointer from another overlay, mixed encodings). | Shorter wording |
| 2 | A data word equal to a string address is rewritten with the real pointers | proven (one crash seen in game, one more word found in the code: [EXECUTABLE_STRINGS.md](EXECUTABLE_STRINGS.md) §1) | Possible corruption, only when strings are relocated. Since 2.2.0 two cases are recognised and refused: a string address that is also the base of a table, and a word of the code area that no instruction loads | Check every screen with relocated strings |
| 3 | Fonts have no accented Latin letters | proven | Refused by step 14 until glyphs are added | `--glyphs` ([REINSERTION.md](REINSERTION.md) §5); glyphs are drawn by hand |
| 4 | Script literals (`.NUT`) are Shift-JIS | proven | No accented Latin letters there | Most are keys, flags or debug |
| 5 | Line widths: the speech window is measured (236 px); the other groups are checked against their widest original line, not each real window | tool limit | A line can pass the check and still overflow a narrow window. Substitutions (`$_0`, `%s`…) are estimated (`LARGURA_SUBSTITUICAO` characters of the widest glyph), also when choosing the widest branch of a condition | Emulator test |
| 6 | Name buffers (fixed sizes in memory for item, enemy, place and skill names) are known but not checked by step 14 | proven in the code, seen | Item, enemy, skill and WANTED names are cut at 11 characters, places at 15 | [IN_GAME_LIMITS.md](IN_GAME_LIMITS.md) §1 |
| 7 | 123 `.NAM` strings have no known reference table (119 with none in any file, 4 disputed) | proven (all 16,628 files searched) | They change only in place (same length or shorter) | [REINSERTION.md](REINSERTION.md) §4 |
| 8 | The `ITEM` font draws the title menu and the lists of items, skills and status screens | seen; the list of screens may not be complete | Characters missing there are only a warning | Add glyphs to both `LC12` and `ITEM` |
| 9 | Larger tile sets from step 17 are not checked against video memory | pending | A screen may show garbage if too many tiles are added | Few new tiles; emulator test |
| 10 | The ROM is nearly full: about 674 KiB free of 64 MiB | proven | A build whose files grow more than that passes the size of the original chip. Since 2.1.2 moved files are placed in the room they free, and the report of step 15 says `larger_than_the_original_chip: true` when that is not enough. A bigger ROM declares a 128 MiB chip in its header; a build of 67.2 MB opens in the melonDS emulator (seen); whether a given flash cart accepts it is pending | Fewer or smaller new files |
| 11 | ASCII and kana of `LC12` must keep their glyph numbers | proven in the code, seen | A black screen when the game starts | [IN_GAME_LIMITS.md](IN_GAME_LIMITS.md) §4; `--glyphs` only adds characters |
| 12 | An ASCII `%` in a text is read as a printf format | seen (help texts) | The game stops | Refused by step 14 since 2.2.0; write U+FF05 |

## Data and formats

- **`.NAM` references** (proven by data, step 13):
  - 33 tables reach 5,732 of 5,855 strings.
  - Other references may exist in code (hypothesis). That is why a longer string is appended and its old slot is
    kept: a missed reference still shows the original text instead of garbage.
  - *Pending:* check item, enemy and message names in game.
  - Four boundaries between neighbouring tables are decided by hand in `projeto.NAM_AJUSTES`, and proved again on the bytes of your
    ROM each time. One of them is a correction: until 2.1.2 the table of `WANTED_INFO` had one record too many. That
    field is the first drink of the list of the bars. Any build that changed the length of those texts got a drink with
    no name in a bar, and the game stopped when it was chosen (seen).
- **Fixed-width pools** (`SYSWORD_SUBABILITYNAME`):
  - its strings have equal length, so a reference would be index × width (computed);
  - written in place only.
- **`NPCT` +28** (proven): a `NAME` offset in 4,718 of 4,723 records. The other 5 (one debug map) hold the value 1
  and are left untouched.
- **Script lookup keys** (proven by data):
  - NPC and town names are found by the CRC32 of the Japanese name in Shift-JIS;
  - those literals are refused by step 14.
- **Script labels of dialogue IDs:**
  - 1,093 found as text (proven);
  - 7,838 rebuilt by numeric variation. These are hints with a known chance of CRC32 coincidence (about 614
    expected), never keys ([TRANSLATOR_TOOLS.md](TRANSLATOR_TOOLS.md)).
- **Speakers of dialogue lines:** inferred from label prefixes for 9,377 of 19,973 pages (hypothesis per line).

## Rebuild

- **Download Play child** (proven): `child.srl` ends with a 0x88-byte RSA signature (`ac` magic).
  - A real DS checks it before running a Download Play program, and it cannot be recomputed.
  - A translated child will likely run in emulators only (hypothesis).
  - Leaving the child untranslated avoids the problem.
- **ARM9 recompression** (proven by test): the image must still compress into its original size.
  - In-place edits and relocation inside runs keep it compressible enough.
  - An error is raised otherwise.
- **Result is a trimmed ROM** when files grow: the padding after the used area is dropped. Emulators and flash carts
  accept this (hypothesis, common practice).
- **Patches** (proven by test): `.bps` and `.xdelta` are applied to the original during the build and must give the
  new ROM.
  - The synthetic tests also decode both with a second, separately written decoder.
  - The Linux CI job applies the VCDIFF test patches with the xdelta3 program (`xdelta3 -d`): passing since
    2.1.0 (proven by CI). The only cases left out are an empty target file, which xdelta3 refuses to write
    ("nothing to output"); our own decoder covers them.
- **Secure-area checksum** (header `0x6C`): untouched. The ARM9 is rebuilt without changing its first 0x4000
  bytes, and changing those bytes is refused.

## Inputs and reports

- **Mixed extractions** (proven by test): step 14 checks the manifest of every source folder, not only the first,
  and lists files present in the extracted folders that the manifest does not know (left by an older extraction)
  or that are missing. Step 00 refuses to extract into a folder that already holds an extraction. Nothing is
  deleted for you.
- **Graphics from step 17** are checked against the file in the ROM given with `--rom` (SHA-256), not only
  against the extracted folder.
- **TSV provenance is optional**: a plain TSV from any tool still works; step 14 says "provenance not
  verifiable" (warning) and still compares the optional `original` column.
- **Reports**: step 14 removes its old reports when it starts; if it stops on an unexpected error, `resumo.json`
  says `status: failed` and why. Step 15 delivers all or nothing: the report is moved last, and a failed move
  removes the outputs that this run had already moved.
