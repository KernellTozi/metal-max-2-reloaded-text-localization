"""Passo 1: inventário de TODOS os arquivos das fontes, com a varredura bruta de cada um.

Para cada arquivo: origem, caminho, extensão, tamanho, sha1, assinatura (4 primeiros bytes), compressão detectada e
quantos caracteres do idioma a varredura achou em cada codificação. É o mapa de onde procurar e o ponto de partida
da cobertura. Os arquivos com mais texto e sem leitor são os próximos formatos a decifrar.
Uso: python -X utf8 -B ferramentas/01_inventario.py
Saída: saida/inventario/arquivos.tsv e resumo_por_extensao.tsv
"""
import collections
import hashlib
from comum import P, SAIDA, arquivos
from textdoc import varredura as V
from textdoc.alfabetos import contar, plausivel
from textdoc.registros import gravar


def main():
    linhas = []
    por_ext = collections.defaultdict(collections.Counter)
    for origem, rel, d, comp in arquivos():
        ext = rel.rsplit('.', 1)[-1].lower() if '.' in rel.rsplit('/', 1)[-1] else '(sem)'
        u8 = [t for _, t in V.utf8(d, P.PERFIL) if plausivel(t, P.PERFIL)]
        u16 = [t for _, t in V.utf16(d, P.PERFIL) if plausivel(t, P.PERFIL)] if P.UTF16_EM(rel) else []
        sj = [t for _, t in V.sjis(d, P.PERFIL) if plausivel(t, P.PERFIL)] if P.PERFIL == 'ja' and getattr(P, 'PROCURAR_SJIS', True) else []
        l = dict(origem=origem, arquivo=rel, extensao=ext, tamanho=len(d), sha1=hashlib.sha1(d).hexdigest(),
                 assinatura=''.join(chr(c) if 32 <= c < 127 else '.' for c in d[:4]), compressao=comp,
                 chars_utf8=sum(contar(t, P.PERFIL) for t in u8), chars_utf16=sum(contar(t, P.PERFIL) for t in u16),
                 chars_sjis=sum(contar(t, P.PERFIL) for t in sj),
                 amostra=(u8 or u16 or sj or [''])[0][:40].replace('\n', ' ').replace('\t', ' '))
        linhas.append(l)
        e = por_ext[ext]
        e['arquivos'] += 1; e['bytes'] += len(d)
        for k in ('chars_utf8', 'chars_utf16', 'chars_sjis'):
            e[k] += l[k]
            e['arquivos_com_' + k] += bool(l[k])
    gravar(SAIDA / 'inventario/arquivos.tsv', linhas, campos=list(linhas[0]))
    res = [dict(extensao=k, **v) for k, v in sorted(por_ext.items(), key=lambda x: -x[1]['chars_utf8'] - x[1]['chars_sjis'])]
    gravar(SAIDA / 'inventario/resumo_por_extensao.tsv', res, campos=['extensao', 'arquivos', 'bytes', 'chars_utf8', 'arquivos_com_chars_utf8',
                                                                      'chars_utf16', 'arquivos_com_chars_utf16', 'chars_sjis', 'arquivos_com_chars_sjis'])
    print(f'{len(linhas)} arquivos')
    for r in res[:20]:
        print(f"  {r['extensao']:10} {r['arquivos']:6} arqs  utf8 {r['chars_utf8']:9}  utf16 {r['chars_utf16']:8}  sjis {r['chars_sjis']:8}")


if __name__ == '__main__':
    main()
