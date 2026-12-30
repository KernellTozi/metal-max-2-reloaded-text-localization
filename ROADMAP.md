# Roadmap

Ordered by how much each item blocks a translation. Status words: done, partial, open.

| Item | Status | Notes |
|---|---|---|
| Text extraction with coverage proof (counts and byte ranges) | done | steps 00–02, 05, 12 |
| `.pot` export, `.po`/TSV import and checks | done | steps 03, 14; TSV from spreadsheets (UTF-8/UTF-16, quoted cells) |
| Structural check of control codes | done | `kit/codes.py`: windows, pages, choices, nested conditions, substitutions, printf |
| Provenance from the ROM to the patch | done | SHA-256 in every report; mismatches refused by step 14 |
| Rebuild of every text format, PAK, NCPS, ARM9/overlays, ROM, patches | done | steps 15, 16; [REINSERTION.md](docs/REINSERTION.md) |
| Pictures with text (`.TEX`, `NCGR`/`NSCR`/`NCLR`) | done | step 17 ([GRAPHICS.md](docs/GRAPHICS.md)); video-memory limits of larger tile sets are not checked |
| Executable strings longer than their slot | partial | inside their run, with direct pointers only ([EXECUTABLE_STRINGS.md](docs/EXECUTABLE_STRINGS.md)); an area that a translation can reuse is known ([IN_GAME_LIMITS.md](docs/IN_GAME_LIMITS.md) §5), the toolkit does not use it by itself |
| Line widths in pixels | partial | per font and per group, with the spacing of the program; the speech window is measured, the others use the widest original line |
| `.NAM` reference tables | partial | 5,732 of 5,855 strings; 119 of the others have no table in any file (leftovers that the game does not show), 4 are disputed |
| Font glyphs | partial | adding works and is checked; glyphs must be drawn by hand |
| Tools for translators | done | step 18 and `tools/mm2r.py` ([TRANSLATOR_TOOLS.md](docs/TRANSLATOR_TOOLS.md)) |
| CI on Windows and Linux, VCDIFF checked with xdelta3 | done (set up) | first result after the workflow runs on GitHub |
| Name buffers in memory | partial | the tables of names and the cuts found so far, with addresses: [IN_GAME_LIMITS.md](docs/IN_GAME_LIMITS.md); the toolkit does not check them yet |
| Which script literals and table strings players actually see | open | needs in-game checks |
| A translated build played | partial | a complete translation was built and played by its translator; not proven screen by screen |
