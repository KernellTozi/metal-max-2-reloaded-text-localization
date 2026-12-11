"""Step 18: tools for translators (people or AI) working on the .po / .tsv files. Nothing here writes the ROM.

Usage:
    python -X utf8 -B tools/18_traducao.py progress   <translation folder>          per category: done / pending / fuzzy
    python -X utf8 -B tools/18_traducao.py repeats    <translation folder>          same original, different translations
    python -X utf8 -B tools/18_traducao.py glossary-export [<translation folder>] --out=<glossary.tsv>
    python -X utf8 -B tools/18_traducao.py glossary-check  <translation folder> --glossary=<glossary.tsv>
    python -X utf8 -B tools/18_traducao.py jsonl      [<translation folder>] --out=<file.jsonl> [--category=dialogos]
    python -X utf8 -B tools/18_traducao.py group      [<translation folder>] --by=map|speaker|event --out=<folder>
Batch validation of a whole folder is step 14 (14_validar_traducao.py <folder>).

Context given to each entry (jsonl / group):
- map: the folder of the .MSG (npc/T01/… -> T01); page and group; neighbours (previous/next key);
- speaker (INFERRED): the NPC of the same .MSG (NPCT table) whose label starts the line's label
  (C01_ETN_N2_MSG10 -> NPC C01_ETN_N2) and that NPC's displayed name; empty when there is no label or no match;
- label: the script label of the dialogue key (TCRC = CRC32 of the label). label_source tells how it was found:
  'direto' = the label text exists in the scripts/executables; 'inferido_mesmo_mapa' = built by numeric variation and
  its map prefix matches the file; 'inferido_sem_confirmacao' = built by variation, not confirmed (may be a CRC32
  coincidence: ~600 are expected among the inferred ones). Labels are hints, never keys;
- limits: the font that draws it and the widest original line of its group in pixels (kit/widths.py).
Outputs contain game text: keep them private.
"""
import collections
import json
import struct
import sys
from pathlib import Path

from comum import P, SAIDA, fontes
from kit import codes as C, translation as T
from textdoc import registros as R

SKIP = ('varredura_candidatos', 'listas_internas')


def entries_all(folder):
    """{(file, key): (translation or '', flags)} of every .po/.tsv entry (untranslated ones too)."""
    out = {}
    if not folder:
        return out
    folder = Path(folder)
    files = sorted(folder.rglob('*.po')) + sorted(folder.rglob('*.tsv')) if folder.is_dir() else [folder]
    for f in files:
        if f.suffix == '.po':
            for o, a, k, i, t, fl in T.read_po_all(f):
                out[(f'{o}/{a}', k)] = (t, fl)
        else:
            for o, a, k, i, t in T.read_tsv(f):
                out[(f'{o}/{a}', k)] = (t, set())
    return out


def resolve(records, entries):
    out = {}
    for (f, k), v in entries.items():
        kk, _ = T.resolve_key(records, f, k)
        if kk:
            out[(f, kk)] = v
    return out


def cmd_progress(records, entries):
    st = collections.defaultdict(collections.Counter)
    for f, recs in records.items():
        for k, r in recs.items():
            cat = r['categoria']
            if cat in SKIP:
                continue
            t, fl = entries.get((f, k), ('', set()))
            st[cat]['total'] += 1
            if t and 'fuzzy' in fl:
                st[cat]['fuzzy'] += 1
            elif t and t == r['texto'] and r['texto'].strip():
                st[cat]['same_as_original'] += 1
            elif t:
                st[cat]['done'] += 1
            else:
                st[cat]['pending'] += 1
    rows = [dict(category=c, total=v['total'], done=v['done'], fuzzy=v['fuzzy'], same_as_original=v['same_as_original'],
                 pending=v['pending'], percent=round(100 * v['done'] / v['total'], 1) if v['total'] else 0)
            for c, v in sorted(st.items())]
    tot = collections.Counter()
    for r in rows:
        tot.update({k: r[k] for k in ('total', 'done', 'fuzzy', 'same_as_original', 'pending')})
    rows.append(dict(category='ALL', **tot, percent=round(100 * tot['done'] / tot['total'], 1) if tot['total'] else 0))
    return rows


def cmd_repeats(records, entries):
    by_orig = collections.defaultdict(list)
    for (f, k), (t, fl) in entries.items():
        r = records.get(f, {}).get(k)
        if r and t:
            by_orig[r['texto']].append((t, f, k))
    rows = []
    for orig, lst in by_orig.items():
        variants = collections.Counter(t for t, _, _ in lst)
        if len(variants) > 1:
            for t, n in variants.most_common():
                where = [f'{f.rsplit("/", 1)[-1]}:{k}' for tt, f, k in lst if tt == t][:5]
                rows.append(dict(original=orig, translation=t, times=n, examples=' '.join(where)))
    # untranslated copies of a translated text
    for f, recs in records.items():
        for k, r in recs.items():
            if r['categoria'] in SKIP or (f, k) in entries and entries[(f, k)][0]:
                continue
            if r['texto'] in by_orig:
                t = collections.Counter(x for x, _, _ in by_orig[r['texto']]).most_common(1)[0][0]
                rows.append(dict(original=r['texto'], translation=t, times=0,
                                 examples=f'NOT TRANSLATED HERE: {f.rsplit("/", 1)[-1]}:{k}'))
    return rows


GLOSSARY_FILES = ('028_ITEMLIST.NAM', '010_ENE_MONSTER.NAM', '035_NAME_NPC.ARR', '036_NAME_TOWN.ARR',
                  '075_WANTED_DATA.NAM', '066_SYSWORD_JOBNAME.NAM', '067_SYSWORD_KURUMA.NAM', '070_SYSWORD_TOKUSEI.NAM',
                  '072_SYSWORD_ZOKUSEI.NAM', '069_SYSWORD_SUBCLASSNAME.NAM', '068_SYSWORD_SUBABILITYNAME.NAM',
                  '060_SKILL_TABLE.NAM', '040_PAINT_COLORLIST.NAM', '024_HUNTER_DATA.NAM')


def cmd_glossary_export(records, entries):
    rows, seen = [], set()
    for f, recs in sorted(records.items()):
        if not f.endswith(GLOSSARY_FILES):
            continue
        for k, r in recs.items():
            src = r['texto'].strip()
            if not src or src in seen or len(src) > 20 or C.CONTROL.search(src):
                continue
            seen.add(src)
            rows.append(dict(source=src, target=entries.get((f, k), ('', set()))[0], kind=f.rsplit('/', 1)[-1],
                             origem=f.split('/', 1)[0], arquivo=f.split('/', 1)[1], chave=k))
    return rows


def read_glossary(path):
    import csv
    import io
    text = T._decode_table(Path(path).read_bytes())
    rows = list(csv.DictReader(io.StringIO(text, newline=''), delimiter='\t'))
    if not rows or 'source' not in rows[0] or 'target' not in rows[0]:
        raise ValueError(f'{path}: glossary needs the columns source and target')
    return [(r['source'], r['target']) for r in rows if r['source'] and r['target']]


def cmd_glossary_check(records, entries, glossary):
    rows = []
    terms = sorted(glossary, key=lambda x: -len(x[0]))
    for (f, k), (t, fl) in sorted(entries.items()):
        r = records.get(f, {}).get(k)
        if not r or not t:
            continue
        for src, dst in terms:
            if src in r['texto'] and dst.lower() not in t.lower():
                rows.append(dict(file=f, key=k, term=src, expected=dst, translation=t[:200]))
    return rows


def speakers(fs):
    """{file: [(npc label, displayed name)]} from the NPCT tables of the .MSG files. The table does not say which
    line an NPC speaks; context_rows links a line to the NPC whose label starts its own label (INFERRED)."""
    from comum import L
    from kit import lz
    out = {}
    for origem, pasta in fs.items():
        for p in Path(pasta).rglob('*.MSG'):
            d = p.read_bytes()
            try:
                if d[:4] == b'NCPS':
                    d = lz.unpack_ncps(d)
                s = L.msg_secoes(d)
            except Exception:  # noqa: BLE001
                continue
            if b'NPCT' not in s or b'NAME' not in s:
                continue
            names = L._pool16(s[b'NAME'])
            np_ = s[b'NPCT']
            lst = []
            for k in range(0, len(np_) - 31, 32):
                name_off = struct.unpack_from('<I', np_, k)[0]
                label = np_[k + 8:k + 24].split(b'\0', 1)[0].decode('ascii', 'replace')
                if label:
                    lst.append((label, names.get(name_off, '')))
            out[f'{origem}/{p.relative_to(pasta).as_posix()}'] = sorted(lst, key=lambda x: -len(x[0]))
    return out


def speaker_of(spk, f, label):
    for npc, name in spk.get(f, ()):
        if label == npc or label.startswith(npc + '_'):
            return npc, name
    return '', ''


def context_rows(records, entries, category=None, with_limits=True):
    fs = fontes()
    spk = speakers(fs)
    measure = None
    if with_limits and getattr(P, 'LARGURAS', None):
        from kit import widths as W
        fb = {}
        for k in P.ARQUIVOS_DE_FONTE:
            o, rel = k.split('/', 1)
            if (Path(fs[o]) / rel).is_file():
                fb[k.rsplit('/', 1)[-1]] = (Path(fs[o]) / rel).read_bytes()
        measure = W.Checker(fb, P.LARGURAS, records)
    for f, recs in sorted(records.items()):
        keys = list(recs)
        for n, (k, r) in enumerate(recs.items()):
            if r['categoria'] in SKIP or (category and r['categoria'] != category):
                continue
            info = r['info']
            parts = f.split('/')
            row = dict(id=f'{f}#{k}', origem=f.split('/', 1)[0], arquivo=f.split('/', 1)[1], chave=k,
                       category=r['categoria'], original=r['texto'],
                       translation=entries.get((f, k), ('', set()))[0],
                       fuzzy='fuzzy' in entries.get((f, k), ('', set()))[1])
            if r['categoria'] == 'dialogos':
                row['map'] = parts[-3] if len(parts) >= 3 and parts[-2] == 'pack_data.pak' else ''
                row['page'] = info.get('pagina')
                row['group'] = info.get('grupo')
                row['label'] = info.get('rotulo', '')
                row['speaker_npc'], row['speaker_name'] = speaker_of(spk, f, row['label']) if row['label'] else ('', '')
                row['speaker_source'] = 'inferred from the label prefix' if row['speaker_npc'] else ''
                row['label_source'] = info.get('rotulo_origem', '') if info.get('rotulo') else ''
                row['event'] = (row['label'].rsplit('_', 1)[0] if row['label'] else '')
            row['previous_key'] = keys[n - 1] if n else ''
            row['next_key'] = keys[n + 1] if n + 1 < len(keys) else ''
            row['codes'] = ' '.join(sorted({m.group(0) for m in C.CONTROL.finditer(r['texto'])} |
                                           {m.group(0) for m in C.VARIABLE.finditer(r['texto'])}))
            if measure:
                g = measure.group(f, r)
                if g:
                    row['font'] = g[1]
                    row['max_line_px'] = measure.limits[g]
            yield row


def write_tsv(path, rows):
    rows = list(rows)
    campos = list(dict.fromkeys(k for r in rows for k in r)) or ['empty']
    R.gravar(Path(path), [{k: (R.esc(v) if isinstance(v, str) else v) for k, v in r.items()} for r in rows],
             campos=campos)
    return len(rows)


def main():
    args = sys.argv[1:]
    opt = {a.split('=', 1)[0]: (a.split('=', 1)[1] if '=' in a else True) for a in args if a.startswith('--')}
    pos = [a for a in args if not a.startswith('--')]
    if not pos:
        sys.exit(__doc__)
    cmd, folder = pos[0], (pos[1] if len(pos) > 1 else None)
    records = T.load_records(SAIDA / 'textos_origem/todos.tsv')
    entries = resolve(records, entries_all(folder))
    out = SAIDA / 'traducao'
    out.mkdir(parents=True, exist_ok=True)
    if cmd == 'progress':
        rows = cmd_progress(records, entries)
        write_tsv(out / 'progresso.tsv', rows)
        for r in rows:
            print(f"{r['category']:20} {r['done']:6}/{r['total']:<6} {r['percent']:5}%  fuzzy {r['fuzzy']:5}  "
                  f"pending {r['pending']:6}  same-as-original {r['same_as_original']}")
    elif cmd == 'repeats':
        n = write_tsv(out / 'repeticoes.tsv', cmd_repeats(records, entries))
        print(n, 'rows ->', out / 'repeticoes.tsv')
    elif cmd == 'glossary-export':
        dest = Path(opt.get('--out') or out / 'glossario.tsv')
        rows = cmd_glossary_export(records, entries)
        R.gravar(dest, rows, campos=['source', 'target', 'kind', 'origem', 'arquivo', 'chave'])
        print(len(rows), 'terms ->', dest)
    elif cmd == 'glossary-check':
        rows = cmd_glossary_check(records, entries, read_glossary(opt['--glossary']))
        n = write_tsv(out / 'glossario_inconsistencias.tsv', rows)
        print(n, 'entries without the glossary term ->', out / 'glossario_inconsistencias.tsv')
        sys.exit(1 if n else 0)
    elif cmd == 'jsonl':
        dest = Path(opt.get('--out') or out / 'contexto.jsonl')
        n = 0
        with dest.open('w', encoding='utf-8', newline='\n') as fh:
            for row in context_rows(records, entries, opt.get('--category')):
                fh.write(json.dumps(row, ensure_ascii=False) + '\n')
                n += 1
        print(n, 'entries ->', dest)
    elif cmd == 'group':
        by = opt.get('--by', 'map')
        dest = Path(opt.get('--out') or out / f'por_{by}')
        dest.mkdir(parents=True, exist_ok=True)
        groups = collections.defaultdict(list)
        field = dict(map='map', speaker='speaker_npc', event='event')[by]
        for row in context_rows(records, entries, 'dialogos', with_limits=False):
            groups[row.get(field) or '_unknown'].append(row)
        for g, rows in groups.items():
            safe = ''.join(c if c.isalnum() or c in '_-' else '_' for c in g)[:60] or '_'
            write_tsv(dest / f'{safe}.tsv', rows)
        print(len(groups), 'groups ->', dest)
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
