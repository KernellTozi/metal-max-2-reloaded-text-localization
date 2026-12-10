"""Fase 4: tabela das imagens com texto, a partir da revisão visual das folhas de contato.

Entrada (privada, tem o texto do jogo): saida/imagens/revisao_manual.tsv
  colunas: pak, prefixo (índice do membro; '*' = vários; ou trecho do nome), classe, tela, screen (inglês), conteudo
Saídas:
  saida/imagens/classificacao.tsv          privada: com a transcrição (conteudo)
  saida/imagens/classificacao_resumo.json  contagens
  saida/imagens/texturas_com_texto.tsv     pública: pak, membro, classe, screen (sem texto do jogo)
Classes:
  jp_texto      texto japonês desenhado na imagem (precisa de arte nova para traduzir)
  outro_idioma  texto em inglês/latino desenhado na imagem (decidir se traduz)
  logo          logotipo, marca ou aviso legal (normalmente não se traduz)
  numeros       só dígitos/símbolos (não precisa traduzir)
Uso: python -X utf8 -B ferramentas/10_classificar_imagens.py
"""
import csv, json
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
IMG = RAIZ / 'saida' / 'imagens'


def ler(p):
    with open(p, encoding='utf-8') as f:
        return list(csv.DictReader(f, delimiter='\t'))


def gravar(p, linhas, campos):
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        w = csv.DictWriter(f, campos, delimiter='\t', lineterminator='\n', extrasaction='ignore')
        w.writeheader(); w.writerows(linhas)


def main():
    idx = {}
    for r in ler(IMG / 'indice.tsv'):
        idx.setdefault(r['pak'], []).append(r['membro'])
    linhas = []
    for a in ler(IMG / 'revisao_manual.tsv'):
        pak, pre = a['pak'], a['prefixo']
        membros = idx.get(pak, [])
        if pre == '*':
            achou = ['(several)']
        else:
            achou = [m for m in membros if m.startswith(pre + '_')] or [m for m in membros if pre in m]
        if not achou:
            pasta = RAIZ / 'extraido' / 'pak' / pak
            achou = sorted(q.name for q in pasta.glob(pre + '_*')) if pasta.is_dir() else []
        if not achou:
            achou = ['(not found)']
        linhas.append(dict(a, membro=', '.join(achou[:6]) + (' …' if len(achou) > 6 else '')))
    gravar(IMG / 'classificacao.tsv', linhas, ['pak', 'membro', 'classe', 'tela', 'screen', 'conteudo'])
    gravar(IMG / 'texturas_com_texto.tsv', linhas, ['pak', 'membro', 'classe', 'screen'])
    resumo = {'linhas': len(linhas), 'por_classe': dict(Counter(l['classe'] for l in linhas)),
              'jp_texto_por_area': dict(Counter(l['pak'].split('/')[0] for l in linhas if l['classe'] == 'jp_texto')),
              'imagens_no_indice': sum(len(v) for v in idx.values())}
    (IMG / 'classificacao_resumo.json').write_text(json.dumps(resumo, ensure_ascii=False, indent=1), encoding='utf-8', newline='\n')
    print(json.dumps(resumo, ensure_ascii=False))
    for l in linhas:
        if l['membro'] == '(not found)':
            print('SEM MEMBRO:', l['pak'], l['prefixo'])


if __name__ == '__main__':
    main()
