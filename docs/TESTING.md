# Testing

Three levels, from cheapest to most meaningful. Only the first two can be automated; none of them replaces
playing the game.

## 1. Synthetic tests (no game data)

```powershell
cd tools
python -X utf8 -B -m unittest discover -s testes -v
```

Every fixture is built inside `tools/testes/test_kit.py`. Covered:

- `.MSG`: keys, byte-identical rebuild, longer text, longer names with `NPCT` references, empty page refused,
  unknown key, NUL inside a string, truncated file;
- `.NAM`: in place, append with the old slot kept, refused growth without a reference, space padding,
  repack when the pool would pass its offset range;
- `.SET` (with trailer), `NAME_*.ARR` (hashes kept), `STAFF_LIST.ARR`, `.NUT` (Shift-JIS only, lookup keys
  refused), banner (CRC16, 127-character limit), executable fixed slots;
- LZ11/`NCPS` (including empty data), BLZ to an exact size (and the error when it cannot fit);
- PAK identity, growth, empty member filled, bad index, truncated file;
- BPS and VCDIFF made and applied, wrong source refused;
- NFTR: a glyph added, old glyphs and mappings unchanged, wrong glyph size refused;
- `.po` reading (multi-line, `fuzzy` skipped, empty skipped) and the checks (control codes, unknown key,
  missing glyphs).

## 2. Round trip on your ROM

```powershell
python -X utf8 -B tools/16_ida_e_volta.py --rom="D:\dumps\mm2r.nds"          # ~45 min; --quick (40 NCPS) ~3 min
```

Everything happens in memory except a temporary extraction, deleted at the end. Result in
`saida/ida_e_volta/resultado.json`.

| Check | What it proves |
|---|---|
| Rebuild with no change = original ROM, byte for byte | the ROM writer changes nothing by itself |
| Every text file re-serialized with no change = original | each format is fully understood (no field lost) |
| `NCPS` decompress → compress → decompress | the LZ11 compressor |
| Pseudo-translation of **every** translatable string (accented, longer where the format allows), build, extract the new ROM with step 00, read it with the step 02 readers | the whole chain; every string reads back as written and every other string is unchanged |
| Every known `.NAM` reference field of the new ROM followed to its string | what the game would read through those tables |

Results on the Japanese ROM: see [CHANGELOG.md](../CHANGELOG.md).

## 3. In game (by people)

Not automated and not done by the maintainers' tools. For a release, at least:

1. title screen, new game, naming screen, first dialogues (accents, line breaks, 3-line pages);
2. shop (item names, prices, shop window titles), equipment and item menus (name lengths);
3. a battle (commands, battle messages with names inside, enemy names);
4. hunter office / WANTED list, hunting guide, options menu (`@x` column codes), save and load;
5. Download Play, only if the child program was translated (see KNOWN_ISSUES).

Record what was checked; until then, call the build "technically validated", not "working".
