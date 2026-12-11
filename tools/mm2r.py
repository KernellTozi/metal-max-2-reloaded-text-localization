"""One entry point for the whole toolkit. Each command runs the numbered script of the same step (they keep working
on their own, with the same arguments).

    python -X utf8 -B tools/mm2r.py <command> [arguments of that step]
    python -X utf8 -B tools/mm2r.py help              list of commands
    python -X utf8 -B tools/mm2r.py pipeline          labels -> export -> pot -> audit -> refs (needs `extract` first;
                                                      writes no ROM)

Typical translation workflow:
    mm2r.py extract "<original.nds>"          00  extracted files + manifest (SHA-256 of the ROM)
    mm2r.py labels && mm2r.py export          11, 02  every text with stable keys
    mm2r.py pot                               03  one .pot per game file (header names the source ROM)
    mm2r.py progress <po folder>              18  done / pending / fuzzy per category
    mm2r.py validate <po folder> --rom=<original.nds> [--glyphs=…] [--files=…]
    mm2r.py build <po folder> --rom=<original.nds> --out=<new.nds> --bps --xdelta
"""
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMMANDS = {
    'extract': ('00_extrair_rom.py', 'extract the ROM (NitroFS, overlays, PAK members, Download Play child) + manifest'),
    'inventory': ('01_inventario.py', 'inventory of every extracted file'),
    'export': ('02_exportar.py', 'export every text with the game readers; coverage per file'),
    'pot': ('03_gerar_pot.py', 'gettext templates (.pot), one per game file'),
    'codes': ('04_codigos_e_medidas.py', 'control codes and size measurements'),
    'deep-check': ('05_verificacao_profunda.py', 'embedded compressed blocks, other encodings, executable references'),
    'residues': ('06_residuos.py', 'source-language text left in an exported translation'),
    'volumes': ('07_volumes.py', 'text volume per category'),
    'contact-sheets': ('09_folhas_de_contato.py', 'contact sheets of every image (needs Pillow)'),
    'classify-images': ('10_classificar_imagens.py', 'images with text (needs Pillow)'),
    'labels': ('11_rotulos_crc.py', 'script labels of the dialogue keys (CRC32)'),
    'audit': ('12_auditoria_cobertura.py', 'byte-range coverage audit of the export'),
    'refs': ('13_referencias_nam.py', 'tables that point into the .NAM string pools'),
    'validate': ('14_validar_traducao.py', 'check a translation (codes, fonts, widths, provenance) + dry run'),
    'build': ('15_montar_rom.py', 'build the translated ROM and BPS/xdelta patches (validated first)'),
    'roundtrip': ('16_ida_e_volta.py', 'toolkit self-test on the whole game (identity + pseudo-translation)'),
    'graphics': ('17_graficos.py', 'export images to PNG / rebuild TEX, NCGR, NSCR, NCLR from edited PNGs'),
    'progress': ('18_traducao.py', 'translation progress per category', ['progress']),
    'repeats': ('18_traducao.py', 'same original translated in different ways', ['repeats']),
    'glossary-export': ('18_traducao.py', 'glossary template from the name tables', ['glossary-export']),
    'glossary-check': ('18_traducao.py', 'entries that miss a glossary term', ['glossary-check']),
    'jsonl': ('18_traducao.py', 'every entry with context (map, speaker, label, limits) as JSON lines', ['jsonl']),
    'group': ('18_traducao.py', 'dialogues grouped by map, speaker or event', ['group']),
}
PIPELINE = ['labels', 'export', 'pot', 'audit', 'refs']


def run(cmd, args):
    script, _, *pre = COMMANDS[cmd]
    sys.argv = [str(HERE / script)] + (pre[0] if pre else []) + list(args)
    try:
        runpy.run_path(str(HERE / script), run_name='__main__')
    except SystemExit as e:
        if e.code not in (None, 0):
            return e.code if isinstance(e.code, int) else 1
    return 0


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('help', '-h', '--help'):
        print(__doc__)
        for k, (s, d, *_) in COMMANDS.items():
            print(f'  {k:16} {s:28} {d}')
        return 0
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == 'pipeline':
        for c in PIPELINE:
            print(f'== {c}')
            rc = run(c, args if c in ('export', 'audit', 'refs') else [])
            if rc:
                return rc
        return 0
    if cmd not in COMMANDS:
        print(f'unknown command {cmd!r}; try: mm2r.py help')
        return 2
    return run(cmd, args)


if __name__ == '__main__':
    sys.exit(main())
