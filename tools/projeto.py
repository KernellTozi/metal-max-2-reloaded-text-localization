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
EXECUTAVEIS = {'rom/sys/arm9.bin': dict(base=0x02000000, largura=4, endian='<', grupo='principal'),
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

# Resíduos (passo 6): regras extras do jogo, antes das padrão. (função(registro) -> bool, visibilidade, motivo)
from textdoc.residuos import regra  # noqa: E402
REGRAS_RESIDUO = [
    # (regra('arquivo', r'^debug/'), 'interno', 'menu de depuração'),
    # (regra('arquivo', r'name_npc'), 'visivel', 'nomes de NPC (rótulo de quem fala)'),
]

# Fase 6: tabelas sem texto do jogo que também vão para repositorio/data/
DADOS_PUBLICOS_EXTRAS = ('saida/imagens/texturas_com_texto.tsv',)
# Arquivos públicos que podem ter caracteres japoneses sem ser texto do jogo (faixas de regex, comentário técnico)
PUBLICO_PODE_TER_ORIGEM = ('tools/leitores.py', 'tools/05_verificacao_profunda.py')
TROCAS_PUBLICO = ()
PROIBIDO_PUBLICO = ()
