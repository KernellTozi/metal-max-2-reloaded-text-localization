"""Read translations (.po from the .pot files of step 03, or TSV), check them, and turn them into file changes.

Input formats
- .po: the .pot of step 03 filled in (Poedit, Weblate, Lokalize...). One file per game file; the header lines
  X-Origem / X-Arquivo name it, msgctxt is the key. Entries with an empty msgstr or the 'fuzzy' flag are skipped.
  '{END TEXTBOX}\\n' stands for NUL and '<!empty>' for an empty string (same convention as the .pot).
- .tsv: columns origem, arquivo, chave, traducao (optional: original). Escapes \\n \\t \\\\ as in the extraction.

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
        if 'msgctxt' not in e or not e.get('msgstr') or 'fuzzy' in fl:
            continue
        out.append((origem, arquivo, e['msgctxt'], back(e['msgid']), back(e['msgstr'])))
    return out


def read_tsv(path: Path):
    out = []
    for r in R.ler(Path(path)):
        if r.get('traducao', '') == '':
            continue
        out.append((r['origem'], r['arquivo'], r['chave'], r.get('original'), r['traducao']))
    return out


def read_folder(folder: Path):
    folder = Path(folder)
    files = sorted(folder.rglob('*.po')) + sorted(folder.rglob('*.tsv')) if folder.is_dir() else [folder]
    out = []
    for f in files:
        out += read_po(f) if f.suffix == '.po' else read_tsv(f)
    return out


def load_records(todos_tsv: Path):
    recs = collections.defaultdict(dict)
    for r in R.ler(Path(todos_tsv)):
        if r['categoria'] in ('varredura_candidatos', 'listas_internas'):
            continue
        info = r['info'] if isinstance(r['info'], dict) else (json.loads(r['info']) if r['info'] else {})
        r['info'] = info
        recs[r['origem'] + '/' + r['arquivo']][r['chave']] = r
    return recs


# ------------------------------------------------------------------ checks
def _codes(rx, t):
    return collections.Counter(rx.findall(t))


def check(entries, records, regex_codes: str, fonts: dict[str, dict] | None = None, allow_suspicious=False):
    rx = re.compile(regex_codes)
    probs = []
    seen = {}
    glyphs = set()
    for cmap in (fonts or {}).values():
        glyphs |= set(cmap)
    # widest original line (in characters) per category, to flag much longer lines
    for origem, arquivo, key, original, tr in entries:
        f = f'{origem}/{arquivo}'
        k = key.split('#', 1)[0] if key not in records.get(f, {}) else key
        rec = records.get(f, {}).get(k)
        if rec is None:
            probs.append(('error', f, key, 'unknown file/key (PO made from another extraction?)'))
            continue
        if (f, k) in seen and seen[f, k] != tr:
            probs.append(('error', f, key, 'two different translations for the same key'))
        seen[f, k] = tr
        if original is not None and original != rec['texto']:
            probs.append(('warning', f, key, 'msgid differs from the current extraction: re-check this entry'))
        if _codes(rx, tr) != _codes(rx, rec['texto']):
            a, b = _codes(rx, rec['texto']), _codes(rx, tr)
            probs.append(('error', f, key, f'control codes differ: missing {dict(a - b)} extra {dict(b - a)}'))
        if tr.count('\0') != rec['texto'].count('\0'):
            probs.append(('error', f, key, 'number of {END TEXTBOX} differs'))
        info = rec['info']
        kind = F.kind(f)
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
                    probs.append(('error', f, key, f'executable string: {nb} bytes > {len(rec["texto"].encode(codec))}-byte slot'))
            except UnicodeEncodeError as e:
                probs.append(('error', f, key, f'{tr[e.start]!r} cannot be written in {enc}'))
            if info.get('suspeito') and not allow_suspicious:
                probs.append(('error', f, key, 'flagged as suspicious (may be data, not text): confirm in game, then use --allow-suspicious'))
            if info.get('referencia') == 'sem_ponteiro_direto':
                probs.append(('warning', f, key, 'no direct pointer found: use in game not confirmed'))
        if kind in ('txt',) or f.endswith(('.TXT', '.BAT', '.txt', '.bat')) or '/samples/' in f:
            probs.append(('error', f, key, 'development file: not part of the game'))
        if glyphs and kind != 'nut':
            miss = sorted({c for c in tr if c not in '\0\n' and ord(c) not in glyphs and not rx.search(c)})
            if miss:
                probs.append(('error', f, key, f'characters missing from every game font: {"".join(miss)} '
                                               f'(add glyphs with the font tool, step 15 --glyphs)'))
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


def plan(build, entries, records, nam_refs: dict, allow_suspicious=False):
    """Apply the translations to the Build (in memory). Returns a report list; raises on the first error."""
    by_file = collections.defaultdict(dict)
    for origem, arquivo, key, original, tr in entries:
        f = f'{origem}/{arquivo}'
        k = key if key in records.get(f, {}) else key.split('#', 1)[0]
        by_file[f][k] = tr
    report = []
    protected = set()
    for nome in ('NAME_NPC.ARR', 'NAME_TOWN.ARR'):
        for f in records:
            if f.endswith(nome):
                d, _ = _unpack(build.get(f))
                n = struct.unpack_from('<I', d)[0]
                protected |= {struct.unpack_from('<I', d, 4 + 8 * i)[0] for i in range(n)}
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
