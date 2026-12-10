"""Step 15: build the translated ROM and the patches (runs step 14 first; stops on any error).

Usage:
    python -X utf8 -B tools/15_montar_rom.py <translation> --rom=<original.nds> --out=<new.nds>
           [--bps] [--xdelta] [--glyphs=<glyphs.json>] [--allow-suspicious]

- The original ROM is only read. --out must be a NEW file (never the original; an existing file is refused).
- --glyphs: JSON {font file name: {char: {rows, left, width, advance}}} adds glyphs to those fonts
  (e.g. {"LC12.NFTR": {"é": {...}}}); see docs/REINSERTION.md. A preview PNG is written next to --out.
- --bps / --xdelta: also write <out>.bps / <out>.xdelta (VCDIFF) from the original ROM.
Report: <out>.report.json (what was written where, strategy per file, moved files).
"""
import json
import sys
import zlib
from pathlib import Path

from comum import SAIDA
from kit import nftr, patch as X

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


def main():
    args = sys.argv[1:]
    opt = {a.split('=', 1)[0]: (a.split('=', 1)[1] if '=' in a else True) for a in args if a.startswith('--')}
    if '--rom' not in opt or '--out' not in opt:
        sys.exit(__doc__)
    rom, out = Path(opt['--rom']), Path(opt['--out'])
    if out.exists() or out.resolve() == rom.resolve():
        sys.exit(f'refusing to overwrite {out}: choose a new file name')
    glyphs = json.loads(Path(opt['--glyphs']).read_text(encoding='utf-8')) if '--glyphs' in opt else {}

    def write(build, report):
        previews = []
        for font, spec in glyphs.items():
            # a font is either a NitroFS file (rom/...) or a PAK member (pak/...), found by its file name
            path = next((p for p in build.by_path if p.rsplit('/', 1)[-1] == font), None)
            if path:
                key = f'rom/{path}'
            else:
                pak_dir = Path(V.fontes()['pak'])
                hit = next(iter(pak_dir.rglob(font)), None)
                if hit is None:
                    raise ValueError(f'font {font} not found')
                key = 'pak/' + hit.relative_to(pak_dir).as_posix()
            spec2 = {c: dict(g, rows=nftr.parse_rows(g['rows']) if isinstance(g['rows'][0], str) else g['rows'])
                     for c, g in spec.items()}
            build.put(key, nftr.add_glyphs(build.get(key), spec2))
            previews += [g['rows'] for g in spec2.values()]
            report.append(dict(file=key, glyphs_added=list(spec)))
        if previews:
            _png(previews, out.with_suffix('.glyphs.png'))
        data = build.result()
        original = rom.read_bytes()
        out.write_bytes(data)
        info = dict(out=str(out.name), size=len(data), crc32=f'{zlib.crc32(data):08X}', files=report,
                    rom_report=build.report)
        if '--bps' in opt:
            out.with_suffix('.bps').write_bytes(X.make_bps(original, data))
        if '--xdelta' in opt:
            out.with_suffix('.xdelta').write_bytes(X.make_vcdiff(original, data))
        out.with_suffix('.report.json').write_text(json.dumps(info, indent=1, ensure_ascii=False, default=str),
                                                   encoding='utf-8')
        print('written:', out)
    n, _ = V.run([a for a in args if not a.startswith('--out') and not a.startswith('--bps')
                  and not a.startswith('--xdelta')], write=write)
    sys.exit(1 if n else 0)


if __name__ == '__main__':
    main()
