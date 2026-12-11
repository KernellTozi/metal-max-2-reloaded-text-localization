"""Modelos gettext (.pot): um arquivo por recurso do jogo, prontos para Poedit/Weblate/Lokalize.

Convenção usual de .pot dos jogos Metal Max: msgctxt = chave, msgid = original, NUL = "{END TEXTBOX}\\n",
texto vazio = "<!empty>". Comentários #. trazem categoria, deslocamento e o conteúdo de 'info'.
"""
from __future__ import annotations
import collections
import json
from pathlib import Path


def po_str(t: str) -> str:
    t = t.replace('\0', '{END TEXTBOX}\n')
    if t == '':
        t = '<!empty>'
    e = t.replace('\\', '\\\\').replace('"', '\\"').replace('\t', '\\t').replace('\r', '\\r')
    partes = e.split('\n')
    if len(partes) == 1:
        return f'"{e}"'
    linhas = [p + '\\n' for p in partes[:-1]] + ([partes[-1]] if partes[-1] else [])
    return '""\n' + '\n'.join(f'"{l}"' for l in linhas)


def gravar_pots(registros, destino: Path, projeto: str, idioma: str = 'ja_JP', ordem_categorias=None, extra_cab=None):
    """registros: dicts de registros.ler() (texto já desescapado). Devolve o índice [(origem, arquivo, pot, n)]."""
    destino = Path(destino)
    grupos = collections.defaultdict(list)
    for r in registros:
        grupos[r['origem'], r['arquivo']].append(r)
    indice = []
    for (origem, arq), linhas in sorted(grupos.items()):
        seguro = arq.replace(':', '_').replace('..', '_')
        p = destino / idioma / origem / (seguro + '.pot')
        p.parent.mkdir(parents=True, exist_ok=True)
        cab = ['msgid ""', 'msgstr ""', f'"Project-Id-Version: {projeto}\\n"', '"Content-Type: text/plain; charset=UTF-8\\n"',
               '"Content-Transfer-Encoding: 8bit\\n"', f'"Language: {idioma}\\n"', f'"X-Origem: {origem}\\n"', f'"X-Arquivo: {arq}\\n"'] + [f'"{k}: {v}\\n"' for k, v in (extra_cab or {}).items()] + ['']
        corpo, vistos = [], collections.Counter()
        if ordem_categorias:
            linhas = sorted(linhas, key=lambda x: ordem_categorias.index(x['categoria']) if x['categoria'] in ordem_categorias else 99)
        for l in linhas:
            ctx = l['chave']; vistos[ctx] += 1
            if vistos[ctx] > 1:
                ctx = f'{ctx}#{vistos[ctx]}'
            info = l['info'] if isinstance(l['info'], dict) else (json.loads(l['info']) if l['info'] else {})
            com = [f"categoria: {l['categoria']}", f"deslocamento: {l['deslocamento']}"]
            if l.get('vale_no_jogo', 'sim') != 'sim':
                com.append(f"vale no jogo: {l['vale_no_jogo']}")
            com += [f'{k}: {v}' for k, v in info.items()]
            corpo += [f'#. {c}' for c in com] + [f'#: {origem}/{arq}', f'msgctxt "{ctx}"', f"msgid {po_str(l['texto'])}", 'msgstr ""', '']
        p.write_text('\n'.join(cab + corpo), encoding='utf-8')
        indice.append(dict(origem=origem, arquivo=arq, pot=p.relative_to(destino).as_posix(), entradas=len(linhas)))
    return indice
