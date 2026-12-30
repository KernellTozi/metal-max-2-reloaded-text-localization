# File formats that hold text — Metal Max 2: Reloaded (Nintendo DS)

Every format below was verified byte by byte against the original Japanese cartridge: every file of each type goes through its reader without error.
Numbers are **little-endian**. Unless stated otherwise, text is **UTF-16LE** and each string ends with a 16-bit NUL.
Offsets are always in **bytes**, except where a table says "characters" (UTF-16 units).

The readers live in [`tools/leitores.py`](../tools/leitores.py) (text formats) and [`tools/mm2rdoc/nds.py`](../tools/mm2rdoc/nds.py) (ROM and packages). Each section names the function.

Quick map of where each kind of text lives:

| What the player sees | File(s) | Section |
|---|---|---|
| Dialogue, NPC lines, event text | `xls/npc/**/pack_data.pak/*.MSG` | [3](#3-dialogue-msg-ler_msg) |
| Shop title in a shop window | `NAME` section of the shop's `.MSG` | [3](#3-dialogue-msg-ler_msg) |
| Item, enemy, skill, vehicle, class, title, paint names; system, battle, shop, WANTED messages; hunting guide | `xls/data/pack_data.pak/*.NAM` | [4](#4-string-pools-nam-ler_nam) |
| Item, skill, class descriptions | `xls/data/pack_data.pak/SETUMEI_*.SET` | [5](#5-description-tables-set-ler_setu) |
| NPC names, town names | `NAME_NPC.ARR`, `NAME_TOWN.ARR` | [6](#6-name-tables-name_npcarr-and-name_townarr-ler_arr_nomes) |
| Staff credits | `STAFF_LIST.ARR` | [7](#7-staff-credits-staff_listarr-ler_staff) |
| Options, save/load, naming screen, minigames, Download Play screens | ARM9, overlays, child ARM9 | [8](#8-executables-ler_executavel) |
| DS menu title | banner | [9](#9-banner-ler_banner) |
| Script literals (labels, flags, NPC lookup keys, debug) | `Script/**/*.NUT` | [10](#10-scripts-nut-ler_nut) |
| Words drawn in pictures | `.TEX`, `NCGR`/`NSCR` | [TEXT_IN_IMAGES.md](TEXT_IN_IMAGES.md) |

---

## 1. ROM, executables and overlays (`tools/00_extrair_rom.py`, `nds.Rom`)

Standard Nintendo DS layout: header, FNT/FAT file system (NitroFS), ARM9, ARM7, overlay table (32 bytes per entry).

- **ARM9** loads at `0x02000000`. It is **BLZ-compressed** (backward LZ). Its module parameters sit at ARM9 offset `0xB88` (autoload list, `compressed_static_end` at `+0x14`, then the magic `0xDEC00621`, `0x2106C0DE`); a 12-byte *nitrocode* footer follows the ARM9 region in the ROM. The BLZ footer is in the last 8 bytes of the compressed image; the first `0x4000` bytes (secure area) are stored raw. Decompressed size: 1,172,952 bytes. The child ARM9 has the same layout (parameters at `0xBD8`).
- **Overlays:** 9 ARM9 overlays, **all loaded at `0x02274CC0`** (they share one RAM area and are never loaded together). Bit 24 of the size/flags word marks BLZ compression.
- **`child.srl`** is a complete second DS program inside NitroFS: the Download Play client. It has its own header, banner, ARM9 (`0x02000000`, decompressed 366,360 bytes) and ARM7. The extractor unpacks it to `extraido/child/`.
- **Loose NitroFS files:**
  - the two fonts (`LC12.NFTR`, `debug_LC_10.NFTR`);
  - the sound archive `MM2R_Sound.sdat`;
  - the icon;
  - a few `.TXT` files.

  Everything else sits inside `pack_data.pak` packages.

## 2. Packages: `pack_data.pak` (`nds.pak_membros`, `nds.pak_nomes`) and the `NCPS` container

There are 899 packages, all directly in NitroFS (the extractor also opens packages inside packages, but this game has none). All header fields are **u16**:

| Offset | Type | Meaning |
|---|---|---|
| 0x00 | u16 | member count N |
| 0x02 | u16 | offset of the member table |
| 0x04 | u16 | offset of the name-fragment pool (ASCII, NUL-terminated) |
| 0x06 | u16 | offset of the name trie |
| table | N × (u32, u32) | member size, member offset (absolute) |

**Member names** are stored in a compressed trie.

- Nodes are written one after another, in the order of their node id.
- Each node is a u16 count followed by that many `(u16 fragment offset in the pool, u16 child id)` pairs.
- An **odd** child id is a leaf: the member index is `(id − 1) / 2`.
- An **even** child id is an inner node; its fragment is a prefix of every name below it.
- A member's name is the concatenation of the fragments on its path.

The extractor writes members as `<index>_<name>` (e.g. `064_SYSMSG_MESSAGE.NAM`), recursively.

**`NCPS` container** (720 members: models, textures, scripts, 2D graphics, some data):

| Offset | Type | Meaning |
|---|---|---|
| 0x00 | char[4] | `NCPS` |
| 0x04 | u32 | decompressed size |
| 0x08 | u32 | 0 (observed) |
| 0x0C | u32 | size of the compressed stream (observed) |
| 0x10 | — | standard LZ11 (or LZ10) stream |

The tools decompress `NCPS` transparently (`textdoc.compressao.ncps`). **Rebuilding:** `kit.lz.pack_ncps` re-wraps with LZ11 (the toolkit always re-wraps; whether the loader accepts a raw member is untested).

## 3. Dialogue: `.MSG` (`ler_msg`)

A sequence of sections, each `char[4] tag` + `u32 size` + data. Two layouts exist: `TCRC TEXT` and `TCRC TEXT NPCT NAME`.

| Section | Content |
|---|---|
| `TCRC` | N × (u32 **key**, u32 byte offset into `TEXT`) |
| `TEXT` | UTF-16LE. Each key points to a **group**: one or more pages, each ending with NUL; usually one extra NUL closes the group |
| `NPCT` | 32-byte records: +0 u32 byte offset into `NAME`; +4 u32 parameters; +8 char[16] ASCII NPC label (`C01_ETN_N2`); +24 u32 byte offset of a `TEXT` group or 0; +28 u32 byte offset into `NAME` (same as +0 in 4,718 of 4,723 records) |
| `NAME` | UTF-16LE pool: the **title of the shop window** (e.g. "item shop") for the NPCs listed in `NPCT` |

- **Key used in the export:** `KEY:pN`, the hexadecimal key plus the page number inside its group (e.g. `B7BA6019:p0`).
- **The key is a CRC32.** It is the standard CRC32 (zlib) of an ASCII script label such as `T11_CBL_N8_SEL20` or `T01_DRUG_N9`. `tools/11_rotulos_crc.py` recovers 8,931 of the 12,478 labels:
  - from the string literals of the `.NUT` scripts;
  - from ASCII strings in the executables;
  - from numeric variations of the labels found, since scripts build many labels at run time.

  The label is in `info.rotulo` and in `rotulo_script` of the text map; `info.rotulo_origem` says whether it was found as text (1,093) or rebuilt by variation (7,838, hints only). Most missing labels belong to `COMMON.MSG` and `SHOP01.MSG`, which are called from code.
- If several keys pointed to the same group, the export would keep the first and list the others in `info.mesmo_texto_que` (no such case in this game).
- **Rebuilding:** rewrite `TEXT`, recompute every offset in `TCRC` (keys stay the same) and the section sizes. Keep the number of NULs (pages) of each group. Then fix the `NPCT` fields +0, +24 and +28. Writer: `tools/kit/textfmt.py` (`msg_rebuild`).

## 4. String pools: `.NAM` (`ler_nam`)

A plain pool of UTF-16LE strings, each ending with NUL, without a header. Data tables refer to a string by the position where it starts. Almost all tables store a **byte** offset (u16); the encounter table in overlay 6 stores a **character** offset. Both are found by `tools/13_referencias_nam.py`.

- **Key used in the export:** `c<offset in characters>` (e.g. `c2425`; the byte offset is twice that).
- Categories:
  - `SYSMSG_MESSAGE`, `BTL_ACT_MSG`, `BTL_MESSAGE`, `SHOP_SAKABAJOUHOU`, `WANTED_INFO`, `MAP_INFOW` → *system messages*;
  - `GUIDE_*`, `SETUMEI_*` → *descriptions*;
  - all others → *name lists*: `ITEMLIST` (1,580), `ENE_MONSTER`, `SKILL_TABLE`, `SYSWORD_*`, `PAINT_COLORLIST`, `CARINIT_INITDATA`, `PLAYER_INITDATA`, `HUNTER_DATA`, `HUNT_DATA`, `WANTED_DATA`, `LOVE_KUMIAWASE`, `SAKUSEI_BASHO`, `SHOP_RENTALMENU`, `ENCOUNT_DATA`.
- `MAP_INFOA.NAM` is different: an **ASCII** pool of internal map IDs (exported as `listas_internas`, nothing to translate).
- **Rebuilding:** u16 offsets limit the reachable part of a pool to 64 KiB. `tools/13_referencias_nam.py` maps 33 reference tables (in `.ARR` files, the ARM9 and overlay 6) covering 5,732 of the 5,855 non-empty strings; the writer (`nam_rebuild`) keeps strings in place when they fit, appends longer ones and updates every known reference, and repacks the pool if it would pass 64 KiB. Strings with no known table can only change in place. Details: [REINSERTION.md](REINSERTION.md#4-the-nam-pools-and-their-references).

## 5. Description tables: `.SET` (`ler_setu`)

| Offset | Type | Meaning |
|---|---|---|
| 0x00 | char[4] | `SETU` |
| 0x04 | u32 | entry count N |
| 0x08 | N × u32 | absolute byte offset of each string (0 = empty entry) |
| end | — | an ASCII comment after the strings (`/* HasWrite :True ... */`), kept as it is |

- **Key:** the entry index (`indice` in the export).
- **Rebuilding:** rewrite the strings and the offset table; no other file points inside a `.SET`.

## 6. Name tables: `NAME_NPC.ARR` and `NAME_TOWN.ARR` (`ler_arr_nomes`)

| Offset | Type | Meaning |
|---|---|---|
| 0x00 | u32 | entry count N |
| 0x04 | N × (u32, u32) | hash, offset **in characters** into the pool |
| 4 + 8N | — | UTF-16LE pool |

- **Key:** the hash (hexadecimal).
- **The hash is the CRC32 of the Japanese name encoded in Shift-JIS.** That holds for 145 of 150 NPC entries and 54 of 57 towns; the others are variants.
- The **scripts pass the Japanese name as a Shift-JIS string literal**, and the game hashes it to find the entry. 258 script literals reach 139 of the 150 NPC entries this way.
- **Translate the name in the table, and leave the Japanese literal in the script untouched**: changing it changes the hash and breaks the lookup. (Observed from the data; confirm in game.)

## 7. Staff credits: `STAFF_LIST.ARR` (`ler_staff`)

u16 record count N; N records of 14 bytes = u16 type + 6 × u16 **absolute byte offsets** into the UTF-16LE pool that follows. Several fields of one record often point to the same string.

- **Key:** `record.field` (e.g. `12.0`).
- **Rebuilding:** u16 offsets limit the file to 64 KiB.

## 8. Executables (`ler_executavel`)

Text in the ARM9, the overlays and the child ARM9 is **UTF-16LE, NUL-terminated, 2-byte aligned**. A string is exported only if all of these hold:

1. it starts right after a NUL;
2. its RAM address (`base + offset`) appears as an aligned u32 somewhere in the executables of the **same program**: the main ARM9 plus overlays, or the child ARM9;
3. it uses only characters that game text uses, and contains Japanese.

That removes the noise of a raw UTF-16 scan of code. The result is 1,330 strings in the ARM9, 94 in overlays 1, 2, 4, 5, 6 and 7, and 399 in the child ARM9 (this includes the strings with no direct pointer described below).

- **Key:** the RAM address (`0x0211xxxx`).
- **Shift-JIS exception:** overlay 1 (frog-race minigame) stores the frogs' katakana names as fixed-size Shift-JIS fields between NULs. They are exported with `info.codificacao = shift_jis`.
- Screens with `@xNNN`/`@yNNN` codes (options menu) place each part of the string: `@yNNN` sets the row, `@xNNN` steps back NNN pixels from the end of the text already drawn, so each number has to be worked out again for the translated words.
- **Rebuilding:** in place by default (the translation must fit the original bytes). With `--allow-exe-repack` a longer string moves inside its run of strings and its direct pointers are rewritten, where that is safe: see [EXECUTABLE_STRINGS.md](EXECUTABLE_STRINGS.md). The ARM9 is recompressed to exactly its original size; overlays the same way, or stored uncompressed with the compression flag cleared.
- 16 strings are marked `info.referencia = sem_ponteiro_direto`: 14 are reached as base + offset of their block, 2 have no reference found (2.0 counted 410: its pointer reader missed strings that follow an ASCII identifier). `info.suspeito` marks pointed-to strings that may be data.

## 9. Banner (`ler_banner`)

Banner version 1: 6 titles of 128 UTF-16 characters at `0x240 + 0x100 × i` (Japanese, English, French, German, Italian, Spanish). Both the main ROM and `child.srl` have one; all six slots hold the same Japanese title. **Key:** `titulo_<language in Portuguese>` (`titulo_japones`, `titulo_ingles`…).

## 10. Scripts: `.NUT` (`ler_nut`)

Compiled **Squirrel 3** bytecode (`FA FA 'RIQS'`), usually inside `NCPS`. A string literal is an object `10 00 00 08`, then a u32 length, then the bytes in **Shift-JIS**. **Key:** `L<n>`, the index of the literal in the file.

The export keeps literals with Japanese (2,182, category `scripts`, treated as internal):

- **NPC lookup keys:** do not translate, see [§6](#6-name-tables-name_npcarr-and-name_townarr-ler_arr_nomes);
- flag and event names;
- debug prints (`info.depuracao = true` for files named `*DEBUG*`/`T00*` and strings with `★`);
- a few short words that may be shown as menu options (*pending: confirm in game*).

`Script/samples/*.NUT` are plain Squirrel **source** files (Squirrel's own examples), not game text.

- **Rebuilding:** each literal carries its own u32 length, and Squirrel bytecode refers to literals by index, not by byte offset, so a literal can change length in place (`nut_rebuild`; round trip confirmed, in-game effect pending). It must stay Shift-JIS.

## 11. Other files

- `.TXT` / `.BAT` (25 lines): development notes in Shift-JIS, not shown in game.
- Fonts (`.NFTR`): see [TEXT_IN_IMAGES.md](TEXT_IN_IMAGES.md#fonts).
- Collision (`.COL`), camera (`.TCP`), animation (`.ADB`), map (`.MAP`) and model (`.MOG`) data: no text. The raw scan finds kanji-looking byte pairs in them; all were reviewed ([`data/cobertura.tsv`](../data/cobertura.tsv), `situacao = ruido_revisado`).
