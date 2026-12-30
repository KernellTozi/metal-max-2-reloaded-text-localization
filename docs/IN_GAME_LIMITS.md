# In-game limits: what fits, and what breaks

The files of the game accept long texts; the **program** does not always. This page lists the sizes, spacings and traps
found while a complete translation (Japanese to Brazilian Portuguese) was built with this toolkit and played. All
addresses are in the ARM9 of the Japanese ROM (load address `0x02000000`) unless an overlay is named (overlays load at
`0x02274CC0`).

How each line is known:

- **code**: read in the program;
- **seen**: seen on screen or as a crash by a person playing that translation;
- **measured**: computed from the program and the fonts, or measured on a screenshot.

The toolkit writes texts, fonts and images. It does **not** change the code: where this page gives the address of a
limit, raising it is a change to the program that you make and test yourself. Step 14 knows the drawing rules of §2 and the
width of the speech window; everything else here has to be checked by you.

## 1. Names copied into fixed rows of memory

The program copies names from the `.NAM` pools into small tables of rows, one table per kind of name. A row holds
4 bytes of header, the characters and an end mark; a longer name is cut.

| Names | Table in memory | Rows | Bytes per row | Characters that fit | Largest row tried in the translation |
|---|---|---:|---:|---:|---|
| Items (`ITEMLIST`) | `0x02194104` | 10 | `0x1C` | 11 | `0x3C`: 27 characters |
| Enemies (`ENE_MONSTER`) | `0x021942C0` | 10 | `0x1C` | 11 | `0x38`: 25 characters |
| Places (`MAP_INFOW`) | `0x02193D94` | 3 | `0x24` | 15 | `0x70` |
| Battle texts (`BTL_ACT_MSG`) | `0x0219447C` | 10 | `0x44` | 31 | `0x78`: 57 characters |
| Skills (`SKILL_TABLE`) | `0x02193EA4` | 5 | `0x1C` | 11 | `0x30`: 21 characters |
| WANTED enemies (`WANTED_DATA`) | `0x02193FD4` | 5 | `0x1C` | 11 | `0x30`: 21 characters |

(code; the enlarged rows were seen working.) The tables lie one after the other, so a larger row needs the table moved to
free memory, with every literal that holds its address and every `movs rX, #size` changed. Two traps:

- **Places.** The code reads the path of the map file at *table + `0x6C`* (the pointer comes from the literal at
  `0x020F428C`). A table moved without that word makes the game open garbage and stop (seen).
- **Skills and WANTED names.** They share code, and the open file is kept right after the rows (path at `+0xF0`, file at
  `+0xF4`). `0x30` bytes per row is the most that one instruction can still reach.

Other places that cut text:

| Text | Limit | Where | What happens beyond it | Known by |
|---|---|---|---|---|
| Item and skill descriptions | 61 characters | `0x0206D1EE` | cut. The destination already has room for 122 | code, seen |
| Text of an information window | 64 characters | field `0x1C`–`0x9C` of the window object | a longer description writes over the memory that follows | code |
| Titles (`SYSWORD_TOORINA`) | 16 characters | `0x0206ED26`; in dialogue `0x02038C86` | no end mark: squares after the name | code, seen |
| Names in the help screens | 16 characters | `0x020A2118`, `0x020A213C`, `0x020A2160`, `0x020A2184` | cut | code |
| Battle notices (`BTL_MESSAGE`) | 42 characters, names included | `0x020D3282`, `0x020D32E0`; queue of 30 rows of 42 at `0x021ABD48` | cut | code, seen |
| Plate with the shop title or the speaker (`NAME` section of `.MSG`) | 15 characters | `0x020C5F10`; text at `0x021AA608`, another object right after it | cut. The drawing already reserves 20 | code, seen |
| Options of the inn rooms | 4 characters | `0x0203B7D4`, `0x0203B7D8` | cut | code, seen |
| Tank weapon in battle | 9 characters | width table used at `0x020728C8` | the box gets no width for a longer name | code, seen |
| `GUIDE_SHOUSAI` (hunting guide) | 32,768 characters in the pool | u16 offsets | step 14 refuses it (`pool would exceed…`) | code |
| Names typed by the player | 5 characters (character), 7 (vehicle) | save data | cannot grow without changing the save | code |

## 2. How the program spaces letters

The font widths alone do not give the width of a line:

| Where | Between letters | ASCII space | Address | Known by |
|---|---|---|---|---|
| Dialogue, scenes, menus, lists (`LC12`) | **+1 pixel** after every character | from the font | `0x02056490` | code, seen |
| Speech window and scene texts | +1 pixel | a fixed **6 pixels**, whatever the font says | `0x020C6D7E`, `0x02067F02` | code, seen |
| Labels drawn as sprites (menu titles and some lists) | 0 | from the font | `0x02062112`, `0x02062140`, `0x02062210`, `0x0206229E`, `0x02062304`, `0x0206595A`; overlay 8 `0x0227519C`, `0x022751BE`, `0x022753A0`, `0x022754A2`, `0x02275B76`, `0x02275BB8` | code, seen |
| Quest list | 0 | from the font | `0x02065F0E` | code, seen |

A Latin text with 0 pixels between letters is hard to read: those instructions (`movs r2, #0`) are the ones to change.
If you change the 6 pixels of the space, change `space` of the speech group in `projeto.LARGURAS` too, so that step 14
measures what your ROM draws.

| Window | Usable width | Known by |
|---|---:|---|
| Speech window | 236 px: the text starts at x = 11, the frame is at x = 248, the widest original line draws 236 | measured, seen |
| Item name in lists | 126 px: above it the picture reserved for the name doubles in size | code |
| Destinations of the teleporter (21 texts, table at `0x020FB404`) | 91 px | measured, seen |

- The picture of a line wider than 256 pixels doubles to 512 (code). It may then not fit in the video memory (hypothesis).
- The size of a menu label is reserved with a row of 20 `■` characters: do not make that glyph wider.
- The skill boxes of the subclass screen (overlay 7, table at `0x02279520`) are erased by their own width only. A longer
  name leaves pixels behind when the class changes (seen).
- When the choice window closes it does not erase the last column of its text (`0x020BB3C0`).

## 3. Codes and characters that behave differently from what they look like

- **`%` in a text.** Help texts go through the game's `printf`. An ASCII `%` followed by a letter (even after a space:
  `5% n…`) is read as a format, and the game stops (seen). The original writes the full-width sign `％` (U+FF05): do the same.
  Step 14 refuses an ASCII `%` that the original does not have.
- **`@xNNN` steps back.** It moves the drawing position **NNN pixels to the left** of where the text already drawn ends; it
  is not a column (code, seen). Every translated line with `@x` needs its own numbers, worked out from the width of the words
  before it.
- **An empty name.** `$_1` is empty for somebody who has not said their name yet. The original has only an opening quotation
  mark after it, but a style like `Name: text` shows a lonely `: ` (routine at `0x02028A30`; seen).
- **Equal enemies** get a letter glued to their name (`$BN`, routine at `0x020E24E8`, letters at `0x0211A686`), with no space.
- **`$?s (`** (with a space before the bracket) occurs in the original. An isolated run of the routine did not take the space
  (hypothesis). Write `$?s(` without it.
- **Script lookup.** NPC names in the scripts are keys: see [FILE_FORMATS.md](FILE_FORMATS.md).

## 4. Fonts

- **Never move ASCII (U+0020–U+007A) or kana (U+3041–U+30F6) of `LC12` to other glyph numbers.** At start the game
  reserves memory for those two ranges as *last glyph number − first glyph number* (`0x02026910`). If one of these characters
  points to a new glyph at the end of the font, it reserves far too much and the game stops on a black screen (seen).
  Adding characters is safe, and so is changing the drawing or the width of a glyph in its place. `--glyphs` only adds.
- **`004_ITEM`** draws the menu of the title screen and the lists of items, skills and status screens (seen): add your new
  characters to it too.
- The keyboard of the naming screen is a table of 17 keys of 16 bytes at `0x020FF7F4`.

## 5. Room in the program and in the ROM

- **Debug effect viewer.** `0x02113190`–`0x02115B50` holds only the names of the effects shown by a development tool
  (routine `0x020AA50C`, pointer tables from `0x02115B70`). The game never opens it. The translation reused this area for
  longer texts and enlarged tables (code, seen).
- The ARM9 must still compress into its original size. With all the changes above it did (test).
- **More than 64 MiB.** A complete translation with redrawn images gave a ROM of 67.2 MB. It opens in the melonDS
  emulator (seen); no flash cart was tested.
- The `_B2` screens `014`, `016` and `116`–`124` of `SubMenu/pack_data.pak` share the tile set `003_BASE1`: tiles you
  add for one of them are used by all.

## 6. A defect of the original game

The battle draws its objects from a list of 134 entries at `0x0212989C` (routine `0x0202743C`) and does not check
whether the list is full. Large attacks with every text on screen can fill it, and the game stops. It is not caused
by a translation, but one that adds objects to the battle screen reaches it sooner (seen).

## 7. Texts that nobody will see

These are in the export because the files hold them. As far as the program and the scripts show, the player
cannot reach them (code; estimated for the whole list):

- the names of the effect viewer (§5), the debug menu (`0x02108AE3`–`0x02109300`, with the revision string at `0x021094FA`),
  the debug viewer at `0x02116A58`–`0x02116C40` and the menus of overlay 4;
- `SYSWORD_SUBABILITYNAME`, `SYSWORD_SUBCLASSNAME` and `SETUMEI_SUBABILITY.SET`: numbered placeholders of a system that this
  game does not have. No table leads to the first two ([REINSERTION.md](REINSERTION.md) §4);
- `SAKUSEI_BASHO`: names of places that are not in this game;
- in `MAP_INFOW`, the test map and ten plain names of terrain that none of the 438 maps uses;
- in `BTL_ACT_MSG`, the entries with no `$` code: internal labels of the actions. The message shown is the next entry;
- the test party of `PLAYER_INITDATA`, the test vehicles of `CARINIT_INITDATA`, the test enemies of `ENE_MONSTER`;
- the map `T00` (`T00/…/000_T00.MSG`, `001_T00R01B01.MSG`): the debug menu of the developers.

If you find one of them on screen, please report it.
