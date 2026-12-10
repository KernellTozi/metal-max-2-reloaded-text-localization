# Metal Max 2: Reloaded — complete text documentation (Japanese)

A technical map of **every piece of text** in *Metal Max 2: Reloaded* (Nintendo DS, Enterbrain / KADOKAWA GAMES, 2011), extracted byte by byte from the original Japanese cartridge, including the Download Play child program stored inside it.

It exists to help fans translate the game into **any language**. Everything the game can show is located here: dialogue, shop window titles, system and battle messages, item, enemy, skill and vehicle names, descriptions, the hunting guide, WANTED information, staff credits, strings inside the executable and its overlays, the DS menu title and the text drawn inside images. Each text has the key that finds it in its file. The docs also cover the file formats, the control codes and the size limits you need to put a translation back.

> **This repository does not contain the game, and it does not contain the game's text.** It holds documentation, tools and a text map (IDs, addresses, sizes, codes, hashes). The tools regenerate the Japanese text from **your own legally obtained copy**.

---

## Contents

| Folder | What is in it |
|---|---|
| [`docs/`](docs/) | [File formats](docs/FILE_FORMATS.md) · [Control codes](docs/CONTROL_CODES.md) · [Translation guide](docs/TRANSLATION_GUIDE.md) · [Text in images](docs/TEXT_IN_IMAGES.md) · [Sources and hashes](docs/SOURCES.md) · [Data dictionary](docs/DATA_DICTIONARY.md) |
| [`tools/`](tools/) | Python tools (standard library; Pillow only for the optional contact sheets). They unpack the ROM, redo the whole extraction, export gettext templates and check a translated build for leftovers. |
| [`data/`](data/) | The data files, all **without the text**: <ul><li>map of all 32,654 texts (file, key, offset, bytes, pages, codes, script label, hash);</li><li>inventory of the 16,665 files;</li><li>coverage proof;</li><li>control-code census;</li><li>size budgets;</li><li>list of images with text.</li></ul> |

### What is *not* included, and how to get it

To respect the rights holders, the Japanese text itself is not published. Running the tools on your own copy (a few minutes) creates it in `saida/`:

| Not included | What it is | Created by |
|---|---|---|
| `saida/textos_origem/todos.tsv` + one TSV per category | Every text, with its key, offset and notes | `tools/02_exportar.py` |
| `saida/locale/ja_JP/**/*.pot` | gettext templates ready for Poedit/Weblate (611 files, 32,654 entries) | `tools/03_gerar_pot.py` |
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
| Executable strings | 1,839 | 14,169 | ARM9 (1,364), 6 ARM9 overlays (83), Download Play child ARM9 (392) |
| DS menu title | 12 | 348 | banner (6 languages × 2 programs) |
| Script literals (NPC keys, flags, debug) | 2,182 | 20,511 | `Script/**/*.NUT` (Squirrel 3) |
| Internal map ID list | 826 | 7,037 (ASCII) | `MAP_INFOA.NAM` |
| Development notes | 25 | 366 | `.TXT`, `.BAT` |
| Text in images | 90 images with Japanese (+23 with English, 9 logos) | — | [docs/TEXT_IN_IMAGES.md](docs/TEXT_IN_IMAGES.md) |

- **Total:** 32,654 texts in 611 files, out of 16,665 files read: 20 loose NitroFS files and executable parts (header, banner, ARM9, ARM7, overlays), 16,640 members of 899 `pack_data.pak` packages, and the 5 files of the Download Play child.
- **Script labels:** the dialogue ID is the CRC32 of an ASCII script label. 8,931 of the 12,478 labels were recovered, so 13,748 of the 19,973 dialogue pages carry the name of the script label that calls them.
- **Control codes:** 81 distinct forms, 7,135 occurrences.
- **Window:** 99% of dialogue pages have at most 3 lines of 17 full-width characters.

## How we know nothing was left out

1. **Every file** was listed (16,665 files) and scanned byte by byte for UTF-16LE, Shift-JIS and UTF-8. The scan also covers the inside of BLZ (executable and overlays), LZ10/LZ11 and the game's `NCPS` container (720 package members).
2. Every format that holds text has its own reader. Each reader follows the file's structure (IDs, pointers, tables) instead of guessing.
3. For every file, the Japanese characters found by the raw scan were compared with those exported by the readers ([`data/cobertura.tsv`](data/cobertura.tsv)). Result: **no file has Japanese text outside the export.**
   - 16,422 files match exactly.
   - 243 files without a reader were reviewed one by one, mostly collision (`.COL`), camera (`.TCP`) and animation (`.ADB`) data. Their fragments are binary data that happens to look like kanji.
4. A deeper pass (`tools/05_verificacao_profunda.py`) re-scanned the 16,664 files and found 5,790 compressed blocks embedded in other files. It also searched the 11 executables for strings in other encodings. It found nothing new: only text already exported and binary noise.
5. Text drawn in images has no bytes to find, so all 12,498 images were inspected visually through contact sheets: 12,309 3D textures (`.TEX`) plus the 2D `NCGR`/`NSCR` screens ([docs/TEXT_IN_IMAGES.md](docs/TEXT_IN_IMAGES.md)).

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

`tools/projeto.py` expects the extracted folders in `extraido/` next to the `tools` folder (the default output of `00_extrair_rom.py`). Then follow the [translation guide](docs/TRANSLATION_GUIDE.md): what to translate first, the `.po` workflow, fonts, how to write each format back, and how to check your build for leftovers.

| Script | Purpose |
|---|---|
| `00_extrair_rom.py` | Unpacks the ROM: NitroFS, ARM9/overlays (BLZ), every `pack_data.pak` (recursively), the Download Play child |
| `01_inventario.py` | Lists every file; raw scan for Japanese text |
| `02_exportar.py` | Exports every text by format and proves coverage. Pass `origin=folder … --saida name` to export a translated build |
| `03_gerar_pot.py` | One `.pot` per game file (`msgctxt` = key, `msgid` = Japanese) |
| `04_codigos_e_medidas.py` | Control-code census and per-category size budgets |
| `05_verificacao_profunda.py` | Deep pass: embedded compressed blocks, other encodings, executable pointers |
| `06_residuos.py` | Lists every Japanese leftover in a translated build, classified by visibility |
| `07_volumes.py` | Text volume per category, with SVG charts (original vs. a translation, if given) |
| `08_montar_publico.py` | Builds this public folder and checks it contains no game text (maintainers) |
| `09_folhas_de_contato.py` | Decodes every `.TEX` and `NCGR/NSCR/NCLR` image into contact sheets (needs Pillow) |
| `10_classificar_imagens.py` | Builds the images-with-text table from the visual review (maintainers) |
| `11_rotulos_crc.py` | Recovers the script label behind each dialogue ID (CRC32) |

## The things translators miss most

1. **Choices are text inside a control code.** `$WSB(…,…)` and `$WSA(…,…,…)` show their arguments as menu options: translate them, keep the commas.
2. **The executable has 1,839 strings**, many of them in screens with no data file: options menu, save/load, naming screen, shops, minigames, Download Play. Japanese names in the frog-race minigame are **Shift-JIS** fixed-size fields, not UTF-16.
3. **The Download Play child program** (`child.srl`, inside the cartridge) has its own executable with 392 strings and its own banner title.
4. **Many labels are pictures, not text:**
   - the battle command list and the field menu column;
   - the shop/garage tabs;
   - the town names on the town maps;
   - the opening story text;
   - the minigame titles and score boards;
   - the WANTED poster names, which use a 104-glyph font that only has the letters of the bosses' names.
5. **The fonts have no accented Latin letters.** All four `NFTR` fonts cover ASCII, kana, kanji and full-width forms. The only extra Latin-1 signs are § ¨ ° ± ´ ¶ × ÷. Any European translation needs new glyphs (see the guide).
6. **NPC names are looked up by their Japanese spelling.** Scripts hash the Japanese name (Shift-JIS CRC32) to find it in `NAME_NPC.ARR`: translate the table, not the script literal.

## Credits and legal

- Research and tools: an independent fan documentation project.
- *Metal Max* is a trademark of KADOKAWA / Enterbrain. This is a non-commercial fan work with no affiliation with the rights holders. No game data, text or assets are distributed here.
