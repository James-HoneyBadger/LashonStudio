"""Small, reusable widgets for the Lashon Studio workbench.

The widgets here carry the visual grammar of the app: flat buttons with a
single accent, quiet section headers, centred empty states, and a command
palette with fuzzy matching and full keyboard control. They read colours from
a :class:`lashon.ide.theme.Palette` and never hard-code either palette or font.
"""

from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass, field
from tkinter import ttk
from typing import Callable, List, Optional, Sequence

from lashon.ide.theme import (
    MONO_FONT_SMALL,
    SECTION_FONT,
    SPACE,
    UI_FONT,
    UI_FONT_BOLD,
    UI_FONT_SMALL,
    Palette,
    mix,
)

# ---------------------------------------------------------------------------
# Buttons
# ---------------------------------------------------------------------------


def button(
    parent: tk.Misc,
    text: str,
    command: Callable[[], object],
    palette: Palette,
    *,
    variant: str = "secondary",
    glyph: str = "",
    tooltip: Optional[str] = None,
    font: tuple = UI_FONT_BOLD,
) -> tk.Button:
    """Create a flat, hover-aware action button.

    Variants: ``primary`` (accent fill), ``secondary`` (raised surface),
    ``ghost`` (transparent until hovered), and ``danger``.
    """
    parent_bg = _widget_bg(parent)
    colours = {
        "primary": (
            palette.accent, palette.on_accent,
            palette.accent_hover, palette.on_accent,
        ),
        "secondary": (
            palette.panel_alt, palette.fg,
            palette.surface_high, palette.fg,
        ),
        "ghost": (
            parent_bg, palette.muted,
            palette.panel_alt, palette.fg,
        ),
        "danger": (
            parent_bg, palette.red,
            mix(palette.red, palette.panel, 0.82), palette.fg,
        ),
    }
    background, foreground, hover_bg, hover_fg = colours.get(
        variant, colours["secondary"]
    )
    label = f"{glyph}  {text}" if glyph else text
    widget = tk.Button(
        parent,
        text=label,
        command=command,
        bg=background,
        fg=foreground,
        activebackground=hover_bg,
        activeforeground=hover_fg,
        relief="flat",
        bd=0,
        padx=12,
        pady=6,
        font=font,
        cursor="hand2",
        highlightthickness=0,
        takefocus=0,
    )
    widget.bind("<Enter>", lambda _e: widget.configure(bg=hover_bg,
                                                       fg=hover_fg))
    widget.bind("<Leave>", lambda _e: widget.configure(bg=background,
                                                       fg=foreground))
    if tooltip:
        Tooltip(widget, tooltip, palette)
    return widget


def _widget_bg(widget: tk.Misc) -> str:
    try:
        return str(widget.cget("bg"))
    except tk.TclError:  # pragma: no cover - exotic widget
        return "#000000"


# ---------------------------------------------------------------------------
# Tooltips
# ---------------------------------------------------------------------------


class Tooltip:
    """A lightweight tooltip that follows the pointer after a short delay."""

    def __init__(self, widget: tk.Widget, text: str, palette: Palette,
                 delay: int = 450):
        self.widget = widget
        self.text = text
        self.palette = palette
        self.delay = delay
        self._job: Optional[str] = None
        self._window: Optional[tk.Toplevel] = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")
        widget.bind("<Destroy>", self._on_destroy, add="+")

    def _schedule(self, _event: object = None) -> None:
        self._cancel()
        self._job = self.widget.after(self.delay, self._show)

    def _cancel(self) -> None:
        if self._job is not None:
            try:
                self.widget.after_cancel(self._job)
            except tk.TclError:  # pragma: no cover - widget gone
                pass
            self._job = None

    def _show(self) -> None:
        if self._window is not None:
            return
        x = self.widget.winfo_rootx() + 12
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 8
        window = tk.Toplevel(self.widget)
        window.wm_overrideredirect(True)
        window.wm_attributes("-topmost", True)
        frame = tk.Frame(window, bg=self.palette.border)
        frame.pack()
        tk.Label(
            frame, text=self.text, bg=self.palette.panel_alt,
            fg=self.palette.fg, font=UI_FONT_SMALL, padx=8, pady=5,
        ).pack(padx=1, pady=1)
        window.wm_geometry(f"+{x}+{y}")
        self._window = window

    def _hide(self, _event: object = None) -> None:
        self._cancel()
        if self._window is not None:
            self._window.destroy()
            self._window = None

    def _on_destroy(self, event: object = None) -> None:
        """Cancel a pending tooltip when the widget goes away."""
        if getattr(event, "widget", self.widget) is not self.widget:
            return
        self._hide()


# ---------------------------------------------------------------------------
# Structure
# ---------------------------------------------------------------------------


def divider(parent: tk.Misc, palette: Palette, *, pady: int = 0,
            padx: int = 0) -> tk.Frame:
    """A one-pixel rule between content groups."""
    line = tk.Frame(parent, bg=palette.border, height=1)
    line.pack(fill="x", padx=padx, pady=pady)
    return line


def section_header(
    parent: tk.Misc,
    title: str,
    palette: Palette,
    *,
    hint: str = "",
    background: Optional[str] = None,
    padx: int = SPACE["md"],
) -> tk.Frame:
    """An uppercase section title with a trailing hairline and hint."""
    bg = background or _widget_bg(parent)
    row = tk.Frame(parent, bg=bg)
    row.pack(fill="x", padx=padx, pady=(SPACE["md"], SPACE["sm"]))
    tk.Label(
        row, text=title.upper(), bg=bg, fg=palette.muted,
        font=SECTION_FONT, anchor="w",
    ).pack(side="left")
    tk.Frame(row, bg=palette.border_soft, height=1).pack(
        side="left", fill="x", expand=True, padx=(SPACE["sm"], 0), pady=(6, 0)
    )
    if hint:
        tk.Label(
            row, text=hint, bg=bg, fg=palette.text_dim,
            font=MONO_FONT_SMALL, anchor="e",
        ).pack(side="right", padx=(SPACE["sm"], 0))
    return row


def badge(parent: tk.Misc, text: str, palette: Palette,
          tone: str = "accent") -> tk.Label:
    """A small pill for counts and states."""
    colour = getattr(palette, tone, palette.accent)
    label = tk.Label(
        parent,
        text=text,
        bg=mix(colour, palette.panel, 0.82),
        fg=colour,
        font=UI_FONT_SMALL,
        padx=6,
        pady=1,
    )
    return label


def stat_row(parent: tk.Misc, label: str, value: str, palette: Palette,
             background: str) -> tk.Frame:
    row = tk.Frame(parent, bg=background)
    row.pack(fill="x")
    tk.Label(row, text=label, bg=background, fg=palette.muted,
             font=UI_FONT_SMALL, anchor="w").pack(side="left")
    tk.Label(row, text=value, bg=background, fg=palette.fg,
             font=MONO_FONT_SMALL, anchor="e").pack(side="right")
    return row


class EmptyState(tk.Frame):
    """A centred, quiet placeholder for a pane with nothing to show yet."""

    def __init__(self, parent: tk.Misc, palette: Palette, icon: str,
                 title: str, body: str = "", hint: str = ""):
        super().__init__(parent, bg=palette.panel)
        self.palette = palette
        holder = tk.Frame(self, bg=palette.panel)
        holder.place(relx=0.5, rely=0.45, anchor="center")
        mark = tk.Canvas(holder, width=36, height=36, bg=palette.panel,
                         highlightthickness=0, bd=0)
        mark.pack()
        draw_icon(mark, icon, palette.accent, 36, thickness=1.5)
        tk.Label(holder, text=title, bg=palette.panel, fg=palette.fg,
                 font=(UI_FONT[0], 12, "bold")).pack(pady=(8, 2))
        if body:
            tk.Label(holder, text=body, bg=palette.panel, fg=palette.muted,
                     font=UI_FONT, justify="center",
                     wraplength=420).pack()
        if hint:
            tk.Label(holder, text=hint, bg=palette.panel, fg=palette.text_dim,
                     font=MONO_FONT_SMALL).pack(pady=(10, 0))


# ---------------------------------------------------------------------------
# Fuzzy matching
# ---------------------------------------------------------------------------


def fuzzy_score(query: str, text: str) -> Optional[int]:
    """Score how well ``query`` matches ``text``; ``None`` means no match.

    A contiguous substring wins; otherwise the characters must appear in
    order. Word starts and consecutive runs add weight so that "gp" finds
    "Generate Python" ahead of "Grep panel".
    """
    query = query.strip().lower()
    if not query:
        return 0
    haystack = text.lower()
    position = haystack.find(query)
    if position >= 0:
        return 1000 - position * 2 - (len(haystack) - len(query))

    score = 0
    cursor = 0
    previous = -2
    for char in query:
        found = haystack.find(char, cursor)
        if found < 0:
            return None
        score += 6
        if found == previous + 1:
            score += 8
        if found == 0 or haystack[found - 1] in " ._-/(":
            score += 10
        previous = found
        cursor = found + 1
    return score - len(haystack) // 4


# ---------------------------------------------------------------------------
# Command palette
# ---------------------------------------------------------------------------


@dataclass
class PaletteItem:
    """One selectable row in the command palette."""

    label: str
    callback: Callable[[], object]
    detail: str = ""
    shortcut: str = ""
    category: str = ""
    keywords: str = ""
    _search: str = field(default="", repr=False)

    def haystack(self) -> str:
        if not self._search:
            self._search = " ".join(
                part for part in (
                    self.label, self.detail, self.category, self.keywords,
                    self.shortcut,
                ) if part
            )
        return self._search


class CommandPalette(tk.Toplevel):
    """A borderless, keyboard-first command picker."""

    WIDTH = 680
    HEIGHT = 480
    ROW_LIMIT = 60

    def __init__(
        self,
        parent: tk.Misc,
        palette: Palette,
        title: str = "Command Palette",
        placeholder: str = "Type a command...",
        items: Sequence[PaletteItem] = (),
        on_accept: Optional[Callable[[PaletteItem], None]] = None,
    ):
        super().__init__(parent)
        self.palette = palette
        self._items: List[PaletteItem] = list(items)
        self._filtered: List[PaletteItem] = []
        self._rows: List[tk.Frame] = []
        self._selected = 0
        self._on_accept = on_accept
        self._closing = False
        self._focused = False

        self.title(title)
        self.configure(bg=palette.bg)
        self.overrideredirect(True)
        self.transient(parent)
        self.resizable(False, False)
        self.geometry(f"{self.WIDTH}x{self.HEIGHT}")
        self.attributes("-topmost", True)

        shell = tk.Frame(self, bg=palette.border)
        shell.pack(fill="both", expand=True)
        body = tk.Frame(shell, bg=palette.panel)
        body.pack(fill="both", expand=True, padx=1, pady=1)

        search = tk.Frame(body, bg=palette.panel)
        search.pack(fill="x", padx=SPACE["md"], pady=(SPACE["md"], SPACE["sm"]))
        search_icon = tk.Canvas(search, width=17, height=17,
                                bg=palette.panel, highlightthickness=0, bd=0)
        search_icon.pack(side="left", padx=(0, 8))
        draw_icon(search_icon, "search", palette.muted, 17)
        self.entry = tk.Entry(
            search, bg=palette.panel, fg=palette.fg,
            insertbackground=palette.accent, font=(UI_FONT[0], 13),
            relief="flat", highlightthickness=0,
        )
        self.entry.pack(side="left", fill="x", expand=True, ipady=4)
        self._placeholder = placeholder
        self._placeholder_active = False
        self._last_query = ""
        self.placeholder_label: Optional[tk.Label] = None
        if placeholder:
            self.placeholder_label = tk.Label(
                search, text=placeholder, bg=palette.panel,
                fg=palette.muted, font=(UI_FONT[0], 13),
            )
            self.placeholder_label.bind(
                "<Button-1>", lambda _e: self.entry.focus_set()
            )
            self._sync_placeholder()

        tk.Frame(body, bg=palette.border_soft, height=1).pack(
            fill="x", padx=SPACE["md"]
        )

        footer = tk.Frame(body, bg=palette.panel_alt)
        footer.pack(side="bottom", fill="x")
        tk.Label(
            footer, text="Up/Down  navigate     Enter  run     Esc  close",
            bg=palette.panel_alt, fg=palette.muted, font=UI_FONT_SMALL,
            padx=SPACE["md"], pady=5, anchor="w",
        ).pack(side="left")
        self.count_label = tk.Label(
            footer, text="", bg=palette.panel_alt, fg=palette.text_dim,
            font=UI_FONT_SMALL, padx=SPACE["md"], pady=5, anchor="e",
        )
        self.count_label.pack(side="right")

        self.list_holder = tk.Frame(body, bg=palette.panel)
        self.list_holder.pack(fill="both", expand=True, padx=6, pady=6)
        self.canvas = tk.Canvas(
            self.list_holder, bg=palette.panel, highlightthickness=0, bd=0,
        )
        self.scrollbar = ttk.Scrollbar(
            self.list_holder, orient="vertical", command=self.canvas.yview,
            style="Vertical.TScrollbar",
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.rows_frame = tk.Frame(self.canvas, bg=palette.panel)
        self._canvas_window = self.canvas.create_window(
            (0, 0), window=self.rows_frame, anchor="nw",
        )
        self.rows_frame.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(
                scrollregion=self.canvas.bbox("all")
            ),
        )
        self.canvas.bind(
            "<Configure>",
            lambda event: self.canvas.itemconfigure(
                self._canvas_window, width=event.width
            ),
        )
        for widget in (self.canvas, self.rows_frame):
            widget.bind("<MouseWheel>", self._on_wheel)
            widget.bind("<Button-4>", lambda _e: self._scroll(-1))
            widget.bind("<Button-5>", lambda _e: self._scroll(1))

        self.entry.bind("<KeyRelease>", self._on_key)
        self.entry.bind("<Down>", lambda _e: self._move(1))
        self.entry.bind("<Up>", lambda _e: self._move(-1))
        self.entry.bind("<Control-n>", lambda _e: self._move(1))
        self.entry.bind("<Control-p>", lambda _e: self._move(-1))
        self.entry.bind("<Return>", lambda _e: self.accept())
        self.entry.bind("<Escape>", lambda _e: self.close())
        self.bind("<Escape>", lambda _e: self.close())
        self.bind("<FocusOut>", self._maybe_close)

        self._filter("")
        self._place(parent)
        self.after(10, self._grab)

    # -- lifecycle -----------------------------------------------------

    def _grab(self) -> None:
        try:
            self.grab_set()
            self.focus_force()
            self.entry.focus_set()
            self._focused = True
        except tk.TclError:  # pragma: no cover - window gone
            pass

    def _place(self, parent: tk.Misc) -> None:
        self.update_idletasks()
        try:
            x = parent.winfo_rootx() + (parent.winfo_width() - self.WIDTH) // 2
            y = parent.winfo_rooty() + max(80, parent.winfo_height() // 6)
        except tk.TclError:  # pragma: no cover - headless
            x, y = 100, 100
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def close(self) -> None:
        if self._closing:
            return
        self._closing = True
        try:
            self.grab_release()
        except tk.TclError:  # pragma: no cover - no grab
            pass
        self.destroy()

    def _maybe_close(self, _event: object = None) -> None:
        # A FocusOut can arrive while the window is still being mapped (or on
        # a headless CI desktop that never grants focus). Only treat it as a
        # dismissal after the palette has actually taken focus.
        if not self._closing and self._focused:
            self.close()

    # -- filtering -----------------------------------------------------

    def _sync_placeholder(self) -> None:
        """Show the hint only while the entry is empty."""
        label = getattr(self, "placeholder_label", None)
        if label is None:
            return
        if self.entry.get():
            label.place_forget()
            self._placeholder_active = False
        else:
            label.place(in_=self.entry, x=2, rely=0.5, anchor="w")
            self._placeholder_active = True

    def _clear_placeholder(self) -> None:
        """Compatibility helper: remove any entry text and refresh the hint."""
        self.entry.delete(0, "end")
        self._sync_placeholder()

    def _on_key(self, event: object) -> None:
        query = self.entry.get()
        self._sync_placeholder()
        # Arrow keys and other navigation release events must not reset the
        # highlighted row; only a changed query re-filters.
        if query != self._last_query:
            self._filter(query)

    def _filter(self, query: str) -> None:
        self._last_query = query
        self._sync_placeholder()
        scored = []
        for item in self._items:
            score = fuzzy_score(query, item.haystack())
            if score is not None:
                scored.append((score, item))
        scored.sort(key=lambda pair: (-pair[0], pair[1].label.lower()))
        self._filtered = [item for _score, item in scored[: self.ROW_LIMIT]]
        self._selected = 0
        self._render(query)

    def _render(self, query: str) -> None:
        for child in self.rows_frame.winfo_children():
            child.destroy()
        self._rows.clear()
        self._row_parts: dict[int, tuple] = {}
        self.canvas.yview_moveto(0)
        self.count_label.configure(
            text=f"{len(self._filtered)} result"
                 f"{'' if len(self._filtered) == 1 else 's'}"
        )
        if not self._filtered:
            self._render_empty(query)
            return
        for index, item in enumerate(self._filtered):
            row = self._render_row(index, item)
            row.pack(fill="x", pady=1, padx=1)
            self._rows.append(row)
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._paint_selection()

    def _render_empty(self, query: str) -> None:
        holder = tk.Frame(self.rows_frame, bg=self.palette.panel)
        holder.pack(fill="both", expand=True, pady=24)
        tk.Label(
            holder, text="No matching commands",
            bg=self.palette.panel, fg=self.palette.muted, font=UI_FONT,
        ).place(relx=0.5, rely=0.4, anchor="center")
        if query:
            tk.Label(
                holder, text=f"Nothing matches “{query}”",
                bg=self.palette.panel, fg=self.palette.text_dim,
                font=UI_FONT_SMALL,
            ).place(relx=0.5, rely=0.55, anchor="center")

    def _render_row(self, index: int, item: PaletteItem) -> tk.Frame:
        row = tk.Frame(self.rows_frame, bg=self.palette.panel, cursor="hand2")
        accent = tk.Frame(row, bg=self.palette.panel, width=3)
        accent.pack(side="left", fill="y")

        text = tk.Frame(row, bg=self.palette.panel)
        text.pack(side="left", fill="x", expand=True, padx=(10, 6), pady=4)
        title = tk.Label(text, text=item.label, bg=self.palette.panel,
                         fg=self.palette.fg, font=UI_FONT_BOLD, anchor="w")
        title.pack(fill="x")
        if item.detail:
            tk.Label(text, text=item.detail, bg=self.palette.panel,
                     fg=self.palette.muted, font=UI_FONT_SMALL,
                     anchor="w").pack(fill="x")

        meta = tk.Frame(row, bg=self.palette.panel)
        meta.pack(side="right", padx=(0, 10))
        if item.category:
            tk.Label(meta, text=item.category, bg=self.palette.panel,
                     fg=self.palette.text_dim, font=UI_FONT_SMALL).pack(
                side="left", padx=(0, 10)
            )
        if item.shortcut:
            tk.Label(
                meta, text=item.shortcut, bg=self.palette.panel_alt,
                fg=self.palette.muted, font=MONO_FONT_SMALL, padx=5, pady=1,
            ).pack(side="left")

        for widget in (row, text, title, meta, accent):
            widget.bind("<Button-1>", lambda _e, i=index: self._click(i))
            widget.bind("<Enter>", lambda _e, i=index: self._hover(i))
        self._row_parts = getattr(self, "_row_parts", {})
        self._row_parts[index] = (row, accent, text, title, meta)
        return row

    def _parts(self, index: int):
        return getattr(self, "_row_parts", {}).get(index)

    def _paint_selection(self) -> None:
        for index, parts in getattr(self, "_row_parts", {}).items():
            if index >= len(self._rows):
                continue
            row, accent, text, title, meta = parts
            selected = index == self._selected
            background = self.palette.accent_soft if selected else self.palette.panel
            for widget in (row, text, title, meta):
                try:
                    widget.configure(bg=background)
                except tk.TclError:  # pragma: no cover - torn down
                    pass
            accent.configure(bg=self.palette.accent if selected
                             else self.palette.panel)
            if selected:
                row.pack_configure(fill="x")
        if self._rows and self._selected < len(self._rows):
            self._rows[self._selected].update_idletasks()

    def _hover(self, index: int) -> None:
        if index == self._selected:
            return
        self._selected = index
        self._paint_selection()

    def _click(self, index: int) -> None:
        self._selected = index
        self.accept()

    def _move(self, step: int) -> str:
        if not self._filtered:
            return "break"
        self._selected = (self._selected + step) % len(self._filtered)
        self._paint_selection()
        self._scroll_into_view()
        return "break"

    def _scroll_into_view(self) -> None:
        if not self._rows:
            return
        self.rows_frame.update_idletasks()
        row = self._rows[self._selected]
        top = row.winfo_y()
        height = max(1, self.rows_frame.winfo_height())
        visible = self.canvas.winfo_height()
        if visible <= 1:
            return
        view_top = self.canvas.canvasy(0)
        view_bottom = view_top + visible
        if top < view_top:
            self.canvas.yview_moveto(top / height)
        elif top + row.winfo_height() > view_bottom:
            self.canvas.yview_moveto(
                (top + row.winfo_height() - visible) / height
            )

    def _scroll(self, step: int) -> str:
        self.canvas.yview_scroll(step, "units")
        return "break"

    def _on_wheel(self, event: object) -> str:
        delta = -1 if getattr(event, "delta", 0) > 0 else 1
        return self._scroll(delta)

    def accept(self) -> str:
        if not self._filtered:
            return "break"
        item = self._filtered[self._selected]
        self.close()
        if self._on_accept is not None:
            self._on_accept(item)
        else:
            item.callback()
        return "break"


# ---------------------------------------------------------------------------
# Prompt dialog
# ---------------------------------------------------------------------------


def prompt(
    parent: tk.Misc,
    palette: Palette,
    title: str,
    label: str,
    *,
    initial: str = "",
) -> Optional[str]:
    """A small modal text prompt. Returns ``None`` when cancelled."""
    window = tk.Toplevel(parent)
    window.title(title)
    window.configure(bg=palette.bg)
    window.transient(parent)
    window.resizable(False, False)
    window.geometry("420x170")

    shell = tk.Frame(window, bg=palette.border)
    shell.pack(fill="both", expand=True, padx=10, pady=10)
    body = tk.Frame(shell, bg=palette.panel)
    body.pack(fill="both", expand=True, padx=1, pady=1)

    tk.Label(body, text=label, bg=palette.panel, fg=palette.fg,
             font=UI_FONT_BOLD, anchor="w").pack(
        fill="x", padx=SPACE["lg"], pady=(SPACE["lg"], SPACE["sm"])
    )
    entry = tk.Entry(
        body, bg=palette.bg, fg=palette.fg, insertbackground=palette.accent,
        font=UI_FONT, relief="flat", highlightthickness=1,
        highlightbackground=palette.border, highlightcolor=palette.accent,
    )
    entry.insert(0, initial)
    entry.pack(fill="x", padx=SPACE["lg"], ipady=5)
    entry.select_range(0, "end")

    result: dict[str, Optional[str]] = {"value": None}

    def accept(_event: object = None) -> None:
        result["value"] = entry.get()
        window.destroy()

    def cancel(_event: object = None) -> None:
        window.destroy()

    actions = tk.Frame(body, bg=palette.panel)
    actions.pack(fill="x", padx=SPACE["lg"], pady=SPACE["md"])
    button(actions, "Cancel", cancel, palette, variant="ghost").pack(
        side="right"
    )
    button(actions, "OK", accept, palette, variant="primary").pack(
        side="right", padx=(0, SPACE["sm"])
    )

    entry.bind("<Return>", accept)
    window.bind("<Escape>", cancel)
    window.grab_set()
    entry.focus_set()
    window.wait_window()
    return result["value"]


# ---------------------------------------------------------------------------
# Vector icons
# ---------------------------------------------------------------------------

ICON_NAMES = (
    "plus", "folder", "save", "check", "diamond", "play", "download",
    "star", "search", "close", "up", "down", "refresh", "theme",
    "terminal", "file", "gear", "bolt", "dot",
)


def draw_icon(canvas: tk.Canvas, name: str, colour: str,
              size: int = 16, thickness: float = 1.7) -> None:
    """Draw a simple, crisp icon onto ``canvas``.

    Icons are vector lines and polygons rather than font glyphs, so they
    render identically on every machine — including Tk builds that only
    expose the core X fonts.
    """
    canvas.delete("all")
    mid = size / 2
    width = thickness
    cap = dict(capstyle="round", joinstyle="round")

    if name == "plus":
        canvas.create_line(4, mid, size - 4, mid, fill=colour, width=width, **cap)
        canvas.create_line(mid, 4, mid, size - 4, fill=colour, width=width, **cap)
    elif name == "folder":
        canvas.create_polygon(
            2, 5, 6, 5, 8, 3.2, 14, 3.2, 14, 13, 2, 13,
            fill="", outline=colour, width=width, joinstyle="round",
        )
    elif name == "save":
        canvas.create_rectangle(2.5, 3, 13.5, 13.5, outline=colour,
                                width=width)
        canvas.create_rectangle(5, 3, 11, 7, outline=colour, width=width)
        canvas.create_rectangle(5, 9.5, 11, 13.5, outline=colour, width=width)
    elif name == "check":
        canvas.create_line(3, 8.2, 6.4, 11.6, 13, 4.5, fill=colour,
                           width=width + 0.4, **cap)
    elif name == "diamond":
        canvas.create_polygon(8, 2, 14, 8, 8, 14, 2, 8, fill="",
                              outline=colour, width=width)
    elif name == "play":
        canvas.create_polygon(5, 3, 13.2, 8, 5, 13, fill=colour,
                              outline=colour, joinstyle="round")
    elif name == "download":
        canvas.create_line(mid, 3, mid, 10, fill=colour, width=width, **cap)
        canvas.create_line(5, 7.4, mid, 11, 11, 7.4, fill=colour,
                           width=width, **cap)
        canvas.create_line(3, 14, 13, 14, fill=colour, width=width, **cap)
    elif name == "star":
        canvas.create_polygon(
            8, 2, 9.7, 6.3, 14, 8, 9.7, 9.7, 8, 14, 6.3, 9.7, 2, 8, 6.3, 6.3,
            fill="", outline=colour, width=width,
        )
    elif name == "search":
        canvas.create_oval(2.5, 2.5, 11, 11, outline=colour, width=width)
        canvas.create_line(10.4, 10.4, 14, 14, fill=colour,
                           width=width + 0.5, **cap)
    elif name == "close":
        canvas.create_line(4, 4, 12, 12, fill=colour, width=width, **cap)
        canvas.create_line(12, 4, 4, 12, fill=colour, width=width, **cap)
    elif name == "up":
        canvas.create_line(4, 10, 8, 6, 12, 10, fill=colour, width=width, **cap)
    elif name == "down":
        canvas.create_line(4, 6, 8, 10, 12, 6, fill=colour, width=width, **cap)
    elif name == "refresh":
        canvas.create_arc(2.5, 2.5, 13.5, 13.5, start=35, extent=285,
                          style="arc", outline=colour, width=width)
        canvas.create_line(12.6, 2.2, 12.9, 6.4, 8.8, 5.0, fill=colour,
                           width=width, **cap)
    elif name == "theme":
        canvas.create_oval(2.5, 2.5, 13.5, 13.5, outline=colour, width=width)
        canvas.create_arc(2.5, 2.5, 13.5, 13.5, start=90, extent=180,
                          style="chord", fill=colour, outline="")
    elif name == "terminal":
        canvas.create_rectangle(2, 3, 14, 13, outline=colour, width=width)
        canvas.create_line(4.5, 6, 7, 8, 4.5, 10, fill=colour, width=width,
                           **cap)
        canvas.create_line(8.5, 10, 11.5, 10, fill=colour, width=width, **cap)
    elif name == "file":
        canvas.create_polygon(
            3, 2.5, 10, 2.5, 13, 5.5, 13, 13.5, 3, 13.5,
            fill="", outline=colour, width=width, joinstyle="round",
        )
        canvas.create_line(10, 2.5, 10, 5.5, 13, 5.5, fill=colour,
                           width=width)
    elif name == "gear":
        canvas.create_oval(5, 5, 11, 11, outline=colour, width=width)
        for x1, y1, x2, y2 in (
            (8, 1.5, 8, 4), (8, 12, 8, 14.5), (1.5, 8, 4, 8),
            (12, 8, 14.5, 8), (3.4, 3.4, 5.2, 5.2),
            (10.8, 10.8, 12.6, 12.6), (12.6, 3.4, 10.8, 5.2),
            (5.2, 10.8, 3.4, 12.6),
        ):
            canvas.create_line(x1, y1, x2, y2, fill=colour, width=width,
                               **cap)
    elif name == "bolt":
        canvas.create_polygon(8.6, 1.8, 3.6, 9.2, 7.4, 9.2, 6.8, 14.2,
                              12.4, 6.6, 8.4, 6.6, fill=colour, outline="")
    elif name == "dot":
        canvas.create_oval(4, 4, 12, 12, fill=colour, outline="")

    if size != 16:
        factor = size / 16.0
        canvas.scale("all", 0, 0, factor, factor)


class IconButton(tk.Frame):
    """A flat button with a vector icon and a label."""

    def __init__(self, parent: tk.Misc, text: str, icon: str,
                 command: Callable[[], object], palette: Palette,
                 *, variant: str = "ghost",
                 tooltip: Optional[str] = None,
                 font: tuple = UI_FONT_BOLD,
                 icon_size: int = 15):
        parent_bg = _widget_bg(parent)
        colours = {
            "primary": (palette.accent, palette.on_accent,
                        palette.accent_hover, palette.on_accent),
            "secondary": (palette.panel_alt, palette.fg,
                          palette.surface_high, palette.fg),
            "ghost": (parent_bg, palette.muted, palette.panel_alt, palette.fg),
            "danger": (parent_bg, palette.red,
                       mix(palette.red, palette.panel, 0.82), palette.fg),
        }
        background, foreground, hover_bg, hover_fg = colours.get(
            variant, colours["ghost"]
        )
        super().__init__(parent, bg=background, cursor="hand2")
        self._command = command
        self._colours = (background, foreground, hover_bg, hover_fg)
        self._icon = icon
        self._icon_size = icon_size

        self.canvas = tk.Canvas(
            self, width=icon_size, height=icon_size, bg=background,
            highlightthickness=0, bd=0,
        )
        self.canvas.pack(side="left", padx=(9, 6), pady=7)
        self.label = tk.Label(
            self, text=text, bg=background, fg=foreground, font=font,
        )
        self.label.pack(side="left", padx=(0, 11), pady=7)
        self._paint(foreground, background)

        for widget in (self, self.canvas, self.label):
            widget.bind("<Button-1>", self._invoke)
            widget.bind("<Enter>", self._hover)
            widget.bind("<Leave>", self._unhover)
        if tooltip:
            Tooltip(self, tooltip, palette)

    def _paint(self, icon_colour: str, background: str) -> None:
        self.configure(bg=background)
        self.canvas.configure(bg=background)
        self.label.configure(bg=background)
        draw_icon(self.canvas, self._icon, icon_colour, self._icon_size)

    def _invoke(self, _event: object = None) -> None:
        self._command()

    def _hover(self, _event: object = None) -> None:
        _background, _foreground, hover_bg, hover_fg = self._colours
        self.label.configure(bg=hover_bg, fg=hover_fg)
        self._paint(hover_fg, hover_bg)

    def _unhover(self, _event: object = None) -> None:
        background, foreground, _hover_bg, _hover_fg = self._colours
        self.label.configure(bg=background, fg=foreground)
        self._paint(foreground, background)


def icon_button(parent: tk.Misc, text: str, icon: str,
                command: Callable[[], object], palette: Palette,
                **kwargs: object) -> IconButton:
    """Convenience constructor for :class:`IconButton`."""
    return IconButton(parent, text, icon, command, palette, **kwargs)


def status_dot(parent: tk.Misc, colour: str, background: str,
               size: int = 10) -> tk.Canvas:
    """A small filled dot used by the pipeline and status bar."""
    canvas = tk.Canvas(parent, width=size, height=size, bg=background,
                       highlightthickness=0, bd=0)
    canvas.create_oval(2, 2, size - 1, size - 1, fill=colour, outline="")
    return canvas

class TabView(tk.Frame):
    """A flat, fully themed tab bar with a matching content area.

    ttk's notebook themes clip the selected tab on some builds; this widget
    paints its own tabs so every palette looks identical. It keeps the small
    subset of the ``ttk.Notebook`` API the Studio relies on (``add``,
    ``tab``, ``select``, ``index``, and the ``<<NotebookTabChanged>>``
    virtual event).
    """

    def __init__(self, parent: tk.Misc, palette: Palette, *,
                 surface: str, active_surface: str,
                 compact: bool = False):
        super().__init__(parent, bg=surface)
        self.palette = palette
        self.surface = surface
        self.active_surface = active_surface
        self._font = UI_FONT_SMALL if compact else UI_FONT_BOLD
        self._padx = 11 if compact else 15
        self._pady = 6 if compact else 8
        self._tabs: List[list] = []
        self._active = -1

        self.strip = tk.Frame(self, bg=surface)
        self.strip.pack(fill="x")
        self.baseline = tk.Frame(self.strip, bg=palette.border, height=1)
        self.baseline.pack(side="bottom", fill="x")
        self.content = tk.Frame(self, bg=surface)
        self.content.pack(fill="both", expand=True)

    # -- tabs ----------------------------------------------------------

    def add(self, child: tk.Widget, text: str = "") -> None:
        holder = tk.Frame(self.strip, bg=self.surface, cursor="hand2")
        holder.pack(side="left", padx=(0, 2), pady=(2, 0))
        label = tk.Label(
            holder, text=text, bg=self.surface, fg=self.palette.muted,
            font=self._font, padx=self._padx, pady=self._pady,
        )
        label.pack()
        indicator = tk.Frame(holder, bg=self.surface, height=2)
        indicator.pack(fill="x")
        index = len(self._tabs)
        self._tabs.append([child, label, indicator, holder])
        for widget in (holder, label, indicator):
            widget.bind("<Button-1>", lambda _e, i=index: self.select(i))
            widget.bind("<Enter>",
                        lambda _e, i=index: self._hover(i, True))
            widget.bind("<Leave>",
                        lambda _e, i=index: self._hover(i, False))
        if self._active < 0:
            self.select(index)

    def index(self, target: object) -> int:
        if target == "end":
            return len(self._tabs)
        if target == "current":
            return self._active
        if isinstance(target, int):
            return target if 0 <= target < len(self._tabs) else -1
        for position, entry in enumerate(self._tabs):
            if entry[0] is target or str(entry[0]) == str(target):
                return position
        return -1

    def select(self, target: object = None) -> Optional[tk.Widget]:
        if target is None:
            if self._active < 0:
                return None
            return self._tabs[self._active][0]
        index = self.index(target)
        if index < 0:
            return None
        if self._active >= 0 and self._active != index:
            self._tabs[self._active][0].pack_forget()
        self._active = index
        self._tabs[index][0].pack(fill="both", expand=True)
        self._paint()
        self.event_generate("<<NotebookTabChanged>>")
        return self._tabs[index][0]

    def tab(self, target: object, option: Optional[str] = None, **kwargs):
        index = self.index(target)
        if index < 0:
            return None
        label = self._tabs[index][1]
        if "text" in kwargs:
            label.configure(text=kwargs["text"])
        if option == "text":
            return label.cget("text")
        if option is None and "text" in kwargs:
            return kwargs["text"]
        return None

    def _hover(self, index: int, entering: bool) -> None:
        if index == self._active:
            return
        entry = self._tabs[index]
        background = mix(self.surface, self.palette.fg, 0.06) if entering \
            else self.surface
        entry[3].configure(bg=background)
        entry[1].configure(bg=background,
                           fg=self.palette.fg if entering
                           else self.palette.muted)
        entry[2].configure(bg=background)

    def _paint(self) -> None:
        for position, (child, label, indicator, holder) in enumerate(self._tabs):
            selected = position == self._active
            background = self.active_surface if selected else self.surface
            holder.configure(bg=background)
            label.configure(
                bg=background,
                fg=self.palette.fg if selected else self.palette.muted,
            )
            indicator.configure(
                bg=self.palette.accent if selected else background
            )
