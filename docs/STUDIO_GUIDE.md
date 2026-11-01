# Lashon Studio Guide

Lashon Studio is the graphical language-design workbench. It wraps the
headless `LanguageStudio` (`src/lashon/ide/studio.py`) controller in a
Tkinter shell.

```bash
lashon-ide                      # opens the bundled Aurora project
lashon-ide projects/aurora      # open a project directory
lashon-ide path/to/language.yaml prog.aur
```

Requires `tkinter` (bundled with most CPython builds) **and a graphical
display** — an X11/Wayland session on Linux, Aqua on macOS, or the Win32
desktop. Without a display `lashon-ide` exits with a message pointing at the
headless equivalents instead of raising a Tcl traceback:

```
Lashon Studio needs a graphical display (X11/Wayland on Linux,
Aqua on macOS, Win32 on Windows) and a Python build with tkinter.

Headless alternatives with the same engine:
  lashon run <file> --config <language.yaml>   run a program
  lashon validate <language.yaml>              check a language
  lashon lsp --config <language.yaml> --stdio  editor integration
  lashon-rs run <grammar.peg> <program>        native, no Python
```

On a headless server use those commands, the `LanguageStudio` controller
(`src/lashon/ide/studio.py`), or forward a display (`ssh -X`).

---

## Themes

Lashon Studio ships with two families of palettes. The modern palettes are the
default; the CRT palettes preserve the phosphor look the project started with.

| Palette | Character |
|---|---|
| `studio` (default) | layered slate surfaces with an indigo accent |
| `midnight` | deep navy with a cyan accent |
| `graphite` | neutral greys with a copper accent |
| `daylight` | light surfaces with a blue accent |
| `green` | CRT green phosphor |
| `amber` | CRT amber phosphor |

Pick one at startup, from **View → Theme**, or from the theme button in the
header:

```bash
lashon-ide projects/aurora                      # studio
lashon-ide projects/aurora --theme midnight
LASHON_THEME=daylight lashon-ide projects/aurora
```

Theme switching is **live**. The window rebuilds in place in a few
milliseconds, keeping the open project, unsaved editor text, console history,
generated backends, problems, AST, variables, and the selected panes. The
choice is saved to `~/.config/lashon/studio.json` (or
`$XDG_CONFIG_HOME/lashon/studio.json`). Precedence is
`--theme` → `LASHON_THEME` → saved preference → `studio`.

The design system in `lashon.ide.theme` is the single source of truth. A
palette supplies surfaces, borders, text tones, and semantic colours; derived
tones (selection wash, raised surface, hover accent, readable on-accent text)
are computed so every palette stays legible. The same tokens feed:

| Element | Treatment |
|---|---|
| Chrome | In-window menu bar, flat toolbar with vector icons, project chip, theme selector |
| Editors | Dark or light surface, active-line gutter, accent keywords, success-toned strings, info-toned numbers, muted comments |
| Tabs | Flat tabs with a two-pixel accent underline and `*` dirty markers |
| Trees | Rows with an accent selection wash and type-aware colours |
| Console | Muted timestamps, semantic level colours, live entry counts |
| Pipeline | Vector status dots: muted idle, green ready, red failed |
| Dialogs | Styled command palette, prompts, shortcuts, and About windows |
| Status bar | State dot, project counts, caret position, clock |

Typography uses DejaVu Sans for interface text and DejaVu Sans Mono for code,
with platform fallbacks. Spacing follows a 4-pixel scale, and controls share
one height and padding rhythm.

## 1. Layout

```
File  Edit  Run  View  Samples  Help                              v5.1.0
Lashon STUDIO   Language workbench            [Aurora 1.0.0]   Theme
[+ New] [Open] [Save] | [Validate] [Parse] [Run] [Generate] | [Commands]
+---------------+---------------------------------------------------+
| PROJECT       | hello.aur | grammar.peg | language.yaml            |
| Aurora        |                                                   |
|  language.yaml|                syntax-highlighted editors          |
|  grammar.peg  |          (find / replace bar opens on demand)     |
|  samples      +---------------------------------------------------+
|   hello.aur   | OUTPUT   Console Canvas Variables Python C WASM ...|
| PIPELINE      |                                                   |
|  * Grammar    |      console / canvas / trees / generated code    |
| AT A GLANCE   |                                                   |
+---------------+---------------------------------------------------+
| * Run complete          rules 18 / samples 3 / Ln 6, Col 1  20:39 |
+-------------------------------------------------------------------+
```

| Pane | Purpose |
|---|---|
| **Menu bar and toolbar** | In-window File/Edit/Run/View/Samples/Help menus and flat action buttons with tooltips |
| **Project tree** | Language config, grammar, and every sample program (`Ctrl+P` opens files by name) |
| **Source editor** | Programs in your language |
| **Grammar editor** | PEG rules; validation runs 800 ms after typing stops |
| **Language editor** | YAML: metadata, keywords, operators, syntax options |
| **Console** | Timestamped output, timings, errors, backend summaries |
| **Canvas** | Live drawing surface: turtle statements paint here after every run |
| **REPL** | Statement-by-statement evaluation with a live canvas (Ctrl+R) |
| **Variables** | Namespace after a run |
| **Python / C / WASM / LLVM IR** | Generated output |
| **Pipeline** | Live status for Grammar → Parse → Run → Python/C/WASM/LLVM with coloured dots and Ready/Failed labels |
| **Problems** | Errors and warnings with a count badge; select a row to jump to the code |
| **AST** | Expandable syntax tree |
| **Welcome screen** | Empty-state home with Open/New/Aurora actions and recent projects |
| **Status bar** | State dot and message, project counts, caret position, clock |

### The Canvas tab

Anything the program draws lands on the **Canvas** tab, between Console and
Variables. The Studio repaints it after each run, switches to it when the
program actually drew something, and logs a summary such as
`canvas: 37 strokes, 89×77 units`. Text-only programs stay on the Console, and
an empty canvas shows a hint naming the statements that would fill it
(`FORWARD`, `LEFT`, `SETXY`, `CIRCLE`, `PENUP`, `CLS`…).

Drawing is a runtime feature, not a code-generation one, so it works for any
grammar that uses the turtle statement names. `projects/logo` is the worked
example; [GRAPHICS.md](GRAPHICS.md) documents the vocabulary and the export
formats (SVG, ASCII, JSON).

### The REPL tab

The last tab is an interactive session bound to the project's grammar — the
same engine as `lashon-repl`, inside the workbench. Type a statement, press
Enter, and it is evaluated against the editors' grammar; the caret stays in the
prompt, ↑/↓ walk history, and **Ctrl+R** jumps to it from anywhere.

```
>>> FD 100 ;
canvas: 1 strokes, 100×0 units
>>> RT 90 ;
canvas: 1 strokes, 100×0 units
>>> FD 60 ;
canvas: 2 strokes, 100×60 units
```

Every statement repaints the **Canvas** tab, so a drawing language can be
explored stroke by stroke. The REPL commands work too (`:help`, `:vars`, `:py`,
`:ast`, `:canvas …`, `:reset`); opening a project rebinds the session to that
project's grammar and starts a fresh namespace.

Failed parses and grammar validation open the **Problems** tab automatically.
The offending line is underlined in the editor with a red squiggle, and
selecting a problem moves the caret to its position in the right editor
(source or grammar).

---

## 2. First run

On startup the Studio tries to open the bundled Aurora project. You should see:

- title `Lashon Studio — Aurora`,
- `hello.aur` in the source tab,
- the project tree populated,
- `Grammar OK` in the status bar, with `rules 18 / samples 3` in the counts.

Press **F5**. The console shows:

```
14:39:02  Running program...
14:39:02  Hello, Aurora!
14:39:02  Designed in Lashon Studio.
14:39:02  Finished in 0.9 ms
```

The Python tab contains the transpiled program; the Variables tab shows the
namespace; the AST tab is populated.

---

## 3. Shortcuts

| Action | Keys |
|---|---|
| New project | `Ctrl+N` |
| Open project | `Ctrl+O` |
| Save project (optionally run) | `Ctrl+S` |
| Validate grammar | `Ctrl+Shift+V` |
| Parse + show AST | `F6` |
| Run program | `F5` |
| Generate all backends | `F7` |
| Undo / redo | `Ctrl+Z` / `Ctrl+Shift+Z` |
| Cut / copy / paste | `Ctrl+X` / `Ctrl+C` / `Ctrl+V` |
| Find in file | `Ctrl+F` |
| Replace in file | `Ctrl+H` |
| Go to line | `Ctrl+G` |
| Command palette | `Ctrl+Shift+P` |
| Quick open (project files) | `Ctrl+P` |
| Cycle editor tabs | `Ctrl+Tab` / `Ctrl+Shift+Tab` |
| Jump to source/grammar/config | `Ctrl+1` / `Ctrl+2` / `Ctrl+3` |
| Zoom in / out / reset | `Ctrl+=` / `Ctrl+-` / `Ctrl+0` |
| Toggle word wrap | `Alt+Z` |
| Focus the REPL | `Ctrl+R` |
| Shortcut cheat sheet | `F1` |

The command palette (`Ctrl+Shift+P`) lists every action with a description,
category, and accelerator. Filtering is fuzzy: a contiguous match wins, then
word-start and consecutive-character bonuses. Up/Down move the selection,
Enter runs it, and Esc dismisses it. Theme switching, zoom, wrap, export, and
all project actions are available without leaving the keyboard.

Quick open (`Ctrl+P`) filters the project's files with the same matcher and
loads the chosen sample.

### Find and replace

`Ctrl+F` opens the find bar above the editors; `Ctrl+H` also reveals the
replacement row. Matching is case-insensitive by default — the **Aa** button
switches to exact case. Every match is highlighted, the current match is
inverted, and the count updates as you type. `Enter` / `Shift+Enter` walk
forward and backward; **Replace** swaps the current match, **Replace all**
rewrites the buffer in one pass. The bar follows the active editor and closes
with `Esc`.

### Editor preferences

- **Zoom** (`Ctrl+=` / `Ctrl+-`) applies to all three editors and is saved.
- **Word wrap** (`Alt+Z`) is shared by all editors and saved.
- **Run on save** is a checkable item in the Run menu: when enabled, saving a
  project reruns the current program.
- **Recent projects** appear in **File → Open Recent** and on the welcome
  screen; the list is pruned when a directory disappears.

All preferences live in `studio.json` next to the theme.

---

## 4. Project format

A Studio project is a directory:

```
my-language/
├── language.yaml      # metadata, keywords, syntax options, grammar.rules
├── grammar.peg        # canonical editable grammar
├── samples/
│   ├── hello.my
│   └── demo.my
└── README.md
```

`language.yaml` is a normal Lashon language config, so the CLI can read it:

```yaml
name: Aurora
version: "1.0.0"
description: "A teaching language"
author: "You"

keywords:
  if: "if"
  while: "while"
  fn: "fn"
  print: "print"
  "true": "true"
  "false": "false"

syntax_options:
  single_line_comment: "//"
  require_semicolons: true

grammar:
  start: program
  skip_whitespace: true
  comments:
    - "//.*"
  rules:
    program: statement+
    statement: 'IDENT "=" expr ";"'
    expr: term (("+" / "-") term)*
    term: factor (("*" / "/") factor)*
    factor: NUMBER / IDENT / "(" expr ")"
```

### Save semantics

`Ctrl+S`:

1. parses the YAML editor into the project config,
2. parses and validates `grammar.peg`,
3. converts the grammar back into `grammar.rules` (one rule per line),
4. writes `language.yaml` and `grammar.peg`.

If the grammar is invalid, nothing is written and the error is shown in the
console. Saving is deliberately conservative: the CLI and Studio must agree.

---

## 5. Workflow

### Create a language

1. **New** → choose a parent directory → enter a name.
2. The Studio scaffolds a working starter language (functions, `if`, `while`,
   `print`, numbers, strings, booleans).
3. Edit `grammar.peg`.
4. Edit samples or write a program in the source tab.
5. **F5** to run.

### Open an existing config

**Open** chooses a directory; use **File → Open Language Config…** for a single
`.yaml`/`.json` file. Configs without a `grammar.peg` use `grammar.rules` from
YAML.

### Iterate on syntax

- Grammar edits trigger validation automatically. The status bar turns green
  (`Grammar OK`) or red (`Grammar error`).
- Parse errors appear in the console with rule and position.
- Use **F6** to inspect the AST when a backend output looks wrong.

### Generate targets

**F7** fills all four backend tabs. Failures are shown per tab as comments, and
the console lists which backends failed.

---

## 6. Headless controller

Everything the GUI does is available without Tkinter:

```python
from lashon.ide.studio import LanguageStudio

studio = LanguageStudio()
project = studio.open_project("projects/aurora")

print(project.summary())
# {'name': 'Aurora', 'version': '1.0.0', 'root': '...', 'rules': 18,
#  'keywords': 8, 'samples': 3}

result = studio.validate_grammar()
assert result.ok
print(result.text)          # Grammar OK — 18 rules

source = project.sample_path.read_text()
print(studio.run(source).text)

for backend, output in studio.generate_all(source).items():
    print(backend, output.ok, len(output.text))
```

### API summary

| Member | Returns |
|---|---|
| `open_project(path)` | `StudioProject` |
| `open_sample_project()` | bundled Aurora project |
| `new_project(name, parent)` | scaffolded `StudioProject` |
| `save_project()` | writes YAML + grammar, validates first |
| `validate_grammar(text=None)` | `StudioResult` (`value` = `Grammar`) |
| `parse(source=None)` | `StudioResult` (`value` = `SourceAST`) |
| `transpile(source=None)` | `StudioResult` (`value` = Python source) |
| `run(source=None)` | `StudioResult` (`value` = namespace) |
| `generate(backend, source=None)` | `StudioResult` (`value` = code) |
| `generate_all(source=None)` | `dict[str, StudioResult]` |
| `ast_tree(ast)` | nested dicts for a Treeview |
| `highlight_keywords()` | keyword list for editors |

`StudioResult` fields: `ok`, `text`, `error`, `diagnostics`, `elapsed_ms`,
`value`, `supported`, `warnings`. Failures are data, not exceptions.
`supported=False` marks deliberately partial output; all bundled backends
currently report `True`.

---

## 7. Language editor

The YAML editor is the source of truth for metadata and keywords. Changes are
applied when you validate, run, save, or generate. Useful fields:

| Field | Effect |
|---|---|
| `name`, `version`, `description`, `author` | project metadata |
| `keywords` | mapping of original → custom names (string shorthand supported) |
| `builtin_functions` / `functions` | built-in function metadata |
| `operators` | precedence/associativity for tooling |
| `syntax_options` | comments, terminators, indexing, feature toggles |
| `grammar.start` | start rule |
| `grammar.comments` | regex comment patterns |
| `grammar.skip_whitespace` | whitespace/comment policy |

Unknown keys and the `grammar:` block survive load and save, so editing a
single value with `lashon config set` never drops the grammar.

---

## 8. Keyword highlighting

The source editor highlights:

- keywords from `language.yaml` and literal keywords found in the grammar,
- strings, numbers, comments (`//`, `#`), and operators,
- function names before `(`,
- the grammar editor highlights `IDENT`, `NUMBER`, `STRING`, `NEWLINE`, `EOF`.

When keywords change, re-validate (`Ctrl+Shift+V`) to refresh highlighting.

---

## 9. Limitations

- One project per window; no multi-root workspace.
- Grammar validation is structural, not semantic.
- Backends are source emitters; the Studio does not invoke C/WASM/LLVM toolchains.
- Syntax highlighting re-tags the whole buffer, debounced by 30 ms, which is
  fine for sample-sized programs but not multi-megabyte files.
- The Studio is not a full IDE: no file rename, project-wide search, or
  version-control integration.
- GUI tests are skipped on machines without a display.

---

## 10. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Window does not open | `tkinter` missing or no display; use the CLI/controller |
| “Grammar invalid” after editing | fix the rule reported in the console |
| Save refuses | grammar must validate before writing |
| Generated C/WASM/LLVM looks sparse | the backends are minimal; inspect the AST and backend docs |
| Keywords not highlighted | re-validate after changing `language.yaml` |
| Sample will not run | check the console for the parse position and rule |

More: [TROUBLESHOOTING.md](TROUBLESHOOTING.md).
