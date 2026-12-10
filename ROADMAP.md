# Roadmap

Ordered by how much each item blocks a translation. Status words: done, partial, open.

| Item | Status | Notes |
|---|---|---|
| Text extraction with coverage proof (counts and byte ranges) | done | steps 00–02, 05, 12 |
| `.pot` export, `.po`/TSV import and checks | done | steps 03, 14 |
| Rebuild of every text format, PAK, NCPS, ARM9/overlays, ROM, patches | done | steps 15, 16; [REINSERTION.md](docs/REINSERTION.md) |
| `.NAM` reference tables | partial | 5,727 of 5,855 strings; 4 small pools, 10 strings and 13 disputed boundary fields without a table |
| Font glyphs | partial | adding works; glyphs must be drawn by hand |
| Executable strings longer than their slot | open | needs a pointer map built from code (disassembly), not a pointer search |
| Name buffers and window widths | open | measure in game or from code; then add width checks to step 14 |
| Which script literals and table strings players actually see | open | needs in-game checks |
| Pictures with text (`.TEX`, `NCGR`/`NSCR`) | open | decoding exists (step 09); writing back does not |
| VCDIFF tested with the xdelta3 program | open | BPS is the safe choice meanwhile |
| A translated build played from start to end | open | the only real proof |
