"""Leitores de formato do Metal Max 2 Reloaded (DS, versão japonesa). Primeiro leitor cuja condição aceita o arquivo o lê.

Formatos conferidos na ROM japonesa (todos os arquivos de cada tipo passam pelo leitor sem erro; ver saida/):
- .MSG  (xls/npc/**): seções TCRC/TEXT[/NPCT/NAME]. TCRC = pares (u32 chave, u32 deslocamento em bytes no TEXT).
        A chave é o CRC32 de um rótulo ASCII do script (ferramentas/11_rotulos_crc.py recupera ~68% deles).
        TEXT é UTF-16LE. Cada chave aponta para um GRUPO; o grupo tem uma ou mais páginas terminadas em NUL
        (e normalmente um NUL a mais no fim). Várias chaves podem apontar para o mesmo grupo.
        NAME = pool UTF-16LE com o nome do lugar/falante; NPCT = registros de 32 bytes: +0 u32 deslocamento em
        bytes no NAME, +4 u32 parâmetros, +8 16 bytes ASCII (rótulo do NPC no script), +24 u32 deslocamento de
        um GRUPO do TEXT (ou 0), +28 u32 deslocamento no NAME. CONFIRMADO nos 4.723 registros da ROM japonesa.
- .NAM  (xls/data): pool UTF-16LE de strings terminadas em NUL. Tabelas em .ARR, no ARM9 e nos overlays apontam
        para elas por deslocamento u16 (em bytes na maioria; ver ferramentas/13_referencias_nam.py).
        A chave do registro é o deslocamento em CARACTERES ('c<n>' = byte 2n).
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
import zlib

from textdoc.registros import Registro            # noqa: F401
from textdoc.leitores_genericos import FormatoInvalido, texto_simples  # noqa: F401
from textdoc.alfabetos import contar
from projeto import PERFIL
import projeto as P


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


_ROTULOS_ORIGEM = None


def _rotulos_origem():
    """'direto' (texto achado nos scripts/executáveis) ou 'inferido_…' (variação numérica: pode ser colisão)."""
    global _ROTULOS_ORIGEM
    if _ROTULOS_ORIGEM is None:
        import json
        from comum import SAIDA
        f = SAIDA / 'rotulos_crc_origem.json'
        _ROTULOS_ORIGEM = json.loads(f.read_text(encoding='utf-8'))['origem'] if f.exists() else {}
    return _ROTULOS_ORIGEM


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
                    info['rotulo_origem'] = _rotulos_origem().get(chaves[0], 'desconhecida')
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
            rot = np_[k + 8:k + 24].split(b'\0', 1)[0].decode('ascii', 'replace')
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


_CHAVES_NOME = None
_FUNCOES_DEPURACAO = ('Debug', 'debugEV')


def _chaves_nome():
    """Chaves (hash) de NAME_NPC.ARR e NAME_TOWN.ARR das fontes lidas. CONFIRMADO: chave = CRC32 do nome em
    Shift-JIS; os scripts passam esse nome como literal para achar a entrada."""
    global _CHAVES_NOME
    if _CHAVES_NOME is None:
        from pathlib import Path
        _CHAVES_NOME = set()
        pasta = _fontes().get('pak')
        if pasta:
            for nome in ('NAME_NPC.ARR', 'NAME_TOWN.ARR'):
                for f in Path(pasta).glob(f'xls/data/pack_data.pak/*_{nome}'):
                    d = f.read_bytes()
                    if d[:4] == b'NCPS':
                        from textdoc.compressao import ncps
                        d = ncps(d)
                    n = struct.unpack_from('<I', d)[0]
                    _CHAVES_NOME.update(struct.unpack_from('<I', d, 4 + 8 * i)[0] for i in range(n))
    return _CHAVES_NOME


def ler_nut(origem, arquivo, b):
    """Literais com texto japonês. info: funcao (função Squirrel dona do literal), depuracao, chave_nome.

    Em Squirrel 3 compilado, cada função começa com o nome do arquivo-fonte ('X.nut.tmp') seguido do nome da
    função; os literais seguintes pertencem a ela. CONFIRMADO: os menus de escolha com a opção de sair ficam numa
    função 'Debug' que chama 'SelectD' (seleção de depuração)."""
    if b[:6] != b'\xfa\xfaRIQS':          # Script/samples/: código-fonte Squirrel de exemplo (texto Shift-JIS)
        _exigir(b'\x00' not in b, 'nem Squirrel compilado nem código-fonte')
        return texto_simples(origem, arquivo, b, categoria='scripts', codificacao='cp932')
    arq_dep = bool(re.search(r'DEBUG|T00', arquivo))
    out, i, n, funcao, anterior = [], b.find(OT_STRING), 0, None, None
    while i >= 0:
        if i + 8 <= len(b):
            tam = struct.unpack_from('<I', b, i + 4)[0]
            if tam < 0x10000 and i + 8 + tam <= len(b):
                bruto = b[i + 8:i + 8 + tam]
                if anterior is not None and anterior.endswith(b'.nut.tmp'):
                    funcao = bruto.decode('cp932', 'replace')
                if any(c >= 0x80 for c in bruto):
                    t = bruto.decode('cp932')
                    if contar(t, PERFIL):
                        dep = bool(arq_dep or '★' in t or funcao in _FUNCOES_DEPURACAO or t.endswith('\n'))
                        info = dict(depuracao=dep, funcao=funcao)
                        if zlib.crc32(bruto) in _chaves_nome():
                            info['chave_nome'] = True
                        out.append(Registro('scripts', origem, arquivo, f'L{n}', t, i + 8, info=info))
                anterior = bruto
                n += 1
        i = b.find(OT_STRING, i + 4)
    return out


# ---------------------------------------------------------------- executáveis (overlays do ARM9)
_OK = re.compile(r'^[ -~\n　-ヿ一-鿿！-ﾟ‐-…←-↓※■-●'
                 r'★☆♥♪·×÷−≒〜]+$')
_PONTEIROS = {}
_FONTES_ATIVAS = None


def definir_fontes(fontes):
    """Chamado por comum.fontes(): as pastas efetivamente lidas (original ou tradução). Limpa os caches que
    dependem de outros arquivos, para que uma ROM traduzida use os SEUS executáveis e tabelas."""
    global _FONTES_ATIVAS, _CHAVES_NOME
    _FONTES_ATIVAS = {k: str(v) for k, v in fontes.items()}
    _PONTEIROS.clear()
    _CHAVES_NOME = None


def _fontes():
    if _FONTES_ATIVAS is not None:
        return _FONTES_ATIVAS
    from projeto import FONTES
    return FONTES


def _ponteiros(grupo):
    """Todos os u32 alinhados dos executáveis do mesmo programa (ROM principal ou ROM interna): um texto que
    um deles aponta é texto de verdade."""
    if grupo not in _PONTEIROS:
        from projeto import EXECUTAVEIS
        from pathlib import Path
        fontes = _fontes()
        s = set()
        for chave, cfg in EXECUTAVEIS.items():
            if cfg['grupo'] == grupo:
                o, rel = chave.split('/', 1)
                if o not in fontes:
                    continue
                p = Path(fontes[o]) / rel
                if p.exists():
                    d = p.read_bytes()
                    s.update(v for (v,) in struct.iter_unpack('<I', d[:len(d) // 4 * 4]))
        _PONTEIROS[grupo] = s
    return _PONTEIROS[grupo]


def _exe(origem, arquivo):
    from projeto import EXECUTAVEIS
    return EXECUTAVEIS.get(f'{origem}/{arquivo}')


_JIS2_REAIS = '燐痺雹榴墟咆哮'          # kanji do JIS nível 2 que aparecem de verdade nos textos Shift-JIS do executável
_OK_ABRE = re.compile(r'[$@%(\[0-9]')         # ASCII com que um texto do jogo pode começar


def _largura_cheia(t):
    """Só letras, algarismos e sinais de largura cheia (3+), com espaços: 'ＮＯ ＤＡＴＡ', '０１２３…'."""
    return len(re.findall('[０-９Ａ-Ｚａ-ｚ]', t)) >= 3 and all('！' <= c <= '～' or c in ' \u3000\n' for c in t)


def ler_executavel(origem, arquivo, b):
    cfg = _exe(origem, arquivo)
    base = cfg['base']
    ptr = _ponteiros(cfg['grupo'])
    ruido = set(getattr(P, 'EXE_RUIDO', {}).get(f'{origem}/{arquivo}', ()))
    confirmados = set(getattr(P, 'EXE_CONFIRMADOS', {}).get(f'{origem}/{arquivo}', ()))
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
            if t and i not in ruido and _OK.match(t) and contar(t, PERFIL):
                if not _identificador_ascii(t):
                    # A pointer points here: keep the whole string. Flag what still looks odd (one character,
                    # ASCII letters between Japanese) so that the import step refuses to change it unconfirmed.
                    info = dict(codificacao='utf-16le')
                    if i in confirmados:                    # odd-looking, but a person checked that it is text
                        info['revisado_a_mao'] = True
                    elif len(t.strip()) <= 1 or re.search(r'[^\x00-\x7f][A-Za-z][^\x00-\x7f]', t):
                        info['suspeito'] = True
                    out.append(Registro('executavel', origem, arquivo, f'0x{base + i:08X}', t, i, info=info))
                else:
                    # An ASCII identifier read as UTF-16 ('sqobject.h'); sometimes Japanese text follows right
                    # after its NUL (an ASCII name, then a Japanese word): export only that part.
                    ped = _pedacos_plausiveis(b[i:j], 'utf-16le')
                    if ped and ped[0][0] and i + ped[0][0] not in ruido:
                        o2, t2 = ped[0]
                        info = dict(codificacao='utf-16le')
                        if base + i + o2 not in ptr:
                            info['referencia'] = 'sem_ponteiro_direto'
                        out.append(Registro('executavel', origem, arquivo, f'0x{base + i + o2:08X}', t2, i + o2,
                                            info=info))
                i = j + 2
                continue
        i += 2
    ocupado = bytearray(len(b))

    def ocupar(r, enc='utf-16le'):
        n = len(r.texto.encode('cp932' if enc == 'shift_jis' else 'utf-16le'))
        ocupado[r.deslocamento:r.deslocamento + n] = b'\1' * n
    for r in out:
        ocupar(r)
    # Textos UTF-16 cujo começo não vem depois de dois NUL: depois de uma string de bytes que termina num só NUL, ou
    # depois de um campo de uma tabela (u16, ponteiro). Só com ponteiro direto para o início e aparência de texto.
    # (Exigir NUL antes escondeu 36 textos reais até a v2.1.1.)
    for i in range(2, len(b) - 1, 2):
        if base + i in ptr and not ocupado[i] and i not in ruido:
            try:
                t, _ = _u16z(b, i)
            except (UnicodeDecodeError, FormatoInvalido):
                continue
            # um ponteiro de outro overlay (todos usam o mesmo endereço) pode cair no meio de um texto: fica o inteiro
            k = i
            while k >= 2 and b[k - 2:k] != b'\0\0':
                k -= 2
            if k < i and _boa(b[k:i].decode('utf-16le', 'replace') + t):
                continue
            if _boa(t) and not _identificador_ascii(t):
                out.append(Registro('executavel', origem, arquivo, f'0x{base + i:08X}', t, i, info=dict(codificacao='utf-16le')))
                ocupar(out[-1])
    # Textos Shift-JIS misturados com ASCII (mensagens de erro do interpretador de scripts, lista do teste de som):
    # entre NULs, decodificam inteiros, só kanji comuns e sem kana de meia largura (código de máquina lido como texto).
    for m in re.finditer(rb'(?<=\x00)[^\x00]{4,}(?=\x00)', b):
        i = m.start()
        if any(ocupado[i:m.end()]) or i in ruido:
            continue
        try:
            t = m.group().decode('cp932')
        except UnicodeDecodeError:
            continue
        if re.search(r'[ -~]', t) and _OK.match(t) and not re.search(r'[｡-ﾟ]', t) and contar(t, PERFIL) >= 2 \
                and all(_jis1(c) or c in _JIS2_REAIS for c in t if '一' <= c <= '鿿'):
            info = dict(codificacao='shift_jis', desenvolvimento=True)
            if base + i not in ptr:
                # sem ponteiro, 2 ou 3 caracteres japoneses seguidos podem ser só código de máquina: exige 4
                if not re.search(r'[぀-ヿ一-鿿ー]{4}', t):
                    continue
                info['referencia'] = 'sem_ponteiro_direto'
            out.append(Registro('executavel', origem, arquivo, f'0x{base + i:08X}', t, i, info=info))
            ocupar(out[-1], 'shift_jis')
    # E os que não têm ponteiro direto para o início: o maior fim de trecho, até o NUL, só com caracteres de texto.
    from textdoc.varredura import finais_de_texto
    for i, t in finais_de_texto(b, _jis1):
        if i % 2 == 0 and i not in ruido and not any(ocupado[i:i + 2 * len(t)]) and (_boa(t) or _largura_cheia(t)) \
                and not _identificador_ascii(t) \
                and (any('぀' <= c <= 'ヿ' for c in t) or _largura_cheia(t)):
            while t[0] < '\x80' and not _OK_ABRE.match(t):      # letra ASCII colada antes do texto (um campo)
                t, i = t[1:], i + 2
            if base + i in ptr or contar(t, PERFIL) >= 3 or _largura_cheia(t):
                info = dict(codificacao='utf-16le')
                if base + i not in ptr:
                    info['referencia'] = 'sem_ponteiro_direto'
                out.append(Registro('executavel', origem, arquivo, f'0x{base + i:08X}', t, i, info=info))
                ocupar(out[-1])
    # Segunda passada: strings com forma de string que NENHUM ponteiro direto aponta. Podem ser lidas por
    # base + índice, por tabelas de deslocamentos, ou não ser usadas. A auditoria por intervalos (passo 12)
    # mostra se sobrou alguma.
    # Saem com info.referencia = 'sem_ponteiro_direto' só se nenhum u32 alinhado apontar para elas — uso no jogo a
    # confirmar (o passo 5 mostra se estão dentro de um bloco referenciado: base + deslocamento).
    from textdoc.varredura import regioes_com_forma_de_string
    # Real strings the automatic filter rejects (rare kanji of JIS level 2, no kana), reviewed by hand.
    for o in getattr(P, 'EXE_ACEITAR', {}).get(f'{origem}/{arquivo}', ()):
        try:                                         # a build whose text was moved may hold something else there
            t, fim = _u16z(b, o)
        except (UnicodeDecodeError, FormatoInvalido):
            continue
        if t and not ocupado[o]:
            # an automatic record inside this span (e.g. only the kana tail of the string) gives way to it
            out[:] = [r for r in out if not (o <= r.deslocamento < fim)]
            info = dict(codificacao='utf-16le', revisado_a_mao=True)
            if not contar(t, PERFIL):
                info['sem_japones'] = True               # a label already in Latin letters or signs in the original
            if base + o not in ptr:
                info['referencia'] = 'sem_ponteiro_direto'
            out.append(Registro('executavel', origem, arquivo, f'0x{base + o:08X}', t, o, info=info))
            ocupado[o:fim] = b'\1' * (fim - o)
    for o in getattr(P, 'EXE_ACEITAR_SJIS', {}).get(f'{origem}/{arquivo}', ()):
        fim = b.find(b'\0', o)
        try:
            t = b[o:fim].decode('cp932')
        except UnicodeDecodeError:
            continue
        if fim > o and not any(ocupado[o:fim]):
            info = dict(codificacao='shift_jis', revisado_a_mao=True)
            if base + o not in ptr:
                info['referencia'] = 'sem_ponteiro_direto'
            out.append(Registro('executavel', origem, arquivo, f'0x{base + o:08X}', t, o, info=info))
            ocupado[o:fim] = b'\1' * (fim - o)
    for ini, fim, cods in regioes_com_forma_de_string(b):
        if any(ocupado[ini:fim]):
            continue
        codec = cods[0]
        for o, t in _pedacos_plausiveis(b[ini:fim], codec):
            o += ini
            if o in ruido or (codec == 'utf-16le' and base + o not in ptr and _identificador_ascii(t)):
                continue
            enc = 'utf-16le' if codec == 'utf-16le' else 'shift_jis'
            # A string found by its shape can still have a direct pointer (e.g. it follows an ASCII name that ends
            # in a single NUL, which the first pass does not accept as a start). Only mark what really has none.
            info = dict(codificacao=enc)
            if base + o not in ptr:
                info['referencia'] = 'sem_ponteiro_direto'
            out.append(Registro('executavel', origem, arquivo, f'0x{base + o:08X}', t, o, info=info))
    return out


def _identificador_ascii(t):
    """True when most 'kanji' are two printable ASCII bytes (an ASCII name read as UTF-16LE).
    Hiragana from U+3041 to U+307E are also such a pair ('A0'…'~0'): a sentence with several kana is text."""
    kana = sum('぀' <= c <= 'ヿ' for c in t)
    if kana >= 3 and kana * 2 >= len(t.strip()):
        return False
    cjk = [c for c in t if ord(c) >= 0x100]
    par = [c for c in cjk if 0x20 <= ord(c) & 0xFF < 0x7F and 0x20 <= ord(c) >> 8 < 0x7F]
    return len(par) >= 2 and len(par) * 2 >= len(cjk)


def _jis1(c):
    """Kanji do JIS nível 1 (os comuns). Bytes de código lidos como texto caem quase sempre no nível 2."""
    try:
        x = c.encode('cp932')
    except UnicodeEncodeError:
        return False
    return len(x) == 2 and 0x889F <= (x[0] << 8 | x[1]) <= 0x9872


def _boa(t):
    if not _OK.match(t) or contar(t, PERFIL) < 2:
        return False
    kanji = [c for c in t if '一' <= c <= '鿿']
    if not all(_jis1(c) for c in kanji):
        return False
    tem_kana = any('぀' <= c <= 'ヿ' for c in t)
    # sem kana: só kanji comuns e pelo menos 2; letras ASCII no meio de japonês = bytes de código
    if not tem_kana and len(kanji) < 2:
        return False
    return not re.search(r'[^\x00-\x7f][A-Za-z][^\x00-\x7f]', t)


def _pedacos_plausiveis(trecho, codec):
    """[(deslocamento no trecho, texto)]: o trecho inteiro, se for bom; senão os pedaços depois de um lixo
    inicial (ex.: uma letra ASCII antes de um nome de cidade, onde o byte antes do texto é um campo)."""
    t = trecho.decode('utf-16le' if codec == 'utf-16le' else 'cp932', 'replace')
    # Shift-JIS no executável: no jogo só aparece em largura total (nomes de rãs e lojas). Meia-largura e ASCII
    # misturados são instruções ARM lidas como texto.
    if codec != 'utf-16le' and re.search(r'[\x00-\x7f｡-ﾟ]', t):
        return []
    if _boa(t):
        return [(0, t)]
    # Lixo antes do texto, sem NUL no meio: tabela de ponteiros (u32 0x021xxxxx lidos como 'Ȑ'), um campo de
    # 1 byte ('X'), código. Pega o MAIOR sufixo bom que começa num caractere japonês logo depois de um que não é.
    jp = re.compile(r'[぀-ヿ一-鿿！-～]')
    for k in range(1, len(t)):
        if jp.match(t[k]) and not (jp.match(t[k - 1]) and (not '一' <= t[k - 1] <= '鿿' or _jis1(t[k - 1]))):
            if _boa(t[k:]):
                o = len(t[:k].encode('utf-16le' if codec == 'utf-16le' else 'cp932', 'replace'))
                return [(o, t[k:])]
    return []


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
