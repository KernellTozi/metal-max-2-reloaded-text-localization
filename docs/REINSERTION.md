# Putting a translation back into the game

This is the second half of the toolkit: from translated `.po` files to a new ROM and a patch.

```
ROM ─00─▶ extracted files ─02─▶ texts ─03─▶ .pot ─(translate)─▶ .po ─14─▶ checked ─15─▶ new ROM + .bps/.xdelta
                                 └─13─▶ map of the tables that point into the .NAM pools ──────────▲
```

Everything runs on your own copy of the game. The original ROM is only read. Nothing is sent anywhere.

## 1. Steps

```powershell
python -X utf8 -B tools/00_extrair_rom.py "D:\dumps\mm2r.nds"
python -X utf8 -B tools/02_exportar.py
python -X utf8 -B tools/03_gerar_pot.py
python -X utf8 -B tools/13_referencias_nam.py          # ~2 min; needed before 14/15
# translate saida/locale/ja_JP/**/*.pot into .po files (Poedit, Weblate, Lokalize...)
python -X utf8 -B tools/14_validar_traducao.py D:\my_translation --rom="D:\dumps\mm2r.nds"
python -X utf8 -B tools/15_montar_rom.py D:\my_translation --rom="D:\dumps\mm2r.nds" --out=D:\build\mm2r_xx.nds --bps --xdelta
```

- **14** checks every entry and then does a full build **in memory** (dry run). It writes
  `saida/validacao/problemas.tsv` and `resumo.json` and exits with code 1 if there is any error. The old reports
  are removed when it starts; if it stops on an unexpected error, `resumo.json` says `status: failed` and why.
  `resumo.json` also says which **validation levels** ran (`level`) and which did not (`not_checked`):

  | Level | What it means | Needs |
  |---|---|---|
  | `text` | keys, originals, control codes, fonts, widths | the export (02) |
  | `structural` | provenance of every input, extraction folders, `--files` against the ROM | the extraction (00) |
  | `dry_run` | every changed file rebuilt in memory and read back | `--rom` |
  | `build` | (step 15) the ROM written to disk and read back | step 15 |
  | `patches_verified` | (step 15) each patch applied to the original gives the new ROM | `--bps` / `--xdelta` |
  | `gameplay` | the game shows it right | a person playing: never automated |

  Without `--rom`, only the text level runs: that is **not** a confirmation that the build works.
- **15** runs the same checks and builds everything in a temporary folder next to `--out`. There it reads the new
  ROM back and applies each patch to the original, which must give the new ROM byte for byte. Only then does it
  move the files to their names, the report last (a report next to the ROM means the delivery finished). If a move
  fails half way, the outputs this run already moved are removed again. It refuses to start if any output already
  exists or is the original ROM.
  `--bps` and `--xdelta` also write the patches. `<out>.report.json` lists what was written where.
- You can translate a part of the game: entries with an empty `msgstr` and entries marked `fuzzy` are skipped.
- TSV also works.
  - Columns `origem`, `arquivo`, `chave`, `traducao` (optional `original`); English names
    `origin`, `file`, `key`, `translation`, `source` are accepted too.
  - Encoding: UTF-8, with or without BOM, or UTF-16 with BOM (the formats spreadsheet programs save).
  - Write a line break as `\n` or as a real line break inside a quoted cell, and a page break as `\0`.
  - An empty `traducao` is skipped; `<!empty>` means an empty string on purpose.
  - Provenance is **optional** for a TSV, so a table made by any other tool works. To have it checked like a
    `.po`, add a `source_sha256` column (the SHA-256 of your original ROM, the same on every row) or a side file
    `<name>.tsv.source.json` with `{"rom_sha256": "…", "export_sha256": "…"}` (`export_sha256` = SHA-256 of
    `saida/textos_origem/todos.tsv`). Without them, step 14 reports "provenance not verifiable" as a warning, and
    still compares the `original` column if there is one.
- Graphics edited with step 17 are added with `--files=<folder>` ([GRAPHICS.md](GRAPHICS.md)).
- One command for everything: `tools/mm2r.py` ([TRANSLATOR_TOOLS.md](TRANSLATOR_TOOLS.md)).

### Provenance: one ROM from end to end

Every report and template names the ROM it came from (SHA-256) and the toolkit version:

- the extraction manifest (step 00);
- the export summary (02);
- the `.pot` headers (`X-Source-SHA256`, `X-Toolkit-Version`);
- the reference map (13);
- the reports of 14 and 15, and the graphics manifest (17).

Step 14 compares them all with `--rom`. It reads the manifest of **every** source folder (`rom`, `pak`, `child`):
folders from different extractions, a folder without a manifest, files that the manifest does not list (left by an
older extraction) and missing files are reported. Step 00 refuses to extract into a folder that already holds an
extraction, so old and new files cannot mix; it deletes nothing. Graphics from step 17 (`--files`) are checked
against the file inside the ROM given with `--rom`. A mismatch is an error, because keys and offsets from another dump or
version would write to the wrong place. `--allow-other-source` turns it into a warning, for when you know why.
A `msgid` that differs from your extraction is also an error (`--allow-changed-msgid` to accept it).

## 2. What the checks catch (step 14)

| Problem | Level |
|---|---|
| File or key that does not exist in your extraction (`.po` from another version) | error |
| ROM, extraction, export, reference map or `.po` header from different ROMs (SHA-256) | error (`--allow-other-source`: warning) |
| `msgid` different from your extraction | error (`--allow-changed-msgid`: warning) |
| Control codes: the window/page sequence (`$WZ $WW $WP $WC $WQ $WT $WO`, `@wN`, `@k`, `@x…`, `@y…`) changed | error |
| The number in `@xNNN` changed, or kept although the words before it changed | warning: it steps back NNN pixels from the end of those words, so it has to be worked out again |
| An ASCII `%` more or less than in the original, outside the executables and scripts | error: the game may read it as a printf format and stop. Write `％` (U+FF05) |
| Choices `$WSA(…)`/`$WSB(…)`: missing, added, or with another number of options | error |
| Conditions `$?r(…)`, `$?s(…)`, `$?m(…)`: missing, added, other number of alternatives, or nested differently | error |
| Substitutions (`$_N`, names, numbers) missing or added | error. Reordering is allowed: they are filled by index, and 16 original texts already use them out of order. |
| `printf` codes (`%d`, `%s`…) in another order | error (they are filled by position) |
| Unknown or broken `$`/`@` code | error |
| Number of pages (`\0`) changed | error |
| Character that the font which draws this text cannot draw (after the glyphs of `--glyphs`, which are really added to the fonts during the check) | error |
| Line wider than the screen (256 pixels) in the font that draws it | error |
| Line wider than the speech window (236 pixels), or than the widest original line of its group | warning |
| Line that may pass that width after a name or number is substituted (6 characters assumed) | warning |
| Script literal (`.NUT`) with a character Shift-JIS cannot hold (accented Latin letters) | error |
| Script literal that is an NPC/town lookup key | error |
| Executable string longer than its slot | error (`--allow-exe-repack`: laid out again when safe, [EXECUTABLE_STRINGS.md](EXECUTABLE_STRINGS.md)) |
| Executable string flagged `suspeito` (may be data) — accept with `--allow-suspicious` after checking it in game | error |
| Executable string with no direct pointer (`sem_ponteiro_direto`) — use in game unconfirmed | warning |
| Debug-menu script literal | warning |
| `.NAM` string that grows but has no known reference table | error (in the dry run) |
| `.NAM` pool that would pass the 64 KiB reach of its u16 offsets | error (in the dry run) |
| Empty translation | error |
| File rebuilt by step 17 that does not match its original, or that the translation also changes | error |

### Fonts and widths

| Font | Draws | Evidence |
|---|---|---|
| `LC12.NFTR` (12×11, 1 bpp) | every text in the game files and the executables | confirmed: it has every character of every original text |
| `015_WTD16.NFTR` (15×16, 2 bpp, 104 glyphs) | WANTED boss names (`075_WANTED_DATA.NAM`) | confirmed by data: it holds exactly the characters of the 42 names |
| `004_ITEM.NFTR` (13×14, 2 bpp) | the menu of the title screen and the lists of items, skills and status screens | seen; other screens may use it: a character missing there is a **warning**, not an error |
| `debug_LC_10.NFTR` (9×9) | debug screens | hypothesis |

Widths are measured with the advance widths of the font (`CWDH`) **and the spacing of the program**: with `LC12` it adds
1 pixel after every character, and the speech window moves a fixed 6 pixels for an ASCII space
([IN_GAME_LIMITS.md](IN_GAME_LIMITS.md) §2). Until 2.1.2 only the font widths were added up, so a line of 35 letters came out about 35 pixels too short. The rule
of each group is in `projeto.LARGURAS`. A change to the font or to those instructions changes the result: adjust it there.

- a line ends at a line break, a new page (`\0`) or `$WP` (a new page in the same window);
- every choice option is a line of its own;
- a condition counts with its widest alternative.

The limit of each group is the widest original line that still fits the 256-pixel screen:

| Group | Limit (px) |
|---|---:|
| dialogue | 236 (the window) |
| system messages | 235 |
| descriptions | 253 |
| credits | 215 |
| shop window titles | 106 |
| DS menu title | 164 |
| WANTED names (`WTD16`) | 144 |
| name tables | widest original of each file |

Development notes wider than the screen are left out.

What these limits do not know:

- the real window of each other screen, which may be narrower than the widest original line;
- the size of the name buffers in memory: they are listed in [IN_GAME_LIMITS.md](IN_GAME_LIMITS.md) §1, and step 14 does not check them.

So a warning means "look at it", and no warning does not mean "fits": test in an emulator.

## 3. How each format is written

| Format | Strategy | Status |
|---|---|---|
| `.MSG` dialogue | Full repack of `TEXT` and `NAME`; every `TCRC` offset and the `NPCT` fields +0, +24, +28 rewritten | technically validated |
| `.NAM` pools | In place if the string fits (NUL padding); otherwise appended to the pool and every **known** reference field updated (step 13). If the pool would pass 64 KiB, it is repacked (only when every string has a known reference) | technically validated |
| `.SET` | Full repack of the strings and the offset table; the trailing ASCII comment is kept | technically validated |
| `NAME_NPC.ARR`, `NAME_TOWN.ARR` | Full repack; hashes kept | technically validated |
| `STAFF_LIST.ARR` | Full repack; u16 offsets (64 KiB limit) | technically validated |
| `.NUT` scripts | Literal replaced (its u32 length changes; Squirrel bytecode has no byte offsets to fix). Shift-JIS only. The `NCPS` container is recompressed (LZ11) | technically validated (structure); in-game effect not confirmed |
| Executables (ARM9, overlays, child ARM9) | Fixed slot: the new string must fit the old bytes; the rest is filled with NUL. With `--allow-exe-repack`, a longer string moves inside its run and its direct pointers are rewritten ([EXECUTABLE_STRINGS.md](EXECUTABLE_STRINGS.md)) | technically validated (both) |
| Banner | Fixed 128-character slots; CRC16s recomputed | technically validated |
| `pack_data.pak` | Member table rewritten, data re-laid out keeping the original alignment; names untouched | technically validated |
| ARM9 | Recompressed with BLZ to **exactly** its original size, so nothing else in the ROM moves and its first 0x4000 bytes (secure area, with a header checksum that needs the console key) stay identical | technically validated |
| Overlays | Recompressed to their original size; if that is impossible, stored uncompressed (flag cleared) | technically validated |
| ROM | Files of a new size are appended at the end (0x200 alignment), FAT and header (used size, capacity, CRC16) updated; everything else byte-identical (checked) | technically validated |
| `child.srl` | Rebuilt the same way and stored back | technically validated; see limits |
| `NFTR` fonts | New glyphs appended; existing glyphs, metrics and mappings unchanged (checked) | technically validated; looks unconfirmed |
| Pictures (`.TEX`, `NCGR`/`NSCR`/`NCLR`) | Step 17: same size and format, unchanged pixels keep their stored values, new tiles appended when safe ([GRAPHICS.md](GRAPHICS.md)) | technically validated |

"Technically validated" means: tested on the real files by the round trip of step 16 and by the synthetic tests.
It does **not** mean that every screen was seen in game. A complete translation built this way was played: what it showed is
in [IN_GAME_LIMITS.md](IN_GAME_LIMITS.md). See also [TESTING.md](TESTING.md).

## 4. The `.NAM` pools and their references

A `.NAM` file is only a list of strings. Other files hold the position where each string starts, in fixed-size
records: `.ARR` tables in `xls/data`, the ARM9 and overlay 6. Step 13 finds those tables from the data alone:
a run of fields at a constant stride whose values are all string starts of one pool.

- Result on the Japanese ROM: 33 tables, 5,732 of the 5,855 non-empty strings reached. Most fields are
  **byte** offsets; the `ENCOUNT_DATA` table in overlay 6 uses character offsets.
- No table was found for `HUNT_DATA` (1 string), `SAKUSEI_BASHO` (77), `SYSWORD_SUBABILITYNAME` (24),
  `SYSWORD_SUBCLASSNAME` (7) and the last 10 strings of `MAP_INFOW`; 4 more lost their only field in a dispute
  (below). These 123 strings can only change in place (same length or shorter; shorter ones are padded with
  spaces).
- Version 2.1 searched again for these pools, in **all** 16,628 extracted files:
  - every file type, every package, the executables, the child;
  - 16-bit and 32-bit fields, byte and character units, runs of 6 or more distinct values.
  
  Result:
  - `SAKUSEI_BASHO` and `SUBCLASSNAME`: no table anywhere. Their strings are reached by computation, or not at
    all (pending).
  - `MAP_INFOW`: its only table (`MAP_INFO.ARR`, 22-byte records) is already used; the 10 last strings are not in
    it.
  - `SUBABILITYNAME`: matches only on small multiples of its fixed width. Those values also occur in ordinary data
    (images, scripts, maps), so they prove nothing.
- `SYSWORD_SUBABILITYNAME` has strings of equal length, so any value on that grid matches by chance:
  it is treated as fixed slots on purpose.
- Adjacent tables of different pools sometimes run into each other (the ARM9 arrays of the `SYSWORD_*` and
  `SETUMEI_*` pools, and an array in overlay 6 that runs into the first record of the skill table): a small
  value at the boundary is a valid start in both pools. 8 such disputed fields are **left out of both tables**
  and never rewritten; the pools involved are never repacked, so those fields keep pointing at the old, still
  valid text. Their strings can grow only if another field also reaches them.
- Five fields that were disputed until 2.1.2 (`SYSWORD_ZOKUSEI`, `SETUMEI_ZOKUSEI`, `SETUMEI_TOKUSEI`) are now decided: the field before
  them is 0, their values are the first strings of the pool in order, and the table goes on right after. The rules are in
  `projeto.NAM_AJUSTES`; step 13 proves each one again on your files and prints it.
- **Correction:** the table of `WANTED_INFO` has 67 records, not 68. The field after the last one belongs to the list of
  drinks of the bars. See [KNOWN_ISSUES.md](KNOWN_ISSUES.md#data-and-formats) for what it did.
- The Download Play ARM9 contains copies of some of these tables but not the pools; they are reported and never
  changed.
- A table found this way is real (its values hit every string start), but **other references may exist**
  (a constant in code). That is why a longer string is appended and its old slot is kept: a missed reference
  still shows the original text instead of garbage. Watch for leftover Japanese in game.

## 5. Fonts and new characters

The fonts cover ASCII, kana, kanji and full-width forms, but no accented Latin letters. Give `15` a JSON file:

```json
{"LC12.NFTR": {"é": {"rows": ["..2.........", ".2..........", "............", ".333........", "3...3.......",
                              "3...3.......", "33333.......", "3...........", "3...3.......", ".333........",
                              "............"], "left": 0, "width": 5, "advance": 6}}}
```

- One entry per font file name (`LC12.NFTR`, `debug_LC_10.NFTR`, `004_ITEM.NFTR`, `015_WTD16.NFTR`).
- `rows`: one string per pixel row, as wide and tall as the font cell (`LC12`: 12×11, 1 bit per pixel: use
  `.` and `1`; `ITEM`: 13×14, 2 bits per pixel: `.` `1` `2` `3`).
- `15` writes `<out>.glyphs.png` so you can look at them. `kit.nftr.compose_accent()` draws a first version
  from the base letter of the same font; small fonts need hand touches.
- Pass the same file to `14` with `--glyphs=` so it stops reporting those characters as missing.
- **Only add characters.** If you edit the font by other means, never point ASCII or kana of `LC12` to other glyph
  numbers: the game stops on a black screen ([IN_GAME_LIMITS.md](IN_GAME_LIMITS.md) §4). Changing the drawing or the width in place is safe.

## 6. Patches

- `.bps`: one file with the CRC32 of the original ROM, of the result and of the patch. Supported by common
  patchers (Flips, beat, web ROM patchers).
- `.xdelta`: VCDIFF (RFC 3284) without secondary compression.
- Both are checked when they are made: step 15 applies each patch to the original and compares the result with the
  new ROM.
- The synthetic tests also decode both formats with a second decoder written separately from the format documents
  (`tools/testes/test_patches.py`).
- The Linux CI job applies every VCDIFF test patch with the **xdelta3** program.

## 7. Known limits

See [KNOWN_ISSUES.md](KNOWN_ISSUES.md). In short:

- executable strings grow only inside their run, only with `--allow-exe-repack`, and only where every string of the
  run has direct pointers alone. A data word that looks like an address would be rewritten too: check in game;
- script literals are Shift-JIS (no accented Latin letters);
- widths are checked against the speech window and, elsewhere, against the widest original line; the sizes of the name
  buffers are documented ([IN_GAME_LIMITS.md](IN_GAME_LIMITS.md)) but not checked;
- larger tile sets (step 17) are not checked against video memory;
- the Download Play child keeps its old RSA signature, which a real DS checks.
