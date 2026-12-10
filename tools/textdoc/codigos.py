r"""Censo de códigos de controle: cada forma distinta, quantas vezes aparece, em quantos textos, em quais categorias,
e exemplos (por referência arquivo#chave, para não publicar texto).

O regex é do jogo. Exemplos:
  MM4 (3DS):  r"\$![?!]\([^()]*\)|\$\?[sm]\([^()]*\)|[$@][A-Za-z0-9_]+(?:\([^()]*\))?|%(?:\d+\$)?[-+#0 .0-9*]*[diufxXs%]"
  Tags entre colchetes/chaves: r"\[[A-Z_]+(?::[^\]]*)?\]|\{[^}]*\}"
  Códigos de tabela (.tbl) já decodificados como <XX>: r"<[0-9A-F]{2}(?: [0-9A-F]{2})*>"
Lição do MM4: alguns códigos têm ARGUMENTO EXIBIDO (escolhas $WSB(Sim,Não)) e outros têm argumento que é CHAVE
($!?(nome) = CRC para uma tabela de nomes). Documente qual é qual: errar isso deixa texto sem traduzir.
"""
from __future__ import annotations
import collections
import re


def censo(registros, regex: str, familia: str = r'^([$@%\[{<]?[!?A-Za-z_]*)', exemplos: int = 3):
    rx, fam = re.compile(regex), re.compile(familia)
    oc, regs, cats, ex = collections.Counter(), collections.Counter(), collections.defaultdict(set), collections.defaultdict(list)
    for r in registros:
        t = r['texto'] if isinstance(r, dict) else r.texto
        achados = rx.findall(t)
        for c in set(achados):
            regs[c] += 1
            cats[c].add(r['categoria'] if isinstance(r, dict) else r.categoria)
            if len(ex[c]) < exemplos:
                a = r['arquivo'] if isinstance(r, dict) else r.arquivo
                k = r['chave'] if isinstance(r, dict) else r.chave
                ex[c].append(f'{a}#{k}')
        for c in achados:
            oc[c] += 1
    out = []
    for c, n in oc.most_common():
        m = fam.match(c)
        out.append(dict(codigo=c, familia=m.group(1) if m else '', ocorrencias=n, registros=regs[c],
                        categorias=','.join(sorted(cats[c])), exemplos=' '.join(ex[c])))
    return out


def tirar(texto: str, regex: str) -> str:
    """Texto sem os códigos (para medir só o que aparece na tela)."""
    return re.sub(regex, '', texto)
