# Changelog

## 2.2.0 — 2026-12-30 — what a complete translation taught us

A complete translation (Japanese to Brazilian Portuguese,
[published as patches](https://github.com/KernellTozi/metal-max-2-reloaded-pt-br)) was built with this toolkit and
played. This version brings back every correction that it needed: texts left out, wrong explanations, limits of the
program and defects of the tools. No key of 2.1.2 changed: a translation made with it still loads.

### Read this first if you already have a build

- **A drink with no name in a bar stops the game.** Until 2.1.2 step 13 took one field too many for the table of `WANTED_INFO`:
  it is the first drink of the list of the bars, and any build that changed the length of those texts rewrote it. Run step 13
  again and rebuild.
- **`--allow-exe-repack` could move a string that is also the base of a table** (`0x02106B40`): the shop that gives the prizes
  for stamps stops the game. Rebuild.
- **An ASCII `%` in a text can stop the game** (seen in the help). Step 14 now refuses it; write `％` (U+FF05).

### New

- **[docs/IN_GAME_LIMITS.md](docs/IN_GAME_LIMITS.md)**: the limits of the program, with addresses and how each one is known. Names
  cut at 11 characters, descriptions at 61, notices at 42, plates at 15; spacing of each kind of text; the usable width of
  the speech window; what must not be done to the fonts; an area of the program that can be reused; a defect of the
  original battle screen; texts that nobody sees.
- **38 executable strings** that were left out: labels already in Latin letters or signs in the original (`exp:`, `gold:`,
  `OK`…), the stamp of the WANTED poster, texts with only kanji, the signs of the naming keyboard. 32,705 texts, 1,890 in the
  executables.
- **121 images with text** that were missing from the list, and some classes corrected: 245 images, 138 with Japanese.
- **Step 05 follows the pointers in the other direction** and lists pointed text that is not in the export
  (`apontados_fora_da_exportacao.tsv`).
- New warnings and errors in step 14: `@xNNN` to be worked out again, `%`.

### Fixed

- **`@xNNN` was explained wrong.** It is not a column: it steps back NNN pixels from the end of the text already drawn. A
  translation has to change the number, and step 14 refused that. It is now a warning.
- **Widths** (`kit/widths.py`): the program adds 1 pixel after every character and gives the space 6 pixels in the speech
  window. Both were ignored, so a line of 35 letters came out about 35 pixels too short. The speech window (236 pixels) is
  now a limit of its own.
- **Executable strings** (`kit/exerefs.py`, `kit/exepack.py`): two new kinds of reference, `table_base` and `code_word`, stop a
  relocation that would break the program.
- **Five words of one letter** (an animal, two sizes, also in the Download Play program) were flagged as possible data and refused. They
  are words of the game, checked by hand, and the 108 strings next to each pair of sizes can now be relocated.
- **A pointer in the secure area** (the first 0x4000 bytes of the ARM9) cannot be rewritten: the run is now refused with that reason,
  instead of failing at the end of the build.
- **References of the `.NAM` pools** (step 13): the table of `WANTED_INFO` has 67 records, not 68; five disputed fields of
  `SYSWORD_ZOKUSEI`, `SETUMEI_ZOKUSEI` and `SETUMEI_TOKUSEI` are decided. 5,732 of 5,855 strings reached.
- **Images** (step 17, `kit/gfx.py`): an indexed PNG is imported by index, not by colour. Before, two palette entries of the same
  colour were mixed, and outlines got transparent holes. A compressed texture whose compressed and original sizes are equal
  was read as if it were not compressed: garbage on export.
- **ROM larger than 64 MiB** (`kit/rombuild.py`): the final check stopped the build because of the padding after the old end. That
  area is now checked for what it is: only files of the ROM or `0xFF`.
- **Step 11** failed when it was the first one to run after the extraction (missing output folder).
- **The `ITEM` font** is no longer a guess: it draws the title menu and several lists.
- The page about relocation said how a step was "pending" that the CI has been doing since 2.1.0.

### Tests

- 19 new synthetic tests, one or more per correction (`test_corrections.py`; 135 in all).
- Step 16 grows the first string of a run that can grow: runs that start with a one-letter word are now tested too.
- The texts, images and fonts of that translation were built again with this version: 25,815 texts, 139 replaced files,
  67,242,616 bytes, read back right. Two choices of that translation had to be allowed for the test: one message with four extra
  pauses, which step 14 refuses, and a narrower space in the speech window, which it changes in the program.
- The full round trip: see [docs/TESTING.md](docs/TESTING.md).

## 2.1.2 — 2026-12-11

Corrections only, found while the same method was applied to another game.

### Fixed

- **36 executable strings were missing** and are now exported (ARM9, overlays and Download Play child). They follow a data
  field with no NUL in between, or are made only of full-width letters and digits: some menu questions, minigame help
  titles, two pages of a diary, shop messages. If you have a translation of 2.1.1, export again and translate
  the new keys; the other keys did not change.
- **7 strings removed: they were not text** (ASCII names and formats read as UTF-16). A translation that holds one of
  them now gets `unknown file/key` in step 14. Totals: 32,667 texts, 1,852 in the executables.
- **Images that nobody edited were counted as edited** (step 17 `import`): the colour of transparent pixels made 7 of 24
  2D images differ from the original. The files rebuilt from them were identical, so no build was damaged, but the report was
  wrong and an edited tile sheet could be mixed with an unedited screen. Whether a screen was edited is now decided
  against the original files, and a sheet and its screen edited together are refused with a clear message.
- **Builds larger than the original chip** (`kit/rombuild.py`): files that grew were always written at the end, so a full
  translation could pass 64 MiB although the room they left was free. That room is now used when needed, the report says
  `larger_than_the_original_chip`, and the result is checked for files that overlap.

### Tests

- 15 new synthetic tests for these points (116 in all).

## 2.1.1 — 2026-12-11 — consolidation: fixes, reuse docs, reliability

The end of the intensive development phase. Each point of an external review was first reproduced with a test
against 2.1.0 (22 of the 27 new tests fail there), then fixed; points that were already right are listed as such.
No feature was removed. Nothing changes for a translation that 2.1.0 accepted, except where 2.1.0 was wrong.

### Fixed

- **Executable strings reached by two kinds of reference** (`kit/exerefs.py`, `kit/exepack.py`): a string with a
  direct pointer *and* an ARM `ADR` (or an unaligned reference) could be moved, because only the strongest kind
  was looked at. `Program.kinds()` now lists every kind, and a run is moved only when direct pointers are the only
  references. Thumb `ADR` look-alikes inside the bytes of exported text are ignored, as before. Step 05 writes
  every kind (`todos_os_tipos`) and counts strings with more than one: 6 on the Japanese ROM. The round trip now
  relocates 86 runs (1,057 strings, 1,490 pointers followed, 0 wrong) instead of 87; 22 runs are blocked.
- **Mixed encodings in a run**: each string is written in its own encoding (UTF-16 or Shift-JIS); the room check
  already did this. A mixed run can change in place and is never laid out again.
- **Original bytes**: before writing a run, every string with its neighbours is checked against the file: inside
  the file, bytes equal to the exported text in its encoding, terminator present, UTF-16 on an even address, no
  overlap with another exported string, characters writable in the encoding.
- **Conditions and choices** (`kit/codes.py`): `$?s($_0,$_1)` → `$?s($_1,$_0)` was accepted. Each branch now
  keeps the substitutions and nested conditions it holds; words still move freely.
- **Widest branch** (`kit/widths.py`): the branch of a condition used for the width check now counts its
  substitutions (`$_0`, `%s`) at their estimated width, not only its letters.
- **Extraction provenance** (`comum.manifesto`): every source folder is checked, not only the first one. Folders
  from different ROMs, a folder without a manifest, and files that the manifest does not list or that are missing
  are reported by step 14. Step 00 refuses to extract into a folder that already holds an extraction. Nothing is
  deleted for you.
- **Graphics from step 17** are checked against the file in the ROM of `--rom`, not only the extraction.
- **Stale reports** (step 14): old reports are removed when it starts; an unexpected error leaves
  `resumo.json` with `status: failed` and the error.
- **Partial delivery** (step 15): outputs are moved with the report last; a failed move removes what this run had
  already moved. The refusal to overwrite anything is unchanged.
- **Docs**: the test count of 2.1.0 (73, not 72); the xdelta3 status (passing in CI since 2.1.0); `mm2r.py
  pipeline` does not extract; coverage wording limited to what a byte scan can show; totals with and without the
  826 internal map IDs.

### Added

- **Optional TSV provenance** (`kit/translation.py`): a `source_sha256` column or a side file
  `<name>.tsv.source.json`. A plain TSV still works; step 14 then says "provenance not verifiable".
- **Validation levels** in the reports: `level` in step 14 `resumo.json`, `checks.levels` in the step 15 report (text, structural, dry_run, build,
  patches_verified) and `not_checked` (always gameplay). Without `--rom`, only the text level runs.
- [docs/TOOLS_MAP.md](docs/TOOLS_MAP.md): every tool with inputs, outputs, dependencies, modules, reliability and
  limits; which ones work alone.
- [docs/MODULES.md](docs/MODULES.md): how to use each module alone, with synthetic examples that the tests run.
- README and AGENTS.md: what the repository is and is not (a reference and an optional toolkit, not a required
  method); CI badge.
- Tests: `test_consolidation.py` (27: one or more per fixed point), `test_docs_examples.py` (runs every example of
  MODULES.md). 101 tests in all.

### Checked and already right in 2.1.0

- reordering substitutions outside conditions, and words inside branches, was and is accepted;
- the room check of a mixed-encoding run already used each string's own encoding;
- a plain TSV without provenance was and is accepted;
- Thumb look-alikes inside text were already ignored when the run had no other reference.

## 2.1.0 — 2026-12-11 — graphics, safer checks, longer executable strings

This version follows an external audit of 2.0.1. Each point was checked against the code and the data before
changing anything; the results are recorded in the docs with their evidence class
([KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md)).

### Added

- **Graphics** (`tools/17_graficos.py`, `kit/gfx.py`, `kit/png.py`), standard library only:
  - export to PNG, one image or a batch, with a JSON sidecar and a JASC palette;
  - rebuild of `.TEX` (all seven formats, including 4×4 compressed; raw, LZ11 and RLE chunks), `NCGR`, `NSCR`
    (text and affine) and `NCLR` from edited PNGs;
  - sizes and formats kept; unedited pixels keep their stored values;
  - screens reuse tiles (with flips) or append new ones when safe;
  - every rebuilt file is decoded again and compared.
  
  See [GRAPHICS.md](docs/GRAPHICS.md).
- **Longer executable strings** (`kit/exerefs.py`, `kit/exepack.py`, `--allow-exe-repack`): a string moves inside its
  run and every direct pointer to it is rewritten, across the ARM9 and overlays or in the child. It is refused
  wherever a run has any other kind of reference. See [EXECUTABLE_STRINGS.md](docs/EXECUTABLE_STRINGS.md).
- **Structural check of control codes** (`kit/codes.py`):
  - window and page sequence;
  - choices and their option count;
  - nested conditions;
  - substitutions, which may be reordered;
  - printf order.
- **Fonts and widths** (`kit/widths.py`): each text is checked against the font that draws it. Every line is measured
  in pixels with the font's own advance widths. Choices, conditions and substitutions are accounted for.
- **Provenance:**
  - the SHA-256 of the source ROM and the toolkit version are written into every report and every `.pot` header;
  - step 14 refuses mixed sources (`--allow-other-source`);
  - a changed `msgid` is an error (`--allow-changed-msgid`).
- **Safer builds:** step 15 stages every output in a temporary folder, reads the ROM back, applies both patches to the
  original and compares, and only then moves the files into place. Existing outputs and the original ROM are
  refused.
- **Tools for translators** (`tools/18_traducao.py`, `tools/mm2r.py`):
  - progress per category;
  - repeated and inconsistent translations;
  - glossary export and check;
  - JSON lines with context (map, inferred speaker, script label and how it was found, neighbours, font, width
    limit);
  - dialogue grouped by map, speaker or event;
  - one entry point for every step.
  
  See [TRANSLATOR_TOOLS.md](docs/TRANSLATOR_TOOLS.md).
- **Script labels:** step 11 records whether each label was found as text (1,093) or rebuilt by variation (7,838,
  with the expected number of CRC32 coincidences). Step 02 exports this as `info.rotulo_origem`.
- **Round trip, part C:** 87 executable runs (1,092 strings) relocated with longer text on the Japanese ROM; 1,525
  pointers followed after the BLZ rebuild, all correct; 0 bytes changed outside the runs and pointers.
- **CI:** GitHub Actions on Windows and Linux, Python 3.11 and 3.13, synthetic tests only. The Linux job installs
  xdelta3 to apply the VCDIFF test patches.
- **Tests:** 73 synthetic tests (20 in 2.0; this line said 72 until 2.1.1). New:
  - TSV import edge cases;
  - control codes;
  - fonts and widths;
  - provenance;
  - build outputs;
  - graphics;
  - executable relocation;
  - an independent BPS/VCDIFF decoder;
  - translator tools;
  - a publication audit (no game files, no Japanese text, no local paths, working links).

### Changed

- **TSV import:**
  - reads UTF-8 (with or without BOM) and UTF-16 with BOM, and refuses other encodings;
  - accepts quoted cells with real line breaks, English column names and columns in any order;
  - an invalid header is an error;
  - `<!empty>` writes an empty string on purpose;
  - keys whose leading zeros a spreadsheet removed are found with a warning.
- **Step 05** reads translated folders, uses the game's own readers for executable strings, and classifies every
  reference: direct, ARM/Thumb address computation, unaligned, base + offset, none. Its output is always rewritten.
- **Reports** of steps 02, 03, 04, 05, 06, 07, 12, 13, 14 and 15 are rewritten on every run, even when empty, and
  name the tool version and the source they were made from (`_provenance`; `_meta` in the reference map).
- **`ITEM` font:** documented as "screens not known" (hypothesis) instead of "item and name windows". Characters it
  lacks are a warning, not an error.

### Fixed

- Publication-audit tests failed in a clone where the user had already run the tools: they scanned `extraido/` and
  `saida/` too. They now follow `.gitignore`. A new test checks that `.gitignore` blocks every game-file extension,
  and it found that lowercase `*.msg`, `*.nam`, `*.set`, `*.arr`, `*.nut`, `*.ncgr`, `*.nclr`, `*.nscr` and the save
  extensions were missing (git is case-sensitive outside Windows). Found by the clean-room test.

- **Executable strings "without a pointer":** 2.0 reported 410. 394 of them have a direct pointer that the old
  reader missed (a string right after an ASCII identifier ending in one NUL byte). The real number is 16: 14
  reached as base + offset, 2 with no reference found.
- **Plain parentheses in text** were reported as unbalanced codes (476 false errors). Only real codes are parsed now.

### Not changed

- Every 2.0 feature and option still works; the numbered scripts keep their names and arguments.
- Licenses: MIT for code, CC BY 4.0 for docs and data.

## 2.0.1 — 2026-12-10

- `LICENSE` now holds only the standard MIT text, so GitHub recognises the license. The note on what it covers
  moved to the "License" section of the README, and the documentation license moved to `docs/LICENSE-DOCS.md`
  (no change to the licenses themselves).

## 2.0.0 — 2026-12-10 — localization toolkit

Version 1.0 mapped every text of the game. Version 2.0 adds the way back: from translated `.po` files to a new ROM
and a patch, with checks at every step.

```
ROM → extraction → .pot → (translation) → .po → checks → rebuilt ROM → .bps / .xdelta
```

### Added — tools

- `tools/12_auditoria_cobertura.py`: coverage proof by **byte ranges**. Every exported record is read back at its
  offset and must give the same text. The exported ranges are merged and checked for overlaps and for text in
  another encoding. Every Japanese character the raw scan finds outside them must be in a reviewed file or a
  reviewed span.
- `tools/13_referencias_nam.py`: finds the tables that point into the `.NAM` string pools, from the data alone.
  - It discards arithmetic progressions, fixed-width pools, redundant runs and the Download Play copies.
  - It trims padding at table ends.
  - It leaves fields claimed by two neighbouring tables out of both.
  - Output: `nam_references.json` for the writer.
- `tools/14_validar_traducao.py`: checks `.po`/TSV translations (keys, control codes, page breaks, missing glyphs,
  Shift-JIS limits, slot sizes, lookup keys, empty entries), then runs a full build in memory. Exits with code 1 on
  any error.
- `tools/15_montar_rom.py`: builds the translated ROM and never overwrites a file. Optional `.bps`/`.xdelta`
  patches, a glyph preview and a JSON report.
- `tools/16_ida_e_volta.py`: round trip on the user's ROM.
  - Identity checks first.
  - Then a pseudo-translation of every translatable string.
  - The result is re-extracted with step 00 and read back with the step 02 readers.
- `tools/kit/`, the rebuild library:
  - `textfmt.py`: writers for `.MSG`, `.NAM` (in place / append / repack), `.SET`, `NAME_NPC.ARR`/`NAME_TOWN.ARR`,
    `STAFF_LIST.ARR`, `.NUT` literals, banner and executable string slots;
  - `pak.py`: `pack_data.pak` rebuild;
  - `lz.py`: LZ11 and `NCPS`, plus BLZ recompression to an **exact size**, so the ARM9 and its secure area do
    not move;
  - `rombuild.py`: NitroFS/FAT, overlay table, header CRC, the Download Play `child.srl`, and a read-back of
    every change;
  - `nftr.py`: adds glyphs to the NFTR fonts and composes accented letters;
  - `patch.py`: BPS and VCDIFF writers and readers;
  - `translation.py`: `.po`/TSV reading, checks and the build plan.
- `tools/testes/test_kit.py`: 20 synthetic tests (no game data).

### Added — documentation

- `docs/REINSERTION.md`: workflow, what each check catches, how each format is written, `.NAM` references,
  glyph file format, patches.
- `docs/KNOWN_ISSUES.md`: limits, each marked confirmed / hypothesis / pending.
- `docs/TESTING.md`: synthetic tests, round trip, in-game checklist.
- `QUICKSTART.md`, `ROADMAP.md`, `CONTRIBUTING.md`, `AGENTS.md`, this changelog.
- `LICENSE` (MIT, code) and `docs/LICENSE-DOCS.md` (CC BY 4.0, documentation and data). The README states what they do
  and do not cover.

### Changed

- The leftover report (`06`) has rules for the script category of this game. Literals with a known role
  (lookup keys, debug, samples) are internal; the rest are "probably visible".
- Executable pointer search uses the folders being read (original **or** translated build). Before, it always
  used the original's, which could hide leftovers in a translated build.
- The executable export:
  - It rejects ASCII identifiers read as UTF-16, where two ASCII bytes look like one kanji.
  - It exports Japanese text glued after an ASCII string on its own, marked `sem_ponteiro_direto`.
  - It marks doubtful pointed-to strings as `suspeito`.
  - Reviewed exceptions live in `tools/projeto.py`.
- `tools/08_montar_publico.py` (maintainers only) exits with code 1 when the public folder holds game text, local
  paths, private names or forbidden file types. `.gitignore` blocks ROMs, extracted files, `.po`/`.pot`, patches,
  images, backups and temporary files.

### Fixed (documentation of 1.0)

- The ARM9 **does** have module parameters (at `0xB88`, then the `0xDEC00621 0x2106C0DE` magic).
- `NPCT` layout: +24 is a `TEXT` group offset, +28 a second `NAME` offset.
- `.NAM` pools are pointed to by **byte** offsets. Only the encounter table in overlay 6 uses character offsets.
- `.SET` files end with an ASCII comment that must be kept.
- `.NUT` literals can change length in place: the bytecode refers to them by index.
- Text totals: 1.0 mixed two numbers (32,654 and 34,141). See *Counts*.

### Counts

| | 1.0 | 2.0 |
|---|---:|---:|
| Game texts | 32,654 | 32,638 |
| — executable, main ARM9 | 1,364 | 1,330 |
| — executable, overlays | 83 | 94 |
| — executable, Download Play child | 392 | 399 |
| Raw-scan candidates (reviewed noise, not in the map) | 1,487 | 1,487 |
| Full export rows (texts + candidates) | — | 34,125 |
| Control-code occurrences | 7,135 | 7,133 |

### Test results on the Japanese ROM

- Synthetic tests: 20/20.
- Round trip (`16`, full run):
  - the ROM rebuilt with no change is identical;
  - 1,011/1,011 text files are identical when rewritten with no change;
  - 720/720 `NCPS` members are identical after decompress → compress → decompress;
  - 30,924 strings were pseudo-translated, rebuilt, re-extracted and read back: 25,523 compared directly, 0 wrong;
  - 7,448 `.NAM` reference fields were followed, 0 wrong.
- Coverage (`12`): 32,638/32,638 records identical at their offsets; 610 files proven by ranges, 241 reviewed as
  noise, 0 unexplained.
- From-scratch run of this folder with plain Python:
  - extraction, export (the same 32,638 entries as the map), coverage and references all ran;
  - a small translation was built into a ROM, and both `.bps` and `.xdelta` reproduce it;
  - the build was re-extracted and checked for leftovers.

### Not done yet

No translated build made with these tools has been played. Executable strings cannot grow, accented glyphs must
be drawn by hand, pictures are not written back, window widths are not checked, and `.xdelta` was not tested with
the xdelta3 program. Full list: [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md).

## 1.0.0 — 2026-12-09 — text documentation

Text map, file formats, control codes, images with text, coverage proof by character counts.
