"""Passo 2: exporta todo o texto com os leitores do jogo e prova a cobertura.

Para cada arquivo, o primeiro leitor de leitores.LEITORES cuja condição aceitar o arquivo o lê. Arquivos sem leitor
(ou cujo leitor falhou) passam pela varredura e os trechos plausíveis viram 'varredura_candidatos' — revise-os.
Ao final: cobertura.tsv (achado x exportado por arquivo). META: 'faltando' = 0 em todos os arquivos.

Uso (original):  python -X utf8 -B ferramentas/02_exportar.py
Uso (tradução):  python -X utf8 -B ferramentas/02_exportar.py base=D:\\trad\\base update=D:\\trad\\update --saida textos_trad
Saída: saida/<textos_origem|nome>/todos.tsv, <categoria>.tsv, cobertura.tsv, falhas.tsv, resumo.json
"""
import collections
import json
import sys
from comum import P, L, SAIDA, arquivos, args_fontes, fontes, proveniencia, gravar_json, limpar_relatorios
from textdoc import varredura as V
from textdoc.alfabetos import plausivel
from textdoc.cobertura import Cobertura
from textdoc.registros import Registro, gravar, marcar_substituidos


def main():
    sub, nome = args_fontes(sys.argv[1:])
    PARTE = getattr(P, 'PARTE_COM_TEXTO', None)
    destino = SAIDA / (nome or 'textos_origem')
    fs = fontes(sub)
    limpar_relatorios(destino)   # an old run's per-category files must not survive a new export
    cob = Cobertura(P.PERFIL, P.UTF16_EM, getattr(P, 'SJIS_EM', lambda arquivo: False))
    regs, falhas = [], []
    n_arq = 0
    for origem, rel, d, comp in arquivos(sub):
        n_arq += 1
        # PARTE_COM_TEXTO (projeto.py, opcional): só a parte do arquivo onde o formato guarda texto (ex.: seções
        # TEXT/NAME do .msg). Sem isso, tabelas binárias viram "japonês" falso e a cobertura nunca fecha.
        parte = PARTE(rel, d) if PARTE else None
        cob.achado(origem, rel, d if parte is None else parte)
        lidos = None
        for cond, leitor in L.LEITORES:
            if cond(rel, d):
                try:
                    lidos = leitor(origem, rel, d)
                except Exception as e:  # noqa: BLE001 — registrar e seguir; a cobertura mostra o buraco
                    falhas.append(dict(origem=origem, arquivo=rel, leitor=leitor.__name__, erro=repr(e)[:300]))
                break
        if lidos is None:
            lidos = [Registro('varredura_candidatos', origem, rel, f'0x{o:X}', t, o)
                     for o, t in cob.cand[origem, rel] if plausivel(t, P.PERFIL)]
        for r in lidos:
            if comp:
                r.info.setdefault('compressao', comp)
            if r.categoria != 'varredura_candidatos':
                cob.exportado(r)
        regs += lidos
    marcar_substituidos(regs, P.ORDEM_ORIGENS)
    gravar(destino / 'todos.tsv', regs)
    por_cat = collections.defaultdict(list)
    for r in regs:
        por_cat[r.categoria].append(r)
    for c, rs in por_cat.items():
        gravar(destino / f'{c}.tsv', rs)
    rev = getattr(P, 'RUIDO_REVISADO', ())
    cob.gravar(destino / 'cobertura.tsv', rev)
    gravar(destino / 'falhas.tsv', falhas, campos=['origem', 'arquivo', 'leitor', 'erro'])
    falt = cob.faltando(rev)
    resumo = dict(arquivos_lidos=n_arq, registros=len(regs), falhas=len(falhas), arquivos_com_texto_faltando=len(falt),
                  por_categoria={c: len(rs) for c, rs in sorted(por_cat.items(), key=lambda x: -len(x[1]))})
    gravar_json(destino / 'resumo.json', resumo, proveniencia(fs, folders=sorted(sub) or 'projeto.FONTES'))
    print(json.dumps(resumo, ensure_ascii=False, indent=1))
    print('arquivos FALTANDO por extensão:', dict(collections.Counter(l['arquivo'].rsplit('.', 1)[-1] for l in falt).most_common(15)))
    for l in sorted(falt, key=lambda x: -x['faltando'])[:25]:
        print(f"  FALTANDO {l['faltando']:7}  {l['origem']}/{l['arquivo']}  (achado {l['achado']}, exportado {l['exportado']})")


if __name__ == '__main__':
    main()
