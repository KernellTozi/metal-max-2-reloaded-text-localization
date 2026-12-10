"""Busca relativa: acha texto numa codificação desconhecida.

Ideia clássica do ROM hacking: quase todo jogo antigo põe as letras em ordem (A, B, C… ou あ, い, う…), mesmo que
não seja ASCII. Então a DIFERENÇA entre os bytes de uma palavra conhecida é a mesma da diferença entre as letras.
Procure uma palavra que você vê na tela (de preferência com 5+ letras) e descubra onde o texto está e qual é o
"deslocamento" da tabela. Depois, monte o .tbl e use varredura.tabela().
"""
from __future__ import annotations

LATINO_MAIUSC = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
LATINO_MINUSC = 'abcdefghijklmnopqrstuvwxyz'
# ordem gojūon (a mais comum nas tabelas de jogos japoneses); muitos jogos usam a ordem do Unicode/JIS (あぃいぅう…)
HIRAGANA_GOJUON = 'あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをん'
KATAKANA_GOJUON = 'アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲン'
HIRAGANA_JIS = ''.join(chr(c) for c in range(0x3041, 0x3094))
KATAKANA_JIS = ''.join(chr(c) for c in range(0x30A1, 0x30F5))


def buscar(dados: bytes, palavra: str, ordem: str = LATINO_MAIUSC, largura: int = 1, endian: str = 'big',
           maximo: int = 200):
    """[(deslocamento, base)] onde a palavra aparece com as mesmas diferenças.
    base = valor do byte que representa ordem[0] naquele lugar (para montar a tabela).
    largura=2 para jogos de caracteres de 2 bytes."""
    idx = [ordem.index(c) for c in palavra]
    dif = [b - a for a, b in zip(idx, idx[1:])]
    passo = largura
    n = len(palavra)
    out = []
    lim = len(dados) - n * passo
    for o in range(0, lim + 1):
        vals = [int.from_bytes(dados[o + i * passo:o + (i + 1) * passo], endian) for i in range(n)]
        if all(vals[i + 1] - vals[i] == dif[i] for i in range(n - 1)):
            out.append((o, vals[0] - idx[0]))
            if len(out) >= maximo:
                break
    return out


def tabela_sugerida(base: int, ordem: str = LATINO_MAIUSC, largura: int = 1, endian: str = 'big') -> str:
    """Texto de um .tbl inicial ('HEX=letra') a partir da base achada. Confira e complete à mão."""
    linhas = []
    for i, c in enumerate(ordem):
        v = base + i
        if v < 0:
            continue
        linhas.append(f"{v.to_bytes(largura, endian).hex().upper()}={c}")
    return '\n'.join(linhas)
