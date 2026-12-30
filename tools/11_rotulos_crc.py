"""Recupera o rótulo de script de cada chave de diálogo (.MSG).

CONFIRMADO: a chave u32 da seção TCRC é o CRC32 (zlib) de um rótulo ASCII como 'T11_CBL_N8_SEL20'.
Os rótulos vêm de três fontes: literais de string dos scripts Squirrel (.NUT), strings ASCII dos executáveis
e variações numéricas dos rótulos achados (os scripts montam muitos rótulos em tempo de execução:
radical + número). Os que não aparecem em lugar nenhum ficam PENDENTES.

Saída: saida/rotulos_crc.json  {"CHAVE_HEX": "rótulo"}   (02_exportar.py o usa em info.rotulo)
Uso:   python -X utf8 -B ferramentas/11_rotulos_crc.py      (depois rode 02_exportar.py de novo)
"""
import json
import re
import struct
import zlib
from collections import Counter
from pathlib import Path

from comum import P, SAIDA
from textdoc.compressao import ncps

OT_STRING = b'\x10\x00\x00\x08'
ASCII = re.compile(rb'[A-Za-z0-9_\-]+')


def _abrir(p):
    b = p.read_bytes()
    return ncps(b) if b[:4] == b'NCPS' else b


def chaves_msg():
    pak = Path(P.FONTES['pak'])
    out = {}
    for p in pak.rglob('*.MSG'):
        b = _abrir(p)
        if b[:4] != b'TCRC':
            continue
        n = struct.unpack_from('<I', b, 4)[0]
        for (k, _o) in struct.iter_unpack('<II', b[8:8 + n]):
            out.setdefault(k, p.relative_to(pak).as_posix())
    return out


def literais():
    s = set()
    for p in Path(P.FONTES['pak']).rglob('*.NUT'):
        b = _abrir(p)
        i = b.find(OT_STRING)
        while i >= 0:
            if i + 8 <= len(b):
                n = struct.unpack_from('<I', b, i + 4)[0]
                if n < 256 and i + 8 + n <= len(b) and ASCII.fullmatch(b[i + 8:i + 8 + n]):
                    s.add(b[i + 8:i + 8 + n].decode())
            i = b.find(OT_STRING, i + 4)
    for chave in P.EXECUTAVEIS:
        o, rel = chave.split('/', 1)
        f = Path(P.FONTES[o]) / rel
        if f.exists():
            s.update(m.group().decode() for m in re.finditer(rb'[A-Za-z0-9_]{3,48}', f.read_bytes()))
    return s


def main():
    chaves = chaves_msg()
    achou = {}

    def tenta(s):
        h = zlib.crc32(s.encode())
        if h in chaves and h not in achou:
            achou[h] = s

    lits = literais()
    for s in lits:
        tenta(s)
    diretos = len(achou)
    diretas = set(achou)
    tentativas = [0]
    _tenta = tenta

    def tenta(s):  # noqa: F811 — conta as tentativas (estimativa de colisões de CRC32)
        tentativas[0] += 1
        _tenta(s)
    # radicais: sem os dígitos finais e cada prefixo até um '_', seguidos de número
    rad = set()
    for s in lits | set(achou.values()):
        rad.add(re.sub(r'\d+$', '', s))
        partes = s.split('_')
        for k in range(1, len(partes) + 1):
            rad.add('_'.join(partes[:k]) + '_')
            rad.add('_'.join(partes[:k]))
    for r in rad:
        for n in range(400):
            tenta(f'{r}{n}')
        for sx in ('N', 'MSG', 'SEL', 'S', 'M', 'E', 'A', 'B', 'C', 'TALK', 'EVENT', 'EV', 'Y', 'NO'):
            for n in range(200):
                tenta(f'{r}{sx}{n}'); tenta(f'{r}_{sx}{n}')
    # variar os dois últimos números de cada rótulo achado, até estabilizar
    while True:
        antes = len(achou)
        modelos = set()
        for s in list(achou.values()):
            m = list(re.finditer(r'\d+', s))
            if m:
                b = m[-1]
                modelos.add((s[:b.start()], None, s[b.end():]))
                if len(m) >= 2:
                    a = m[-2]
                    modelos.add((s[:a.start()], s[a.end():b.start()], s[b.end():]))
        for p0, meio, fim in modelos:
            if meio is None:
                for n in range(2000):
                    tenta(f'{p0}{n}{fim}')
            else:
                for x in range(60):
                    for n in range(300):
                        tenta(f'{p0}{x}{meio}{n}{fim}')
        if len(achou) == antes:
            break
    # Origem de cada rótulo. 'direto' = o texto existe nos scripts/executáveis (colisão desprezível).
    # 'inferido' = montado por variação numérica e testado contra ~20 mil chaves: com milhões de tentativas,
    # algumas coincidências de CRC32 são esperadas. Por isso: 'inferido_mesmo_mapa' quando o prefixo do rótulo
    # (antes do 1º '_') é a pasta do .MSG (T10_… em npc/T10/…), senão 'inferido_sem_confirmacao'.
    origem = {}
    for h, s in achou.items():
        if h in diretas:
            origem[f'{h:08X}'] = 'direto'
        else:
            pasta = chaves[h].split('/')
            mapa = pasta[-3] if len(pasta) >= 3 else ''
            origem[f'{h:08X}'] = 'inferido_mesmo_mapa' if s.split('_', 1)[0] == mapa else 'inferido_sem_confirmacao'
    esperadas = tentativas[0] * len(chaves) / 2 ** 32
    SAIDA.mkdir(parents=True, exist_ok=True)          # step 11 can be the first one to write there
    (SAIDA / 'rotulos_crc_origem.json').write_text(json.dumps(dict(
        tentativas=tentativas[0], chaves=len(chaves), colisoes_esperadas=round(esperadas, 1),
        por_origem=dict(Counter(origem.values())), origem=origem), indent=0), encoding='utf-8', newline='\n')
    print(f'{tentativas[0]} tentativas por variação: ~{esperadas:.1f} coincidências de CRC32 esperadas entre os inferidos')
    (SAIDA / 'rotulos_crc.json').write_text(json.dumps({f'{h:08X}': s for h, s in sorted(achou.items())}, indent=0),
                                           encoding='utf-8', newline='\n')
    faltam = Counter(chaves[h].rsplit('/', 1)[-1] for h in chaves if h not in achou)
    print(f'{len(chaves)} chaves; {diretos} achadas direto; {len(achou)} no total; pendentes por arquivo: {faltam.most_common(5)}')


if __name__ == '__main__':
    main()
