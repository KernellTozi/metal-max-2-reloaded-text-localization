# Known issues and limits

## How claims are classified

| Word | Meaning |
|---|---|
| **proven** | seen in every file, or shown by a test whose result is recorded here |
| **estimated** | reviewed by sampling or by format, not item by item |
| **internal** | text that exists in the data but is not meant for players (debug, keys, notes) |
| **potentially visible** | text that may reach the screen; nobody has checked where or whether it does |
| **gameplay-confirmed** | seen on screen in a build made with these tools |
| **hypothesis** | a reasoned guess |
| **pending** | needs a check in game or in the code |

**No claim in this repository is gameplay-confirmed yet.** No translated build made with these tools has been
played.

## Coverage of the text

| Claim | Class |
|---|---|
| 32,638 texts exported. Each is read back at its offset with the same bytes. | proven (step 12) |
| 610 files are fully covered by the exported byte ranges | proven (step 12) |
| 241 binary files (collision, camera, animation, map, model data) have byte pairs that only look like kanji | estimated (reviewed by format); 26 short ARM9 spans reviewed one by one |
| 1,487 raw-scan candidates kept apart | estimated noise (reviewed) |
| Debug menus, development notes (25), script keys (263), the internal map-ID list (826) | internal |
| Script literals (`.NUT`) other than keys and debug | potentially visible; which ones appear is pending |
| Executable strings without a direct pointer (16: 14 reached as base + offset, 2 with no reference found) | potentially visible; pending |
| Executable strings flagged suspicious (38: one character, or mixed with ASCII) | hypothesis: some are labels, some are data; refused unless `--allow-suspicious` |
| Text drawn in images: 124 images with text (90 Japanese) | proven by visual review of all 12,498 images |

## What a translation can and cannot do today

| # | Limit | Class | Effect | Way around |
|---|---|---|---|---|
| 1 | Executable strings longer than their slot | tool limit | Allowed only with `--allow-exe-repack`, only inside their run, only when every string of the run has direct pointers alone. 21 runs are blocked (pointer into the middle, suspicious string, base + offset access, pointer from another overlay). | Shorter wording; [EXECUTABLE_STRINGS.md](EXECUTABLE_STRINGS.md) |
| 2 | A data word equal to a string address is rewritten with the real pointers | hypothesis (risk) | Possible corruption, only when strings are relocated | Check every screen with relocated strings |
| 3 | Fonts have no accented Latin letters | proven | Refused by step 14 until glyphs are added | `--glyphs` ([REINSERTION.md](REINSERTION.md) §5); glyphs are drawn by hand |
| 4 | Script literals (`.NUT`) are Shift-JIS | proven | No accented Latin letters there | Most are keys, flags or debug |
| 5 | Line widths are checked against the widest original line of each group, not each real window | tool limit | A line can pass the check and still overflow a narrow window | Emulator test |
| 6 | Name buffers (fixed sizes in memory for item, enemy and skill names) are not measured | pending | Long names may be cut or overwrite neighbours | Keep names near the original length; test menus |
| 7 | 128 `.NAM` strings have no known reference table | proven (all 16,628 files searched) | They change only in place (same length or shorter) | [REINSERTION.md](REINSERTION.md) §4 |
| 8 | Which screens use the `ITEM` font | hypothesis | Characters missing there are only a warning | Add glyphs to both `LC12` and `ITEM` |
| 9 | Larger tile sets from step 17 are not checked against video memory | pending | A screen may show garbage if too many tiles are added | Few new tiles; emulator test |

## Data and formats

- **`.NAM` references** (proven by data, step 13):
  - 33 tables reach 5,727 of 5,855 strings.
  - Other references may exist in code (hypothesis). That is why a longer string is appended and its old slot is
    kept: a missed reference still shows the original text instead of garbage.
  - *Pending:* check item, enemy and message names in game.
- **Fixed-width pools** (`SYSWORD_SUBABILITYNAME`):
  - its strings have equal length, so a reference would be index × width (computed);
  - written in place only.
- **`NPCT` +28** (proven): a `NAME` offset in 4,718 of 4,723 records. The other 5 (one debug map) hold the value 1
  and are left untouched.
- **Script lookup keys** (proven by data):
  - NPC and town names are found by the CRC32 of the Japanese name in Shift-JIS;
  - those literals are refused by step 14.
- **Script labels of dialogue IDs:**
  - 1,093 found as text (proven);
  - 7,838 rebuilt by numeric variation. These are hints with a known chance of CRC32 coincidence (about 614
    expected), never keys ([TRANSLATOR_TOOLS.md](TRANSLATOR_TOOLS.md)).
- **Speakers of dialogue lines:** inferred from label prefixes for 9,377 of 19,973 pages (hypothesis per line).

## Rebuild

- **Download Play child** (proven): `child.srl` ends with a 0x88-byte RSA signature (`ac` magic).
  - A real DS checks it before running a Download Play program, and it cannot be recomputed.
  - A translated child will likely run in emulators only (hypothesis).
  - Leaving the child untranslated avoids the problem.
- **ARM9 recompression** (proven by test): the image must still compress into its original size.
  - In-place edits and relocation inside runs keep it compressible enough.
  - An error is raised otherwise.
- **Result is a trimmed ROM** when files grow: the padding after the used area is dropped. Emulators and flash carts
  accept this (hypothesis, common practice).
- **Patches** (proven by test): `.bps` and `.xdelta` are applied to the original during the build and must give the
  new ROM.
  - The synthetic tests also decode both with a second, separately written decoder.
  - The Linux CI job is set up to apply the VCDIFF test patches with the xdelta3 program. Its result is known only
    after the first CI run on GitHub (pending).
- **Secure-area checksum** (header `0x6C`): untouched. The ARM9 is rebuilt without changing its first 0x4000
  bytes, and changing those bytes is refused.
