"""Passo 6: o que sobrou do idioma de origem numa tradução (depois de exportá-la com o passo 2 + --saida).

Uso: python -X utf8 -B ferramentas/06_residuos.py textos_trad
Saída: saida/textos_trad/residuos.tsv e residuos_resumo.json
Para strings de executável, cruze com saida/verificacao/executaveis_referencias.tsv rodando o passo 5 na tradução:
só as que têm ponteiro estão em uso.
"""
import json
import sys
from comum import P, SAIDA, gravar_json, proveniencia
from textdoc import registros as R
from textdoc.residuos import residuos, resumo


def main():
    nome = sys.argv[1]
    regs = list(R.ler(SAIDA / nome / 'todos.tsv'))
    linhas = residuos(regs, P.PERFIL, getattr(P, 'REGRAS_RESIDUO', []))
    campos = ['visibilidade', 'motivo', 'categoria', 'origem', 'arquivo', 'chave', 'texto']
    R.gravar(SAIDA / nome / 'residuos.tsv', linhas, campos=list(linhas[0]) if linhas else campos)   # always rewritten
    res = resumo(linhas)
    # the export analysed (and the ROM it came from), so the report cannot be mistaken for another build's
    origem_exp = json.loads((SAIDA / nome / 'resumo.json').read_text(encoding='utf-8')).get('_provenance', {})
    gravar_json(SAIDA / nome / 'residuos_resumo.json', dict(por_classe=res, total=len(linhas)),
                proveniencia(analysed_export=nome, analysed_source=origem_exp.get('source', {})))
    for k, v in sorted(res.items()):
        print(f"{v['registros']:7} {v['caracteres']:8}  {k}")


if __name__ == '__main__':
    main()
