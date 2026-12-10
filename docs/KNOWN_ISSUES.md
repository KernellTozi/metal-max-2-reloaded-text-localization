# Known issues and limits

Each item says what is **confirmed** (seen in the data or proven by a test), what is a **hypothesis**, and
what is **pending** (needs a check in game). Nothing in this repository has been confirmed by playing a
translated build.

## What would stop a translation today

| # | Issue | Status | Effect | Way around |
|---|---|---|---|---|
| 1 | Executable strings (ARM9, overlays, child ARM9) can only be replaced **in place** | confirmed (tool limit) | A translation longer than the Japanese bytes is refused. UTF-16 strings keep their character count; Latin text usually fits, long menu words may not | Shorter wording; pointer relocation is not implemented (a pointer search also hits numbers that look like addresses) |
| 2 | Fonts have no accented Latin letters | confirmed | Characters are refused by step 14 until glyphs are added | `15 --glyphs=` (§5 of [REINSERTION.md](REINSERTION.md)); drawing them is manual |
| 3 | Script literals (`.NUT`) are Shift-JIS | confirmed | No accented Latin letters there | Only a few literals are shown to players (most are keys, flags, debug); confirm which in game |
| 4 | Words drawn in pictures are not written back | not implemented | Battle commands, field menu, town-map names, story intro, minigame titles, WANTED names stay Japanese | Edit the images with other tools, same size and palette ([TEXT_IN_IMAGES.md](TEXT_IN_IMAGES.md)) |
| 5 | No check of on-screen width or name-length limits | not implemented | Text can overflow windows or be cut by fixed-size name buffers | Use the sizes in the docs; test in an emulator |

## Data and formats

- **`.NAM` references** (confirmed by data, step 13): 33 tables reach 5,727 of 5,855 strings. 128 strings have no
  known table (four pools and the end of `MAP_INFOW`); they can only change in place. Other references to
  the found strings may exist in code (hypothesis); the tool keeps old slots so a missed reference still
  shows text. *Pending:* check item, enemy and message names in game after a translation.
- **Name buffers** (hypothesis): menus copy names into fixed buffers. Their sizes are not mapped for the
  Japanese build. Long item/enemy/skill names may be cut or overwrite neighbours. *Pending.*
- **`NPCT` +28** (confirmed): a `NAME` offset in 4,718 of 4,723 records; the other 5 (one debug map) hold the
  value 1 and are left untouched.
- **Script lookup keys** (confirmed by data): NPC and town names are found by the CRC32 of the Japanese name in
  Shift-JIS. Those literals are refused by step 14.
- **Executable strings without a direct pointer** (`info.referencia = sem_ponteiro_direto`, 410): they are
  real text in string tables (shop names, attack names, map names...), read by base + index or not at all.
  *Pending:* which ones appear in game.
- **Suspicious executable strings** (`info.suspeito`, 38): pointed to, but one character long or mixed with
  ASCII letters; some are labels (sizes, elements), some are data. Refused unless `--allow-suspicious`.
- **Reviewed noise** (estimated coverage): 241 binary files (of the 851 that step 12 checks) (collision, camera, animation, map, model data)
  have byte pairs that look like kanji; they were reviewed as a format, not character by character. 26 short
  spans of the two ARM9 files were reviewed one by one (`RUIDO_TRECHOS` in `tools/projeto.py`).

## Rebuild

- **Download Play child** (confirmed): `child.srl` ends with a 0x88-byte RSA signature (`ac` magic). A real DS
  checks it before running a Download Play program; it cannot be recomputed. A translated child will likely
  run in emulators only (hypothesis). Leaving the child untranslated avoids the problem.
- **ARM9 recompression** (confirmed by test): the image must still compress into its original size. In-place
  edits make it slightly more compressible, so it fits with room to spare; an error is raised otherwise.
- **Result is a trimmed ROM** when files grow: the padding after the used area is dropped. Emulators and
  flash carts accept this (hypothesis, common practice).
- **VCDIFF / xdelta**: the `.xdelta` file follows RFC 3284 and is decoded by our own decoder; it was not tested
  with the xdelta3 program. **Pending.** The `.bps` file is self-checked with CRC32.
- **Secure-area checksum** (header `0x6C`): untouched, because the ARM9 is rebuilt without changing its first
  0x4000 bytes. Changing those bytes is refused.

## Extraction

- The text count is 32,638 game texts (plus 1,487 raw-scan candidates kept apart, see
  [DATA_DICTIONARY.md](DATA_DICTIONARY.md)). Debug menus, development notes and script keys are included and
  marked; they are not all things a player sees.
- Script labels of dialogue IDs: about 70% recovered (CRC32 search); the rest show only the hash.
