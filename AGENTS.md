# Notes for automated assistants (and new maintainers)

- Read [README.md](README.md), [QUICKSTART.md](QUICKSTART.md) and [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) first.
- The repository holds **no game data**. Everything game-specific is regenerated from the user's own ROM into
  `extraido/` and `saida/`, which must never be committed (see `.gitignore`).
- Never write to the input ROM. `tools/15_montar_rom.py` refuses to overwrite files; keep it that way.
- Status vocabulary used everywhere: **confirmed** (seen in all files / proven by a test), **hypothesis**,
  **pending** (needs an in-game check). Do not upgrade a status without the evidence.
- Do not claim a translation works without a test in an emulator or on hardware by a person.
- After changing a reader (`tools/leitores.py`) or a writer (`tools/kit/`): run the synthetic tests
  (`tools/testes/`) and the round trip (`tools/16_ida_e_volta.py`), then step 12 (coverage by byte ranges).
- `tools/projeto.py` holds the game-specific settings, including hand-reviewed lists (noise spans, accepted
  strings). Add to them only after looking at the bytes, and say why in a comment.
- `tools/08_montar_publico.py` and `tools/10_classificar_imagens.py` are maintainer tools: they need local
  outputs that are not in the repository.
