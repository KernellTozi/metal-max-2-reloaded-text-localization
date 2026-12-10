"""Ponteiros: quem aponta para uma string?

Serve para duas coisas:
1. Descobrir a tabela que indexa um bloco de texto (formato desconhecido).
2. Saber se uma string do executável AINDA É USADA. Uma tradução que move a string para outro lugar deixa a
   antiga sem referência; uma string com referência e ainda no idioma original é resíduo provavelmente visível.
   (No MM4 PT-BR: 302 strings japonesas referenciadas, 159 de jogo; 539 sem referência, inofensivas.)

Bases comuns (endereço virtual = base + deslocamento no arquivo): veja PLATAFORMAS.md do método.
Exemplos: 3DS .code 0x00100000; DS ARM9 0x02000000 (varia: leia o cabeçalho); GBA ROM 0x08000000; PS1 EXE
0x80010000 - 0x800 (cabeçalho); PS2 ELF: use os segmentos do ELF.
"""
from __future__ import annotations
import collections
import struct


def indice(dados: bytes, base: int = 0, largura: int = 4, endian: str = '<', passo: int | None = None,
           limite: int | None = None) -> dict[int, list[int]]:
    """{deslocamento apontado: [posições do ponteiro]} para todo valor v com base <= v < base + limite.
    passo: alinhamento dos ponteiros (padrão = largura)."""
    passo = passo or largura
    limite = limite if limite is not None else len(dados)
    fmt = {2: 'H', 4: 'I', 8: 'Q'}[largura]
    out = collections.defaultdict(list)
    n = (len(dados) - largura) // passo + 1
    if passo == largura:
        vals = struct.unpack_from(f'{endian}{n}{fmt}', dados[:n * largura])
        for i, v in enumerate(vals):
            if base <= v < base + limite:
                out[v - base].append(i * passo)
    else:
        for i in range(n):
            v = struct.unpack_from(f'{endian}{fmt}', dados, i * passo)[0]
            if base <= v < base + limite:
                out[v - base].append(i * passo)
    return out


def referenciados(dados: bytes, alvos, **kw) -> dict[int, list[int]]:
    """Só os alvos (deslocamentos) que têm pelo menos um ponteiro."""
    idx = indice(dados, **kw)
    return {a: idx[a] for a in alvos if a in idx}


def achar_tabela(dados: bytes, inicios: list[int], base: int = 0, largura: int = 4, endian: str = '<',
                 relativo_a: int | None = None):
    """Dado o início de várias strings conhecidas, procura onde os ponteiros para elas estão em sequência.
    relativo_a: se a tabela guarda deslocamentos relativos a algum ponto (ex.: início do bloco de texto)."""
    fmt = {2: 'H', 4: 'I'}[largura]
    alvos = {(s - (relativo_a or 0)) + base: s for s in inicios}
    achados = collections.Counter()
    for o in range(0, len(dados) - largura + 1):
        v = struct.unpack_from(f'{endian}{fmt}', dados, o)[0]
        if v in alvos:
            achados[o % largura, o // 256] += 1
    return achados.most_common(10)
