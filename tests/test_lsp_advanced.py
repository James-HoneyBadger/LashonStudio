"""Unit tests for the refactoring and formatting helpers."""

from types import SimpleNamespace

from lashon.tooling.lsp.lsp_advanced import (
    CodeFormatter,
    RefactoringEngine,
)


def test_formatter_preserves_strings_and_comments():
    source = (
        'print "a+b" ;\n'
        "// keep x+y\n"
        "if x {\n"
        'print "a-b" ;\n'
        "}\n"
        "x=1+2;\n"
    )
    formatted = CodeFormatter().format(source)

    assert '"a+b"' in formatted
    assert '"a-b"' in formatted
    assert "// keep x+y" in formatted
    assert '    print "a-b" ;' in formatted
    assert "x = 1 + 2;" in formatted


def test_formatter_ignores_operators_in_triple_quoted_text():
    source = 'x = """a+b"""\n'
    assert CodeFormatter().format(source) == 'x = """a+b"""\n'


def test_formatter_preserves_multiline_triple_quoted_blocks():
    source = 'x = """a\n  +b\n"""\n'
    assert CodeFormatter().format(source) == source


def test_rename_skips_multiline_triple_quoted_blocks():
    engine = RefactoringEngine()
    source = 'x = 1\nmsg = """\nx inside text\n"""\nprint x ;\n'
    engine.build_symbol_table(source)
    assert [position[0] for position in engine.symbol_table["x"]] == [0, 4]


def test_rename_skips_default_keywords():
    engine = RefactoringEngine()
    engine.build_symbol_table("print x ;\n")
    assert "print" not in engine.symbol_table
    assert "x" in engine.symbol_table


def test_rename_skips_comments_strings_and_keywords():
    config = SimpleNamespace(
        keyword_mappings={
            "if": SimpleNamespace(original="if", custom="si"),
        }
    )
    engine = RefactoringEngine(config)
    source = (
        "if x {\n"
        "    // keep x in this comment\n"
        '    print "x" ;\n'
        "    x = 1 ;\n"
        "}\n"
    )
    engine.build_symbol_table(source)

    assert "if" not in engine.symbol_table
    assert [position[0] for position in engine.symbol_table["x"]] == [0, 3]

    edits = engine.rename("x", "y", source)
    assert {edit.line for edit in edits} == {0, 3}
    assert all("comment" not in edit.new_text for edit in edits)


def test_inline_variable_leaves_strings_and_comments_alone():
    engine = RefactoringEngine()
    source = 'x = 5\nprint "x" ;\n// x\nprint x ;\n'
    edits = engine.inline_variable(source, "x", 0)

    assert len(edits) == 1
    assert edits[0].line == 3
    assert edits[0].new_text == "print (5) ;"


def test_extract_function_removes_continuation_lines():
    engine = RefactoringEngine()
    source = "a\nb\nc\nd"
    edits = engine.extract_function(source, "f", [], 0, 2)

    assert edits[0].line == 0 and edits[0].new_text.startswith("function f")
    call = [edit for edit in edits if edit.line == 0 and edit.end_col > 0][0]
    assert call.new_text == "f()"
    assert {(edit.line, edit.end_col) for edit in edits[2:]} == {(1, 1), (2, 1)}
