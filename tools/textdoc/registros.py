"""O formato comum de todos os textos exportados: um TSV com uma linha por texto.

Colunas (iguais às do MM4, para as ferramentas e a documentação servirem a qualquer jogo):
  categoria     tipo de texto (dialogos, menu_interface, executavel…)
  origem        de onde veio: base, update, dlc/0001, base/manual…
  arquivo       caminho do arquivo dentro do jogo
  chave         o que localiza o texto: ID, índice, endereço, nome da caixa…
  deslocamento  byte onde o texto começa (no arquivo descomprimido)
  vale_no_jogo  'sim' ou 'substituido_por_<origem>' (quando um patch/update troca o arquivo)
  texto         o texto, com escapes \\n \\r \\t \\0 \\\\
  info          JSON com o resto (rótulo de script, capacidade em bytes, IDs com o mesmo texto…)
Regra: (origem, arquivo, chave) é única e é a chave para cruzar original x tradução.
"""
from __future__ import annotations
import csv
import json
from dataclasses import dataclass, field, asdict
from pathlib import Path

CAMPOS = ['categoria', 'origem', 'arquivo', 'chave', 'deslocamento', 'vale_no_jogo', 'texto', 'info']
csv.field_size_limit(1 << 30)
_ESC = {'\\': '\\\\', '\n': '\\n', '\r': '\\r', '\t': '\\t', '\0': '\\0'}
_DES = {'n': '\n', 'r': '\r', 't': '\t', '0': '\0', '\\': '\\'}


def esc(t: str) -> str:
    return ''.join(_ESC.get(c, c) for c in t)


def desesc(t: str) -> str:
    out, i = [], 0
    while i < len(t):
        if t[i] == '\\' and i + 1 < len(t) and t[i + 1] in _DES:
            out.append(_DES[t[i + 1]]); i += 2
        else:
            out.append(t[i]); i += 1
    return ''.join(out)


@dataclass
class Registro:
    categoria: str
    origem: str
    arquivo: str
    chave: str
    texto: str
    deslocamento: int | str = ''
    vale_no_jogo: str = 'sim'
    info: dict = field(default_factory=dict)

    def linha(self) -> dict:
        d = asdict(self)
        d['texto'] = esc(self.texto)
        d['deslocamento'] = f'0x{self.deslocamento:X}' if isinstance(self.deslocamento, int) else self.deslocamento
        d['info'] = json.dumps(self.info, ensure_ascii=False) if self.info else ''
        return {k: d[k] for k in CAMPOS}


def gravar(caminho: Path, registros, campos=CAMPOS):
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with caminho.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=campos, delimiter='\t', lineterminator='\n', extrasaction='ignore')
        w.writeheader()
        for r in registros:
            w.writerow(r.linha() if isinstance(r, Registro) else r)


def ler(caminho: Path, desescapar: bool = True):
    """Gera dicts; com desescapar=True o campo 'texto' volta ao texto real e 'info' vira dict."""
    with Path(caminho).open(encoding='utf-8') as f:
        for l in csv.DictReader(f, delimiter='\t'):
            if desescapar:
                l['texto'] = desesc(l['texto'])
                l['info'] = json.loads(l['info']) if l.get('info') else {}
            yield l


def marcar_substituidos(registros: list[Registro], ordem_origens=('base', 'update')) -> None:
    """Quando o mesmo arquivo existe em várias origens (ex.: base e update), marca as anteriores como substituídas."""
    por_arq = {}
    for r in registros:
        por_arq.setdefault(r.arquivo, set()).add(r.origem)
    for r in registros:
        os_ = [o for o in ordem_origens if o in por_arq[r.arquivo]]
        if os_ and r.origem in os_ and r.origem != os_[-1]:
            r.vale_no_jogo = f'substituido_por_{os_[-1]}'
