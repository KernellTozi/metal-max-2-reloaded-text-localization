"""Step 16: round-trip tests on YOUR ROM (everything in memory; only a temporary extraction is written, then
deleted). Proves the toolkit, not a translation. Nothing here is a gameplay test.

Usage: python -X utf8 -B tools/16_ida_e_volta.py --rom=<original.nds> [--quick]

A. Identity: rebuilding the ROM with no change gives the same bytes; every text file re-serialized with no
   change gives the same bytes; every NCPS member survives decompress -> compress -> decompress (--quick: 40).
B. Pseudo-translation of EVERY translatable string (accented Latin text, control codes kept, longer where the
   format allows, shorter where it is a fixed slot), build, then:
   - extract the new ROM with step 00 (temporary folder) and read it with the same readers as step 02;
   - every string must read back as the pseudo-translation; every other string unchanged;
   - for the .NAM pools, check what the GAME reads: follow every known reference field of the new files and
     compare with the pseudo-translation of the string it pointed to originally.
Writes saida/ida_e_volta/resultado.json. Exit 1 on any failure.
"""
import collections
import importlib
import json
import re
import shutil
import struct
import sys
import tempfile
import time
from pathlib import Path

from comum import P, SAIDA
from kit import lz, textfmt as F, translation as T
from kit.rombuild import Build

PSEUDO = 'ÁéíõçãêüñÉ abcdefghij'
ASCII = 'abcdefghij ABCDEFG'


def pseudo(t, rx, factor, alphabet):
    parts, pos, n = [], 0, 0
    for m in rx.finditer(t):
        parts.append(('t', t[pos:m.start()]))
        parts.append(('c', m.group()))
        pos = m.end()
    parts.append(('t', t[pos:]))
    out = []
    for kind, s in parts:
        if kind == 'c':
            out.append(s)
            continue
        for seg in re.split(r'([\n\0])', s):
            if seg in ('\n', '\0'):
                out.append(seg)
            elif seg:
                ln = max(1, int(len(seg) * factor))
                out.append(''.join(alphabet[(n + i) % len(alphabet)] for i in range(ln)))
                n += ln
    r = ''.join(out)
    return r if r.strip(' \n\0') else alphabet[0]


def main():
    args = sys.argv[1:]
    rom = next((Path(a.split('=', 1)[1]) for a in args if a.startswith('--rom=')), None)
    if rom is None:
        sys.exit(__doc__)
    quick = '--quick' in args
    d = rom.read_bytes()
    res, fails = {}, []
    t0 = time.time()
    # ---------------------------------------------------------- A. identity
    b = Build(d)
    res['rom_identity'] = b.result() == d
    n_files = n_same = n_ncps = 0
    from comum import fontes
    fs = fontes()
    for origem, base in fs.items():
        for f in Path(base).rglob('*'):
            if not f.is_file():
                continue
            rel = f'{origem}/{f.relative_to(base).as_posix()}'
            raw = f.read_bytes()
            if raw[:4] == b'NCPS' and (not quick or n_ncps < 40):
                if lz.unpack_ncps(lz.pack_ncps(lz.unpack_ncps(raw))) != lz.unpack_ncps(raw):
                    fails.append(f'NCPS {rel}')
                n_ncps += 1
            k = F.kind(rel)
            if k in (None, 'exe'):
                continue
            data = lz.unpack_ncps(raw) if raw[:4] == b'NCPS' else raw
            if (k == 'nut' and data[:6] != b'\xfa\xfaRIQS') or (k == 'nam' and not F.nam_is_text(data)):
                continue
            reb = dict(msg=F.msg_rebuild, nam=F.nam_rebuild, set=F.setu_rebuild, arrn=F.arrn_rebuild,
                       staff=F.staff_rebuild, nut=F.nut_rebuild, banner=F.banner_rebuild)[k]
            n_files += 1
            if reb(data, {})[0] == data:
                n_same += 1
            else:
                fails.append(f'identity {rel}')
    res['text_files_identical'] = f'{n_same}/{n_files}'
    res['ncps_roundtrip'] = n_ncps
    # ---------------------------------------------------------- B. pseudo-translation of everything
    rx = re.compile(P.REGEX_CODIGOS)
    records = T.load_records(SAIDA / 'textos_origem/todos.tsv')
    refs = json.loads((SAIDA / 'referencias_nam/nam_references.json').read_text(encoding='utf-8'))
    entries, expected = [], {}
    skipped = collections.Counter()
    for f, recs in records.items():
        k = F.kind(f)
        if k is None or '/samples/' in f:
            skipped['development files (not in the game)'] += len(recs)
            continue
        for key, r in recs.items():
            info, t = r['info'], r['texto']
            if k == 'nut':
                if info.get('chave_nome'):
                    skipped['script lookup keys'] += 1
                    continue
                tr = pseudo(t, rx, 1.3, ASCII)
            elif k == 'exe':
                if info.get('suspeito'):
                    skipped['suspicious executable strings'] += 1
                    continue
                tr = pseudo(t, rx, 1.0 if info.get('codificacao') != 'shift_jis' else 1.0,
                            PSEUDO if info.get('codificacao') != 'shift_jis' else ASCII)
            elif k == 'banner':
                tr = pseudo(t, rx, 0.8, PSEUDO)
            else:
                tr = pseudo(t, rx, 1.3, PSEUDO)
            entries.append((r['origem'], r['arquivo'], key, t, tr))
            expected[f, key] = tr
    # NAM strings that cannot move (no known reference) get a shorter text
    refset = {}
    for f, ref in refs.items():
        fields = [(t['file'], t['first'] + i * t['stride'], t['width'], t['unit'])
                  for t in ref['tables'] for i in range(t['count'])]
        refset[f] = fields
    known = collections.defaultdict(set)
    for f, fields in refset.items():
        for tf, pos, w, u in fields:
            td = b.get(tf)
            td = lz.unpack_ncps(td) if td[:4] == b'NCPS' else td
            known[f].add(struct.unpack_from('<H' if w == 'u16' else '<I', td, pos)[0] * (2 if u == 'char' else 1))
    for i, (o, a, key, t, tr) in enumerate(entries):
        f = f'{o}/{a}'
        if F.kind(f) == 'nam' and int(key[1:]) * 2 not in known[f]:
            tr = pseudo(t, rx, 0.7, PSEUDO)
            entries[i] = (o, a, key, t, tr)
            expected[f, key] = tr
    res['pseudo_translated_strings'] = len(entries)
    res['not_translated'] = dict(skipped)
    probs = T.check(entries, records, P.REGEX_CODIGOS, None, allow_suspicious=False)
    errs = [p for p in probs if p[0] == 'error']
    if errs:
        fails += [f'check: {e}' for e in errs[:20]]
    b = Build(d)
    report = T.plan(b, entries, records, refs)
    new = b.result()
    res['new_rom_size'] = len(new)
    res['files_written'] = len(report)
    res['nam_strings_moved'] = sum(r.get('moved', 0) for r in report)
    res['nam_reference_fields_updated'] = sum(r.get('reference_fields_updated', 0) for r in report)
    # re-extract with the public step 00 and read with the step-02 readers
    tmp = Path(tempfile.mkdtemp(prefix='mm2r_rt_'))
    try:
        ext00 = importlib.import_module('00_extrair_rom')
        ext00.extrair(new, tmp, 'roundtrip.nds')
        import comum
        new_fs = comum.fontes({'rom': str(tmp / 'rom'), 'pak': str(tmp / 'pak'), 'child': str(tmp / 'child')})
        import leitores as L
        got = collections.defaultdict(dict)
        for f in records:
            o, a = f.split('/', 1)
            p = Path(new_fs[o]) / a
            if not p.exists():
                fails.append(f'missing after rebuild: {f}')
                continue
            raw = p.read_bytes()
            data = lz.unpack_ncps(raw) if raw[:4] == b'NCPS' else raw
            k = F.kind(f)
            if k == 'nut' and '/samples/' in f:
                continue
            if k == 'nut':
                # the extraction only lists literals with Japanese text: read every literal directly
                got[f] = {f'L{n}': x.decode('cp932') for n, _, x in F._nut_literals(data)}
                continue
            if k == 'exe':
                # fixed slots: read the slot of every original string
                for key, r in records[f].items():
                    o = int(str(r['deslocamento']), 0)
                    codec = 'cp932' if r['info'].get('codificacao') == 'shift_jis' else 'utf-16-le'
                    n = len(r['texto'].encode(codec))
                    got[f][key] = data[o:o + n].decode(codec, 'replace').split('\0', 1)[0]
                continue
            for cond, reader in L.LEITORES:
                if cond(a, data):
                    for r in reader(o, a, data):
                        got[f][r.chave] = r.texto
                    break
        n_ok = n_bad = 0
        for f, recs in records.items():
            k = F.kind(f)
            if '/samples/' in f:
                continue
            for key, r in recs.items():
                want = expected.get((f, key), r['texto'])
                if k == 'msg' and key.startswith('NAME@'):
                    continue                                   # NAME keys are offsets: checked below by order
                if k == 'nam' and (f, key) in expected and int(key[1:]) * 2 in known[f]:
                    continue                                   # may have moved: checked through the references
                have = got[f].get(key)
                if have == want or (k == 'nam' and have is not None and F.space_padded(have, want)):
                    n_ok += 1
                else:
                    n_bad += 1
                    if n_bad <= 20:
                        fails.append(f'readback {f} {key}: {have!r:.40} != {want!r:.40}')
        # MSG NAME pools, by order
        for f, recs in records.items():
            if F.kind(f) == 'msg':
                old = [expected.get((f, k), r['texto'])
                       for k, r in sorted(recs.items(), key=lambda kv: int(str(kv[1]['deslocamento']), 0))
                       if k.startswith('NAME@')]
                newn = [t for k, t in sorted(((k, t) for k, t in got[f].items() if k.startswith('NAME@')), key=lambda kv: int(kv[0][5:]))]
                if old != newn:
                    fails.append(f'MSG NAME pool {f}')
                else:
                    n_ok += len(old)
        # NAM: what the game reads through every known reference field
        orig, nb = Build(d), Build(new)

        def unpacked(build, path):
            x = build.get(path)
            return lz.unpack_ncps(x) if x[:4] == b'NCPS' else x

        def read(pool, o):
            if not 0 <= o < len(pool):
                return f'<offset 0x{o:X} outside the pool>'
            j = o
            while j + 2 <= len(pool) and pool[j:j + 2] != b'\0\0':
                j += 2
            return pool[o:j].decode('utf-16le', 'replace')
        n_ref = 0
        for f, fields in refset.items():
            if f not in records:
                continue
            old_pool, new_pool = unpacked(orig, f), unpacked(nb, f)
            old_t, new_t = {}, {}
            for tf, pos, w, u in fields:
                if tf not in old_t:
                    old_t[tf], new_t[tf] = unpacked(orig, tf), unpacked(nb, tf)
                fmt = '<H' if w == 'u16' else '<I'
                div = 2 if u == 'char' else 1
                ov = struct.unpack_from(fmt, old_t[tf], pos)[0] * div
                nv = struct.unpack_from(fmt, new_t[tf], pos)[0] * div
                want = expected.get((f, f'c{ov // 2}'), read(old_pool, ov))
                have = read(new_pool, nv)
                if have == want or F.space_padded(have, want):
                    n_ref += 1
                else:
                    fails.append(f'NAM reference {tf} 0x{pos:X} -> {f}: {have!r:.30} != {want!r:.30}')
        res['strings_read_back_ok'] = n_ok
        res['strings_read_back_wrong'] = n_bad
        res['nam_reference_fields_checked'] = n_ref
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    res['failures'] = fails[:50]
    res['seconds'] = round(time.time() - t0, 1)
    res['ok'] = not fails and res['rom_identity']
    out = SAIDA / 'ida_e_volta'
    out.mkdir(parents=True, exist_ok=True)
    (out / 'resultado.json').write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(res, indent=1, ensure_ascii=False))
    sys.exit(0 if res['ok'] else 1)


if __name__ == '__main__':
    main()
