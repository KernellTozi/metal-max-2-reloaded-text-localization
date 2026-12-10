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
  `saida/validacao/problemas.tsv` and exits with code 1 if there is any error.
- **15** runs the same checks, writes the new ROM only if there are no errors, and refuses to overwrite an
  existing file. `--bps` and `--xdelta` also write the patches. `<out>.report.json` lists what was written
  where.
- You can translate a part of the game: entries with an empty `msgstr` and entries marked `fuzzy` are skipped.
- TSV also works: columns `origem`, `arquivo`, `chave`, `traducao` (optional `original`).

## 2. What the checks catch (step 14)

| Problem | Level |
|---|---|
| File or key that does not exist in your extraction (`.po` from another version) | error |
| `msgid` different from your extraction | warning |
| Control codes missing, added or changed (they may be reordered) | error |
| Number of `{END TEXTBOX}` changed | error |
| Character that no game font can draw (add it with `--glyphs`, §5) | error |
| Script literal (`.NUT`) with a character Shift-JIS cannot hold (accented Latin letters) | error |
| Script literal that is an NPC/town lookup key | error |
| Executable string longer than its slot | error |
| Executable string flagged `suspeito` (may be data) — accept with `--allow-suspicious` after checking it in game | error |
| Executable string with no direct pointer (`sem_ponteiro_direto`) — use in game unconfirmed | warning |
| Debug-menu script literal | warning |
| `.NAM` string that grows but has no known reference table | error (in the dry run) |
| `.NAM` pool that would pass the 64 KiB reach of its u16 offsets | error (in the dry run) |
| Empty translation | error |

The checks cannot know how wide a line may be on screen. Use the window sizes in
[CONTROL_CODES.md](CONTROL_CODES.md) and [TRANSLATION_GUIDE.md](TRANSLATION_GUIDE.md), then test in an emulator.

## 3. How each format is written

| Format | Strategy | Status |
|---|---|---|
| `.MSG` dialogue | Full repack of `TEXT` and `NAME`; every `TCRC` offset and the `NPCT` fields +0, +24, +28 rewritten | technically validated |
| `.NAM` pools | In place if the string fits (NUL padding); otherwise appended to the pool and every **known** reference field updated (step 13). If the pool would pass 64 KiB, it is repacked (only when every string has a known reference) | technically validated |
| `.SET` | Full repack of the strings and the offset table; the trailing ASCII comment is kept | technically validated |
| `NAME_NPC.ARR`, `NAME_TOWN.ARR` | Full repack; hashes kept | technically validated |
| `STAFF_LIST.ARR` | Full repack; u16 offsets (64 KiB limit) | technically validated |
| `.NUT` scripts | Literal replaced (its u32 length changes; Squirrel bytecode has no byte offsets to fix). Shift-JIS only. The `NCPS` container is recompressed (LZ11) | technically validated (structure); in-game effect not confirmed |
| Executables (ARM9, overlays, child ARM9) | Fixed slot: the new string must fit the old bytes; the rest is filled with NUL | technically validated |
| Banner | Fixed 128-character slots; CRC16s recomputed | technically validated |
| `pack_data.pak` | Member table rewritten, data re-laid out keeping the original alignment; names untouched | technically validated |
| ARM9 | Recompressed with BLZ to **exactly** its original size, so nothing else in the ROM moves and its first 0x4000 bytes (secure area, with a header checksum that needs the console key) stay identical | technically validated |
| Overlays | Recompressed to their original size; if that is impossible, stored uncompressed (flag cleared) | technically validated |
| ROM | Files of a new size are appended at the end (0x200 alignment), FAT and header (used size, capacity, CRC16) updated; everything else byte-identical (checked) | technically validated |
| `child.srl` | Rebuilt the same way and stored back | technically validated; see limits |
| `NFTR` fonts | New glyphs appended; existing glyphs, metrics and mappings unchanged (checked) | technically validated; looks unconfirmed |
| Pictures (`.TEX`, `NCGR`/`NSCR`) | Not written by this toolkit | not implemented |

"Technically validated" means: tested on the real files by the round trip of step 16 and by the synthetic tests.
It does **not** mean the game was played with the result. See [TESTING.md](TESTING.md).

## 4. The `.NAM` pools and their references

A `.NAM` file is only a list of strings. Other files hold the position where each string starts, in fixed-size
records: `.ARR` tables in `xls/data`, the ARM9 and overlay 6. Step 13 finds those tables from the data alone:
a run of fields at a constant stride whose values are all string starts of one pool.

- Result on the Japanese ROM: 33 tables, 5,727 of the 5,855 non-empty strings reached. Most fields are
  **byte** offsets; the `ENCOUNT_DATA` table in overlay 6 uses character offsets.
- No table was found for `HUNT_DATA` (1 string), `SAKUSEI_BASHO` (77), `SYSWORD_SUBABILITYNAME` (24),
  `SYSWORD_SUBCLASSNAME` (7) and the last 10 strings of `MAP_INFOW`; 9 more lost their only field in a dispute
  (below). These 128 strings can only change in place (same length or shorter; shorter ones are padded with
  spaces).
- `SYSWORD_SUBABILITYNAME` has strings of equal length, so any value on that grid matches by chance:
  it is treated as fixed slots on purpose.
- Adjacent tables of different pools sometimes run into each other (the ARM9 arrays of the `SYSWORD_*` and
  `SETUMEI_*` pools, and an array in overlay 6 that runs into the first record of the skill table): a small
  value at the boundary is a valid start in both pools. 13 such disputed fields are **left out of both tables**
  and never rewritten; the pools involved are never repacked, so those fields keep pointing at the old, still
  valid text. Their strings can grow only if another field also reaches them. *Pending:* decide each boundary
  from the code that reads the arrays.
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

## 6. Patches

- `.bps`: one file with the CRC32 of the original ROM, of the result and of the patch. Supported by common
  patchers (Flips, beat, web ROM patchers).
- `.xdelta`: VCDIFF (RFC 3284) without secondary compression. It is decoded here by our own decoder;
  **it has not been tested with the xdelta3 program**. Test it before you share it.

## 7. Known limits

See [KNOWN_ISSUES.md](KNOWN_ISSUES.md). In short:

- executable strings cannot grow (no pointer relocation: searching the executable for a pointer also finds
  numbers that only look like addresses, and changing one of those corrupts code or data);
- script literals are Shift-JIS (no accented Latin letters);
- line widths, window sizes and name-length limits are not checked by the tools;
- pictures are not written;
- the Download Play child keeps its old RSA signature, which a real DS checks.
