"""Design tokens, palettes, and widget styling for Lashon Studio.

The Studio ships with two families of palettes:

* **Modern** palettes (``studio``, ``midnight``, ``graphite``, ``daylight``)
  use layered neutral surfaces and a single confident accent — the visual
  language of a contemporary code workbench.
* **CRT** palettes (``green``, ``amber``) keep the phosphor look the project
  started with for people who prefer it.

Everything the workbench paints with lives here: colours, type scale, spacing,
ttk styling, and editor syntax colours. Widgets read tokens through
:class:`Palette` properties so a palette swap repaints the whole app.

Select a palette with ``--theme`` or the ``LASHON_THEME`` environment
variable; the choice persists through :mod:`lashon.ide.settings`.
"""

from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk

# ---------------------------------------------------------------------------
# Colour helpers
# ---------------------------------------------------------------------------


def _clamp(value: float) -> int:
    return max(0, min(255, int(round(value))))


def _rgb(value: str) -> tuple[int, int, int]:
    text = value.lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6:
        raise ValueError(f"not a hex colour: {value!r}")
    return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)


def _hex(red: float, green: float, blue: float) -> str:
    return f"#{_clamp(red):02x}{_clamp(green):02x}{_clamp(blue):02x}"


def mix(first: str, second: str, amount: float) -> str:
    """Blend ``first`` toward ``second`` by ``amount`` (0–1)."""
    amount = max(0.0, min(1.0, amount))
    a, b = _rgb(first), _rgb(second)
    return _hex(*(a[i] + (b[i] - a[i]) * amount for i in range(3)))


def luminance(value: str) -> float:
    """Relative luminance (0–1), used to pick readable foregrounds."""
    red, green, blue = (channel / 255 for channel in _rgb(value))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast_text(background: str) -> str:
    """The most readable of near-black and white on ``background``."""
    return "#0a0d12" if luminance(background) > 0.55 else "#ffffff"


# ---------------------------------------------------------------------------
# Palettes
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Palette:
    """Every colour the workbench paints with.

    The first twelve fields are the historical contract used by the editor,
    REPL panel, canvas view, and tests. Everything else is derived so a
    palette stays a single source of truth.
    """

    name: str
    title: str
    bg: str
    panel: str
    panel_alt: str
    border: str
    fg: str
    muted: str
    accent: str
    green: str
    red: str
    yellow: str
    blue: str = "#5cc8ff"
    kind: str = "dark"

    # -- derived tones -------------------------------------------------

    @property
    def is_light(self) -> bool:
        return self.kind == "light"

    @property
    def info(self) -> str:
        return self.blue

    @property
    def on_accent(self) -> str:
        """Text colour that reads on top of the accent."""
        return contrast_text(self.accent)

    @property
    def border_soft(self) -> str:
        return mix(self.border, self.bg, 0.55)

    @property
    def surface_high(self) -> str:
        toward = "#000000" if self.is_light else "#ffffff"
        return mix(self.panel_alt, toward, 0.06)

    @property
    def accent_soft(self) -> str:
        """A low-contrast accent wash for selections and focus rings."""
        return mix(self.accent, self.panel, 0.82 if not self.is_light else 0.88)

    @property
    def accent_hover(self) -> str:
        toward = "#000000" if self.is_light else "#ffffff"
        return mix(self.accent, toward, 0.14)

    @property
    def selection(self) -> str:
        return self.accent_soft

    @property
    def text_dim(self) -> str:
        return mix(self.muted, self.bg, 0.30)

    @property
    def shadow(self) -> str:
        return mix(self.bg, "#000000", 0.35)

    def outline(self) -> tuple[str, ...]:
        return (self.bg, self.panel, self.panel_alt, self.border, self.fg)


STUDIO = Palette(
    name="studio",
    title="Studio",
    bg="#0b0e14",
    panel="#10151d",
    panel_alt="#161c26",
    border="#232b38",
    fg="#e6ebf5",
    muted="#8a96a8",
    accent="#7c9cff",
    green="#3ddc97",
    red="#ff6b81",
    yellow="#f6c177",
    blue="#5cc8ff",
)

MIDNIGHT = Palette(
    name="midnight",
    title="Midnight",
    bg="#070b12",
    panel="#0b1220",
    panel_alt="#111c2e",
    border="#1b2a42",
    fg="#dce8f8",
    muted="#7f93ad",
    accent="#4dd0e1",
    green="#34d399",
    red="#ff7a7a",
    yellow="#ffd166",
    blue="#7dd3fc",
)

GRAPHITE = Palette(
    name="graphite",
    title="Graphite",
    bg="#0f1012",
    panel="#151619",
    panel_alt="#1c1e22",
    border="#2a2d33",
    fg="#e5e7ea",
    muted="#8e949d",
    accent="#d9a066",
    green="#8ccf8c",
    red="#e46b6b",
    yellow="#e3c06a",
    blue="#79b8d1",
)

DAYLIGHT = Palette(
    name="daylight",
    title="Daylight",
    bg="#eef1f6",
    panel="#ffffff",
    panel_alt="#f6f8fb",
    border="#d5dce6",
    fg="#18212e",
    muted="#64748b",
    accent="#3b6cf6",
    green="#0f9d76",
    red="#d64550",
    yellow="#a16207",
    blue="#0b7fc7",
    kind="light",
)

GREEN = Palette(
    name="green",
    title="CRT Green",
    bg="#05080a",
    panel="#0a1210",
    panel_alt="#101c17",
    border="#1d3b2f",
    fg="#b6ffd0",
    muted="#5f9c7c",
    accent="#33ff66",
    green="#33ff66",
    red="#ff6b6b",
    yellow="#ffd166",
    blue="#66e0ff",
)

AMBER = Palette(
    name="amber",
    title="CRT Amber",
    bg="#0a0704",
    panel="#140f08",
    panel_alt="#1d160c",
    border="#3d2f15",
    fg="#ffe0b3",
    muted="#a67c42",
    accent="#ffb000",
    green="#ffcf5c",
    red="#ff6b4a",
    yellow="#ffd166",
    blue="#ffd9a0",
)

PALETTES: dict[str, Palette] = {
    palette.name: palette
    for palette in (STUDIO, MIDNIGHT, GRAPHITE, DAYLIGHT, GREEN, AMBER)
}

DEFAULT = "studio"


#: Pre-redesign names that still appear in saved preferences.
_ALIASES = {"dark": "graphite"}


def get_palette(name: str | None = None) -> Palette:
    """Return a palette by name, defaulting to :data:`DEFAULT`."""
    key = (name or DEFAULT).lower()
    key = _ALIASES.get(key, key)
    return PALETTES.get(key, PALETTES[DEFAULT])


def names() -> list[str]:
    """Palette names, in menu order."""
    return list(PALETTES)


def is_crt(palette: Palette) -> bool:
    """True for the legacy phosphor palettes."""
    return palette.name in ("green", "amber")


# ---------------------------------------------------------------------------
# Type scale and spacing
# ---------------------------------------------------------------------------

UI_FAMILY = "DejaVu Sans"
MONO_FAMILY = "DejaVu Sans Mono"

UI_FONT = (UI_FAMILY, 10)
UI_FONT_SMALL = (UI_FAMILY, 9)
UI_FONT_BOLD = (UI_FAMILY, 10, "bold")
SECTION_FONT = (UI_FAMILY, 9, "bold")
TITLE_FONT = (UI_FAMILY, 16, "bold")
WORDMARK_FONT = (UI_FAMILY, 15, "bold")
MONO_FONT = (MONO_FAMILY, 10)
MONO_FONT_SMALL = (MONO_FAMILY, 9)
MONO_FONT_BOLD = (MONO_FAMILY, 10, "bold")

#: A 4-pixel spacing scale. Widgets compose these instead of hand-picking
#: padding.
SPACE = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24}
PAD = SPACE


def rule(title: str, width: int = 27) -> str:
    """A CRT-style section header, e.g. ``── PROJECT ─────────``."""
    head = f"── {title} "
    return head + "─" * max(0, width - len(head))


def section(title: str) -> str:
    """Section title used by the modern workbench."""
    return title.upper()


# ---------------------------------------------------------------------------
# Editor syntax colours
# ---------------------------------------------------------------------------


def editor_colors(palette: Palette) -> dict[str, str]:
    """Syntax colours for :class:`lashon.ide.editor.CodeEditor`.

    Modern palettes use a restrained scheme: keywords carry the accent,
    strings the success tone, numbers the info tone, and comments recede.
    The CRT palettes keep everything inside the tube's own hue family.
    """
    if is_crt(palette):
        return {
            "background": palette.bg,
            "foreground": palette.fg,
            "keyword": palette.accent,
            "string": palette.yellow,
            "number": palette.fg,
            "comment": palette.muted,
            "operator": palette.muted,
            "function": palette.accent,
            "type": palette.yellow,
            "error": palette.red,
            "cursor": palette.accent,
            "selection": palette.panel_alt,
            "current_line": palette.panel,
            "gutter_bg": palette.panel,
            "gutter_fg": palette.muted,
            "gutter_active": palette.accent,
            "indent_guide": palette.border,
            "match": palette.accent_soft,
        }

    return {
        "background": palette.bg,
        "foreground": palette.fg,
        "keyword": palette.accent,
        "string": palette.green,
        "number": palette.blue,
        "comment": palette.muted,
        "operator": mix(palette.fg, palette.muted, 0.35),
        "function": palette.yellow,
        "type": palette.yellow,
        "error": palette.red,
        "cursor": palette.accent,
        "selection": palette.accent_soft,
        "current_line": mix(palette.panel, palette.fg, 0.04),
        "gutter_bg": palette.panel,
        "gutter_fg": palette.muted,
        "gutter_active": palette.fg,
        "indent_guide": palette.border,
        "match": palette.accent_soft,
    }


# ---------------------------------------------------------------------------
# ttk styling
# ---------------------------------------------------------------------------


def style_ttk(style: ttk.Style, palette: Palette) -> None:
    """Repaint every ttk widget class the workbench uses.

    ``style`` is reused across palette swaps, so a theme change is a
    re-configuration rather than a window restart.
    """
    try:
        style.theme_use("clam")
    except tk.TclError:  # pragma: no cover - theme availability
        pass

    base = dict(
        background=palette.bg,
        foreground=palette.fg,
        fieldbackground=palette.panel,
        bordercolor=palette.border,
        lightcolor=palette.panel_alt,
        darkcolor=palette.bg,
        troughcolor=palette.bg,
        focuscolor=palette.accent,
        font=UI_FONT,
    )
    style.configure(".", **base)

    # -- scrollbars ----------------------------------------------------
    for orient in ("Vertical", "Horizontal"):
        name = f"{orient}.TScrollbar"
        style.configure(
            name,
            gripcount=0,
            background=palette.panel_alt,
            darkcolor=palette.panel_alt,
            lightcolor=palette.panel_alt,
            troughcolor=palette.bg,
            bordercolor=palette.bg,
            arrowcolor=palette.muted,
            arrowsize=10,
            relief="flat",
            width=10,
        )
        style.map(
            name,
            background=[("active", mix(palette.panel_alt, palette.fg, 0.14))],
            arrowcolor=[("active", palette.fg)],
        )

    # -- notebooks -----------------------------------------------------
    style.configure("TNotebook", background=palette.bg, borderwidth=0,
                    tabmargins=(0, 6, 0, 0), padding=(0, 0, 0, 0))
    style.configure(
        "TNotebook.Tab",
        background=palette.bg,
        foreground=palette.muted,
        borderwidth=0,
        padding=(14, 9),
        font=UI_FONT_BOLD,
    )
    style.map(
        "TNotebook.Tab",
        background=[
            ("selected", palette.panel),
            ("active", palette.panel_alt),
        ],
        foreground=[("selected", palette.fg), ("active", palette.fg)],
        shiftrelief=[("selected", 0), ("active", 0)],
        expand=[("selected", (0, 0, 0, 0)), ("active", (0, 0, 0, 0))],
    )
    style.configure("Panel.TNotebook", background=palette.panel,
                    borderwidth=0, tabmargins=(0, 6, 0, 0))
    style.configure(
        "Panel.TNotebook.Tab",
        background=palette.panel,
        foreground=palette.muted,
        borderwidth=0,
        padding=(12, 7),
        font=UI_FONT_BOLD,
    )
    style.map(
        "Panel.TNotebook.Tab",
        background=[
            ("selected", palette.panel_alt),
            ("active", mix(palette.panel, palette.fg, 0.05)),
        ],
        foreground=[("selected", palette.fg), ("active", palette.fg)],
        shiftrelief=[("selected", 0), ("active", 0)],
        expand=[("selected", (0, 0, 0, 0)), ("active", (0, 0, 0, 0))],
    )

    # -- trees ---------------------------------------------------------
    style.configure(
        "Treeview",
        background=palette.panel,
        fieldbackground=palette.panel,
        foreground=palette.fg,
        rowheight=27,
        borderwidth=0,
        relief="flat",
        indent=16,
        font=UI_FONT,
    )
    style.map(
        "Treeview",
        background=[("selected", palette.accent_soft)],
        foreground=[("selected", palette.fg)],
    )
    style.configure(
        "Treeview.Heading",
        background=palette.panel,
        foreground=palette.muted,
        relief="flat",
        borderwidth=0,
        padding=(8, 4),
        font=UI_FONT_BOLD,
    )
    style.map("Treeview.Heading",
              background=[("active", palette.panel_alt)])

    # -- buttons, entries, combos -------------------------------------
    style.configure("TButton", background=palette.panel_alt,
                    foreground=palette.fg, borderwidth=0,
                    focusthickness=0, padding=(12, 6), font=UI_FONT_BOLD)
    style.map(
        "TButton",
        background=[
            ("pressed", palette.accent_soft),
            ("active", palette.surface_high),
        ],
        foreground=[("disabled", palette.muted)],
    )
    style.configure("TEntry", fieldbackground=palette.panel,
                    foreground=palette.fg, insertcolor=palette.accent,
                    bordercolor=palette.border, lightcolor=palette.border,
                    darkcolor=palette.border, padding=6)
    style.map("TEntry", bordercolor=[("focus", palette.accent)])
    style.configure("TCombobox", fieldbackground=palette.panel,
                    background=palette.panel_alt, foreground=palette.fg,
                    arrowcolor=palette.muted, bordercolor=palette.border,
                    padding=5)
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", palette.panel)],
        foreground=[("readonly", palette.fg)],
    )
    style.configure("TPanedwindow", background=palette.bg)
    style.configure("TSeparator", background=palette.border)
    style.configure("TFrame", background=palette.bg)
    style.configure("TLabel", background=palette.bg,
                    foreground=palette.fg, font=UI_FONT)


# ---------------------------------------------------------------------------
# Window icon
# ---------------------------------------------------------------------------

_ICON_MASK = (
    "................",
    "................",
    "..############..",
    "..############..",
    "..##........##..",
    "..##........##..",
    "..##........##..",
    "..##........##..",
    "..##........##..",
    "..##........##..",
    "..##........##..",
    "..##........##..",
    "..##........##..",
    "..############..",
    "..############..",
    "................",
)


def app_icon(master: tk.Misc, palette: Palette) -> tk.PhotoImage:
    """A 32×32 window icon: an accent tile with a caret glyph."""
    scale = 2
    image = tk.PhotoImage(master=master, width=32, height=32)
    glyph = palette.on_accent
    for row_index, row in enumerate(_ICON_MASK):
        for column_index, cell in enumerate(row):
            colour = palette.accent if cell == "#" else palette.bg
            for dy in range(scale):
                for dx in range(scale):
                    image.put(colour, (column_index * scale + dx,
                                       row_index * scale + dy))

    caret = [
        (5, 5), (6, 6), (7, 7), (8, 8), (9, 9),
        (10, 8), (9, 7), (8, 6), (7, 5),
    ]
    for x, y in caret:
        for dy in range(scale):
            for dx in range(scale):
                image.put(glyph, (x * 2 + dx, y * 2 + dy))
    return image
