"""Decodificação (só leitura) das imagens do MM2R para a fase 4 (texto em imagem). Pillow para gravar PNG.

TEX (contêiner CHNK do jogo): blocos 'CHNK' + u32 tamanho descomprimido (0 = sem compressão) + 4cc + u32 tamanho.
  TXIF (24 bytes): u32 parâmetro de textura do DS (bits 0-2 = formato), u32 tamanho dos pixels, u32 tamanho do
                   índice 4x4, u32 tamanho da paleta, u16 largura, u16 altura do quadro, u16 quadros, u16 ?
  TXIM: pixels (largura × altura × quadros); TX4I: índice dos blocos 4x4 (formato 5); TXPL: paleta RGB555;
  TXPI: índice de paleta por quadro (não usado aqui). TXIM/TX4I podem vir em LZ11 ou RLE (0x30).
  Formatos do DS: 1 A3I5, 2 4 cores, 3 16 cores, 4 256 cores, 5 4x4 comprimido, 6 A5I3, 7 cor direta.
NCGR/NCLR/NSCR: formatos 2D padrão da Nitro (RGCN/RLCN/RCSN).
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from textdoc.compressao import lz10, lz11, ncps  # noqa: E402

from PIL import Image  # noqa: E402


def rle30(d: bytes) -> bytes | None:
    """Compressão RLE da BIOS do DS (cabeçalho 0x30 + u24 tamanho)."""
    if len(d) < 4 or d[0] != 0x30:
        return None
    tam = int.from_bytes(d[1:4], 'little')
    out, i = bytearray(), 4
    try:
        while len(out) < tam:
            f = d[i]; i += 1
            if f & 0x80:
                out += bytes([d[i]]) * ((f & 0x7F) + 3); i += 1
            else:
                n = (f & 0x7F) + 1
                out += d[i:i + n]; i += n
    except IndexError:
        return None
    return bytes(out[:tam])


def descomprimir(d: bytes, esperado: int) -> bytes:
    if not esperado or len(d) == esperado:
        return d
    for f in (rle30, lz11, lz10):
        r = f(d)
        if r is not None and len(r) == esperado:
            return r
    raise ValueError(f'bloco comprimido desconhecido (1º byte {d[:1].hex()}, esperado {esperado})')


def chnk(d: bytes) -> dict[str, bytes]:
    s, i = {}, 0
    while i + 16 <= len(d):
        if d[i:i + 4] != b'CHNK':
            raise ValueError('bloco sem CHNK')
        desc, tag, tam = struct.unpack_from('<I4sI', d, i + 4)
        tag = tag.decode('ascii')
        corpo = descomprimir(d[i + 16:i + 16 + tam], desc)
        if tag not in s:                      # alguns TEX têm vários TXIM (variações); fica o primeiro
            s[tag] = corpo
        i += 16 + tam
    return s


def rgb555(v: int, alfa: int = 255) -> tuple[int, int, int, int]:
    return ((v & 31) * 255 // 31, (v >> 5 & 31) * 255 // 31, (v >> 10 & 31) * 255 // 31, alfa)


def paleta(b: bytes) -> list[tuple]:
    return [rgb555(v) for (v,) in struct.iter_unpack('<H', b[:len(b) // 2 * 2])]


def tex(d: bytes) -> Image.Image:
    s = chnk(ncps(d) or d)
    par = struct.unpack_from('<I', s['TXIF'])[0]
    # A linha da textura tem a largura do DS (8 << S), não a do quadro (TXIF w); os quadros ficam empilhados.
    # Desenha a memória da textura inteira: largura do DS × (bytes / bytes por linha).
    fmt, w = par & 7, 8 << (par >> 3 & 7)
    px, pal = s['TXIM'], paleta(s.get('TXPL', b''))
    bpp = {1: 8, 2: 2, 3: 4, 4: 8, 5: 2, 6: 8, 7: 16}[fmt]
    H = max(4, len(px) * 8 // (w * bpp) // 4 * 4 if fmt == 5 else len(px) * 8 // (w * bpp))
    cor = (lambda i: pal[i] if i < len(pal) else (255, 0, 255, 255))
    img = Image.new('RGBA', (w, H))
    put = img.putpixel
    if fmt in (2, 3, 4):
        bpp = {2: 2, 3: 4, 4: 8}[fmt]
        por_byte = 8 // bpp
        for k in range(min(w * H, len(px) * por_byte)):
            v = px[k // por_byte] >> (bpp * (k % por_byte)) & ((1 << bpp) - 1)
            put((k % w, k // w), cor(v) if v or not (par >> 29 & 1) else (0, 0, 0, 0))
    elif fmt in (1, 6):
        bi = 5 if fmt == 1 else 3
        for k in range(min(w * H, len(px))):
            v = px[k]
            c = cor(v & ((1 << bi) - 1))
            a = (v >> bi) * 255 // ((1 << (8 - bi)) - 1)
            put((k % w, k // w), c[:3] + (a,))
    elif fmt == 7:
        for k in range(min(w * H, len(px) // 2)):
            v = struct.unpack_from('<H', px, 2 * k)[0]
            put((k % w, k // w), rgb555(v, 255 if v & 0x8000 else 0))
    elif fmt == 5:
        idx = s.get('TX4I', b'')
        bw = w // 4
        for blk in range(min(len(px) // 4, len(idx) // 2)):
            bits = struct.unpack_from('<I', px, 4 * blk)[0]
            e = struct.unpack_from('<H', idx, 2 * blk)[0]
            base, modo = (e & 0x3FFF) * 2, e >> 14
            c = [cor(base + j) for j in range(4)]
            if modo == 0:
                c[3] = (0, 0, 0, 0)
            elif modo == 1:
                c[2] = tuple((a + b) // 2 for a, b in zip(c[0], c[1])); c[3] = (0, 0, 0, 0)
            elif modo == 3:
                c[2] = tuple((5 * a + 3 * b) // 8 for a, b in zip(c[0], c[1]))
                c[3] = tuple((3 * a + 5 * b) // 8 for a, b in zip(c[0], c[1]))
            bx, by = blk % bw * 4, blk // bw * 4
            for t in range(16):
                x, y = bx + t % 4, by + t // 4
                if x < w and y < H:
                    put((x, y), c[bits >> (2 * t) & 3])
    else:
        raise ValueError(f'formato de textura {fmt}')
    return img


# ---------------------------------------------------------------- Nitro 2D
def _secoes_nitro(d: bytes) -> dict[str, bytes]:
    d = ncps(d) or d                     # no MM2R os gráficos 2D vêm no contêiner NCPS (LZ)
    n = struct.unpack_from('<H', d, 14)[0]
    s, i = {}, struct.unpack_from('<H', d, 12)[0]
    for _ in range(n):
        tag, tam = struct.unpack_from('<4sI', d, i)
        s[tag.decode('ascii')[::-1]] = d[i + 8:i + tam]
        i += tam
    return s


def nclr(d: bytes) -> list[tuple]:
    p = _secoes_nitro(d)['PLTT']
    tam, ini = struct.unpack_from('<II', p, 8)
    return paleta(p[ini - 8 + 8: ini + tam] if False else p[16:16 + tam])


def ncgr(d: bytes):
    c = _secoes_nitro(d)['CHAR']
    th, tw, prof = struct.unpack_from('<HHI', c, 0)
    tam, ini = struct.unpack_from('<II', c, 16)
    bpp = 4 if prof == 3 else 8
    dados = c[24:24 + tam]
    n = len(dados) * 8 // bpp // 64
    tiles = []
    for t in range(n):
        b = dados[t * 8 * bpp:(t + 1) * 8 * bpp]
        if bpp == 4:
            tiles.append([b[k // 2] >> (4 * (k % 2)) & 15 for k in range(64)])
        else:
            tiles.append(list(b))
    return tiles, bpp, (tw if tw != 0xFFFF else 0), (th if th != 0xFFFF else 0)


def nscr(d: bytes):
    s = _secoes_nitro(d)['SCRN']
    w, h, _, tam = struct.unpack_from('<HHII', s, 0)
    return w, h, [v for (v,) in struct.iter_unpack('<H', s[12:12 + tam])]


def desenhar_2d(tiles, bpp, pal, mapa=None, largura_tiles=32):
    """Com NSCR: monta a tela. Sem NSCR: folha com todos os tiles."""
    if mapa:
        w, h, ents = mapa
        img = Image.new('RGBA', (w, h))
        for k, e in enumerate(ents):
            t, hf, vf, pb = e & 0x3FF, e >> 10 & 1, e >> 11 & 1, e >> 12
            if t >= len(tiles):
                continue
            x0, y0 = k % (w // 8) * 8, k // (w // 8) * 8
            for p in range(64):
                x, y = p % 8, p // 8
                v = tiles[t][p]
                i = (pb * 16 + v) if bpp == 4 else v
                img.putpixel((x0 + (7 - x if hf else x), y0 + (7 - y if vf else y)),
                             (pal[i] if i < len(pal) else (255, 0, 255, 255)) if v else (0, 0, 0, 0))
        return img
    lt = largura_tiles
    img = Image.new('RGBA', (lt * 8, max(1, (len(tiles) + lt - 1) // lt) * 8))
    for t, tile in enumerate(tiles):
        x0, y0 = t % lt * 8, t // lt * 8
        for p, v in enumerate(tile):
            img.putpixel((x0 + p % 8, y0 + p // 8), (pal[v] if v < len(pal) else (255, 0, 255, 255)) if v else (0, 0, 0, 0))
    return img
