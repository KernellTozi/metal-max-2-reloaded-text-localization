# Changelog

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
