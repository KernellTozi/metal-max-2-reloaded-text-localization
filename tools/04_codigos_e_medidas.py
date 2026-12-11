"""Passo 4: censo dos códigos de controle e medidas de janela (linhas por página, caracteres por linha).

As medidas viram o "orçamento" do tradutor: no MM4, 99% das páginas de diálogo tinham até 3 linhas de 17 caracteres.
Uso: python -X utf8 -B ferramentas/04_codigos_e_medidas.py
Saída: saida/textos_origem/codigos_controle.tsv e medidas.json
"""
import collections
import json
import re
from comum import P, SAIDA
from textdoc import registros as R
from textdoc.codigos import censo


def p99(xs):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(len(xs) * 0.99))] if xs else 0


def main():
    regs = list(R.ler(SAIDA / 'textos_origem/todos.tsv'))
    c = censo(regs, P.REGEX_CODIGOS)
    R.gravar(SAIDA / 'textos_origem/codigos_controle.tsv', c, campos=['codigo', 'familia', 'ocorrencias', 'registros', 'categorias', 'exemplos'])
    rx = re.compile(P.REGEX_CODIGOS)
    med = collections.defaultdict(lambda: dict(linhas=[], chars=[]))
    for r in regs:
        for pag in rx.sub('', r['texto']).split('\0'):
            ls = pag.split('\n')
            med[r['categoria']]['linhas'].append(len(ls))
            med[r['categoria']]['chars'] += [len(x) for x in ls]
    out = {k: dict(registros=sum(1 for r in regs if r['categoria'] == k), max_linhas_pagina=max(v['linhas']), linhas_pagina_p99=p99(v['linhas']),
                   linhas_pagina_moda=collections.Counter(v['linhas']).most_common(1)[0][0], max_chars_linha=max(v['chars']),
                   chars_linha_p99=p99(v['chars']), chars_linha_moda=collections.Counter(v['chars']).most_common(1)[0][0]) for k, v in med.items()}
    from comum import gravar_json, proveniencia
    gravar_json(SAIDA / 'textos_origem/medidas.json', out, proveniencia())
    print(len(c), 'formas de código;', sum(x['ocorrencias'] for x in c), 'ocorrências')


if __name__ == '__main__':
    main()
