"""Step 14: check a translation BEFORE building anything.

Usage:
    python -X utf8 -B tools/14_validar_traducao.py <translation folder or file> [--allow-suspicious] [--no-fonts]

Input: the .po files made from the .pot of step 03 (any folder layout), or TSV files with the columns
origem, arquivo, chave, traducao. Needs the outputs of steps 02 (saida/textos_origem/todos.tsv) and 13.

Checks (errors stop the build; warnings are for review):
- every entry points to an existing file/key; the msgid still matches the extraction;
- the control codes are the same (any order); the number of {END TEXTBOX} is the same;
- every character exists in at least one game font (or will be added: tools/15 --glyphs);
- script literals (.NUT) are Shift-JIS and are not lookup keys; executable strings fit their slot;
  strings flagged as suspicious are refused unless --allow-suspicious;
- then a full DRY RUN of the build in memory: every file is rebuilt and read back. Nothing is written.
Exit code 0 = no error, 1 = errors (listed in saida/validacao/problemas.tsv).
"""
import json
import sys
from pathlib import Path

from comum import P, SAIDA, fontes
from kit import nftr, translation as T
from kit.rombuild import Build
from textdoc import registros as R


def game_fonts(fs):
    out = {}
    for base in (fs['rom'], fs['pak']):
        for f in Path(base).rglob('*.NFTR'):
            try:
                out[f.name] = nftr.reachable(f.read_bytes())
            except ValueError:
                pass
    return out


def run(args, write=None):
    allow = '--allow-suspicious' in args
    no_fonts = '--no-fonts' in args
    glyph_file = next((a.split('=', 1)[1] for a in args if a.startswith('--glyphs=')), None)
    rom_arg = next((a.split('=', 1)[1] for a in args if a.startswith('--rom=')), None)
    paths = [a for a in args if not a.startswith('--')]
    if not paths:
        sys.exit(__doc__)
    fs = fontes()
    entries = T.read_folder(Path(paths[0]))
    records = T.load_records(SAIDA / 'textos_origem/todos.tsv')
    fonts = None if no_fonts else game_fonts(fs)
    if fonts is not None and glyph_file:
        extra = {ord(c) for spec in json.loads(Path(glyph_file).read_text(encoding='utf-8')).values() for c in spec}
        fonts['(added glyphs)'] = extra
    probs = T.check(entries, records, P.REGEX_CODIGOS, fonts, allow_suspicious=allow)
    errors = [p for p in probs if p[0] == 'error']
    report = None
    if not errors:
        rom = Path(rom_arg) if rom_arg else Path(getattr(P, 'ROM_ORIGINAL', ''))
        if not rom.is_file():
            probs.append(('warning', '-', '-', 'dry run skipped: give the original ROM with --rom=<file.nds>'))
        else:
            b = Build(rom.read_bytes())
            refs = json.loads((SAIDA / 'referencias_nam/nam_references.json').read_text(encoding='utf-8'))
            try:
                report = T.plan(b, entries, records, refs, allow_suspicious=allow)
                if write is not None:
                    write(b, report)
                else:
                    b.result()
            except ValueError as e:
                probs.append(('error', '-', '-', f'dry run failed: {e}'))
    out = SAIDA / 'validacao'
    out.mkdir(parents=True, exist_ok=True)
    R.gravar(out / 'problemas.tsv', [dict(nivel=a, arquivo=b, chave=c, mensagem=d) for a, b, c, d in probs],
             campos=['nivel', 'arquivo', 'chave', 'mensagem'])
    n_err = sum(p[0] == 'error' for p in probs)
    print(json.dumps(dict(entries=len(entries), errors=n_err, warnings=len(probs) - n_err,
                          files=len(report) if report else None)))
    for p in probs[:30]:
        print('  ', *p)
    return n_err, report


if __name__ == '__main__':
    n, _ = run(sys.argv[1:])
    sys.exit(1 if n else 0)
