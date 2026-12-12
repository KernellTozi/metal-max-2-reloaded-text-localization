"""Gráfico de barras horizontais agrupadas em SVG (sem dependências). Renderiza no GitHub dentro do README.

Lições: escape '&' e '<' nos rótulos (senão o SVG quebra), quebre rodapés longos em linhas, deixe espaço à direita
para o número da maior barra.
"""
from __future__ import annotations
from pathlib import Path
from xml.sax.saxutils import escape

CORES = ['#3b6fb6', '#e08a2e', '#9aa5b1', '#5a9e6f']


def barras(titulo: str, dados: list[tuple[str, list[float]]], series: list[str], arquivo: Path, rodape: str = '',
           largura: int = 900, margem_rotulo: int = 300):
    alt_l, topo = 16 * len(series) + 14, 70
    rod = [x.strip() for x in rodape.split('. ') if x.strip()]
    H = topo + alt_l * len(dados) + 24 + 16 * len(rod)
    mx = max((max(v) for _, v in dados), default=1) or 1
    esc_ = (largura - margem_rotulo - 90) / mx
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {largura} {H}" font-family="Segoe UI,Helvetica,Arial,sans-serif" font-size="12">',
         f'<rect width="{largura}" height="{H}" fill="#ffffff"/>',
         f'<text x="20" y="28" font-size="17" font-weight="600" fill="#1f2328">{escape(titulo)}</text>']
    for i, n in enumerate(series):
        s.append(f'<rect x="{20 + i * 190}" y="42" width="12" height="12" fill="{CORES[i % 4]}"/>'
                 f'<text x="{38 + i * 190}" y="52" fill="#1f2328">{escape(n)}</text>')
    for k, (rot, vals) in enumerate(dados):
        y = topo + k * alt_l
        s.append(f'<text x="{margem_rotulo - 8}" y="{y + alt_l / 2}" text-anchor="end" dominant-baseline="middle" fill="#1f2328">{escape(rot)}</text>')
        for i, v in enumerate(vals):
            yy = y + 4 + i * 16
            s.append(f'<rect x="{margem_rotulo}" y="{yy}" width="{max(v * esc_, 1):.1f}" height="13" fill="{CORES[i % 4]}"/>')
            s.append(f'<text x="{margem_rotulo + v * esc_ + 5:.1f}" y="{yy + 10}" fill="#57606a">{v:,}</text>')
    for i, r in enumerate(rod):
        s.append(f'<text x="20" y="{H - 12 - 16 * (len(rod) - 1 - i)}" fill="#57606a">{escape(r.rstrip(".") + ".")}</text>')
    s.append('</svg>')
    Path(arquivo).parent.mkdir(parents=True, exist_ok=True)
    Path(arquivo).write_text('\n'.join(s), encoding='utf-8', newline='\n')
