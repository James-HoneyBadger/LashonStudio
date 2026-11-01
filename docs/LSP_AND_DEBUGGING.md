# LSP and Debugging

Lashon includes a language server (completions, hover, symbols,
formatting), refactoring/formatting engines, a Debug Adapter Protocol handler,
and a localized error catalog. This page documents what each piece actually
does, including the gaps.

---

## Language server

### Starting it

```bash
lashon lsp --config my_lang.yaml [--grammar grammar.peg] --stdio
```

| Flag | Meaning |
|---|---|
| `--config`, `-c` | language config file (required) |
| `--grammar` | PEG grammar for syntax diagnostics (default: `grammar.peg` beside the config) |
| `--port`, `-p` | socket port (default 8080) |
| `--stdio` | use stdin/stdout JSON-RPC |

**Transport status:** `--stdio` is implemented via `LSPServer.run_stdio()`. The
`--port` socket mode is accepted but **not implemented**; the process exits
without serving.

### Protocol coverage

`run_stdio` implements a JSON-RPC loop for:

- `initialize`, `initialized`, `shutdown`, `exit`
- `textDocument/didOpen`, `didChange`, `didClose` (each publishes
  `textDocument/publishDiagnostics`)
- `textDocument/completion`, `hover`, `documentSymbol`, `formatting`,
  `signatureHelp`

Unknown requests receive a JSON-RPC `-32601` error; unknown notifications are
ignored. Definition, references, rename, and semantic highlighting are callable
directly through the server API but are not dispatched by the stdio loop; the
Studio and tests use the API directly.

**Known gap:** `initialize` still advertises `definitionProvider`,
`referencesProvider`, `renameProvider`, `documentHighlightProvider`, and
`workspaceSymbolProvider`. The stdio dispatcher above does not serve them yet;
clients should use the Python API until the loop is extended.

### Real syntax diagnostics

With a grammar available, every `didOpen`/`didChange` parses the document with
`PEGInterpreter`. A failure becomes an LSP diagnostic at the *actual* error
position, e.g. `y = ;` on line 2 produces:

```json
{"range": {"start": {"line": 1, "character": 0},
           "end":   {"line": 1, "character": 1}},
 "message": "Unexpected input at line 2, column 1: 'y = ;'",
 "severity": 1, "code": "parse-error", "source": "Lashon"}
```

The rendered source snippet is stripped from the message so editors show a
clean squiggle.

### Grammar intelligence

When the open document is the grammar file itself, the server uses
`GrammarIndex` instead of the lexical analyzer:

| Feature | Behaviour |
|---|---|
| hover | shows the rule pattern and definition line |
| definition | jumps to the rule definition |
| references | every occurrence of the rule name |
| rename | workspace edit replacing all occurrences |
| completion | rule names and built-in tokens (`IDENT`, `NUMBER`, `STRING`, `NEWLINE`, `EOF`) |
| document symbols | one symbol per rule |
| diagnostics | warnings for references to undefined rules |

| Capability | API | Status |
|---|---|---|
| initialize | `initialize(root_path=None)` → server capabilities dict | ✅ |
| didOpen | `handle_did_open(uri, content)` | ✅ |
| didChange | `handle_did_change(uri, changes, version)` | ✅ |
| didClose | `handle_did_close(uri)` | ✅ |
| completion | `completions(uri, position)` → `list[dict]` | ✅ |
| hover | `hover(uri, position)` → `dict \| None` | ✅ |
| signature help | `signature_help(uri, position)` | ✅ |
| document symbols | `document_symbols(uri)` | ✅ |
| formatting | `format_document(uri)` → `list[dict]` | ✅ |
| diagnostics | `diagnostics(uri)` + publish notifications | ✅ |
| definition | `definition(uri, position)` (grammar documents) | programmatic |
| references | `references(uri, position)` (grammar documents) | programmatic |
| rename | `rename(uri, position, new_name)` (grammar documents) | programmatic |
| rename/extract/inline | `RefactoringEngine` (not wired to stdio) | programmatic only |
| semantic highlighting | `SemanticHighlighter` | programmatic only |

### Programmatic use

```python
from lashon.config import LanguageConfig
from lashon.tooling.lsp import LSPServer
from lashon.tooling.lsp.lsp_server import Position

server = LSPServer(LanguageConfig.load("my_lang.yaml"))
server.initialize(root_path=".")

uri = "file:///program.src"
server.handle_did_open(uri, 'x = 1 ;\nprint x ;\n')

items = server.completions(uri, Position(line=1, character=6))
print([item["label"] for item in items])

info = server.hover(uri, Position(line=0, character=0))   # word at cursor
symbols = server.document_symbols(uri)
edits = server.format_document(uri)

server.handle_did_change(uri, [{"text": 'x = 2 ;\n'}], version=2)
server.handle_did_close(uri)
```

Behaviour notes:

- `hover` resolves the **word at the cursor** (not just the character under it)
  and returns `None` outside a word or for negative/out-of-range positions.
- Positions are zero-based LSP offsets; Lashon AST positions are 1-based,
  so conversions happen inside the server.
- Completions draw from keywords, functions, and operators in the loaded config.

### Refactoring engine

```python
from lashon.tooling.lsp.lsp_advanced import RefactoringEngine, CodeFormatter

refactor = RefactoringEngine()
refactor.build_symbol_table(source)
edits = refactor.rename("old", "new", source)          # list[TextEdit]
edits = refactor.extract_function(source, "name", ["a"], 3, 7)
edits = refactor.extract_variable(source, 4, 2, 4, 9, "value")
edits = refactor.inline_variable(source, "value", 5)
actions = refactor.generate_code_actions(diagnostics)
```

`TextEdit` carries `line`, `start_col`, `end_col`, and `new_text`; apply edits
from the end of the file backwards so offsets stay valid. The CLI
`refactor-rename` command applies them for you.

- `build_symbol_table` skips strings, comments, language keywords, and
  triple-quoted blocks, so `rename` edits code identifiers only.

### Formatter

```python
from lashon.tooling.lsp.lsp_advanced import CodeFormatter

CodeFormatter(tab_size=4).format(source)
```

The formatter normalises indentation and whitespace only; it is not a full
pretty-printer. It rewrites whitespace outside strings and comments only, and
preserves triple-quoted blocks verbatim. `lashon format` exposes it on the
command line.

### Semantic highlighting

`SemanticHighlighter` maps words to `SemanticToken`s with `TokenType` and
`TokenModifier` values. It is used by the Studio's editor and available for
editor integrations, but is not advertised over stdio.

---

## Debug adapter (DAP)

`lashon debug-launch FILE --config lang.yaml [--port 5678]` starts a real
Debug Adapter Protocol server over TCP. It compiles the program with source
maps, runs it in a worker thread, and pauses on language source lines.

```bash
lashon debug-launch projects/aurora/samples/fizzbuzz.aur \
  --config projects/aurora/language.yaml --port 5678
```

VS Code `launch.json`:

```json
{
  "type": "lashon",
  "request": "launch",
  "name": "Debug Aurora",
  "program": "${workspaceFolder}/samples/fizzbuzz.aur",
  "config": "${workspaceFolder}/language.yaml",
  "port": 5678
}
```

(Point the editor's debug adapter client at `tcp://127.0.0.1:5678`.)

### Supported requests

`initialize`, `launch`, `setBreakpoints`, `configurationDone`, `threads`,
`stackTrace`, `scopes`, `variables`, `evaluate`, `continue`, `next`, `stepIn`,
`stepOut`, `pause`, `terminate`, `disconnect`, `setExceptionBreakpoints`.

Breakpoint objects support `condition` (evaluated in the paused frame) and
`hitCondition` (stop only after N hits):

```json
{"line": 12, "condition": "i == 3"}
{"line": 12, "hitCondition": "5"}
```

`evaluate` with `"context": "watch"` registers the expression, after which the
`Watch` scope (variablesReference `2`) lists it with its current value.
Containers (lists, tuples, sets, dicts, and objects with `__dict__`) get a
`variablesReference` so clients can expand them.

Events: `initialized`, `stopped` (breakpoint/step/pause), `output`,
`terminated`, `exited`.

### How it works

- `PythonTranspiler` with `TranspileOptions(source_maps=True)` inserts
  `# @src N` markers and exposes `line_map` (generated Python line → source
  line).
- The debuggee runs in a thread with `sys.settrace`; the trace hook maps each
  Python line to a source line and compares it with breakpoints.
- When a breakpoint or step triggers, the thread blocks on an event while the
  adapter answers `stackTrace`, `variables`, and `evaluate`.
- Program output is forwarded as DAP `output` events; stdout is proxied in a
  thread-aware way so the server's own logging is unaffected.

### Limits

- One debug session and one client connection per server.
- Breakpoints are line-based; column and logpoint breakpoints are not
  implemented.
- `evaluate` uses the paused frame's globals/locals with full Python semantics;
  debug only trusted programs.
- Variable trees expand one level per request and stop at 100 children;
  `Locals` and `Watch` scopes are exposed (no globals scope).
- The program is transpiled to Python; native C/WASM/LLVM execution is not
  debugged.
- `Debugger`/`DebugAdapter` remain available as a lower-level controller for
  embedding.

## Localized errors

`ErrorLocalizer` formats catalogued diagnostics with optional source context.

```python
from lashon.tooling import ErrorLocalizer

localizer = ErrorLocalizer()                 # locale="en"
localizer.format("E001", got=";", expected=")")

localizer.format_with_context(
    "E001", source="print (1 + ;", line=1, col=14, filename="program.src",
    got=";", expected=")",
)
```

Output:

```
error[E001]: Unexpected token ';', expected ')'
 --> program.src:1:14
     |
   1 | print (1 + ;
                    ^ here
```

The caret line is fixed-width (it does not yet align under the exact column);
use `line`/`col` in the header for precise navigation.

### Behaviour

- `format(code, **kwargs)` fills `{placeholders}` from the catalog. If a
  placeholder is missing, the **raw template** is returned (no exception).
- Unknown codes return `[CODE]`.
- `format_with_context` adds the `error[CODE]:` prefix, file/line/column, and a
  caret line; it also prefixes the severity.
- `register_error(code, severity, template, category="custom")` adds entries at
  runtime.
- `load_translations(dict, locale=None)` and `load_translations_file(...)`
  register locale strings; `set_locale(...)` switches.
- Only `en` ships. `ErrorLocalizer("es")` falls back to the English catalog.
- `list_codes()` and `get_severity(code)` expose the catalog.

### Catalog

| Code | Severity | Template |
|---|---|---|
| `E001` | error | Unexpected token '{got}', expected '{expected}' |
| `E002` | error | Unterminated string literal |
| `E003` | error | Invalid number format: '{text}' |
| `E004` | error | Unexpected end of input |
| `E005` | error | Mismatched bracket: '{bracket}' |
| `E010` | error | Undefined variable: '{name}' |
| `E011` | error | Variable '{name}' already defined |
| `E012` | error | Cannot assign to '{name}' |
| `E013` | error | Undefined function: '{name}' |
| `E014` | error | Module '{name}' not found |
| `E020` | error | Type mismatch: expected '{expected}', got '{got}' |
| `E021` | error | Cannot apply operator '{op}' to types '{left}' and '{right}' |
| `E022` | error | Wrong number of arguments: expected {expected}, got {got} |
| `E023` | error | Cannot convert '{from_type}' to '{to_type}' |
| `E030` | error | Grammar rule '{rule}' is undefined |
| `E031` | error | Left recursion detected in rule '{rule}' |
| `E032` | error | Duplicate rule definition: '{rule}' |
| `W001` | warning | Variable '{name}' defined but never used |
| `W002` | warning | Unreachable code after return statement |
| `W003` | warning | Shadowing variable '{name}' from outer scope |
| `W004` | warning | Division by zero |
| `H001` | hint | Did you mean '{suggestion}'? |
| `H002` | hint | Consider using '{alternative}' instead |

---

## Wiring a real editor

1. Start `lashon lsp --config lang.yaml --stdio` from your extension and
   complete the `initialize` handshake.
2. For capabilities not yet served over stdio, run a small Python bridge (call
   `LSPServer` directly and forward results) or use the programmatic API from
   your extension's Node/Python host.
3. Generate a TextMate grammar and language configuration with
   `lashon extension --config lang.yaml`; see
   [PACKAGING.md](PACKAGING.md#vs-code-extension).
4. Surface `TypeChecker` results as diagnostics (see
   [TYPE_SYSTEM.md](TYPE_SYSTEM.md)).
5. Use `ErrorLocalizer` for message text so codes stay stable across locales.

---

## See also

- [CLI_REFERENCE.md](CLI_REFERENCE.md#editor-and-developer-tooling) — `lsp`,
  `format`, `refactor-rename`, `debug-launch`.
- [STUDIO_GUIDE.md](STUDIO_GUIDE.md) — the Studio reuses these analyzers.
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md) — LSP handshake problems.
