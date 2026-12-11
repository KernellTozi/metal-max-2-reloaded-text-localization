# Notes for automated assistants (and new maintainers)

- Read [README.md](README.md), [QUICKSTART.md](QUICKSTART.md) and [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) first.
- The repository holds **no game data**. Everything game-specific is regenerated from the user's own ROM into
  `extraido/` and `saida/`, which must never be committed (see `.gitignore`).
- Never write to the input ROM. `tools/15_montar_rom.py` refuses to overwrite files; keep it that way.
- Status vocabulary: **proven**, **estimated**, **internal**, **potentially visible**, **gameplay-confirmed**,
  **hypothesis**, **pending** (defined in [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md)). Do not upgrade a status
  without the evidence. A missing pointer is not proof that a string is unused.
- Do not claim a translation works without a test in an emulator or on hardware by a person.
- After changing a reader (`tools/leitores.py`) or a writer (`tools/kit/`): run the synthetic tests
  (`python -X utf8 -B -m unittest discover -s tools/testes`) and the round trip (`tools/16_ida_e_volta.py`), then
  step 12 (coverage by byte ranges). New code needs a synthetic test that builds its own data.
- Every report starts with `_provenance` (tool, toolkit version, SHA-256 of the source ROM). Keep it that way:
  write reports with `comum.gravar_json`, and rewrite them even when they are empty.
- Outputs are never overwritten: step 15 and step 17 `import` refuse existing files and folders.
- `tools/mm2r.py` is the single entry point; keep the numbered scripts working on their own.
- `tools/projeto.py` holds the game-specific settings, including hand-reviewed lists (noise spans, accepted
  strings). Add to them only after looking at the bytes, and say why in a comment.
- `tools/08_montar_publico.py` and `tools/10_classificar_imagens.py` are maintainer tools: they need local
  outputs that are not in the repository.
