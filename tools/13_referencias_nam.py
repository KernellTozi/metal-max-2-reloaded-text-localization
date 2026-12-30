"""Step 13: find the tables that point INTO each .NAM string pool (needed to grow or shrink translated strings).

A .NAM file is a bare pool of NUL-terminated UTF-16LE strings. Other files hold the position where each string
starts — as a BYTE offset or a CHARACTER (UTF-16 unit) offset, in u16 or u32 fields, in tables of fixed-size
records. If a translation changes a string's length, every later string moves and those tables must be updated.

Method (no guessing from code): for every candidate file (xls data members, ARM9, overlays, Download Play ARM9),
look for runs of fields at a constant stride whose values are ALL string starts of one pool. A run of >= MIN_RUN
consecutive records, with several distinct non-zero values, is reported as a reference table.

Each table is labelled:
  complete      its values are exactly the set of non-empty string starts (every string referenced, nothing else)
  partial       a subset of the starts
The union per pool tells which strings have at least one known reference. Strings with no known reference may
still be used (by an index computed at run time, by script, or not at all): keep them at their offset.

Output: saida/referencias_nam/tabelas.tsv, por_pool.tsv, resumo.json
Usage:  python -X utf8 -B tools/13_referencias_nam.py [pak=folder rom=folder child=folder]
"""
import array
import collections
import json
import struct
import sys
from pathlib import Path

from comum import P, SAIDA, args_fontes, fontes
from textdoc import registros as R
from textdoc.compressao import ncps

MIN_RUN = 6
MIN_DISTINCT = 4
STRIDES = range(2, 258, 2)


def _abrir(p):
    b = p.read_bytes()
    return ncps(b) if b[:4] == b'NCPS' else b


def inicios(pool):
    """Byte offsets where each string starts (after a NUL), and whether it is empty."""
    out, o = [], 0
    while o + 1 < len(pool):
        j = o
        while j + 1 < len(pool) and pool[j:j + 2] != b'\0\0':
            j += 2
        out.append((o, j == o))
        o = j + 2
    return out


def alvos(fs):
    pak, rom, child = Path(fs['pak']), Path(fs['rom']), Path(fs.get('child', ''))
    out = {}
    for d in ('xls/data/pack_data.pak', 'xls/pack_data.pak'):
        for p in sorted((pak / d).glob('*')):
            if not p.name.upper().endswith('.NAM'):
                out[f'pak/{d}/{p.name}'] = _abrir(p)
    out['rom/sys/arm9.bin'] = (rom / 'sys/arm9.bin').read_bytes()
    for p in sorted((rom / 'sys/overlay9').glob('*.bin')):
        out[f'rom/sys/overlay9/{p.name}'] = p.read_bytes()
    if child and (child / 'rom/sys/arm9.bin').exists():
        out['child/rom/sys/arm9.bin'] = (child / 'rom/sys/arm9.bin').read_bytes()
    return out


def corridas(posicoes, valores_de):
    """Maximal arithmetic runs of hit positions: (start, stride, count)."""
    hs = set(posicoes)
    achadas = []
    for p in posicoes:
        for s in STRIDES:
            if p - s in hs or p + s not in hs:
                continue
            n, q = 1, p
            while q + s in hs:
                q += s
                n += 1
            if n >= MIN_RUN:
                vals = [valores_de(p + i * s) for i in range(n)]
                if len({v for v in vals if v}) >= MIN_DISTINCT:
                    achadas.append((p, s, n))
    # drop a run whose positions are all inside another run of a smaller stride
    achadas.sort(key=lambda r: (r[1], -r[2]))
    final, cobertas = [], set()
    for p, s, n in achadas:
        pos = frozenset(range(p, p + s * n, s))
        if pos <= cobertas:
            continue
        final.append((p, s, n))
        cobertas |= pos
    return final


def alvo_de(tgt, t, i):
    """Byte offset in the pool that record i of a table points to."""
    d, p = tgt[t['file']], t['first'] + i * t['stride']
    v = int.from_bytes(d[p:p + (2 if t['width'] == 'u16' else 4)], 'little')
    return v * (2 if t['unit'] == 'char' else 1)


def ajustar(mapa, tgt, pools):
    """Applies projeto.NAM_AJUSTES: fields that the search cannot decide (a small value is a string start in two pools)
    or takes by mistake, decided by looking at the tables. Each one is proved again on the bytes read; bytes that do not
    prove it (another version of the game) leave the result of the search as it was.
      ('add', file, first, count)            the start of a contiguous u16 array: the field before it is 0, its values are
                                             the first string starts of the pool, in order, and a known table goes on;
      ('own', file, first, count, stride)    the head of a table: the program holds its address, every value is a string
                                             start, and a known table of the same stride goes on right after;
      ('drop_last', file, first, count, next, max)  the table has count records: what follows is the start of a u32 list
                                             (a pointer of the program leads to it, its values are small)."""
    feitos = []
    for pool, regras in getattr(P, 'NAM_AJUSTES', {}).items():
        if pool not in mapa:
            continue
        m = mapa[pool]
        cheios = [o for o, vazio in inicios(pools[pool]) if not vazio]
        for tipo, arq, p0, n, *resto in regras:
            d = tgt.get(arq, b'')
            if tipo in ('add', 'own'):
                passo = resto[0] if resto else 2
                val = [int.from_bytes(d[p0 + i * passo:p0 + i * passo + 2], 'little') for i in range(n)]
                segue = next((t for t in m['tables'] if t['file'] == arq and t['stride'] == passo and t['width'] == 'u16'
                              and t['unit'] == 'byte' and t['first'] == p0 + n * passo), None)
                if tipo == 'add':
                    prova = d[p0 - 2:p0] == b'\0\0' and val == cheios[:n]
                else:
                    prova = set(val) <= set(cheios) and (P.EXECUTAVEIS[arq]['base'] + p0).to_bytes(4, 'little') in d
                if not segue or not prova:
                    continue
                segue['first'], segue['count'] = p0, segue['count'] + n
                fora = {f'{arq}@0x{p:X}' for p in range(p0, p0 + n * passo)}      # other bytes of those records too
                for outro in mapa.values():              # decided: no longer disputed by the other pool either
                    outro['ambiguous_fields'] = [a for a in outro['ambiguous_fields'] if a not in fora]
            else:
                prox, maior = resto
                t = next((t for t in m['tables'] if t['file'] == arq and t['first'] == p0 and t['count'] > n), None)
                if t is None or p0 + n * t['stride'] != prox:
                    continue
                base = P.EXECUTAVEIS[arq]['base']
                aponta = (base + prox).to_bytes(4, 'little') in d
                valores = [int.from_bytes(d[prox + 4 * i:prox + 4 * i + 4], 'little') for i in range(16)]
                if not aponta or max(valores) > maior:
                    continue
                t['count'] = n
            feitos.append(f"{pool.rsplit('/', 1)[-1]} {tipo} {arq.rsplit('/', 1)[-1]}@0x{p0:X} x{n}")
    return feitos


def main():
    sub, _ = args_fontes(sys.argv[1:])
    fs = {k: str(v) for k, v in fontes(sub).items()}
    pools = {}
    for d in ('xls/data/pack_data.pak', 'xls/pack_data.pak'):
        for p in sorted((Path(fs['pak']) / d).glob('*.NAM')):
            pools[f'pak/{d}/{p.name}'] = _abrir(p)
    pools.pop('pak/xls/data/pack_data.pak/033_MAP_INFOA.NAM', None)   # ASCII id list, not text
    tgt = alvos(fs)
    u16 = {}
    for nome, b in tgt.items():
        a = array.array('H', b[:len(b) // 2 * 2])
        if sys.byteorder != 'little':
            a.byteswap()
        u16[nome] = a
    tabelas, por_pool = [], []
    for pnome, pool in pools.items():
        st = inicios(pool)
        cheios = {o for o, vazio in st if not vazio}
        todos = {o for o, _ in st}
        ref = set()
        # Fixed-width pool (every non-empty string the same length): any value on that grid matches, so a match
        # proves nothing. Such pools are treated as fixed slots (keep each string inside its slot).
        nz_st = sorted(cheios)
        largura_fixa = len(nz_st) > 2 and len({b - a for a, b in zip(nz_st, nz_st[1:])}) == 1
        for unidade, div in (('byte', 1), ('char', 2)):
            alvo_vals = {o // div for o in todos} - {0}
            if len(alvo_vals) < MIN_DISTINCT:
                continue
            for tnome, a in u16.items():
                hits = [i * 2 for i, v in enumerate(a) if v in alvo_vals]
                # value 0 (first string) is a legal reference: allow it inside a run
                zeros = {i * 2 for i, v in enumerate(a) if v == 0} if 0 in {o // div for o in todos} else set()
                pos = sorted(set(hits) | zeros)
                if len(hits) < MIN_RUN:
                    continue
                for p0, s, n in corridas(pos, lambda q: a[q // 2]):
                    # zeros are legal inside a table (first string) but padding at its ends: trim them, or the
                    # run spills over the bytes next to the table (seen in overlay 6, after BTL_ACT_MSG's table)
                    while n and a[p0 // 2] == 0:
                        p0 += s
                        n -= 1
                    while n and a[(p0 + (n - 1) * s) // 2] == 0:
                        n -= 1
                    if n < MIN_RUN:
                        continue
                    vals = [a[(p0 + i * s) // 2] for i in range(n)]
                    if sum(1 for v in vals if v) < MIN_RUN:
                        continue
                    largura = 'u32' if all(p0 + i * s + 3 < len(a) * 2 and a[(p0 + i * s) // 2 + 1] == 0 for i in range(n)) and s >= 4 else 'u16'
                    bytes_ref = {v * div for v in vals}
                    tipo = 'complete' if (bytes_ref - {0}) == (cheios - {0}) else 'partial'
                    nz = [v for v in vals if v]
                    difs = {b - a for a, b in zip(nz, nz[1:])}
                    # A sequential counter sampled every k records also forms an arithmetic progression: if the
                    # pool's strings all have the same length, that matches by chance (seen in ITEMLIST.ARR).
                    aritm = len(difs) == 1 and s > 2
                    forte = not aritm and not largura_fixa and (tipo == 'complete' or len(set(nz)) >= max(8, 0.3 * len(cheios)))
                    tabelas.append(dict(pool=pnome, arquivo=tnome, inicio=f'0x{p0:X}', passo=s, registros=n,
                                        campo_no_registro=f'0x{p0 % s:X}' if s > 2 else '0x0', largura=largura,
                                        unidade=unidade, valores_distintos=len(set(vals)),
                                        strings_referenciadas=len(bytes_ref & cheios), tipo=tipo,
                                        forca='forte' if forte else ('progressao_aritmetica' if aritm else
                                                                     'pool_largura_fixa' if largura_fixa else 'fraca')))
                    if forte and tnome.startswith('child/'):
                        # The Download Play child ROM has copies of some tables but NOT the .NAM pools
                        # (checked: no pool is embedded in its ARM9). Reported, never applied.
                        tabelas[-1]['forca'] = forte = 'outro_programa'
                    if forte == True:
                        ref |= bytes_ref & todos
        por_pool.append(dict(pool=pnome, strings=len(st), nao_vazias=len(cheios),
                             com_referencia_conhecida=len(ref & cheios),
                             sem_referencia_conhecida=len(cheios - ref), largura_fixa=largura_fixa,
                             tabelas=sum(1 for t in tabelas if t['pool'] == pnome and t['forca'] == 'forte')))
    # Redundant runs: a run whose positions mostly coincide with a complete table of the same pool/file is the
    # same table seen at another stride (or extra fields whose few values happen to be string starts).
    def posicoes(t):
        p0, s = int(t['inicio'], 16), t['passo']
        return set(range(p0, p0 + s * t['registros'], s))
    completas = collections.defaultdict(set)
    for t in [t for t in tabelas if t['forca'] == 'forte' and t['tipo'] == 'complete']:
        completas[t['pool'], t['arquivo']] |= posicoes(t)
    for t in tabelas:
        if t['forca'] == 'forte' and t['tipo'] != 'complete':
            pos = posicoes(t)
            if len(pos & completas[t['pool'], t['arquivo']]) * 2 >= len(pos):
                t['forca'] = 'redundante'
    # Two strong tables of DIFFERENT pools in the same file that run into each other. Seen in the ARM9 (adjacent
    # u16 arrays share their boundary field, because a small value is a string start in both pools) and in overlay
    # 6 (an array runs into the first record of the next table). A field taken by mistake would be rewritten when
    # its pool changes and corrupt the other table, while a field left out is never touched: so every disputed
    # field is dropped from BOTH tables. Disputed = the same field in both, or (different strides) a field inside
    # the other table's span. Tables of equal stride whose fields interleave (two fields of one record) are fine.
    # Both pools are marked: their writer keeps every old slot and never repacks, so a dropped field still points
    # at valid text.
    ambiguos = collections.defaultdict(list)
    fortes_l = [t for t in tabelas if t['forca'] == 'forte']
    for t in fortes_l:
        t['_fora'] = set()
    def campos(t):
        p0, st = int(t['inicio'], 16), t['passo']
        return [f for f in range(p0, p0 + st * t['registros'], st) if f not in t['_fora']]
    def faixa(t):
        p0 = int(t['inicio'], 16)
        return p0, p0 + t['passo'] * (t['registros'] - 1) + 2
    def alvo(t, f):
        return u16[t['arquivo']][f // 2] * (2 if t['unidade'] == 'char' else 1)
    for i, a in enumerate(fortes_l):
        for b in fortes_l[i + 1:]:
            if a['arquivo'] != b['arquivo'] or a['pool'] == b['pool']:
                continue
            (a0, a1), (b0, b1) = faixa(a), faixa(b)
            if not (a0 < b1 and b0 < a1):
                continue
            if a['passo'] == b['passo']:
                disputa = [(t, f) for f in set(campos(a)) & set(campos(b)) for t in (a, b)]
            else:
                disputa = [(a, f) for f in campos(a) if b0 <= f < b1] + [(b, f) for f in campos(b) if a0 <= f < a1]
            for t, f in disputa:
                t['_fora'].add(f)
                ambiguos[t['pool']].append(f"{t['arquivo']}@0x{f:X}")
    # referenced strings recomputed from the final tables
    for x in por_pool:
        st = {o for o, vazio in inicios(pools[x['pool']]) if not vazio}
        ref = {alvo(t, f) for t in fortes_l if t['pool'] == x['pool'] for f in campos(t)}
        ambiguos[x['pool']] = sorted(set(ambiguos[x['pool']]))
        x['com_referencia_conhecida'] = len(ref & st)
        x['sem_referencia_conhecida'] = len(st - ref)
        x['campos_ambiguos'] = len(ambiguos[x['pool']])
    # machine-readable map for the rebuild tools (no text): every field position of every strong table
    mapa = {}
    for x in por_pool:
        mapa[x['pool']] = dict(strings=x['strings'], non_empty=x['nao_vazias'], referenced=x['com_referencia_conhecida'],
                               fixed_width=x['largura_fixa'], tables=[], ambiguous_fields=ambiguos[x['pool']])
    for t in tabelas:
        if t['forca'] != 'forte':
            continue
        # one entry per unbroken run of kept fields (dropped fields split a table)
        p0, st = int(t['inicio'], 16), t['passo']
        segs, cur = [], []
        for k in range(t['registros']):
            f = p0 + k * st
            if f in t['_fora']:
                if cur:
                    segs.append(cur)
                cur = []
            else:
                cur.append(f)
        if cur:
            segs.append(cur)
        for seg in segs:
            mapa[t['pool']]['tables'].append(dict(file=t['arquivo'], first=seg[0], stride=st, count=len(seg),
                                                  width=t['largura'], unit=t['unidade'], kind=t['tipo']))
        t['campos_descartados'] = len(t['_fora'])
    ajustes = ajustar(mapa, tgt, pools)
    for x in por_pool:
        campos_ = {alvo_de(tgt, t, i) for t in mapa[x['pool']]['tables'] for i in range(t['count'])}
        st = {o for o, vazio in inicios(pools[x['pool']]) if not vazio}
        m = mapa[x['pool']]
        x['com_referencia_conhecida'] = m['referenced'] = len(campos_ & st)
        x['sem_referencia_conhecida'] = len(st - campos_)
        x['campos_ambiguos'] = len(m['ambiguous_fields'])
        ambiguos[x['pool']] = m['ambiguous_fields']
    out = SAIDA / 'referencias_nam'
    out.mkdir(parents=True, exist_ok=True)
    for x in por_pool:
        m = mapa[x['pool']]
        x['tabelas'] = len(m['tables'])
        # largest pool the known fields can address (the last string must START below the limit)
        lim = [(0xFFFF if t['width'] == 'u16' else 0xFFFFFFFF) * (1 if t['unit'] == 'byte' else 2) for t in m['tables']]
        m['max_string_start'] = x['maior_inicio_enderecavel'] = min(lim) if lim else ''
        x['tamanho_atual'] = m['size'] = len(pools[x['pool']])
    from comum import proveniencia, gravar_json
    prov = proveniencia(fs)
    (out / 'nam_references.json').write_text(json.dumps(dict(_meta=prov, **mapa), indent=1), encoding='utf-8')
    for t in tabelas:
        t.pop('_fora', None)
        t.setdefault('campos_descartados', 0)
    fortes = [t for t in tabelas if t['forca'] == 'forte']
    R.gravar(out / 'tabelas.tsv', fortes, campos=list(tabelas[0]) if tabelas else ['pool'])
    R.gravar(out / 'candidatos_fracos.tsv', [t for t in tabelas if t['forca'] != 'forte'],
             campos=list(tabelas[0]) if tabelas else ['pool'])
    R.gravar(out / 'por_pool.tsv', por_pool, campos=list(por_pool[0]))
    res = dict(pools=len(pools), tabelas_fortes=len(fortes), candidatos_fracos=len(tabelas) - len(fortes),
               strings_nao_vazias=sum(x['nao_vazias'] for x in por_pool),
               com_referencia=sum(x['com_referencia_conhecida'] for x in por_pool))
    gravar_json(out / 'resumo.json', res, prov)
    print(json.dumps(res))
    for a in ajustes:
        print('decided from the structure of the tables:', a)
    for x in por_pool:
        print(f"{x['pool'].rsplit('/', 1)[-1]:28} {x['nao_vazias']:5} strings  {x['com_referencia_conhecida']:5} referenced  {x['tabelas']} tables"
              + (f"  ambiguous: {ambiguos[x['pool']]}" if ambiguos[x['pool']] else ''))


if __name__ == '__main__':
    main()
