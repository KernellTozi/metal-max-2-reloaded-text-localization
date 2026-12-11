"""Line width in pixels, measured with the game's own fonts (NFTR advance widths).

The game does not wrap text: every line break is in the text itself, so a line that is too wide is cut or runs out
of its window. The real window sizes are not known for every screen, so the limits are measured from the ORIGINAL
text: for each group of texts (a category, or one table file) the widest original line that fits the screen is a width
the game shows (developer notes wider than the screen exist in the data and are ignored). A translated line wider than that is reported as a warning (it may still
fit: check it in game); a line wider than the screen (256 px) is an error.

Substitutions (`$_0`, `$np`, printf `%s`…) are filled at run time; their width is estimated with
projeto.LARGURA_SUBSTITUICAO (characters of the widest glyph of the font) and reported separately: an estimate, not a
measurement. When a condition has several alternatives, the widest one is chosen counting that estimate too (an
alternative made only of a substitution can be wider than a short literal one).
"""
from __future__ import annotations

import collections
import re

from kit import codes as C, nftr

SCREEN = 256
LINE = re.compile(r'\n')


class Font:
    def __init__(self, data: bytes):
        self.info = nftr.glyph_info(data)
        self.maps = nftr.cmap(data)
        self.data = data
        self._adv = {}
        widths = [self.advance(c) for c in self.maps]
        self.widest = max(w for w in widths if w is not None)

    def advance(self, code: int):
        if code not in self._adv:
            i = nftr.lookup(self.data, code)
            m = self.info['metrics'].get(i) if i is not None else None
            self._adv[code] = None if m is None else (m[2] if m[2] < 128 else m[2] - 256)
        return self._adv[code]

    def width(self, text: str) -> int:
        return sum(self.advance(ord(c)) or 0 for c in text)


def _flatten(t: str, font_width, sub_px=0):
    """(main text with the widest alternative of every condition, [choice option texts]). The width of an
    alternative = its visible text + sub_px per substitution (estimate of a name/number filled at run time)."""
    def est(x):
        return font_width(C.visible_text(x)) + sub_px * (len(C.VARIABLE.findall(x)) + len(C.PRINTF.findall(x)))
    out, opts, i = [], [], 0
    while i < len(t):
        m = C.CHOICE.match(t, i) or C.CONDITION.match(t, i)
        if m:
            try:
                args, j = C._split_args(t, m.end())
            except ValueError:
                out.append(t[i:]); break
            flat = [_flatten(a, font_width, sub_px) for a in args]
            if C.CHOICE.match(t, i):            # options are drawn as a list, one per line
                for a, sub in flat:
                    opts.append(a)
                    opts += sub
            else:                               # one alternative is shown: count the widest
                best = max(flat, key=lambda x: est(x[0]))
                out.append(best[0])
                opts += [o for _, sub in flat for o in sub]
            i = j
            continue
        out.append(t[i])
        i += 1
    return ''.join(out), opts


def lines(text: str, font_width=len, sub_px=0):
    """(page, line, visible text, number of substitutions) of every line. Window/pause codes have no width;
    choice options count as lines of their own; a condition counts with its widest alternative."""
    for p, page in enumerate(text.split('\0')):
        n = 0
        for ln in re.split(r'\n|\$WP', page):          # $WP starts a new page of the same window
            main, opts = _flatten(ln, font_width, sub_px)
            for part in [main] + opts:
                subs = len(C.VARIABLE.findall(part)) + len(C.PRINTF.findall(part))
                yield p, n, C.visible_text(part), subs
                n += 1


class Checker:
    """rules = [(group name or callable(file, record) -> group, predicate(file, record), font file name)];
    the first rule whose predicate accepts a record decides its group and font. Limits come from `records`."""

    def __init__(self, font_bytes: dict, rules, records, sub_chars: int = 6):
        self.fonts = {n: Font(b) for n, b in font_bytes.items()}
        self.rules = rules
        self.sub_chars = sub_chars
        self.limits = collections.defaultdict(int)
        self.where = {}
        for f, recs in records.items():
            for rec in recs.values():
                g = self.group(f, rec)
                if not g:
                    continue
                font = self.fonts[g[1]]
                for p, n, vis, subs in lines(rec['texto'], font.width, self.sub_chars * font.widest):
                    w = font.width(vis)
                    if self.limits[g] < w <= SCREEN:   # a line wider than the screen proves nothing
                        self.limits[g] = w
                        self.where[g] = (f, rec['chave'])

    def group(self, f, rec):
        for name, pred, font in self.rules:
            if font in self.fonts and pred(f, rec):
                return (name(f, rec) if callable(name) else name), font
        return None

    def check(self, f, rec, translation):
        g = self.group(f, rec)
        if not g:
            return []
        font, limit = self.fonts[g[1]], self.limits[g]
        out = []
        for p, n, vis, subs in lines(translation, font.width, self.sub_chars * font.widest):
            w = font.width(vis)
            est = w + subs * self.sub_chars * font.widest
            where = f'page {p + 1} line {n + 1}' if '\0' in translation else f'line {n + 1}'
            if w > SCREEN:
                out.append(('error', f'{where}: {w} px, wider than the screen ({SCREEN} px) in {g[1]}'))
            elif w > limit:
                out.append(('warning', f'{where}: {w} px, wider than every original line of "{g[0]}" '
                                       f'({limit} px); check in game'))
            elif subs and est > limit:
                out.append(('warning', f'{where}: {w} px + {subs} substitution(s) ~ {est} px (estimate) > '
                                       f'{limit} px of "{g[0]}"'))
        return out

    def table(self):
        """[(group, font, widest original line in px, file, key)] for the documentation."""
        return [dict(group=g[0], font=g[1], widest_original_px=w, example_file=self.where[g][0],
                     example_key=self.where[g][1]) for g, w in sorted(self.limits.items())]
