"""Step 17: export the game's images to PNG, edit them, and rebuild the game files from the edited PNGs.

Usage (keys are extraction paths, like the 'arquivo' column of data/texturas_com_texto.tsv with its folder):
    python -X utf8 -B tools/17_graficos.py export <key or glob> [<key or glob>...] --to=<folder>
    python -X utf8 -B tools/17_graficos.py export --list=data/texturas_com_texto.tsv --to=<folder>   (batch)
    python -X utf8 -B tools/17_graficos.py import <folder> --to=<new folder> [--nearest]
    python -X utf8 -B tools/17_graficos.py check <folder>
Then build:   tools/15_montar_rom.py <translation> --rom=... --out=... --files=<new folder>

export writes, per image, <key>.png and <key>.json (what it is, where it came from, how to put it back):
- TEX: one PNG of the whole texture memory (frames stacked). Palette formats (4/16/256 colours) are indexed PNGs
  with the texture palette, so editors keep exact colours; A3I5/A5I3/4x4/direct colour are RGBA PNGs.
  <key>.pal (JASC palette) holds the palette; edit it to change colours.
- NSCR: the screen drawn with its tile set (NCGR) and palette (NCLR) of the same package, as an indexed PNG with
  the full palette. The pairing is by file name (the same rule as the contact sheets): check it in the .json and
  correct 'ncgr'/'nclr' there if a screen looks wrong.
- NCGR without a screen: a tile sheet (32 tiles per row). NCLR: <key>.pal.
import rebuilds every file whose PNG/.pal changed, into --to (mirroring the keys), and checks the result:
- sizes never change (a texture keeps its size and format; a screen keeps its size);
- unchanged pixels keep their stored values; new pixels must use palette colours (--nearest picks the closest);
- screens: changed 8x8 cells reuse existing tiles (with flips) or get new tiles appended to the NCGR; all screens of
  the same tile set are rebuilt together; appending is refused when a screen uses tile numbers past the end of its
  tile set (another tile set follows it in video memory). Whether a larger NCGR still fits the game's video memory is
  NOT verified: check it in game;
- every rebuilt file is decoded again and compared with the PNG; report: <to>/graphics_report.json.
Never publish the exported or edited images: they are the game's artwork.
"""
import fnmatch
import hashlib
import json
import sys
from pathlib import Path

from comum import fontes, manifesto, proveniencia
from kit import gfx, png

KINDS = {'.TEX': 'tex', '.NSCR': 'nscr', '.NCGR': 'ncgr', '.NCLR': 'nclr'}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read_key(fs, key):
    origem, rel = key.split('/', 1)
    p = Path(fs[origem]) / rel
    if not p.is_file():
        raise FileNotFoundError(f'{key}: not in the extracted folders')
    return p.read_bytes()


def all_keys(fs):
    for origem, pasta in fs.items():
        for p in sorted(Path(pasta).rglob('*')):
            if p.is_file() and p.suffix.upper() in KINDS:
                yield f'{origem}/{p.relative_to(pasta).as_posix()}'


def similar(name, candidates):
    """Same rule as the contact sheets: longest common name prefix, then the nearest member number."""
    if not candidates:
        return None
    base = name.split('_', 1)[-1].rsplit('.', 1)[0]
    idx = int(name.split('_', 1)[0]) if name.split('_', 1)[0].isdigit() else 0

    def score(c):
        b = c.split('_', 1)[-1].rsplit('.', 1)[0]
        k = 0
        while k < min(len(b), len(base)) and b[k] == base[k]:
            k += 1
        n = int(c.split('_', 1)[0]) if c.split('_', 1)[0].isdigit() else 0
        return -k, abs(n - idx)
    return min(candidates, key=score)


def siblings(fs, key, ext):
    folder = key.rsplit('/', 1)[0]
    origem, rel = folder.split('/', 1)
    return sorted(p.name for p in (Path(fs[origem]) / rel).iterdir() if p.suffix.upper() == ext)


def write_pal(path, colors):
    Path(path).write_text('JASC-PAL\n0100\n%d\n' % len(colors) + ''.join('%d %d %d\n' % c[:3] for c in colors),
                          encoding='ascii')


def read_pal(path):
    ls = Path(path).read_text(encoding='ascii').split()
    if ls[:2] != ['JASC-PAL', '0100']:
        raise ValueError(f'{path}: not a JASC-PAL file')
    n = int(ls[2])
    v = [int(x) for x in ls[3:3 + 3 * n]]
    return [(v[3 * i], v[3 * i + 1], v[3 * i + 2], 255) for i in range(n)]


def out_path(to, key, suffix):
    p = Path(to) / (key + suffix)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


# ------------------------------------------------------------------------------------------------------ export
def export_one(fs, key, to, src_id):
    data = read_key(fs, key)
    kind = KINDS[Path(key).suffix.upper()]
    meta = dict(key=key, kind=kind, source_file_sha256=sha(data), source_rom_sha256=src_id)
    if kind == 'tex':
        t = gfx.Tex(data)
        rgba, vals = t.decode()
        meta.update(format=t.fmt, width=t.width, height=t.height, color0_transparent=t.color0_transparent,
                    png='indexed' if t.fmt in (2, 3, 4) else 'rgba')
        if t.fmt in (2, 3, 4):
            pal = t.palette[:1 << gfx.BPP[t.fmt]]
            pal = pal + [(0, 0, 0, 255)] * ((1 << gfx.BPP[t.fmt]) - len(pal))
            if t.color0_transparent:
                pal[0] = pal[0][:3] + (0,)
            png.write_indexed(out_path(to, key, '.png'), t.width, t.height, vals, pal)
        else:
            png.write_rgba(out_path(to, key, '.png'), t.width, t.height, rgba)
        write_pal(out_path(to, key, '.pal'), t.palette)
    elif kind == 'nclr':
        write_pal(out_path(to, key, '.pal'), gfx.Nclr(data).colors)
    elif kind in ('nscr', 'ncgr'):
        name = key.rsplit('/', 1)[1]
        folder = key.rsplit('/', 1)[0]
        g = name if kind == 'ncgr' else similar(name, siblings(fs, key, '.NCGR'))
        c = similar(name, siblings(fs, key, '.NCLR'))
        if not g or not c:
            raise ValueError(f'{key}: no NCGR/NCLR in the same package')
        ncgr = gfx.Ncgr(read_key(fs, f'{folder}/{g}'))
        colors = gfx.Nclr(read_key(fs, f'{folder}/{c}')).colors
        pal = colors[:256] + [(0, 0, 0, 255)] * (256 - min(256, len(colors)))
        pal = [(p[:3] + (0,)) if (k % 16 == 0 if ncgr.bpp == 4 else k == 0) else p for k, p in enumerate(pal)]
        meta.update(ncgr=f'{folder}/{g}', nclr=f'{folder}/{c}', bpp=ncgr.bpp, pairing='by file name (check it)')
        if kind == 'nscr':
            s = gfx.Nscr(data)
            rgba, idx = gfx.render_screen(ncgr, colors, s)
            meta.update(width=s.w, height=s.h, affine=s.affine, png='indexed')
            png.write_indexed(out_path(to, key, '.png'), s.w, s.h, idx, pal)
        else:
            w, h, rgba, idx = gfx.render_tiles(ncgr, colors)
            meta.update(width=w, height=h, tiles=len(ncgr.tiles), png='indexed', sheet_columns=32)
            png.write_indexed(out_path(to, key, '.png'), w, h, idx, pal)
    out_path(to, key, '.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    return meta


def cmd_export(args, opt):
    fs = fontes()
    to = Path(opt.get('--to') or sys.exit('give --to=<folder>'))
    src = manifesto(fs).get('rom_sha256')
    keys = list(all_keys(fs))
    wanted = []
    if '--list' in opt:
        import csv
        with open(opt['--list'], encoding='utf-8-sig', newline='') as f:
            for r in csv.DictReader(f, delimiter='\t'):
                for m in (r.get('membro') or r.get('member') or r.get('arquivo') or '').split(','):
                    m = m.strip().rstrip(' …')
                    if m:
                        pak = r.get('pak', '')
                        wanted += [k for k in keys if k.endswith(f'{pak}/{m}')]
    for a in args:
        wanted += [k for k in keys if fnmatch.fnmatch(k, a)]
    wanted = list(dict.fromkeys(wanted))
    if not wanted:
        sys.exit('nothing matched')
    ok, errs = 0, []
    for k in wanted:
        try:
            export_one(fs, k, to, src)
            ok += 1
        except (ValueError, KeyError, FileNotFoundError) as e:
            errs.append(f'{k}: {e}')
    print(f'{ok} exported to {to}', *errs, sep='\n')
    return 1 if errs else 0


# ------------------------------------------------------------------------------------------------------ import
def load_png(path, meta):
    im = png.read(path)
    if (im.width, im.height) != (meta['width'], meta['height']):
        raise ValueError(f'{path}: {im.width}x{im.height}, must stay {meta["width"]}x{meta["height"]}')
    if meta['kind'] in ('nscr', 'ncgr'):
        # a transparent pixel has no colour: the PNG palette keeps one for it, gfx.render_* gives (0, 0, 0, 0)
        im.rgba = [c if c[3] >= 128 else (0, 0, 0, 0) for c in im.rgba]
    return im


def by_index(t, im, pal):
    """True when the PNG still has the palette of the texture, in its order: then its indices are what the artist drew,
    also where two entries have the same colour (a transparent black and an opaque one). An editor that reordered the
    palette or saved RGBA gives False, and the colours are matched instead."""
    if im.indices is None or t.fmt not in (2, 3, 4):
        return False
    own = [c[:3] for c in t.palette][:1 << gfx.BPP[t.fmt]]
    if pal is not None and [c[:3] for c in pal][:len(own)] != own:
        return False
    has = [c[:3] for c in im.palette][:len(own)]
    return has == own[:len(has)] and max(im.indices) < len(own)


def cmd_import(args, opt, check_only=False):
    fs = fontes()
    src = Path(args[0]) if args else sys.exit(__doc__)
    to = None if check_only else Path(opt.get('--to') or sys.exit('give --to=<new folder>'))
    if to is not None and to.exists() and any(to.iterdir()):
        sys.exit(f'{to} is not empty: give a new folder')
    nearest = '--nearest' in opt
    rom_id = manifesto(fs).get('rom_sha256')
    report, out_files, problems = [], {}, []
    metas = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(src.rglob('*.json'))
             if p.name != 'graphics_report.json']
    screens_by_ncgr = {}
    for meta in metas:
        key = meta['key']
        base = src / key
        try:
            data = read_key(fs, key)
            if sha(data) != meta['source_file_sha256']:
                raise ValueError('the extracted file differs from the one exported (other ROM or extraction)')
            if meta.get('source_rom_sha256') and rom_id and meta['source_rom_sha256'] != rom_id:
                raise ValueError('exported from another ROM')
            kind = meta['kind']
            if kind == 'tex':
                t = gfx.Tex(data)
                pal = read_pal(base.with_name(base.name + '.pal')) if base.with_name(base.name + '.pal').exists() else None
                im = load_png(base.with_name(base.name + '.png'), meta)
                old, old_idx = t.decode()
                # the file's own palette, in the same order: the indices of the PNG say more than its colours
                if by_index(t, im, pal):
                    if list(im.indices) == list(old_idx):
                        continue
                    t.encode_indices(im.indices)
                    built = t.build()
                    if list(gfx.Tex(built).decode()[1]) != list(im.indices):
                        raise ValueError('readback differs')
                    out_files[key] = built
                    report.append(dict(key=key, kind='tex', format=meta['format'], changed=True, by='palette index',
                                       approximate_pixels=0))
                    continue
                if im.rgba == old and (pal is None or [c[:3] for c in pal] == [c[:3] for c in t.palette]):
                    continue
                newpal = pal if pal is not None and [c[:3] for c in pal] != [c[:3] for c in t.palette] else None
                rgba = im.rgba
                t.encode(rgba, nearest=nearest, palette=newpal)
                built = t.build()
                back, _ = gfx.Tex(built).decode()
                diff = sum(1 for a, b in zip(back, rgba) if a != b and not (a[3] == 0 and b[3] < 128))
                if diff and newpal is None:
                    (problems if not nearest else report).append(dict(key=key, approximate_pixels=diff))
                out_files[key] = built
                report.append(dict(key=key, kind='tex', format=meta['format'], changed=True,
                                   approximate_pixels=diff))
            elif kind == 'nclr':
                n = gfx.Nclr(data)
                pal = read_pal(base.with_name(base.name + '.pal'))
                if [c[:3] for c in pal] != [c[:3] for c in n.colors]:
                    n.set_colors(pal)
                    out_files[key] = n.build()
                    report.append(dict(key=key, kind='nclr', changed=True))
            elif kind == 'nscr':
                screens_by_ncgr.setdefault((meta['ncgr'], meta['nclr']), []).append((meta, data))
            elif kind == 'ncgr':
                im = load_png(base.with_name(base.name + '.png'), meta)
                n = gfx.Ncgr(data)
                colors = gfx.Nclr(read_key(fs, meta['nclr'])).colors
                _, _, old, _ = gfx.render_tiles(n, colors)
                if im.rgba != old:
                    gfx.import_tiles(n, colors, im.rgba, meta['width'], nearest=nearest)
                    out_files[key] = n.build()
                    report.append(dict(key=key, kind='ncgr sheet', changed=True))
        except (ValueError, KeyError, FileNotFoundError) as e:
            problems.append(dict(key=key, error=str(e)))
    for (gkey, ckey), group in screens_by_ncgr.items():
        try:
            ncgr = gfx.Ncgr(out_files.get(gkey) or read_key(fs, gkey))
            colors = gfx.Nclr(out_files.get(ckey) or read_key(fs, ckey)).colors
            # whether a screen was edited is decided against what was exported, not against an edited sheet or palette
            ncgr0, colors0 = gfx.Ncgr(read_key(fs, gkey)), gfx.Nclr(read_key(fs, ckey)).colors
            # every screen of the package paired with this tile set, edited or not (for the past-the-end check)
            folder = gkey.rsplit('/', 1)[0]
            all_scr = [f'{folder}/{s}' for s in siblings(fs, gkey, '.NSCR')
                       if similar(s, siblings(fs, gkey, '.NCGR')) == gkey.rsplit('/', 1)[1]]
            edited = {m['key']: m for m, _ in group}
            objs, keys = [], []
            for sk in sorted(set(all_scr) | set(edited)):
                s = gfx.Nscr(read_key(fs, sk))
                new = None
                if sk in edited:
                    im = load_png(src / (sk + '.png'), edited[sk])
                    if im.rgba != gfx.render_screen(ncgr0, colors0, s)[0]:
                        if gkey in out_files:
                            raise ValueError(f'the tile sheet and the screen {sk} were both edited: edit only one of them')
                        new = im.rgba
                objs.append((s, new))
                keys.append(sk)
            if not any(n is not None for _, n in objs):
                continue
            r = gfx.import_screens(ncgr, colors, objs, nearest=nearest)
            gbytes = ncgr.build()
            ncgr2 = gfx.Ncgr(gbytes)
            for (s, new), sk in zip(objs, keys):
                if new is None:
                    continue
                sb = s.build()
                back, _ = gfx.render_screen(ncgr2, colors, gfx.Nscr(sb))
                diff = sum(1 for a, b in zip(back, new) if a != b and not (a[3] == 0 and b[3] < 128))
                out_files[sk] = sb
                report.append(dict(key=sk, kind='nscr', changed=True, approximate_pixels=diff))
            if r['tiles_after'] != r['tiles_before']:
                out_files[gkey] = gbytes
            report.append(dict(key=gkey, kind='ncgr', **r,
                               note='NCGR grew: video memory room not verified (check in game)'
                               if r['tiles_after'] > r['tiles_before'] else ''))
        except (ValueError, KeyError, FileNotFoundError) as e:
            problems.append(dict(key=gkey, error=str(e)))
    summary = dict(files_rebuilt=len(out_files), problems=problems, files=report)
    if check_only or problems:
        print(json.dumps(summary, indent=1)[:4000])
        return 1 if problems else 0
    to.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for k, b in out_files.items():
        p = to / k
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b)
        manifest[k] = dict(original_sha256=sha(read_key(fs, k)), new_sha256=sha(b), size=len(b))
    (to / 'files_manifest.json').write_text(json.dumps(dict(_provenance=proveniencia(fs), files=manifest), indent=1),
                                            encoding='utf-8')
    (to / 'graphics_report.json').write_text(json.dumps(summary, indent=1), encoding='utf-8')
    print(f'{len(out_files)} files rebuilt in {to}')
    return 0


def main():
    args = sys.argv[1:]
    opt = {a.split('=', 1)[0]: (a.split('=', 1)[1] if '=' in a else True) for a in args if a.startswith('--')}
    pos = [a for a in args if not a.startswith('--')]
    if not pos:
        sys.exit(__doc__)
    cmd, rest = pos[0], pos[1:]
    if cmd == 'export':
        sys.exit(cmd_export(rest, opt))
    if cmd in ('import', 'check'):
        sys.exit(cmd_import(rest, opt, check_only=cmd == 'check'))
    sys.exit(__doc__)


if __name__ == '__main__':
    main()
