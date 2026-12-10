"""Leitura (só leitura) de ROM Nintendo DS e dos pacotes PAK do Metal Max 2 Reloaded. Só biblioteca padrão.

- ROM .nds: cabeçalho, ARM9/ARM7, tabela de overlays, FNT/FAT (NitroFS) e banner.
- ARM9 e overlays com BLZ (compressão de trás para frente) são descomprimidos.
- PAK do MM2R: u16 contagem, u16 início da tabela, u16 pool de nomes, u16 trie de nomes; tabela de (u32 tamanho,
  u32 deslocamento) por membro; os nomes dos membros vêm de uma trie comprimida.
  Formato conferido contra as ferramentas do projeto MM2R (tools/mm2r/formats.py) e contra os arquivos reais.
"""
from __future__ import annotations

import hashlib
import heapq
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from textdoc.compressao import blz  # noqa: E402

# Fim dos parâmetros do módulo do ARM9: os dois u32 0xDEC00621, 0x2106C0DE (nesta ordem). Os parâmetros ficam
# 0x1C bytes antes: lista de autoload (início, fim), início do autoload, bss (início, fim), fim comprimido, versão.
# CONFIRMADO no ARM9 japonês: parâmetros em 0xB88, fim comprimido 0x020DE128 (= RAM + tamanho armazenado).
NITROCODE = struct.pack('<II', 0xDEC00621, 0x2106C0DE)


def u32(d, o):
    return struct.unpack_from('<I', d, o)[0]


class Rom:
    def __init__(self, dados: bytes):
        d = self.d = dados
        if len(d) < 0x200:
            raise ValueError('ROM menor que o cabeçalho')
        self.titulo = d[:12].rstrip(b'\0').decode('ascii', 'replace')
        self.codigo = d[12:16].decode('ascii', 'replace')
        self.reg = {}
        for nome, o in (('arm9', 0x20), ('arm7', 0x30)):
            ini, entrada, ram, tam = struct.unpack_from('<4I', d, o)
            self.reg[nome] = dict(ini=ini, tam=tam, ram=ram, entrada=entrada)
        for nome, o in (('fnt', 0x40), ('fat', 0x48), ('ovt9', 0x50), ('ovt7', 0x58)):
            ini, tam = struct.unpack_from('<2I', d, o)
            self.reg[nome] = dict(ini=ini, tam=tam)
        self.banner = u32(d, 0x68)
        fat = self.regiao('fat')
        self.arquivos = [dict(id=i, ini=a, tam=b - a, caminho=None) for i, (a, b) in enumerate(struct.iter_unpack('<II', fat))]
        fnt = self.regiao('fnt')
        vistos = set()

        def pasta(indice, prefixo):
            if indice in vistos:
                raise ValueError('FNT cíclica')
            vistos.add(indice)
            pos, fid, _ = struct.unpack_from('<IHH', fnt, indice * 8)
            while True:
                n = fnt[pos]; pos += 1
                if n == 0:
                    break
                nome = fnt[pos:pos + (n & 127)].decode('ascii', 'backslashreplace'); pos += n & 127
                if n & 128:
                    sub = struct.unpack_from('<H', fnt, pos)[0]; pos += 2
                    pasta(sub - 0xF000, prefixo + nome + '/')
                else:
                    self.arquivos[fid]['caminho'] = prefixo + nome
                    fid += 1
        if fnt:
            pasta(0, '')
        self.overlays = {}
        for cpu in ('9', '7'):
            ents = []
            for v in struct.iter_unpack('<8I', self.regiao('ovt' + cpu)):
                o = dict(zip(('id', 'ram', 'tam_ram', 'bss', 'ini_init', 'fim_init', 'arquivo', 'flags'), v))
                ents.append(o)
                self.arquivos[o['arquivo']]['caminho'] = f'overlay{cpu}/overlay{cpu}_{o["id"]:04d}.bin'
            self.overlays[cpu] = ents
        for a in self.arquivos:
            if a['caminho'] is None:
                a['caminho'] = f'sem_nome/{a["id"]:04d}.bin'

    def regiao(self, nome):
        r = self.reg[nome]
        return self.d[r['ini']:r['ini'] + r['tam']]

    def conteudo(self, a):
        return self.d[a['ini']:a['ini'] + a['tam']]

    def arm9(self):
        """ARM9 descomprimido. O fim comprimido fica nos parâmetros do módulo (antes da assinatura nitrocode)."""
        bruto = self.regiao('arm9')
        # o ARM9 pode ter 12 bytes extras (nitrocode) depois do tamanho declarado
        extra = self.d[self.reg['arm9']['ini'] + len(bruto):][:12]
        i = bruto.find(NITROCODE)
        if i < 0x1C:
            # Sem parâmetros de módulo: tenta o rodapé BLZ nos últimos 8 bytes da região.
            r = blz(bruto)
            if r and len(r) > len(bruto):
                return r, 'BLZ (rodapé no fim da região, sem parâmetros de módulo)'
            return bruto, 'sem parâmetros de módulo e sem rodapé BLZ'
        fim_comp = u32(bruto, i - 0x1C + 0x14)
        if not fim_comp:
            return bruto, 'não comprimido'
        corte = fim_comp - self.reg['arm9']['ram']
        r = blz(bruto[:corte])
        if not r:
            raise ValueError('BLZ do ARM9 falhou')
        return r + bruto[corte:], f'BLZ (fim comprimido 0x{fim_comp:08X}, parâmetros do módulo em 0x{i - 0x1C:X})'

    def parametros_modulo(self):
        """Deslocamento dos parâmetros do módulo dentro do ARM9 armazenado, ou None."""
        i = self.regiao('arm9').find(NITROCODE)
        return i - 0x1C if i >= 0x1C else None

    def overlay(self, o):
        bruto = self.conteudo(self.arquivos[o['arquivo']])
        if o['flags'] >> 24 & 1:
            r = blz(bruto[:o['flags'] & 0xFFFFFF])
            if not r:
                raise ValueError(f'BLZ do overlay {o["id"]} falhou')
            return r, 'BLZ'
        return bruto, 'não comprimido'


def pak_membros(d: bytes):
    if len(d) < 8:
        raise ValueError('PAK truncado')
    n, tab = struct.unpack_from('<HH', d)
    if n == 0:
        return []
    fim = tab + n * 8
    if tab < 8 or fim > len(d):
        raise ValueError('tabela de PAK inválida')
    ms = []
    for i in range(n):
        tam, ini = struct.unpack_from('<II', d, tab + i * 8)
        if ini < fim or ini + tam > len(d):
            raise ValueError(f'membro {i} fora do PAK')
        ms.append(dict(indice=i, ini=ini, tam=tam))
    return ms


def pak_nomes(d: bytes):
    """índice do membro -> nome (trie comprimida)."""
    ms = pak_membros(d)
    if not ms:
        return {}
    tab, pool, cur = struct.unpack_from('<HHH', d, 2)
    ini_trie = cur
    nomes, vistos, pend = {}, {0}, [(0, '')]
    while pend:
        _, pref = heapq.heappop(pend)
        cnt = struct.unpack_from('<H', d, cur)[0]; cur += 2
        for _ in range(cnt):
            so, no = struct.unpack_from('<HH', d, cur); cur += 4
            a = pool + so
            b = d.find(b'\0', a, ini_trie)
            nome = pref + d[a:b].decode('ascii')
            if no & 1:
                nomes[(no - 1) // 2] = nome
            elif no not in vistos:
                vistos.add(no)
                heapq.heappush(pend, (no, nome))
    if set(nomes) != set(range(len(ms))):
        raise ValueError('nomes de membro faltando')
    return nomes


def sha256(b):
    return hashlib.sha256(b).hexdigest()
