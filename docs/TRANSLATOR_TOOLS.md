# Tools for translators and AI-assisted translation

Everything here reads your `.po` / `.tsv` files and the export of step 02. Nothing writes the ROM. The outputs
contain game text: keep them private.

## One entry point

`tools/mm2r.py` runs every step by name. The numbered scripts still work on their own, with the same arguments.

```powershell
python -X utf8 -B tools/mm2r.py help                       # list of commands
python -X utf8 -B tools/mm2r.py extract "D:\dumps\mm2r.nds"
python -X utf8 -B tools/mm2r.py pipeline                   # labels -> export -> pot -> audit -> refs (after extract)
python -X utf8 -B tools/mm2r.py validate D:\my_translation --rom="D:\dumps\mm2r.nds"
python -X utf8 -B tools/mm2r.py build D:\my_translation --rom="D:\dumps\mm2r.nds" --out=D:\build\mm2r_xx.nds --bps
```

## Step 18 commands

| Command | Output (in `saida/traducao/` unless `--out=`) | What for |
|---|---|---|
| `progress <folder>` | `progresso.tsv` | per category: total, done, fuzzy, pending, identical to the original |
| `repeats <folder>` | `repeticoes.tsv` | the same original translated in different ways, and untranslated copies of a translated text |
| `glossary-export [<folder>] --out=g.tsv` | glossary template | short names from the name tables (items, enemies, NPCs, towns, classes, skills, vehicles, colours, WANTED), with your current translation |
| `glossary-check <folder> --glossary=g.tsv` | `glossario_inconsistencias.tsv` | entries whose original has a glossary term but whose translation lacks its target; exit code 1 if any |
| `jsonl [<folder>] --out=x.jsonl [--category=dialogos]` | one JSON object per entry | context for people or AI tools |
| `group [<folder>] --by=map\|speaker\|event --out=<dir>` | one TSV per group | dialogue grouped for review |

Batch validation of a whole folder is step 14 (`mm2r.py validate`), which checks every file of the folder at once.

## Context given to each entry (`jsonl`, `group`)

| Field | Source | Status |
|---|---|---|
| `id`, `origem`, `arquivo`, `chave` | the export | exact |
| `category`, `original`, `translation`, `fuzzy` | export and your `.po` | exact |
| `map` | folder of the `.MSG` (`npc/T01/…` → `T01`) | exact |
| `page`, `group`, `previous_key`, `next_key` | the `.MSG` structure | exact |
| `codes` | control codes and substitutions present | exact |
| `font`, `max_line_px` | the font that draws the text and the widest original line of its group, in pixels | see [REINSERTION.md](REINSERTION.md) §2 |
| `label` | the script label of a dialogue ID | see `label_source` |
| `label_source` | how the label was found | see below |
| `speaker_npc`, `speaker_name`, `speaker_source` | the NPC of the same `.MSG` whose label starts the line's label, and that NPC's shop/window name | **inferred** |
| `event` | the label without its last `_` part | inferred |

### Script labels: recovered or inferred

A dialogue ID is the CRC32 of an ASCII script label. Step 11 finds labels in two ways, and step 02 records which in
`info.rotulo_origem`:

| `label_source` | Meaning | Count (Japanese ROM) |
|---|---|---:|
| `direto` | the label text exists in the scripts or the executables | 1,093 |
| `inferido_mesmo_mapa` | built by numeric variation of known labels; its map prefix matches the file's folder | 7,128 |
| `inferido_sem_confirmacao` | built by variation; nothing else confirms it | 710 |

Step 11 tried 211 million variations against 12,478 IDs. About 614 chance CRC32 matches are expected among the
inferred labels, probably mostly in the unconfirmed group. Treat every inferred label as a **hint**: it is never
used as a key.

### Speakers

The `NPCT` table of a `.MSG` lists its NPCs (label and shop/window name). It does not say which line each NPC
speaks. A line is linked to an NPC when the line's label starts with the NPC's label (`C01_ETN_N2_MSG10` → NPC
`C01_ETN_N2`). Result: 9,377 of 19,973 dialogue pages have an inferred speaker. Lines without a label or without a
matching NPC are left empty, not guessed.
