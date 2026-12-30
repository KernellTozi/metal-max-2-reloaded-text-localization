# Testing

Three levels, from cheapest to most meaningful. Only the first two can be automated; none of them replaces
playing the game.

## 1. Synthetic tests (no game data)

```powershell
python -X utf8 -B -m unittest discover -s tools/testes -v
```

GitHub Actions runs them on every push, on Windows and Linux, with Python 3.11 and 3.13
(`.github/workflows/tests.yml`; the badge on the README shows the last result). The Linux job installs the
**xdelta3** program and applies every VCDIFF test patch with it (passing since 2.1.0; an empty target is left out,
because xdelta3 refuses to write an empty file). No
ROM, game file or translation is used: every fixture is built inside the tests.

| File | What it covers |
|---|---|
| `test_kit.py` | Writers:<ul><li>`.MSG`: keys, identical rebuild, longer text, `NPCT` references, refusals;</li><li>`.NAM`: in place, append, repack, padding;</li><li>`.SET`, `NAME_*.ARR`, `STAFF_LIST.ARR`, `.NUT`, banner, executable slots.</li></ul>Containers and formats:<ul><li>LZ11/`NCPS`, BLZ to an exact size;</li><li>PAK;</li><li>NFTR glyphs;</li><li>`.po` reading.</li></ul> |
| `test_validation.py` | TSV import:<ul><li>UTF-8, UTF-8 with BOM, UTF-16 with BOM;</li><li>accents, real line breaks inside quoted cells, `\0` pages, backslashes;</li><li>duplicate keys, invalid keys, empty cells, `<!empty>`;</li><li>a changed original, missing or renamed headers, spreadsheet quoting.</li></ul>Control codes:<ul><li>window sequence, choices, nested conditions;</li><li>substitutions reordered (allowed);</li><li>printf order (refused);</li><li>unknown codes.</li></ul>Fonts and widths:<ul><li>missing glyph per font;</li><li>a line wider than the screen;</li><li>a warning above the group limit and after a substitution.</li></ul>Reports and builds:<ul><li>reports rewritten with provenance;</li><li>step 15 refuses an existing output and the original ROM.</li></ul> |
| `test_graphics.py` | <ul><li>`.TEX` formats 1–7 and 4×4, with raw, LZ11 and RLE chunks;</li><li>PNG reader and writer;</li><li>screens: identity, flips, appended tiles, refusal past the end of the tile set;</li><li>tile sheets, palettes;</li><li>the whole export → edit → import command: nothing edited gives nothing rebuilt; a sheet and its screen edited together are refused.</li></ul> |
| `test_exepack.py` | executable strings in place, relocation inside a run with pointers rewritten, and every blocker |
| `test_patches.py` | <ul><li>BPS and VCDIFF made by the toolkit and decoded by a second decoder written separately from the format documents (RFC 3284, with address caches and the default code table);</li><li>hand-made vectors;</li><li>a patch larger than one VCDIFF window;</li><li>`xdelta3 -d` when installed;</li><li>a made-up ROM: changed files placed in the room they free, without passing the original size.</li></ul> |
| `test_readers.py` | <ul><li>executable strings that follow a data field or an ASCII name, full-width text, strings with no pointer;</li><li>machine code that looks like a short text, a pointer into the middle of a text.</li></ul> |
| `test_translator_tools.py` | progress, repeated translations, glossary file and check, speaker inference |
| `test_consolidation.py` | One test or more per point fixed in 2.1.1:<ul><li>a string with a direct pointer and an `ADR`; Thumb look-alikes inside text;</li><li>mixed encodings; original bytes, terminator, alignment, overlap, unencodable characters;</li><li>substitutions swapped between branches of a condition or a choice;</li><li>widest branch with substitutions;</li><li>optional TSV provenance (column, side file, conflicts, plain TSV);</li><li>mixed or leftover extractions, step 00 refusal;</li><li>stale reports after an error; all-or-nothing delivery of step 15.</li></ul> |
| `test_corrections.py` | One test or more per point fixed in 2.2.0:<ul><li>`@xNNN` as a free number, ASCII `%`;</li><li>widths with the spacing of the program and the speech window;</li><li>a string address that is also the base of a table; a word of code that looks like an address;</li><li>short labels and Shift-JIS texts accepted by hand; pointed text outside the export;</li><li>`.NAM` fields decided by structure, and refused without proof;</li><li>a compressed texture of the same size; palette index kept;</li><li>a ROM that grows past the original end.</li></ul> |
| `test_docs_examples.py` | every `python` example of [MODULES.md](MODULES.md) runs |
| `test_repository.py` | The publication audit, inside the public repository only, on the files git would commit:<ul><li>`.gitignore` blocks every game-file extension and the output folders;</li><li>no game files, ROMs, patches or images outside `docs/img/`;</li><li>no Japanese characters, local paths or e-mail addresses;</li><li>every relative Markdown link resolves.</li></ul>Also: empty reports with provenance. |

Result of this version: 135 tests, run on Windows with Python 3.13 (116 in 2.1.2).

- In the maintainers' working folder, 6 are skipped: the 5 publication-audit tests, which run only inside the
  repository, and the xdelta3 test.
- Inside the public repository, the 5 audit tests run too. They look only at files that git would commit (the
  `.gitignore` rules), so a clone where you already ran the tools (`extraido/`, `saida/`, ROMs, `.po` files) still
  passes. A fifth test checks that `.gitignore` blocks every game-file extension, in both cases.
- The CI result is recorded on GitHub.

## 2. Round trip on your ROM

```powershell
python -X utf8 -B tools/16_ida_e_volta.py --rom="D:\dumps\mm2r.nds"          # ~52 min; --quick (40 NCPS) ~5 min
```

Everything happens in memory except a temporary extraction, deleted at the end. Result in
`saida/ida_e_volta/resultado.json`.

Result of 2.2.0 on the Japanese ROM: `ok: true`, 0 failures. Rebuild with no change identical; 1,011/1,011 text files
identical; 720 `NCPS` members; 30,996 strings pseudo-translated, 25,585 read back right and 0 wrong (see below);
7,452 `.NAM` reference fields followed; 63 executable runs relocated, 1,230 pointers followed (3,415 s for a full run).
The `NCPS` part comes from a full run made the same day; everything else was run again with `--quick` after a last change that does
not touch the compressor.
The new ROM has 66,758,732 bytes: it fits the 64 MiB of the original chip.

| Part | Check | What it proves |
|---|---|---|
| A | Rebuild with no change = original ROM, byte for byte | the ROM writer changes nothing by itself |
| A | Every text file re-serialized with no change = original | each format is fully understood |
| A | `NCPS` decompress → compress → decompress | the LZ11 compressor |
| B | Pseudo-translation of every translatable string (accented, longer where the format allows), build, extract the new ROM with step 00, read it with the step 02 readers | the whole chain |
| B | Every known `.NAM` reference field of the new ROM followed to its string | what the game would read through those tables |
| C | Executable runs relocated with longer strings, every pointer followed after the BLZ rebuild | `--allow-exe-repack` ([EXECUTABLE_STRINGS.md](EXECUTABLE_STRINGS.md)) |

### Why "pseudo-translated" and "read back" give different numbers

Part B pseudo-translates 30,996 strings: every text except 587 in development files, 263 script lookup keys and
33 suspicious executable strings. They are checked in three ways, and `read_back_breakdown` in the result counts
each:

1. **directly at their key:** read back from the new ROM and compared, together with every untranslated text;
2. **MSG shop-window names:** keyed by offset, which changes when the pool is repacked, so they are compared in
   order;
3. **`.NAM` strings with a known reference:** they may move. They are checked through every reference field of the
   new ROM: that is what the game reads, and a string reached by several fields is checked once per field.

On the Japanese ROM (`read_back_breakdown`):

| How it is checked | Strings |
|---|---:|
| compared directly at their key (translated and untranslated) | 25,360 |
| MSG shop-window names, compared in order | 225 |
| = "read back" | **25,585** |
| `.NAM` strings with a known reference, checked through 7,452 reference fields | 5,732 |
| in development files, not part of the game | 562 |

So 25,585 is not "30,996 minus failures": it counts a different set. Every pseudo-translated string is covered by
one of the rows above.

The pseudo-translation keeps every code that the step 14 checks parse (choices with their parentheses and commas,
conditions, substitutions, printf formats), and all 30,996 entries pass those checks before the build.

## 3. In game (by people)

Not automated and not done by the maintainers' tools. One complete translation was played this way by its translator; what it
showed is in [IN_GAME_LIMITS.md](IN_GAME_LIMITS.md). For a release, at least:

1. title screen, new game, naming screen, first dialogues (accents, line breaks, 3-line pages);
2. shop (item names, prices, shop window titles), equipment and item menus (name lengths);
3. a battle (commands, battle messages with names inside, enemy names);
4. hunter office / WANTED list, hunting guide, options menu (`@x` codes), save and load;
5. every screen with an edited image (step 17) and every screen with relocated executable strings;
6. Download Play, only if the child program was translated (see [KNOWN_ISSUES.md](KNOWN_ISSUES.md)).

Record what was checked. Until then, call the build "technically validated", not "working".
