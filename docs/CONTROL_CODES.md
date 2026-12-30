# Control codes

Text in *Metal Max 2: Reloaded* carries inline codes for names, numbers, pauses, window behaviour, choices and conditional words. The full census is in [`data/codigos_controle.tsv`](../data/codigos_controle.tsv): 81 distinct forms and 7,133 occurrences. For each form it lists the occurrences, the entries that use it, the categories and example references.

**Rule of thumb:** copy every code exactly, with its case, digits and brackets. Translate only the text *inside* the brackets of `$WS…(…)` and `$?…(…)`.

Meanings below are inferred from context across all occurrences (e.g. `$_M` is always followed by the currency sign). They are confirmed by the data, but not all were tested in game.

## Substitutions (a value is inserted)

| Code | Occurrences | Inserts |
|---|---:|---|
| `$_0` … `$_9` | 1,777 | Generic slots filled by the script or the battle engine: a member's name, a name or a number. `$_1` is the most common (1,167). `$_9` also appears right before 「 as a dynamic **speaker name**. |
| `$_I` | 403 | An item name |
| `$_K` | 91 | A count or quantity |
| `$_M` | 128 | An amount of money (always followed by the currency sign) |
| `$_N` | 313 | A vehicle or enemy name |
| `$np0` | 676 | The protagonist's name |
| `$np` | 119 | The name of the acting party member (system messages) |
| `$nt0`, `$nt` | 35 | The protagonist's title or nickname |
| `$nm0`, `$nm` | 4 | The player's hunter name (also in letters) |
| `$nk` | 11 | The name the player gave to a pet |
| `$nc0` | 1 | A name (one occurrence; *pending*) |
| `$BN` | 631 | Battle: the name of the acting unit |
| `$BI` | 17 | Battle: the item used |
| `$BD` | 8 | Battle: the damage number |
| `%d`, `%s`, `%f`… | 155 | C printf formats in executable strings and script debug prints. Keep them in the same order. |

**Grammar warning:** a substituted name or number cannot carry gender or plural information by itself. Write sentences that work for any value, or use the conditional codes below.

## Conditional words

| Code | Occurrences | Shows |
|---|---:|---|
| `$?s(male,female)` | 88 | The first word if the protagonist is male, the second if female |
| `$?m(plural,singular)` | 75 | Depends on the size of the party (party talking about "we" vs. "I") |
| `$?r(a,b)`, `$?rN/D(a,b)` | 6 | Random choice. `N/D` is the chance of the first option. One fortune-telling line nests five of them. |

The arguments are displayed text: translate them and keep the comma. A space before `(` (`$?s (`) also occurs. Do not copy it: an isolated run of the routine did not take the space (hypothesis), and `$?s(` works.

**Each branch keeps what it holds.** Words may change and move inside a branch, and a substitution may move inside
its own branch, but `$?s($_0,$_1)` → `$?s($_1,$_0)` is refused by step 14: the game picks the branch, so swapping
what the branches hold swaps the meaning. A substitution or a nested condition may not move from one branch to
another, or out of the condition. The same holds for the options of a choice (`$WSB(…)`). Outside any condition,
substitutions may still be reordered freely (16 original lines already use `$_N` out of order).

## Choices

| Code | Occurrences | Meaning |
|---|---:|---|
| `$WSB(yes,no)` | 26 | Two-option question; the arguments are the visible options |
| `$WSA(a,b,c…)` | 9 | List of options |
| `$WSA1(…)` | 1 | Variant of `$WSA` |

**The arguments are the menu options the player sees.** Translate them, keep the commas, and keep them short: they share the width of the choice window.

## Window and page control

| Code | Occurrences | Meaning |
|---|---:|---|
| `$WW` | 879 | Wait for a button press |
| `$WP` | 251 | End of a page or paragraph (new page in the same window) |
| `$WZ` | 144 | Close the window |
| `$WC` | 97 | Use the notice/result window |
| `$WQ` | 35 | Use the question window |
| `$WT` | 23 | Use the "enemy appears" window |
| `$WO` | 5 | Selection or number-entry window variant |
| `@wN` | 786 | Pause for N frames (`@w10` … `@w60`) |
| `@k` | 163 | Wait for a key, then continue in the same window |
| NUL (`\0` in the export) | — | Page break inside a dialogue group |

## Screen position (executable only)

| Code | Occurrences | Meaning |
|---|---:|---|
| `@xNNN` | 70 | Step **back**: move the drawing position NNN pixels to the left (3 ASCII digits) |
| `@yNNN` | 108 | Move the drawing position to row NNN |

These are used in the options and save screens to place labels and values in columns. `@xNNN` is **not** a column: it goes back from the end of the text already drawn, so the number depends on the width of the words before it. Work it out again for each translated line (step 14 reminds you). Until 2.1.2 this page called it a column; the program and a played translation show otherwise. The digits after the code are always three; a full-width digit right after them is text.

## Size budgets

From [`data/medidas.json`](../data/medidas.json). A full-width character is one unit; half-width letters are narrower in the proportional fonts, so Latin text usually fits more characters in the same width.

| Category | Lines per page (p99) | Characters per line (p99) | Max seen |
|---|---:|---:|---:|
| Dialogue | 3 | 17 | 44 |
| System messages | 11 | 18 | 39 |
| Descriptions | 11 | 18 | 22 |
| Name lists | 4 | 17 | 49 |
| Executable | 9 | 22 | 108 |
| Credits | 1 | 24 | 29 |
| Shop window titles | 1 | 9 | 9 |
