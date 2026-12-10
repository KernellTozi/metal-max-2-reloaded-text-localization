"""Volume de texto por categoria: registros, caracteres e bytes (UTF-8) só do texto EXIBIDO.

Tira códigos de controle (regex do jogo) e escapes; ignora entradas vazias (preenchimento de pool — no MM4 a
tradução tinha 85 mil "registros" de .nam contra 18 mil do original só por causa de NULs de preenchimento).
"""
from __future__ import annotations
import collections
import re
from .alfabetos import PERFIS


def volumes(registros, regex_codigos: str | None = None, perfil: str = 'ja', ignorar=('varredura_candidatos',)):
    rx = re.compile(regex_codigos) if regex_codigos else None
    forte = PERFIS[perfil]['forte']
    out = collections.defaultdict(collections.Counter)
    for r in registros:
        if r.get('vale_no_jogo', 'sim') != 'sim' or r['categoria'] in ignorar:
            continue
        v = r['texto'].replace('\0', '').replace('\n', '').replace('\r', '').replace('\t', '')
        if rx:
            v = rx.sub('', v)
        v = v.strip()
        if not v:
            continue
        o = out[r['categoria']]
        o['registros'] += 1
        o['caracteres'] += len(v)
        o['bytes_utf8'] += len(v.encode())
        o['restos_origem'] += len(forte.findall(v))
    return out


def comparar(orig, trad):
    cats = sorted(set(orig) | set(trad), key=lambda c: -orig[c]['caracteres'])
    return [dict(categoria=c, registros=orig[c]['registros'], caracteres_original=orig[c]['caracteres'],
                 caracteres_traducao=trad[c]['caracteres'], bytes_original=orig[c]['bytes_utf8'],
                 bytes_traducao=trad[c]['bytes_utf8'],
                 razao_caracteres=round(trad[c]['caracteres'] / orig[c]['caracteres'], 2) if orig[c]['caracteres'] else None,
                 restos_origem_na_traducao=trad[c]['restos_origem']) for c in cats]
