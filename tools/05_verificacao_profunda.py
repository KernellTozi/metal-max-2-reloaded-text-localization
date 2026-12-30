"""Passo 5: verificação profunda — o que a varredura direta não enxerga.

1. Blocos LZ10/LZ11 comprimidos NO MEIO de arquivos (pacotes sem índice conhecido).
2. Outras codificações nos executáveis (UTF-16, Shift-JIS), procuradas pela varredura genérica.
3. Executáveis: as strings que os LEITORES DO JOGO exportam (as mesmas do passo 2, com a mesma codificação) e
   como o código chega a cada uma (kit/exerefs.py): ponteiro direto, ponteiro desalinhado, ADR de ARM/Thumb,
   dentro de um bloco referenciado (base + deslocamento) ou nada achado. Ponteiros valem entre todos os
   executáveis do mesmo programa (ARM9 <-> overlays), nunca entre ROM principal e ROM interna.
   "Nada achado" NÃO prova que a string não é usada (pode ser lida por índice, tabela de deslocamentos etc.).
Pula formatos de recurso com estrutura conhecida (projeto.PULAR_PROFUNDO), senão leva horas.

Uso (original):  python -X utf8 -B ferramentas/05_verificacao_profunda.py
Uso (tradução):  python -X utf8 -B ferramentas/05_verificacao_profunda.py rom=D:\\trad\\rom child=D:\\trad\\child --saida trad
Saída: saida/verificacao[_<nome>]/achados.tsv, executaveis_referencias.tsv, resumo.json — sempre reescritos
(inclusive vazios), com a versão das ferramentas e o SHA-256 da ROM de origem no resumo.
"""
import collections
import sys
import time
from comum import P, L, SAIDA, arquivos, args_fontes, fontes, proveniencia, gravar_json, limpar_relatorios
from kit.exerefs import Program, runs
from textdoc import varredura as V, compressao as Z
from textdoc.alfabetos import plausivel
from textdoc.registros import gravar

CAMPOS_ACHADOS = ['origem', 'arquivo', 'onde', 'texto']
CAMPOS_REFS = ['origem', 'arquivo', 'endereco', 'virtual', 'codificacao', 'referencia', 'todos_os_tipos', 'n_refs', 'onde_esta_a_referencia',
               'texto']


def leitor_de(rel, d):
    for cond, leitor in L.LEITORES:
        if cond(rel, d):
            return leitor
    return None


def main():
    t0 = time.time()
    sub, nome = args_fontes(sys.argv[1:])
    fs = fontes(sub)
    achados, st = [], collections.Counter()
    pular = tuple(getattr(P, 'PULAR_PROFUNDO', ()))
    exes = getattr(P, 'EXECUTAVEIS', {})
    programas = collections.defaultdict(list)        # grupo -> [(chave, dados, base)]
    strings_exe = []                                  # (chave, origem, rel, registro)
    for origem, rel, d, comp in arquivos(sub):
        chave = f'{origem}/{rel}'
        cfg = exes.get(chave) or exes.get(rel)
        if cfg:
            st['executaveis'] += 1
            programas[cfg['grupo']].append((chave, d, cfg['base']))
            for cod, f in (('utf16', V.utf16), ('sjis', V.sjis)):
                for o, t in f(d, P.PERFIL):
                    if plausivel(t, P.PERFIL):
                        achados.append(dict(origem=origem, arquivo=rel, onde=f'{cod}@0x{o:X}', texto=t[:80]))
            leitor = leitor_de(rel, d)
            if leitor:
                for r in leitor(origem, rel, d):
                    if r.categoria == 'executavel':
                        strings_exe.append((chave, cfg, r))
            # segue para a busca de blocos comprimidos: executáveis também guardam dados comprimidos (MM2R)
        if rel.lower().endswith(pular) or d[:4] in getattr(P, 'ASSINATURAS_RECURSO', ()):
            st['pulados (formato de recurso)'] += 1
            continue
        st['varridos'] += 1
        for o, tipo, bloco in Z.blocos_embutidos(d):
            st['blocos comprimidos achados'] += 1
            for cod, trechos in V.todas(bloco, P.PERFIL, utf16_tambem=True).items():
                for oo, t in trechos:
                    if plausivel(t, P.PERFIL):
                        achados.append(dict(origem=origem, arquivo=rel, onde=f'{tipo}@0x{o:X}/{cod}@0x{oo:X}', texto=t[:80]))

    progs = {g: Program(fl, {k: c.get('codigo_ate') for k, c in P.EXECUTAVEIS.items()}) for g, fl in programas.items()}
    por_arquivo = collections.defaultdict(list)
    for chave, cfg, r in strings_exe:
        enc = r.info.get('codificacao', 'utf-16le')
        n = len(r.texto.encode('cp932' if enc == 'shift_jis' else 'utf-16-le', 'replace'))
        por_arquivo[chave].append((r.deslocamento, r.deslocamento + n + (1 if enc == 'shift_jis' else 2)))
    blocos = {k: runs(v) for k, v in por_arquivo.items()}
    refs = []
    for chave, cfg, r in strings_exe:
        base = cfg['base']
        ini = blocos[chave].get(r.deslocamento)
        tipo, onde = progs[cfg['grupo']].classify(base + r.deslocamento, None if ini is None else base + ini)
        fim = next(f for i, f in por_arquivo[chave] if i == r.deslocamento)
        todos = sorted(progs[cfg['grupo']].kinds(base + r.deslocamento, fim - r.deslocamento))
        st[f'referencia: {tipo}'] += 1
        if len(todos) > 1:
            st['referencia: mais de um tipo'] += 1
        refs.append(dict(origem=r.origem, arquivo=r.arquivo, endereco=f'0x{r.deslocamento:06X}',
                         virtual=f'0x{base + r.deslocamento:08X}', codificacao=r.info.get('codificacao', 'utf-16le'),
                         referencia=tipo, todos_os_tipos=' '.join(todos), n_refs=len(onde),
                         onde_esta_a_referencia=' '.join(f'{k.rsplit("/", 1)[-1]}@0x{p:X}' for k, p in onde[:5]),
                         texto=r.texto[:120]))
    # the other way round: from every pointer of the program to the text it leads to. What looks like text and is not in the
    # export is listed for review (short Latin labels, text of one or two kanji: the shape filters miss them on purpose)
    fora = []
    for g, fl in programas.items():
        for arq, desl, cod, t, onde in V.apontados_fora(fl, por_arquivo, progs[g].direct):
            fora.append(dict(arquivo=arq, endereco=f'0x{desl:06X}', codificacao=cod, texto=t[:120],
                             onde_esta_a_referencia=' '.join(f'{k.rsplit("/", 1)[-1]}@0x{p:X}' for k, p in onde[:5])))
    SAI = SAIDA / ('verificacao' + (f'_{nome}' if nome else ''))
    limpar_relatorios(SAI)
    gravar(SAI / 'achados.tsv', achados, campos=CAMPOS_ACHADOS)
    gravar(SAI / 'executaveis_referencias.tsv', refs, campos=CAMPOS_REFS)
    gravar(SAI / 'apontados_fora_da_exportacao.tsv', fora, campos=['arquivo', 'endereco', 'codificacao', 'texto', 'onde_esta_a_referencia'])
    res = dict(segundos=round(time.time() - t0), estatisticas=st, achados=len(achados),
               por_arquivo=collections.Counter(a['arquivo'] for a in achados).most_common(30),
               strings_executavel=len(refs), apontados_fora_da_exportacao=len(fora),
               por_referencia=collections.Counter(r['referencia'] for r in refs),
               nota='referencia "none" = nenhum ponteiro/ADR/bloco achado; NÃO prova que a string não é usada')
    gravar_json(SAI / 'resumo.json', res, proveniencia(fs, folders=sorted(sub) or 'projeto.FONTES'))
    print({k: v for k, v in res.items() if k not in ('por_arquivo',)})


if __name__ == '__main__':
    main()
