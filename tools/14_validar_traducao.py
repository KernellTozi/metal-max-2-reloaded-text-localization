"""Step 14: check a translation BEFORE building anything.

Usage:
    python -X utf8 -B tools/14_validar_traducao.py <translation folder or file> --rom=<original.nds>
           [--glyphs=<glyphs.json>] [--files=<folder from 17_graficos.py import>] [--allow-suspicious] [--allow-changed-msgid] [--allow-other-source] [--allow-exe-repack] [--no-fonts] [--no-widths]

Input: the .po files made from the .pot of step 03 (any folder layout), or TSV files with the columns
origem, arquivo, chave, traducao (optional original). Needs the outputs of steps 02 and 13.

Checks (errors stop the build; warnings are for review):
- provenance: the ROM given, the extraction (step 00), the export (02), the reference map (13) and the .po
  headers must all come from the same ROM (SHA-256). --allow-other-source turns a mismatch into a warning;
- every entry points to an existing file/key; the original text (msgid) still matches the extraction
  (an error unless --allow-changed-msgid);
- control codes: same structure (kit/codes.py: window and pause sequence, choices and their option count,
  conditions, substitutions, printf order);
- fonts: every character must be drawable by the font(s) that show that text (projeto.FONTES_DO_TEXTO), after
  adding the glyphs of --glyphs: those glyphs are really added to the fonts here, not just assumed;
- line widths in pixels where the window is known (projeto.LARGURAS);
- script literals (.NUT) are Shift-JIS and are not lookup keys; executable strings fit their slot;
  strings flagged as suspicious are refused unless --allow-suspicious; a longer executable string needs
  --allow-exe-repack (kit/exepack.py: its run of strings is laid out again and the pointers are moved, only where
  every string of the run has only direct pointers);
- --files: whole files rebuilt by step 17 (graphics) replace the originals; each must match the original it was
  made from (SHA-256 in files_manifest.json) and must not also be changed by the translation;
- then a full DRY RUN of the build in memory: every file is rebuilt and read back. Nothing is written.
Exit code 0 = no error, 1 = errors. Report: saida/validacao/problemas.tsv and resumo.json (always rewritten).
"""
import hashlib
import json
import sys
from pathlib import Path

from comum import P, SAIDA, fontes, manifesto, proveniencia, gravar_json, limpar_relatorios
from kit import nftr, translation as T, widths as W
from kit.rombuild import Build
from textdoc import registros as R

FONT_FILES = ('rom/LC12.NFTR', 'rom/debug_LC_10.NFTR', 'pak/pack_data.pak/004_ITEM.NFTR',
              'pak/pack_data.pak/015_WTD16.NFTR')


def font_key(name):
    """Build path of a font given its file name (as used in glyph files: 'LC12.NFTR', '004_ITEM.NFTR'...)."""
    for k in getattr(P, 'ARQUIVOS_DE_FONTE', FONT_FILES):
        if k.rsplit('/', 1)[-1] in (name, name.split('_', 1)[-1]) or k.rsplit('/', 1)[-1].split('_', 1)[-1] == name:
            return k
    raise ValueError(f'unknown font {name!r}: use one of {[k.rsplit("/", 1)[-1] for k in FONT_FILES]}')


def load_fonts(fs, build, glyph_spec, probs):
    """{font file name: bytes} with the requested glyphs ADDED (a real rebuild of each font), and previews."""
    out, previews = {}, []
    for k in getattr(P, 'ARQUIVOS_DE_FONTE', FONT_FILES):
        origem, rel = k.split('/', 1)
        if build is not None:
            out[k.rsplit('/', 1)[-1]] = build.get(k)
        elif (Path(fs[origem]) / rel).is_file():
            out[k.rsplit('/', 1)[-1]] = (Path(fs[origem]) / rel).read_bytes()
    for name, spec in (glyph_spec or {}).items():
        try:
            k = font_key(name)
            fname = k.rsplit('/', 1)[-1]
            spec2 = {c: dict(g, rows=nftr.parse_rows(g['rows']) if g['rows'] and isinstance(g['rows'][0], str) else g['rows'])
                     for c, g in spec.items()}
            out[fname] = nftr.add_glyphs(out[fname], spec2)
            missing = [c for c in spec if nftr.lookup(out[fname], ord(c)) is None]
            if missing:
                probs.append(('error', k, '-', f'glyphs not reachable after insertion: {"".join(missing)}'))
            if build is not None:
                build.put(k, out[fname])
            previews += [(fname, c, g['rows']) for c, g in spec2.items()]
        except (ValueError, KeyError) as e:
            probs.append(('error', name, '-', f'glyph file: {e}'))
    return out, previews


def check_sources(fs, rom_bytes, sources, allow_other, probs):
    """Every input must come from the same ROM. Returns the ROM SHA-256 that everything refers to."""
    lvl = 'warning' if allow_other else 'error'
    man = manifesto(fs)
    ref = man.get('rom_sha256')
    if not ref:
        probs.append((lvl, '-', '-', 'no extraction manifest (manifesto.json of step 00) next to the extracted folders'))
    if rom_bytes is not None:
        got = hashlib.sha256(rom_bytes).hexdigest()
        if ref and got != ref:
            probs.append((lvl, '-', '-', f'--rom is not the ROM that was extracted ({got[:12]}… vs {ref[:12]}…)'))
    for name, path in (('export (step 02)', SAIDA / 'textos_origem/resumo.json'),
                       ('reference map (step 13)', SAIDA / 'referencias_nam/nam_references.json')):
        if not path.is_file():
            probs.append(('error', '-', '-', f'{name} missing: run it first'))
            continue
        d = json.loads(path.read_text(encoding='utf-8'))
        src = (d.get('_provenance') or d.get('_meta') or {}).get('source', {}).get('rom_sha256')
        if src is None:
            probs.append((lvl, '-', '-', f'{name} has no source id: run it again with this version of the tools'))
        elif ref and src != ref:
            probs.append((lvl, '-', '-', f'{name} was made from another ROM ({src[:12]}…): run it again'))
    for f, src in sources.items():
        if src is None:
            if f.endswith('.po'):
                probs.append(('warning', f, '-', 'no X-Source-SHA256 in the header (.pot from an older version)'))
        elif ref and src != ref:
            probs.append((lvl, f, '-', f'.po made from another ROM ({src[:12]}…)'))
    return ref


def load_files(folder, fs, build, entries, probs):
    """Whole files rebuilt by other tools (17_graficos.py import): <folder>/files_manifest.json names each file by
    its extraction key with the SHA-256 of the original it replaces. Returns the number of files."""
    folder = Path(folder)
    man = folder / 'files_manifest.json'
    if not man.is_file():
        probs.append(('error', str(folder), '-', 'no files_manifest.json: make the folder with 17_graficos.py import'))
        return 0
    files = json.loads(man.read_text(encoding='utf-8'))['files']
    translated = {f'{o}/{a}' for o, a, *_ in entries}
    n = 0
    for key, m in files.items():
        origem, rel = key.split('/', 1)
        orig = Path(fs.get(origem, '-')) / rel
        new = folder / key
        if not orig.is_file() or not new.is_file():
            probs.append(('error', key, '-', 'file not found (in the extraction or in --files)'))
            continue
        if hashlib.sha256(orig.read_bytes()).hexdigest() != m['original_sha256']:
            probs.append(('error', key, '-', '--files was made from another version of this file (other ROM?)'))
            continue
        data = new.read_bytes()
        if hashlib.sha256(data).hexdigest() != m['new_sha256']:
            probs.append(('error', key, '-', 'file changed after it was rebuilt (hash differs from files_manifest.json)'))
            continue
        if key in translated:
            probs.append(('error', key, '-', 'this file is also changed by the translation: do one or the other'))
            continue
        if build is not None:
            try:
                build.get(key)
            except KeyError:
                probs.append(('error', key, '-', 'not a file of the ROM'))
                continue
            build.put(key, data)
        n += 1
    return n


def run(args, write=None):
    opt = {a.split('=', 1)[0]: (a.split('=', 1)[1] if '=' in a else True) for a in args if a.startswith('--')}
    paths = [a for a in args if not a.startswith('--')]
    if not paths:
        sys.exit(__doc__)
    allow = '--allow-suspicious' in opt
    fs = fontes()
    probs = []
    entries, sources = T.read_translations(Path(paths[0]))
    records = T.load_records(SAIDA / 'textos_origem/todos.tsv')
    rom = Path(opt['--rom']) if '--rom' in opt else Path(getattr(P, 'ROM_ORIGINAL', '') or '-')
    rom_bytes = rom.read_bytes() if rom.is_file() else None
    if rom_bytes is None:
        probs.append(('warning', '-', '-', 'dry run skipped: give the original ROM with --rom=<file.nds>'))
    source = check_sources(fs, rom_bytes, sources, '--allow-other-source' in opt, probs)
    build = Build(rom_bytes) if rom_bytes is not None else None
    n_files = load_files(opt['--files'], fs, build, entries, probs) if '--files' in opt else 0
    glyphs = json.loads(Path(opt['--glyphs']).read_text(encoding='utf-8')) if '--glyphs' in opt else {}
    font_bytes, previews = load_fonts(fs, build, glyphs, probs)
    fonts = None if '--no-fonts' in opt else {n: nftr.reachable(b) for n, b in font_bytes.items()}
    measure = (W.Checker(font_bytes, P.LARGURAS, records, getattr(P, 'LARGURA_SUBSTITUICAO', 6))
               if fonts and getattr(P, 'LARGURAS', None) and '--no-widths' not in opt else None)
    probs += T.check(entries, records, None, fonts, allow_suspicious=allow,
                     font_rules=getattr(P, 'FONTES_DO_TEXTO', None),
                     allow_changed_msgid='--allow-changed-msgid' in opt,
                     widths=measure.check if measure else None,
                     allow_exe_repack='--allow-exe-repack' in opt)
    errors = [p for p in probs if p[0] == 'error']
    report = None
    if not errors and build is not None:
        refs, _ = T.load_nam_refs(SAIDA / 'referencias_nam/nam_references.json')
        try:
            report = T.plan(build, entries, records, refs, allow_suspicious=allow, exe_cfg=P.EXECUTAVEIS,
                            allow_exe_repack='--allow-exe-repack' in opt)
            if write is not None:
                write(build, report, dict(source=source, previews=previews, sources=sources, rom=rom_bytes))
            else:
                build.result()
        except ValueError as e:
            probs.append(('error', '-', '-', f'dry run failed: {e}'))
    out = SAIDA / 'validacao'
    limpar_relatorios(out)
    R.gravar(out / 'problemas.tsv', [dict(nivel=a, arquivo=b, chave=c, mensagem=d) for a, b, c, d in probs],
             campos=['nivel', 'arquivo', 'chave', 'mensagem'])
    n_err = sum(p[0] == 'error' for p in probs)
    summary = dict(entries=len(entries), whole_files=n_files, errors=n_err, warnings=len(probs) - n_err,
                   files=len(report) if report else None, translation_files=len(sources))
    gravar_json(out / 'resumo.json', summary, proveniencia(fs, rom_given=bool(rom_bytes)))
    print(json.dumps(summary))
    for p in probs[:30]:
        print('  ', *p)
    return n_err, report


if __name__ == '__main__':
    n, _ = run(sys.argv[1:])
    sys.exit(1 if n else 0)
