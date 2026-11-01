"""Lashon IDE — code editor.

A focused Tkinter editor: a quiet gutter with an active-line marker, syntax
highlighting that understands comments and strings, in-editor find, font
zoom, and soft wrap. Everything is driven by the palette returned from
:func:`lashon.ide.theme.editor_colors`, so the editor repaints with the rest
of the workbench.
"""

from __future__ import annotations

import re
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Any, Callable, Dict, List, Optional


class LineNumbers(tk.Canvas):
    """Line-number margin with an active-line and error markers."""

    MIN_WIDTH = 46

    def __init__(self, parent: tk.Widget, text_widget: tk.Text,
                 colors: Optional[Dict[str, str]] = None, **kwargs):
        colours = colors or CodeEditor.DEFAULT_COLORS
        super().__init__(
            parent, width=self.MIN_WIDTH, bg=colours["gutter_bg"],
            highlightthickness=0, bd=0, **kwargs,
        )
        self.text_widget = text_widget
        self._colors = colours
        self._font = tkfont.Font(family="DejaVu Sans Mono", size=10)
        self._font_active = tkfont.Font(
            family="DejaVu Sans Mono", size=10, weight="bold"
        )
        self.error_lines: set[int] = set()

    def set_colors(self, colours: Dict[str, str]) -> None:
        self._colors = colours
        self.configure(bg=colours["gutter_bg"])
        self.redraw()

    def set_font_size(self, size: int) -> None:
        family = self._font.cget("family")
        self._font.configure(family=family, size=size)
        self._font_active.configure(family=family, size=size, weight="bold")
        self.redraw()

    def redraw(self, _event: Any = None) -> None:
        """Repaint the visible line numbers."""
        self.delete("all")
        try:
            current = int(str(self.text_widget.index("insert")).split(".")[0])
        except (tk.TclError, ValueError):  # pragma: no cover - teardown
            return

        total = int(str(self.text_widget.index("end-1c")).split(".")[0])
        width = max(
            self.MIN_WIDTH,
            self._font.measure(str(total)) + 24,
        )
        if int(float(self.cget("width"))) != width:
            self.configure(width=width)

        i = self.text_widget.index("@0,0")
        last = None
        while True:
            dline = self.text_widget.dlineinfo(i)
            if dline is None:
                break
            line_num = int(str(i).split(".")[0])
            y = dline[1]
            if line_num in self.error_lines:
                self.create_rectangle(
                    0, y, 3, y + dline[3], fill=self._colors["error"],
                    outline="",
                )
            active = line_num == current
            self.create_text(
                width - 12, y + dline[3] // 2,
                anchor="e",
                text=str(line_num),
                fill=(self._colors["gutter_active"] if active
                      else self._colors["gutter_fg"]),
                font=(self._font_active if active else self._font),
            )
            last = (line_num, y, dline[3])
            i = self.text_widget.index(f"{i}+1line")

        if last is not None:
            self.create_line(
                width - 0.5, 0, width - 0.5, last[1] + last[2] * 2,
                fill=self._colors["indent_guide"],
            )


class CodeEditor(tk.Frame):
    """Code editor widget with line numbers and syntax highlighting."""

    DEFAULT_COLORS = {
        "background": "#0b0e14",
        "foreground": "#e6ebf5",
        "keyword": "#7c9cff",
        "string": "#3ddc97",
        "number": "#5cc8ff",
        "comment": "#8a96a8",
        "operator": "#c3cad6",
        "function": "#f6c177",
        "type": "#f6c177",
        "error": "#ff6b81",
        "cursor": "#7c9cff",
        "selection": "#24314a",
        "current_line": "#111823",
        "gutter_bg": "#10151d",
        "gutter_fg": "#8a96a8",
        "gutter_active": "#e6ebf5",
        "indent_guide": "#232b38",
        "match": "#24314a",
    }

    def __init__(self, parent: tk.Widget, keywords: Optional[List[str]] = None,
                 colors: Optional[Dict[str, str]] = None,
                 font_size: int = 11, **kwargs):
        super().__init__(parent, bg=(colors or self.DEFAULT_COLORS)["background"],
                         **kwargs)
        self.colors = {**self.DEFAULT_COLORS, **(colors or {})}
        self.keywords = keywords or [
            "def", "class", "if", "elif", "else", "while", "for", "in",
            "return", "import", "from", "as", "try", "except", "finally",
            "with", "yield", "lambda", "pass", "break", "continue",
            "and", "or", "not", "is", "True", "False", "None",
            "print", "let", "var", "const", "fn", "func", "function",
        ]
        self.font_size = font_size
        self._on_change_callback: Optional[Callable] = None
        self._highlight_job: Optional[str] = None
        self._dirty = False
        self._wrap = False
        self._error_lines: set[int] = set()
        self._setup_widgets()
        self._setup_tags()
        self._bind_events()
        self._paint_current_line()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def _setup_widgets(self) -> None:
        self._font = tkfont.Font(family="DejaVu Sans Mono", size=self.font_size)
        self.configure(bg=self.colors["background"])

        self._scrollbar = ttk.Scrollbar(
            self, orient="vertical", style="Vertical.TScrollbar"
        )
        self._scrollbar.pack(side="right", fill="y")

        self.text = tk.Text(
            self,
            wrap="none",
            font=self._font,
            bg=self.colors["background"],
            fg=self.colors["foreground"],
            insertbackground=self.colors["cursor"],
            insertwidth=2,
            selectbackground=self.colors["selection"],
            selectforeground=self.colors["foreground"],
            undo=True,
            maxundo=200,
            padx=14,
            pady=10,
            spacing1=2,
            spacing3=2,
            tabs=self._font.measure("    "),
            relief="flat",
            highlightthickness=0,
            bd=0,
            blockcursor=False,
        )

        self.line_numbers = LineNumbers(self, self.text, self.colors)
        self.line_numbers.pack(side="left", fill="y")
        self.text.pack(side="left", fill="both", expand=True)

        self._scrollbar.config(command=self._scroll_both)
        self.text.config(yscrollcommand=self._on_scroll)

    def _setup_tags(self) -> None:
        family = self._font.cget("family")
        size = self.font_size
        self.text.tag_configure(
            "keyword", foreground=self.colors["keyword"],
            font=(family, size, "bold"),
        )
        self.text.tag_configure("string", foreground=self.colors["string"])
        self.text.tag_configure("number", foreground=self.colors["number"])
        self.text.tag_configure(
            "comment", foreground=self.colors["comment"],
            font=(family, size, "italic"),
        )
        self.text.tag_configure("operator",
                                foreground=self.colors["operator"])
        self.text.tag_configure("function",
                                foreground=self.colors["function"])
        self.text.tag_configure("type", foreground=self.colors["type"])
        self.text.tag_configure("error", underline=True,
                                underlinefg=self.colors["error"])
        self.text.tag_configure("current_line",
                                background=self.colors["current_line"])
        self.text.tag_configure("find_match",
                                background=self.colors["match"])
        self.text.tag_configure(
            "find_current", background=self.colors["keyword"],
            foreground=self.colors["background"],
        )
        self.text.tag_raise("error")
        self.text.tag_raise("find_match")
        self.text.tag_raise("find_current")

    def _bind_events(self) -> None:
        self.text.bind("<<Modified>>", self._on_modified)
        self.text.bind("<KeyRelease>", self._on_key)
        self.text.bind("<ButtonRelease-1>", self._after_cursor_move)
        self.text.bind("<Configure>", lambda _e: self._redraw_gutter())
        self.text.bind("<MouseWheel>",
                       lambda _e: self.after_idle(self._redraw_gutter))
        self.text.bind("<Button-4>",
                       lambda _e: self.after_idle(self._redraw_gutter))
        self.text.bind("<Button-5>",
                       lambda _e: self.after_idle(self._redraw_gutter))
        self.text.bind("<FocusIn>", lambda _e: self._paint_current_line())
        self.text.bind("<Return>", self._on_return, add="+")
        self.text.bind("<Tab>", self._on_tab, add="+")

    # ------------------------------------------------------------------
    # Scrolling
    # ------------------------------------------------------------------

    def _on_scroll(self, first: str, last: str) -> None:
        self._scrollbar.set(first, last)
        self.after_idle(self._redraw_gutter)

    def _scroll_both(self, *args: Any) -> None:
        self.text.yview(*args)
        self.after_idle(self._redraw_gutter)

    def _redraw_gutter(self) -> None:
        self.line_numbers.error_lines = set(self._error_lines)
        self.line_numbers.redraw()

    # ------------------------------------------------------------------
    # Editing behaviour
    # ------------------------------------------------------------------

    def _on_modified(self, _event: Any = None) -> None:
        if not self.text.edit_modified():
            return
        self.text.edit_modified(False)
        self._dirty = True
        self._queue_highlight()
        self._redraw_gutter()
        if self._on_change_callback:
            self._on_change_callback()

    def _on_key(self, event: Any = None) -> None:
        self._paint_current_line()
        self.after_idle(self._redraw_gutter)
        if event is not None and event.keysym in ("Return", "Tab"):
            self._queue_highlight()

    def _after_cursor_move(self, _event: Any = None) -> None:
        self._paint_current_line()
        self.after_idle(self._redraw_gutter)

    def _on_return(self, _event: Any = None) -> str:
        """Insert a newline and keep the current block's indentation."""
        cursor = self.text.index("insert")
        line_num = int(cursor.split(".")[0])
        current = self.text.get(f"{line_num}.0", f"{line_num}.end")
        reference = current
        if not current.strip() and line_num > 1:
            reference = self.text.get(f"{line_num - 1}.0",
                                      f"{line_num - 1}.end")
        indent = len(reference) - len(reference.lstrip())
        if reference.rstrip().endswith((":", "{", "[", "(")):
            indent += 4
        self.text.insert("insert", "\n" + " " * indent)
        self.text.see("insert")
        self._queue_highlight()
        return "break"

    def _on_tab(self, _event: Any = None) -> str:
        """Insert four spaces rather than a literal tab."""
        self.text.insert("insert", "    ")
        self._queue_highlight()
        return "break"

    def _paint_current_line(self) -> None:
        self.text.tag_remove("current_line", "1.0", "end")
        try:
            start = self.text.index("insert linestart")
            end = self.text.index("insert lineend")
        except tk.TclError:  # pragma: no cover - teardown
            return
        self.text.tag_add("current_line", start, end)
        self.text.tag_lower("current_line")
        self.line_numbers.redraw()

    # ------------------------------------------------------------------
    # Highlighting
    # ------------------------------------------------------------------

    def _queue_highlight(self) -> None:
        if self._highlight_job is not None:
            try:
                self.after_cancel(self._highlight_job)
            except tk.TclError:  # pragma: no cover - teardown
                pass
        self._highlight_job = self.after(30, self._run_highlight)

    def _run_highlight(self) -> None:
        self._highlight_job = None
        self.highlight_syntax()

    def _pattern(self) -> re.Pattern:
        return re.compile(
            r"(?P<comment>//[^\n]*|\#[^\n]*)"
            r"|(?P<string>\"\"\"[\s\S]*?\"\"\"|'''[\s\S]*?'''"
            r"|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*')"
            r"|(?P<number>\b\d+(?:\.\d+)?\b)"
            r"|(?P<word>[A-Za-z_][A-Za-z0-9_]*)"
            r"|(?P<operator>[-+*/%<>=!&|^~?:]+)"
        )

    def highlight_syntax(self) -> None:
        """Re-tokenise the buffer and repaint syntax tags."""
        for tag in ("keyword", "string", "number", "comment", "function",
                    "type", "operator"):
            self.text.tag_remove(tag, "1.0", "end")

        content = self.get_text()
        if not content.strip():
            return

        keywords = {word for word in self.keywords}
        for match in self._pattern().finditer(content):
            kind = match.lastgroup
            start = f"1.0+{match.start()}c"
            end = f"1.0+{match.end()}c"
            if kind == "word":
                word = match.group()
                following = content[match.end():match.end() + 8].lstrip()
                if word in keywords:
                    tag = "keyword"
                elif following.startswith("("):
                    tag = "function"
                elif word[:1].isupper():
                    tag = "type"
                else:
                    continue
            else:
                tag = kind
            if tag:
                self.text.tag_add(tag, start, end)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_text(self) -> str:
        """Get the editor content."""
        return self.text.get("1.0", "end-1c")

    def set_text(self, content: str) -> None:
        """Replace all editor content and reset undo history."""
        self.text.delete("1.0", "end")
        self.text.insert("1.0", content)
        self.text.edit_reset()
        self.text.edit_modified(False)
        self._dirty = False
        self.highlight_syntax()
        self._paint_current_line()
        self._redraw_gutter()

    def set_keywords(self, keywords: List[str]) -> None:
        """Update the keyword list for highlighting."""
        self.keywords = list(keywords)
        self.highlight_syntax()

    def set_colors(self, colors: Dict[str, str]) -> None:
        """Repaint the editor with a new palette."""
        self.colors = {**self.DEFAULT_COLORS, **colors}
        self.configure(bg=self.colors["background"])
        self.text.configure(
            bg=self.colors["background"],
            fg=self.colors["foreground"],
            insertbackground=self.colors["cursor"],
            selectbackground=self.colors["selection"],
            selectforeground=self.colors["foreground"],
        )
        self._setup_tags()
        self.line_numbers.set_colors(self.colors)
        self.highlight_syntax()
        self._paint_current_line()

    def set_font_size(self, size: int) -> None:
        """Set the editor's point size (clamped to a comfortable range)."""
        size = max(8, min(24, int(size)))
        if size == self.font_size:
            return
        self.font_size = size
        self._font.configure(size=size)
        self.text.configure(tabs=self._font.measure("    "))
        self._setup_tags()
        self.line_numbers.set_font_size(max(8, size - 1))
        self.highlight_syntax()
        self._redraw_gutter()

    def toggle_wrap(self) -> bool:
        """Toggle soft wrap; returns the new state."""
        self._wrap = not self._wrap
        self.text.configure(wrap="word" if self._wrap else "none")
        self._redraw_gutter()
        return self._wrap

    @property
    def word_wrap(self) -> bool:
        return self._wrap

    @property
    def dirty(self) -> bool:
        return self._dirty

    def mark_clean(self) -> None:
        self._dirty = False

    def on_change(self, callback: Callable) -> None:
        """Register a callback for content changes."""
        self._on_change_callback = callback

    def goto_line(self, line: int, column: int = 1) -> None:
        index = f"{max(1, line)}.{max(0, column - 1)}"
        self.text.mark_set("insert", index)
        self.text.see(index)
        self.text.focus_set()
        self._paint_current_line()

    def current_line(self) -> tuple[int, int]:
        line, column = self.text.index("insert").split(".")
        return int(line), int(column) + 1

    # -- errors --------------------------------------------------------

    def mark_error(self, line: int, col: int, length: int = 1) -> None:
        """Underline a diagnostic range and flag the line in the gutter."""
        start = f"{max(1, line)}.{max(0, col - 1)}"
        end = f"{max(1, line)}.{max(0, col - 1) + max(1, length)}"
        self.text.tag_add("error", start, end)
        self._error_lines.add(max(1, line))
        self._redraw_gutter()

    def clear_errors(self) -> None:
        self.text.tag_remove("error", "1.0", "end")
        self._error_lines.clear()
        self._redraw_gutter()

    # -- find ----------------------------------------------------------

    def clear_search(self) -> None:
        self.text.tag_remove("find_match", "1.0", "end")
        self.text.tag_remove("find_current", "1.0", "end")

    def find_all(self, query: str, case_sensitive: bool = False) -> int:
        """Highlight every occurrence and return the count."""
        self.clear_search()
        if not query:
            return 0
        count = 0
        start = "1.0"
        while True:
            hit = self.text.search(
                query, start, stopindex="end",
                nocase=not case_sensitive,
            )
            if not hit:
                break
            end = f"{hit}+{len(query)}c"
            self.text.tag_add("find_match", hit, end)
            start = end
            count += 1
        return count

    def find_next(self, query: str, case_sensitive: bool = False,
                  forward: bool = True) -> bool:
        """Move to the next occurrence, wrapping around."""
        if not query:
            return False
        self.text.tag_remove("find_current", "1.0", "end")
        start = self.text.index("insert")
        hit = self.text.search(
            query, start, stopindex="end" if forward else "1.0",
            backwards=not forward, nocase=not case_sensitive,
        )
        if not hit:
            hit = self.text.search(
                query, "1.0" if forward else "end",
                stopindex="end" if forward else "1.0",
                backwards=not forward, nocase=not case_sensitive,
            )
        if not hit:
            return False
        end = f"{hit}+{len(query)}c"
        self.text.tag_add("find_current", hit, end)
        self.text.mark_set("insert", end if forward else hit)
        self.text.see(hit)
        self._paint_current_line()
        return True

    def find(self, query: str, case_sensitive: bool = False) -> int:
        """Compatibility helper: highlight all occurrences, return the count."""
        return self.find_all(query, case_sensitive)

    def replace_current(self, query: str, replacement: str,
                        case_sensitive: bool = False) -> bool:
        """Replace the highlighted match, or the next one, then advance."""
        if not query:
            return False
        ranges = self.text.tag_ranges("find_current")
        if not ranges:
            if not self.find_next(query, case_sensitive):
                return False
            ranges = self.text.tag_ranges("find_current")
        if not ranges:
            return False
        start, end = str(ranges[0]), str(ranges[1])
        self.text.delete(start, end)
        self.text.insert(start, replacement)
        self.find_all(query, case_sensitive)
        self.find_next(query, case_sensitive)
        return True

    def replace_all(self, query: str, replacement: str,
                    case_sensitive: bool = False) -> int:
        """Replace every occurrence and return the count."""
        if not query:
            return 0
        count = 0
        start = "1.0"
        while True:
            hit = self.text.search(
                query, start, stopindex="end", nocase=not case_sensitive,
            )
            if not hit:
                break
            end = f"{hit}+{len(query)}c"
            self.text.delete(hit, end)
            self.text.insert(hit, replacement)
            start = f"{hit}+{len(replacement)}c"
            count += 1
        self.find_all(query, case_sensitive)
        return count
