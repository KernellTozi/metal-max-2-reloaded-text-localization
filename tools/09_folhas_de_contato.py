"""Fase 4: folhas de contato de TODAS as imagens (TEX, telas Nitro 2D NSCR/NCGR/NCLR), por pasta, para procurar
texto em imagem. Cada miniatura leva o índice do membro no PAK. Também grava um índice TSV de tudo que foi desenhado.

Uso: python -X utf8 -B ferramentas/09_folhas_de_contato.py [filtro_de_caminho]
Saída: saida/imagens/folhas/<pasta>_NN.png e saida/imagens/indice.tsv
"""
import re
import sys
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mm2rdoc import imagens as I  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
PAK = RAIZ / 'extraido/pak'
SAI = RAIZ / 'saida/imagens'
LARG = 1500
FUNDO = (96, 112, 96, 255)


def melhor(nome, candidatos):
    """Arquivo do mesmo PAK com o nome mais parecido (maior prefixo comum, depois o índice mais próximo)."""
    base = nome.split('_', 1)[1].rsplit('.', 1)[0]
    idx = int(nome.split('_', 1)[0])

    def nota(c):
        b = c.split('_', 1)[1].rsplit('.', 1)[0]
        k = 0
        while k < min(len(b), len(base)) and b[k] == base[k]:
            k += 1
        return (-k, abs(int(c.split('_', 1)[0]) - idx))
    return min(candidatos, key=nota) if candidatos else None


def imagens_do_pak(pasta: Path):
    arqs = sorted(p.name for p in pasta.iterdir() if p.is_file())
    por_ext = defaultdict(list)
    for a in arqs:
        por_ext[a.rsplit('.', 1)[-1].upper()].append(a)
    for a in por_ext['TEX']:
        yield a, lambda a=a: I.tex((pasta / a).read_bytes())
    for a in por_ext['NSCR']:
        def f(a=a):
            g, c = melhor(a, por_ext['NCGR']), melhor(a, por_ext['NCLR'])
            tiles, bpp, _, _ = I.ncgr((pasta / g).read_bytes())
            return I.desenhar_2d(tiles, bpp, I.nclr((pasta / c).read_bytes()), I.nscr((pasta / a).read_bytes()))
        yield a, f
    for a in por_ext['NCGR']:
        def f(a=a):
            c = melhor(a, por_ext['NCLR'])
            tiles, bpp, tw, _ = I.ncgr((pasta / a).read_bytes())
            return I.desenhar_2d(tiles, bpp, I.nclr((pasta / c).read_bytes()), None, tw or 32)
        yield a, f


def main():
    filtro = sys.argv[1] if len(sys.argv) > 1 else ''
    (SAI / 'folhas').mkdir(parents=True, exist_ok=True)
    indice = ['pak\tmembro\tlargura\taltura\tfolha\terro']
    for pasta in sorted({p.parent for p in PAK.rglob('*') if p.is_file()}):
        rel = pasta.relative_to(PAK).as_posix()
        if filtro not in rel:
            continue
        itens = []
        for nome, gerar in imagens_do_pak(pasta):
            try:
                im = gerar()
                itens.append((nome, im))
            except Exception as e:  # noqa: BLE001
                indice.append(f'{rel}\t{nome}\t\t\t\t{e!r}'[:300])
        if not itens:
            continue
        grupo = re.sub(r'[^A-Za-z0-9]+', '_', rel.replace('/pack_data.pak', ''))
        folhas, x, y, alt, atual = [], 0, 0, 0, []
        for nome, im in itens:
            esc = 2 if max(im.size) <= 64 else 1
            w, h = im.width * esc, im.height * esc + 10
            if x + w > LARG and atual:
                x, y = 0, y + alt + 4
                alt = 0
            if y + h > LARG and atual:
                folhas.append(atual); atual, x, y, alt = [], 0, 0, 0
            atual.append((nome, im, esc, x, y))
            x += w + 4
            alt = max(alt, h)
        folhas.append(atual)
        for n, fl in enumerate(folhas):
            W = max(x + im.width * e for _, im, e, x, _ in fl)
            H = max(y + im.height * e + 10 for _, im, e, _, y in fl)
            sheet = Image.new('RGBA', (min(LARG, W) + 4, H + 4), FUNDO)
            d = ImageDraw.Draw(sheet)
            for nome, im, e, x, y in fl:
                sheet.alpha_composite(im.resize((im.width * e, im.height * e), Image.NEAREST), (x, y + 10))
                d.text((x, y), nome.split('_', 1)[0], fill=(255, 255, 0, 255))
            destino = SAI / 'folhas' / f'{grupo}_{n:02d}.png'
            sheet.convert('RGB').save(destino, optimize=True)
            for nome, im, *_ in fl:
                indice.append(f'{rel}\t{nome}\t{im.width}\t{im.height}\t{destino.name}\t')
        print(f'{rel}: {len(itens)} imagens, {len(folhas)} folhas')
    (SAI / 'indice.tsv').write_text('\n'.join(indice) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
