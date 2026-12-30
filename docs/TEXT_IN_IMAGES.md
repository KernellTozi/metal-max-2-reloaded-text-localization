# Text in images, fonts and audio

A byte scan cannot find text that is **drawn in pixels**. This page lists every image with text, and describes the fonts a translation has to extend.

## Images with text

All **12,498 images** were decoded and inspected visually, through contact sheets (`tools/09_folhas_de_contato.py`):

- 12,309 3D textures (`.TEX`, Nitro texture formats: palette 4/16/256 colours, A3I5, A5I3, 4×4 compressed, direct colour);
- 63 tile sets (`NCGR`) with their 126 screens (`NSCR`) and palettes (`NCLR`), drawn on the 2D layers.

245 images have text. The list (package, file, class and the screen where it appears) is [`data/texturas_com_texto.tsv`](../data/texturas_com_texto.tsv). The words themselves are not published; open the image from your own copy.

| Class | Images | Meaning |
|---|---:|---|
| `jp_texto` | 138 | Japanese to translate |
| `outro_idioma` | 66 | English or Latin letters (`STATUS`, `GOAL`, `EXIT`, `ON`/`OFF` buttons, neon signs…). Translate only if you want them localized. |
| `logo` | 9 | Publisher/developer logos and the game logo |
| `numeros` | 32 | Digits, room and floor numbers |

The other images were checked and have no text to translate: portraits, maps, effects, icons. Until 2.1.2 the list had 124 images: buttons
and panels in English, digits, the "now" marker, the bonus wheel, the out-of-ammo lettering, 14 town maps (one line called
"several") and others were missing or in the wrong class.

### Where the Japanese in images is

| Area | Images | What |
|---|---:|---|
| `Menu/pack_data.pak` | 72 | <ul><li>Field menu and battle command column (`ICON05`, battle command plates);</li><li>status, equipment and tank-status headings;</li><li>shop, garage, rental, crafting and services tabs;</li><li>weapon types and range labels;</li><li>the **control panels** of in-game terminals, their titles (10) and the lift buttons;</li><li>WANTED stamp and bounty screen, roulette, ranking, guide, gauges, bonus, Download Play.</li></ul> |
| `SubMenu/pack_data.pak` | 9 | Status, classes, affinity, shop/equipment, ranking and hunter-name screens |
| `SubMenu/Town/pack_data.pak` | 19 | **2D screens:** 15 town maps with their names, the title screen menu, the Download Play screen, the content-rating notice (`000_CESA_ATTENTION.NSCR`, drawn with the tile set `007_LOGO_INC.NCGR`) |
| `Battle/effect/tex` | 6 | Lettering shown as a battle effect (out of ammo) |
| `Mini/**` | 11 | Frog race (titles, labels), tank minigame (title, labels), slot machine score board |
| `SubMap/tex/pack_data.pak` | 9 | Shop icons and signs inside towns (salon, car wash…) |
| `EVENT/tex`, `EVENT/TXT01` | 3 | **Opening story text** (drawn as textures) |
| `ED/tex` | 1 | Ending |
| `Battle/enemy/ez356/tex` | 6 | Letters on the roulette of one boss |
| `World/tex` | 1 | A sign on the world map |
| `pack_data.pak` | 1 | The **WANTED poster font** `WTD16.NFTR` (see below) |

**2D screens** (`NCGR` + `NSCR`) are tiled. **Textures** keep their size and format. `tools/17_graficos.py` exports all of them to PNG and rebuilds the game files from edited PNGs, including 4×4 compressed textures and screens that need new tiles: see [GRAPHICS.md](GRAPHICS.md).

## Fonts

There are four `NFTR` fonts, all with **UTF-16** character maps:

| Font | Height | Glyphs | Used for | Latin coverage |
|---|---:|---:|---|---|
| `LC12.NFTR` (NitroFS root) | 11 | 7,111 | Dialogue and menus: it has every character of every original text (proven) | ASCII + `§ ¨ ° ± ´ ¶ × ÷`, Greek, Cyrillic, full-width forms |
| `debug_LC_10.NFTR` (NitroFS root) | 9 | 7,111 | Debug screens | same as LC12 |
| `ITEM.NFTR` (`pack_data.pak`) | 14 | 3,724 | the menu of the title screen and the lists of items, skills and status screens (seen in game) | same Latin set, fewer kanji |
| `WTD16.NFTR` (`pack_data.pak`) | 16 | 104 | WANTED poster names: exactly the characters of the 42 names in `WANTED_DATA.NAM` (proven by data) | **only** the kana and kanji of the bosses' names, 3 ASCII signs |

- **None of them has accented Latin letters** (`á é ç ã ñ ü`…). A translation into a European language must add glyphs. Two options:
  - extend the character map: add a map entry and a glyph in the `CGLP` block, plus its width in `CWDH`;
  - reuse code points of glyphs the translation will not need (kanji) and convert the text to those code points when inserting it.
- `WTD16.NFTR` must be rebuilt with the translated boss names, or the posters will show blanks.
- The half-width ASCII glyphs are proportional (per-glyph widths in `CWDH`), so Latin text fits more characters than the full-width budgets in [CONTROL_CODES.md](CONTROL_CODES.md#size-budgets).

## Audio and video

The only sound file is `MM2R_Sound.sdat` (sequenced music and sound effects). The game has **no voice acting and no video files**, so there is nothing spoken to subtitle.
