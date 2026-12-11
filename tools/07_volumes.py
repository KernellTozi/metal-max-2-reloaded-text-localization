"""Passo 7: volume de texto por categoria (original x tradução) e gráficos SVG para o README.

Uso: python -X utf8 -B ferramentas/07_volumes.py [textos_trad "Rótulo da tradução"]
Sem argumentos: só o gráfico do original.
Saída: saida/volumes.json e repositorio/docs/img/*.svg
Categorias em projeto.CATEGORIAS_INTERNAS ficam fora da comparação; projeto.NOMES_EN dá os rótulos em inglês.
"""
import json
import sys
from comum import P, SAIDA, RAIZ
from textdoc import registros as R
from textdoc.volumes import volumes, comparar
from textdoc.graficos import barras


def main():
    img = RAIZ / 'repositorio/docs/img'
    en = getattr(P, 'NOMES_EN', {})
    internas = set(getattr(P, 'CATEGORIAS_INTERNAS', ()))
    orig = volumes(R.ler(SAIDA / 'textos_origem/todos.tsv'), P.REGEX_CODIGOS, P.PERFIL)
    cats = sorted(orig, key=lambda c: -orig[c]['caracteres'])
    barras(f'Original text per category ({P.IDIOMA_ORIGEM_EN}, characters)', [(en.get(c, c), [orig[c]['caracteres']]) for c in cats],
           [P.IDIOMA_ORIGEM_EN], img / 'original_por_categoria.svg', 'Characters of displayed text, control codes removed.')
    out = {'original': {c: dict(v) for c, v in orig.items()}}
    if len(sys.argv) > 1:
        nome, rot = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else sys.argv[1])
        trad = volumes(R.ler(SAIDA / nome / 'todos.tsv'), P.REGEX_CODIGOS, P.PERFIL)
        comp = [l for l in comparar(orig, trad) if l['categoria'] not in internas]
        out['comparacao'] = comp
        barras(f'Displayed text: {P.IDIOMA_ORIGEM_EN} original vs. {rot}', [(en.get(l['categoria'], l['categoria']), [l['caracteres_original'], l['caracteres_traducao']]) for l in comp],
               [f'{P.IDIOMA_ORIGEM_EN} (characters)', f'{rot} (characters)'], img / 'comparacao_caracteres.svg', 'Characters of displayed text, control codes removed.')
        barras('Same comparison in UTF-8 bytes', [(en.get(l['categoria'], l['categoria']), [l['bytes_original'], l['bytes_traducao']]) for l in comp],
               [f'{P.IDIOMA_ORIGEM_EN} (bytes)', f'{rot} (bytes)'], img / 'comparacao_bytes.svg', 'UTF-8 bytes of displayed text.')
        for l in comp:
            print(l)
    from comum import gravar_json, proveniencia
    gravar_json(SAIDA / 'volumes.json', out, proveniencia())


if __name__ == '__main__':
    main()
