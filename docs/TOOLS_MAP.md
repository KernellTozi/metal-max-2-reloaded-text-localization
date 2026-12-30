# Tools map: what each tool needs, makes and depends on

This repository is a technical reference first and an **optional** toolkit second. You can use one tool, one Python
module, or only the documentation. Nothing here requires our pipeline, our file layout, a given language or a given
translation tool.

- **Standalone**: works on files you give it. No earlier step needed.
- **Needs the extraction**: reads the folders made by step 00 (`extraido/`, set in `tools/projeto.py`).
- **Needs step N**: reads what step N wrote under `saida/`.

Reliability words, as defined in [KNOWN_ISSUES.md](KNOWN_ISSUES.md#how-claims-are-classified):

| Word | Meaning here |
|---|---|
| **validated** | technically validated: synthetic tests in CI, plus the round trip on the real ROM (step 16) |
| **reviewed** | the output was checked by people (by format, or by sampling) |
| **experimental** | works in its tests, but its effect in game depends on facts not yet confirmed |
| **maintainer** | needs private files of the maintainers; kept for transparency |

A complete translation made with these tools was built and played; what was seen is in [IN_GAME_LIMITS.md](IN_GAME_LIMITS.md).

## Numbered steps

| Step | Purpose | Inputs | Outputs | Depends on | Main modules | Reliability | Known limits |
|---|---|---|---|---|---|---|---|
| `00_extrair_rom.py` | Unpack the ROM: NitroFS, ARM9/overlays (BLZ), every `.pak` (nested), Download Play child | your `.nds` | `extraido/rom`, `pak`, `child`, `manifesto.json` (hashes of everything) | standalone | `mm2rdoc/nds.py`, `textdoc/compressao.py` | validated | refuses a folder that already holds an extraction (no mixing) |
| `01_inventario.py` | List every file; raw scan for Japanese | extraction | `saida/inventario/` | extraction | `textdoc/varredura.py`, `alfabetos.py` | validated | the raw scan finds noise in binary files (reviewed) |
| `11_rotulos_crc.py` | Recover the script label behind each dialogue ID (CRC32) | extraction | `saida/rotulos_crc.json` | extraction | — | validated (1,093 found as text) · hypothesis (7,838 inferred) | inferred labels are hints, never keys |
| `02_exportar.py` | Export every text with stable keys; coverage per file | extraction (+ 11 for labels) | `saida/textos_origem/todos.tsv`, per-category TSVs, `cobertura.tsv`, `resumo.json` | extraction | `tools/leitores.py`, `textdoc/registros.py`, `cobertura.py` | validated | coverage is proven per file within the limits in [KNOWN_ISSUES.md](KNOWN_ISSUES.md#coverage-of-the-text) |
| `03_gerar_pot.py` | One `.pot` per game file | step 02 | `saida/locale/ja_JP/**/*.pot` | 02 | `textdoc/pot.py` | validated | — |
| `04_codigos_e_medidas.py` | Control-code census, lines and characters per page | step 02 | `codigos_controle.tsv`, `medidas.json` | 02 | `textdoc/codigos.py` | validated | measures the original text, not the real windows |
| `05_verificacao_profunda.py` | Embedded compressed blocks, other encodings, how the code reaches each executable string (every kind), and pointed text that is not in the export | extraction, step 02 | `saida/verificacao/` | 02 | `kit/exerefs.py`, `textdoc/varredura.py` | validated (search) · hypothesis (base + offset access) | "no reference found" does not prove a string is unused |
| `12_auditoria_cobertura.py` | Coverage by byte ranges; every record read back at its offset | extraction, step 02 | audit files in `saida/textos_origem/` | 02 | `textdoc/varredura.py` | validated | 241 binary files reviewed by format, not byte by byte |
| `13_referencias_nam.py` | Tables that point into the `.NAM` string pools | extraction, step 02 | `saida/referencias_nam/nam_references.json` | 02 | `textdoc/compressao.py` | validated (data) | 128 strings have no known table; references in code may exist |
| `14_validar_traducao.py` | Check a translation; with `--rom`, rebuild everything in memory | `.po`/`.tsv`, optional `--rom`, `--glyphs`, `--files` | `saida/validacao/problemas.tsv`, `resumo.json` (`level`, `not_checked`) | 02, 13 (and 00) | `kit/translation.py`, `codes.py`, `widths.py`, `nftr.py`, `rombuild.py`, `exepack.py` | validated | widths are checked against the widest original line, not each window |
| `15_montar_rom.py` | Build the ROM and `.bps`/`.xdelta`; all-or-nothing delivery | same as 14 + `--out` | new `.nds`, patches, `.report.json` | 14 | `kit/rombuild.py`, `patch.py`, `lz.py` | validated · experimental for relocated executable strings | trimmed ROM when files grow; Download Play child signature (see KNOWN_ISSUES) |
| `16_ida_e_volta.py` | Self-test of the toolkit on your ROM | `--rom` | `saida/ida_e_volta/resultado.json` | 02, 13 | all of `kit/` | validated | proves the toolkit, not a translation |
| `17_graficos.py` | Images to PNG and back (`.TEX`, `NCGR`, `NSCR`, `NCLR`) | extraction, PNG files | PNG + JSON per image; rebuilt files + `files_manifest.json` | extraction | `kit/gfx.py`, `png.py` | validated (round trip) · pending (video memory of larger tile sets) | edited pixels must use the palette |
| `18_traducao.py` | Progress, repeated texts, glossary, JSON lines with context, grouping | `.po`/`.tsv` | TSV/JSONL (private: contains game text) | 02 | `kit/translation.py`, `widths.py` | validated · hypothesis (inferred speakers) | — |
| `06_residuos.py` | Japanese left in a translated build | a translated build exported by step 02 | `residuos.tsv` | 00 + 02 on the build | `textdoc/residuos.py` | validated | executable strings: cross with step 05 |
| `07_volumes.py` | Text volume per category, SVG charts | step 02 (and a translation export) | `saida/volumes.json`, SVG | 02 | `textdoc/volumes.py`, `graficos.py` | validated | — |
| `09_folhas_de_contato.py` | Contact sheets of every image | extraction | PNG sheets | extraction; **Pillow** | `mm2rdoc/imagens.py` | reviewed | — |
| `10_classificar_imagens.py` | Images-with-text table from the visual review | private review file | `texturas_com_texto.tsv` | 09 | — | maintainer | — |
| `08_montar_publico.py` | Build and audit this public folder | private working folder | `repositorio/` | all | — | maintainer | exits 1 on any game text, local path or forbidden file |
| `mm2r.py` | One entry point: `mm2r.py <command>` runs the step of that name | as the step | as the step | as the step | — | validated | `pipeline` runs labels → export → pot → audit → refs; it does **not** extract (run `extract` first) |

## Order when you use the whole chain

```
00 extract ─► 11 labels ─► 02 export ─┬─► 03 .pot ─► (your translation, any tool) ─► 14 validate ─► 15 build
                                      ├─► 13 .NAM references ───────────────────────────┘
                                      ├─► 04 / 05 / 12 (measures and proofs)
                                      └─► 18 translator helpers
17 graphics (export / import) ─────────────────────────────────────────────────────────► 15 --files
```

You can stop anywhere. If you already have your own text manager, the useful points of contact are: the keys and
offsets of `data/mapa_de_textos.tsv`, the TSV import of step 14 (any table with `origin`, `file`, `key`,
`translation`), and the modules in [MODULES.md](MODULES.md).

## Python requirements

Python 3.11 or newer, standard library only. Pillow only for step 09. No third-party program is run (the CI also
applies the VCDIFF test patches with `xdelta3`, as an outside check).
