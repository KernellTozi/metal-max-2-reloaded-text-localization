"""Passo 0: extrai a ROM japonesa (só leitura) para pastas, abrindo também pacotes PAK e a ROM interna child.srl.

Uso: python -X utf8 -B ferramentas/00_extrair_rom.py "<rom.nds>" [pasta de saída]
Saída (em extraido/, ou na pasta dada — use outra pasta para uma ROM traduzida). A pasta precisa estar vazia: uma
extração por cima de outra misturaria arquivos velhos e novos, então o passo recusa (e não apaga nada).
  rom/      arquivos do NitroFS que não são PAK, mais sys/ (cabeçalho, banner, ARM9 e ARM7, overlays descomprimidos)
  pak/      cada PAK aberto: pak/<caminho do pak>/<índice>_<nome do membro> (PAKs dentro de PAK também são abertos)
  child/    a ROM interna child.srl (Download Play), extraída do mesmo jeito (sys/, rom/, pak/)
  manifesto.json  hashes de tudo (fonte, região, arquivo, membro) para provar que nada ficou de fora
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mm2rdoc.nds import Rom, pak_membros, pak_nomes, sha256  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
DEST = RAIZ / 'extraido'


def gravar(p: Path, b: bytes):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b)


def abrir_pak(caminho_rel: str, d: bytes, destino: Path, man: list, nivel=0):
    ms = pak_membros(d)
    nomes = pak_nomes(d) if ms else {}
    for m in ms:
        b = d[m['ini']:m['ini'] + m['tam']]
        nome = nomes.get(m['indice'], 'sem_nome')
        rel = f'{caminho_rel}/{m["indice"]:03d}_{nome}'
        sub = None
        if nome.lower().endswith('.pak') and b:
            try:
                abrir_pak(rel, b, destino, man, nivel + 1)
                sub = 'aberto'
            except (ValueError, UnicodeError, struct_error) as e:
                sub = f'falhou: {e}'
        if sub != 'aberto':
            gravar(destino / rel, b)
        man.append(dict(pak=caminho_rel, indice=m['indice'], nome=nome, ini=m['ini'], tam=m['tam'], sha256=sha256(b),
                        saida=rel if sub != 'aberto' else rel + '/', pak_interno=sub))


struct_error = __import__('struct').error


def extrair(d: bytes, destino: Path, rotulo: str):
    rom = Rom(d)
    man = dict(rotulo=rotulo, titulo=rom.titulo, codigo=rom.codigo, tamanho=len(d), sha256=sha256(d),
               regioes={}, overlays=[], arquivos=[], membros_pak=[], falhas=[])
    gravar(destino / 'rom/sys/header.bin', d[:0x4000] if len(d) >= 0x4000 else d[:0x200])
    if rom.banner:
        bn = d[rom.banner:rom.banner + 0x2400]
        gravar(destino / 'rom/sys/banner.bin', bn)
        man['regioes']['banner'] = dict(ini=rom.banner, sha256=sha256(bn))
    a9, como = rom.arm9()
    gravar(destino / 'rom/sys/arm9.bin', a9)
    man['regioes']['arm9'] = dict(rom.reg['arm9'], descompressao=como, tam_descomprimido=len(a9), sha256=sha256(rom.regiao('arm9')))
    a7 = rom.regiao('arm7')
    gravar(destino / 'rom/sys/arm7.bin', a7)
    man['regioes']['arm7'] = dict(rom.reg['arm7'], sha256=sha256(a7))
    for cpu, ents in rom.overlays.items():
        for o in ents:
            b, como = rom.overlay(o)
            rel = rom.arquivos[o['arquivo']]['caminho']
            gravar(destino / 'rom/sys' / rel, b)
            man['overlays'].append(dict(o, cpu=cpu, descompressao=como, tam_descomprimido=len(b), saida='sys/' + rel))
    for a in rom.arquivos:
        b = rom.conteudo(a)
        c = a['caminho']
        reg = dict(id=a['id'], caminho=c, ini=a['ini'], tam=a['tam'], sha256=sha256(b))
        if c.startswith('overlay'):
            reg['saida'] = 'overlay (em sys/)'
        elif c.lower().endswith('.pak'):
            try:
                abrir_pak(c, b, destino / 'pak', man['membros_pak'])
                reg['saida'] = 'pak/' + c + '/'
            except (ValueError, UnicodeError, struct_error) as e:
                man['falhas'].append(dict(caminho=c, erro=str(e)))
                gravar(destino / 'rom' / c, b)
                reg['saida'] = 'rom/' + c
        elif c.lower().endswith('.srl'):
            reg['saida'] = 'child/'
            man['rom_interna'] = extrair(b, destino / 'child', c)
        else:
            gravar(destino / 'rom' / c, b)
            reg['saida'] = 'rom/' + c
        man['arquivos'].append(reg)
    return man


def main():
    rom = Path(sys.argv[1])
    d = rom.read_bytes()
    import hashlib
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else DEST
    velhos = [p for p in (dest / 'rom', dest / 'pak', dest / 'child', dest / 'manifesto.json') if p.exists()]
    if velhos:
        # a new extraction over an old one would leave files of the old one mixed with the new ones; nothing of
        # the user's is deleted here: choose an empty folder or remove the old extraction yourself
        sys.exit(f'refusing to extract into {dest}: it already holds an extraction ({", ".join(p.name for p in velhos)}). '
                 f'Give an empty folder as the second argument, or delete the old extraction first.')
    man = extrair(d, dest, rom.name)
    man['md5'] = hashlib.md5(d).hexdigest()
    (dest / 'manifesto.json').write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding='utf-8')
    def resumo(m):
        return dict(titulo=m['titulo'], codigo=m['codigo'], arquivos=len(m['arquivos']), overlays=len(m['overlays']),
                    membros_pak=len(m['membros_pak']), falhas=len(m['falhas']))
    print(json.dumps(dict(principal=resumo(man), interna=resumo(man['rom_interna']) if 'rom_interna' in man else None),
                     ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
