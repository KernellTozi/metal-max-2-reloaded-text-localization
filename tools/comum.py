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


SYS_FILES = ('rom/sys/arm7.bin', 'rom/sys/arm9.bin', 'rom/sys/banner.bin', 'rom/sys/header.bin')


def _ler_manifesto(m: Path) -> dict:
    import json
    return json.loads(m.read_text(encoding='utf-8'))


def manifesto(fs: dict | None = None) -> dict:
    """The extraction manifest (step 00) of the folders being read: {rom_sha256, manifest_sha256, code, title,
    folders}. Every source folder is checked, not only the first one: if they come from different extractions (or
    some have no manifest), 'mixed' lists why. Empty when no folder was made by step 00."""
    fs = fs or {k: Path(v) for k, v in P.FONTES.items() if v}
    achados = {}
    for origem, pasta in fs.items():
        if not Path(pasta).exists():
            continue
        m = Path(pasta).parent / 'manifesto.json'
        achados[origem] = m if m.is_file() else None
    com = {o: m for o, m in achados.items() if m}
    if not com:
        return {}
    roms = {}
    for o, m in com.items():
        roms.setdefault(_ler_manifesto(m).get('sha256'), []).append(o)
    m0 = next(iter(com.values()))
    d = _ler_manifesto(m0)
    out = dict(rom_sha256=d.get('sha256'), manifest_sha256=_sha256_arquivo(m0), code=d.get('codigo'),
               title=d.get('titulo'), folders={o: str(m) for o, m in achados.items()})
    mixed = []
    if len(roms) > 1:
        mixed.append('the source folders come from different ROMs: ' +
                     '; '.join(f'{",".join(os)} = {str(r)[:12]}…' for r, os in roms.items()))
    sem = sorted(o for o, m in achados.items() if m is None)
    if sem:
        mixed.append(f'source folder(s) {", ".join(sem)} have no extraction manifest (not made by step 00)')
    if mixed:
        out['mixed'] = mixed
    return out


def arquivos_esperados(man: dict, prefixo: str = '') -> set:
    """Paths (relative to the extraction folder) that step 00 wrote for this manifest."""
    out = {prefixo + s for s in SYS_FILES}
    for a in man.get('arquivos', []):
        if str(a.get('saida', '')).startswith('rom/'):
            out.add(prefixo + a['saida'])
    for o in man.get('overlays', []):
        out.add(prefixo + 'rom/' + o['saida'])
    for m in man.get('membros_pak', []):
        out.add(prefixo + 'pak/' + m['saida'])
    if man.get('rom_interna'):
        out |= arquivos_esperados(man['rom_interna'], prefixo + 'child/')
    return out


def conferir_extracao(fs: dict | None = None) -> dict:
    """Files in the source folders that the manifest does not list (left by an older extraction, or added by hand)
    and files the manifest lists that are missing. Nothing is deleted. {} when there is no manifest."""
    fs = fs or {k: Path(v) for k, v in P.FONTES.items() if v}
    sobras, faltam = [], []
    raizes = {}
    for pasta in fs.values():
        pasta = Path(pasta)
        if (pasta.parent / 'manifesto.json').is_file():
            raizes.setdefault(pasta.parent, []).append(pasta)
    for raiz, pastas in raizes.items():
        esperado = arquivos_esperados(_ler_manifesto(raiz / 'manifesto.json'))
        prefixos = tuple(p.name + '/' for p in pastas)
        real = {f.relative_to(raiz).as_posix() for p in pastas for f in p.rglob('*') if f.is_file()}
        sobras += sorted(real - esperado)
        faltam += sorted(x for x in esperado - real if x.startswith(prefixos))
    return dict(extra=sobras, missing=faltam) if raizes else {}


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
