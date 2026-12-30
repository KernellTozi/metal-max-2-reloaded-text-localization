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
C. Executable relocation (--allow-exe-repack path of steps 14/15): in every run of executable strings that can be
   laid out again, the first string gets LONGER and the others shorter; the program (ARM9 + overlays, child) is
   rebuilt, ARM9 is BLZ-recompressed into its original size, and every direct pointer to every string of those runs
   must reach the expected text; every byte outside the rewritten runs and patched pointers must be unchanged.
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


def code_regex():
    """Everything the pseudo-translation must keep: the project's code regex plus every code kit/codes.py checks
    (choices and conditions with their parentheses and commas, substitutions, printf formats)."""
    from kit import codes as C
    parts = [P.REGEX_CODIGOS] + [x.pattern for x in (C.CHOICE, C.CONDITION, C.CONTROL, C.VARIABLE, C.PRINTF)]
    return re.compile('|'.join(f'(?:{x})' for x in parts) + r'|[(),]')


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


def exe_part(d, records, res, fails):
    """Part C: relocation of executable strings inside their runs, checked through every pointer."""
    from kit import exepack as X
    from kit.exerefs import Program, runs
    rx = code_regex()
    b = Build(d)
    groups = collections.defaultdict(dict)
    for k, c in P.EXECUTAVEIS.items():
        if k in records:
            groups[c['grupo']][k] = c['base']
    out = dict(runs_relocated=0, strings_relocated=0, pointers_checked=0, runs_skipped_blocked=0,
               runs_skipped_no_room=0)
    for g, cfg in sorted(groups.items()):
        files = {k: b.get(k) for k in cfg}
        ends = {k: P.EXECUTAVEIS[k].get('codigo_ate') for k in cfg}
        prog = Program([(k, files[k], cfg[k]) for k in cfg], ends)
        text_spans = {k: [(a, z) for a, z, _, _ in X.string_spans(records[k])] for k in cfg}
        changes, expect = collections.defaultdict(dict), {}
        for key in cfg:
            spans = X.string_spans(records[key])
            run_of = runs([(a, z) for a, z, _, _ in spans])
            by_run = collections.defaultdict(list)
            for sp in spans:
                by_run[run_of[sp[0]]].append(sp)
            for start, items in sorted(by_run.items()):
                if len(items) < 2:
                    continue
                if X.run_blockers(prog, key, files[key], cfg[key], items, text_spans):
                    out['runs_skipped_blocked'] += 1
                    continue
                enc = X._enc(items[0][3])
                codec, z = X._codec(enc)
                alpha = ASCII if enc == 'shift_jis' else PSEUDO
                align = 4 if all(a % 4 == 0 for a, *_ in items) else z
                # the first string that can grow gets longer (a one-letter word cannot), the others shorter
                lead = next((n for n, (_, _, _, r) in enumerate(items)
                             if len(pseudo(r['texto'], rx, 1.6, alpha)) > len(r['texto'])), 0)
                for grow in (1.6, 1.25):
                    new = {k: pseudo(r['texto'], rx, grow if n == lead else 0.5, alpha)
                           for n, (_, _, k, r) in enumerate(items)}
                    first = items[lead]
                    if len(new[first[2]].encode(codec)) <= len(first[3]['texto'].encode(codec)):
                        continue                    # that string must really grow
                    pos = start
                    for a, _, k, _ in items:
                        pos += -pos % align
                        pos += len(new[k].encode(codec)) + z
                    if pos <= items[-1][1]:
                        break
                else:
                    out['runs_skipped_no_room'] += 1
                    continue
                changes[key].update(new)
                for a, _, k, _ in items:
                    expect[(key, k)] = (cfg[key] + a, new[k])
                out['runs_relocated'] += 1
                out['strings_relocated'] += len(items)
        if not changes:
            continue
        try:
            new_files, rep, n_ptr = X.repack_program(files, cfg, records, dict(changes), allow=True, code_end=ends)
        except X.RepackError as e:
            fails.append(f'exe repack {g}: {e}')
            continue
        merged = {k: new_files.get(k, files[k]) for k in cfg}
        for (key, k), (old_addr, want) in expect.items():
            enc = X._enc(records[key][k])
            for hk, hp in prog.direct.get(old_addr, []):
                v = struct.unpack_from('<I', merged[hk], hp)[0]
                o = v - cfg[key]
                dd, z = merged[key], (1 if enc == 'shift_jis' else 2)
                e = o
                while e + z <= len(dd) and dd[e:e + z] != b'\0' * z:
                    e += z
                have = dd[o:e].decode(X._codec(enc)[0], 'replace')
                out['pointers_checked'] += 1
                if have != want:
                    fails.append(f'exe pointer {hk}@0x{hp:X} -> {have!r:.30} != {want!r:.30}')
        # nothing else changed: compare outside rewritten runs and patched pointer words
        allowed = collections.defaultdict(set)
        for r in rep:
            k = r['file']
            a = int(r['run'], 16) - cfg[k]
            allowed[k].update(range(a, a + r['bytes_available']))
        for (key, k), (old_addr, _) in expect.items():
            for hk, hp in prog.direct.get(old_addr, []):
                allowed[hk].update(range(hp, hp + 4))
        for k in cfg:
            dd, nd = files[k], merged[k]
            if len(dd) != len(nd):
                fails.append(f'exe size changed {k}')
                continue
            diff = [i for i in range(len(dd)) if dd[i] != nd[i] and i not in allowed[k]] if dd != nd else []
            if diff:
                fails.append(f'exe {k}: {len(diff)} bytes changed outside runs/pointers (first 0x{diff[0]:X})')
        for k, v in new_files.items():
            b.put(k, v)
        out[f'pointers_rewritten_{g}'] = n_ptr
    try:
        rebuilt = Build(b.result())
        for g, cfg in groups.items():
            for k in cfg:
                if rebuilt.get(k) != b.get(k):
                    fails.append(f'exe {k}: different after ROM rebuild (BLZ)')
        out['rom_rebuilt_with_relocated_strings'] = True
    except Exception as e:  # noqa: BLE001
        fails.append(f'exe ROM rebuild: {e}')
        out['rom_rebuilt_with_relocated_strings'] = False
    res['executable_relocation'] = out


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
    rx = code_regex()
    records = T.load_records(SAIDA / 'textos_origem/todos.tsv')
    refs, _ = T.load_nam_refs(SAIDA / 'referencias_nam/nam_references.json')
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
        breakdown = collections.Counter()
        for f, recs in records.items():
            k = F.kind(f)
            if '/samples/' in f:
                breakdown['development files, not read back'] += len(recs)
                continue
            for key, r in recs.items():
                want = expected.get((f, key), r['texto'])
                if k == 'msg' and key.startswith('NAME@'):
                    breakdown['MSG NAME strings, compared by order'] += 1
                    continue                                   # NAME keys are offsets: checked below by order
                if k == 'nam' and (f, key) in expected and int(key[1:]) * 2 in known[f]:
                    breakdown['NAM strings with a known reference, checked through the reference fields'] += 1
                    continue
                breakdown['compared directly at their key'] += 1                                   # may have moved: checked through the references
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
        res['read_back_breakdown'] = dict(breakdown)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    exe_part(d, records, res, fails)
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
