"""Passo 6: o que sobrou do idioma de origem numa tradução (depois de exportá-la com o passo 2 + --saida).

Uso: python -X utf8 -B ferramentas/06_residuos.py textos_trad
Saída: saida/textos_trad/residuos.tsv e residuos_resumo.json
Para strings de executável, cruze com saida/verificacao/executaveis_referencias.tsv rodando o passo 5 na tradução:
só as que têm ponteiro estão em uso.
"""
import json
import sys
from comum import P, SAIDA
from textdoc import registros as R
from textdoc.residuos import residuos, resumo


def main():
    nome = sys.argv[1]
    regs = list(R.ler(SAIDA / nome / 'todos.tsv'))
    linhas = residuos(regs, P.PERFIL, getattr(P, 'REGRAS_RESIDUO', []))
    if linhas:
        R.gravar(SAIDA / nome / 'residuos.tsv', linhas, campos=list(linhas[0]))
    res = resumo(linhas)
    (SAIDA / nome / 'residuos_resumo.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
    for k, v in sorted(res.items()):
        print(f"{v['registros']:7} {v['caracteres']:8}  {k}")


if __name__ == '__main__':
    main()
