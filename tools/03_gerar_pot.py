"""Passo 3: modelos gettext (.pot), um por recurso do jogo.
Uso: python -X utf8 -B ferramentas/03_gerar_pot.py   ->  saida/locale/<idioma>/<origem>/<arquivo>.pot + indice.tsv
"""
import json
from comum import P, SAIDA, gravar_json, proveniencia
from textdoc import registros as R
from textdoc.pot import gravar_pots


def main():
    # candidatos da varredura ficam fora: são para revisão, não para tradução
    regs = [r for r in R.ler(SAIDA / 'textos_origem/todos.tsv') if r['categoria'] != 'varredura_candidatos']
    # every .pot names the ROM its text came from: step 14 refuses translations made for another dump
    fonte = json.loads((SAIDA / 'textos_origem/resumo.json').read_text(encoding='utf-8')).get('_provenance', {}).get('source', {})
    cab = {'X-Source-SHA256': fonte.get('rom_sha256', 'unknown')}
    prov = proveniencia()
    cab['X-Toolkit-Version'] = prov['toolkit_version']
    import shutil
    if (SAIDA / 'locale').exists():
        shutil.rmtree(SAIDA / 'locale')    # no .pot of an earlier run may survive
    idx = gravar_pots(regs, SAIDA / 'locale', P.NOME, P.IDIOMA_GETTEXT, getattr(P, 'CATEGORIAS', None), cab)
    R.gravar(SAIDA / 'locale/indice.tsv', idx, campos=['origem', 'arquivo', 'pot', 'entradas'])
    gravar_json(SAIDA / 'locale/resumo.json', dict(pots=len(idx), entradas=sum(i['entradas'] for i in idx)), prov)
    print(len(idx), 'arquivos .pot;', sum(i['entradas'] for i in idx), 'entradas')


if __name__ == '__main__':
    main()
