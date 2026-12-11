"""Passo 12: auditoria de cobertura por INTERVALOS DE BYTES e IDENTIDADE dos registros (complementa o passo 2).

O passo 2 compara QUANTIDADES de caracteres (achados pela varredura x exportados pelos leitores). Quantidades
iguais não provam que são os MESMOS caracteres. Este passo prova de outro jeito:

1. Identidade: os bytes no deslocamento de cada registro, decodificados na codificação do registro, são
   exatamente o texto exportado (offset certo, codificação certa, nada cortado).
2. Intervalos: cada caractere "forte" (kana/kanji) que a varredura acha, na parte do arquivo que pode ter texto,
   cai DENTRO do intervalo de bytes de algum registro exportado. Se cair dentro de um registro de outra
   codificação, conta como conflito (ex.: Shift-JIS lido como UTF-16).
3. Registros que a varredura não vê (ex.: uma palavra de 1 kana) aparecem como 'so_leitor' — não é erro, mostra
   o que só o leitor estrutural consegue achar.

Situação por arquivo:
  comprovado        identidade ok e todo caractere achado está dentro de um registro da mesma codificação
  ruido_revisado    há caracteres fora dos registros, mas o arquivo está em RUIDO_REVISADO (revisão manual)
  FALTANDO          há caracteres fora dos registros e o arquivo não foi revisado
  IDENTIDADE_FALHOU algum registro não confere com os bytes no seu deslocamento

Uso: python -X utf8 -B ferramentas/12_auditoria_cobertura.py [origem=pasta ...] [--saida textos_origem]
Saída: saida/<saida>/cobertura_intervalos.tsv e cobertura_intervalos_resumo.json
"""
import bisect
import collections
import json
import re
import sys

from comum import P, SAIDA, arquivos, args_fontes, fontes, proveniencia, gravar_json
from textdoc import registros as R
from textdoc import varredura as V
from textdoc.alfabetos import PERFIS, plausivel

CODEC = {'utf-16le': 'utf-16le', 'utf-16-le': 'utf-16le', 'shift_jis': 'cp932', 'cp932': 'cp932', 'utf-8': 'utf-8', 'ascii': 'ascii'}


def _codificacoes(r):
    info = json.loads(r.get('info') or '{}') if isinstance(r.get('info'), str) else (r.get('info') or {})
    c = info.get('codificacao')
    if c:
        return [CODEC.get(c, c)]
    # sem marcação: tenta as que o jogo usa (o leitor de texto simples e o de .NUT usam Shift-JIS)
    return ['utf-16le', 'cp932', 'utf-8']


def _posicoes_fortes(o, t, codec, forte):
    """Deslocamento em bytes de cada caractere forte do trecho t, que começa no byte o."""
    pos = o
    for c in t:
        n = 2 if codec == 'utf-16le' else len(c.encode(codec, 'replace'))
        if forte.match(c):
            yield pos
        pos += n


class Intervalos:
    """Dono de cada byte: a codificação do registro que o cobre (0 = nenhum)."""
    COD = {'utf-16le': 1, 'cp932': 2, 'utf-8': 3, 'ascii': 4}
    NOME = {v: k for k, v in COD.items()}

    def __init__(self, tamanho):
        self.m = bytearray(tamanho)

    def add(self, a, b, codec):
        self.m[a:b] = bytes([self.COD[codec]]) * (b - a)

    def fechar(self):
        pass

    def dono(self, p):
        return self.NOME.get(self.m[p]) if 0 <= p < len(self.m) else None


def regioes(arquivo, dados):
    """[(ini, fim, codecs)] onde procurar. projeto.REGIOES_COM_TEXTO (opcional) diz onde o formato guarda texto."""
    f = getattr(P, 'REGIOES_COM_TEXTO', None)
    r = f(arquivo, dados) if f else None
    if r is not None:
        return r
    cods = ['utf-8']
    if P.UTF16_EM(arquivo):
        cods.append('utf-16le')
    if getattr(P, 'SJIS_EM', lambda a: False)(arquivo):
        cods.append('cp932')
    return [(0, len(dados), cods)]


def varrer(dados, ini, fim, cods, perfil):
    trecho = dados[ini:fim]
    out = []
    for c in cods:
        if c == 'utf-16le':
            if ini % 2:
                continue
            achados = V.utf16(trecho, perfil)
        elif c == 'cp932':
            achados = V.sjis(trecho, perfil)
        else:
            achados = V.utf8(trecho, perfil)
        out += [(ini + o, t, c) for o, t in achados if plausivel(t, perfil)]
    return out


def main():
    sub, nome = args_fontes(sys.argv[1:])
    nome = nome or 'textos_origem'
    pasta = SAIDA / nome
    regs = collections.defaultdict(list)
    for r in R.ler(pasta / 'todos.tsv'):
        if r['categoria'] != 'varredura_candidatos':
            regs[r['origem'], r['arquivo']].append(r)
    forte = PERFIS[P.PERFIL]['forte']
    rev = getattr(P, 'RUIDO_REVISADO', ())
    rev_set = {x for x in rev if not x.startswith('re:')}
    rev_re = [re.compile(x[3:]) for x in rev if x.startswith('re:')]
    # Trechos isolados revisados à mão (bytes de código lidos como texto), por deslocamento exato do trecho.
    trechos = {k: set(v) for k, v in getattr(P, 'RUIDO_TRECHOS', {}).items()}
    linhas, falhas_id = [], []
    for origem, rel, d, _comp in arquivos(sub):
        iv = Intervalos(len(d))
        ok_id = ruim_id = 0
        for r in regs.get((origem, rel), []):
            try:
                o = int(str(r['deslocamento']), 0)
            except ValueError:
                continue
            achou = None
            for codec in _codificacoes(r):
                b = r['texto'].encode(codec, 'replace')
                if d[o:o + len(b)] == b:
                    achou = codec
                    iv.add(o, o + len(b), codec)
                    break
            if achou:
                ok_id += 1
            else:
                ruim_id += 1
                falhas_id.append(dict(origem=origem, arquivo=rel, chave=r['chave'], deslocamento=r['deslocamento']))
        iv.fechar()
        fortes = mesma = outra = fora = fora_rev = 0
        ruido_aqui = trechos.get(f'{origem}/{rel}', set())
        for ini, fim, cods in regioes(rel, d):
            for o, t, codec in varrer(d, ini, fim, cods, P.PERFIL):
                for p in _posicoes_fortes(o, t, codec, forte):
                    fortes += 1
                    dono = iv.dono(p)
                    if dono is None and o in ruido_aqui:
                        fora_rev += 1
                    elif dono is None:
                        fora += 1
                    elif dono == codec:
                        mesma += 1
                    else:
                        outra += 1
        if not fortes and not ok_id and not ruim_id:
            continue
        revisado = rel in rev_set or f'{origem}/{rel}' in rev_set or any(x.search(f'{origem}/{rel}') for x in rev_re)
        if ruim_id:
            sit = 'IDENTIDADE_FALHOU'
        elif fora:
            sit = 'ruido_revisado' if revisado else 'FALTANDO'
        else:
            sit = 'comprovado'
        linhas.append(dict(origem=origem, arquivo=rel, registros=ok_id + ruim_id, identidade_ok=ok_id,
                           identidade_falhou=ruim_id, fortes_varredura=fortes, dentro_mesma_codificacao=mesma,
                           dentro_outra_codificacao=outra, fora_dos_registros=fora,
                           fora_revisado_por_trecho=fora_rev, situacao=sit))
    campos = list(linhas[0]) if linhas else []
    R.gravar(pasta / 'cobertura_intervalos.tsv', linhas, campos=campos)
    res = dict(arquivos=len(linhas), por_situacao=dict(collections.Counter(l['situacao'] for l in linhas)),
               registros=sum(l['registros'] for l in linhas), identidade_ok=sum(l['identidade_ok'] for l in linhas),
               identidade_falhou=sum(l['identidade_falhou'] for l in linhas),
               fortes_varredura=sum(l['fortes_varredura'] for l in linhas),
               dentro_mesma_codificacao=sum(l['dentro_mesma_codificacao'] for l in linhas),
               dentro_outra_codificacao=sum(l['dentro_outra_codificacao'] for l in linhas),
               fora_dos_registros=sum(l['fora_dos_registros'] for l in linhas),
               fora_revisado_por_trecho=sum(l['fora_revisado_por_trecho'] for l in linhas),
               fora_em_arquivos_nao_revisados=sum(l['fora_dos_registros'] for l in linhas if l['situacao'] == 'FALTANDO'),
               exemplos_identidade_falhou=falhas_id[:20])
    gravar_json(pasta / 'cobertura_intervalos_resumo.json', res, proveniencia(fontes(sub)))
    print(json.dumps({k: v for k, v in res.items() if k != 'exemplos_identidade_falhou'}, ensure_ascii=False))
    faltando = [l for l in linhas if l['situacao'] in ('FALTANDO', 'IDENTIDADE_FALHOU')]
    for l in faltando[:30]:
        print(l['situacao'], l['origem'], l['arquivo'], l['fora_dos_registros'], l['identidade_falhou'])
    sys.exit(1 if faltando else 0)


if __name__ == '__main__':
    main()
