# Quick start

You need: **Python 3.11 or newer** (standard library only; Pillow only for the optional contact sheets) and
**your own dump** of the Japanese cartridge. Check it against [docs/SOURCES.md](docs/SOURCES.md).

All commands run from the repository folder. Outputs go to `extraido/` (game files) and `saida/` (texts,
reports). Both are ignored by git: never commit them.

## 1. Get the text (about 10 minutes)

```powershell
python -X utf8 -B tools/00_extrair_rom.py "D:\dumps\mm2r.nds"
python -X utf8 -B tools/01_inventario.py
python -X utf8 -B tools/11_rotulos_crc.py
python -X utf8 -B tools/02_exportar.py
python -X utf8 -B tools/03_gerar_pot.py
python -X utf8 -B tools/13_referencias_nam.py
```

Check: `02` ends with `arquivos FALTANDO por extensão: {}` and its record count matches
[data/mapa_de_textos.tsv](data/mapa_de_textos.tsv) (the `sha1_texto` column lets you compare line by line).
Optional proof of coverage by byte ranges: `python -X utf8 -B tools/12_auditoria_cobertura.py` (exit code 0).

## 2. Translate

Copy `saida/locale/ja_JP/` somewhere, translate the `.pot` files into `.po` with any gettext editor. Read
[docs/TRANSLATION_GUIDE.md](docs/TRANSLATION_GUIDE.md) first (control codes, what not to translate, window sizes).

While you work:

```powershell
python -X utf8 -B tools/mm2r.py progress D:\my_translation          # done / pending / fuzzy per category
python -X utf8 -B tools/mm2r.py jsonl D:\my_translation --out=D:\ctx.jsonl   # every entry with its context
```

Images with text (menus, battle commands, town maps, intro): export, edit and rebuild them with
`tools/17_graficos.py` ([docs/GRAPHICS.md](docs/GRAPHICS.md)).

## 3. Build

```powershell
python -X utf8 -B tools/14_validar_traducao.py D:\my_translation --rom="D:\dumps\mm2r.nds"
python -X utf8 -B tools/15_montar_rom.py D:\my_translation --rom="D:\dumps\mm2r.nds" --out=D:\build\mm2r_xx.nds --bps
```

Fix every error that `14` lists in `saida/validacao/problemas.tsv`, then build. Accented letters need new
font glyphs: see [docs/REINSERTION.md](docs/REINSERTION.md) §5. Add `--glyphs=<file>` for new glyphs and
`--files=<folder>` for images rebuilt by step 17, to both `14` and `15`. Every output of `15` must be a new file.

## 4. Test

Play the result in an emulator. Then look for Japanese left behind:

```powershell
python -X utf8 -B tools/00_extrair_rom.py D:\build\mm2r_xx.nds D:\build\extraido
python -X utf8 -B tools/02_exportar.py rom=D:\build\extraido\rom pak=D:\build\extraido\pak child=D:\build\extraido\child --saida textos_xx
python -X utf8 -B tools/06_residuos.py textos_xx
```

Tool self-tests: [docs/TESTING.md](docs/TESTING.md).
