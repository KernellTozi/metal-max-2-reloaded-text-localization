# Sources and provenance

The documentation was taken **only from the original Japanese cartridge**, opened read-only. No game file was modified, and no other version, patch or translation was used.

Check your copy against these hashes before comparing results: with another version or a modified dump, IDs and addresses change.

| Source | Identification |
|---|---|
| Japanese cartridge dump (`.nds`, 64 MiB) | title `METALMAX2R`, game code `TMXJ`, maker `QC`. sha256 `72bc78befd3005901fce222ab10d30171ef0757ed87f05509a16b78823f1c528`, md5 `c34945237a362c7ebc03c37c48df00f2` |
| Download Play child inside it (`child.srl`, 413,836 bytes) | title `MM2R_CHILD`, sha256 `676691c7f580041ac8e98b62b2c786a17c27a520849727b9608b10b66f264d14` |

Inner hashes, to check that your extraction matches:

| Part | sha256 |
|---|---|
| ARM9 (compressed, 909,608 bytes; 1,172,952 decompressed) | `9703fa37f394fa0ef424ccffe2d84f153192a8432dbb88d781bcb4ffbf5e31d1` |
| ARM7 (145,160 bytes) | `fafd6aa620d38c8391d841f3e892dc849d9ed60fcf4e2a36ab7582a050daa26e` |
| Banner | `7b9db41a475b4237eab29936452c9b27bf230a02e63474ec8c270d64272f7078` |

Every file, overlay and package member has its own SHA-1 in [`data/inventario_arquivos.tsv`](../data/inventario_arquivos.tsv).

## What was read

| Part | Contents | Read |
|---|---|---|
| NitroFS | 916 entries: 899 `pack_data.pak` packages, 9 overlays, 7 loose files and `child.srl` | all |
| Package members | 16,640 files (models, textures, 2D graphics, scripts, data tables, text) | all |
| Executables | ARM9, ARM7, 9 ARM9 overlays | all (ARM7 has no text) |
| `child.srl` | header, banner, ARM9, ARM7, 1 file | all |
| Sound | `MM2R_Sound.sdat` | listed; sequenced audio, no text |

In total, 16,665 files were read. Origins in the data files:

- `rom` = loose NitroFS files and the executables;
- `pak` = package members;
- `child` = the Download Play program.

## Tools and versions

- Python 3.13, standard library only (Pillow only for the optional contact sheets). No third-party program was run.
- The ROM, package, BLZ and `NCPS` readers are in [`tools/mm2rdoc/nds.py`](../tools/mm2rdoc/nds.py) and [`tools/textdoc/compressao.py`](../tools/textdoc/compressao.py). They were written for this work.
- `tools/textdoc/` is a generic text-documentation core (scan, records, gettext, leftovers, charts). It is shared with similar projects for other games.
