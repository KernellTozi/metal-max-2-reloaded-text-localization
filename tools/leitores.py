"""Leitores de formato do Metal Max 2 Reloaded (DS, versão japonesa). Primeiro leitor cuja condição aceita o arquivo o lê.

Formatos conferidos na ROM japonesa (todos os arquivos de cada tipo passam pelo leitor sem erro; ver saida/):
- .MSG  (xls/npc/**): seções TCRC/TEXT[/NPCT/NAME]. TCRC = pares (u32 chave, u32 deslocamento em bytes no TEXT).
        A chave é o CRC32 de um rótulo ASCII do script (ferramentas/11_rotulos_crc.py recupera ~68% deles).
        TEXT é UTF-16LE. Cada chave aponta para um GRUPO; o grupo tem uma ou mais páginas terminadas em NUL
        (e normalmente um NUL a mais no fim). Várias chaves podem apontar para o mesmo grupo.
        NAME = pool UTF-16LE com o nome do lugar/falante; NPCT = registros de 32 bytes
        (u32 deslocamento em bytes no NAME, u32 parâmetros, 24 bytes ASCII com o rótulo do NPC no script).
- .NAM  (xls/data): pool UTF-16LE de strings terminadas em NUL; as tabelas .ARR apontam para elas pelo
        deslocamento em CARACTERES (u16). A chave é esse deslocamento.
- .SET  (xls, SETUMEI_*): 'SETU', u32 N, N × u32 deslocamento absoluto em bytes (0 = vazio), strings UTF-16LE.
- NAME_NPC.ARR / NAME_TOWN.ARR: u32 N, N × (u32 hash, u32 deslocamento em caracteres), pool UTF-16LE.
- STAFF_LIST.ARR: u16 N, N × (u16 tipo + 6 × u16 deslocamento absoluto em bytes), pool UTF-16LE (créditos).
- .NUT  (Script/**): Squirrel 3 compilado; literais de string = objeto 0x08000010 + u32 tamanho + bytes Shift-JIS.
- overlays do ARM9: strings UTF-16LE terminadas em NUL que algum ponteiro do executável aponta (minijogos, loja,
        telas de salvamento) e strings Shift-JIS de tabelas (nomes de corredores do minijogo de corrida).
- .TXT/.BAT: arquivos de desenvolvimento em Shift-JIS.
"""
import re
import struct

from textdoc.registros import Registro            # noqa: F401
from textdoc.leitores_genericos import FormatoInvalido, texto_simples  # noqa: F401
from textdoc.alfabetos import contar
from projeto import PERFIL


def ext(*es):
    return lambda arquivo, dados: arquivo.lower().endswith(es)


def _exigir(c, msg):
    if not c:
        raise FormatoInvalido(msg)


def _u16z(b: bytes, o: int, fim: int | None = None) -> tuple[str, int]:
    """String UTF-16LE terminada em NUL a partir do byte o. Devolve (texto, posição do NUL)."""
    fim = len(b) if fim is None else fim
    j = o
    while j + 2 <= fim and b[j:j + 2] != b'\0\0':
        j += 2
    _exigir(j + 2 <= fim, f'string UTF-16 sem NUL em 0x{o:X}')
    return b[o:j].decode('utf-16le'), j


def _pool16(b: bytes) -> dict[int, str]:
    """{deslocamento em bytes: texto} de um pool UTF-16LE (todas as strings, inclusive vazias)."""
    _exigir(len(b) % 2 == 0, 'pool UTF-16 com tamanho ímpar')
    out, i = {}, 0
    while i < len(b):
        t, j = _u16z(b, i)
        out[i] = t
        i = j + 2
    return out


# ---------------------------------------------------------------- .MSG
def msg_secoes(b: bytes) -> dict[bytes, bytes]:
    s, i = {}, 0
    while i < len(b):
        _exigir(i + 8 <= len(b), 'cabeçalho de seção truncado')
        tag, tam = struct.unpack_from('<4sI', b, i)
        _exigir(tag not in s and i + 8 + tam <= len(b), 'seção repetida ou truncada')
        s[tag] = b[i + 8:i + 8 + tam]
        i += 8 + tam
    _exigir(tuple(s) in ((b'TCRC', b'TEXT'), (b'TCRC', b'TEXT', b'NPCT', b'NAME')), f'layout MSG desconhecido {list(s)}')
    return s


_ROTULOS = None


def _rotulos():
    """Rótulos de script recuperados por ferramentas/11_rotulos_crc.py (chave TCRC = CRC32 do rótulo ASCII)."""
    global _ROTULOS
    if _ROTULOS is None:
        import json
        from comum import SAIDA
        f = SAIDA / 'rotulos_crc.json'
        _ROTULOS = json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}
    return _ROTULOS


def ler_msg(origem, arquivo, b):
    s = msg_secoes(b)
    texto = s[b'TEXT']
    _exigir(len(s[b'TCRC']) % 8 == 0 and len(texto) % 2 == 0, 'MSG desalinhado')
    por_off = {}
    ordem = {}
    for n, (chave, o) in enumerate(struct.iter_unpack('<II', s[b'TCRC'])):
        _exigir(o % 2 == 0 and o < max(len(texto), 1), f'chave {chave:08X} fora do TEXT')
        por_off.setdefault(o, []).append(f'{chave:08X}')
        ordem.setdefault(o, n)
    offs = sorted(por_off)
    _exigir(not texto or (offs and offs[0] == 0), 'início do TEXT sem chave')
    base_text = 8 + len(s[b'TCRC']) + 8
    out = []
    for k, o in enumerate(offs):
        lim = offs[k + 1] if k + 1 < len(offs) else len(texto)
        pos, pag = o, 0
        chaves = por_off[o]
        while pos < lim:
            t, fim = _u16z(texto, pos, lim)
            if t:
                info = dict(grupo=f'0x{o:X}', pagina=pag, ordem_tcrc=ordem[o])
                if chaves[0] in _rotulos():
                    info['rotulo'] = _rotulos()[chaves[0]]
                if len(chaves) > 1:
                    info['mesmo_texto_que'] = chaves[1:]
                out.append(Registro('dialogos', origem, arquivo, f'{chaves[0]}:p{pag}', t, base_text + pos, info=info))
                pag += 1
            pos = fim + 2
    if b'NAME' in s:
        np_ = s[b'NPCT']
        _exigir(len(np_) % 32 == 0, 'NPCT com tamanho inválido')
        refs = {}
        for k in range(0, len(np_), 32):
            o, par = struct.unpack_from('<II', np_, k)
            rot = np_[k + 8:k + 32].split(b'\0', 1)[0].decode('ascii', 'replace')
            refs.setdefault(o, []).append(rot or f'#{k // 32}')
        base_name = len(b) - len(s[b'NAME'])
        for o, t in _pool16(s[b'NAME']).items():
            if t:
                out.append(Registro('nomes_falantes', origem, arquivo, f'NAME@{o}', t, base_name + o,
                                    info=dict(npcs=refs.get(o, []))))
    return out


# ---------------------------------------------------------------- .NAM
CAT_NAM = [
    (r'SETUMEI_|GUIDE_', 'descricoes'),
    (r'SYSMSG_|BTL_MESSAGE|BTL_ACT_MSG|SHOP_SAKABAJOUHOU|WANTED_INFO|MAP_INFO', 'mensagens_sistema'),
]


def ler_nam(origem, arquivo, b):
    nome = arquivo.rsplit('/', 1)[-1]
    cat = next((c for r, c in CAT_NAM if re.search(r, nome)), 'tabelas')
    if b[:1] == b'\x00' and b[1:2].isalpha():      # MAP_INFOA.NAM: pool ASCII de IDs de mapa (sem texto)
        return [Registro('listas_internas', origem, arquivo, f'b{m.start()}', m.group().decode('ascii'), m.start())
                for m in re.finditer(rb'[ -~]+', b)]
    out = []
    for i, (o, t) in enumerate(_pool16(b).items()):
        if t:
            out.append(Registro(cat, origem, arquivo, f'c{o // 2}', t, o, info=dict(indice=i)))
    return out


# ---------------------------------------------------------------- .SET (SETU)
def ler_setu(origem, arquivo, b):
    _exigir(b[:4] == b'SETU', 'sem assinatura SETU')
    n = struct.unpack_from('<I', b, 4)[0]
    _exigir(8 + 4 * n <= len(b), 'tabela SETU truncada')
    out, vistos = [], {}
    for i, o in enumerate(struct.unpack_from(f'<{n}I', b, 8)):
        if not o:
            continue
        _exigir(8 + 4 * n <= o < len(b) and o % 2 == 0, f'entrada {i} fora do arquivo')
        if o in vistos:
            out[vistos[o]].info.setdefault('mesmo_texto_que', []).append(i)
            continue
        t, _ = _u16z(b, o)
        if t:
            vistos[o] = len(out)
            out.append(Registro('descricoes', origem, arquivo, f'{i}', t, o, info=dict(indice=i)))
    return out


# ---------------------------------------------------------------- tabelas .ARR com texto
def ler_arr_nomes(origem, arquivo, b):
    n = struct.unpack_from('<I', b)[0]
    pool = 4 + 8 * n
    _exigir(pool <= len(b), 'tabela truncada')
    p = _pool16(b[pool:])
    out = []
    for i in range(n):
        h, c = struct.unpack_from('<II', b, 4 + 8 * i)
        _exigir(c * 2 in p, f'registro {i} não aponta para início de string')
        out.append(Registro('tabelas', origem, arquivo, f'{h:08X}', p[c * 2], pool + c * 2, info=dict(indice=i)))
    return out


def ler_staff(origem, arquivo, b):
    n = struct.unpack_from('<H', b)[0]
    pool = 2 + 14 * n
    out = []
    for r in range(n):
        tipo, *campos = struct.unpack_from('<7H', b, 2 + 14 * r)
        vistos = {}
        for c, o in enumerate(campos):
            _exigir(pool <= o < len(b), f'créditos: registro {r} campo {c} fora do pool')
            vistos.setdefault(o, []).append(c)
        for o, cs in vistos.items():
            t, _ = _u16z(b, o)
            if t:
                out.append(Registro('creditos', origem, arquivo, f'{r}.{cs[0]}', t, o, info=dict(registro=r, campos=cs, tipo=tipo)))
    return out


# ---------------------------------------------------------------- .NUT (Squirrel 3)
OT_STRING = b'\x10\x00\x00\x08'


def ler_nut(origem, arquivo, b):
    if b[:6] != b'\xfa\xfaRIQS':          # Script/samples/: código-fonte Squirrel de exemplo (texto Shift-JIS)
        _exigir(b'\x00' not in b, 'nem Squirrel compilado nem código-fonte')
        return texto_simples(origem, arquivo, b, categoria='scripts', codificacao='cp932')
    out, i, n = [], b.find(OT_STRING), 0
    while i >= 0:
        if i + 8 <= len(b):
            tam = struct.unpack_from('<I', b, i + 4)[0]
            if tam < 0x10000 and i + 8 + tam <= len(b):
                bruto = b[i + 8:i + 8 + tam]
                if any(c >= 0x80 for c in bruto):
                    t = bruto.decode('cp932')
                    if contar(t, PERFIL):
                        out.append(Registro('scripts', origem, arquivo, f'L{n}', t, i + 8,
                                            info=dict(depuracao=bool('★' in t or re.search(r'DEBUG|T00', arquivo)))))
                n += 1
        i = b.find(OT_STRING, i + 4)
    return out


# ---------------------------------------------------------------- executáveis (overlays do ARM9)
_OK = re.compile(r'^[ -~\n　-ヿ一-鿿！-ﾟ‐-…←-↓※■-●'
                 r'★☆♥♪·×÷−≒〜]+$')
_PONTEIROS = {}


def _ponteiros(grupo):
    """Todos os u32 alinhados dos executáveis do mesmo programa (ROM principal ou ROM interna): um texto que
    um deles aponta é texto de verdade."""
    if grupo not in _PONTEIROS:
        from projeto import EXECUTAVEIS, FONTES
        from pathlib import Path
        s = set()
        for chave, cfg in EXECUTAVEIS.items():
            if cfg['grupo'] == grupo:
                o, rel = chave.split('/', 1)
                p = Path(FONTES[o]) / rel
                if p.exists():
                    d = p.read_bytes()
                    s.update(v for (v,) in struct.iter_unpack('<I', d[:len(d) // 4 * 4]))
        _PONTEIROS[grupo] = s
    return _PONTEIROS[grupo]


def _exe(origem, arquivo):
    from projeto import EXECUTAVEIS
    return EXECUTAVEIS.get(f'{origem}/{arquivo}')


def ler_executavel(origem, arquivo, b):
    cfg = _exe(origem, arquivo)
    base = cfg['base']
    ptr = _ponteiros(cfg['grupo'])
    out = []
    i = 0
    while i < len(b) - 2:                       # UTF-16 alinhado em 2, depois de NUL, apontado por ponteiro
        if base + i in ptr and (i < 2 or b[i - 2:i] == b'\0\0'):
            j = i
            while j < len(b) - 1 and b[j:j + 2] != b'\0\0':
                j += 2
            try:
                t = b[i:j].decode('utf-16le')
            except UnicodeDecodeError:
                t = ''
            if t and _OK.match(t) and contar(t, PERFIL):
                out.append(Registro('executavel', origem, arquivo, f'0x{base + i:08X}', t, i, info=dict(codificacao='utf-16le')))
                i = j + 2
                continue
        i += 2
    # Shift-JIS em tabelas de nomes de tamanho fixo (minijogo de corrida): campos de 9 bytes entre NULs
    for m in re.finditer(rb'(?<=\x00)(?:[\x81-\x9f\xe0-\xef][\x40-\x7e\x80-\xfc]){2,}(?=\x00)', b):
        t = m.group().decode('cp932', 'replace')
        if _OK.match(t) and contar(t, PERFIL) >= 2 and re.fullmatch(r'[゠-ヿ]+', t):
            out.append(Registro('executavel', origem, arquivo, f'0x{base + m.start():08X}', t, m.start(),
                                info=dict(codificacao='shift_jis')))
    return out


def _e_exe(arquivo, dados):
    """Condição sem origem: o leitor confere a origem (ARM7 e cabeçalho não são lidos)."""
    return re.search(r'(^|/)sys/(arm9|overlay9/overlay9_\d+)\.bin$', arquivo) is not None


# ---------------------------------------------------------------- banner (título no menu do DS)
BANNER_IDIOMAS = ['japones', 'ingles', 'frances', 'alemao', 'italiano', 'espanhol', 'chines', 'coreano']


def ler_banner(origem, arquivo, b):
    versao = struct.unpack_from('<H', b)[0]
    _exigir(versao in (1, 2, 3) or versao & 0x0100, f'versão de banner desconhecida {versao:#x}')
    n = {1: 6, 2: 7, 3: 8}.get(versao, 8)
    out = []
    for i in range(n):
        o = 0x240 + 0x100 * i
        if o + 0x100 > len(b):
            break
        t = b[o:o + 0x100].decode('utf-16le').split('\x00', 1)[0]
        if t:
            out.append(Registro('menu_interface', origem, arquivo, f'titulo_{BANNER_IDIOMAS[i]}', t, o,
                                info=dict(capacidade_caracteres=128, idioma=BANNER_IDIOMAS[i])))
    return out


LEITORES = [
    (lambda a, d: a.endswith('sys/banner.bin'), ler_banner),
    (ext('.msg'), ler_msg),
    (ext('.nam'), ler_nam),
    (ext('.set'), ler_setu),
    (lambda a, d: re.search(r'NAME_(NPC|TOWN)\.ARR$', a) is not None, ler_arr_nomes),
    (ext('staff_list.arr'), ler_staff),
    (ext('.nut'), ler_nut),
    (_e_exe, ler_executavel),
    (ext('.txt', '.bat'), lambda o, a, d: texto_simples(o, a, d, codificacao='cp932')),
]
