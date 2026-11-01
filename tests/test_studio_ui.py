"""Behavioural tests for the redesigned Studio workbench.

These cover the additions that make the UI feel like a finished tool:
live theming, recent projects, find/replace, zoom, export, the welcome
screen, and the custom menu/tab chrome. They skip when no display is
available, exactly like ``test_studio_gui.py``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

tk = pytest.importorskip("tkinter")

from lashon import __version__  # noqa: E402
from lashon.ide import settings, theme  # noqa: E402
from lashon.ide.app import LashonIDE  # noqa: E402
from lashon.ide.widgets import fuzzy_score  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parent.parent / "projects" / "aurora"
LOGO_ROOT = Path(__file__).resolve().parent.parent / "projects" / "logo"


def _display_available() -> bool:
    try:
        root = tk.Tk()
    except tk.TclError:
        return False
    root.destroy()
    return True


pytestmark = pytest.mark.skipif(
    not _display_available(), reason="Tk display not available"
)


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("LASHON_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv("LASHON_THEME", raising=False)
    application = LashonIDE(str(PROJECT_ROOT))
    application.update()
    yield application
    application.destroy()


def _toplevels(application):
    return [child for child in application.winfo_children()
            if child.winfo_class() == "Toplevel"]


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------


def test_fuzzy_score_prefers_contiguous_matches():
    assert fuzzy_score("run", "Run program") > fuzzy_score("run", "Return unknown")
    assert fuzzy_score("", "anything") == 0
    assert fuzzy_score("zzz", "Run program") is None
    assert fuzzy_score("gb", "Generate all backends") is not None


def test_recent_projects_are_deduped_and_pruned(tmp_path, monkeypatch):
    monkeypatch.setenv("LASHON_CONFIG_DIR", str(tmp_path / "cfg"))
    one = tmp_path / "one"
    two = tmp_path / "two"
    one.mkdir()
    two.mkdir()

    settings.add_recent(one)
    settings.add_recent(two)
    settings.add_recent(one)
    assert settings.recent_projects() == [str(one.resolve()),
                                          str(two.resolve())]

    two.rmdir()
    assert settings.recent_projects() == [str(one.resolve())]

    settings.clear_recents()
    assert settings.recent_projects() == []


# ---------------------------------------------------------------------------
# Chrome
# ---------------------------------------------------------------------------


def test_menubar_is_an_in_window_menubar(app):
    assert app.cget("menu") == ""
    assert app._menubar is not None
    labels = [child.cget("text") for child in app._menubar.winfo_children()
              if child.winfo_class() == "Label"
              and child.cget("text") != f"v{__version__}"]
    assert labels == ["File", "Edit", "Run", "View", "Samples", "Help"]


def test_clicking_a_menu_title_posts_its_menu(app, monkeypatch):
    labels = {child.cget("text"): child
              for child in app._menubar.winfo_children()
              if child.winfo_class() == "Label"}
    file_menu = app._menu_specs[0][1]
    calls = []
    monkeypatch.setattr(file_menu, "tk_popup",
                        lambda x, y: calls.append((x, y)))
    labels["File"].event_generate("<Button-1>", x=5, y=5)
    app.update()
    assert calls


def test_theme_button_posts_the_palette_menu(app, monkeypatch):
    menus = [child for child in app.theme_button.winfo_children()
             if child.winfo_class() == "Menu"]
    assert menus
    calls = []
    monkeypatch.setattr(menus[0], "tk_popup",
                        lambda x, y: calls.append((x, y)))
    app.theme_button.event_generate("<Button-1>", x=5, y=5)
    app.update()
    assert calls


def test_tabs_are_custom_and_keep_notebook_api(app):
    assert [app.editor_tabs.tab(i, "text") for i in range(3)] == [
        "hello.aur", "grammar.peg", "language.yaml",
    ]
    assert app.editor_tabs.index("end") == 3
    selected = app.editor_tabs.select()
    assert app.editor_tabs.tab(selected, "text") == "hello.aur"
    assert app.output_tabs.tab(app.output_tabs.select(), "text") == "Console"


def test_pipeline_uses_vector_status_dots(app):
    for stage, dot in app.pipeline_dots.items():
        assert dot.find_all(), f"{stage} should draw a status dot"


# ---------------------------------------------------------------------------
# Navigation and output
# ---------------------------------------------------------------------------


def test_parse_selects_the_ast_tab(app):
    app._parse_source()
    app.update()
    assert app.output_tabs.tab(app.output_tabs.select(), "text") == "AST"


def test_generate_selects_the_python_tab(app):
    app._generate_all()
    app.update()
    assert app.output_tabs.tab(app.output_tabs.select(), "text") == "Python"


def test_output_meta_tracks_the_console(app):
    app._log("hello there")
    app.update()
    assert app._current_output_name() == "Console"
    assert "entries" in app.output_meta.cget("text")


def test_problem_pluralisation_and_badge(app):
    app.source_editor.set_text("x = ;\n")
    app._parse_source()
    app.update()
    assert app.problems_badge.cget("text") == "1 problem"
    assert "1 problem" in app.output_meta.cget("text")


# ---------------------------------------------------------------------------
# Find / replace
# ---------------------------------------------------------------------------


def test_find_and_replace_all(app):
    app.source_editor.set_text("print(1)\nprint(2)\n")
    app._show_find(replace=True)
    app.find_entry.insert(0, "print")
    app._update_find()
    assert app.find_count.cget("text") == "2 matches"

    app.replace_entry.insert(0, "say")
    app._replace_all()
    app.update()
    assert app.source_editor.get_text() == "say(1)\nsay(2)\n"
    assert app.find_count.cget("text") == "no matches"


def test_replace_current_replaces_one_match(app):
    app.source_editor.set_text("alpha beta alpha\n")
    app._show_find(replace=True)
    app.find_entry.insert(0, "alpha")
    app._update_find()
    app.replace_entry.insert(0, "gamma")
    app._replace_current()
    app.update()
    assert app.source_editor.get_text().startswith("gamma beta")


# ---------------------------------------------------------------------------
# Editor preferences
# ---------------------------------------------------------------------------


def test_zoom_applies_to_every_editor_and_persists(app):
    app._apply_font_size(18)
    assert [editor.font_size for editor in app._editors()] == [18, 18, 18]
    assert settings.get("editor_font_size") == 18

    app._apply_font_size(99)
    assert [editor.font_size for editor in app._editors()] == [24, 24, 24]


def test_word_wrap_toggle_is_shared_and_persisted(app):
    app._toggle_wrap()
    assert all(editor.word_wrap for editor in app._editors())
    assert settings.get("word_wrap") is True
    app._toggle_wrap()
    assert not any(editor.word_wrap for editor in app._editors())
    assert settings.get("word_wrap") is False


# ---------------------------------------------------------------------------
# Output actions
# ---------------------------------------------------------------------------


def test_copy_output_puts_text_on_the_clipboard(app):
    app._copy_output()
    app.update()
    assert "Lashon Studio" in app.clipboard_get()


def test_export_output_writes_generated_code(app, monkeypatch, tmp_path):
    app._generate_all()
    app.update()
    target = tmp_path / "program.py"
    monkeypatch.setattr(
        "lashon.ide.studio_app.filedialog.asksaveasfilename",
        lambda **_kwargs: str(target),
    )
    app._export_output()
    assert target.exists()
    assert target.read_text(encoding="utf-8").startswith("print(")


def test_clear_output_empties_the_console(app):
    app._clear_output()
    assert app.console.get("1.0", "end-1c") == ""
    assert app._console_entries == []


# ---------------------------------------------------------------------------
# Theme and welcome
# ---------------------------------------------------------------------------


def test_theme_switch_keeps_documents_and_output(app):
    app._run_program()
    app._generate_all()
    app.update()
    source = app.source_editor.get_text()
    python = app.code_views["python"].get("1.0", "end-1c")
    console = app.console.get("1.0", "end-1c")

    app._choose_theme("midnight")
    app.update()

    assert app.source_editor.get_text() == source
    assert app.code_views["python"].get("1.0", "end-1c") == python
    assert app.console.get("1.0", "end-1c").startswith(console)
    assert app.output_tabs.tab(app.output_tabs.select(), "text") == "Python"


def test_close_project_shows_welcome_screen(app):
    app._close_project()
    app.update()
    assert app._welcome_visible
    assert app.welcome.winfo_ismapped()
    assert app.title() == "Lashon Studio"
    assert app.stat_values["rules"].cget("text") == "-"
    assert app.detail_label.cget("text") == "no project"


def test_command_palette_filters_and_ranks(app):
    app._show_palette()
    app.update()
    palette = _toplevels(app)[-1]
    palette._placeholder_active = False
    palette.entry.configure(fg=palette.palette.fg)
    palette.entry.delete(0, "end")
    palette.entry.insert(0, "theme")
    palette._filter("theme")
    app.update()
    assert palette._filtered
    assert palette._filtered[0].label.startswith("Theme:")
    assert len(palette._filtered) < len(palette._items)
    palette.destroy()


def test_status_indicator_follows_severity(app):
    palette = theme.get_palette(settings.get("theme"))
    app._set_status("boom", "error")
    assert app.status_label.cget("fg") == palette.red
    fills = {app.status_dot.itemcget(item, "fill")
             for item in app.status_dot.find_all()}
    assert palette.red in fills

def test_editor_shortcuts_select_and_cycle_tabs(app):
    app._select_editor(1)
    assert app.editor_tabs.tab(app.editor_tabs.select(), "text") == "grammar.peg"
    app._cycle_editor(1)
    assert app.editor_tabs.tab(app.editor_tabs.select(), "text") == "language.yaml"
    app._cycle_editor(1)
    assert app.editor_tabs.tab(app.editor_tabs.select(), "text").endswith("hello.aur")


def test_dirty_tab_marker_clears_after_save(app):
    app.source_editor.text.insert("end", "\nprint \"extra\" ;\n")
    app.update()
    assert app.editor_tabs.tab(0, "text").startswith("* ")

    app.studio.save_project = lambda: None
    app._save_project()
    app.update()
    assert app.editor_tabs.tab(0, "text") == "hello.aur"

def test_enter_preserves_block_indentation(app):
    app.source_editor.set_text("if ready {")
    app.source_editor.text.mark_set("insert", "1.end")
    app.source_editor._on_return()
    assert app.source_editor.get_text() == "if ready {\n    "

def test_switching_projects_clears_previous_output(app):
    app._run_program()
    app._generate_all()
    app.update()
    assert app.code_views["python"].get("1.0", "end-1c")

    app._load_project(LOGO_ROOT)
    app.update()

    assert app._code_cache == {}
    assert app.code_views["python"].get("1.0", "end-1c") == ""
    assert app.ast_tree.get_children() == ()
    assert "Hello, Aurora!" not in app.console.get("1.0", "end-1c")
    assert app._stage_state["Python"] == "idle"
    assert app._current_output_name() == "Console"


def test_palette_arrow_navigation_survives_key_release(app):
    app._show_palette()
    app.update()
    palette = _toplevels(app)[-1]
    palette.entry.insert(0, "theme")
    palette._on_key(None)
    palette._move(1)
    selected = palette._selected

    palette._on_key(None)

    assert palette._selected == selected
    palette.destroy()


def test_palette_first_keystroke_is_kept(app):
    app._show_palette()
    app.update()
    palette = _toplevels(app)[-1]
    assert palette._placeholder_active

    palette.entry.insert(0, "th")
    palette._on_key(None)

    assert palette.entry.get() == "th"
    assert not palette._placeholder_active
    assert palette._filtered[0].label.startswith("Theme:")
    palette.destroy()
