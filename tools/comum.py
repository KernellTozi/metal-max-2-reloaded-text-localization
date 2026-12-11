"""Base dos scripts do pipeline: carrega projeto.py e leitores.py da pasta do jogo e percorre as fontes.

Estrutura de uma pasta de jogo (criada por criar_projeto.py):
  <JOGO>_TEXTOS/
    projeto.py        configuração do jogo (fontes, idioma, regex de códigos, regras…)
    leitores.py       leitores de formato do jogo (começa com os genéricos)
    ferramentas/      estes scripts + textdoc/
    saida/            tudo que os scripts geram (pode ser apagado e refeito)
    repositorio/      a versão publicável (docs em inglês, sem o texto do jogo)
As FONTES são pastas com os arquivos do jogo JÁ EXTRAÍDOS (só leitura). Extrair o sistema de arquivos (NitroFS,
RomFS, ISO, CPK, AFS…) é o passo 0 e depende da plataforma: veja PLATAFORMAS.md.
"""
from __future__ import annotations
import importlib.util
import sys
from pathlib import Path

FERR = Path(__file__).resolve().parent
RAIZ = FERR.parent
sys.path.insert(0, str(FERR))
from textdoc import compressao as Z  # noqa: E402


def _carregar(nome):
    # pasta do jogo: projeto.py na raiz; repositório público: em tools/ junto dos scripts
    p = RAIZ / f'{nome}.py' if (RAIZ / f'{nome}.py').exists() else FERR / f'{nome}.py'
    if not p.exists():
        sys.exit(f'não achei {nome}.py (nem em {RAIZ} nem em {FERR})')
    spec = importlib.util.spec_from_file_location(nome, p)
    m = importlib.util.module_from_spec(spec)
    sys.modules[nome] = m
    spec.loader.exec_module(m)
    return m


P = _carregar('projeto')
L = _carregar('leitores')
SAIDA = RAIZ / 'saida'


def fontes(substituir: dict | None = None):
    """{origem: pasta}. `substituir` troca as pastas (para exportar uma tradução com os mesmos caminhos)."""
    f = dict(P.FONTES)
    if substituir:
        f.update(substituir)
    r = {k: Path(v) for k, v in f.items() if v}
    if not r or not any(p.exists() for p in r.values()):
        sys.exit('Nenhuma pasta de FONTES existe (projeto.py): aponte para as pastas com os arquivos do jogo já extraídos.')
    # Leitores que consultam outros arquivos (ponteiros do executável, tabelas de chaves) precisam das MESMAS
    # pastas que estão sendo lidas — não das de projeto.py — ao exportar uma tradução.
    if hasattr(L, 'definir_fontes'):
        L.definir_fontes(r)
    return r


def arquivos(substituir: dict | None = None, descomprimir: bool = True):
    """Gera (origem, caminho relativo com '/', dados, compressão) de todas as fontes, em ordem."""
    for origem, pasta in fontes(substituir).items():
        if not pasta.exists():
            print(f'aviso: fonte {origem} não encontrada: {pasta}')
            continue
        for f in sorted(p for p in pasta.rglob('*') if p.is_file()):
            rel = f.relative_to(pasta).as_posix()
            if any(rel.startswith(x) for x in getattr(P, 'IGNORAR', ())):
                continue
            d = f.read_bytes()
            comp = ''
            if descomprimir:
                r = Z.arquivo_inteiro(d)
                if r:
                    comp, d = r
            yield origem, rel, d, comp


def args_fontes(argv):
    """Lê 'origem=pasta' da linha de comando e '--saida nome'. Devolve (substituir, nome_saida)."""
    sub, nome, i = {}, None, 0
    while i < len(argv):
        a = argv[i]
        if a == '--saida':
            nome = argv[i + 1]; i += 2; continue
        if '=' in a:
            k, v = a.split('=', 1); sub[k] = v
        i += 1
    return sub, nome


# ---------------------------------------------------------------- provenance of every report
def _sha256_arquivo(p: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for bloco in iter(lambda: f.read(1 << 20), b''):
            h.update(bloco)
    return h.hexdigest()


def manifesto(fs: dict | None = None) -> dict:
    """The extraction manifest (step 00) of the folders being read: {rom_sha256, manifest_sha256, code, title}.
    Empty when the folders were not made by step 00."""
    fs = fs or {k: Path(v) for k, v in P.FONTES.items() if v}
    for pasta in fs.values():
        m = Path(pasta).parent / 'manifesto.json'
        if m.is_file():
            import json
            d = json.loads(m.read_text(encoding='utf-8'))
            return dict(rom_sha256=d.get('sha256'), manifest_sha256=_sha256_arquivo(m), code=d.get('codigo'),
                        title=d.get('titulo'))
    return {}


def proveniencia(fs: dict | None = None, **extra) -> dict:
    """What made a report and from which ROM: written into every report so an old file cannot pass for a new one."""
    import datetime
    try:
        from kit import VERSION
    except ImportError:
        VERSION = '?'
    return dict(tool=Path(sys.argv[0]).name, toolkit_version=VERSION,
                generated_utc=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                source=manifesto(fs), **extra)


def gravar_json(caminho: Path, obj: dict, prov: dict) -> None:
    import json
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dict(_provenance=prov, **obj), ensure_ascii=False, indent=1), encoding='utf-8')


def limpar_relatorios(pasta: Path, padroes=('*.tsv', '*.json')) -> None:
    """Remove the reports of an earlier run (only report files, only in this output folder)."""
    pasta = Path(pasta)
    if pasta.is_dir():
        for pad in padroes:
            for f in pasta.glob(pad):
                f.unlink()
