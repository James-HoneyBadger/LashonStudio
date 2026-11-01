"""Regression tests for the config CLI helpers."""

from pathlib import Path
from types import SimpleNamespace

import yaml

from lashon.tooling.commands.config import cmd_export
from lashon.tooling.commands.config_tools import cmd_config_get, cmd_config_set

PROJECT_ROOT = Path(__file__).resolve().parent.parent / "projects" / "aurora"
CONFIG = PROJECT_ROOT / "language.yaml"


def test_export_markdown_does_not_double_the_extension(tmp_path):
    target = tmp_path / "reference.md"
    args = SimpleNamespace(file=str(CONFIG), format="markdown",
                           output=str(target))
    assert cmd_export(args) == 0
    assert target.exists()
    assert not (tmp_path / "reference.md.md").exists()


def test_export_json_appends_extension_only_when_missing(tmp_path):
    args = SimpleNamespace(file=str(CONFIG), format="json",
                           output=str(tmp_path / "reference"))
    assert cmd_export(args) == 0
    assert (tmp_path / "reference.json").exists()

    args = SimpleNamespace(file=str(CONFIG), format="json",
                           output=str(tmp_path / "again.json"))
    assert cmd_export(args) == 0
    assert (tmp_path / "again.json").exists()
    assert not (tmp_path / "again.json.json").exists()

def test_config_get_can_read_grammar_start(capsys):
    args = SimpleNamespace(file=str(CONFIG), key="grammar.start", json=False)
    assert cmd_config_get(args) == 0
    assert capsys.readouterr().out.strip() == "program"


def test_config_set_preserves_the_grammar_block(tmp_path):
    target = tmp_path / "updated.yaml"
    args = SimpleNamespace(
        file=str(CONFIG), key="metadata.author", value="Tester",
        output=str(target),
    )
    assert cmd_config_set(args) == 0
    data = yaml.safe_load(target.read_text(encoding="utf-8"))
    assert data["metadata"]["author"] == "Tester"
    assert data["grammar"]["start"] == "program"
    assert data["grammar"]["rules"]["program"] == "statement+"
