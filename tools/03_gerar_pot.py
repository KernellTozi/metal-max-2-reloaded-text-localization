"""Passo 3: modelos gettext (.pot), um por recurso do jogo.
Uso: python -X utf8 -B ferramentas/03_gerar_pot.py   ->  saida/locale/<idioma>/<origem>/<arquivo>.pot + indice.tsv
"""
from comum import P, SAIDA
from textdoc import registros as R
from textdoc.pot import gravar_pots


def main():
    # candidatos da varredura ficam fora: são para revisão, não para tradução
    regs = [r for r in R.ler(SAIDA / 'textos_origem/todos.tsv') if r['categoria'] != 'varredura_candidatos']
    idx = gravar_pots(regs, SAIDA / 'locale', P.NOME, P.IDIOMA_GETTEXT, getattr(P, 'CATEGORIAS', None))
    R.gravar(SAIDA / 'locale/indice.tsv', idx, campos=['origem', 'arquivo', 'pot', 'entradas'])
    print(len(idx), 'arquivos .pot;', sum(i['entradas'] for i in idx), 'entradas')


if __name__ == '__main__':
    main()
