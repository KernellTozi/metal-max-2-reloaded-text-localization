"""Every ```python block of docs/MODULES.md must run (the module examples are synthetic: no game data)."""
import contextlib
import io
import re
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
DOC = next((p for p in (TOOLS.parent / 'docs/MODULES.md', TOOLS.parent / 'repositorio/docs/MODULES.md') if p.is_file()),
           None)


@unittest.skipIf(DOC is None, 'docs/MODULES.md not found next to the tools')
class ModuleExamples(unittest.TestCase):
    def test_every_python_block_runs(self):
        blocks = re.findall(r'```python\n(.*?)```', DOC.read_text(encoding='utf-8'), re.S)
        self.assertGreaterEqual(len(blocks), 10)
        for n, code in enumerate(blocks):
            if code.strip().startswith('import sys; sys.path.insert'):
                continue                                   # the path line: the test already set it
            with self.subTest(block=n), contextlib.redirect_stdout(io.StringIO()):
                exec(compile(code, f'MODULES.md block {n}', 'exec'), {'__name__': f'example_{n}'})


if __name__ == '__main__':
    unittest.main()
