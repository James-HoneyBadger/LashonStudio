"""Lashon Studio — a full language-design workbench.

Layout::

    header      brand · project chip · palette
    toolbar     new/open/save · validate/parse/run/generate · commands
    sidebar     project tree · pipeline · project stats
    editor      source / grammar / language tabs with find bar
    output      console, canvas, variables, four backends, problems, AST, REPL
    status      state · counts · caret · clock

All behaviour lives in :class:`lashon.ide.studio.LanguageStudio`; this module
wires it to Tkinter with a consistent design system from
:mod:`lashon.ide.theme` and the shared widgets in :mod:`lashon.ide.widgets`.
"""

from __future__ import annotations

import os
import re
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, List, Optional

import yaml

from lashon.ide import settings
from lashon.ide.canvas_view import render
from lashon.ide.editor import CodeEditor
from lashon.ide.repl_panel import ReplPanel
from lashon.ide.studio import (
    LanguageStudio,
    StudioProject,
    StudioResult,
)
from lashon.ide.theme import (
    MONO_FONT,
    MONO_FONT_SMALL,
    SECTION_FONT,
    SPACE,
    UI_FONT,
    UI_FONT_BOLD,
    UI_FONT_SMALL,
    WORDMARK_FONT,
    app_icon,
    editor_colors,
    get_palette,
    mix,
    style_ttk,
)
from lashon.ide.theme import (
    names as theme_names,
)
from lashon.ide.widgets import (
    CommandPalette,
    EmptyState,
    PaletteItem,
    TabView,
    badge,
    button,
    divider,
    draw_icon,
    icon_button,
    prompt,
    section_header,
    stat_row,
    status_dot,
)

# ---------------------------------------------------------------------------
# Palette (module globals keep the historical import contract)
# ---------------------------------------------------------------------------

PALETTE = get_palette(os.environ.get("LASHON_THEME"))
BG = PALETTE.bg
PANEL = PALETTE.panel
PANEL_ALT = PALETTE.panel_alt
BORDER = PALETTE.border
FG = PALETTE.fg
MUTED = PALETTE.muted
ACCENT = PALETTE.accent
GREEN = PALETTE.green
RED = PALETTE.red
YELLOW = PALETTE.yellow


def _apply_palette(name: Optional[str]) -> None:
    """Select the palette used by everything built from here on."""
    global PALETTE, BG, PANEL, PANEL_ALT, BORDER, FG, MUTED
    global ACCENT, GREEN, RED, YELLOW

    PALETTE = get_palette(name)
    BG = PALETTE.bg
    PANEL = PALETTE.panel
    PANEL_ALT = PALETTE.panel_alt
    BORDER = PALETTE.border
    FG = PALETTE.fg
    MUTED = PALETTE.muted
    ACCENT = PALETTE.accent
    GREEN = PALETTE.green
    RED = PALETTE.red
    YELLOW = PALETTE.yellow


STAGES = ("Grammar", "Parse", "Run", "Python", "C", "WASM", "LLVM IR")
BACKENDS = ("python", "c", "wasm", "llvm")
BACKEND_TITLES = {
    "python": "Python",
    "c": "C",
    "wasm": "WASM",
    "llvm": "LLVM IR",
}
BACKEND_EXTENSIONS = {
    "python": (".py", "Python source"),
    "c": (".c", "C source"),
    "wasm": (".wat", "WebAssembly text"),
    "llvm": (".ll", "LLVM IR"),
}

_POSITION_RE = re.compile(r"line (\d+), column (\d+)", re.IGNORECASE)


def _error_position(message: str) -> tuple[Optional[int], Optional[int]]:
    """Extract a 1-based (line, column) pair from a diagnostic message."""
    match = _POSITION_RE.search(message)
    if match is None:
        return None, None
    return int(match.group(1)), int(match.group(2))


def _short_path(path: Path, root: Optional[Path] = None) -> str:
    """A tidy path for status lines: relative when it is inside the project."""
    try:
        if root is not None:
            return str(path.relative_to(root))
    except ValueError:
        pass
    return str(path)


class LashonIDE(tk.Tk):
    """Lashon Studio main window."""

    def __init__(self, project_path: Optional[str] = None,
                 source_path: Optional[str] = None):
        super().__init__()
        self._theme_name = (
            os.environ.get("LASHON_THEME")
            or settings.get("theme")
            or "studio"
        )
        _apply_palette(self._theme_name)
        self.theme_var = tk.StringVar(value=PALETTE.name)

        self.studio = LanguageStudio()
        self.project: Optional[StudioProject] = None
        self._loading = False
        self._auto_validate_job: Optional[str] = None
        self._clock_job: Optional[str] = None
        self._find_visible = False
        self._find_case = False
        self._find_query = ""
        self._font_size = int(settings.get("editor_font_size", 11) or 11)
        self._wrap = bool(settings.get("word_wrap", False))
        self._run_on_save = bool(settings.get("run_on_save", False))
        self._status_text = "Ready"
        self._status_level = "info"
        self._console_entries: List[tuple[str, str, str]] = []
        self._code_cache: Dict[str, str] = {}
        self._problem_records: List[tuple[str, Optional[int], Optional[int],
                                          str, str]] = []
        self._stage_state: Dict[str, str] = {stage: "idle" for stage in STAGES}
        self._tree_paths: Dict[str, tuple[str, Optional[Path]]] = {}
        self._problem_targets: Dict[str, str] = {}
        self._variable_rows: List[tuple[str, str]] = []
        self._ast_snapshot: Optional[Dict[str, Any]] = None
        self._welcome_visible = False
        self._menubar: Optional[tk.Frame] = None
        self._header: Optional[tk.Frame] = None
        self._dirty = {"source": False, "grammar": False, "language": False}
        self._editor_titles = {"source": "source", "grammar": "grammar.peg",
                               "language": "language.yaml"}

        self.title("Lashon Studio")
        self._configure_window()
        self._build_interface()
        self._bind_shortcuts()
        self._initial_load(project_path, source_path)

    # ------------------------------------------------------------------
    # Window chrome
    # ------------------------------------------------------------------

    def _configure_window(self) -> None:
        try:
            self.tk.call("tk", "scaling", 1.1)
        except tk.TclError:  # pragma: no cover - platform dependent
            pass
        self.option_add("*Font", UI_FONT)
        self.option_add("*tearOff", False)

        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        width = max(1080, min(1480, screen_width - 140))
        height = max(720, min(940, screen_height - 120))
        x = max(0, (screen_width - width) // 2)
        y = max(0, (screen_height - height) // 3)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.minsize(1040, 680)
        self.configure(bg=BG)
        try:
            self._icon = app_icon(self, PALETTE)
            self.iconphoto(True, self._icon)
        except tk.TclError:  # pragma: no cover - icon support
            self._icon = None

    def _build_interface(self) -> None:
        """Build (or rebuild) the whole window from the active palette."""
        self.configure(bg=BG)
        self._style = ttk.Style(self)
        style_ttk(self._style, PALETTE)
        self._build_menu()

        self._shell = tk.Frame(self, bg=BG)
        self._shell.pack(fill="both", expand=True)
        self._build_menubar(self._shell)
        self._build_header()
        self._build_toolbar()
        self._build_status_bar()
        self._build_body()
        self._restore_state()

    # ------------------------------------------------------------------
    # Menu
    # ------------------------------------------------------------------

    def _menu(self, parent: tk.Misc) -> tk.Menu:
        """A menu that matches the workbench instead of the desktop theme."""
        return tk.Menu(
            parent, tearoff=0, bg=PANEL, fg=FG,
            activebackground=ACCENT, activeforeground=PALETTE.on_accent,
            activeborderwidth=0, bd=0, relief="flat",
            selectcolor=ACCENT,
        )

    def _build_menu(self) -> None:
        previous = getattr(self, "_menubar_cascade", None)
        if previous is not None:
            try:
                previous.destroy()
            except tk.TclError:  # pragma: no cover - already gone
                pass
        menubar = self._menu(self)

        file_menu = self._menu(menubar)
        file_menu.add_command(label="New Project...", accelerator="Ctrl+N",
                              command=self._new_project)
        file_menu.add_command(label="Open Project...", accelerator="Ctrl+O",
                              command=self._open_project)
        file_menu.add_command(label="Open Language Config...",
                              command=self._open_config)
        recents = settings.recent_projects()
        recent_menu = self._menu(file_menu)
        if recents:
            for path in recents:
                recent_menu.add_command(
                    label=self._recent_label(path),
                    command=lambda target=path: self._open_recent(target),
                )
            recent_menu.add_separator()
            recent_menu.add_command(label="Clear Recent Projects",
                                    command=self._clear_recents)
        else:
            recent_menu.add_command(label="No recent projects", state="disabled")
        file_menu.add_cascade(label="Open Recent", menu=recent_menu)
        file_menu.add_separator()
        file_menu.add_command(label="Save Project", accelerator="Ctrl+S",
                              command=self._save_project)
        file_menu.add_command(label="Close Project", command=self._close_project)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.destroy)
        menubar.add_cascade(label="File", menu=file_menu)

        edit_menu = self._menu(menubar)
        edit_menu.add_command(label="Undo", accelerator="Ctrl+Z",
                              command=lambda: self._edit_event("<<Undo>>"))
        edit_menu.add_command(label="Redo", accelerator="Ctrl+Shift+Z",
                              command=lambda: self._edit_event("<<Redo>>"))
        edit_menu.add_separator()
        edit_menu.add_command(label="Cut", accelerator="Ctrl+X",
                              command=lambda: self._edit_event("<<Cut>>"))
        edit_menu.add_command(label="Copy", accelerator="Ctrl+C",
                              command=lambda: self._edit_event("<<Copy>>"))
        edit_menu.add_command(label="Paste", accelerator="Ctrl+V",
                              command=lambda: self._edit_event("<<Paste>>"))
        edit_menu.add_separator()
        edit_menu.add_command(label="Find...", accelerator="Ctrl+F",
                              command=self._show_find)
        edit_menu.add_command(label="Replace...", accelerator="Ctrl+H",
                              command=lambda: self._show_find(replace=True))
        edit_menu.add_command(label="Go to Line...", accelerator="Ctrl+G",
                              command=self._go_to_line)
        menubar.add_cascade(label="Edit", menu=edit_menu)

        run_menu = self._menu(menubar)
        run_menu.add_command(label="Validate Grammar", accelerator="Ctrl+Shift+V",
                             command=self._validate_grammar)
        run_menu.add_command(label="Parse Source", accelerator="F6",
                             command=self._parse_source)
        run_menu.add_command(label="Run Program", accelerator="F5",
                             command=self._run_program)
        run_menu.add_separator()
        run_menu.add_command(label="Generate All Backends", accelerator="F7",
                             command=self._generate_all)
        run_menu.add_command(label="Focus Statement REPL", accelerator="Ctrl+R",
                             command=self._open_repl)
        run_menu.add_separator()
        self._run_on_save_var = tk.BooleanVar(value=self._run_on_save)
        run_menu.add_checkbutton(
            label="Run on Save", variable=self._run_on_save_var,
            command=self._toggle_run_on_save,
        )
        menubar.add_cascade(label="Run", menu=run_menu)

        view_menu = self._menu(menubar)
        self.theme_var.set(PALETTE.name)
        theme_menu = self._menu(view_menu)
        for name in theme_names():
            theme_menu.add_radiobutton(
                label=get_palette(name).title,
                value=name,
                variable=self.theme_var,
                command=lambda chosen=name: self._choose_theme(chosen),
            )
        view_menu.add_cascade(label="Theme", menu=theme_menu)
        view_menu.add_separator()
        view_menu.add_command(label="Zoom In", accelerator="Ctrl+=",
                              command=lambda: self._zoom(1))
        view_menu.add_command(label="Zoom Out", accelerator="Ctrl+-",
                              command=lambda: self._zoom(-1))
        view_menu.add_command(label="Reset Zoom", accelerator="Ctrl+0",
                              command=self._reset_zoom)
        view_menu.add_command(label="Toggle Word Wrap", accelerator="Alt+Z",
                              command=self._toggle_wrap)
        view_menu.add_separator()
        view_menu.add_command(label="Command Palette...",
                              accelerator="Ctrl+Shift+P",
                              command=self._show_palette)
        view_menu.add_command(label="Quick Open...", accelerator="Ctrl+P",
                              command=self._quick_open)
        menubar.add_cascade(label="View", menu=view_menu)

        sample_menu = self._menu(menubar)
        sample_menu.add_command(label="Open Aurora Reference Project",
                                command=self._load_sample_project)
        menubar.add_cascade(label="Samples", menu=sample_menu)

        help_menu = self._menu(menubar)
        help_menu.add_command(label="Keyboard Shortcuts", accelerator="F1",
                              command=self._show_shortcuts)
        help_menu.add_command(label="About Lashon Studio",
                              command=self._show_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        self._menu_specs = [
            ("File", file_menu),
            ("Edit", edit_menu),
            ("Run", run_menu),
            ("View", view_menu),
            ("Samples", sample_menu),
            ("Help", help_menu),
        ]
        self._menubar_cascade = menubar

    def _post_menu(self, menu: tk.Menu, widget: tk.Widget) -> str:
        """Post a popup menu directly under ``widget``.

        ``tk.Menubutton`` class bindings vary between Tk builds (and are
        unreliable on Tk 9), so the workbench posts its own menus.
        """
        x = widget.winfo_rootx()
        y = widget.winfo_rooty() + widget.winfo_height()
        try:
            menu.tk_popup(x, y)
        except tk.TclError:  # pragma: no cover - window torn down
            try:
                menu.grab_release()
            except tk.TclError:
                pass
        return "break"

    def _build_menubar(self, parent: tk.Widget) -> None:
        """An in-window menu bar so the chrome matches the workbench."""
        previous = getattr(self, "_menubar", None)
        if previous is not None:
            try:
                previous.destroy()
            except tk.TclError:  # pragma: no cover - already rebuilt
                pass
        bar = tk.Frame(parent, bg=BG)
        before = getattr(self, "_header", None)
        try:
            has_before = before is not None and bool(before.winfo_exists())
        except tk.TclError:  # pragma: no cover - torn down
            has_before = False
        if has_before:
            bar.pack(fill="x", padx=SPACE["xl"], pady=(4, 0), before=before)
        else:
            bar.pack(fill="x", padx=SPACE["xl"], pady=(4, 0))

        for label, menu in self._menu_specs:
            item = tk.Label(
                bar, text=label, bg=BG, fg=MUTED, font=UI_FONT_SMALL,
                padx=8, pady=3, cursor="hand2", bd=0,
                highlightthickness=0,
            )
            item.pack(side="left")
            item.bind("<Button-1>",
                      lambda _e, m=menu, w=item: self._post_menu(m, w))
            item.bind("<Enter>", lambda _e, w=item: w.configure(
                bg=PANEL_ALT, fg=FG))
            item.bind("<Leave>", lambda _e, w=item: w.configure(
                bg=BG, fg=MUTED))

        from lashon import __version__

        tk.Label(
            bar, text=f"v{__version__}", bg=BG, fg=PALETTE.text_dim,
            font=MONO_FONT_SMALL,
        ).pack(side="right")
        self._menubar = bar

    def _rebuild_menubar(self) -> None:
        """Refresh menu contents, e.g. after the recent list changes."""
        self._build_menu()
        self._build_menubar(self._shell)

    @staticmethod
    def _recent_label(path: str) -> str:
        return Path(path).name or path

    # ------------------------------------------------------------------
    # Header and toolbar
    # ------------------------------------------------------------------

    def _build_header(self) -> None:
        header = tk.Frame(self._shell, bg=BG)
        header.pack(fill="x", padx=SPACE["xl"], pady=(SPACE["md"], 0))
        self._header = header

        brand = tk.Frame(header, bg=BG)
        brand.pack(side="left")
        mark = tk.Canvas(brand, width=38, height=38, bg=BG,
                         highlightthickness=0, bd=0)
        mark.pack(side="left", padx=(0, SPACE["md"]))
        self._draw_logo(mark)

        words = tk.Frame(brand, bg=BG)
        words.pack(side="left")
        top = tk.Frame(words, bg=BG)
        top.pack(anchor="w")
        tk.Label(top, text="Lashon", bg=BG, fg=FG,
                 font=WORDMARK_FONT).pack(side="left")
        tk.Label(top, text=" STUDIO ", bg=ACCENT, fg=PALETTE.on_accent,
                 font=(UI_FONT[0], 8, "bold")).pack(side="left",
                                                     padx=(SPACE["sm"], 0),
                                                     pady=(3, 0))
        tk.Label(words, text="Language workbench", bg=BG, fg=MUTED,
                 font=UI_FONT_SMALL).pack(anchor="w")

        right = tk.Frame(header, bg=BG)
        right.pack(side="right")

        self.theme_button = tk.Label(
            right, text=f"Theme: {PALETTE.title}", bg=BG, fg=MUTED,
            font=UI_FONT, padx=SPACE["sm"], pady=6, cursor="hand2",
            bd=0, highlightthickness=0,
        )
        theme_menu = self._menu(self.theme_button)
        for name in theme_names():
            theme_menu.add_radiobutton(
                label=get_palette(name).title, value=name,
                variable=self.theme_var,
                command=lambda chosen=name: self._choose_theme(chosen),
            )
        self.theme_button.bind(
            "<Button-1>",
            lambda _e: self._post_menu(theme_menu, self.theme_button),
        )
        self.theme_button.bind("<Enter>", lambda _e: self.theme_button.configure(
            bg=PANEL_ALT, fg=FG))
        self.theme_button.bind("<Leave>", lambda _e: self.theme_button.configure(
            bg=BG, fg=MUTED))
        self.theme_button.pack(side="right", padx=(SPACE["sm"], 0))

        chip = tk.Frame(right, bg=PANEL, highlightthickness=1,
                        highlightbackground=BORDER)
        chip.pack(side="right")
        chip_icon = tk.Canvas(chip, width=16, height=16, bg=PANEL,
                              highlightthickness=0, bd=0)
        chip_icon.pack(side="left", padx=(10, 6), pady=6)
        draw_icon(chip_icon, "diamond", ACCENT, 16)
        texts = tk.Frame(chip, bg=PANEL)
        texts.pack(side="left", padx=(0, 12), pady=5)
        self.project_label = tk.Label(texts, text="No project", bg=PANEL,
                                      fg=FG, font=UI_FONT_BOLD, anchor="w")
        self.project_label.pack(anchor="w")
        self.project_version_label = tk.Label(
            texts, text="open a project to begin", bg=PANEL, fg=MUTED,
            font=MONO_FONT_SMALL, anchor="w",
        )
        self.project_version_label.pack(anchor="w")

    def _draw_logo(self, canvas: tk.Canvas) -> None:
        radius = 10
        size = 34
        points = [
            radius, 2, size - radius, 2, size - 2, radius, size - 2,
            size - radius, size - radius, size - 2, radius, size - 2,
            2, size - radius, 2, radius,
        ]
        canvas.create_polygon(points, smooth=True, fill=ACCENT, outline="")
        ink = PALETTE.on_accent
        canvas.create_line(12, 11, 19, 17, 12, 23, fill=ink, width=2.2,
                           capstyle="round", joinstyle="round")
        canvas.create_line(21, 23, 28, 23, fill=ink, width=2.2,
                           capstyle="round")

    def _build_toolbar(self) -> None:
        toolbar = tk.Frame(self._shell, bg=PANEL, highlightthickness=1,
                           highlightbackground=BORDER)
        toolbar.pack(fill="x", padx=SPACE["xl"], pady=(SPACE["md"], SPACE["md"]))

        row = tk.Frame(toolbar, bg=PANEL)
        row.pack(fill="x", padx=SPACE["sm"], pady=SPACE["xs"])

        icon_button(row, "New", "plus", self._new_project, PALETTE,
                    tooltip="Create a language project (Ctrl+N)"
                    ).pack(side="left")
        icon_button(row, "Open", "folder", self._open_project, PALETTE,
                    tooltip="Open a language project (Ctrl+O)"
                    ).pack(side="left")
        icon_button(row, "Save", "save", self._save_project, PALETTE,
                    tooltip="Save the project (Ctrl+S)").pack(side="left")

        self._separator(row)
        icon_button(row, "Validate", "check", self._validate_grammar,
                    PALETTE, tooltip="Check the grammar (Ctrl+Shift+V)"
                    ).pack(side="left")
        icon_button(row, "Parse", "diamond", self._parse_source, PALETTE,
                    tooltip="Parse the source into an AST (F6)"
                    ).pack(side="left")
        icon_button(row, "Run", "play", self._run_program, PALETTE,
                    variant="primary", tooltip="Run the program (F5)"
                    ).pack(side="left")
        icon_button(row, "Generate", "download", self._generate_all, PALETTE,
                    tooltip="Generate Python, C, WASM, and LLVM IR (F7)"
                    ).pack(side="left")

        self._separator(row)
        icon_button(row, "Aurora sample", "star", self._load_sample_project,
                    PALETTE, tooltip="Open the Aurora reference language"
                    ).pack(side="left")

        shortcut = tk.Label(row, text="Ctrl+Shift+P", bg=PANEL_ALT,
                            fg=MUTED, font=MONO_FONT_SMALL, padx=6, pady=2)
        shortcut.pack(side="right", padx=(SPACE["sm"], SPACE["xs"]))
        icon_button(row, "Commands", "search", self._show_palette, PALETTE,
                    tooltip="Open the command palette"
                    ).pack(side="right")

    @staticmethod
    def _separator(parent: tk.Widget) -> None:
        tk.Frame(parent, bg=BORDER, width=1, height=22).pack(
            side="left", padx=SPACE["md"], pady=7
        )

    # ------------------------------------------------------------------
    # Body
    # ------------------------------------------------------------------

    def _build_body(self) -> None:
        body = tk.PanedWindow(
            self._shell, orient="horizontal", bg=BORDER, sashwidth=8, bd=0,
            sashrelief="flat", opaqueresize=True,
        )
        body.pack(fill="both", expand=True, padx=SPACE["xl"],
                  pady=(0, SPACE["md"]))
        self._body = body

        sidebar = tk.Frame(body, bg=PANEL)
        self._build_sidebar(sidebar)
        body.add(sidebar, width=284, minsize=220)

        self._right = tk.PanedWindow(
            body, orient="vertical", bg=BORDER, sashwidth=8, bd=0,
            sashrelief="flat", opaqueresize=True,
        )
        body.add(self._right, minsize=720)

        editor_area = tk.Frame(self._right, bg=BG)
        self.editor_area = editor_area
        self._build_editor_area(editor_area)
        self._right.add(editor_area, height=self._pane_heights()[0])

        output_area = tk.Frame(self._right, bg=PANEL)
        self._build_output_area(output_area)
        self._right.add(output_area, height=self._pane_heights()[1])
        self._right.paneconfigure(output_area, minsize=160)

    def _pane_heights(self) -> tuple[int, int]:
        """Split the work area between editor and output, screen permitting."""
        available = max(420, self.winfo_screenheight() - 300)
        return int(available * 0.60), int(available * 0.34)

    # -- sidebar -------------------------------------------------------

    def _build_sidebar(self, parent: tk.Widget) -> None:
        parent.configure(bg=PANEL)
        section_header(parent, "Project", PALETTE, hint="Ctrl+P",
                       background=PANEL, padx=SPACE["md"])

        # Reserve the lower panels first so a short window squeezes the tree
        # (which scrolls) instead of clipping the pipeline or stats.
        lower = tk.Frame(parent, bg=PANEL)
        lower.pack(side="bottom", fill="x")

        divider(lower, PALETTE, padx=SPACE["md"], pady=SPACE["sm"])
        section_header(lower, "Pipeline", PALETTE, background=PANEL,
                       padx=SPACE["md"])
        self.pipeline_labels: Dict[str, tk.Label] = {}
        self.pipeline_state_labels: Dict[str, tk.Label] = {}
        self.pipeline_dots: Dict[str, tk.Canvas] = {}
        stages = tk.Frame(lower, bg=PANEL)
        stages.pack(fill="x", padx=SPACE["md"])
        for stage in STAGES:
            row = tk.Frame(stages, bg=PANEL)
            row.pack(fill="x", pady=2)
            dot = status_dot(row, mix(MUTED, PANEL, 0.45), PANEL, 10)
            dot.pack(side="left", padx=(1, 8))
            label = tk.Label(
                row, text=stage, bg=PANEL, fg=MUTED,
                anchor="w", font=UI_FONT,
            )
            label.pack(side="left")
            state = tk.Label(
                row, text="Idle", bg=PANEL, fg=MUTED, anchor="e",
                font=MONO_FONT_SMALL,
            )
            state.pack(side="right")
            self.pipeline_labels[stage] = label
            self.pipeline_state_labels[stage] = state
            self.pipeline_dots[stage] = dot

        divider(lower, PALETTE, padx=SPACE["md"], pady=SPACE["sm"])
        section_header(lower, "At a glance", PALETTE, background=PANEL,
                       padx=SPACE["md"])
        stats = tk.Frame(lower, bg=PANEL)
        stats.pack(fill="x", padx=SPACE["md"])
        self.stat_values: Dict[str, tk.Label] = {}
        for key, label in (("rules", "Grammar rules"),
                           ("keywords", "Keywords"),
                           ("samples", "Sample programs")):
            row = stat_row(stats, label, "-", PALETTE, PANEL)
            self.stat_values[key] = row.winfo_children()[-1]
            row.pack_configure(pady=1)

        self.project_info = tk.Label(
            lower, text="No project open", bg=PANEL, fg=MUTED,
            justify="left", anchor="w", font=MONO_FONT_SMALL,
            wraplength=240,
        )
        self.project_info.pack(fill="x", padx=SPACE["md"],
                               pady=(SPACE["sm"], SPACE["md"]))

        tree_holder = tk.Frame(parent, bg=PANEL)
        tree_holder.pack(fill="both", expand=True, padx=SPACE["sm"],
                         pady=(0, SPACE["sm"]))
        self.project_tree = ttk.Treeview(
            tree_holder, show="tree", selectmode="browse",
        )
        tree_scroll = ttk.Scrollbar(tree_holder, orient="vertical",
                                    command=self.project_tree.yview)
        self.project_tree.configure(yscrollcommand=tree_scroll.set)
        tree_scroll.pack(side="right", fill="y")
        self.project_tree.pack(fill="both", expand=True)
        self.project_tree.tag_configure("root", foreground=FG,
                                        font=UI_FONT_BOLD)
        self.project_tree.tag_configure("config", foreground=MUTED)
        self.project_tree.tag_configure("grammar", foreground=ACCENT)
        self.project_tree.tag_configure("sample", foreground=FG)
        self.project_tree.bind("<<TreeviewSelect>>", self._open_tree_item)

    # -- editor --------------------------------------------------------

    def _build_editor_area(self, parent: tk.Widget) -> None:
        self.find_bar = self._build_find_bar(parent)

        self.editor_tabs = TabView(parent, PALETTE, surface=BG,
                                  active_surface=PANEL)
        self.editor_tabs.pack(fill="both", expand=True)

        self.source_editor = self._create_editor("Source", [])
        self.grammar_editor = self._create_editor(
            "Grammar", ["IDENT", "NUMBER", "STRING", "NEWLINE", "EOF"]
        )
        self.language_editor = self._create_editor("Language", [])

        for key, editor in (("source", self.source_editor),
                            ("grammar", self.grammar_editor),
                            ("language", self.language_editor)):
            editor.text.bind(
                "<KeyRelease>",
                lambda _event, ed=editor: self._update_cursor(ed),
                add="+",
            )
            editor.text.bind(
                "<ButtonRelease-1>",
                lambda _event, ed=editor: self._update_cursor(ed),
                add="+",
            )
            editor.text.bind(
                "<Control-f>", lambda _event: self._show_find(), add="+"
            )
            editor.on_change(
                lambda which=key: self._on_editor_changed(which)
            )

        self.welcome = tk.Frame(parent, bg=BG)
        self._render_welcome()

    def _create_editor(self, title: str, keywords: list[str]) -> CodeEditor:
        frame = tk.Frame(self.editor_tabs.content, bg=BG)
        self.editor_tabs.add(frame, text=title)
        editor = CodeEditor(
            frame, keywords=keywords, colors=editor_colors(PALETTE),
            font_size=self._font_size,
        )
        editor.pack(fill="both", expand=True)
        editor.set_font_size(self._font_size)
        if self._wrap:
            editor.toggle_wrap()
        return editor

    def _build_find_bar(self, parent: tk.Widget) -> tk.Frame:
        bar = tk.Frame(parent, bg=PANEL_ALT, highlightthickness=1,
                       highlightbackground=BORDER)

        find_row = tk.Frame(bar, bg=PANEL_ALT)
        find_row.pack(fill="x")
        find_icon = tk.Canvas(find_row, width=15, height=15, bg=PANEL_ALT,
                              highlightthickness=0, bd=0)
        find_icon.pack(side="left", padx=(9, 6))
        draw_icon(find_icon, "search", MUTED, 15)
        self.find_entry = tk.Entry(
            find_row, bg=PANEL, fg=FG, insertbackground=ACCENT,
            font=MONO_FONT, relief="flat", highlightthickness=1,
            highlightbackground=BORDER, highlightcolor=ACCENT, width=28,
        )
        self.find_entry.pack(side="left", pady=5, ipady=3)
        self.find_entry.bind("<KeyRelease>", lambda _e: self._update_find())
        self.find_entry.bind("<Return>", lambda _e: self._find_next(True))
        self.find_entry.bind("<Shift-Return>", lambda _e: self._find_next(False))
        self.find_entry.bind("<Escape>", lambda _e: self._close_find())

        self.find_count = tk.Label(find_row, text="", bg=PANEL_ALT, fg=MUTED,
                                   font=MONO_FONT_SMALL)
        self.find_count.pack(side="left", padx=SPACE["sm"])

        self.find_case_button = button(
            find_row, "Aa", self._toggle_find_case, PALETTE, variant="ghost",
            font=MONO_FONT_SMALL, tooltip="Match case",
        )
        self.find_case_button.pack(side="left", padx=(SPACE["sm"], 0))
        icon_button(find_row, "", "up", lambda: self._find_next(False),
                    PALETTE, icon_size=14).pack(side="left")
        icon_button(find_row, "", "down", lambda: self._find_next(True),
                    PALETTE, icon_size=14).pack(side="left")
        button(find_row, "Replace", self._toggle_replace_row, PALETTE,
               variant="ghost", font=UI_FONT_SMALL).pack(side="left",
                                                         padx=(SPACE["sm"], 0))
        icon_button(find_row, "", "close", self._close_find, PALETTE,
                    icon_size=13).pack(side="right", padx=(0, 6))

        replace_row = tk.Frame(bar, bg=PANEL_ALT)
        self.replace_row = replace_row
        tk.Label(replace_row, text="With", bg=PANEL_ALT, fg=MUTED,
                 font=MONO_FONT_SMALL).pack(side="left", padx=(30, 6))
        self.replace_entry = tk.Entry(
            replace_row, bg=PANEL, fg=FG, insertbackground=ACCENT,
            font=MONO_FONT, relief="flat", highlightthickness=1,
            highlightbackground=BORDER, highlightcolor=ACCENT, width=28,
        )
        self.replace_entry.pack(side="left", pady=(0, 5), ipady=3)
        self.replace_entry.bind("<Escape>", lambda _e: self._close_find())
        button(replace_row, "Replace", self._replace_current, PALETTE,
               variant="ghost", font=UI_FONT_SMALL).pack(
            side="left", padx=SPACE["sm"])
        button(replace_row, "Replace all", self._replace_all, PALETTE,
               variant="ghost", font=UI_FONT_SMALL).pack(side="left")
        return bar

    # -- output --------------------------------------------------------

    def _build_output_area(self, parent: tk.Widget) -> None:
        parent.configure(bg=PANEL)
        header = tk.Frame(parent, bg=PANEL)
        header.pack(fill="x", padx=SPACE["md"], pady=(SPACE["sm"], 4))

        tk.Label(header, text="OUTPUT", bg=PANEL, fg=MUTED,
                 font=SECTION_FONT).pack(side="left")
        self.output_meta = tk.Label(header, text="Console", bg=PANEL,
                                    fg=PALETTE.text_dim,
                                    font=MONO_FONT_SMALL)
        self.output_meta.pack(side="left", padx=SPACE["sm"])

        self.problems_badge = badge(header, "0 problems", PALETTE, "green")
        self.problems_badge.pack(side="right", padx=(SPACE["sm"], 0))
        button(header, "Save...", self._export_output, PALETTE,
               variant="ghost", font=UI_FONT_SMALL).pack(side="right")
        button(header, "Copy", self._copy_output, PALETTE, variant="ghost",
               font=UI_FONT_SMALL).pack(side="right")
        button(header, "Clear", self._clear_output, PALETTE, variant="ghost",
               font=UI_FONT_SMALL).pack(side="right")

        self.output_tabs = TabView(parent, PALETTE, surface=PANEL,
                                   active_surface=PANEL_ALT, compact=True)
        self.output_tabs.pack(fill="both", expand=True)
        self.output_tabs.bind("<<NotebookTabChanged>>",
                              lambda _e: self._on_output_tab_changed())
        self._build_output_tabs()

    def _build_output_tabs(self) -> None:
        self.output_texts: Dict[str, tk.Text] = {}
        self.console = self._add_text_tab("Console")
        for level, colour in (("info", FG), ("success", GREEN),
                              ("error", RED), ("warning", YELLOW),
                              ("command", ACCENT), ("hint", MUTED)):
            self.console.tag_configure(level, foreground=colour)
        self.console.tag_configure("timestamp", foreground=PALETTE.text_dim,
                                   font=MONO_FONT_SMALL)

        canvas_frame = tk.Frame(self.output_tabs.content, bg=PANEL)
        self.output_tabs.add(canvas_frame, text="Canvas")
        self.graphics_canvas = tk.Canvas(
            canvas_frame, bg=PANEL, highlightthickness=0,
        )
        self.graphics_canvas.pack(fill="both", expand=True)
        self.graphics_canvas.bind(
            "<Configure>", lambda _event: self._redraw_canvas()
        )
        self.canvas_hint = tk.Label(
            canvas_frame,
            text="Drawing statements paint here — FORWARD, LEFT, SETXY, "
                 "CIRCLE, PENUP, CLS...",
            bg=PANEL, fg=MUTED, font=UI_FONT,
        )
        self.canvas_hint.place(relx=0.5, rely=0.5, anchor="center")

        variables_frame = tk.Frame(self.output_tabs.content, bg=PANEL)
        self.output_tabs.add(variables_frame, text="Variables")
        self.variables_tree = ttk.Treeview(
            variables_frame, columns=("name", "value"), show="headings"
        )
        self.variables_tree.heading("name", text="Name")
        self.variables_tree.heading("value", text="Value")
        self.variables_tree.column("name", width=180, anchor="w")
        self.variables_tree.column("value", width=560, anchor="w")
        variables_scroll = ttk.Scrollbar(
            variables_frame, orient="vertical",
            command=self.variables_tree.yview,
        )
        self.variables_tree.configure(yscrollcommand=variables_scroll.set)
        variables_scroll.pack(side="right", fill="y")
        self.variables_tree.pack(fill="both", expand=True)
        self.variables_empty = EmptyState(
            variables_frame, PALETTE, "file", "No variables yet",
            "Run a program to inspect the namespace it leaves behind.",
        )

        self.code_views = {}
        for backend in BACKENDS:
            self.code_views[backend] = self._add_text_tab(
                BACKEND_TITLES[backend]
            )

        problems_frame = tk.Frame(self.output_tabs.content, bg=PANEL)
        self.problems_frame = problems_frame
        self.output_tabs.add(problems_frame, text="Problems")
        self.problems_tree = ttk.Treeview(
            problems_frame,
            columns=("severity", "location", "message"),
            show="headings",
        )
        self.problems_tree.heading("severity", text="Severity")
        self.problems_tree.heading("location", text="Location")
        self.problems_tree.heading("message", text="Problem")
        self.problems_tree.column("severity", width=90, anchor="center")
        self.problems_tree.column("location", width=110, anchor="w")
        self.problems_tree.column("message", width=680, anchor="w")
        self.problems_tree.tag_configure("error", foreground=RED)
        self.problems_tree.tag_configure("warning", foreground=YELLOW)
        self.problems_tree.tag_configure("info", foreground=PALETTE.info)
        self.problems_tree.bind("<<TreeviewSelect>>", self._select_problem)
        problems_scroll = ttk.Scrollbar(
            problems_frame, orient="vertical",
            command=self.problems_tree.yview,
        )
        self.problems_tree.configure(yscrollcommand=problems_scroll.set)
        problems_scroll.pack(side="right", fill="y")
        self.problems_tree.pack(fill="both", expand=True)
        self.problems_empty = EmptyState(
            problems_frame, PALETTE, "check", "No problems",
            "Grammar and parse diagnostics appear here.",
        )
        self._problem_targets = {}

        ast_frame = tk.Frame(self.output_tabs.content, bg=PANEL)
        self.output_tabs.add(ast_frame, text="AST")
        self.ast_tree = ttk.Treeview(ast_frame, show="tree")
        ast_scroll = ttk.Scrollbar(ast_frame, orient="vertical",
                                   command=self.ast_tree.yview)
        self.ast_tree.configure(yscrollcommand=ast_scroll.set)
        ast_scroll.pack(side="right", fill="y")
        self.ast_tree.pack(fill="both", expand=True)
        self.ast_empty = EmptyState(
            ast_frame, PALETTE, "diamond", "No syntax tree yet",
            "Press F6 or run a program to parse the source.",
        )

        repl_frame = tk.Frame(self.output_tabs.content, bg=PANEL)
        self.output_tabs.add(repl_frame, text="REPL")
        self.repl_panel = ReplPanel(repl_frame, PALETTE,
                                    on_draw=self._on_repl_draw)
        self.repl_panel.pack(fill="both", expand=True)

    def _add_text_tab(self, title: str) -> tk.Text:
        frame = tk.Frame(self.output_tabs.content, bg=PANEL)
        self.output_tabs.add(frame, text=title)
        text = tk.Text(
            frame, wrap="none", bg=PANEL, fg=FG, font=MONO_FONT,
            insertbackground=FG, selectbackground=ACCENT,
            selectforeground=PALETTE.on_accent,
            state="disabled", padx=12, pady=8, relief="flat",
            highlightthickness=0, bd=0,
        )
        scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        self.output_texts[title] = text
        return text

    # -- status --------------------------------------------------------

    def _build_status_bar(self) -> None:
        status = tk.Frame(self._shell, bg=PANEL, highlightthickness=1,
                          highlightbackground=BORDER)
        status.pack(fill="x", side="bottom")
        self.status_dot = status_dot(status, ACCENT, PANEL, 10)
        self.status_dot.pack(side="left", padx=(12, 6))
        self.status_label = tk.Label(
            status, text="Ready", bg=PANEL, fg=FG, anchor="w",
            font=UI_FONT, pady=4,
        )
        self.status_label.pack(side="left")
        self.clock_label = tk.Label(
            status, text="", bg=PANEL, fg=MUTED, anchor="e",
            font=MONO_FONT_SMALL, padx=12, pady=4,
        )
        self.clock_label.pack(side="right")
        tk.Frame(status, bg=BORDER, width=1, height=14).pack(
            side="right", padx=2, pady=5
        )
        self.detail_label = tk.Label(
            status, text="", bg=PANEL, fg=MUTED, anchor="e",
            font=UI_FONT_SMALL, padx=10, pady=4,
        )
        self.detail_label.pack(side="right")
        self._tick_clock()

    def _tick_clock(self) -> None:
        try:
            self.clock_label.configure(text=datetime.now().strftime("%H:%M"))
            self._clock_job = self.after(1000, self._tick_clock)
        except tk.TclError:  # pragma: no cover - window already destroyed
            pass

    def destroy(self) -> None:
        """Cancel pending callbacks before tearing the window down."""
        for job in (getattr(self, "_clock_job", None),
                    getattr(self, "_auto_validate_job", None)):
            if job:
                try:
                    self.after_cancel(job)
                except tk.TclError:  # pragma: no cover - already gone
                    pass
        super().destroy()

    # ------------------------------------------------------------------
    # Shortcuts
    # ------------------------------------------------------------------

    def _bind_shortcuts(self) -> None:
        self.bind("<Control-Shift-P>", lambda _e: self._show_palette())
        self.bind("<Control-Shift-p>", lambda _e: self._show_palette())
        self.bind("<Control-p>", lambda _e: self._quick_open())
        self.bind("<Control-f>", lambda _e: self._show_find())
        self.bind("<Control-h>", lambda _e: self._show_find(replace=True))
        self.bind("<Control-g>", lambda _e: self._go_to_line())
        self.bind("<Control-equal>", lambda _e: self._zoom(1))
        self.bind("<Control-plus>", lambda _e: self._zoom(1))
        self.bind("<Control-minus>", lambda _e: self._zoom(-1))
        self.bind("<Control-0>", lambda _e: self._reset_zoom())
        self.bind("<Alt-z>", lambda _e: self._toggle_wrap())
        self.bind("<F1>", lambda _e: self._show_shortcuts())
        self.bind("<Control-n>", lambda _e: self._new_project())
        self.bind("<Control-o>", lambda _e: self._open_project())
        self.bind("<Control-s>", lambda _e: self._save_project())
        self.bind("<Control-Shift-V>", lambda _e: self._validate_grammar())
        self.bind("<Control-Shift-v>", lambda _e: self._validate_grammar())
        self.bind("<F5>", lambda _e: self._run_program())
        self.bind("<F6>", lambda _e: self._parse_source())
        self.bind("<F7>", lambda _e: self._generate_all())
        self.bind("<Control-r>", lambda _e: self._open_repl())
        self.bind("<Control-Tab>", lambda _e: self._cycle_editor(1))
        self.bind("<Control-Shift-Tab>", lambda _e: self._cycle_editor(-1))
        for index in range(3):
            self.bind(f"<Control-Key-{index + 1}>",
                      lambda _e, i=index: self._select_editor(i))

    # ------------------------------------------------------------------
    # Loading / saving
    # ------------------------------------------------------------------

    def _initial_load(self, project_path: Optional[str],
                      source_path: Optional[str]) -> None:
        self._boot_sequence()
        loaded = False
        if project_path:
            loaded = self._load_project(project_path, reset=False)
        else:
            sample = LanguageStudio.sample_project_path()
            if sample is not None:
                loaded = self._load_project(sample, reset=False)

        if not loaded:
            self._show_welcome()
            self._set_status("Ready - open a project to begin")

        if source_path:
            self._load_source_file(Path(source_path))

    def _boot_sequence(self) -> None:
        from lashon import __version__

        self._log(f"Lashon Studio {__version__}", "command")
        self._log("Grammar engine ready - packrat parser", "info")
        self._log("Backends: Python / C / WASM / LLVM IR", "info")

    def _load_project(self, path: str | Path, reset: bool = True) -> bool:
        try:
            project = self.studio.open_project(path)
        except Exception as error:
            self._log(f"Could not open project: {error}", "error")
            self._set_status("Open failed", "error")
            return False

        self.project = project
        self._hide_welcome()
        if reset:
            self._reset_output_state()
        self._loading = True
        self.grammar_editor.set_text(project.grammar_text)
        self.language_editor.set_text(
            yaml.safe_dump(project.config, sort_keys=False, allow_unicode=True)
        )
        self.source_editor.set_text(self.studio.current_source)
        self.source_editor.set_keywords(self.studio.highlight_keywords())
        self._loading = False
        for key in self._dirty:
            self._dirty[key] = False

        self._editor_titles = {
            "source": (project.sample_path.name if project.sample_path
                       else "source"),
            "grammar": "grammar.peg",
            "language": "language.yaml",
        }
        self._retitle_editor_tabs()
        self._refresh_project_tree()
        self._update_project_info()
        self.title(f"Lashon Studio — {project.name}")
        version = str(project.config.get("version", "") or "")
        self.project_label.config(text=project.name)
        self.project_version_label.config(
            text=f"version {version}" if version else "language project"
        )
        settings.add_recent(project.root)

        self._log(f"Opened {project.name} - {project.root}", "success")
        self._validate_grammar(log_success=False)
        if self.studio.grammar is not None:
            self.repl_panel.use_grammar(self.studio.grammar)
        self._set_status(f"Loaded {project.name}")
        return True

    def _open_recent(self, path: str) -> None:
        self._load_project(path)

    def _clear_recents(self) -> None:
        settings.clear_recents()
        self._rebuild_menubar()
        self._set_status("Recent projects cleared")

    def _close_project(self) -> None:
        self.project = None
        self.studio = LanguageStudio()
        self._reset_output_state()
        self.title("Lashon Studio")
        self.project_label.config(text="No project")
        self.project_version_label.config(text="open a project to begin")
        self.project_tree.delete(*self.project_tree.get_children())
        self._tree_paths.clear()
        for key in self.stat_values:
            self.stat_values[key].config(text="-")
        self.project_info.config(text="No project open")
        for stage in STAGES:
            self._set_stage(stage, "idle")
        self._show_welcome()
        self.detail_label.config(text="no project")
        self._log("Project closed", "info")
        self._set_status("Project closed")

    def _retitle_editor_tabs(self) -> None:
        for index, key in enumerate(("source", "grammar", "language")):
            title = self._editor_titles[key]
            if self._dirty.get(key):
                title = f"* {title}"
            self.editor_tabs.tab(index, text=title)

    def _refresh_project_tree(self) -> None:
        self.project_tree.delete(*self.project_tree.get_children())
        self._tree_paths.clear()
        if self.project is None:
            return

        root = self.project_tree.insert(
            "", "end", text=self.project.name, open=True,
            tags=("root",),
        )
        language_item = self.project_tree.insert(
            root, "end", text="language.yaml", tags=("config",)
        )
        grammar_item = self.project_tree.insert(
            root, "end", text="grammar.peg", tags=("grammar",)
        )
        self._tree_paths[language_item] = ("language", self.project.config_path)
        self._tree_paths[grammar_item] = (
            "grammar", self.project.root / "grammar.peg"
        )

        samples_root = self.project_tree.insert(
            root, "end", text="samples", open=True, tags=("root",)
        )
        for sample in self.project.sample_files():
            item = self.project_tree.insert(
                samples_root, "end", text=sample.name,
                tags=("sample",),
            )
            self._tree_paths[item] = ("source", sample)

    def _update_project_info(self) -> None:
        if self.project is None:
            self.project_info.config(text="No project open")
            return
        summary = self.project.summary()
        for key in ("rules", "keywords", "samples"):
            label = self.stat_values.get(key)
            if label is not None:
                label.config(text=str(summary[key]))
        self.project_info.config(text=str(summary["root"]))
        self._update_cursor(self.source_editor)

    def _open_tree_item(self, _event: Any = None) -> None:
        selection = self.project_tree.selection()
        if not selection:
            return
        kind, path = self._tree_paths.get(selection[0], ("", None))
        if kind == "language":
            self.editor_tabs.select(2)
        elif kind == "grammar":
            self.editor_tabs.select(1)
        elif kind == "source" and path is not None:
            self._load_source_file(path)

    def _load_source_file(self, path: Path) -> None:
        try:
            content = path.read_text(encoding="utf-8")
        except OSError as error:
            self._log(f"Could not read {path}: {error}", "error")
            return
        self._reset_output_state(keep_console=True)
        self._loading = True
        self.source_editor.set_text(content)
        self._loading = False
        self.studio.current_source = content
        self._dirty["source"] = False
        self._editor_titles["source"] = path.name
        self._retitle_editor_tabs()
        self.editor_tabs.select(0)
        self._set_status(f"Opened {path.name}")

    def _sync_documents(self) -> bool:
        """Apply the language YAML and grammar editors to the studio."""
        if self.project is None:
            return False

        yaml_text = self.language_editor.get_text().strip()
        if yaml_text:
            try:
                data = yaml.safe_load(yaml_text)
            except yaml.YAMLError as error:
                self._log(f"Language YAML error: {error}", "error")
                self._set_status("Invalid language YAML", "error")
                return False
            if not isinstance(data, dict):
                self._log("Language YAML must contain a mapping.", "error")
                return False
            self.project.config = data

        self.studio.set_grammar_text(self.grammar_editor.get_text())
        self.studio.current_source = self.source_editor.get_text()
        return True

    def _save_project(self) -> None:
        if self.project is None:
            self._log("No project is open.", "warning")
            return
        if not self._sync_documents():
            return
        if not self._validate_grammar(log_success=False):
            self._log("Fix grammar errors before saving.", "error")
            return
        try:
            self.studio.save_project()
        except Exception as error:
            self._log(f"Save failed: {error}", "error")
            self._set_status("Save failed", "error")
            return
        self._loading = True
        self.language_editor.set_text(
            yaml.safe_dump(self.project.config, sort_keys=False,
                           allow_unicode=True)
        )
        self._loading = False
        for key in self._dirty:
            self._dirty[key] = False
        for editor in (self.source_editor, self.grammar_editor,
                       self.language_editor):
            editor.mark_clean()
        self._retitle_editor_tabs()
        settings.add_recent(self.project.root)
        self._rebuild_menubar()
        self._refresh_project_tree()
        self._update_project_info()
        self._log(f"Saved {self.project.config_path}", "success")
        self._set_status("Project saved", "success")
        if self._run_on_save:
            self._run_program()

    # ------------------------------------------------------------------
    # Editor events
    # ------------------------------------------------------------------

    def _on_editor_changed(self, which: str) -> None:
        if self._loading:
            return
        self._dirty[which] = True
        self._retitle_editor_tabs()
        if which == "grammar":
            self.studio.set_grammar_text(self.grammar_editor.get_text())
            if self._auto_validate_job:
                self.after_cancel(self._auto_validate_job)
            self._auto_validate_job = self.after(800, self._auto_validate)
            self._set_status("Grammar modified")
        elif which == "source":
            self._set_status("Source modified")
        else:
            self._set_status("Language config modified")

    def _auto_validate(self) -> None:
        self._auto_validate_job = None
        if self.project is None:
            return
        result = self.studio.validate_grammar(self.grammar_editor.get_text())
        if result.ok:
            self._clear_problems()
            self.grammar_editor.clear_errors()
            self.source_editor.set_keywords(self.studio.highlight_keywords())
            self._set_status("Grammar OK", "success")
            self._update_project_info()
        else:
            self._show_grammar_problems(result, focus=False)
            self._set_status("Grammar error", "error")

    def _show_grammar_problems(self, result: StudioResult,
                               focus: bool = True) -> None:
        """Surface grammar problems with markers in the grammar editor."""
        self._clear_problems()
        self.grammar_editor.clear_errors()
        messages = [result.error] if result.error else []
        messages.extend(
            diagnostic.message for diagnostic in result.diagnostics
            if diagnostic.message != result.error
        )
        for message in messages:
            line, column = _error_position(message)
            if line is not None:
                self.grammar_editor.mark_error(line, column, 1)
                self._add_problem("error", line, column, message, "grammar")
            else:
                self._add_problem("error", None, None, message, "grammar")
        if messages and focus:
            self._select_output("Problems")

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def _load_sample_project(self) -> None:
        sample = LanguageStudio.sample_project_path()
        if sample is None:
            messagebox.showinfo(
                "Sample project",
                "The Aurora reference project was not found in this checkout.",
                parent=self,
            )
            return
        self._load_project(sample)

    def _new_project(self) -> None:
        directory = filedialog.askdirectory(
            parent=self, title="Choose a folder for the new language project"
        )
        if not directory:
            return
        name = prompt(
            self, PALETTE, "New language", "Language name:",
            initial="MyLanguage",
        )
        if not name:
            return
        try:
            project = self.studio.new_project(name, directory)
        except Exception as error:
            self._log(f"Could not create project: {error}", "error")
            return
        self._load_project(project.root)

    def _open_project(self) -> None:
        directory = filedialog.askdirectory(
            parent=self, title="Open language project"
        )
        if directory:
            self._load_project(directory)

    def _open_config(self) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title="Open language configuration",
            filetypes=[("Language config", "*.yaml *.yml *.json"),
                       ("All files", "*.*")],
        )
        if path:
            self._load_project(path)

    def _validate_grammar(self, log_success: bool = True) -> bool:
        if self.project is None:
            return False
        if not self._sync_documents():
            return False
        result = self.studio.validate_grammar(self.grammar_editor.get_text())
        if result.ok:
            self.source_editor.set_keywords(self.studio.highlight_keywords())
            self._update_project_info()
            self._set_stage("Grammar", "ok")
            self._set_status(
                f"Grammar OK - {result.elapsed_ms:.1f} ms", "success"
            )
            if log_success:
                self._log(result.text, "success")
            return True
        self._set_stage("Grammar", "error")
        self._show_grammar_problems(result)
        for diagnostic in result.diagnostics:
            self._log(diagnostic.message, "error")
        if result.error:
            self._log(result.error, "error")
        self._set_status("Grammar invalid", "error")
        return False

    def _parse_source(self) -> None:
        if self.project is None or not self._sync_documents():
            return
        result = self.studio.parse(self.source_editor.get_text())
        if not result.ok:
            self._report_failure(result, "Parse failed")
            return
        self._fill_ast(result.value)
        self._set_stage("Parse", "ok")
        self._select_output("AST")
        self._log(f"Parse OK - {result.elapsed_ms:.1f} ms", "success")
        self._set_status("Parse OK", "success")

    def _run_program(self) -> None:
        if self.project is None or not self._sync_documents():
            return
        self._log("Running program...", "command")
        result = self.studio.run(self.source_editor.get_text())
        if result.text:
            for line in result.text.splitlines():
                self._log(line, "info")
        if not result.ok:
            self._report_failure(result, "Run failed")
            return

        self._set_code("python", self.studio.last_python)
        self._set_stage("Run", "ok")
        self._fill_variables(result.value or {})
        parse_result = self.studio.parse(self.source_editor.get_text())
        if parse_result.ok:
            self._fill_ast(parse_result.value)
        self._redraw_canvas()
        if self.studio.last_graphics.is_empty():
            self._select_output("Console")
        else:
            self._select_output("Canvas")
            self.canvas_hint.place_forget()
            self._log(self.studio.last_graphics.summary(), "info")
        self._log(f"Finished in {result.elapsed_ms:.1f} ms", "success")
        self._set_status("Run complete", "success")

    def _on_repl_draw(self, graphics) -> None:
        """Show the REPL session's drawing on the Canvas tab."""
        self.studio.last_graphics = graphics
        self._redraw_canvas()
        if not graphics.is_empty():
            self._set_stage("Run", "ok")

    def _open_repl(self) -> None:
        """Switch to the REPL tab and put the caret in the prompt."""
        self._select_output("REPL")
        self.repl_panel.focus_prompt()

    def _redraw_canvas(self) -> None:
        """Replay the last run's drawing onto the Canvas tab."""
        canvas = getattr(self, "graphics_canvas", None)
        if canvas is None:
            return
        render(canvas, self.studio.last_graphics, PALETTE)
        if self.studio.last_graphics.is_empty():
            self.canvas_hint.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self.canvas_hint.place_forget()

    def _generate_all(self) -> None:
        if self.project is None or not self._sync_documents():
            return
        source = self.source_editor.get_text()
        results = self.studio.generate_all(source)
        for backend, result in results.items():
            if result.ok:
                text = result.text
                for warning in result.warnings:
                    text = f"// WARNING: {warning}\n{text}"
                self._set_code(backend, text)
                self._set_stage(BACKEND_TITLES[backend], "ok")
            else:
                self._set_code(backend, f"// {backend} generation failed\n"
                                        f"// {result.error}")
        partial = [
            name for name, result in results.items()
            if result.ok and not result.supported
        ]
        for name in partial:
            self._log(f"{name} output is partial - see its pane", "warning")

        failures = [name for name, result in results.items() if not result.ok]
        if failures:
            self._log("Generation failed for: " + ", ".join(failures), "error")
            self._set_status("Generation failed", "error")
        else:
            self._log("Generated Python, C, WASM, and LLVM IR", "success")
            self._set_status("All backends generated", "success")
        self._select_output("Python")

    def _report_failure(self, result: StudioResult, context: str) -> None:
        self._log(f"{context}: {result.error}", "error")
        self._clear_problems()
        self.source_editor.clear_errors()

        messages = [result.error] if result.error else []
        for diagnostic in result.diagnostics:
            if diagnostic.message != result.error:
                messages.append(diagnostic.message)

        self._set_stage("Parse", "error")
        self._set_stage("Run", "error")
        for message in messages:
            line, column = _error_position(message)
            if line is not None:
                self.source_editor.mark_error(line, column, 1)
                self._add_problem("error", line, column, message, "source")
            else:
                self._add_problem("error", None, None, message, "source")
        self._select_output("Problems")
        self._set_status(context, "error")

    # ------------------------------------------------------------------
    # Problems
    # ------------------------------------------------------------------

    def _clear_problems(self) -> None:
        self.problems_tree.delete(*self.problems_tree.get_children())
        self._problem_targets.clear()
        self._problem_records.clear()
        self._update_problem_badge()
        if hasattr(self, "problems_empty"):
            self._sync_empty_states()

    def _add_problem(
        self,
        severity: str,
        line: Optional[int],
        column: Optional[int],
        message: str,
        target: str,
    ) -> str:
        """Add a row to the Problems list and remember where it belongs."""
        location = f"line {line}" if line else ""
        if line and column:
            location = f"{line}:{column}"
        first_line = message.splitlines()[0]
        item = self.problems_tree.insert(
            "",
            "end",
            values=(severity.upper(), location, first_line),
            tags=(severity,),
        )
        encoded = f"{target}|{line or 1}|{column or 1}"
        self._problem_targets[item] = encoded
        self._problem_records.append((severity, line, column, first_line,
                                      target))
        self._update_problem_badge()
        self._sync_empty_states()
        return item

    def _update_problem_badge(self) -> None:
        count = len(self._problem_records)
        errors = sum(1 for record in self._problem_records
                     if record[0] == "error")
        tone = "red" if errors else ("yellow" if count else "green")
        text = f"{count} problem{'' if count == 1 else 's'}" if count else "0 problems"
        colour = getattr(PALETTE, tone)
        self.problems_badge.configure(text=text, fg=colour,
                                      bg=mix(colour, PANEL, 0.82))

    def _select_problem(self, _event: Any = None) -> None:
        selection = self.problems_tree.selection()
        if not selection:
            return
        target, line, column = self._problem_targets[selection[0]].split("|")
        editor = (
            self.grammar_editor if target == "grammar" else self.source_editor
        )
        self.editor_tabs.select(editor.master)
        self._goto(editor, int(line), int(column))

    def _goto(self, editor: CodeEditor, line: int, column: int = 1) -> None:
        editor.goto_line(line, column)

    # ------------------------------------------------------------------
    # Output helpers
    # ------------------------------------------------------------------

    def _reset_output_state(self, keep_console: bool = False) -> None:
        """Drop output that belonged to a previous project or program."""
        if not keep_console:
            self._console_entries.clear()
            self.console.config(state="normal")
            self.console.delete("1.0", "end")
            self.console.config(state="disabled")

        self._code_cache.clear()
        for widget in self.code_views.values():
            widget.config(state="normal")
            widget.delete("1.0", "end")
            widget.config(state="disabled")

        self.variables_tree.delete(*self.variables_tree.get_children())
        self._variable_rows.clear()
        self.ast_tree.delete(*self.ast_tree.get_children())
        self._ast_snapshot = None
        self._clear_problems()
        self.studio.last_graphics = type(self.studio.last_graphics)()
        self._redraw_canvas()
        for stage in STAGES:
            self._set_stage(stage, "idle")
        self._select_output("Console")
        self._sync_empty_states()
        self._on_output_tab_changed()

    def _log(self, message: str, level: str = "info") -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self._console_entries.append((timestamp, message, level))
        self._write_log(timestamp, message, level)
        if self._current_output_name() == "Console":
            self._on_output_tab_changed()

    def _write_log(self, timestamp: str, message: str, level: str) -> None:
        self.console.config(state="normal")
        self.console.insert("end", f"{timestamp}  ", "timestamp")
        self.console.insert("end", f"{message}\n", level)
        self.console.see("end")
        self.console.config(state="disabled")

    def _set_code(self, backend: str, text: str) -> None:
        self._code_cache[backend] = text
        widget = self.code_views[backend]
        widget.config(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.config(state="disabled")

    def _fill_variables(self, namespace: Dict[str, Any]) -> None:
        self.variables_tree.delete(*self.variables_tree.get_children())
        self._variable_rows = [
            (name, repr(value)) for name, value in sorted(namespace.items())
        ]
        for name, value in self._variable_rows:
            self.variables_tree.insert("", "end", values=(name, value))
        self._sync_empty_states()

    def _fill_ast(self, ast) -> None:
        self.ast_tree.delete(*self.ast_tree.get_children())
        data = self.studio.ast_tree(ast)[0]
        self._ast_snapshot = data

        def insert(parent: str, node: dict, depth: int) -> None:
            item = self.ast_tree.insert(
                parent, "end", text=node["label"], open=depth < 2
            )
            for child in node["children"]:
                insert(item, child, depth + 1)

        insert("", data, 0)
        self._sync_empty_states()

    def _sync_empty_states(self) -> None:
        """Show a quiet placeholder whenever a tree pane has no rows."""
        overlays = (
            (self.variables_empty, self.variables_tree),
            (self.ast_empty, self.ast_tree),
            (self.problems_empty, self.problems_tree),
        )
        for overlay, tree in overlays:
            if tree.get_children():
                overlay.place_forget()
            else:
                overlay.place(relx=0, rely=0, relwidth=1, relheight=1)

    def _update_cursor(self, editor: CodeEditor) -> None:
        """Show cursor position alongside project summary."""
        try:
            line, column = editor.current_line()
        except (tk.TclError, ValueError):  # pragma: no cover - teardown
            return
        if self.project is not None:
            summary = self.project.summary()
            prefix = (
                f"rules {summary['rules']}  /  samples {summary['samples']}"
            )
        else:
            prefix = "no project"
        self.detail_label.config(text=f"{prefix}  /  Ln {line}, Col {column}")

    # ------------------------------------------------------------------
    # Output actions
    # ------------------------------------------------------------------

    def _current_output_name(self) -> str:
        try:
            return self.output_tabs.tab(self.output_tabs.select(), "text")
        except tk.TclError:  # pragma: no cover - teardown
            return ""

    def _output_text(self, name: Optional[str] = None) -> str:
        name = name or self._current_output_name()
        widget = self.output_texts.get(name)
        if widget is not None:
            return widget.get("1.0", "end-1c")
        if name == "REPL":
            return self.repl_panel.transcript.get("1.0", "end-1c")
        return ""

    def _clear_output(self) -> None:
        name = self._current_output_name()
        widget = self.output_texts.get(name)
        if widget is not None:
            widget.config(state="normal")
            widget.delete("1.0", "end")
            widget.config(state="disabled")
            if name == "Console":
                self._console_entries.clear()
        elif name == "Problems":
            self._clear_problems()
        elif name == "Variables":
            self.variables_tree.delete(*self.variables_tree.get_children())
            self._variable_rows.clear()
            self._sync_empty_states()
        elif name == "AST":
            self.ast_tree.delete(*self.ast_tree.get_children())
            self._ast_snapshot = None
            self._sync_empty_states()
        elif name == "Canvas":
            self.studio.last_graphics = type(self.studio.last_graphics)()
            self._redraw_canvas()
        elif name == "REPL":
            self.repl_panel.clear()
        else:
            return
        self._set_status(f"Cleared {name}")

    def _copy_output(self) -> None:
        text = self._output_text()
        if not text:
            self._set_status("Nothing to copy", "warning")
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self._set_status(f"Copied {len(text.splitlines())} lines", "success")

    def _export_output(self) -> None:
        name = self._current_output_name()
        backend = name.lower().replace(" ", "").replace("ir", "")
        backend = {"llvm": "llvm", "python": "python", "c": "c",
                   "wasm": "wasm"}.get(backend, "")
        if backend and backend in self._code_cache:
            text = self._code_cache[backend]
            extension, label = BACKEND_EXTENSIONS[backend]
        else:
            text = self._output_text()
            if not text:
                self._set_status("Nothing to export", "warning")
                return
            extension, label = ".txt", "Text"
        path = filedialog.asksaveasfilename(
            parent=self, title=f"Export {name}",
            defaultextension=extension,
            filetypes=[(label, f"*{extension}"), ("All files", "*.*")],
            initialfile=f"program{extension}",
        )
        if not path:
            return
        try:
            Path(path).write_text(text, encoding="utf-8")
        except OSError as error:
            self._log(f"Export failed: {error}", "error")
            return
        self._set_status(f"Exported to {Path(path).name}", "success")

    def _on_output_tab_changed(self) -> None:
        name = self._current_output_name()
        detail = {
            "Console": f"{len(self._console_entries)} entries",
            "Canvas": f"{self.studio.last_graphics.strokes()} strokes",
            "Variables": f"{len(self._variable_rows)} variables",
            "Problems": (f"{len(self._problem_records)} problem"
                         f"{'' if len(self._problem_records) == 1 else 's'}"),
            "AST": "abstract syntax tree",
            "REPL": "statement session",
        }.get(name, "generated source")
        self.output_meta.config(text=f"{name}  /  {detail}")

    def _select_output(self, name: str) -> None:
        for index in range(self.output_tabs.index("end")):
            if self.output_tabs.tab(index, "text") == name:
                self.output_tabs.select(index)
                return

    # ------------------------------------------------------------------
    # Find / replace
    # ------------------------------------------------------------------

    def _select_editor(self, index: int) -> str:
        if 0 <= index < self.editor_tabs.index("end"):
            self.editor_tabs.select(index)
            self._active_editor().text.focus_set()
        return "break"

    def _cycle_editor(self, step: int) -> str:
        count = self.editor_tabs.index("end")
        if not count:
            return "break"
        current = self.editor_tabs.index(self.editor_tabs.select())
        return self._select_editor((current + step) % count)

    def _active_editor(self) -> CodeEditor:
        current = self.editor_tabs.select()
        for editor in (self.source_editor, self.grammar_editor,
                       self.language_editor):
            if str(editor.master) == str(current):
                return editor
        widget = self.focus_get()
        for editor in (self.source_editor, self.grammar_editor,
                       self.language_editor):
            if widget is editor.text:
                return editor
        return self.source_editor

    def _editor_key(self, editor: CodeEditor) -> str:
        if editor is self.grammar_editor:
            return "grammar"
        if editor is self.language_editor:
            return "language"
        return "source"

    def _show_find(self, replace: bool = False) -> None:
        editor = self._active_editor()
        selection = editor.text.get("sel.first", "sel.last") \
            if editor.text.tag_ranges("sel") else ""
        if not self.find_bar.winfo_ismapped():
            self.find_bar.pack(fill="x", before=self.editor_tabs)
        self._find_visible = True
        if replace:
            self._toggle_replace_row(show=True)
        elif self.replace_row.winfo_ismapped():
            self.replace_row.pack_forget()
        if selection and "\n" not in selection:
            self.find_entry.delete(0, "end")
            self.find_entry.insert(0, selection)
        target = self.replace_entry if replace else self.find_entry
        target.focus_set()
        if target is self.find_entry:
            self.find_entry.select_range(0, "end")
        self._update_find()

    def _toggle_replace_row(self, show: Optional[bool] = None) -> None:
        visible = self.replace_row.winfo_ismapped()
        if show is None:
            show = not visible
        if show:
            self.replace_row.pack(fill="x")
            self.replace_entry.focus_set()
        else:
            self.replace_row.pack_forget()

    def _replace_current(self) -> None:
        query = self.find_entry.get()
        if not query:
            return
        editor = self._active_editor()
        if editor.replace_current(query, self.replace_entry.get(),
                                  self._find_case):
            editor._dirty = True
            self._on_editor_changed(self._editor_key(editor))
            self._update_find()
            self._set_status("Replaced match", "success")
        else:
            self._set_status("No match to replace", "warning")

    def _replace_all(self) -> None:
        query = self.find_entry.get()
        if not query:
            return
        editor = self._active_editor()
        count = editor.replace_all(query, self.replace_entry.get(),
                                   self._find_case)
        if count:
            editor._dirty = True
            self._on_editor_changed(self._editor_key(editor))
            self._set_status(f"Replaced {count} occurrences", "success")
        else:
            self._set_status("No matches to replace", "warning")
        self._update_find()

    def _close_find(self) -> None:
        if self.find_bar.winfo_ismapped():
            self.find_bar.pack_forget()
        if self.replace_row.winfo_ismapped():
            self.replace_row.pack_forget()
        self._find_visible = False
        for editor in (self.source_editor, self.grammar_editor,
                       self.language_editor):
            editor.clear_search()
        self._active_editor().text.focus_set()

    def _toggle_find_case(self) -> None:
        self._find_case = not self._find_case
        self.find_case_button.configure(
            fg=ACCENT if self._find_case else MUTED
        )
        self._update_find()

    def _update_find(self) -> None:
        self._find_query = self.find_entry.get()
        editor = self._active_editor()
        for candidate in (self.source_editor, self.grammar_editor,
                          self.language_editor):
            if candidate is not editor:
                candidate.clear_search()
        if not self._find_query:
            editor.clear_search()
            self.find_count.config(text="")
            return
        count = editor.find_all(self._find_query, self._find_case)
        self.find_count.config(
            text=f"{count} match{'' if count == 1 else 'es'}" if count
            else "no matches",
            fg=MUTED if count else RED,
        )

    def _find_next(self, forward: bool) -> str:
        if not self._find_query:
            self._update_find()
        found = self._active_editor().find_next(
            self._find_query, self._find_case, forward
        )
        if not found:
            self.find_count.config(text="no matches", fg=RED)
        return "break"

    def _go_to_line(self) -> None:
        editor = self._active_editor()
        line, _column = editor.current_line()
        value = prompt(self, PALETTE, "Go to Line", "Line number:",
                       initial=str(line))
        if not value:
            return
        try:
            target = int(value.strip())
        except ValueError:
            self._set_status("Enter a line number", "warning")
            return
        editor.goto_line(max(1, target))
        self._update_cursor(editor)

    # ------------------------------------------------------------------
    # Zoom / wrap / run-on-save
    # ------------------------------------------------------------------

    def _editors(self) -> tuple[CodeEditor, ...]:
        return (self.source_editor, self.grammar_editor, self.language_editor)

    def _zoom(self, delta: int) -> None:
        self._apply_font_size(self._font_size + delta)

    def _reset_zoom(self) -> None:
        self._apply_font_size(11)

    def _apply_font_size(self, size: int) -> None:
        self._font_size = max(8, min(24, size))
        for editor in self._editors():
            editor.set_font_size(self._font_size)
        settings.save(editor_font_size=self._font_size)
        self._set_status(f"Editor font {self._font_size} pt")

    def _toggle_wrap(self) -> None:
        self._wrap = not self._wrap
        for editor in self._editors():
            if editor.word_wrap != self._wrap:
                editor.toggle_wrap()
        settings.save(word_wrap=self._wrap)
        self._set_status("Word wrap on" if self._wrap else "Word wrap off")

    def _toggle_run_on_save(self) -> None:
        self._run_on_save = bool(self._run_on_save_var.get())
        settings.save(run_on_save=self._run_on_save)
        self._set_status(
            "Run on save enabled" if self._run_on_save else "Run on save off"
        )

    # ------------------------------------------------------------------
    # Pipeline stages
    # ------------------------------------------------------------------

    def _set_stage(self, stage: str, state: str) -> None:
        """Mark a pipeline stage idle, passing, or failing."""
        marks = {"idle": MUTED, "ok": GREEN, "error": RED}
        colour = marks.get(state, marks["idle"])
        label = self.pipeline_labels.get(stage)
        if label is not None:
            label.config(text=stage, fg=colour if state != "idle" else MUTED)
        status = self.pipeline_state_labels.get(stage)
        if status is not None:
            words = {"idle": "Idle", "ok": "Ready", "error": "Failed"}
            status.config(text=words.get(state, "Idle"), fg=colour)
        dot = self.pipeline_dots.get(stage)
        if dot is not None:
            dot.delete("all")
            fill = colour if state != "idle" else mix(MUTED, PANEL, 0.45)
            dot.create_oval(2, 2, 9, 9, fill=fill, outline="")
        self._stage_state[stage] = state

    def _reset_stages(self, *stages: str) -> None:
        for stage in stages:
            self._set_stage(stage, "idle")

    def _set_status(self, text: str, level: str = "info") -> None:
        colours = {"info": FG, "success": GREEN, "error": RED,
                   "warning": YELLOW}
        self._status_text = text
        self._status_level = level
        colour = colours.get(level, FG)
        self.status_label.config(text=text, fg=colour)
        self.status_dot.delete("all")
        self.status_dot.create_oval(2, 2, 9, 9, fill=colour, outline="")

    def _edit_event(self, event: str) -> None:
        widget = self.focus_get()
        if isinstance(widget, tk.Text):
            widget.event_generate(event)

    # ------------------------------------------------------------------
    # Theme
    # ------------------------------------------------------------------

    def _choose_theme(self, name: str) -> None:
        """Switch palettes in place, keeping documents and output intact."""
        self.theme_var.set(name)
        if name == PALETTE.name:
            return
        settings.save(theme=name)
        self._theme_name = name
        _apply_palette(name)
        self._rebuild_interface()
        self._log(f"Theme switched to {PALETTE.title}", "info")
        self._set_status(f"Theme: {PALETTE.title}", "success")

    def _restart_with_theme(self, name: str) -> None:  # pragma: no cover - GUI
        """Compatibility hook: relaunch into ``name`` instead of repainting."""
        self._sync_documents()
        command = [sys.executable, "-m", "lashon.ide.app"]
        if self.project is not None:
            command.append(str(self.project.root))
        command += ["--theme", name]
        self.destroy()
        os.execv(sys.executable, command)

    def _rebuild_interface(self) -> None:
        """Rebuild every widget after a palette change."""
        texts = {
            "source": self.source_editor.get_text(),
            "grammar": self.grammar_editor.get_text(),
            "language": self.language_editor.get_text(),
        }
        selection = self.editor_tabs.index(self.editor_tabs.select())
        output_selection = self._current_output_name()
        dirty = dict(self._dirty)
        titles = dict(self._editor_titles)
        cursor = self._active_editor().current_line()

        if self._clock_job:
            try:
                self.after_cancel(self._clock_job)
            except tk.TclError:  # pragma: no cover
                pass
            self._clock_job = None
        if self._auto_validate_job:
            try:
                self.after_cancel(self._auto_validate_job)
            except tk.TclError:  # pragma: no cover
                pass
            self._auto_validate_job = None

        menu_name = self.cget("menu")
        if menu_name:
            try:
                self.nametowidget(menu_name).destroy()
            except (tk.TclError, KeyError):  # pragma: no cover
                pass
        self.configure(menu="")
        if getattr(self, "_shell", None) is not None:
            self._shell.destroy()

        self._build_interface()

        self._loading = True
        for key, editor in (("source", self.source_editor),
                            ("grammar", self.grammar_editor),
                            ("language", self.language_editor)):
            editor.set_text(texts[key])
        self._loading = False
        self._dirty = dirty
        self._editor_titles = titles
        self._retitle_editor_tabs()
        self.editor_tabs.select(selection)
        if self.project is not None:
            self._refresh_project_tree()
            self._update_project_info()
            self.repl_panel.use_grammar(self.studio.grammar) \
                if self.studio.grammar is not None else None
            version = str(self.project.config.get("version", "") or "")
            self.project_label.config(text=self.project.name)
            self.project_version_label.config(
                text=f"version {version}" if version else "language project"
            )
            self.title(f"Lashon Studio — {self.project.name}")
        self._set_status(self._status_text, self._status_level)
        self._select_output(output_selection)
        self._active_editor().goto_line(*cursor)
        if self.project is None:
            self._show_welcome()

    def _restore_state(self) -> None:
        """Replay cached output after the interface is rebuilt."""
        for timestamp, message, level in self._console_entries:
            self._write_log(timestamp, message, level)
        for backend, text in self._code_cache.items():
            widget = self.code_views[backend]
            widget.config(state="normal")
            widget.delete("1.0", "end")
            widget.insert("1.0", text)
            widget.config(state="disabled")
        for name, value in self._variable_rows:
            self.variables_tree.insert("", "end", values=(name, value))
        for severity, line, column, message, target in self._problem_records:
            location = f"{line}:{column}" if line and column else (
                f"line {line}" if line else "")
            item = self.problems_tree.insert(
                "", "end", values=(severity.upper(), location, message),
                tags=(severity,),
            )
            self._problem_targets[item] = (
                f"{target}|{line or 1}|{column or 1}"
            )
        if self._ast_snapshot is not None:
            def insert(parent: str, node: dict, depth: int) -> None:
                item = self.ast_tree.insert(
                    parent, "end", text=node["label"], open=depth < 2
                )
                for child in node["children"]:
                    insert(item, child, depth + 1)
            insert("", self._ast_snapshot, 0)
        for stage, state in self._stage_state.items():
            if stage in self.pipeline_labels:
                self._set_stage(stage, state)
        self._update_problem_badge()
        self._sync_empty_states()
        self._on_output_tab_changed()

    # ------------------------------------------------------------------
    # Welcome screen
    # ------------------------------------------------------------------

    def _show_welcome(self) -> None:
        if not hasattr(self, "welcome"):
            return
        self._render_welcome()
        self.welcome.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.welcome.lift()
        self._welcome_visible = True

    def _hide_welcome(self) -> None:
        if hasattr(self, "welcome"):
            self.welcome.place_forget()
        self._welcome_visible = False

    def _render_welcome(self) -> None:
        for child in self.welcome.winfo_children():
            child.destroy()
        card = tk.Frame(self.welcome, bg=PANEL, highlightthickness=1,
                        highlightbackground=BORDER)
        card.place(relx=0.5, rely=0.5, anchor="center", width=680)

        mark = tk.Canvas(card, width=44, height=44, bg=PANEL,
                         highlightthickness=0)
        mark.pack(pady=(SPACE["xl"], SPACE["sm"]))
        self._draw_logo(mark)

        tk.Label(card, text="Design a language", bg=PANEL, fg=FG,
                 font=(UI_FONT[0], 18, "bold")).pack()
        tk.Label(
            card,
            text="Write a PEG grammar, parse source, run it, and emit "
                 "Python, C, WASM, and LLVM IR.",
            bg=PANEL, fg=MUTED, font=UI_FONT, wraplength=560,
            justify="center",
        ).pack(pady=(SPACE["xs"], SPACE["lg"]))

        actions = tk.Frame(card, bg=PANEL)
        actions.pack()
        icon_button(actions, "Open project", "folder", self._open_project,
                    PALETTE, variant="primary").pack(side="left",
                                                     padx=SPACE["xs"])
        icon_button(actions, "New project", "plus", self._new_project,
                    PALETTE, variant="secondary").pack(side="left",
                                                       padx=SPACE["xs"])
        icon_button(actions, "Aurora sample", "star",
                    self._load_sample_project, PALETTE,
                    variant="secondary").pack(side="left", padx=SPACE["xs"])

        recents = settings.recent_projects()
        if recents:
            tk.Label(card, text="RECENT", bg=PANEL, fg=MUTED,
                     font=SECTION_FONT).pack(anchor="w", padx=SPACE["xl"],
                                             pady=(SPACE["lg"], SPACE["xs"]))
            holder = tk.Frame(card, bg=PANEL)
            holder.pack(fill="x", padx=SPACE["xl"], pady=(0, SPACE["xl"]))
            for path in recents[:5]:
                row = tk.Frame(holder, bg=PANEL, cursor="hand2")
                row.pack(fill="x", pady=1)
                name = tk.Label(row, text=Path(path).name, bg=PANEL, fg=FG,
                                font=UI_FONT_BOLD, anchor="w")
                name.pack(side="left")
                location = tk.Label(row, text=str(Path(path).parent),
                                    bg=PANEL, fg=MUTED,
                                    font=MONO_FONT_SMALL, anchor="w")
                location.pack(side="left", padx=SPACE["sm"])
                for widget in (row, name, location):
                    widget.bind("<Button-1>",
                                lambda _e, target=path: self._open_recent(target))
                    widget.bind(
                        "<Enter>",
                        lambda _e, r=row: [w.configure(bg=PANEL_ALT)
                                           for w in r.winfo_children()]
                        + [r.configure(bg=PANEL_ALT)],
                    )
                    widget.bind(
                        "<Leave>",
                        lambda _e, r=row: [w.configure(bg=PANEL)
                                           for w in r.winfo_children()]
                        + [r.configure(bg=PANEL)],
                    )
        else:
            tk.Frame(card, bg=PANEL, height=SPACE["xl"]).pack()

    # ------------------------------------------------------------------
    # Command palette / quick open
    # ------------------------------------------------------------------

    def _commands(self) -> List[PaletteItem]:
        """Every action the command palette offers, with fuzzy keywords."""
        items: List[PaletteItem] = [
            PaletteItem("New project...", self._new_project,
                        "Create a language project from a folder",
                        "Ctrl+N", "File", "create init scaffold"),
            PaletteItem("Open project...", self._open_project,
                        "Open an existing language project",
                        "Ctrl+O", "File", "load folder"),
            PaletteItem("Open language config...", self._open_config,
                        "Load a YAML or JSON language definition",
                        "", "File", "yaml json"),
            PaletteItem("Save project", self._save_project,
                        "Persist grammar, config, and samples",
                        "Ctrl+S", "File", "write"),
            PaletteItem("Close project", self._close_project,
                        "Return to the welcome screen", "", "File", "exit"),
            PaletteItem("Validate grammar", self._validate_grammar,
                        "Check the grammar and show problems",
                        "Ctrl+Shift+V", "Run", "check lint"),
            PaletteItem("Parse source", self._parse_source,
                        "Build an AST from the current program",
                        "F6", "Run", "ast tree"),
            PaletteItem("Run program", self._run_program,
                        "Execute with the project grammar",
                        "F5", "Run", "execute"),
            PaletteItem("Generate all backends", self._generate_all,
                        "Emit Python, C, WASM, and LLVM IR",
                        "F7", "Run", "codegen compile"),
            PaletteItem("Open Aurora reference project",
                        self._load_sample_project,
                        "Browse a complete example language",
                        "", "Samples", "example demo"),
            PaletteItem("Find in file...", self._show_find,
                        "Highlight matches in the active editor",
                        "Ctrl+F", "Edit", "search"),
            PaletteItem("Replace in file...", lambda: self._show_find(replace=True),
                        "Find and replace text in the active editor",
                        "Ctrl+H", "Edit", "substitute"),
            PaletteItem("Go to line...", self._go_to_line,
                        "Jump to a line in the active editor",
                        "Ctrl+G", "Edit", "cursor"),
            PaletteItem("Zoom in", lambda: self._zoom(1),
                        "Increase the editor font size", "Ctrl+=", "View",
                        "font bigger"),
            PaletteItem("Zoom out", lambda: self._zoom(-1),
                        "Decrease the editor font size", "Ctrl+-", "View",
                        "font smaller"),
            PaletteItem("Toggle word wrap", self._toggle_wrap,
                        "Wrap long lines in the editors", "Alt+Z", "View",
                        "soft wrap"),
            PaletteItem("Copy output", self._copy_output,
                        "Copy the active output pane", "", "Output",
                        "clipboard"),
            PaletteItem("Export output...", self._export_output,
                        "Save generated code or logs to a file", "", "Output",
                        "download save"),
            PaletteItem("Clear output", self._clear_output,
                        "Empty the active output pane", "", "Output",
                        "reset"),
            PaletteItem("Focus REPL", self._open_repl,
                        "Evaluate statements one at a time",
                        "Ctrl+R", "Run", "interactive prompt"),
            PaletteItem("Keyboard shortcuts", self._show_shortcuts,
                        "Every key binding in one list", "F1", "Help", "keys"),
            PaletteItem("About Lashon Studio", self._show_about,
                        "Version and project links", "", "Help", "version"),
        ]
        for name in theme_names():
            items.append(
                PaletteItem(
                    f"Theme: {get_palette(name).title}",
                    lambda chosen=name: self._choose_theme(chosen),
                    "Switch the workbench palette", "", "View",
                    "appearance colour color dark light crt",
                )
            )
        return items

    def _show_palette(self) -> None:
        self.command_palette = CommandPalette(
            self, PALETTE, title="Command Palette",
            placeholder="Type a command...", items=self._commands(),
        )

    def _quick_open(self) -> None:
        paths = sorted(
            (value[1] for value in self._tree_paths.values()
             if value[1] is not None),
            key=lambda path: path.name,
        )
        if not paths:
            self._set_status("No files in this project")
            return
        root = self.project.root if self.project else None
        items = [
            PaletteItem(
                path.name,
                lambda target=path: self._load_source_file(target),
                _short_path(path, root),
                "", path.suffix.lstrip("."),
                f"{path.name} {_short_path(path, root)}",
            )
            for path in paths
        ]
        CommandPalette(
            self, PALETTE, title="Quick Open",
            placeholder="Find a file by name...", items=items,
        )

    # ------------------------------------------------------------------
    # Help
    # ------------------------------------------------------------------

    def _show_shortcuts(self) -> None:
        window = tk.Toplevel(self)
        window.title("Keyboard Shortcuts")
        window.configure(bg=BG)
        window.transient(self)
        window.geometry("560x430")
        window.resizable(False, False)

        tk.Label(window, text="Keyboard shortcuts", bg=BG, fg=FG,
                 font=(UI_FONT[0], 14, "bold")).pack(
            anchor="w", padx=SPACE["xl"], pady=(SPACE["lg"], SPACE["sm"])
        )
        grid = tk.Frame(window, bg=PANEL, highlightthickness=1,
                        highlightbackground=BORDER)
        grid.pack(fill="both", expand=True, padx=SPACE["xl"],
                  pady=(0, SPACE["lg"]))
        rows = [
            ("Ctrl+N", "New project"),
            ("Ctrl+O", "Open project"),
            ("Ctrl+S", "Save project"),
            ("Ctrl+P", "Quick open file"),
            ("Ctrl+Shift+P", "Command palette"),
            ("Ctrl+F", "Find in file"),
            ("Ctrl+G", "Go to line"),
            ("Ctrl+Shift+V", "Validate grammar"),
            ("F5 / F6 / F7", "Run · Parse · Generate"),
            ("Ctrl+= / Ctrl+-", "Zoom editor"),
            ("Alt+Z", "Toggle word wrap"),
            ("Ctrl+R", "Focus REPL"),
            ("F1", "This help"),
        ]
        for index, (keys, description) in enumerate(rows):
            tk.Label(grid, text=keys, bg=PANEL, fg=ACCENT,
                     font=MONO_FONT_SMALL, anchor="w").grid(
                row=index, column=0, sticky="w", padx=SPACE["md"], pady=5
            )
            tk.Label(grid, text=description, bg=PANEL, fg=FG,
                     font=UI_FONT, anchor="w").grid(
                row=index, column=1, sticky="w", padx=SPACE["md"], pady=5
            )
        grid.columnconfigure(1, weight=1)
        button(window, "Close", window.destroy, PALETTE,
               variant="primary").pack(pady=(0, SPACE["lg"]))

    def _show_about(self) -> None:
        from lashon import __version__

        window = tk.Toplevel(self)
        window.title("About Lashon Studio")
        window.configure(bg=BG)
        window.transient(self)
        window.resizable(False, False)
        window.geometry("520x390")

        card = tk.Frame(window, bg=PANEL, highlightthickness=1,
                        highlightbackground=BORDER)
        card.pack(fill="both", expand=True, padx=SPACE["lg"],
                  pady=SPACE["lg"])

        mark = tk.Canvas(card, width=52, height=52, bg=PANEL,
                         highlightthickness=0)
        mark.pack(pady=(SPACE["xl"], SPACE["sm"]))
        self._draw_logo(mark)

        tk.Label(card, text="Lashon Studio", bg=PANEL, fg=FG,
                 font=(UI_FONT[0], 18, "bold")).pack()
        tk.Label(card, text=f"Version {__version__}", bg=PANEL, fg=ACCENT,
                 font=MONO_FONT_SMALL).pack(pady=(2, SPACE["md"]))

        tk.Label(
            card,
            text="Design PEG grammars, parse source into an AST, run "
                 "programs, and emit Python, C, WebAssembly, and LLVM IR.",
            bg=PANEL, fg=MUTED, font=UI_FONT, wraplength=400,
            justify="center",
        ).pack(padx=SPACE["xl"])

        chips = tk.Frame(card, bg=PANEL)
        chips.pack(pady=SPACE["md"])
        for label in ("PEG", "Packrat", "Python", "C", "WASM", "LLVM IR"):
            badge(chips, label, PALETTE, "accent").pack(
                side="left", padx=3
            )

        tk.Label(
            card, text="github.com/James-HoneyBadger/LashonStudio",
            bg=PANEL, fg=PALETTE.text_dim, font=MONO_FONT_SMALL,
        ).pack(pady=(0, SPACE["md"]))

        button(card, "Close", window.destroy, PALETTE,
               variant="primary").pack(pady=(0, SPACE["lg"]))
        window.bind("<Escape>", lambda _e: window.destroy())


def main() -> None:
    """Launch Lashon Studio.

    Usage:
        lashon-ide [project-directory-or-config] [source-file]
    """
    import argparse

    parser = argparse.ArgumentParser(description="Lashon Studio")
    parser.add_argument(
        "project", nargs="?", default=None,
        help="Project directory or language configuration file",
    )
    parser.add_argument(
        "source", nargs="?", default=None, help="Source file to open",
    )
    parser.add_argument(
        "--theme", choices=theme_names(), default=None,
        help="Palette: studio (default), midnight, graphite, daylight, "
             "green, or amber",
    )
    args = parser.parse_args()

    if args.theme:
        os.environ["LASHON_THEME"] = args.theme

    if not _display_available():
        print(
            "Lashon Studio needs a graphical display (X11/Wayland on Linux,\n"
            "Aqua on macOS, Win32 on Windows) and a Python build with tkinter.\n"
            "\n"
            "Headless alternatives with the same engine:\n"
            "  lashon run <file> --config <language.yaml>   run a program\n"
            "  lashon validate <language.yaml>              check a language\n"
            "  lashon lsp --config <language.yaml> --stdio  editor integration\n"
            "  lashon-rs run <grammar.peg> <program>        native, no Python\n",
            file=sys.stderr,
        )
        raise SystemExit(1)

    app = LashonIDE(args.project, args.source)
    app.mainloop()


def _display_available() -> bool:
    """True when Tk can open a window on this machine."""
    try:
        probe = tk.Tk()
    except tk.TclError:
        return False
    probe.destroy()
    return True
