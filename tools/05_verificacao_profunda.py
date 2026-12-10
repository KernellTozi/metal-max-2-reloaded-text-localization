"""Passo 5: verificação profunda — o que a varredura direta não enxerga.

1. Blocos LZ10/LZ11 comprimidos NO MEIO de arquivos (pacotes sem índice conhecido).
2. Outras codificações nos executáveis (UTF-16, Shift-JIS), que o passo 2 não procura neles.
3. Executáveis: quais strings do idioma têm ponteiro (estão em uso) — base e largura vêm de projeto.EXECUTAVEIS.
Pula formatos de recurso com estrutura conhecida (projeto.PULAR_PROFUNDO), senão leva horas.
Revise os achados: quase sempre é ruído (pixels, áudio, texto UTF-8 lido como SJIS = '繝'); texto real novo
significa que falta um leitor.
Uso: python -X utf8 -B ferramentas/05_verificacao_profunda.py
Saída: saida/verificacao/achados.tsv, executaveis_referencias.tsv, resumo.json
"""
import collections
import json
import time
from comum import P, SAIDA, arquivos
from textdoc import varredura as V, compressao as Z, ponteiros as PT
from textdoc.alfabetos import plausivel
from textdoc.leitores_genericos import strings_c
from textdoc.registros import gravar


def main():
    t0 = time.time()
    achados, refs, st = [], [], collections.Counter()
    pular = tuple(getattr(P, 'PULAR_PROFUNDO', ()))
    exes = getattr(P, 'EXECUTAVEIS', {})
    for origem, rel, d, comp in arquivos():
        nome = rel.rsplit('/', 1)[-1]
        chave_exe = next((k for k in (f'{origem}/{rel}', rel, nome) if k in exes), None)
        if chave_exe:
            cfg = exes[chave_exe]
            st['executaveis'] += 1
            for cod, f in (('utf16', V.utf16), ('sjis', V.sjis)):
                for o, t in f(d, P.PERFIL):
                    if plausivel(t, P.PERFIL):
                        achados.append(dict(origem=origem, arquivo=rel, onde=f'{cod}@0x{o:X}', texto=t[:80]))
            ss = strings_c(origem, rel, d, P.PERFIL)
            idx = PT.indice(d, base=cfg['base'], largura=cfg.get('largura', 4), endian=cfg.get('endian', '<'))
            for r in ss:
                refs.append(dict(origem=origem, arquivo=rel, endereco=f'0x{r.deslocamento:06X}', virtual=f"0x{r.deslocamento + cfg['base']:08X}",
                                 n_refs=len(idx.get(r.deslocamento, [])), texto=r.texto[:120]))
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
    SAI = SAIDA / 'verificacao'
    if achados:
        gravar(SAI / 'achados.tsv', achados, campos=['origem', 'arquivo', 'onde', 'texto'])
    if refs:
        gravar(SAI / 'executaveis_referencias.tsv', refs, campos=list(refs[0]))
    res = dict(segundos=round(time.time() - t0), estatisticas=st, achados=len(achados),
               por_arquivo=collections.Counter(a['arquivo'] for a in achados).most_common(30),
               strings_executavel=len(refs), com_referencia=sum(1 for r in refs if r['n_refs']))
    SAI.mkdir(parents=True, exist_ok=True)
    (SAI / 'resumo.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(res, ensure_ascii=False, indent=1)[:3000])


if __name__ == '__main__':
    main()
