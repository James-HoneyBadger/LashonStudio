"""``lashon play`` — a local playground for a language project.

Serves a single-page editor in the browser and exposes a tiny JSON API that
runs source through the studio pipeline (parse → transpile → execute) and
returns the generated Python, C, WASM, and LLVM output.
"""

from __future__ import annotations

import json
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

from lashon.ide.studio import LanguageStudio

_INDEX_HTML = """<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__ - Lashon Playground</title>
<style>
  :root {
    color-scheme: dark;
    --bg: #0b0e14;
    --panel: #10151d;
    --panel-2: #161c26;
    --border: #232b38;
    --border-soft: #1a2230;
    --fg: #e6ebf5;
    --muted: #8a96a8;
    --dim: #647084;
    --accent: #7c9cff;
    --accent-hover: #93adff;
    --accent-ink: #0a0d12;
    --accent-wash: #232d46;
    --green: #3ddc97;
    --red: #ff6b81;
    --yellow: #f6c177;
    --blue: #5cc8ff;
    --shadow: 0 18px 50px rgba(0, 0, 0, .35);
    --radius: 10px;
    --mono: "DejaVu Sans Mono", "JetBrains Mono", "Cascadia Code",
            ui-monospace, SFMono-Regular, Menlo, monospace;
    --sans: "DejaVu Sans", Inter, "Segoe UI", system-ui, sans-serif;
  }
  html[data-theme="light"] {
    color-scheme: light;
    --bg: #eef1f6;
    --panel: #ffffff;
    --panel-2: #f6f8fb;
    --border: #d5dce6;
    --border-soft: #e6ebf3;
    --fg: #18212e;
    --muted: #64748b;
    --dim: #8592a6;
    --accent: #3b6cf6;
    --accent-hover: #2f5ddb;
    --accent-ink: #ffffff;
    --accent-wash: #e7edfe;
    --green: #0f9d76;
    --red: #d64550;
    --yellow: #a16207;
    --blue: #0b7fc7;
    --shadow: 0 18px 50px rgba(30, 44, 70, .12);
  }
  * { box-sizing: border-box; }
  html, body { height: 100%; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--fg);
    font-family: var(--sans);
    display: flex;
    flex-direction: column;
    min-height: 100vh;
    -webkit-font-smoothing: antialiased;
  }
  button, textarea { font: inherit; }
  button { cursor: pointer; }

  /* ---- header ---- */
  header {
    display: flex;
    align-items: center;
    gap: 14px;
    padding: 14px 22px;
    border-bottom: 1px solid var(--border);
    background: var(--panel);
  }
  .brand { display: flex; align-items: center; gap: 12px; min-width: 0; }
  .mark {
    width: 34px; height: 34px; border-radius: 9px;
    background: linear-gradient(145deg, var(--accent), #a7b9ff);
    display: grid; place-items: center; flex: none;
    box-shadow: 0 6px 18px rgba(124, 156, 255, .28);
  }
  .mark svg { width: 18px; height: 18px; }
  .brand h1 { font-size: 16px; letter-spacing: -.01em; margin: 0; }
  .chip {
    font-size: 9px; font-weight: 700; letter-spacing: .12em;
    text-transform: uppercase; padding: 3px 6px; border-radius: 4px;
    background: var(--accent); color: var(--accent-ink);
  }
  .brand small { display: block; color: var(--muted); font-size: 12px; }
  .project {
    margin-left: auto; display: flex; align-items: center; gap: 10px;
    padding: 6px 12px; border: 1px solid var(--border);
    border-radius: 8px; background: var(--panel-2); min-width: 0;
  }
  .project .dot { width: 8px; height: 8px; border-radius: 50%;
                  background: var(--green); flex: none; }
  .project b { font-size: 13px; }
  .project span { color: var(--muted); font-size: 12px;
                  font-family: var(--mono); }
  .icon-button {
    display: inline-grid; place-items: center; width: 34px; height: 34px;
    border-radius: 8px; border: 1px solid var(--border);
    background: var(--panel-2); color: var(--muted);
  }
  .icon-button:hover { color: var(--fg); background: var(--border-soft); }
  .icon-button svg { width: 16px; height: 16px; }

  /* ---- layout ---- */
  main {
    flex: 1;
    min-height: 0;
    display: grid;
    grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr);
    gap: 1px;
    background: var(--border);
  }
  section { display: flex; flex-direction: column; min-width: 0;
            background: var(--bg); }
  .bar {
    display: flex; align-items: center; gap: 8px;
    padding: 8px 12px; border-bottom: 1px solid var(--border);
    background: var(--panel); min-height: 48px;
  }
  .bar .title {
    font-size: 10px; font-weight: 700; letter-spacing: .14em;
    text-transform: uppercase; color: var(--muted); margin-right: 4px;
  }
  .bar .spacer { flex: 1; }
  .hint {
    font-family: var(--mono); font-size: 11px; color: var(--dim);
    padding: 2px 6px; border-radius: 4px; background: var(--panel-2);
  }

  /* ---- buttons ---- */
  .button {
    display: inline-flex; align-items: center; gap: 7px;
    border: 0; border-radius: 7px; padding: 7px 13px;
    font-size: 12px; font-weight: 600; background: var(--panel-2);
    color: var(--fg); border: 1px solid var(--border);
  }
  .button svg { width: 13px; height: 13px; }
  .button:hover { background: var(--border-soft); }
  .button.primary {
    background: var(--accent); color: var(--accent-ink);
    border-color: transparent;
  }
  .button.primary:hover { background: var(--accent-hover); }
  .button.ghost { background: transparent; border-color: transparent;
                  color: var(--muted); padding: 6px 9px; }
  .button.ghost:hover { background: var(--panel-2); color: var(--fg); }
  .button:disabled { opacity: .55; cursor: wait; }

  /* ---- editor ---- */
  .editor {
    flex: 1; min-height: 0; display: flex; background: var(--bg);
    position: relative;
  }
  .gutter {
    flex: none; padding: 14px 10px 18px 14px; text-align: right;
    font-family: var(--mono); font-size: 13px; line-height: 1.6;
    color: var(--dim); background: var(--panel); border-right: 1px solid
    var(--border-soft); user-select: none; overflow: hidden; min-width: 46px;
    white-space: pre;
  }
  textarea {
    flex: 1; min-width: 0; border: 0; outline: 0; resize: none;
    padding: 14px 16px 18px; background: var(--bg); color: var(--fg);
    font-family: var(--mono); font-size: 13px; line-height: 1.6;
    tab-size: 2; caret-color: var(--accent);
  }
  textarea::selection { background: var(--accent-wash); }

  /* ---- output ---- */
  .tabs { display: flex; gap: 2px; overflow-x: auto; }
  .tabs button {
    background: transparent; border: 0; border-bottom: 2px solid transparent;
    color: var(--muted); padding: 9px 10px 7px; font-size: 12px;
    font-weight: 600; white-space: nowrap;
  }
  .tabs button:hover { color: var(--fg); }
  .tabs button.active { color: var(--fg);
                        border-bottom-color: var(--accent); }
  .status {
    display: inline-flex; align-items: center; gap: 7px;
    font-size: 11px; color: var(--muted); font-family: var(--mono);
    padding: 4px 9px; border-radius: 999px; background: var(--panel-2);
    border: 1px solid var(--border);
  }
  .status .dot { width: 7px; height: 7px; border-radius: 50%;
                 background: var(--muted); }
  .status.ok { color: var(--green); }
  .status.ok .dot { background: var(--green); }
  .status.error { color: var(--red); }
  .status.error .dot { background: var(--red); }
  .status.running { color: var(--yellow); }
  .status.running .dot { background: var(--yellow);
                         animation: pulse 1s infinite; }
  @keyframes pulse { 50% { opacity: .35; } }

  .output-wrap { flex: 1; min-height: 0; display: flex; flex-direction: column; }
  pre {
    flex: 1; margin: 0; padding: 16px 18px; overflow: auto;
    white-space: pre-wrap; word-break: break-word;
    font-family: var(--mono); font-size: 13px; line-height: 1.6;
    background: var(--bg); color: var(--fg);
  }
  pre.error { color: var(--red); }
  .meta {
    display: flex; align-items: center; gap: 8px; padding: 6px 14px;
    border-top: 1px solid var(--border); background: var(--panel);
    font-family: var(--mono); font-size: 11px; color: var(--dim);
  }
  .meta .spacer { flex: 1; }

  footer {
    display: flex; align-items: center; gap: 10px;
    padding: 7px 18px; border-top: 1px solid var(--border);
    background: var(--panel); color: var(--dim);
    font-family: var(--mono); font-size: 11px;
  }
  footer .spacer { flex: 1; }
  kbd {
    font-family: var(--mono); font-size: 10px; color: var(--muted);
    border: 1px solid var(--border); border-bottom-width: 2px;
    border-radius: 4px; padding: 1px 5px; background: var(--panel-2);
  }
  @media (max-width: 900px) {
    main { grid-template-columns: 1fr; grid-template-rows: 1fr 1fr; }
    .project span { display: none; }
  }
</style>
</head>
<body>
<header>
  <div class="brand">
    <div class="mark" aria-hidden="true">
      <svg viewBox="0 0 24 24" fill="none" stroke="#0a0d12"
           stroke-width="2.2" stroke-linecap="round"
           stroke-linejoin="round"><path d="M6 7l5 5-5 5"/><path d="M13 17h5"/></svg>
    </div>
    <div>
      <h1>Lashon <span class="chip">Playground</span></h1>
      <small>Design a grammar. Run the language.</small>
    </div>
  </div>
  <div class="project" title="Active language project">
    <span class="dot"></span><b>__TITLE__</b><span>language project</span>
  </div>
  <button class="icon-button" id="theme" aria-label="Toggle color theme"
          title="Toggle color theme">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
         stroke-width="1.8"><circle cx="12" cy="12" r="4"/><path
         d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>
  </button>
</header>

<main>
  <section>
    <div class="bar">
      <span class="title">Source</span>
      <button class="button primary" id="run">
        <svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5l11 7-11 7z"/></svg>
        Run
      </button>
      <button class="button ghost" id="reset">Reset</button>
      <span class="spacer"></span>
      <span class="hint" id="count">0 lines</span>
    </div>
    <div class="editor">
      <div class="gutter" id="gutter" aria-hidden="true">1</div>
      <textarea id="source" spellcheck="false" autocapitalize="off"
        autocomplete="off" aria-label="Source code">__SOURCE__</textarea>
    </div>
  </section>

  <section>
    <div class="bar">
      <div class="tabs" id="tabs" role="tablist">
        <button data-pane="run" class="active" role="tab">Run</button>
        <button data-pane="python" role="tab">Python</button>
        <button data-pane="c" role="tab">C</button>
        <button data-pane="wasm" role="tab">WASM</button>
        <button data-pane="llvm" role="tab">LLVM IR</button>
      </div>
      <span class="spacer"></span>
      <span class="status" id="status"><span class="dot"></span>ready</span>
    </div>
    <div class="output-wrap">
      <pre id="output">Press Run to execute the program.</pre>
      <div class="meta">
        <span id="meta-pane">Run output</span>
        <span class="spacer"></span>
        <button class="button ghost" id="copy" title="Copy output">Copy</button>
        <button class="button ghost" id="download" title="Download output">Download</button>
      </div>
    </div>
  </section>
</main>

<footer>
  <span><kbd>Ctrl</kbd>+<kbd>Enter</kbd> run</span>
  <span><kbd>Ctrl</kbd>+<kbd>S</kbd> run &amp; keep focus</span>
  <span class="spacer"></span>
  <span>packrat parser / Python, C, WASM, LLVM IR</span>
</footer>

<script>
const source = document.getElementById("source");
const gutter = document.getElementById("gutter");
const output = document.getElementById("output");
const status = document.getElementById("status");
const count = document.getElementById("count");
const metaPane = document.getElementById("meta-pane");
const tabs = document.getElementById("tabs");
const runButton = document.getElementById("run");
const initial = source.value;
let result = null;
let pane = "run";

const PANE_LABELS = {
  run: "Run output", python: "Python source", c: "C source",
  wasm: "WebAssembly text", llvm: "LLVM IR"
};
const EXTENSIONS = {
  run: "txt", python: "py", c: "c", wasm: "wat", llvm: "ll"
};

function updateGutter() {
  const lines = source.value.split("\\n").length;
  let text = "";
  for (let line = 1; line <= lines; line += 1) text += line + "\\n";
  gutter.textContent = text;
  gutter.scrollTop = source.scrollTop;
  count.textContent = lines + (lines === 1 ? " line" : " lines");
}

function setStatus(kind, label) {
  status.className = "status " + kind;
  status.innerHTML = '<span class="dot"></span>' + label;
}

function render() {
  if (!result) return;
  const text = pane === "run" ? runText() : (result[pane] || "");
  output.textContent = text || "(not generated)";
  output.classList.toggle("error", pane === "run" && !result.ok);
  metaPane.textContent = PANE_LABELS[pane] || pane;
}

function runText() {
  const parts = [];
  if (result.output) parts.push(result.output.trimEnd());
  if (!result.ok && result.error) parts.push(result.error);
  return parts.join("\\n") || "(no output)";
}

async function run() {
  runButton.disabled = true;
  setStatus("running", "running...");
  output.textContent = "Running...";
  output.classList.remove("error");
  try {
    const response = await fetch("api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source: source.value })
    });
    if (!response.ok) throw new Error("HTTP " + response.status);
    result = await response.json();
    pane = "run";
    for (const button of tabs.querySelectorAll("button")) {
      button.classList.toggle("active", button.dataset.pane === "run");
    }
    const elapsed = (result.elapsed_ms || 0).toFixed(1);
    setStatus(result.ok ? "ok" : "error",
              result.ok ? "ok / " + elapsed + " ms" : "error");
    render();
  } catch (error) {
    result = null;
    output.textContent = "Could not reach the playground server: " +
                         error.message;
    output.classList.add("error");
    setStatus("error", "offline");
  } finally {
    runButton.disabled = false;
  }
}

function activateTab(target) {
  pane = target.dataset.pane;
  for (const button of tabs.querySelectorAll("button")) {
    button.classList.toggle("active", button === target);
  }
  render();
}

tabs.addEventListener("click", (event) => {
  const target = event.target.closest("button");
  if (target) activateTab(target);
});

document.getElementById("run").addEventListener("click", run);

document.getElementById("reset").addEventListener("click", () => {
  source.value = initial;
  updateGutter();
  source.focus();
});

document.getElementById("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(output.textContent);
    setStatus("ok", "copied");
  } catch (error) {
    setStatus("error", "copy failed");
  }
});

document.getElementById("download").addEventListener("click", () => {
  const blob = new Blob([output.textContent],
                        { type: "text/plain;charset=utf-8" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  const projectName =
    (document.querySelector(".project b")?.textContent || "program").trim();
  link.download = projectName + "." + (EXTENSIONS[pane] || "txt");
  link.click();
  URL.revokeObjectURL(link.href);
  setStatus("ok", "downloaded");
});

const themeButton = document.getElementById("theme");
const queryTheme = new URLSearchParams(location.search).get("theme");
const stored = queryTheme || localStorage.getItem("lashon-playground-theme");
if (stored === "light" || stored === "dark") {
  document.documentElement.dataset.theme = stored;
}
themeButton.addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "light"
    ? "dark" : "light";
  document.documentElement.dataset.theme = next;
  localStorage.setItem("lashon-playground-theme", next);
});

source.addEventListener("input", updateGutter);
source.addEventListener("scroll", () => {
  gutter.scrollTop = source.scrollTop;
});
source.addEventListener("keydown", (event) => {
  if (event.key === "Tab") {
    event.preventDefault();
    const start = source.selectionStart;
    source.setRangeText("  ", start, source.selectionEnd, "end");
    updateGutter();
    return;
  }
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    run();
  }
  if (event.key.toLowerCase() === "s" && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    run();
  }
});

updateGutter();
if (new URLSearchParams(location.search).get("run") === "1") {
  run();
}
</script>
</body>
</html>
"""


class PlaygroundHandler(BaseHTTPRequestHandler):
    """Serve the playground page and its JSON API."""

    studio: LanguageStudio
    project_root: Optional[Path] = None
    sample_source = ""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        if self.server.verbose:  # type: ignore[attr-defined]
            super().log_message(format, *args)

    def _send(self, status: HTTPStatus, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        path = urlparse(self.path).path
        if path.rstrip("/") in ("", "/index.html"):
            name = (
                self.studio.project.name
                if self.studio.project is not None
                else "Lashon"
            )
            page = (
                _INDEX_HTML
                .replace("__TITLE__", _escape(name))
                .replace("__SOURCE__", _escape(self.sample_source))
            )
            self._send(
                HTTPStatus.OK, page.encode("utf-8"), "text/html; charset=utf-8"
            )
            return
        if path == "/api/health":
            self._send(
                HTTPStatus.OK, b'{"ok": true}', "application/json"
            )
            return
        self._send(HTTPStatus.NOT_FOUND, b"not found", "text/plain")

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        if urlparse(self.path).path != "/api/run":
            self._send(HTTPStatus.NOT_FOUND, b"not found", "text/plain")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except (TypeError, ValueError):
            length = 0
        if length < 0 or length > 5_000_000:
            self._send(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                b'{"ok": false, "error": "Request too large."}',
                "application/json",
            )
            return
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send(
                HTTPStatus.BAD_REQUEST,
                b'{"ok": false, "error": "Invalid JSON."}',
                "application/json",
            )
            return
        if not isinstance(payload, dict):
            self._send(
                HTTPStatus.BAD_REQUEST,
                b'{"ok": false, "error": "Expected a JSON object."}',
                "application/json",
            )
            return
        source = payload.get("source", "")
        if not isinstance(source, str):
            self._send(
                HTTPStatus.BAD_REQUEST,
                b'{"ok": false, "error": "source must be a string."}',
                "application/json",
            )
            return

        body = json.dumps(run_source(self.studio, source))
        self._send(
            HTTPStatus.OK, body.encode("utf-8"), "application/json"
        )


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def run_source(studio: LanguageStudio, source: str) -> dict[str, Any]:
    """Run ``source`` and collect everything the playground displays."""
    if studio.project is None:
        return {
            "ok": False,
            "error": "No language project loaded.",
            "output": "",
            "python": "",
            "c": "",
            "wasm": "",
            "llvm": "",
            "elapsed_ms": 0.0,
        }

    try:
        result = studio.run(source)
        python_code = studio.last_python
        backends: dict[str, str] = {}
        for backend, generated in studio.generate_all(source).items():
            backends[backend] = generated.text if generated.ok else ""
    except Exception as error:  # pragma: no cover - defensive boundary
        return {
            "ok": False,
            "error": f"Internal playground error: {error}",
            "output": "",
            "python": "",
            "c": "",
            "wasm": "",
            "llvm": "",
            "elapsed_ms": 0.0,
        }
    return {
        "ok": result.ok,
        "output": result.text,
        "error": result.error,
        "python": python_code,
        "c": backends.get("c", ""),
        "wasm": backends.get("wasm", ""),
        "llvm": backends.get("llvm", ""),
        "elapsed_ms": result.elapsed_ms,
    }


def create_playground_server(
    project: str | Path,
    port: int = 8000,
    host: str = "127.0.0.1",
    verbose: bool = False,
) -> ThreadingHTTPServer:
    """Create (but do not start) a playground HTTP server."""
    if host not in ("127.0.0.1", "localhost", "::1"):
        print(
            "Warning: the playground executes code and has no authentication. "
            "Only bind a non-loopback address on a trusted network.",
            file=sys.stderr,
        )
    studio = LanguageStudio()
    path = Path(project).expanduser()
    if path.is_file():
        path = path.parent
    studio.open_project(path)

    sample = ""
    sample_path = studio.project.sample_path if studio.project else None
    if sample_path is not None and sample_path.exists():
        sample = sample_path.read_text(encoding="utf-8")

    handler = type(
        "BoundPlaygroundHandler",
        (PlaygroundHandler,),
        {"studio": studio, "sample_source": sample},
    )
    server = ThreadingHTTPServer((host, port), handler)
    server.verbose = verbose  # type: ignore[attr-defined]
    return server


def cmd_play(args) -> int:
    """Start the local playground server."""
    project = Path(getattr(args, "project", None) or ".")
    if not project.exists():
        print(f"Error: not found: {project}", file=sys.stderr)
        return 1

    try:
        server = create_playground_server(
            project,
            port=args.port,
            host=getattr(args, "host", "127.0.0.1"),
            verbose=getattr(args, "verbose", False),
        )
    except OSError as error:
        print(f"Error: could not start server: {error}", file=sys.stderr)
        return 1

    host, port = server.server_address[:2]
    url = f"http://{host}:{port}/"
    print(f"Lashon playground running at {url}")
    print("Press Ctrl+C to stop.")

    if getattr(args, "open", False):
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping playground.")
    finally:
        server.server_close()
    return 0
