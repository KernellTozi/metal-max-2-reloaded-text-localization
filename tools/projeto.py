"""Configuração do jogo. Preencha tudo que estiver marcado com PREENCHER. Os scripts do pipeline leem daqui."""
from pathlib import Path

NOME = 'Metal Max 2 Reloaded (JP)'
PLATAFORMA = 'NDS'
PERFIL = 'ja'                       # idioma de origem: 'ja', 'zh', 'ko', 'latino'
IDIOMA_ORIGEM_EN = 'Japanese'       # para os gráficos em inglês
IDIOMA_GETTEXT = 'ja_JP'

# Pastas com os arquivos do jogo JÁ EXTRAÍDOS (passo 0, ver PLATAFORMAS.md). Só leitura: nada é escrito nelas.
# A ordem importa: quando o mesmo caminho existe em duas origens, a última vale no jogo (ex.: update sobre base).
# pasta do jogo: projeto.py na raiz, ao lado de ferramentas/; repositório público: projeto.py dentro de tools/
_AQUI = Path(__file__).resolve().parent
_EXT = (_AQUI if (_AQUI / 'ferramentas').exists() else _AQUI.parent) / 'extraido'
FONTES = {
    'rom': str(_EXT / 'rom'),          # NitroFS fora dos PAK + sys/ (cabeçalho, banner, ARM9/ARM7, overlays descomprimidos)
    'pak': str(_EXT / 'pak'),          # membros de todos os PAK (pak/<caminho do pak>/<índice>_<nome>)
    'child': str(_EXT / 'child'),      # ROM interna child.srl (Download Play)
}
ORDEM_ORIGENS = list(FONTES)
IGNORAR = ()                        # prefixos de caminho a pular (ex.: 'sound/')

# Onde procurar UTF-16 na varredura (só onde o formato usa; em binários gera milhões de falsos trechos)
# MM2R usa UTF-16LE em quase todo texto (MSG, NAM, SET, ARR, executável). Fica de fora só o que é imagem/modelo/som.
import re as _re
_E_SYS = lambda arquivo: _re.search(r'(^|/)sys/(arm[79]|overlay9/overlay9_\d+)\.bin$', arquivo) is not None  # noqa: E731
_SEM_TEXTO = ('.tex', '.mog', '.ncgr', '.nclr', '.nscr', '.ncer', '.nanr', '.txl', '.plt', '.sdat', '.nftr', '.nbfc', '.nbfp')
# .NUT guarda strings em bytes (Shift-JIS): procurar UTF-16 nele só acha pares de Shift-JIS lidos errado.
UTF16_EM = lambda arquivo: not arquivo.lower().endswith(_SEM_TEXTO + ('.nut', '.txt', '.bat'))  # noqa: E731
PROCURAR_SJIS = True                # jogos antigos de PS1/PS2/DS costumam usar Shift-JIS
# Cobertura em Shift-JIS: scripts, executáveis, textos de desenvolvimento e todos os binários sem imagem/som.
# (executáveis em sys/ ficam de fora: PARTE_COM_TEXTO já converte o Shift-JIS deles para UTF-16)
SJIS_EM = lambda arquivo: not (arquivo.lower().endswith(_SEM_TEXTO) or _E_SYS(arquivo))  # noqa: E731

# Códigos de controle do jogo (regex). Comece amplo e refine olhando saida/textos_origem/codigos_controle.tsv
# Códigos de controle do MM2R (censo em saida/textos_origem/codigos_controle.tsv):
#  $_0..$_9 $_I $_K $_M $_N  variáveis (nome de membro, item, quantidade, dinheiro, inimigo)
#  $np $npN $nt $ntN $nm $nmN $nk $nc  nomes (protagonista, cidade natal, apelido, bicho de estimação…)
#  $BN $BI $BD  batalha (quem age, item, dano)   $WW $WP $WZ $WC $WQ $WT $WO  controle de janela/página
#  $WSA(a,b,c) $WSB(sim,não)  menus de escolha   $?s(m,f) $?m(sing,plural) $?r(a,b) $?rN/D(a,b)  condicionais
#  @wN espera   @k espera tecla   @xNNN @yNNN posição (telas do executável)   %d formato printf
REGEX_CODIGOS = (r'\$\?r(?:[0-9]+/[0-9]+)?\(|\$\?[sm] ?\(|\$WS[AB][0-9]?\(|\$W[A-Z]|\$B[A-Z]|\$_[0-9A-Z]|\$n[a-z][0-9]?'
                 r'|@ ?w[0-9]+|@k|@[xy][0-9]{3}|%(?:[0-9]+\$)?[-+#0 .0-9*]*[diufxXs%]')  # só dígitos ASCII: @x007２ = @x007 + texto

# Cobertura: só a parte de cada arquivo onde o formato guarda texto (None = arquivo inteiro).
def PARTE_COM_TEXTO(arquivo, dados):
    """.MSG: só TEXT e NAME (TCRC e NPCT são tabelas binárias).
    Executáveis (ARM9, ARM7, overlays): só trechos com forma de string — UTF-16 entre NULs alinhados em 2 e
    Shift-JIS entre NULs, decodificáveis do começo ao fim. Código de máquina lido como texto some; string de
    verdade (que sempre termina em NUL) fica. O que sobrar sem leitor é revisado à mão (RUIDO_REVISADO)."""
    a = arquivo.lower()
    if a.endswith('.msg'):
        import struct
        s, i = {}, 0
        while i + 8 <= len(dados):
            tag, tam = struct.unpack_from('<4sI', dados, i)
            s[tag] = dados[i + 8:i + 8 + tam]
            i += 8 + tam
        return s.get(b'TEXT', b'') + bytes(2) + s.get(b'NAME', b'')
    if _E_SYS(arquivo):
        from textdoc.varredura import trechos_com_forma_de_string
        return trechos_com_forma_de_string(dados)
    return None


def REGIOES_COM_TEXTO(arquivo, dados):
    """Passo 12 (auditoria por intervalos): onde, no arquivo ORIGINAL, o formato pode guardar texto.
    Mesmo critério de PARTE_COM_TEXTO, mas com deslocamentos reais. None = arquivo inteiro."""
    a = arquivo.lower()
    if a.endswith('.msg'):
        import struct
        out, i = [], 0
        while i + 8 <= len(dados):
            tag, tam = struct.unpack_from('<4sI', dados, i)
            if tag in (b'TEXT', b'NAME'):
                out.append((i + 8, i + 8 + tam, ['utf-16le']))
            i += 8 + tam
        return out
    if _E_SYS(arquivo):
        from textdoc.varredura import regioes_com_forma_de_string
        return regioes_com_forma_de_string(dados)
    return None


# Ordem das categorias nos .pot e nomes em inglês para gráficos e docs
CATEGORIAS = ['dialogos', 'nomes_falantes', 'mensagens_sistema', 'tabelas', 'descricoes', 'creditos', 'menu_interface', 'executavel',
              'texto_simples', 'scripts', 'varredura_candidatos']
NOMES_EN = {'dialogos': 'Dialogue', 'tabelas': 'Name lists', 'descricoes': 'Descriptions', 'menu_interface': 'Menu labels',
            'executavel': 'Executable strings', 'texto_simples': 'Plain text files', 'nomes_falantes': 'Speaker names',
            'mensagens_sistema': 'System and battle messages', 'creditos': 'Staff credits', 'scripts': 'Script literals (debug)'}
CATEGORIAS_INTERNAS = ('varredura_candidatos', 'listas_internas', 'scripts')

# Executáveis/overlays: nome do arquivo -> base do endereço virtual e largura dos ponteiros (ver PLATAFORMAS.md)
# ARM9 e overlays (descomprimidos no passo 0), chave 'origem/arquivo'. Todos os overlays carregam no mesmo endereço.
# grupo = programa (ponteiros só valem dentro do mesmo programa: ROM principal ou ROM interna de Download Play).
# codigo_ate = deslocamento no ARM9 a partir do qual só há dados (kit/exerefs.py: base de tabela, palavra de código).
EXECUTAVEIS = {'rom/sys/arm9.bin': dict(base=0x02000000, largura=4, endian='<', grupo='principal', codigo_ate=0xF9000),
               'child/rom/sys/arm9.bin': dict(base=0x02000000, largura=4, endian='<', grupo='child')}
EXECUTAVEIS.update({f'rom/sys/overlay9/overlay9_{i:04d}.bin': dict(base=0x02274CC0, largura=4, endian='<', grupo='principal')
                    for i in range(9)})

# Verificação profunda: extensões/assinaturas de formatos de recurso sem texto (modelos, texturas, áudio, vídeo)
PULAR_PROFUNDO = ('.bcwav', '.bcstm', '.sdat', '.wav', '.ogg', '.adx', '.hca', '.moflex', '.mods', '.pmf', '.bik', '.usm')
ASSINATURAS_RECURSO = (b'CGFX', b'CWAV', b'CSTM', b'RIFF', b'OggS', b'BMD0', b'BTX0', b'BCA0')

# Cobertura (passo 2): arquivos sem leitor cujos candidatos foram conferidos um a um e são só ruído (pixels, áudio…).
# Liste 'arquivo' ou 'origem/arquivo'. No MM4 foram 56 trechos em texturas/vídeos, todos ruído.
RUIDO_REVISADO = (
    # Formatos inteiros sem texto: todos os candidatos foram olhados (saida/textos_origem/varredura_candidatos.tsv).
    # COL = colisão de mapa, TCP = paletas/tabelas de batalha, ADB = animação de batalha, NCBR = gráfico Nitro,
    # MAP = mapa-múndi em blocos, NFTR = fontes. Os "textos" são bytes binários lidos como UTF-16/Shift-JIS.
    r're:\.(COL|TCP|ADB|NCBR|MAP|NFTR)$',
    'pak/pack_data.pak/008_SJIS2UNICODE.DAT',     # tabela de conversão Shift-JIS -> Unicode (todos os caracteres)
    'pak/pack_data.pak/011_UNICODE2SJIS.DAT',     # tabela de conversão Unicode -> Shift-JIS
    'pak/xls/data/pack_data.pak/033_MAP_INFOA.NAM',  # pool ASCII de IDs de mapa (lido como UTF-16 vira "kanji")
    'pak/xls/data/pack_data.pak/016_GUIDE_SHOUSAI.ARR', 'pak/xls/data/pack_data.pak/037_NINGEN_BOUGU.ARR',
    'pak/xls/data/pack_data.pak/038_NINGEN_BUKI.ARR', 'pak/xls/data/pack_data.pak/039_NINGEN_DOUGU.ARR',  # números
    'rom/sys/arm7.bin', 'child/rom/sys/arm7.bin',  # ARM7 (código do sistema/sem fio), 3 caracteres de instruções
    'rom/sys/banner.bin',                          # 1 caractere vindo do ícone (bitmap); os títulos foram exportados
    'rom/sys/overlay9/overlay9_0003.bin',          # 'slot_...' (ASCII) lido como UTF-16; o texto real foi exportado
    'pak/xls/npc/T06/pack_data.pak/026_T06_DOCKE_2F.MSG',  # 4 caracteres do texto lido desalinhado; as 3 páginas saíram
)

# Passo 12: trechos isolados revisados à mão — bytes de código/tabelas lidos como UTF-16 (kanji raros do JIS
# nível 2, letras ASCII no meio, sem NUL antes). Chave 'origem/arquivo', valor = deslocamento do trecho no arquivo.
# Alguns trechos (2 a 4 'caracteres' colados antes de duas strings reais) são o fim de uma tabela de ponteiros.
RUIDO_TRECHOS = {
    'rom/sys/arm9.bin': (0xa718, 0x6193c, 0x670c4, 0x7dd34, 0xb2f54, 0xb744a, 0x104e52, 0x105d7c, 0x1069ee, 0x107f90,
                         0x10909a, 0x109718, 0x10f4b0, 0x1109d0, 0x111970, 0x117a6a, 0x117cdc, 0x117eb4, 0x118568,
                         0x1185bc, 0x118806, 0x118dd2, 0x10907a, 0x11a7c4, 0x105d5c),
    'child/rom/sys/arm9.bin': (0x6ff4, 0x506de, 0x526c8, 0x57a70),
}
# Strings do executável SEM ponteiro direto que, revisadas, são ruído (não exportar). Deslocamento no arquivo.
# ASCII (nomes, modos de fopen, formatos) lido como UTF-16: 'Shop', '...Outer', '...rom', '*iii', 'P02P01@'.
EXE_RUIDO = {'rom/sys/arm9.bin': (0x118B5A, 0x11965E, 0x105D5C, 0x10667C, 0x110B00, 0x1178E8, 0x11843A, 0x118444),
             'child/rom/sys/arm9.bin': (0x5823A, 0x57FF6)}
# Strings reais SEM ponteiro direto que o filtro automático recusa (kanji raro do JIS nível 2, sem kana).
# Textos de uma letra só que o leitor marcaria como suspeitos (podem ser dados), conferidos: são palavras do jogo.
EXE_CONFIRMADOS = {
    'rom/sys/arm9.bin': (0x107EB2, 0x10B70A, 0x10B70E),     # animal; dois tamanhos
    'child/rom/sys/arm9.bin': (0x54182, 0x54186),           # os mesmos dois tamanhos, no Download Play
}
EXE_ACEITAR = {
    'rom/sys/arm9.bin': (
        0x113482, 0x113522, 0x11466e, 0x10676c,             # o último: 2 kana e um algarismo, depois de um campo
        # Achados na 2.2.0 seguindo os ponteiros (passo 05, apontados_fora_da_exportacao.tsv), todos com ponteiro direto:
        0x1097B0,                                           # carimbo do cartaz WANTED: começa com letra latina e leva %d
        0x11B63C, 0x11B65A, 0x11B662, 0x11B66C, 0x11B678, 0x11B682,   # rótulos da ficha de monstro, em inglês no original
        0x106616, 0x107F78, 0x107F86, 0x10B736, 0x10B754, 0x11220C,   # moeda, nível de hunter, pontos, OK, NG, nível
        0x111DD4, 0x111E86, 0x1123AC,                       # algarismos e sinais do teclado da tela de nome; nome desconhecido (só ？)
        0x1094FA,                                           # número da revisão, no menu de desenvolvimento
        0x1134A2, 0x113FC6, 0x11415E, 0x11416A, 0x114182, 0x1141D6, 0x114A92),   # nomes de efeitos do visualizador (só kanji)
    'child/rom/sys/arm9.bin': (0x5278C, 0x541AE, 0x541CC, 0x5607C, 0x56660, 0x56712, 0x56A98, 0x56C38, 0x5824A, 0x58256, 0x5828C),
    'rom/sys/overlay9/overlay9_0007.bin': (0x95AA, 0x95B6, 0x95EC),   # HP, SP e um rótulo só de kanji
}

# Campos das tabelas dos .NAM decididos olhando os bytes (passo 13, ajustar): cada um é provado de novo na ROM lida.
_A9, _X = 'rom/sys/arm9.bin', 'pak/xls/data/pack_data.pak/'
NAM_AJUSTES = {
    # três vetores u16 seguidos: o valor pequeno da fronteira é começo de texto nos dois vizinhos
    _X + '072_SYSWORD_ZOKUSEI.NAM': [('add', _A9, 0xFB1A2, 1)],
    _X + '053_SETUMEI_ZOKUSEI.NAM': [('add', _A9, 0xFB1B4, 2)],
    _X + '052_SETUMEI_TOKUSEI.NAM': [('add', _A9, 0xFB3B8, 2)],
    # 67 procurados; o "2" que vem depois é a 1ª bebida da lista dos bares (105 números de 32 bits). Reescrito como se fosse
    # referência, o bar mostra uma bebida sem nome e o jogo trava quando ela é escolhida (visto no jogo).
    _X + '076_WANTED_INFO.NAM': [('drop_last', _A9, 0x107470, 67, 0x10757C, 38)],
}

# Resíduos (passo 6): regras extras do jogo, antes das padrão. (função(registro) -> bool, visibilidade, motivo)
from textdoc.residuos import regra  # noqa: E402
import json as _json  # noqa: E402


def _info(campo, valor=True):
    def ler(r):
        i = r.get('info') or {}
        return (i if isinstance(i, dict) else _json.loads(i)).get(campo) == valor   # dict (lido) ou texto JSON
    return ler


# Literais de script (.NUT): só o que foi investigado sai como interno; o resto fica 'provavel' (confirmar no jogo).
REGRAS_RESIDUO = [
    (lambda r: r['categoria'] == 'scripts' and _info('chave_nome')(r), 'interno',
     'chave de busca de NAME_NPC/NAME_TOWN (CRC32 do nome em Shift-JIS): NÃO traduzir no script'),
    (lambda r: r['categoria'] == 'scripts' and 'samples/' in r['arquivo'], 'interno', 'código-fonte de exemplo do Squirrel'),
    (lambda r: r['categoria'] == 'scripts' and _info('depuracao')(r), 'interno',
     'depuração: função Debug/SelectD, print com \\n, arquivo de teste ou ★'),
    (lambda r: r['categoria'] == 'scripts', 'provavel', 'literal de script fora de função de depuração: confirmar no jogo'),
    (regra('categoria', r'^texto_simples$'), 'interno', 'nota de desenvolvimento (.TXT/.BAT)'),
]

# Fase 6: tabelas sem texto do jogo que também vão para repositorio/data/
DADOS_PUBLICOS_EXTRAS = ('saida/imagens/texturas_com_texto.tsv',)
# Arquivos públicos que podem ter caracteres japoneses sem ser texto do jogo (faixas de regex, comentário técnico)
PUBLICO_PODE_TER_ORIGEM = ('tools/leitores.py', 'tools/05_verificacao_profunda.py')
TROCAS_PUBLICO = ()
PROIBIDO_PUBLICO = ()
# ------------------------------------------------------------------ fonts and widths (step 14)
# The four fonts of the game. Evidence (docs/FONTS.md):
# - LC12.NFTR (12x11, 7111 glyphs) draws every character of every original text except the WANTED poster names
#   -> CONFIRMED by data: the general text font (dialogue, menus, descriptions).
# - 015_WTD16.NFTR (15x16, 104 glyphs) holds exactly the characters of the 42 names of 075_WANTED_DATA.NAM and
#   nothing else; the executable names it next to the WANTED poster textures -> the poster name font (CONFIRMED by data).
# - 004_ITEM.NFTR (13x14, 3724 glyphs) is named "Item" in the executable's font table. Seen in game: the menu of the title
#   screen and the lists of items, skills and status screens. A character missing there is a warning, because the list of
#   those screens may not be complete.
# - debug_LC_10.NFTR: same character set as LC12, 9x9; named by the debug menus (HYPOTHESIS: debug only).
ARQUIVOS_DE_FONTE = ('rom/LC12.NFTR', 'rom/debug_LC_10.NFTR', 'pak/pack_data.pak/004_ITEM.NFTR',
                     'pak/pack_data.pak/015_WTD16.NFTR')


def _wanted(f, rec):
    return f.endswith('075_WANTED_DATA.NAM') and rec['texto'] != '？？？？？？？？？'


def _jogo(f, rec):
    return rec['categoria'] not in ('scripts', 'texto_simples') and not _wanted(f, rec)


# (font file name, predicate(file, record), level when a character is missing, reason)
FONTES_DO_TEXTO = [
    ('LC12.NFTR', _jogo, 'error', 'general text font'),
    ('015_WTD16.NFTR', _wanted, 'error', 'WANTED poster name font'),
    ('004_ITEM.NFTR', _jogo, 'warning', '"Item" font: title menu and the item, skill and status lists'),
]

# Width groups (step 14, kit/widths.py): the widest ORIGINAL line of each group is the reference limit.
# 5th element = how the program draws the group (docs/IN_GAME_LIMITS.md): 1 pixel after every character of LC12; the speech
# window moves 6 pixels for an ASCII space whatever the font says (0x020C6D7E) and shows 236 pixels of text (measured: the
# text starts at 11, the frame at 248, and the widest original line draws 236).
_LC = dict(gap=1)
_FALA = dict(gap=1, space=6, window=236)
LARGURAS = [
    (lambda f, r: 'WANTED poster names', _wanted, '015_WTD16.NFTR'),
    (lambda f, r: f'table {f.rsplit("/", 1)[-1]}', lambda f, r: r['categoria'] == 'tabelas', 'LC12.NFTR', 'error', _LC),
    (lambda f, r: f'executable {f.rsplit("/", 1)[-1]}', lambda f, r: r['categoria'] == 'executavel', 'LC12.NFTR', 'error', _LC),
    ('dialogos', lambda f, r: r['categoria'] == 'dialogos', 'LC12.NFTR', 'error', _FALA),
    (lambda f, r: r['categoria'], _jogo, 'LC12.NFTR', 'error', _LC),
]
# Estimated width of one substitution ($_0, $np, %s…) in characters of the widest glyph (an ESTIMATE).
LARGURA_SUBSTITUICAO = 6
