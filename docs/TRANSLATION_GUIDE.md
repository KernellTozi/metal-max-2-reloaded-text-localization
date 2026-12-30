# Translation guide

A practical path from the Japanese cartridge to a translated, playable build.

## 0. What you need

- Your own dump of the Japanese cartridge; check it against [SOURCES.md](SOURCES.md).
- Python 3.11+ (standard library only; Pillow only for contact sheets).
- A gettext editor (Poedit, Weblate, Lokalize…), a hex editor, a DS emulator.

## 1. Extract everything

```powershell
python -X utf8 -B tools/00_extrair_rom.py "D:\path\your_dump.nds"
python -X utf8 -B tools/01_inventario.py
python -X utf8 -B tools/11_rotulos_crc.py
python -X utf8 -B tools/02_exportar.py
python -X utf8 -B tools/03_gerar_pot.py
python -X utf8 -B tools/04_codigos_e_medidas.py
```

`saida/textos_origem/` gets one TSV per category, and `saida/locale/ja_JP/` gets one `.pot` per game file.

## 2. Decide what to translate (and in which order)

| Priority | Category (`categoria`) | Entries | Notes |
|---|---|---:|---|
| 1 | Dialogue (`dialogos`) | 19,973 pages | 337 `.MSG` files. Watch the choice and conditional codes. |
| 1 | System, battle, shop and WANTED messages (`mensagens_sistema`) | 2,182 | Shown constantly; heavy use of `$BN`, `$_I`, `$WW`. |
| 1 | Name lists (`tabelas`) | 3,032 | Items (1,580), enemies, skills, vehicles, classes, titles, paints, NPC and town names. Names are reused inside dialogue through codes, so fix them first. |
| 1 | **Executable strings** (`executavel`) | 1,890 | Options, save/load, naming screen, shops, minigames, Download Play. Fixed slots: must fit the original bytes (§5). |
| 1 | **Text in images** | 138 images | Menus, battle commands, town map, title screen, opening text: [TEXT_IN_IMAGES.md](TEXT_IN_IMAGES.md) |
| 2 | Descriptions and hunting guide (`descricoes`) | 1,908 | Item/skill/class help and the monster guide. |
| 2 | Shop window titles (`nomes_falantes`) | 225 | `NAME` section of shop `.MSG` files. |
| 2 | Staff credits (`creditos`) | 450 | Mostly names; translate the job titles. |
| 2 | DS menu title (`menu_interface`) | 12 | 2 programs × 6 language slots |
| — | Script literals (`scripts`) | 2,182 | **Do not translate**: NPC lookup keys, flags, debug. See below. |
| — | Internal map IDs (`listas_internas`), dev notes (`texto_simples`) | 851 | Not shown in game |

**Script literals.** Most of them are hashed or compared by the game:

- 258 of them are the Japanese NPC names that the scripts hash to find an entry in `NAME_NPC.ARR` (see [FILE_FORMATS.md §6](FILE_FORMATS.md#6-name-tables-name_npcarr-and-name_townarr-ler_arr_nomes));
- the rest are flag and event names, and debug prints.

Changing them breaks lookups. A handful of short words may be shown as options. That is *pending*: if a Japanese word survives in game after everything else is translated, look here.

## 3. Translate

There is one `.po` per `.pot`:

- `msgctxt` = key (`B7BA6019:p0`, `c2425`, `0x0211A3C4`…);
- `msgid` = Japanese;
- `{END TEXTBOX}\n` = NUL page break: keep the count;
- `<!empty>` = empty entry.

The comment lines (`#.`) give the category, byte offset, script label (`rotulo`) and other notes.

Rules for the codes are in [CONTROL_CODES.md](CONTROL_CODES.md). In short:

- copy every `$…` and `@…` code;
- translate the arguments of `$WSA(…)`/`$WSB(…)` (they are menu options) and of `$?s(…)`, `$?m(…)` and `$?r(…)`;
- stay within 3 lines per dialogue page, and 236 pixels per line;
- write `％` (full width), never `%`, unless the original has it;
- work out the number of every `@xNNN` again: it steps back from the end of your words.

Read [IN_GAME_LIMITS.md](IN_GAME_LIMITS.md) **before** choosing names: an item, enemy or skill name of more than 11 characters is cut unless the program is
changed.

The script label (`info.rotulo`, e.g. `T11_CBL_N8_SEL20`) usually tells you the place (`T11`), the NPC (`N8`) and the kind of line (`SEL` seems to mark a choice prompt) of an entry. `info.rotulo_origem` says whether the label was found as text (`direto`) or rebuilt by variation (`inferido_…`, a hint only). `tools/18_traducao.py` groups lines by map, speaker or event and exports every entry with its context as JSON lines: see [TRANSLATOR_TOOLS.md](TRANSLATOR_TOOLS.md).

## 4. Fonts

The game fonts have no accented Latin letters. See [TEXT_IN_IMAGES.md → Fonts](TEXT_IN_IMAGES.md#fonts) for what is there and the two ways to add glyphs. Rebuild `WTD16.NFTR` (WANTED posters) with the translated boss names. Step 14 checks each text against the font that draws it and measures every line in pixels ([REINSERTION.md](REINSERTION.md) §2).

## 5. Rebuild the files

`tools/14_validar_traducao.py` checks your `.po` files and `tools/15_montar_rom.py` builds the ROM and a patch.
How each format is written, the font-glyph file and the limits: [REINSERTION.md](REINSERTION.md). Images:
[GRAPHICS.md](GRAPHICS.md). Executable strings that need more room: [EXECUTABLE_STRINGS.md](EXECUTABLE_STRINGS.md).

## 6. Check what is still untranslated

Unpack your translated ROM into another folder, then export it and compare:

```powershell
python -X utf8 -B tools/00_extrair_rom.py "D:\my_build\translated.nds" D:\my_build\extraido
python -X utf8 -B tools/02_exportar.py rom=D:\my_build\extraido\rom pak=D:\my_build\extraido\pak child=D:\my_build\extraido\child --saida textos_mybuild
python -X utf8 -B tools/06_residuos.py textos_mybuild
python -X utf8 -B tools/07_volumes.py textos_mybuild "My language"
```

`06` classifies every Japanese leftover as **visible**, **probably visible** or **internal**. For executable strings, `05` run on your build tells which ones are still referenced by code. Then go through [`data/texturas_com_texto.tsv`](../data/texturas_com_texto.tsv) for the images: no tool can see those.

## 7. Easy to miss

- The **Download Play child** (`child.srl`) has its own executable (413 strings) and banner.
- **Choice arguments** (`$WSB(…)`) are text.
- The **frog-race names** in overlay 1 are Shift-JIS fixed fields, not UTF-16.
- **Battle commands and the field menu** are pictures (`Menu/pack_data.pak`).
- **Shop window titles** live in the `NAME` section of `.MSG` files, not in a `.NAM`.
- **NPC names** come from `NAME_NPC.ARR`. Translate them there, but leave the Japanese keys in the scripts alone.
