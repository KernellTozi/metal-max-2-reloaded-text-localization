"""Read translations (.po from the .pot files of step 03, or TSV), check them, and turn them into file changes.

Input formats
- .po: the .pot of step 03 filled in (Poedit, Weblate, Lokalize...). One file per game file; the header lines
  X-Origem / X-Arquivo name it, msgctxt is the key. Entries with an empty msgstr or the 'fuzzy' flag are skipped.
  '{END TEXTBOX}\\n' stands for NUL and '<!empty>' for an empty string (same convention as the .pot).
- .tsv: columns origem, arquivo, chave, traducao (optional: original), UTF-8 or UTF-16; see read_tsv().
  Provenance of a TSV is OPTIONAL (a table made by any other tool works): a column source_sha256 (the SHA-256 of
  the original ROM, the same value on every row) or a side file <name>.tsv.source.json
  {"rom_sha256": "...", "export_sha256": "..."} lets step 14 check that it was made from the same ROM and export;
  without them the provenance is reported as "not verifiable" (a warning), and the optional original column is
  still compared with the extraction.

check() returns a list of problems: (level, file, key, message), level 'error' or 'warning'. Errors stop the build.
plan() applies everything to a kit.rombuild.Build (in memory) and returns the per-file report.
"""
from __future__ import annotations

import collections
import json
import re
import struct
import zlib
from pathlib import Path

from kit import lz, textfmt as F
from kit import nftr
from textdoc import registros as R

NUL = '{END TEXTBOX}\n'


# ------------------------------------------------------------------ reading
def _po_unquote(s: str) -> str:
    s = s.strip()
    if not (s.startswith('"') and s.endswith('"')):
        raise ValueError(f'bad PO string: {s[:40]}')
    out, i, body = [], 0, s[1:-1]
    while i < len(body):
        c = body[i]
        if c == '\\' and i + 1 < len(body):
            n = body[i + 1]
            out.append({'n': '\n', 't': '\t', 'r': '\r', '"': '"', '\\': '\\'}.get(n, '\\' + n))
            i += 2
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def read_po(path: Path):
    """[(origem, arquivo, key, original, translation)] for the translated entries of one .po file."""
    return [(o, a, k, i, t) for o, a, k, i, t, fl in read_po_all(path) if t and 'fuzzy' not in fl]


def read_po_all(path: Path):
    """Every entry of one .po file, translated or not: [(origem, arquivo, key, original, translation, flags)]."""
    lines = Path(path).read_text(encoding='utf-8-sig').splitlines()
    entries, cur, field, flags = [], {}, None, set()

    def flush():
        if 'msgid' in cur:
            entries.append((dict(cur), set(flags)))
    for ln in lines + ['']:
        s = ln.strip()
        if not s:
            flush()
            cur, field, flags = {}, None, set()
            continue
        if s.startswith('#,'):
            flags |= {f.strip() for f in s[2:].split(',')}
            continue
        if s.startswith('#'):
            continue
        m = re.match(r'(msgctxt|msgid|msgstr)\s+(".*")$', s)
        if m:
            field = m.group(1)
            cur[field] = _po_unquote(m.group(2))
        elif s.startswith('"') and field:
            cur[field] += _po_unquote(s)
    head = next((e for e, _ in entries if e.get('msgid') == '' and 'msgctxt' not in e), None)
    meta = {}
    if head:
        for l in head.get('msgstr', '').split('\n'):
            if ':' in l:
                k, v = l.split(':', 1)
                meta[k.strip()] = v.strip()
    origem, arquivo = meta.get('X-Origem'), meta.get('X-Arquivo')
    if not origem or not arquivo:
        raise ValueError(f'{path}: header without X-Origem / X-Arquivo (use the .pot files of step 03)')

    def back(t):
        t = t.replace(NUL, '\0')
        return '' if t == '<!empty>' else t
    out = []
    for e, fl in entries:
        if 'msgctxt' not in e:
            continue
        out.append((origem, arquivo, e['msgctxt'], back(e['msgid']), back(e.get('msgstr', '')) if e.get('msgstr')
                    else '', fl))
    return out


TSV_COLUMNS = {'origem': 'origem', 'origin': 'origem', 'arquivo': 'arquivo', 'file': 'arquivo',
               'chave': 'chave', 'key': 'chave', 'traducao': 'traducao', 'tradução': 'traducao',
               'translation': 'traducao', 'original': 'original', 'texto': 'original', 'source': 'original'}


def _decode_table(raw: bytes) -> str:
    """UTF-8 (with or without BOM) or UTF-16 with BOM ('Unicode text' of spreadsheet programs)."""
    if raw[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return raw.decode('utf-16')
    try:
        return raw.decode('utf-8-sig')
    except UnicodeDecodeError as e:
        raise ValueError(f'not UTF-8 or UTF-16 text (byte 0x{raw[e.start]:02X} at {e.start}): save the table as UTF-8')


SOURCE_COLUMNS = ('source_sha256', 'x-source-sha256', 'rom_sha256')


def table_provenance(path: Path) -> dict:
    """Optional provenance of a TSV: {'rom_sha256', 'export_sha256'} from <name>.tsv.source.json and/or the
    source_sha256 column. {} = not verifiable. Raises ValueError if the table names two different ROMs."""
    import csv
    import io
    out = {}
    side = Path(str(path) + '.source.json')
    if side.is_file():
        d = json.loads(side.read_text(encoding='utf-8-sig'))
        out = {k: d[k] for k in ('rom_sha256', 'export_sha256') if d.get(k)}
    rows = csv.reader(io.StringIO(_decode_table(Path(path).read_bytes()), newline=''), delimiter='\t', quotechar='"')
    header = [h.strip().lower() for h in next(rows, [])]
    col = next((header.index(c) for c in SOURCE_COLUMNS if c in header), None)
    if col is not None:
        vals = {r[col].strip() for r in rows if col < len(r) and r[col].strip()}
        if len(vals) > 1:
            raise ValueError(f'{path}: the {header[col]} column names {len(vals)} different ROMs: split the table')
        if vals:
            v = vals.pop()
            if out.get('rom_sha256') and out['rom_sha256'] != v:
                raise ValueError(f'{path}: {side.name} and the {header[col]} column name different ROMs')
            out['rom_sha256'] = v
    return out


def read_tsv(path: Path):
    """[(origem, arquivo, key, original or None, translation)] from a tab-separated table.

    Columns (header row, any order, extra columns ignored): origem, arquivo, chave, traducao, optional original.
    English names (origin, file, key, translation) are accepted too. Values use the escapes of the extraction
    (\n line break, \0 = {END TEXTBOX}, \t, \\); a cell quoted by a spreadsheet may also hold real line breaks.
    An empty traducao = not translated (skipped); '<!empty>' writes an empty string."""
    import csv
    import io
    text = _decode_table(Path(path).read_bytes())
    rows = csv.reader(io.StringIO(text, newline=''), delimiter='\t', quotechar='"')
    header = next(rows, None)
    if header is None:
        return []
    cols = {}
    for n, h in enumerate(header):
        name = TSV_COLUMNS.get(h.strip().lower())
        if name and name not in cols:
            cols[name] = n
    missing = [c for c in ('origem', 'arquivo', 'chave', 'traducao') if c not in cols]
    if missing:
        raise ValueError(f'{path}: header must have the columns origem, arquivo, chave, traducao '
                         f'(missing {", ".join(missing)}; found {header[:8]})')

    def cell(row, name):
        k = cols.get(name)
        return row[k] if k is not None and k < len(row) else ''

    def back(t):
        t = R.desesc(t.replace('\r\n', '\n'))
        return '' if t == '<!empty>' else t
    out = []
    for row in rows:
        if not any(c.strip() for c in row):
            continue
        tr = cell(row, 'traducao')
        if tr == '':
            continue
        orig = back(cell(row, 'original')) if 'original' in cols and cell(row, 'original') != '' else None
        out.append((cell(row, 'origem').strip(), cell(row, 'arquivo').strip(), cell(row, 'chave').strip(), orig, back(tr)))
    return out


def po_header(path: Path) -> dict:
    """The header fields of a .po/.pot (X-Origem, X-Arquivo, X-Source-SHA256, X-Toolkit-Version...)."""
    meta, inside = {}, False
    for ln in Path(path).read_text(encoding='utf-8-sig').splitlines():
        s = ln.strip()
        if s.startswith('msgid ""'):
            inside = True
            continue
        if inside and s.startswith('msgctxt'):
            break
        if inside and s.startswith('"') and ':' in s:
            k, v = _po_unquote(s).split(':', 1)
            meta[k.strip()] = v.strip()
        elif inside and s == '':
            break
    return meta


def read_translations(folder: Path):
    """(entries, sources): sources = {translation file: ROM SHA-256 named by the file, or None = not verifiable}
    (.po: X-Source-SHA256 header; .tsv: optional source_sha256 column or <name>.tsv.source.json)."""
    folder = Path(folder)
    files = sorted(folder.rglob('*.po')) + sorted(folder.rglob('*.tsv')) if folder.is_dir() else [folder]
    out, sources = [], {}
    for f in files:
        if f.suffix == '.po':
            out += read_po(f)
            sources[str(f)] = po_header(f).get('X-Source-SHA256')
        else:
            out += read_tsv(f)
            sources[str(f)] = table_provenance(f).get('rom_sha256')
    return out, sources


def read_folder(folder: Path):
    return read_translations(folder)[0]


def load_records(todos_tsv: Path):
    recs = collections.defaultdict(dict)
    for r in R.ler(Path(todos_tsv)):
        if r['categoria'] in ('varredura_candidatos', 'listas_internas'):
            continue
        info = r['info'] if isinstance(r['info'], dict) else (json.loads(r['info']) if r['info'] else {})
        r['info'] = info
        recs[r['origem'] + '/' + r['arquivo']][r['chave']] = r
    return recs


def load_nam_refs(path: Path):
    """(tables per pool, provenance) from step 13's nam_references.json."""
    d = json.loads(Path(path).read_text(encoding='utf-8'))
    meta = d.pop('_meta', {})
    return d, meta


# ------------------------------------------------------------------ checks
def resolve_key(records, f, key):
    """The record key an entry means ('#n' suffixes of duplicate keys; leading zeros lost by spreadsheets)."""
    recs = records.get(f, {})
    if key in recs:
        return key, None
    k = key.split('#', 1)[0]
    if k in recs:
        return k, None
    if key.isdigit() and key.zfill(8) in recs:
        return key.zfill(8), f'key {key} read as {key.zfill(8)} (leading zeros lost, e.g. by a spreadsheet)'
    return None, None


def _font_roles(f, rec, rules):
    """[(font, level, why)] of the fonts that must draw this text."""
    out = []
    for font, pred, level, why in rules:
        try:
            if pred(f, rec):
                out.append((font, level, why))
        except Exception:  # noqa: BLE001 — a bad rule must not hide the others
            continue
    return out


def check(entries, records, regex_codes: str | None = None, fonts: dict[str, set] | None = None,
          allow_suspicious=False, font_rules=None, allow_changed_msgid=False, widths=None, allow_exe_repack=False):
    """Problems as (level, file, key, message). fonts = {font file name: set of code points it can draw};
    font_rules = [(font file name, predicate(file, record), 'error'|'warning', reason)]. Without rules every
    character must exist in at least one font. widths = callable(file, record, translation) -> [problems] or None."""
    from kit import codes as C
    probs = []
    seen = {}
    union = set().union(*fonts.values()) if fonts else set()
    for origem, arquivo, key, original, tr in entries:
        f = f'{origem}/{arquivo}'
        k, note = resolve_key(records, f, key)
        if k is None:
            probs.append(('error', f, key, 'unknown file/key (translation made from another extraction?)'))
            continue
        if note:
            probs.append(('warning', f, key, note))
        rec = records[f][k]
        if (f, k) in seen and seen[f, k] != tr:
            probs.append(('error', f, key, 'two different translations for the same key'))
        seen[f, k] = tr
        if original is not None and original != rec['texto']:
            probs.append(('warning' if allow_changed_msgid else 'error', f, key,
                          'the original text (msgid) differs from this extraction: the translation was made for '
                          'another text (re-check it; --allow-changed-msgid accepts it)'))
        info = rec['info']
        kind = F.kind(f)
        for msg in C.compare(rec['texto'], tr, printf=(kind in ('exe', 'nut')) or None):
            hint = ' (a literal % must be written %%)' if 'printf' in msg else ''
            probs.append(('error', f, key, msg + hint))
        if kind not in ('exe', 'nut'):
            msg = C.percent_changes(rec['texto'], tr)
            if msg:
                probs.append((C.PERCENT_LEVEL, f, key, msg))
        for msg in C.step_changes(rec['texto'], tr):
            probs.append(('warning', f, key, msg))
        if kind == 'nut':
            if info.get('chave_nome'):
                probs.append(('error', f, key, 'script literal used as a lookup key (NAME hash): must stay as is'))
            try:
                tr.encode('cp932')
            except UnicodeEncodeError as e:
                probs.append(('error', f, key, f'{tr[e.start]!r} cannot be written in Shift-JIS (script literal)'))
            if info.get('depuracao'):
                probs.append(('warning', f, key, 'debug-menu literal: not seen by players'))
        if kind == 'exe':
            enc = info.get('codificacao', 'utf-16le')
            codec = 'cp932' if enc == 'shift_jis' else 'utf-16-le'
            try:
                nb = len(tr.encode(codec))
                if nb > len(rec['texto'].encode(codec)):
                    probs.append(('warning' if allow_exe_repack else 'error', f, key,
                                  f'executable string: {nb} bytes > {len(rec["texto"].encode(codec))}-byte slot'
                                  + (' (its run will be repacked if safe)' if allow_exe_repack
                                     else ' (--allow-exe-repack can lay out its run again)')))
            except UnicodeEncodeError as e:
                probs.append(('error', f, key, f'{tr[e.start]!r} cannot be written in {enc}'))
            if info.get('suspeito') and not allow_suspicious:
                probs.append(('error', f, key, 'flagged as suspicious (may be data, not text): confirm in game, then use --allow-suspicious'))
            if info.get('referencia') == 'sem_ponteiro_direto':
                probs.append(('warning', f, key, 'no direct pointer found: use in game not confirmed'))
        if kind in ('txt',) or f.endswith(('.TXT', '.BAT', '.txt', '.bat')) or '/samples/' in f:
            probs.append(('error', f, key, 'development file: not part of the game'))
        if fonts and kind != 'nut':
            shown = set(C.visible_text(tr)) - set('\0\n\r\t')
            known = set(rec['texto'])
            roles = _font_roles(f, rec, font_rules) if font_rules else None
            if roles is None:
                miss = sorted(c for c in shown if ord(c) not in union and c not in known)
                if miss:
                    probs.append(('error', f, key, f'characters missing from every game font: {"".join(miss)}'))
            for font, level, why in roles or ():
                have = fonts.get(font)
                if have is None:
                    continue
                miss = sorted(c for c in shown if ord(c) not in have and c not in known)
                if miss:
                    probs.append((level, f, key, f'{font} cannot draw {"".join(miss)} ({why}); add glyphs with --glyphs'))
        if widths is not None:
            probs += [(lv, f, key, m) for lv, m in widths(f, rec, tr)]
        if tr == '':
            probs.append(('error', f, key, 'empty translation (would delete the string)'))
    return probs


# ------------------------------------------------------------------ apply
def _nam_tables(build, refs_entry):
    """[(file path, position, width, unit)] of every field of the strong tables of one pool."""
    out = []
    for t in refs_entry['tables']:
        for i in range(t['count']):
            out.append((t['file'], t['first'] + i * t['stride'], t['width'], t['unit']))
    return out


def _read_field(d, pos, width):
    return struct.unpack_from('<H' if width == 'u16' else '<I', d, pos)[0]


def _unpack(stored):
    return (lz.unpack_ncps(stored), True) if stored[:4] == b'NCPS' else (stored, False)


def plan(build, entries, records, nam_refs: dict, allow_suspicious=False, exe_cfg=None, allow_exe_repack=False):
    """Apply the translations to the Build (in memory). Returns a report list; raises on the first error."""
    by_file = collections.defaultdict(dict)
    for origem, arquivo, key, original, tr in entries:
        f = f'{origem}/{arquivo}'
        k = resolve_key(records, f, key)[0]
        if k is None:
            raise ValueError(f'{f} {key}: unknown key')
        by_file[f][k] = tr
    nam_refs = {k: v for k, v in nam_refs.items() if not k.startswith('_')}
    report = []
    protected = set()
    for nome in ('NAME_NPC.ARR', 'NAME_TOWN.ARR'):
        for f in records:
            if f.endswith(nome):
                d, _ = _unpack(build.get(f))
                n = struct.unpack_from('<I', d)[0]
                protected |= {struct.unpack_from('<I', d, 4 + 8 * i)[0] for i in range(n)}
    if exe_cfg:
        # executables of one program are rebuilt together: a longer string may move inside its run and the
        # pointers to it can sit in another file of the program (ARM9 <-> overlays)
        from kit import exepack
        groups = collections.defaultdict(dict)
        for f in list(by_file):
            if F.kind(f) == 'exe' and f in exe_cfg:
                groups[exe_cfg[f]['grupo']][f] = by_file.pop(f)
        for g, ch in sorted(groups.items()):
            for f, changes in ch.items():
                for k in changes:
                    if records[f][k]['info'].get('suspeito') and not allow_suspicious:
                        raise ValueError(f'{f} {k}: suspicious string (use --allow-suspicious after checking it in game)')
                    for ref in nam_refs.values():
                        for tb in ref['tables']:
                            r = records[f][k]
                            o = int(str(r['deslocamento']), 0)
                            z = o + len(r['texto'].encode('cp932' if r['info'].get('codificacao') == 'shift_jis'
                                                          else 'utf-16-le'))
                            if tb['file'] == f and o < tb['first'] + tb['stride'] * tb['count'] and tb['first'] < z:
                                raise ValueError(f'{f} {k}: this string overlaps a reference table at 0x{tb["first"]:X}')
            files = {}
            for k2, c2 in exe_cfg.items():
                if c2['grupo'] == g:
                    try:
                        files[k2] = build.get(k2)
                    except KeyError:
                        continue
            try:
                new_files, rep, n_ptr = exepack.repack_program(files, {k2: exe_cfg[k2]['base'] for k2 in files},
                                                               records, ch, allow=allow_exe_repack,
                                                               code_end={k2: exe_cfg[k2].get('codigo_ate') for k2 in files})
            except exepack.RepackError as e:
                raise ValueError(str(e))
            for k2, d2 in new_files.items():
                build.put(k2, d2)
            for f, changes in ch.items():
                report.append(dict(file=f, strings=len(changes), strategy='in place' + (' + run repack' if rep else ''),
                                   runs_repacked=sum(1 for r in rep if r['file'] == f)))
            if rep:
                report.append(dict(file=f'program {g}', runs_repacked=len(rep), pointers_rewritten=n_ptr,
                                   files_changed=sorted(new_files)))
    for f, changes in sorted(by_file.items()):
        kind = F.kind(f)
        if kind is None or '/samples/' in f:
            raise ValueError(f'{f}: development file, not part of the game (nothing to write)')
        stored = build.get(f)
        data, packed = _unpack(stored)
        if kind == 'exe':
            for k in changes:
                if records[f][k]['info'].get('suspeito') and not allow_suspicious:
                    raise ValueError(f'{f} {k}: suspicious string (use --allow-suspicious after checking it in game)')
            slots = {k: (int(str(records[f][k]['deslocamento']), 0), records[f][k]['texto'],
                         records[f][k]['info'].get('codificacao', 'utf-16le')) for k in changes}
            # never write over a known reference table (a 'string' found there would be table bytes)
            for k, (o, t, enc) in slots.items():
                z = o + len(t.encode('cp932' if enc == 'shift_jis' else 'utf-16-le'))
                for ref in nam_refs.values():
                    for tb in ref['tables']:
                        if tb['file'] == f and o < tb['first'] + tb['stride'] * tb['count'] and tb['first'] < z:
                            raise ValueError(f'{f} {k}: this string overlaps a reference table at 0x{tb["first"]:X}')
            new, rep = F.exe_rebuild(data, slots, changes)
        elif kind == 'nam':
            ref = nam_refs.get(f, dict(tables=[], max_string_start=0xFFFF))
            fields = _nam_tables(build, ref)
            referenced = set()
            for tf, pos, width, unit in fields:
                td, _ = _unpack(build.get(tf))
                referenced.add(_read_field(td, pos, width) * (2 if unit == 'char' else 1))
            new, rep = F.nam_rebuild(data, changes, referenced=referenced,
                                     max_start=ref.get('max_string_start') or 0xFFFF,
                                     allow_repack=not ref.get('ambiguous_fields'))
            moved = rep['moved']
            if moved:
                touched = collections.defaultdict(list)
                for tf, pos, width, unit in fields:
                    touched[tf].append((pos, width, unit))
                n_upd = 0
                for tf, flds in touched.items():
                    td, tpacked = _unpack(build.get(tf))
                    td = bytearray(td)
                    for pos, width, unit in flds:
                        div = 2 if unit == 'char' else 1
                        v = _read_field(td, pos, width) * div
                        if v in moved:
                            nv = moved[v] // div
                            if nv > (0xFFFF if width == 'u16' else 0xFFFFFFFF):
                                raise ValueError(f'{f}: new offset 0x{moved[v]:X} does not fit a {width} field of {tf}')
                            struct.pack_into('<H' if width == 'u16' else '<I', td, pos, nv)
                            n_upd += 1
                    build.put(tf, lz.pack_ncps(bytes(td)) if tpacked else bytes(td))
                rep['reference_fields_updated'] = n_upd
            rep['moved'] = len(moved)
        elif kind == 'nut':
            new, rep = F.nut_rebuild(data, changes, protected_crc=protected)
        elif kind in ('msg', 'set', 'arrn', 'staff', 'banner'):
            new, rep = dict(msg=F.msg_rebuild, set=F.setu_rebuild, arrn=F.arrn_rebuild, staff=F.staff_rebuild,
                            banner=F.banner_rebuild)[kind](data, changes)
        else:
            raise ValueError(f'{f}: no writer for this file type')
        build.put(f, lz.pack_ncps(new) if packed else new)
        report.append(dict(file=f, strings=len(changes), **rep))
    return report
