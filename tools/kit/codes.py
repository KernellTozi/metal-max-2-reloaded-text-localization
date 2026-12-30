"""Structural parser and checker for the inline control codes of Metal Max 2: Reloaded.

A translation may change the words, and may move a *substitution* (a name, a number) to another place in the same
page, because the game fills those by name: 16 original entries already use `$_N` slots out of numeric order
(`$_2 … $_0 … $_3 … $_1`), which proves the slots are not consumed left to right. Everything that drives the
text box must stay exactly as it is:

| kind        | codes                                   | rule in a translation                                   |
|-------------|-----------------------------------------|---------------------------------------------------------|
| page        | NUL (`{END TEXTBOX}`)                   | same number of pages                                    |
| control     | `$WW $WP $WZ $WC $WQ $WT $WO`, `@k`,    | same sequence, page by page (same order, same values)   |
|             | `@wN` (pause), `@yNNN` (row)            |                                                         |
| step back   | `@xNNN` (NNN pixels to the left)        | in the control sequence, but its number is free: it depends on the words before it (`step_changes`) |
| choice      | `$WSA(…)`, `$WSA1(…)`, `$WSB(…)`         | in the control sequence; same number of options; each option keeps its own variables and conditions |
| condition   | `$?s(…)`, `$?m(…)`, `$?r(…)`, `$?rN/D(…)` | same conditions per page (any position), same option count, same N/D; **each branch keeps its own variables and nested conditions, in branch order** |
| variable    | `$_0…$_9 $_I $_K $_M $_N`, `$np… $nt…`,  | outside conditions/choices: same multiset per page (any position, any order); inside a branch or option: same multiset in THAT branch |
|             | `$nm… $nk $nc0`, `$BN $BI $BD`          |                                                         |
| printf      | `%d %s %5g %ls %.1f %x …`                 | same sequence (printf fills them left to right)         |

Arguments of choices and conditions are text: they are parsed recursively (a condition can hold variables and other
conditions; one original line nests five `$?r`). Each condition is compared as a tree: `$?s($_0,$_1)` and
`$?s($_1,$_0)` are different (the game shows option 1 or 2 depending on the condition, so swapping what the branches
hold swaps the meaning); moving words or variables inside the same branch is safe. A `$` or `@` that does not start a known code, an unclosed option
list and empty options are errors. Plain parentheses in text are ordinary characters; a stray `)` inside an option
list ends it early, which changes the option count and is reported.
"""
from __future__ import annotations

import collections
import re
from dataclasses import dataclass, field

CONTROL = re.compile(r'\$W[ZWPCQTO]|@ ?w[0-9]+|@k|@[xy][0-9]{3}')
VARIABLE = re.compile(r'\$_[0-9A-Z]|\$n[a-z][0-9]?|\$B[A-Z]')
CHOICE = re.compile(r'\$WS[AB][0-9]?\(')
CONDITION = re.compile(r'\$\?(r(?:[0-9]+/[0-9]+)?|s|m) ?\(')
PRINTF = re.compile(r'%(?:[0-9]+\$)?[-+#0 ]*(?:[0-9]+|\*)?(?:\.(?:[0-9]+|\*))?(?:hh|h|ll|l)?[diouxXeEfgGcsp%]')
STRAY = re.compile(r'\$[A-Za-z_?]|@ ?[A-Za-z]')


@dataclass
class Page:
    control: list = field(default_factory=list)          # ordered: ('ctl', code) / ('choice', name, n, option trees)
    variables: collections.Counter = field(default_factory=collections.Counter)   # outside any branch
    conditions: collections.Counter = field(default_factory=collections.Counter)  # (code, branch trees) at this level
    printf: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    steps: list = field(default_factory=list)            # the @xNNN codes with their numbers


def _norm(code: str) -> str:
    return code.replace(' ', '')


def _split_args(t: str, i: int):
    """t[i] is just after '('. Returns ([argument strings], index after ')') or raises ValueError."""
    depth, start, args = 0, i, []
    while i < len(t):
        c = t[i]
        if c == '(':
            depth += 1
        elif c == ')':
            if depth == 0:
                args.append(t[start:i])
                return args, i + 1
            depth -= 1
        elif c == ',' and depth == 0:
            args.append(t[start:i])
            start = i + 1
        i += 1
    raise ValueError('unclosed "(" after a choice/condition code')


def _branch(t: str, page: Page, printf: bool, depth: int):
    """Parse one option/branch; its variables and conditions stay inside it: returns its tree."""
    sub = Page()
    _parse_into(t, page, printf, depth, sub.variables, sub.conditions)
    return (tuple(sorted(sub.variables.items())), tuple(sorted(sub.conditions.items(), key=repr)))


def _parse_into(t: str, page: Page, printf: bool, depth: int, variables=None, conditions=None):
    top = depth == 0
    variables = page.variables if variables is None else variables
    conditions = page.conditions if conditions is None else conditions
    i = 0
    while i < len(t):
        m = CHOICE.match(t, i)
        if m:
            try:
                args, j = _split_args(t, m.end())
            except ValueError as e:
                page.errors.append(str(e))
                return
            if not top:
                page.errors.append(f'{m.group(0)} inside another code')
            if any(a.strip() == '' for a in args):
                page.errors.append(f'{m.group(0)}…): an option is empty')
            trees = tuple(_branch(a, page, printf, depth + 1) for a in args)
            page.control.append(('choice', m.group(0)[:-1], len(args), trees))
            i = j
            continue
        m = CONDITION.match(t, i)
        if m:
            try:
                args, j = _split_args(t, m.end())
            except ValueError as e:
                page.errors.append(str(e))
                return
            trees = tuple(_branch(a, page, printf, depth + 1) for a in args)
            conditions[(f'$?{m.group(1)}', trees)] += 1
            i = j
            continue
        m = CONTROL.match(t, i)
        if m:
            if not top:
                page.errors.append(f'{m.group(0)} inside the options of a choice/condition')
            c = _norm(m.group(0))
            page.control.append(('ctl', '@x' if c.startswith('@x') else c))
            if c.startswith('@x'):
                page.steps.append(c)
            i = m.end()
            continue
        m = VARIABLE.match(t, i)
        if m:
            variables[m.group(0)] += 1
            i = m.end()
            continue
        if printf:
            m = PRINTF.match(t, i)
            if m:
                page.printf.append(m.group(0))
                i = m.end()
                continue
        m = STRAY.match(t, i)
        if m:
            page.errors.append(f'unknown code {t[i:i + 4]!r}')
        i += 1


def tree_text(tree) -> str:
    """Readable form of a branch tree: '$_0 $?s(... | ...)'."""
    vs, cs = tree
    parts = [f'{v}' + (f'x{n}' if n > 1 else '') for v, n in vs]
    parts += [cond_text(c) + (f'x{n}' if n > 1 else '') for c, n in cs]
    return ' '.join(parts) or '-'


def cond_text(cond) -> str:
    code, trees = cond
    return f'{code}(' + ' | '.join(tree_text(t) for t in trees) + ')'


def parse(text: str, printf: bool = False) -> list[Page]:
    """One Page per NUL-separated page."""
    pages = []
    for part in text.split('\0'):
        p = Page()
        _parse_into(part, p, printf, 0)
        pages.append(p)
    return pages


def uses_printf(text: str) -> bool:
    return bool(PRINTF.search(text))


def compare(original: str, translation: str, printf: bool | None = None) -> list[str]:
    """Problems that would change how the game handles the text ([] = structurally equivalent)."""
    if printf is None:
        printf = uses_printf(original)
    a, b = parse(original, printf), parse(translation, printf)
    out = []
    if len(a) != len(b):
        return [f'{len(b)} pages instead of {len(a)} ({{END TEXTBOX}} count)']
    orig_errors = {e for p in a for e in p.errors}
    for n, (pa, pb) in enumerate(zip(a, b)):
        where = f'page {n + 1}: ' if len(a) > 1 else ''
        for e in pb.errors:
            if e not in orig_errors:
                out.append(where + e)
        if pa.control != pb.control:
            out.append(where + f'window/pause/choice codes changed: {_fmt(pa.control)} -> {_fmt(pb.control)}')
        if pa.variables != pb.variables:
            out.append(where + f'substitutions changed: missing {dict(pa.variables - pb.variables)} '
                               f'extra {dict(pb.variables - pa.variables)}')
        if pa.conditions != pb.conditions:
            miss = ', '.join(cond_text(c) for c in (pa.conditions - pb.conditions).elements()) or '-'
            extra = ', '.join(cond_text(c) for c in (pb.conditions - pa.conditions).elements()) or '-'
            out.append(where + f'conditions changed (count, options, or what each branch holds): missing {miss}; '
                               f'extra {extra}')
        if pa.printf != pb.printf:
            out.append(where + f'printf formats must keep their order: {pa.printf} -> {pb.printf}')
    return out


def step_changes(original: str, translation: str) -> list[str]:
    """@xNNN steps the drawing position back by NNN pixels: the number depends on the width of the words before it, so a
    translation has to work out its own. Returns one note per page where the numbers changed or stayed although the text
    before them changed (never an error; the code itself may not be added or removed: see compare)."""
    out = []
    a, b = parse(original), parse(translation)
    for n, (pa, pb) in enumerate(zip(a, b)):
        where = f'page {n + 1}: ' if len(a) > 1 else ''
        if pa.steps and original != translation:
            same = pa.steps == pb.steps
            out.append(where + (f'{" ".join(pa.steps)} kept, but the words before them changed' if same else
                                f'{" ".join(pa.steps)} -> {" ".join(pb.steps)}')
                       + ': @xNNN goes back NNN pixels from the end of the text already drawn; work out each number')
    return out


# Seen in game: a help text with "5% n..." stopped the game, because the program passes the text to its printf.
PERCENT_LEVEL = 'error'


def percent_changes(original: str, translation: str) -> str | None:
    """Text of the data files can go through the game's printf: an ASCII % that the original does not have is read as the
    start of a format and can stop the game. Returns the problem, or None."""
    a, b = original.count('%'), translation.count('%')
    if a != b:
        return (f'{b} ASCII % instead of {a}: the game reads % and the next letters as a printf format (it can stop the '
                f'game). Write the full-width sign U+FF05')
    return None


def _fmt(seq):
    return ' '.join(x[1] if x[0] == 'ctl' else f'{x[1]}(' + ' | '.join(tree_text(t) for t in x[3]) + ')'
                    for x in seq) or '(none)'


def visible_text(text: str) -> str:
    """The text with every code removed (the options of choices/conditions stay: they are shown)."""
    t = CHOICE.sub('', text)
    t = CONDITION.sub('', t)
    t = CONTROL.sub('', t)
    t = VARIABLE.sub('', t)
    return PRINTF.sub('', t)
