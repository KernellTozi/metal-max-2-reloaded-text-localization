"""Varredura byte a byte: acha trechos de texto em qualquer arquivo, sem conhecer o formato.

É a REDE DE SEGURANÇA do método: os leitores de formato exportam o texto, e a varredura prova que nada ficou de fora.
Codificações:
- UTF-8 (com pré-filtro rápido para CJK);
- UTF-16 LE/BE (alinhado em 2 bytes);
- Shift-JIS / cp932 e EUC-JP (pares válidos em sequência; dão falso positivo em binário: filtre com plausivel());
- tabela própria (.tbl), para jogos antigos com codificação do próprio jogo.
Todas as funções devolvem [(deslocamento, texto)].
"""
from __future__ import annotations
import re
from .alfabetos import PERFIS, contar

RE_UTF8 = re.compile(rb'(?:[\x09\x0a\x0d\x20-\x7e]|[\xc2-\xdf][\x80-\xbf]|[\xe0-\xef][\x80-\xbf]{2}|[\xf0-\xf4][\x80-\xbf]{3})+')
RE_CJK8 = re.compile(rb'(?:\xe3[\x80-\x83]|[\xe4-\xe9][\x80-\xbf]|\xef[\xbc-\xbf]|\xea[\xb0-\xbf]|[\xeb-\xec][\x80-\xbf]|\xed[\x80-\x9e])[\x80-\xbf]')
RE_UTF16LE = re.compile(rb'(?:[\x09\x0a\x0d\x20-\x7e]\x00|[\x00-\xff][\x11\x30-\x31\x4e-\x9f\xac-\xd7\xff])+')
RE_UTF16BE = re.compile(rb'(?:\x00[\x09\x0a\x0d\x20-\x7e]|[\x11\x30-\x31\x4e-\x9f\xac-\xd7\xff][\x00-\xff])+')
RE_SJIS = re.compile(rb'(?:[\x81-\x84\x88-\x9f\xe0-\xea][\x40-\x7e\x80-\xfc]|[\x20-\x7e]){4,}')
RE_EUC = re.compile(rb'(?:[\xa1-\xfe][\xa1-\xfe]|[\x20-\x7e]){4,}')


def _filtra(trechos, perfil, minimo):
    return [(o, t) for o, t in trechos if contar(t, perfil) >= minimo]


def utf8(b: bytes, perfil: str = 'ja', minimo: int = 1):
    """Trechos UTF-8 com pelo menos `minimo` caracteres do perfil. Para CJK, só olha a vizinhança de caracteres
    multibyte (mesmo resultado da varredura completa, muito mais rápido em binários grandes)."""
    out = []
    if perfil in ('ja', 'zh', 'ko'):
        pos = [m.start() for m in RE_CJK8.finditer(b)]
        if not pos:
            return out
        if len(pos) * 64 < len(b):
            fim = 0
            for p in pos:
                if p < fim:
                    continue
                for m in RE_UTF8.finditer(b, max(fim, p - 2048)):
                    if m.end() <= p:
                        continue
                    fim = m.end()
                    if m.start() <= p:
                        t = m.group().decode('utf-8', 'replace')
                        if contar(t, perfil) >= minimo:
                            out.append((m.start(), t))
                    break
            return out
    for m in RE_UTF8.finditer(b):
        t = m.group().decode('utf-8', 'replace')
        if contar(t, perfil) >= minimo:
            out.append((m.start(), t))
    return out


def utf16(b: bytes, perfil: str = 'ja', minimo: int = 2, endian: str = 'le', fracao_kana: float = 0.0):
    """fracao_kana > 0 (ex.: 0.25) descarta trechos com pouco kana: use ao varrer binários (texturas dão milhares de
    falsos trechos de UTF-16)."""
    rx, cod = (RE_UTF16LE, 'utf-16le') if endian == 'le' else (RE_UTF16BE, 'utf-16be')
    out, pos = [], 0
    while True:
        m = rx.search(b, pos)
        if not m:
            break
        if m.start() % 2:          # trecho desalinhado: recomeça no byte seguinte (senão engole o texto real)
            pos = m.start() + 1
            continue
        pos = max(m.end(), m.start() + 2)
        seg = m.group()
        t = seg[:len(seg) // 2 * 2].decode(cod, 'replace')
        if fracao_kana and perfil == 'ja' and not _kana_suficiente(t, perfil, fracao_kana):
            continue
        out.append((m.start(), t))
    return _filtra(out, perfil, minimo)


_MOJIBAKE = re.compile('[縺繧繝]')   # bytes E3 81/82/83 (kana em UTF-8) lidos como Shift-JIS


def _e_utf8(run: bytes, perfil: str) -> bool:
    """O trecho é, na verdade, texto UTF-8? (UTF-8 japonês lido como Shift-JIS vira '縺繝繧…' e engana a varredura.)"""
    for ini in range(min(3, len(run))):
        u = run[ini:].decode('utf-8', 'replace')
        if contar(u, perfil) >= 2 and u.count('�') * 10 <= len(u):
            return True
    t = run.decode('cp932', 'replace')
    n = contar(t, perfil)
    return n > 0 and len(_MOJIBAKE.findall(t)) * 7 >= n


def _kana_suficiente(t: str, perfil: str, fracao: float) -> bool:
    """Texto japonês real tem muito kana (50–70% numa frase). Bytes aleatórios lidos como SJIS/EUC dão ~3% de kana,
    e UTF-8 lido como SJIS dá kanji raros (縺繝繧). Exigir uma fração de kana elimina quase todo o ruído."""
    n = contar(t, perfil)
    if not n:
        return False
    k = len(PERFIS['ja']['silabario'].findall(t))
    return k / n >= fracao


def sjis(b: bytes, perfil: str = 'ja', minimo: int = 4, fracao_kana: float = 0.25):
    """Trechos Shift-JIS (cp932). fracao_kana=0 desliga o filtro (para listas só de kanji, confira à mão)."""
    out = []
    for m in RE_SJIS.finditer(b):
        if _e_utf8(m.group(), perfil):
            continue
        try:
            t = m.group().decode('cp932')
        except UnicodeDecodeError:
            continue
        if perfil != 'ja' or _kana_suficiente(t, perfil, fracao_kana):
            out.append((m.start(), t))
    return _filtra(out, perfil, minimo)


def euc(b: bytes, perfil: str = 'ja', minimo: int = 4, codec: str = 'euc_jp', fracao_kana: float = 0.25):
    out = []
    for m in RE_EUC.finditer(b):
        if _e_utf8(m.group(), perfil):
            continue
        try:
            t = m.group().decode(codec)
        except UnicodeDecodeError:
            continue
        if perfil != 'ja' or codec != 'euc_jp' or _kana_suficiente(t, perfil, fracao_kana):
            out.append((m.start(), t))
    return _filtra(out, perfil, minimo)


# ---------- tabelas próprias (.tbl) ----------

def ler_tbl(caminho_ou_texto: str) -> dict[bytes, str]:
    """Lê uma tabela no formato clássico de ROM hacking: uma linha 'HEX=texto' por entrada ('8140= ', '00=<END>').
    Aceita o caminho de um arquivo ou o próprio conteúdo."""
    try:
        from pathlib import Path
        p = Path(caminho_ou_texto)
        txt = p.read_text(encoding='utf-8') if len(caminho_ou_texto) < 260 and p.exists() else caminho_ou_texto
    except OSError:
        txt = caminho_ou_texto
    tab = {}
    for linha in txt.splitlines():
        if '=' not in linha or linha.startswith((';', '#')):
            continue
        h, _, v = linha.partition('=')
        h = h.strip()
        if h and all(c in '0123456789abcdefABCDEF' for c in h) and len(h) % 2 == 0:
            tab[bytes.fromhex(h)] = v
    return tab


def decodificar_tbl(b: bytes, tab: dict[bytes, str], desconhecido: str = '[{:02X}]') -> str:
    maxlen = max(map(len, tab)) if tab else 1
    out, i = [], 0
    while i < len(b):
        for n in range(maxlen, 0, -1):
            s = tab.get(bytes(b[i:i + n]))
            if s is not None:
                out.append(s); i += n; break
        else:
            out.append(desconhecido.format(b[i])); i += 1
    return ''.join(out)


def tabela(b: bytes, tab: dict[bytes, str], minimo: int = 4, fim: bytes | None = None):
    """Trechos em que pelo menos `minimo` códigos seguidos existem na tabela (texto com codificação própria).
    `fim`: byte(s) de fim de string, se conhecido, para cortar os trechos."""
    maxlen = max(map(len, tab)) if tab else 1
    out, i, ini, partes = [], 0, None, []
    while i < len(b):
        achou = None
        for n in range(maxlen, 0, -1):
            if bytes(b[i:i + n]) in tab and not (fim and bytes(b[i:i + n]) == fim):
                achou = n; break
        if achou:
            if ini is None:
                ini, partes = i, []
            partes.append(tab[bytes(b[i:i + achou])]); i += achou
        else:
            if ini is not None and len(partes) >= minimo:
                out.append((ini, ''.join(partes)))
            ini = None; i += 1
    if ini is not None and len(partes) >= minimo:
        out.append((ini, ''.join(partes)))
    return out


def todas(b: bytes, perfil: str = 'ja', utf16_tambem: bool = False, legadas: bool = False):
    """Atalho: {codificação: trechos}. UTF-16 e as legadas (SJIS/EUC) são opcionais porque geram muito ruído em
    binários (no MM4: 8,1 milhões de falsos trechos de UTF-16). Ligue onde o formato realmente usa."""
    r = {'utf8': utf8(b, perfil)}
    if utf16_tambem:
        r['utf16le'] = utf16(b, perfil, fracao_kana=0.25)
    if legadas and perfil == 'ja':
        r['sjis'] = sjis(b, perfil)
        r['euc'] = euc(b, perfil)
    return r


# ---------- só o que tem forma de string (executáveis) ----------
def trechos_com_forma_de_string(b: bytes, sjis: bool = True) -> bytes:
    """Bytes de executável reduzidos aos trechos com FORMA DE STRING, para a cobertura (projeto.PARTE_COM_TEXTO).

    Mantém: (1) UTF-16LE alinhado em 2, entre NULs de 2 bytes, que decodifica do começo ao fim sem caracteres de
    controle (exceto quebra de linha) nem substitutos; (2) Shift-JIS entre bytes NUL, que decodifica do começo ao
    fim. DEVOLVE TUDO EM UTF-16LE (o Shift-JIS é convertido), trechos separados por NUL: na cobertura, deixe só a
    busca UTF-16 ligada para esses arquivos (SJIS_EM falso). Em binários de código (ARM, MIPS…) a varredura comum acha centenas de falsos
    'textos' no meio das instruções; string de verdade sempre termina em NUL, então fica."""
    out = bytearray()
    i, n = 0, len(b) - len(b) % 2
    while i < n:                                   # UTF-16
        j = i
        while j < n and b[j:j + 2] != b'\0\0':
            j += 2
        if j > i:
            try:
                t = b[i:j].decode('utf-16le')
                if all(c == '\n' or (ord(c) >= 0x20 and not 0xD800 <= ord(c) <= 0xDFFF and ord(c) < 0xE000) for c in t):
                    out += b[i:j] + b'\0\0'
            except UnicodeDecodeError:
                pass
        i = j + 2
    if sjis:
        for m in re.finditer(rb'(?<=\x00)[^\x00]{2,}(?=\x00)', b):
            try:
                t = m.group().decode('cp932')
            except UnicodeDecodeError:
                continue
            if all(c == '\n' or ord(c) >= 0x20 for c in t):
                out += b'\0' + m.group() + b'\0'
    return bytes(out)


_TEXTO = re.compile(r'[ -~\n\u3000-\u30ff\uff01-\uff9f\u2010-\u2026\u2190-\u2193\u203b\u25a0-\u25cf\u2605\u2606\u00d7\u00f7\u2212\u301c]')


def finais_de_texto(b: bytes, kanji_comum=None):
    """Rede de segurança dos executáveis: para cada NUL UTF-16 (nos DOIS alinhamentos), o maior trecho logo antes dele
    formado só por caracteres de texto: [(deslocamento, texto)], com 2+ caracteres japoneses.

    regioes_com_forma_de_string só enxerga o que vem depois de outro NUL e decodifica inteiro; um texto colado depois
    de um campo de tabela (u16, ponteiro) fica invisível para ela e para quem confere com ela. Lição do MM3 (DS)."""
    import struct
    comum = kanji_comum or (lambda c: True)
    out = []
    for al in (0, 1):
        n = (len(b) - al) // 2
        u = struct.unpack_from(f'<{n}H', b, al)
        i = 0
        while i < n:
            if not u[i]:
                i += 1
                continue
            j = i
            while j < n and u[j]:
                j += 1
            k = j
            while k > i and not 0xD800 <= u[k - 1] < 0xE000 and \
                    (_TEXTO.match(chr(u[k - 1])) or (0x4E00 <= u[k - 1] <= 0x9FFF and comum(chr(u[k - 1])))):
                k -= 1
            t = ''.join(map(chr, u[k:j]))
            # 2+ kana/kanji, ou 3+ letras/algarismos de largura cheia ("ＮＯ ＤＡＴＡ" colado depois de um ponteiro)
            if sum('\u3041' <= c <= '\u30ff' or '\u4e00' <= c <= '\u9fff' for c in t) >= 2 or \
                    sum(c.isalnum() and '\uff10' <= c <= '\uff5a' for c in t) >= 3:
                out.append((al + 2 * k, t))
            i = j + 1
    return out


def regioes_com_forma_de_string(b: bytes, sjis: bool = True):
    """Como trechos_com_forma_de_string, mas devolve INTERVALOS no arquivo original: [(ini, fim, [codec])].
    Usado pela auditoria de cobertura por intervalos (passo 12), que precisa dos deslocamentos reais."""
    out = []
    i, n = 0, len(b) - len(b) % 2
    while i < n:
        j = i
        while j < n and b[j:j + 2] != b'\0\0':
            j += 2
        if j > i:
            try:
                t = b[i:j].decode('utf-16le')
                if all(c == '\n' or (ord(c) >= 0x20 and not 0xD800 <= ord(c) <= 0xDFFF and ord(c) < 0xE000) for c in t):
                    out.append((i, j, ['utf-16le']))
            except UnicodeDecodeError:
                pass
        i = j + 2
    if sjis:
        for m in re.finditer(rb'(?<=\x00)[^\x00]{2,}(?=\x00)', b):
            try:
                t = m.group().decode('cp932')
            except UnicodeDecodeError:
                continue
            if all(c == '\n' or ord(c) >= 0x20 for c in t):
                out.append((m.start(), m.end(), ['cp932']))
    # textos colados depois de um campo (sem NUL antes): só os que nenhum trecho acima cobre
    ja = bytearray(len(b))
    for a, z, _ in out:
        ja[a:z] = b'\1' * (z - a)
    for o, t in finais_de_texto(b, _comum_ja):
        z = o + 2 * len(t)
        kana = sum('\u3041' <= c <= '\u30ff' for c in t)
        if kana >= 2 and not any(ja[o:z]):
            out.append((o, z, ['utf-16le']))
    return out


def _comum_ja(c: str) -> bool:
    """Kanji do JIS nível 1."""
    try:
        x = c.encode('cp932')
    except UnicodeEncodeError:
        return False
    return len(x) == 2 and 0x889F <= (x[0] << 8 | x[1]) <= 0x9872


_TEXTO = re.compile('[\x20-\x7e\\n\\t\u00b0-\u00f7\u0391-\u044f\u2010-\u266f\u3000-\u30ff\u4e00-\u9fff\uff01-\uff5e\uffe5]+')


def apontados_fora(arquivos, exportados, ponteiros, maximo=400):
    """Pointed text that the export does not have: [(file, offset, encoding, text, holders)]. arquivos = [(name, bytes,
    load address)] of one program; exportados = {name: [(start, end)]}; ponteiros = {address: [(file, position)]}.
    A candidate decodes up to its terminator, has only characters of text, and holds two Latin letters in a row, a
    printf format beside other text, or a common character of the language (JIS level 1 for kanji). Many are still ASCII names or
    machine code: a list for review, never applied."""
    def comum(c):
        try:
            x = c.encode('cp932')
        except UnicodeEncodeError:
            return False
        return len(x) == 2 and (x[0] << 8 | x[1]) <= 0x9872
    out = []
    for nome, d, base in arquivos:
        vaos = sorted(exportados.get(nome, ()))
        for v in sorted(x for x in ponteiros if base <= x < base + len(d) - 1):
            i = v - base
            if any(a <= i < z for a, z in vaos):
                continue
            for cod, passo in (('utf-16-le', 2), ('cp932', 1)):
                if passo == 2 and i % 2:
                    continue
                j = i
                while j + passo <= len(d) and j - i < maximo and d[j:j + passo] != bytes(passo):
                    j += passo
                try:
                    t = d[i:j].decode(cod)
                except UnicodeDecodeError:
                    continue
                largos = [c for c in t if ord(c) >= 0x3000]
                if len(t) < 2 or not _TEXTO.fullmatch(t) or not all(comum(c) for c in largos):
                    continue
                if passo == 1 and (len(t) < 4 or not largos):
                    continue
                if largos or re.search('[A-Za-z]{2}', t):
                    out.append((nome, i, cod, t, ponteiros[v]))
                    break
    return out
