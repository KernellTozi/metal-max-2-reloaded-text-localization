# Metal Max 2: Reloaded — text documentation and localization toolkit (Japanese)

[![tests](https://github.com/KernellTozi/metal-max-2-reloaded-text-localization/actions/workflows/tests.yml/badge.svg)](https://github.com/KernellTozi/metal-max-2-reloaded-text-localization/actions/workflows/tests.yml)

A technical map of **the text found** in *Metal Max 2: Reloaded* (Nintendo DS, Enterbrain / KADOKAWA GAMES, 2011), extracted byte by byte from the original Japanese cartridge, including the Download Play child program stored inside it.

It exists to help fans translate the game into **any language**, from the original ROM to a translated ROM and a patch:

```
ROM → extraction → .pot → (your translation) → .po → checks → rebuilt ROM → .bps / .xdelta patch
```

### What this repository is, and is not

- It is a **technical reference** (formats, control codes, limits, where each text lives) and an **optional
  toolkit**. The knowledge in `docs/` is useful even if you never run our code.
- The chain above is **one way** to use it, not a required method. Keep your own prompts, tools, text manager,
  programming language, AI agent or half-finished translation, and take only the parts you need: one step
  ([docs/TOOLS_MAP.md](docs/TOOLS_MAP.md)), one Python module ([docs/MODULES.md](docs/MODULES.md)), or only the
  documentation.
- It does not choose a target language, a translation tool or an AI system for you, and it does not teach
  translation itself. Its job is to spare you from rediscovering how the game works inside.
- Every claim says how strong its evidence is ([docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md)). A complete translation
  made with these tools
  ([Brazilian Portuguese](https://github.com/KernellTozi/metal-max-2-reloaded-pt-br)) has been built and played; what
  that showed is in [docs/IN_GAME_LIMITS.md](docs/IN_GAME_LIMITS.md).

 Everything the readers and scans found is located here: dialogue, shop window titles, system and battle messages, item, enemy, skill and vehicle names, descriptions, the hunting guide, WANTED information, staff credits, strings inside the executable and its overlays, the DS menu title and the text drawn inside images. Each text has the key that finds it in its file. The docs also cover the file formats, the control codes and the size limits you need to put a translation back.

> **This repository does not contain the game, and it does not contain the game's text.** It holds documentation, tools and a text map (IDs, addresses, sizes, codes, hashes). The tools regenerate the Japanese text from **your own legally obtained copy**.

---

## Contents

| Folder | What is in it |
|---|---|
| [`docs/`](docs/) | [Tools map](docs/TOOLS_MAP.md) · [Using the modules](docs/MODULES.md) · [File formats](docs/FILE_FORMATS.md) · [Control codes](docs/CONTROL_CODES.md) · [Translation guide](docs/TRANSLATION_GUIDE.md) · [Putting a translation back](docs/REINSERTION.md) · [Graphics](docs/GRAPHICS.md) · [Executable strings](docs/EXECUTABLE_STRINGS.md) · [Tools for translators](docs/TRANSLATOR_TOOLS.md) · **[In-game limits](docs/IN_GAME_LIMITS.md)** · [Known issues](docs/KNOWN_ISSUES.md) · [Testing](docs/TESTING.md) · [Text in images](docs/TEXT_IN_IMAGES.md) · [Sources and hashes](docs/SOURCES.md) · [Data dictionary](docs/DATA_DICTIONARY.md) |
| [`tools/`](tools/) | Python tools (standard library; Pillow only for the optional contact sheets). They unpack the ROM, redo the whole extraction, export gettext templates, check a translation, edit images, rebuild the ROM, make patches and check a translated build for leftovers. `tools/mm2r.py` runs any step by name. Synthetic self-tests in `tools/testes/`, run by GitHub Actions on Windows and Linux. |
| [`data/`](data/) | The data files, all **without the text**: <ul><li>map of all 32,705 texts (file, key, offset, bytes, pages, codes, script label, hash);</li><li>inventory of the 16,665 files;</li><li>coverage proof;</li><li>control-code census;</li><li>size budgets;</li><li>list of images with text.</li></ul> |

### What is *not* included, and how to get it

To respect the rights holders, the Japanese text itself is not published. Running the tools on your own copy (a few minutes) creates it in `saida/`:

| Not included | What it is | Created by |
|---|---|---|
| `saida/textos_origem/todos.tsv` + one TSV per category | Every text, with its key, offset and notes | `tools/02_exportar.py` |
| `saida/locale/ja_JP/**/*.pot` | gettext templates ready for Poedit/Weblate (613 files, 32,705 entries) | `tools/03_gerar_pot.py` |
| Transcriptions of the images with Japanese | The words drawn in each image | listed in [`data/texturas_com_texto.tsv`](data/texturas_com_texto.tsv); transcribe from the image itself (`tools/09_folhas_de_contato.py` draws contact sheets) |

Every row of [`data/mapa_de_textos.tsv`](data/mapa_de_textos.tsv) carries a `sha1_texto` hash. It is the SHA-1 of the unescaped text, first 12 hex digits, so you can confirm that your export matches ours line by line.

The tools and data use Portuguese names (`dialogos`, `chave`, `arquivo`…); [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) translates every one.

## The numbers

![Japanese characters per category](docs/img/original_por_categoria.svg)

| Category | Texts | Characters | Where |
|---|---:|---:|---|
| Dialogue | 19,973 pages (12,478 IDs, 337 files) | 400,018 | `xls/npc/**/*.MSG` |
| Shop window titles | 225 | 1,187 | `NAME` section of `.MSG` |
| System, battle, shop and WANTED messages | 2,182 | 34,754 | 6 `xls/data/*.NAM` files |
| Name lists (items, enemies, skills, vehicles, NPCs, towns…) | 3,032 | 23,871 | 21 `.NAM` + `NAME_NPC.ARR`, `NAME_TOWN.ARR` |
| Descriptions and hunting guide | 1,908 | 47,650 | `SETUMEI_*.SET`, `SETUMEI_*.NAM`, `GUIDE_*.NAM` |
| Staff credits | 450 | 4,859 | `STAFF_LIST.ARR` |
| Executable strings | 1,890 | 14,478 | ARM9 (1,367), 8 ARM9 overlays (110), Download Play child ARM9 (413) |
| DS menu title | 12 | 348 | banner (6 languages × 2 programs) |
| Script literals (NPC keys, flags, debug) | 2,182 | 20,511 | `Script/**/*.NUT` (Squirrel 3) |
| Internal map ID list | 826 | 7,037 (ASCII) | `MAP_INFOA.NAM` |
| Development notes | 25 | 366 | `.TXT`, `.BAT` |
| Text in images | 138 images with Japanese (+66 with English or Latin letters, 32 with numbers, 9 logos) | — | [docs/TEXT_IN_IMAGES.md](docs/TEXT_IN_IMAGES.md) |

- **Total:** 32,705 texts in 613 files (31,879 without the 826 internal map IDs, which are never shown; this is the total that `progress` counts), out of 16,665 files read: 20 loose NitroFS files and executable parts (header, banner, ARM9, ARM7, overlays), 16,640 members of 899 `pack_data.pak` packages, and the 5 files of the Download Play child.
- **Script labels:** the dialogue ID is the CRC32 of an ASCII script label. 8,931 of the 12,478 labels were recovered, so 13,748 of the 19,973 dialogue pages carry the name of the script label that calls them. 1,093 labels were found as text; the others were rebuilt by numeric variation and are marked as inferred ([TRANSLATOR_TOOLS.md](docs/TRANSLATOR_TOOLS.md)).
- **Control codes:** 81 distinct forms, 7,140 occurrences.
- **Window:** 99% of dialogue pages have at most 3 lines of 17 full-width characters.

## How we checked that nothing was left out

1. **Every file** was listed (16,665 files) and scanned byte by byte for UTF-16LE, Shift-JIS and UTF-8. The scan also covers the inside of BLZ (executable and overlays), LZ10/LZ11 and the game's `NCPS` container (720 package members).
2. Every format that holds text has its own reader. Each reader follows the file's structure (IDs, pointers, tables) instead of guessing.
3. For every file, the Japanese characters found by the raw scan were compared with those exported by the readers ([`data/cobertura.tsv`](data/cobertura.tsv)). Result: **no file has more Japanese characters found by the scan than exported**, within what a byte scan can see (text drawn in images is covered by step 6 below; text built at run time from codes is not text in the files).
   - 16,422 files match exactly.
   - 243 files without a reader were reviewed one by one, mostly collision (`.COL`), camera (`.TCP`) and animation (`.ADB`) data. Their fragments are binary data that happens to look like kanji.
4. A deeper pass (`tools/05_verificacao_profunda.py`) re-scanned the 16,664 files and found 5,790 compressed blocks embedded in other files. It also searched the 11 executables for strings in other encodings, and, since 2.2.0, follows every pointer of the programs to the text it leads to. That last check found 38 short labels that the shape filters had missed (`exp:`, `gold:`, `OK`, texts of two kanji…); they are now exported. What is left in its report was reviewed: names of developers' functions, number formats and machine code.
5. **Coverage by byte ranges** (`tools/12_auditoria_cobertura.py`): character counts alone could match by chance, so every exported record is read back at its offset (32,705 of 32,705 identical), the exported byte ranges are merged, and every Japanese character the raw scan finds outside them must be in a reviewed file or a reviewed span. Result, over the 852 files where the raw scan finds Japanese-looking characters: 611 proven by ranges, 241 binary files reviewed as noise (estimated, by format), 0 unexplained. What is actually **shown** in game (script literals, executable strings without a direct pointer) still depends on playing: see [KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md).
6. Text drawn in images has no bytes to find, so all 12,498 images were inspected visually through contact sheets: 12,309 3D textures (`.TEX`) plus the 2D `NCGR`/`NSCR` screens ([docs/TEXT_IN_IMAGES.md](docs/TEXT_IN_IMAGES.md)).

## Quick start

Requirements: Python 3.11+ and your own dump of the cartridge (check it against [docs/SOURCES.md](docs/SOURCES.md)). Pillow is needed only for the contact sheets.

```powershell
python -X utf8 -B tools/00_extrair_rom.py "D:\path\your_dump.nds"   # NitroFS, packages, BLZ/NCPS -> extraido/
python -X utf8 -B tools/01_inventario.py          # inventory and raw scan
python -X utf8 -B tools/11_rotulos_crc.py         # recover script labels of dialogue IDs (optional, ~1 min)
python -X utf8 -B tools/02_exportar.py            # all texts -> saida/textos_origem/ (+ coverage proof)
python -X utf8 -B tools/03_gerar_pot.py           # gettext templates -> saida/locale/ja_JP/
python -X utf8 -B tools/04_codigos_e_medidas.py   # control-code census and size budgets
```

`tools/projeto.py` expects the extracted folders in `extraido/` next to the `tools` folder (the default output of `00_extrair_rom.py`). Then follow the [translation guide](docs/TRANSLATION_GUIDE.md) and [REINSERTION.md](docs/REINSERTION.md) to build your translation. The short version is in [QUICKSTART.md](QUICKSTART.md).

**Status:** every step from extraction to patch is implemented and technically validated (synthetic tests and a full round trip on the ROM). That includes images and longer executable strings. A complete translation built with them has been played by its translator, not proven screen by screen: see [KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) for what is proven and what is still pending.

The same steps by name: `python -X utf8 -B tools/mm2r.py help`.

| Script | Purpose |
|---|---|
| `00_extrair_rom.py` | Unpacks the ROM: NitroFS, ARM9/overlays (BLZ), every `pack_data.pak` (recursively), the Download Play child |
| `01_inventario.py` | Lists every file; raw scan for Japanese text |
| `02_exportar.py` | Exports every text by format and proves coverage. Pass `origin=folder … --saida name` to export a translated build |
| `03_gerar_pot.py` | One `.pot` per game file (`msgctxt` = key, `msgid` = Japanese) |
| `04_codigos_e_medidas.py` | Control-code census and per-category size budgets |
| `05_verificacao_profunda.py` | Deep pass: embedded compressed blocks, other encodings, executable pointers (both ways: how each string is reached, and pointed text that is not in the export) |
| `06_residuos.py` | Lists every Japanese leftover in a translated build, classified by visibility |
| `07_volumes.py` | Text volume per category, with SVG charts (original vs. a translation, if given) |
| `08_montar_publico.py` | Builds this public folder and checks it contains no game text; exits with an error otherwise (maintainers only) |
| `09_folhas_de_contato.py` | Decodes every `.TEX` and `NCGR/NSCR/NCLR` image into contact sheets (needs Pillow) |
| `10_classificar_imagens.py` | Builds the images-with-text table from the visual review (maintainers) |
| `11_rotulos_crc.py` | Recovers the script label behind each dialogue ID (CRC32) |
| `12_auditoria_cobertura.py` | Coverage proof by byte ranges: every record read back at its offset, every Japanese character outside the export accounted for |
| `13_referencias_nam.py` | Finds the tables that point into the `.NAM` string pools (needed before 14/15) |
| `14_validar_traducao.py` | Checks `.po`/TSV translations and does a full build in memory:<ul><li>provenance;</li><li>control-code structure;</li><li>fonts;</li><li>widths in pixels.</li></ul> |
| `15_montar_rom.py` | Builds the translated ROM and `.bps`/`.xdelta` patches. It stages them, checks them, and never overwrites. |
| `16_ida_e_volta.py` | Round trip on your ROM:<ul><li>identity rebuilds;</li><li>a pseudo-translation of every string, read back;</li><li>executable strings relocated and followed through their pointers.</li></ul> |
| `17_graficos.py` | Exports images to PNG, single or in batch. Rebuilds `.TEX`, `NCGR`, `NSCR` and `NCLR` from edited PNGs. |
| `18_traducao.py` | For translators:<ul><li>progress;</li><li>repeated texts;</li><li>glossary;</li><li>context as JSON lines;</li><li>dialogue grouped by map, speaker or event.</li></ul> |
| `mm2r.py` | One entry point for every step |

## The things translators miss most

1. **Choices are text inside a control code.** `$WSB(…,…)` and `$WSA(…,…,…)` show their arguments as menu options: translate them, keep the commas.
2. **The executable has 1,890 strings**, many of them in screens with no data file: options menu, save/load, naming screen, shops, minigames, Download Play. Japanese names in the frog-race minigame are **Shift-JIS** fixed-size fields, not UTF-16.
3. **The Download Play child program** (`child.srl`, inside the cartridge) has its own executable with 413 strings and its own banner title.
4. **Many labels are pictures, not text** (edit them with `tools/17_graficos.py`):
   - the battle command list and the field menu column;
   - the shop/garage tabs;
   - the town names on the town maps;
   - the opening story text;
   - the minigame titles and score boards;
   - the WANTED poster names, which use a 104-glyph font that only has the letters of the bosses' names.
5. **The fonts have no accented Latin letters.** All four `NFTR` fonts cover ASCII, kana, kanji and full-width forms. The only extra Latin-1 signs are § ¨ ° ± ´ ¶ × ÷. Any European translation needs new glyphs (see the guide).
6. **The program cuts names and texts.** An item name has room for 11 characters, a description for 61, a speech line for 236 pixels: [docs/IN_GAME_LIMITS.md](docs/IN_GAME_LIMITS.md) lists every limit found, with addresses.
7. **A `%` can stop the game.** Write the full-width `％` in texts, as the original does.
8. **NPC names are looked up by their Japanese spelling.** Scripts hash the Japanese name (Shift-JIS CRC32) to find it in `NAME_NPC.ARR`: translate the table, not the script literal.

## License

| Part | License |
|---|---|
| Code and tools (`tools/`, including `tools/kit/`, `tools/textdoc/`, `tools/mm2rdoc/` and `tools/testes/`) | [MIT](LICENSE) |
| Documentation (`*.md`, `docs/`) and research data (`data/`) | [CC BY 4.0](docs/LICENSE-DOCS.md) |

Copyright (c) 2026 Kernell Tozi and contributors. Credit the effective author of each contribution (see the Git history).

**These licenses cover only the work written for this project.** *Metal Max 2: Reloaded* and everything in it (program, text,
graphics, fonts, music) belong to KADOKAWA / Enterbrain and their licensors. Nothing here grants any right over that
property, and nothing here allows sharing ROMs, files extracted from the game, the game's text, or translation files
that contain it. Distribute translations as patches (`.bps`/`.xdelta`), which hold only your changes; whether that is
allowed where you live is your responsibility.

### Third-party components

None are included. The tools use only the Python standard library; Pillow (optional, for contact sheets) is not
bundled. The CI workflow uses GitHub's own `checkout` and `setup-python` actions and installs the `xdelta3` program
from the Linux distribution, only to check the patches. The compressors and patch formats are our own code, written from public format descriptions: Nintendo DS
LZ10/LZ11 and backward LZ (BLZ) as documented by the DS homebrew community, BPS (created by Near), and VCDIFF
(IETF RFC 3284).

## Credits and legal

- Created and maintained by **Kernell Tozi**, with contributors, as an independent fan project.
- **AI assistance:** much of the code, tests and documentation was written with AI coding assistants, under the
  maintainer's direction and review. Every result stated here comes from a test or a check that was actually run
  and recorded. Where a claim is a guess, it is marked as one ([KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md)).
- *Metal Max* is a trademark of KADOKAWA / Enterbrain. This is a non-commercial fan work with no affiliation with the rights holders. No game data, text or assets are distributed here.
