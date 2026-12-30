# Data dictionary

The tools were written by a Brazilian team, so file, column and category names are in Portuguese. This page translates them.

## Files in `data/`

| File | Contents |
|---|---|
| `mapa_de_textos.tsv` | **Text map**: one row per text, **without the text** (columns below). 32,705 rows. |
| `inventario_arquivos.tsv` | **File inventory**: all 16,665 files read, with size, SHA-1, signature, compression and raw-scan counts (`chars_utf8`, `chars_utf16`, `chars_sjis`). |
| `cobertura.tsv` | **Coverage**: for each file, Japanese characters found by the raw scan (`achado`) vs. exported by the readers (`exportado`), the difference (`faltando`) and the verdict (`situacao`: `ok`, or `ruido_revisado` = reviewed, binary noise). |
| `codigos_controle.tsv` | **Control-code census**: code, family, occurrences, entries, categories, example references. |
| `medidas.json` | **Measurements**: max/mode/p99 of lines per page and characters per line, per category. |
| `resumo.json` | **Summary** of the export (files read, records per category, failures). |
| `volumes.json` | Japanese characters and records per category (source of the chart in the README). |
| `texturas_com_texto.tsv` | **Images with text**: package, file, class, screen. |

## Columns of `mapa_de_textos.tsv`

| Column | Meaning |
|---|---|
| `categoria` | category (table below) |
| `origem` | origin: `rom` (loose NitroFS files and executables), `pak` (package members), `child` (Download Play program) |
| `arquivo` | file path. For `pak`, `<package path>/<member index>_<member name>`; for executables, `sys/arm9.bin`, `sys/overlay9/overlay9_000N.bin` |
| `chave` | key (see below) |
| `deslocamento` | byte offset of the text in the (decompressed) file |
| `vale_no_jogo` | "counts in game": always `sim` (yes) here, since there is no update that replaces files |
| `bytes_utf8` | size of the text in UTF-8 bytes |
| `paginas` | pages (NUL-separated parts) |
| `linhas_max` | most lines in one page |
| `codigos` | control codes used (arguments shortened to `(…)`) |
| `rotulo_script` | script label whose CRC32 is the dialogue ID (empty when not recovered) |
| `sha1_texto` | first 12 hex digits of the SHA-1 of the text after unescaping, to check your copy without publishing the text |

In your own export (`saida/textos_origem/*.tsv`) there are also:

- `texto`: the text. Escapes: `\n`, `\0` (NUL), `\t`, `\r`, `\\`.
- `info`: JSON with extra data.

| `info` field | Where | Meaning |
|---|---|---|
| `grupo`, `pagina`, `ordem_tcrc` | dialogue | byte offset of the text group, page inside it, position of the key in `TCRC` |
| `rotulo` | dialogue | recovered script label |
| `rotulo_origem` | dialogue | `direto` (label text found in scripts/executables), `inferido_mesmo_mapa` or `inferido_sem_confirmacao` (rebuilt by numeric variation: a hint, may be a CRC32 coincidence) |
| `referencia` | executable | `sem_ponteiro_direto`: no direct pointer found (reached as base + offset, or no reference found); see [EXECUTABLE_STRINGS.md](EXECUTABLE_STRINGS.md) |
| `suspeito` | executable | pointed to, but may be data (one character, or mixed with ASCII); refused unless `--allow-suspicious` |
| `revisado_a_mao` | executable | accepted by hand (`projeto.EXE_ACEITAR`): the shape filters do not see it, or would flag it as suspicious (`EXE_CONFIRMADOS`) |
| `sem_japones` | executable | already in Latin letters, digits or signs in the original (`exp:`, `OK`): translate it only if your language needs it |
| `mesmo_texto_que` | any | other keys with the same text (none in this game) |
| `npcs` | shop titles | NPC labels from `NPCT` that use this title |
| `indice` | `.NAM`, `.SET` | index of the string in the file |
| `registro`, `campos`, `tipo` | credits | record number, fields that point to this string, record type |
| `codificacao` | executable | `utf-16le`, or `shift_jis` for fixed fields in overlay 1 and the child |
| `idioma`, `capacidade_caracteres` | banner | language slot, size limit |
| `depuracao`, `compressao`, `linha` | scripts | debug string (`true`/`false`), container the file came from, line number in source files |

### Keys (`chave`)

| Format | Key | Example |
|---|---|---|
| `.MSG` dialogue | `<CRC32 of the label>:p<page>` | `B7BA6019:p0` |
| `.MSG` `NAME` | `NAME@<byte offset>` | `NAME@2` |
| `.NAM` | `c<offset in characters>` | `c2425` |
| `.SET` | entry index | `1` |
| `NAME_*.ARR` | hash (CRC32 of the Shift-JIS name) | `00096927` |
| `STAFF_LIST.ARR` | `record.field` | `12.0` |
| Executable | RAM address | `0x020F94D4` |
| Banner | `titulo_<language in Portuguese>` | `titulo_japones`, `titulo_ingles` |
| Compiled script | `L<n>`: index of the string literal in the file | `L56` |
| Script source, `.TXT`, `.BAT` | line number | `3` |
| `MAP_INFOA.NAM` | `b<offset in bytes>` (ASCII pool) | `b1` |

## Categories

| `categoria` | English | Rows |
|---|---|---:|
| `dialogos` | dialogue (`.MSG` pages) | 19,973 |
| `nomes_falantes` | shop window titles (`.MSG` `NAME` section) | 225 |
| `mensagens_sistema` | system, battle, shop and WANTED messages (`.NAM`) | 2,182 |
| `tabelas` | name lists (`.NAM`, `NAME_NPC.ARR`, `NAME_TOWN.ARR`) | 3,032 |
| `descricoes` | descriptions and hunting guide (`.SET`, `SETUMEI_*.NAM`, `GUIDE_*.NAM`) | 1,908 |
| `creditos` | staff credits | 450 |
| `executavel` | executable strings | 1,890 |
| `menu_interface` | DS menu title (banner) | 12 |
| `scripts` | script literals (`.NUT`) | 2,182 |
| `listas_internas` | internal map ID list (`MAP_INFOA.NAM`) | 826 |
| `texto_simples` | development notes (`.TXT`, `.BAT`) | 25 |
| `varredura_candidatos` | raw-scan fragments in files with no reader. Only in your own export, not in the map; all were reviewed and are noise. | 1,487 |

## Leftover classes (tool `06`)

| `visibilidade` | Meaning |
|---|---|
| `visivel` | visible in game |
| `provavel` | probably visible: confirm in game |
| `interno` | internal: debug, dev list, NPC lookup key or binary noise |
