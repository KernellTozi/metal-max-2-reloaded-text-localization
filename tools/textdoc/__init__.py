"""textdoc: núcleo genérico para localizar, exportar e documentar TODO texto de um jogo, e depois conferir uma tradução.

Não depende de jogo nem de plataforma. Só biblioteca padrão do Python (3.11+).

Módulos:
- alfabetos   : o que conta como "caractere do idioma de origem" (japonês, coreano, chinês, latino…)
- varredura   : acha trechos de texto em bytes (UTF-8, UTF-16, Shift-JIS, EUC, tabela própria .tbl)
- busca_relativa : acha texto em codificação desconhecida pela diferença entre letras (técnica clássica de ROM hacking)
- compressao  : LZ10, LZ11, BLZ (3DS), Yaz0, LZ77 de GBA/DS, e a caça a blocos comprimidos no meio de arquivos
- ponteiros   : índice de ponteiros (u16/u32, LE/BE, com base) para saber se uma string ainda é usada
- registros   : o formato comum de saída (TSV com escapes) que todo o resto usa
- cobertura   : prova de cobertura (achado na varredura x exportado pelos leitores), arquivo por arquivo
- codigos     : censo de códigos de controle a partir de um regex
- pot         : modelos gettext (.pot), convenção usual dos jogos Metal Max ({END TEXTBOX}, <!empty>)
- residuos    : o que sobrou do idioma de origem numa tradução, classificado por visibilidade
- volumes     : volume de texto por categoria (original x tradução)
- graficos    : gráficos de barras em SVG, sem dependências
"""
__version__ = '1.0'
