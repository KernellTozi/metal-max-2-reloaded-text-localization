"""Passo 8: monta a parte publicável (sem o texto do jogo) e o pacote de texto (local).

- repositorio/data/mapa_de_textos.tsv : uma linha por texto SEM o texto (bytes, páginas, linhas, códigos com
  argumentos abreviados, hash do texto) — serve para o tradutor conferir a própria extração.
- repositorio/data/: cobertura, medidas, censo de códigos (argumentos abreviados), inventário sem amostra.
- repositorio/tools/: cópia das ferramentas.
- <JOGO>_texto_original/: o texto em si (TSV + .pot). NÃO publicar sem decisão explícita do dono do projeto.
Ao fim, CONFERE que nenhum arquivo de dados públicos tem caracteres do idioma de origem (lição do MM4: argumentos
de códigos e observações carregavam japonês sem ninguém perceber).
Uso: python -X utf8 -B ferramentas/08_montar_publico.py
Ferramenta do MANTENEDOR (precisa das saídas locais e do projeto privado): no repositório público ela não é
necessária. Sai com código 1 se achar qualquer conteúdo proibido — nesse caso NÃO publique.
"""
from pathlib import Path
import collections
import hashlib
import json
import re
import shutil
import sys
from comum import P, SAIDA, RAIZ, FERR
from textdoc import registros as R
from textdoc.alfabetos import PERFIS

PUB = RAIZ / 'repositorio'
TXT = RAIZ / (RAIZ.name.replace('_TEXTOS', '') + '_texto_original')
ABREVIA = re.compile(r'\(.*\)$')


def copiar_json(de, para):
    """Copia um relatório sem as pastas do seu disco (_provenance.source.folders)."""
    d = json.loads(de.read_text(encoding='utf-8'))
    if isinstance(d, dict):
        d.get('_provenance', {}).get('source', {}).pop('folders', None)
    para.write_text(json.dumps(d, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')


def main():
    rx = re.compile(P.REGEX_CODIGOS)
    forte = PERFIS[P.PERFIL]['forte']
    dados = PUB / 'data'
    mapa = []
    for l in R.ler(SAIDA / 'textos_origem/todos.tsv'):
        if l['categoria'] == 'varredura_candidatos':
            continue
        t = l['texto']
        mapa.append(dict(categoria=l['categoria'], origem=l['origem'], arquivo=l['arquivo'], chave=l['chave'],
                         deslocamento=l['deslocamento'], vale_no_jogo=l['vale_no_jogo'], bytes_utf8=len(t.encode()),
                         paginas=t.count('\0') + 1, linhas_max=max(p.count('\n') + 1 for p in t.split('\0')),
                         codigos=' '.join(forte.sub('…', ABREVIA.sub('(…)', c)) for c in rx.findall(t)),
                         rotulo_script=forte.sub('…', str(l['info'].get('rotulo', ''))), sha1_texto=hashlib.sha1(t.encode()).hexdigest()[:12]))
    R.gravar(dados / 'mapa_de_textos.tsv', mapa, campos=list(mapa[0]))
    for n in ('cobertura.tsv', 'medidas.json', 'resumo.json'):
        if (SAIDA / 'textos_origem' / n).exists():
            (copiar_json if n.endswith('.json') else shutil.copy2)(SAIDA / 'textos_origem' / n, dados / n)
    cods = list(R.ler(SAIDA / 'textos_origem/codigos_controle.tsv', desescapar=False)) if (SAIDA / 'textos_origem/codigos_controle.tsv').exists() else []
    ag = collections.OrderedDict()
    for c in cods:
        k = forte.sub('…', ABREVIA.sub('(…)', c['codigo']))
        a = ag.setdefault(k, dict(c, codigo=k, ocorrencias=0, registros=0))
        a['ocorrencias'] += int(c['ocorrencias']); a['registros'] += int(c['registros'])
    if ag:
        R.gravar(dados / 'codigos_controle.tsv', list(ag.values()), campos=list(next(iter(ag.values()))))
    inv = SAIDA / 'inventario/arquivos.tsv'
    if inv.exists():
        linhas = [{k: v for k, v in l.items() if k != 'amostra'} for l in R.ler(inv, desescapar=False)]
        R.gravar(dados / 'inventario_arquivos.tsv', linhas, campos=list(linhas[0]))
    if (SAIDA / 'volumes.json').exists():
        copiar_json(SAIDA / 'volumes.json', dados / 'volumes.json')
    for extra in getattr(P, 'DADOS_PUBLICOS_EXTRAS', ()):
        # tabelas já sem texto do jogo geradas por ferramentas do projeto (ex.: texturas com texto)
        if (RAIZ / extra).exists():
            shutil.copy2(RAIZ / extra, dados / Path(extra).name)
    dst = PUB / 'tools'
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(FERR, dst, ignore=shutil.ignore_patterns('__pycache__'))
    for n in ('projeto.py', 'leitores.py'):
        # caminhos locais (pastas do jogo no seu disco) não vão para o público
        txt = (RAIZ / n).read_text(encoding='utf-8')
        txt = re.sub(r"r?'[A-Za-z]:[\\/][^'\n]*'", "r'<your extracted folder>'", txt)
        # as regras de publicação do mantenedor não vão para o público (citariam o que proíbem)
        txt = re.sub(r'(?m)^# Público:.*\n', '', txt)
        txt = re.sub(r'(?ms)^(TROCAS_PUBLICO|PROIBIDO_PUBLICO) = .*?(?=^[A-Z_#]|\Z)', r'\1 = ()\n', txt)
        (dst / n).write_text(txt, encoding='utf-8')
    # trocas de texto pedidas pelo projeto (ex.: não citar grupos de terceiros no público)
    for f in dst.rglob('*.py'):
        t = f.read_text(encoding='utf-8')
        t2 = t
        for de, para in getattr(P, 'TROCAS_PUBLICO', ()):
            t2 = re.sub(de, para, t2)
        if t2 != t:
            f.write_text(t2, encoding='utf-8')
    # pacote do texto original (local)
    if TXT.exists():
        shutil.rmtree(TXT)
    shutil.copytree(SAIDA / 'textos_origem', TXT / 'texts')
    if (SAIDA / 'locale').exists():
        shutil.copytree(SAIDA / 'locale', TXT / 'locale')
    # conferência final
    ruins = []
    for f in PUB.rglob('*'):
        rel = f.relative_to(PUB).as_posix()
        if not f.is_file() or rel in getattr(P, 'PUBLICO_PODE_TER_ORIGEM', ()) or rel.startswith('tools/textdoc/'):
            continue
        # dados, docs e ferramentas: nenhum caractere do idioma de origem (as regex do núcleo ficam de fora)
        if f.suffix in ('.tsv', '.json', '.csv', '.md', '.py') and forte.search(f.read_text(encoding='utf-8', errors='ignore')):
            ruins.append(rel)
    proibidas = [re.compile(x, re.I) for x in getattr(P, 'PROIBIDO_PUBLICO', ())]
    for f in PUB.rglob('*'):
        if f.is_file() and f.suffix in ('.py', '.md', '.tsv', '.json', '.svg', '.txt'):
            t = f.read_text(encoding='utf-8', errors='ignore')
            for rx in proibidas:
                if rx.search(t):
                    ruins.append(f'{f.relative_to(PUB).as_posix()} ({rx.pattern})')
    # tipos de arquivo que nunca podem ir para o público (ROM, dados do jogo, traduções, patches, imagens extraídas)
    tipos_proibidos = {'.nds', '.srl', '.bin', '.pak', '.nftr', '.nut', '.msg', '.nam', '.set', '.arr', '.ncgr',
                       '.nclr', '.nscr', '.tex', '.po', '.pot', '.mo', '.bps', '.ips', '.xdelta', '.vcdiff', '.png',
                       '.bmp', '.gif', '.bak', '.tmp'}
    for f in PUB.rglob('*'):
        rel = f.relative_to(PUB).as_posix()
        if f.is_file() and f.suffix.lower() in tipos_proibidos and not rel.startswith('docs/img/'):
            ruins.append(f'{rel} (tipo de arquivo proibido)')
        if f.is_file() and f.stat().st_size > 5_000_000:
            ruins.append(f'{rel} (arquivo grande demais para o repositório)')
    print('mapa:', len(mapa), 'linhas; pacote de texto em', TXT)
    if ruins:
        print('CONFERÊNCIA FALHOU — não publique. Problemas:')
        for r in ruins:
            print('  ', r)
        sys.exit(1)
    print('CONFERÊNCIA: ok, nenhum texto do jogo, caminho local ou arquivo proibido no público')


if __name__ == '__main__':
    main()
