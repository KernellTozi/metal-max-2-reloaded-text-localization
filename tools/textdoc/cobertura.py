"""Prova de cobertura: para cada arquivo, quantos caracteres do idioma a varredura bruta achou e quantos os leitores
de formato exportaram. A meta é ZERO arquivos com 'faltando' > 0. É isso que permite dizer "nada ficou de fora".

Como usar:
    c = Cobertura('ja')
    c.achado(origem, arquivo, bytes_do_arquivo_descomprimido)      # varredura bruta
    c.exportado(registro)                                           # para cada registro exportado
    linhas = c.tabela(); c.gravar(caminho)
Cuidado (lições do MM4):
- conte só a parte do arquivo que contém texto quando o leitor sabe disso (ex.: seção TEXT do .msg; sem isso,
  tabelas binárias geram "japonês" falso e a cobertura nunca fecha);
- campos de texto escondidos aparecem aqui como 'faltando' (no MM4: o 2º nome dos veículos da DLC);
- arquivos sem leitor entram com exportado=0: revise os candidatos um a um (no MM4, 56: todos ruído).
"""
from __future__ import annotations
import collections
import re
from pathlib import Path
from . import varredura as V
from .alfabetos import contar, plausivel
from .registros import gravar


class Cobertura:
    def __init__(self, perfil: str = 'ja', utf16_em=lambda arquivo: False, sjis_em=lambda arquivo: False):
        self.perfil, self.utf16_em, self.sjis_em = perfil, utf16_em, sjis_em
        self.ach = collections.Counter()
        self.exp = collections.Counter()
        self.cand = collections.defaultdict(list)

    def achado(self, origem: str, arquivo: str, dados: bytes, so_plausivel: bool = True):
        trechos = V.utf8(dados, self.perfil)
        if self.utf16_em(arquivo):
            trechos += V.utf16(dados, self.perfil)
        if self.sjis_em(arquivo):            # jogos de DS/PS2 com Shift-JIS em scripts e executáveis (MM2R)
            trechos += V.sjis(dados, self.perfil)
        if so_plausivel:
            trechos = [(o, t) for o, t in trechos if plausivel(t, self.perfil)]
        self.ach[origem, arquivo] += sum(contar(t, self.perfil) for _, t in trechos)
        self.cand[origem, arquivo] = trechos
        return trechos

    def exportado(self, reg):
        t = reg.texto if hasattr(reg, 'texto') else reg['texto']
        o = reg.origem if hasattr(reg, 'origem') else reg['origem']
        a = reg.arquivo if hasattr(reg, 'arquivo') else reg['arquivo']
        self.exp[o, a] += contar(t, self.perfil)

    def tabela(self, ruido_revisado=()):
        """situacao: ok | FALTANDO | ruido_revisado (arquivo sem texto real, conferido à mão e listado no projeto).
        Os candidatos da varredura NUNCA contam como exportados: senão a prova fica circular.
        ruido_revisado aceita 'arquivo', 'origem/arquivo' ou 're:<regex>' (aplicada a 'origem/arquivo'), para um
        formato inteiro sem texto (ex.: 168 mapas de colisão do MM2R) — só depois de olhar os candidatos de todos."""
        rev = {x for x in ruido_revisado if not x.startswith('re:')}
        pads = [re.compile(x[3:]) for x in ruido_revisado if x.startswith('re:')]
        out = []
        for k in sorted(set(self.ach) | set(self.exp)):
            a, e = self.ach[k], self.exp[k]
            f = max(0, a - e)
            revisado = k[1] in rev or f'{k[0]}/{k[1]}' in rev or any(p.search(f'{k[0]}/{k[1]}') for p in pads)
            sit = 'ok' if not f else ('ruido_revisado' if revisado else 'FALTANDO')
            out.append(dict(origem=k[0], arquivo=k[1], achado=a, exportado=e, faltando=f, situacao=sit))
        return out

    def faltando(self, ruido_revisado=()):
        return [l for l in self.tabela(ruido_revisado) if l['situacao'] == 'FALTANDO']

    def gravar(self, caminho: Path, ruido_revisado=()):
        gravar(caminho, self.tabela(ruido_revisado), campos=['origem', 'arquivo', 'achado', 'exportado', 'faltando', 'situacao'])
