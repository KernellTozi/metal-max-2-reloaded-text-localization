"""Compressões comuns em jogos de console e a caça a blocos comprimidos no meio de arquivos.

- LZ10 (byte 0x10): GBA/DS/3DS ("LZ77" da BIOS). Também chamado de LZ77 em ferramentas de GBA.
- LZ11 (byte 0x11): DS/3DS.
- BLZ ("backwards LZ"): executáveis de 3DS (.code) e overlays/ARM9 de DS.
- Yaz0: GameCube/Wii/Switch/3DS (alguns).
Todas devolvem bytes, ou None quando os dados não são válidos (para poder testar em qualquer posição).
Texto comprimido NÃO aparece numa varredura de bytes: descomprima antes de varrer (lição central do método).
"""
from __future__ import annotations
import re
import struct


def lz10(d: bytes) -> bytes | None:
    if len(d) < 4 or d[0] != 0x10:
        return None
    tam = d[1] | d[2] << 8 | d[3] << 16
    p, out = 4, bytearray()
    try:
        while len(out) < tam:
            fl = d[p]; p += 1
            for _ in range(8):
                if len(out) >= tam:
                    break
                if fl & 0x80:
                    n = (d[p] >> 4) + 3; ds = (((d[p] & 0xF) << 8) | d[p + 1]) + 1; p += 2
                    if ds > len(out):
                        return None
                    for _ in range(n):
                        out.append(out[-ds])
                else:
                    out.append(d[p]); p += 1
                fl = (fl << 1) & 0xFF
    except IndexError:
        return None
    return bytes(out[:tam])


def lz11(d: bytes) -> bytes | None:
    if len(d) < 4 or d[0] != 0x11:
        return None
    tam = d[1] | d[2] << 8 | d[3] << 16; p = 4
    if tam == 0:
        tam = struct.unpack_from('<I', d, 4)[0]; p = 8
    out = bytearray()
    try:
        while len(out) < tam:
            fl = d[p]; p += 1
            for _ in range(8):
                if len(out) >= tam:
                    break
                if fl & 0x80:
                    b0 = d[p]; ind = b0 >> 4
                    if ind == 0:
                        n = (((b0 & 0xF) << 4) | (d[p + 1] >> 4)) + 0x11
                        ds = (((d[p + 1] & 0xF) << 8) | d[p + 2]) + 1; p += 3
                    elif ind == 1:
                        n = (((b0 & 0xF) << 12) | (d[p + 1] << 4) | (d[p + 2] >> 4)) + 0x111
                        ds = (((d[p + 2] & 0xF) << 8) | d[p + 3]) + 1; p += 4
                    else:
                        n = ind + 1; ds = (((b0 & 0xF) << 8) | d[p + 1]) + 1; p += 2
                    if ds > len(out):
                        return None
                    for _ in range(n):
                        out.append(out[-ds])
                else:
                    out.append(d[p]); p += 1
                fl = (fl << 1) & 0xFF
    except IndexError:
        return None
    return bytes(out[:tam])


def blz(d: bytes) -> bytes | None:
    """Backwards LZ (3DS .code, DS arm9/overlays com rodapé). Devolve o arquivo inteiro descomprimido."""
    if len(d) < 8:
        return None
    fim_info, extra = struct.unpack_from('<II', d, len(d) - 8)
    tam_cab, tam_comp = fim_info >> 24, fim_info & 0xFFFFFF
    if tam_comp > len(d) or tam_cab < 8 or extra > 0x4000000:
        return None
    buf = bytearray(d) + bytearray(extra)
    ent, sai, parada = len(d) - tam_cab, len(buf), len(d) - tam_comp
    try:
        while ent > parada:
            ent -= 1; fl = buf[ent]
            for _ in range(8):
                if ent <= parada:
                    break
                if fl & 0x80:
                    ent -= 2
                    cod = buf[ent + 1] << 8 | buf[ent]
                    ds, n = (cod & 0x0FFF) + 2, (cod >> 12) + 3
                    for _ in range(n):
                        v = buf[sai + ds]; sai -= 1; buf[sai] = v
                else:
                    ent -= 1; sai -= 1; buf[sai] = buf[ent]
                fl = (fl << 1) & 0xFF
    except IndexError:
        return None
    return bytes(buf)


def yaz0(d: bytes) -> bytes | None:
    if d[:4] != b'Yaz0':
        return None
    tam = struct.unpack_from('>I', d, 4)[0]
    p, out = 16, bytearray()
    try:
        while len(out) < tam:
            fl = d[p]; p += 1
            for _ in range(8):
                if len(out) >= tam:
                    break
                if fl & 0x80:
                    out.append(d[p]); p += 1
                else:
                    b1, b2 = d[p], d[p + 1]; p += 2
                    ds = ((b1 & 0xF) << 8 | b2) + 1
                    n = b1 >> 4
                    if n == 0:
                        n = d[p] + 0x12; p += 1
                    else:
                        n += 2
                    if ds > len(out):
                        return None
                    for _ in range(n):
                        out.append(out[-ds])
                fl = (fl << 1) & 0xFF
    except IndexError:
        return None
    return bytes(out[:tam])


def ncps(d: bytes) -> bytes | None:
    """Contêiner 'NCPS' (Metal Max 2 Reloaded e outros jogos da Cattle Call no DS): cabeçalho de 16 bytes
    ('NCPS', u32 tamanho descomprimido, 2 × u32) seguido de um fluxo LZ10/LZ11 comum."""
    if d[:4] != b'NCPS' or len(d) < 20:
        return None
    tam = struct.unpack_from('<I', d, 4)[0]
    r = lz11(d[16:]) or lz10(d[16:])
    return r if r is not None and len(r) == tam else None


def arquivo_inteiro(d: bytes) -> tuple[str, bytes] | None:
    """Tenta as compressões conhecidas no arquivo inteiro. (nome, dados) ou None."""
    for nome, f in (('ncps', ncps), ('yaz0', yaz0), ('lz11', lz11), ('lz10', lz10)):
        r = f(d)
        if r:
            return nome, r
    return None


_CAND = re.compile(rb'(?=[\x10\x11][\x00-\xff][\x00-\xff][\x00-\x0f])', re.S)


def blocos_embutidos(d: bytes, alinhamento: int = 4, minimo: int = 64, maximo: int = 0x100000):
    """Acha blocos LZ10/LZ11 no meio de um arquivo (pacotes sem índice conhecido). Gera (deslocamento, tipo, dados).
    Só aceita blocos que descomprimem exatamente no tamanho declarado. Pule formatos de recurso com estrutura
    conhecida (modelos, texturas, áudio) para não perder horas: no MM4 a 1ª versão levou 10+ min, a filtrada 160 s."""
    for m in _CAND.finditer(d, 4):
        o = m.start()
        if o % alinhamento:
            continue
        tam = d[o + 1] | d[o + 2] << 8 | d[o + 3] << 16
        if not minimo <= tam <= maximo:
            continue
        r = (lz11 if d[o] == 0x11 else lz10)(d[o:o + maximo * 2])
        if r and len(r) == tam:
            yield o, ('lz11' if d[o] == 0x11 else 'lz10'), r
