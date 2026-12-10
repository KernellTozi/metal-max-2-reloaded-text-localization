"""O que conta como caractere do idioma de origem.

Cada perfil tem:
- `e_alvo(ch)`  : o caractere pertence ao idioma (usado na varredura e na cobertura);
- `forte`       : regex dos caracteres que provam que o texto é daquele idioma (usado nos resíduos de uma tradução:
                  pontuação de largura total pode ficar numa tradução de propósito; kana/hangul não).
Lição do MM4: o bloco CJK Extensão A (U+3400–4DBF) só aparecia como ruído em binários; fica fora do perfil 'ja'.
"""
from __future__ import annotations
import re


def _faixas(*fx):
    return lambda ch: any(a <= ord(ch) <= b for a, b in fx)


PERFIS = {
    'ja': dict(
        e_alvo=_faixas((0x3000, 0x30FF), (0x4E00, 0x9FFF), (0xFF00, 0xFFEF)),
        forte=re.compile('[ぁ-ゖァ-ヺ一-鿿]'),        # kana + kanji (sem pontuação)
        silabario=re.compile('[ぁ-ゖァ-ヺ]'),
    ),
    'zh': dict(
        e_alvo=_faixas((0x3000, 0x303F), (0x4E00, 0x9FFF), (0xFF00, 0xFFEF)),
        forte=re.compile('[一-鿿]'),
        silabario=re.compile('[一-鿿]'),
    ),
    'ko': dict(
        e_alvo=_faixas((0x1100, 0x11FF), (0x3130, 0x318F), (0xAC00, 0xD7AF), (0x3000, 0x303F), (0xFF00, 0xFFEF)),
        forte=re.compile('[가-힯ᄀ-ᇿ㄰-㆏]'),
        silabario=re.compile('[가-힯]'),
    ),
    # origem em inglês (ou outra língua latina): "alvo" = letras; resíduo = palavra inteira em ASCII que não deveria
    # estar ali. Para resíduos latinos, prefira comparar com o original por chave (texto idêntico = não traduzido).
    'latino': dict(
        e_alvo=lambda ch: ch.isalpha() and ord(ch) < 0x250,
        forte=re.compile(r'[A-Za-z]{3,}'),
        silabario=re.compile(r'[A-Za-z]'),
    ),
}


def perfil(nome: str) -> dict:
    return PERFIS[nome]


def contar(texto: str, nome: str = 'ja') -> int:
    e = PERFIS[nome]['e_alvo']
    return sum(1 for c in texto if e(c))


def plausivel(texto: str, nome: str = 'ja', minimo: int = 2) -> bool:
    """Filtro de ruído para trechos achados em binários (lição do MM4: 8,1 milhões de falsos trechos em UTF-16).
    Japonês: pelo menos `minimo` caracteres do idioma, todos codificáveis em cp932, e algum kana ou 3+ caracteres.
    Outros perfis: pelo menos `minimo` caracteres fortes."""
    p = PERFIS[nome]
    n = contar(texto, nome)
    if n < minimo:
        return False
    if nome == 'ja':
        try:
            ''.join(c for c in texto if p['e_alvo'](c)).encode('cp932')
        except UnicodeEncodeError:
            return False
        return bool(p['silabario'].search(texto)) or n >= 3
    return len(p['forte'].findall(texto)) >= minimo
