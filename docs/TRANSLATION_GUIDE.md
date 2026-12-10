# Translation guide

A practical path from the Japanese cartridge to a translated, playable build.

## 0. What you need

- Your own dump of the Japanese cartridge; check it against [SOURCES.md](SOURCES.md).
- Python 3.11+ (standard library only; Pillow only for contact sheets).
- A gettext editor (Poedit, Weblate, Lokalize…), a hex editor, a DS emulator.
- A tool to rebuild the NitroFS of a DS ROM (any common NDS file-system tool). These tools read the ROM; they do not write it.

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
| 1 | **Executable strings** (`executavel`) | 1,839 | Options, save/load, naming screen, shops, minigames, Download Play. Needs code patching (§5). |
| 1 | **Text in images** | 90 images | Menus, battle commands, town map, title screen, opening text: [TEXT_IN_IMAGES.md](TEXT_IN_IMAGES.md) |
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
- stay within 3 lines per dialogue page.

The script label (`info.rotulo`, e.g. `T11_CBL_N8_SEL20`) usually tells you the place (`T11`), the NPC (`N8`) and the kind of line (`SEL` seems to mark a choice prompt) of an entry. Use it to group lines by speaker when there is no other context.

## 4. Fonts

The game fonts have no accented Latin letters. See [TEXT_IN_IMAGES.md → Fonts](TEXT_IN_IMAGES.md#fonts) for what is there and the two ways to add glyphs. Rebuild `WTD16.NFTR` (WANTED posters) with the translated boss names.

## 5. Rebuild the files

| Format | How to write it back |
|---|---|
| `.MSG` | Rewrite `TEXT`, recompute every `TCRC` offset (keys stay), keep the pages per group, fix section sizes. If the file has `NPCT`/`NAME`, recompute the `NPCT` offsets. |
| `.NAM` | Data tables point to strings by character offset. Keep each string at its offset (pad or shorten) unless you also update the referring table. |
| `.SET` | Rewrite strings and the offset table. |
| `NAME_NPC.ARR` / `NAME_TOWN.ARR` | Rewrite the pool and the character offsets; **keep the hashes**. |
| `STAFF_LIST.ARR` | Rewrite the pool and the u16 byte offsets (file must stay under 64 KiB). |
| Executables | Patch the decompressed ARM9/overlay: in place if it fits, otherwise add the string in free space and redirect every pointer (the map lists the RAM address of each string). Then recompress with BLZ, or store uncompressed and clear the overlay's compression flag (bit 24 of the size word). |
| Banner | 6 × 128 UTF-16 characters; recompute the banner CRC16s. |
| `pack_data.pak` | Rebuild the member table (u32 size, u32 offset) with the new member sizes. The name trie and pool do not depend on sizes and can be copied as they are. |
| `NCPS` | Re-wrap with LZ11 and update the decompressed and compressed sizes in the header. |
| `.TEX`, `NCGR`/`NSCR` | Same size and format. Keep the tile count of 2D screens, or rebuild the screen map. |

Finally, rebuild the NitroFS with your edited files and fix the header CRC.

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

- The **Download Play child** (`child.srl`) has its own executable (392 strings) and banner.
- **Choice arguments** (`$WSB(…)`) are text.
- The **frog-race names** in overlay 1 are Shift-JIS fixed fields, not UTF-16.
- **Battle commands and the field menu** are pictures (`Menu/pack_data.pak`).
- **Shop window titles** live in the `NAME` section of `.MSG` files, not in a `.NAM`.
- **NPC names** come from `NAME_NPC.ARR`. Translate them there, but leave the Japanese keys in the scripts alone.
