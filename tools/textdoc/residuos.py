"""Resíduos: o que sobrou do idioma de origem numa tradução, classificado por visibilidade.

Entrada: os registros exportados DA TRADUÇÃO com os mesmos leitores usados no original.
Saída: uma linha por texto que ainda tem caracteres "fortes" do idioma (kana/kanji, hangul…), com
visibilidade ('visivel', 'provavel', 'interno') e o motivo. A pontuação do idioma original não conta.

Regras: lista de (função(registro) -> bool, visibilidade, motivo), testadas em ordem; a primeira que casar vale.
Use REGRAS_PADRAO como base e acrescente as do jogo (arquivos de teste, prefixos de debug, tabelas especiais).
Lição do MM4: a tradução estava "pronta" e mesmo assim sobraram ~1.700 textos visíveis fora dos diálogos
(tabela de nomes de NPC, strings do executável, alcunhas). Rode isto cedo e depois de cada versão montada.
"""
from __future__ import annotations
import collections
import re
from .alfabetos import PERFIS

_DEBUG = re.compile(r'(?i)debug|dummy|test|ダミー|デバッグ|テスト|予備|削除|◆|未定')


def regra(campo: str, regex: str):
    rx = re.compile(regex)
    return lambda r: bool(rx.search(r[campo]))


REGRAS_PADRAO = [
    (regra('categoria', r'^(listas_internas|varredura_candidatos)$'), 'interno', 'lista interna ou ruído da varredura'),
    # Literais de script NÃO são internos por padrão (no MM4 eram quase só depuração, mas isso varia por jogo):
    # o projeto.py do jogo classifica os investigados (depuração, chaves de busca) antes desta regra.
    (regra('categoria', r'^scripts(_nut)?$'), 'provavel', 'literal de script: confirmar se aparece no jogo'),
    (regra('arquivo', r'(?i)test|debug|dummy'), 'interno', 'arquivo de teste/depuração'),
    (lambda r: bool(_DEBUG.search(r['texto'])), 'interno', 'entrada dummy/debug/reserva'),
]


def residuos(registros, perfil: str = 'ja', regras=None, padrao=('visivel', 'texto exibido')):
    forte = PERFIS[perfil]['forte']
    regras = (regras or []) + REGRAS_PADRAO
    out = []
    for r in registros:
        if r.get('vale_no_jogo', 'sim') != 'sim':
            continue
        n = len(forte.findall(r['texto']))
        if not n:
            continue
        vis, motivo = padrao
        for f, v, m in regras:
            if f(r):
                vis, motivo = v, m
                break
        out.append(dict(visibilidade=vis, motivo=motivo, categoria=r['categoria'], origem=r['origem'], arquivo=r['arquivo'],
                        chave=r['chave'], caracteres=n, texto=r['texto'][:300].replace('\n', '\\n').replace('\0', '\\0')))
    ordem = {'visivel': 0, 'provavel': 1, 'interno': 2}
    out.sort(key=lambda x: (ordem.get(x['visibilidade'], 9), x['motivo'], x['arquivo'], x['chave']))
    return out


def resumo(linhas):
    c = collections.defaultdict(collections.Counter)
    for l in linhas:
        k = f"{l['visibilidade']} | {l['motivo']}"
        c[k]['registros'] += 1
        c[k]['caracteres'] += l['caracteres']
    return {k: dict(v) for k, v in c.items()}


def nao_traduzidos_por_chave(original, traducao):
    """Para origem latina (ex.: inglês): textos idênticos ao original na mesma (origem, arquivo, chave)."""
    o = {(r['origem'], r['arquivo'], r['chave']): r['texto'] for r in original}
    return [r for r in traducao if o.get((r['origem'], r['arquivo'], r['chave'])) == r['texto'] and r['texto'].strip()]
