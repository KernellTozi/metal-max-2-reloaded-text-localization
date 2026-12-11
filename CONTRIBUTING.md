# Contributing

Thanks for helping. Three rules protect the project:

1. **No game content.** Never commit the ROM, extracted files, game text (Japanese or translated), `.po`/`.pot`
   files with game text, images from the game, patches or built ROMs. `.gitignore` blocks the usual names;
   check `git status` anyway.
2. **Evidence over guesses.** When you document a format or a limit, say how you know it: seen in all files,
   proven by a test, or a hypothesis. Mark hypotheses as such ([KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) shows the
   style). Never write "tested" for something that was only implemented.
3. **Keep the original intact.** Tools read the ROM and write new files elsewhere; never overwrite inputs.

Before a pull request:

```powershell
python -X utf8 -B -m unittest discover -s tools/testes
```

The same tests run on GitHub Actions (Windows and Linux) for every push and pull request.

and, if you changed a reader or a writer, the round trip on your own ROM (`tools/16_ida_e_volta.py`).
New readers or writers need a synthetic test in `tools/testes/` built without game data.

Code: Python 3.11+, standard library only (Pillow only for images). Tool and data names are in Portuguese for
historical reasons ([DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md)); new code and all docs are in English.
