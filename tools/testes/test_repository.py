"""Publication audit of the repository itself (runs only when tools/ sits inside the public repository).

Checks, with no game data:
- no game files, ROMs, patches, translations or extracted images (by extension), nothing larger than 5 MB;
- no source-language (Japanese) characters in data, docs or tools, except the files that hold character-range
  regexes or escaped test strings (listed below);
- no local absolute paths (C:\\..., /home/<name>/..., /Users/<name>/...) and no e-mail addresses;
- every relative link in the Markdown files points to a file or folder that exists.
"""
import fnmatch
import re
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
ROOT = TOOLS.parent
IS_PUBLIC = TOOLS.name == 'tools' and (ROOT / 'README.md').is_file() and (ROOT / 'LICENSE').is_file()

FORBIDDEN_EXT = {'.nds', '.srl', '.pak', '.nftr', '.nut', '.msg', '.nam', '.set', '.arr', '.ncgr', '.nclr', '.nscr',
                 '.tex', '.po', '.pot', '.mo', '.bps', '.ips', '.xdelta', '.vcdiff', '.bak', '.tmp', '.sav', '.dsv'}
IMAGE_EXT = {'.png', '.bmp', '.gif', '.jpg', '.jpeg'}
JP = re.compile(r'[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff66-\uff9f]')
JP_ALLOWED = ('tools/leitores.py', 'tools/05_verificacao_profunda.py')
LOCAL = re.compile(r'(?<![A-Za-z])[A-Z]:\\Users\\|(?<![A-Za-z])C:[\\/][A-Za-z]|/home/[a-z][^/\s]*/|/Users/[A-Za-z][^/\s]*/')
EMAIL = re.compile(r'[\w.+-]+@(?!users\.noreply\.github\.com)[\w-]+\.[\w.]+')
TEXT_EXT = {'.py', '.md', '.tsv', '.json', '.txt', '.yml', '.yaml', '.svg', '.csv'}
LINK = re.compile(r'\]\(([^)\s]+)\)')


def ignored_patterns():
    """Patterns of the repository's .gitignore (directory patterns end with '/'; '!' negations are not used here)."""
    gi = ROOT / '.gitignore'
    if not gi.is_file():
        return []
    return [l.strip() for l in gi.read_text(encoding='utf-8').splitlines() if l.strip() and not l.startswith(('#', '!'))]


def is_ignored(rel, patterns):
    """True when git would not commit this path: a user who ran the tools has extraido/, saida/, ROMs, .po files…
    in the folder, and the audit is about what can be published, not about the user's local work."""
    parts = rel.split('/')
    for pat in patterns:
        if pat.endswith('/'):
            if any(fnmatch.fnmatchcase(c, pat[:-1].lstrip('/')) for c in parts[:-1]):
                return True
        elif fnmatch.fnmatchcase(parts[-1], pat) or fnmatch.fnmatchcase(rel, pat.lstrip('/')):
            return True
    return False


def files():
    patterns = ignored_patterns()
    for f in ROOT.rglob('*'):
        rel = f.relative_to(ROOT).as_posix()
        if f.is_file() and not rel.startswith('.git/') and '__pycache__' not in rel and not is_ignored(rel, patterns):
            yield f, rel


@unittest.skipUnless(IS_PUBLIC, 'runs inside the public repository only')
class Publication(unittest.TestCase):
    def test_gitignore_blocks_game_files(self):
        """Every forbidden extension and the tools' output folders are ignored by git."""
        patterns = ignored_patterns()
        falta = [e for e in sorted(FORBIDDEN_EXT | {'.bin', '.png'}) if not is_ignored(f'x/a{e}', patterns)]
        falta += [d for d in ('extraido', 'saida') if not is_ignored(f'{d}/a.txt', patterns)]
        self.assertEqual(falta, [])

    def test_no_game_files(self):
        bad = [rel for f, rel in files() if f.suffix.lower() in FORBIDDEN_EXT
               or (f.suffix.lower() in IMAGE_EXT and not rel.startswith('docs/img/'))
               or (f.suffix.lower() == '.bin') or f.stat().st_size > 5_000_000]
        self.assertEqual(bad, [])

    def test_no_source_language_text(self):
        bad = [rel for f, rel in files() if f.suffix in TEXT_EXT and rel not in JP_ALLOWED
               and not rel.startswith('tools/textdoc/') and JP.search(f.read_text(encoding='utf-8', errors='ignore'))]
        self.assertEqual(bad, [])

    def test_no_local_paths_or_emails(self):
        bad = []
        for f, rel in files():
            if f.suffix in TEXT_EXT:
                t = f.read_text(encoding='utf-8', errors='ignore')
                for rx in (LOCAL, EMAIL):
                    m = rx.search(t)
                    if m and rel != 'tools/testes/test_repository.py':
                        bad.append(f'{rel}: {m.group(0)}')
        self.assertEqual(bad, [])

    def test_markdown_links(self):
        bad = []
        for f, rel in files():
            if f.suffix != '.md':
                continue
            text = re.sub(r'```.*?```', '', f.read_text(encoding='utf-8'), flags=re.S)
            for link in LINK.findall(text):
                if re.match(r'[a-z]+:', link) or link.startswith('#'):
                    continue
                target = (f.parent / link.split('#', 1)[0]).resolve()
                if not target.exists():
                    bad.append(f'{rel} -> {link}')
        self.assertEqual(bad, [])


class EmptyReports(unittest.TestCase):
    """Reports are rewritten even when empty, with provenance first (comum.gravar_json / limpar_relatorios)."""

    def test_gravar_json_and_cleanup(self):
        import json
        import sys
        import tempfile
        sys.path.insert(0, str(TOOLS))
        import comum
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / 'old_problems.tsv').write_text('stale\n', encoding='utf-8')
            comum.limpar_relatorios(t)
            self.assertFalse((t / 'old_problems.tsv').exists())
            comum.gravar_json(t / 'r.json', {'problems': []}, {'tool_version': 'x', 'source_rom_sha256': None})
            d = json.loads((t / 'r.json').read_text(encoding='utf-8'))
            self.assertEqual(list(d)[0], '_provenance')
            self.assertEqual(d['problems'], [])


if __name__ == '__main__':
    unittest.main()
