"""Step 15: build the translated ROM and the patches (runs step 14 first; stops on any error).

Usage:
    python -X utf8 -B tools/15_montar_rom.py <translation> --rom=<original.nds> --out=<new.nds>
           [--bps] [--xdelta] [--glyphs=<glyphs.json>] [--files=<folder>] [--allow-suspicious]
           [--allow-changed-msgid]

- The original ROM is only read. Every output (--out, .bps, .xdelta, .report.json, .glyphs.png) must be a NEW
  file: if any of them exists, nothing is done. None of them may be the original ROM.
- Everything is first written to a temporary folder next to --out and checked there: the ROM is read back, each
  patch is applied to the original and must give the new ROM byte for byte. Only then the files are moved to their
  final names, the report LAST: a report next to the ROM means the whole delivery finished. If a move fails half
  way, the outputs already moved by this run are removed again (they were created by it; nothing that existed
  before is touched) and the run fails; the temporary folder is always removed.
- --glyphs: JSON {font file name: {char: {rows, left, width, advance}}} adds glyphs to those fonts
  (e.g. {"LC12.NFTR": {"é": {...}}}); see docs/REINSERTION.md. A preview PNG is written next to --out.
- --files: whole files rebuilt by 17_graficos.py import (graphics) go into the ROM too.
- --bps / --xdelta: also write <out>.bps / <out>.xdelta (VCDIFF) from the original ROM.
Report: <out>.report.json (provenance, what was written where, strategy per file, moved files).
"""
import json
import sys
import zlib
from pathlib import Path

from kit import patch as X

V = __import__('14_validar_traducao')


def _png(rows_list, path):
    """Tiny PNG preview of glyphs (white on dark), standard library only."""
    import struct
    scale, pad = 4, 2
    h = max(len(r) for r in rows_list) if rows_list else 1
    w = sum(len(r[0]) + pad for r in rows_list) if rows_list else 1
    px = [[(20, 25, 31)] * w for _ in range(h)]
    x0 = 0
    for rows in rows_list:
        top = max(max(v for v in r) for r in rows) or 1
        for y, r in enumerate(rows):
            for x, v in enumerate(r):
                if v:
                    c = 70 + 185 * v // top
                    px[y][x0 + x] = (c, c, c)
        x0 += len(rows[0]) + pad
    raw = b''.join(b'\0' + b''.join(bytes(px[y][x]) * scale for x in range(w)) for y in range(h) for _ in range(scale))

    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xFFFFFFFF)
    Path(path).write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w * scale, h * scale, 8, 2, 0, 0, 0))
                           + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def publish(staged: dict, outs: dict) -> None:
    """Move every staged file to its final name, the report last. All or nothing: on a failure the files this
    call already moved are removed, and the error goes up. Never overwrites: a final name that appeared since the
    start stops the delivery before anything is moved."""
    order = [k for k in outs if k != 'report'] + (['report'] if 'report' in outs else [])
    for k in order:
        if outs[k].exists():
            raise ValueError(f'{outs[k]} appeared during the build: nothing published')
    moved = []
    try:
        for k in order:
            if outs[k].exists():
                raise ValueError(f'{outs[k]} appeared during the build: delivery undone')
            staged[k].replace(outs[k])
            moved.append(outs[k])
    except BaseException:
        for p in moved:
            try:
                p.unlink()
            except OSError:
                pass
        raise


def outputs(out: Path, opt, glyphs) -> dict:
    o = {'rom': out, 'report': out.with_suffix('.report.json')}
    if '--bps' in opt:
        o['bps'] = out.with_suffix('.bps')
    if '--xdelta' in opt:
        o['xdelta'] = out.with_suffix('.xdelta')
    if glyphs:
        o['preview'] = out.with_suffix('.glyphs.png')
    return o


def main():
    import hashlib
    import shutil
    import tempfile
    args = sys.argv[1:]
    opt = {a.split('=', 1)[0]: (a.split('=', 1)[1] if '=' in a else True) for a in args if a.startswith('--')}
    if '--rom' not in opt or '--out' not in opt:
        sys.exit(__doc__)
    rom, out = Path(opt['--rom']), Path(opt['--out'])
    if not rom.is_file():
        sys.exit(f'original ROM not found: {rom}')
    glyphs = '--glyphs' in opt
    outs = outputs(out, opt, glyphs)
    if len({p.resolve() for p in outs.values()}) != len(outs):
        sys.exit('two outputs would have the same name: give --out a name ending in .nds')
    for p in outs.values():
        if p.resolve() == rom.resolve():
            sys.exit(f'refusing to write over the original ROM: {p}')
        if p.exists():
            sys.exit(f'refusing to overwrite {p}: remove it or choose another --out')
    if not out.resolve().parent.is_dir():
        sys.exit(f'output folder does not exist: {out.resolve().parent}')

    def write(build, report, ctx):
        tmp = Path(tempfile.mkdtemp(prefix='.mm2r_build_', dir=out.resolve().parent))
        try:
            original = ctx['rom']
            data = build.result()
            staged = {k: tmp / p.name for k, p in outs.items()}
            staged['rom'].write_bytes(data)
            if staged['rom'].read_bytes() != data:
                raise ValueError('the ROM written to disk differs from the one built')
            checks = dict(rom_written='ok')
            if 'bps' in outs:
                staged['bps'].write_bytes(X.make_bps(original, data))
                if X.apply_bps(original, staged['bps'].read_bytes()) != data:
                    raise ValueError('BPS patch does not reproduce the ROM')
                checks['bps_applies'] = 'ok'
            if 'xdelta' in outs:
                staged['xdelta'].write_bytes(X.make_vcdiff(original, data))
                if X.apply_vcdiff(original, staged['xdelta'].read_bytes()) != data:
                    raise ValueError('VCDIFF patch does not reproduce the ROM')
                checks['xdelta_applies'] = 'ok (built-in decoder)'
            checks['levels'] = ['text', 'structural', 'dry_run', 'build'] + (['patches_verified'] if len(checks) > 1 else [])
            checks['not_checked'] = ['gameplay (only a person playing can confirm it)']
            if 'preview' in outs:
                _png([rows for _, _, rows in ctx['previews']], staged['preview'])
            from comum import proveniencia
            info = dict(_provenance=proveniencia(source_rom_sha256=ctx['source'],
                                                 translation_files=sorted(Path(f).name for f in ctx['sources'])),
                        out=out.name, size=len(data), sha256=hashlib.sha256(data).hexdigest(),
                        crc32=f'{zlib.crc32(data):08X}', original_sha256=hashlib.sha256(original).hexdigest(),
                        checks=checks, glyphs_added=sorted({f'{n}:{c}' for n, c, _ in ctx['previews']}),
                        files=report, rom_report=build.report)
            staged['report'].write_text(json.dumps(info, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
            publish(staged, outs)                    # only now do the final names appear; report last
            print('written:', ', '.join(p.name for p in outs.values()))
            return ['build'] + (['patches_verified'] if ('bps' in outs or 'xdelta' in outs) else [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    n, _ = V.run([a for a in args if not a.startswith('--out') and not a.startswith('--bps')
                  and not a.startswith('--xdelta')], write=write)
    sys.exit(1 if n else 0)


if __name__ == '__main__':
    main()
