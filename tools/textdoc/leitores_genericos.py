"""Leitores genéricos: formatos que aparecem em muitos jogos. Ponto de partida para os leitores do jogo.

Cada leitor recebe (origem, arquivo, dados) e devolve [Registro]. Lance FormatoInvalido quando os dados não
batem com o formato (o pipeline então trata o arquivo como "sem leitor" e a cobertura mostra o que faltou).
Regra de ouro (MM4): leitor bom usa a ESTRUTURA do arquivo (IDs, ponteiros, tabelas) e devolve a CHAVE estável
de cada texto; varredura solta serve só para provar cobertura, nunca como exportação final.
"""
from __future__ import annotations
import struct
from .registros import Registro
from .alfabetos import contar, plausivel


class FormatoInvalido(Exception):
    pass


def pool_nul(origem, arquivo, dados, categoria='tabelas', codificacao='utf-8', vazios=False):
    """Pool de strings terminadas em NUL, uma após a outra. Chave = índice no pool; deslocamento = byte."""
    out, i, k = [], 0, 0
    while i < len(dados):
        j = dados.find(b'\0', i)
        if j < 0:
            j = len(dados)
        try:
            t = dados[i:j].decode(codificacao)
        except UnicodeDecodeError as e:
            raise FormatoInvalido(f'{arquivo}: byte {i}: {e}')
        if t or vazios:
            out.append(Registro(categoria, origem, arquivo, str(k), t, i))
        k += 1
        i = j + 1
    return out


def tabela_ponteiros(origem, arquivo, dados, inicio_tabela, n, largura=4, endian='<', base=0, categoria='tabelas',
                     codificacao='utf-8', relativo_a=0):
    """Tabela de N ponteiros seguida (ou não) de strings NUL. Ponteiro = base + deslocamento (+relativo_a)."""
    fmt = endian + {2: 'H', 4: 'I'}[largura]
    out = []
    for k in range(n):
        p = struct.unpack_from(fmt, dados, inicio_tabela + k * largura)[0]
        if p == 0:
            continue
        o = p - base + relativo_a
        if not 0 <= o < len(dados):
            raise FormatoInvalido(f'{arquivo}: ponteiro {k} fora do arquivo')
        j = dados.find(b'\0', o)
        out.append(Registro(categoria, origem, arquivo, str(k), dados[o:j if j >= 0 else len(dados)].decode(codificacao), o))
    return out


def texto_simples(origem, arquivo, dados, categoria='texto_simples', codificacao=None):
    """Arquivo de texto comum: uma entrada por linha. Tenta UTF-8 (com/sem BOM), UTF-16 e cp932."""
    for c in ([codificacao] if codificacao else ['utf-8-sig', 'utf-16', 'cp932']):
        try:
            t = dados.decode(c)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise FormatoInvalido(arquivo)
    # deslocamento = byte da linha no arquivo (para a auditoria por intervalos conferir a identidade)
    cod_bytes = {'utf-8-sig': 'utf-8', 'utf-16': 'utf-16-le'}.get(c, c)
    pos = len(dados) - len(t.encode(cod_bytes)) if c in ('utf-8-sig', 'utf-16') else 0   # pula o BOM
    out = []
    for k, linha in enumerate(t.split('\n')):
        texto = linha.rstrip('\r')
        if linha.strip():
            out.append(Registro(categoria, origem, arquivo, str(k + 1), texto, pos,
                                info={'linha': k + 1, 'codificacao': cod_bytes}))
        pos += len((linha + '\n').encode(cod_bytes))
    return out


def strings_c(origem, arquivo, dados, perfil='ja', categoria='executavel', codificacao='utf-8', minimo=2):
    """Strings C (NUL antes e depois) com texto do idioma, em executáveis/overlays. Chave = deslocamento hex.
    Filtro de ruído do MM4: plausível + todo caractere do idioma codificável (cp932 no japonês).
    Uma string de 1 caractere só entra se for kana (ou JIS nível 1, ajuste se precisar)."""
    out, i = [], 0
    n = len(dados)
    while i < n:
        j = dados.find(b'\0', i)
        if j < 0:
            j = n
        if j - i >= 2:
            try:
                t = dados[i:j].decode(codificacao)
            except UnicodeDecodeError:
                t = None
            if t and contar(t, perfil) >= 1 and (plausivel(t, perfil, minimo) or (len(t) <= 2 and contar(t, perfil) == 1 and perfil == 'ja' and 0x3041 <= ord(t[-1]) <= 0x30FA)):
                out.append(Registro(categoria, origem, arquivo, f'0x{i:06X}', t, i))
        i = j + 1
    return out
