#!/usr/bin/env python3
"""
LSP Advanced Features: Refactoring, Formatting, and Semantic Highlighting

Extends LSP server with professional IDE features.

Features:
    - Rename refactoring
    - Extract function/variable
    - Code formatting (configurable)
    - Semantic highlighting tokens
    - Inlay hints
    - Code actions (quick fixes)

Usage:
    from lashon.lsp_advanced import RefactoringEngine, CodeFormatter
    
    refactor = RefactoringEngine(config)
    edits = refactor.rename("oldName", "newName", file_path)
    
    formatter = CodeFormatter(config)
    formatted = formatter.format(source_code)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class TokenType(Enum):
    """Semantic token types for highlighting."""

    KEYWORD = "keyword"
    VARIABLE = "variable"
    FUNCTION = "function"
    CLASS = "class"
    INTERFACE = "interface"
    STRUCT = "struct"
    ENUM = "enum"
    TYPE = "type"
    PARAMETER = "parameter"
    PROPERTY = "property"
    FIELD = "field"
    CONSTANT = "constant"
    COMMENT = "comment"
    STRING = "string"
    NUMBER = "number"
    OPERATOR = "operator"
    NAMESPACE = "namespace"


class TokenModifier(Enum):
    """Semantic token modifiers."""

    DECLARATION = "declaration"
    DEFINITION = "definition"
    READONLY = "readonly"
    STATIC = "static"
    ABSTRACT = "abstract"
    DEPRECATED = "deprecated"
    ASYNC = "async"


@dataclass
class TextEdit:
    """Represents a text edit for refactoring."""

    line: int
    start_col: int
    end_col: int
    new_text: str

    def __repr__(self) -> str:
        return f"Edit({self.line}:{self.start_col}-{self.end_col} -> '{self.new_text}')"


@dataclass
class SemanticToken:
    """Represents a semantic token for highlighting."""

    line: int
    start_col: int
    length: int
    token_type: TokenType
    modifiers: List[TokenModifier] = field(default_factory=list)

    def to_lsp_format(self) -> Tuple[int, int, int, int, int]:
        """Convert to LSP semantic tokens format."""
        # (line, start_char, length, tokenType, tokenModifiers)
        token_type_idx = list(TokenType).index(self.token_type)
        modifier_mask = 0
        for modifier in self.modifiers:
            modifier_idx = list(TokenModifier).index(modifier)
            modifier_mask |= 1 << modifier_idx

        return (self.line, self.start_col, self.length, token_type_idx, modifier_mask)


@dataclass
class CodeAction:
    """Represents a code action (quick fix)."""

    title: str
    kind: str  # e.g., "quickfix", "refactor"
    edits: List[TextEdit]
    command: Optional[str] = None
    is_preferred: bool = False

    def __repr__(self) -> str:
        return f"CodeAction('{self.title}', {len(self.edits)} edits)"


_STRING_RE = re.compile(
    r"(\"\"\"[\s\S]*?\"\"\"|'''[\s\S]*?'''"
    r"|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*')"
)
_WORD_RE = re.compile(r"\b([A-Za-z_]\w*)\b")

_DEFAULT_KEYWORDS = {
    "and", "break", "case", "catch", "class", "const", "continue", "def",
    "do", "elif", "else", "end", "export", "false", "finally", "fn", "for",
    "function", "if", "import", "in", "interface", "let", "loop", "match",
    "new", "null", "or", "print", "return", "static", "switch", "then",
    "true", "try", "var", "void", "while", "yield",
}


def _split_comment(line: str) -> tuple[str, str]:
    """Split ``line`` into code and a trailing ``//`` or ``#`` comment.

    Quotes are respected so a ``#`` or ``//`` inside a string does not start a
    comment.
    """
    quote: Optional[str] = None
    index = 0
    while index < len(line):
        char = line[index]
        if quote is not None:
            if char == "\\":
                index += 2
                continue
            if char == quote:
                quote = None
        elif char in ('"', "'"):
            quote = char
        elif line.startswith("//", index) or char == "#":
            return line[:index], line[index:]
        index += 1
    return line, ""


def _mask_strings(code: str) -> str:
    """Replace string contents with spaces, preserving offsets."""
    masked = list(code)
    for match in _STRING_RE.finditer(code):
        for position in range(match.start(), match.end()):
            masked[position] = " "
    return "".join(masked)


def _map_code_segments(line: str, transform) -> str:
    """Apply ``transform`` to the parts of ``line`` outside string literals."""
    result: List[str] = []
    last = 0
    for match in _STRING_RE.finditer(line):
        result.append(transform(line[last:match.start()]))
        result.append(match.group())
        last = match.end()
    result.append(transform(line[last:]))
    return "".join(result)


class RefactoringEngine:
    """Performs code refactoring operations."""

    def __init__(self, config: Any = None):
        self.config = config
        self.symbol_table: Dict[str, List[Tuple[int, int]]] = {}  # name -> positions
        self._keywords: set[str] = set(_DEFAULT_KEYWORDS)
        mappings = getattr(config, "keyword_mappings", {}) or {}
        for mapping in mappings.values():
            original = getattr(mapping, "original", "")
            custom = getattr(mapping, "custom", "")
            if original:
                self._keywords.add(original)
            if custom:
                self._keywords.add(custom)

    def build_symbol_table(self, source: str) -> None:
        """Build a symbol table, skipping comments, strings, and keywords."""
        lines = source.split("\n")
        self.symbol_table.clear()

        in_triple = False
        for line_num, line in enumerate(lines):
            if in_triple:
                if line.count('"""') % 2 or line.count("'''") % 2:
                    in_triple = False
                continue
            if '"""' in line or "'''" in line:
                if (line.count('"""') + line.count("'''")) % 2:
                    in_triple = True
                continue

            code, _comment = _split_comment(line)
            for match in _WORD_RE.finditer(_mask_strings(code)):
                name = match.group(1)
                if name in self._keywords:
                    continue
                self.symbol_table.setdefault(name, []).append(
                    (line_num, match.start())
                )

    def rename(
        self, old_name: str, new_name: str, source: str
    ) -> List[TextEdit]:
        """Generate text edits for renaming a symbol."""
        edits = []

        if old_name not in self.symbol_table:
            return edits

        for line_num, col in self.symbol_table[old_name]:
            edits.append(
                TextEdit(
                    line=line_num,
                    start_col=col,
                    end_col=col + len(old_name),
                    new_text=new_name,
                )
            )

        return edits

    def extract_variable(
        self,
        source: str,
        start_line: int,
        start_col: int,
        end_line: int,
        end_col: int,
        var_name: str,
    ) -> List[TextEdit]:
        """Extract selected code into a variable."""
        edits = []

        # Insert variable declaration before selection
        edits.append(
            TextEdit(
                line=start_line,
                start_col=0,
                end_col=0,
                new_text=f"{var_name} = ",
            )
        )

        # Add newline and assignment
        edits.append(
            TextEdit(
                line=end_line,
                start_col=end_col,
                end_col=end_col,
                new_text="\n",
            )
        )

        return edits

    def extract_function(
        self,
        source: str,
        name: str,
        parameters: List[str],
        start_line: int,
        end_line: int,
    ) -> List[TextEdit]:
        """Extract lines into a separate function."""
        lines = source.split("\n")
        body = "\n".join(lines[start_line:end_line + 1])

        func_def = f"function {name}({', '.join(parameters)})\n{body}\nend\n"

        edits = []

        # Add function definition at top
        edits.append(
            TextEdit(
                line=0,
                start_col=0,
                end_col=0,
                new_text=func_def + "\n",
            )
        )

        # Replace the selected lines with a call, removing continuation lines
        # one at a time (TextEdit ranges are single-line).
        args = ", ".join(parameters)
        call = f"{name}({args})"
        edits.append(
            TextEdit(
                line=start_line,
                start_col=0,
                end_col=len(lines[start_line]),
                new_text=call,
            )
        )
        for line_number in range(
            start_line + 1, min(end_line, len(lines) - 1) + 1
        ):
            edits.append(
                TextEdit(
                    line=line_number,
                    start_col=0,
                    end_col=len(lines[line_number]),
                    new_text="",
                )
            )

        return edits

    def inline_variable(
        self, source: str, var_name: str, line_num: int
    ) -> List[TextEdit]:
        """Inline a variable at its usage point."""
        # This is a simplified version
        lines = source.split("\n")
        edits = []

        # Find variable declaration and its value
        for i, line in enumerate(lines):
            if f"{var_name} =" in line:
                # Extract the value, ignoring any trailing comment
                code, _comment = _split_comment(line)
                value = code.split("=", 1)[1].strip()
                # Replace usages in code only, never inside strings/comments.
                def replace_word(segment: str) -> str:
                    return re.sub(
                        rf"\b{re.escape(var_name)}\b", f"({value})", segment
                    )

                for j, usage_line in enumerate(lines):
                    if var_name not in usage_line or i == j:
                        continue
                    code, comment = _split_comment(usage_line)
                    if var_name not in code:
                        continue
                    new_line = _map_code_segments(code, replace_word) + comment
                    if new_line == usage_line:
                        continue
                    edits.append(
                        TextEdit(
                            line=j,
                            start_col=0,
                            end_col=len(usage_line),
                            new_text=new_line,
                        )
                    )

        return edits

    def generate_code_actions(self, diagnostics: List[Dict[str, Any]]) -> List[CodeAction]:
        """Generate code actions for fixing errors."""
        actions = []

        for diagnostic in diagnostics:
            message = diagnostic.get("message", "")

            # Type mismatch - suggest cast
            if "type mismatch" in message.lower():
                actions.append(
                    CodeAction(
                        title="Cast to expected type",
                        kind="quickfix",
                        edits=[],
                        is_preferred=True,
                    )
                )

            # Undefined variable - suggest declaration
            if "undefined" in message.lower():
                actions.append(
                    CodeAction(
                        title="Declare variable",
                        kind="quickfix",
                        edits=[],
                    )
                )

            # Unused import - suggest removal
            if "unused import" in message.lower():
                actions.append(
                    CodeAction(
                        title="Remove unused import",
                        kind="quickfix",
                        edits=[],
                        is_preferred=True,
                    )
                )

        return actions


class CodeFormatter:
    """Formats code according to style rules."""

    def __init__(self, config: Any = None, tab_size: int = 4):
        self.config = config
        self.tab_size = tab_size
        self.indent_level = 0

    def format(self, source: str) -> str:
        """Format source code, preserving triple-quoted blocks verbatim."""
        self.indent_level = 0  # Reset state for each format call
        lines = source.split("\n")
        formatted_lines = []
        in_triple = False

        for line in lines:
            if in_triple:
                formatted_lines.append(line)
                if line.count('"""') % 2 or line.count("'''") % 2:
                    in_triple = False
                continue
            if '"""' in line or "'''" in line:
                formatted_lines.append(line)
                if (line.count('"""') + line.count("'''")) % 2:
                    in_triple = True
                continue
            formatted_lines.append(self._format_line(line))

        return "\n".join(formatted_lines)

    def _format_line(self, line: str) -> str:
        """Format one line without touching string or comment contents."""
        stripped = line.strip()
        if not stripped:
            return ""

        code, comment = _split_comment(stripped)
        code = code.strip()

        if not code:
            return " " * (self.indent_level * self.tab_size) + comment

        lowered = code.lower()
        closes = lowered.startswith(("}", ")", "]")) or bool(
            re.match(r"(end|elif|else)\b", lowered)
        )
        if closes:
            self.indent_level = max(0, self.indent_level - 1)

        indent = " " * (self.indent_level * self.tab_size)

        balanced_braces = (
            "{" in code and "}" in code
            and code.count("{") == code.count("}")
        )
        opens = not balanced_braces and (
            code.endswith(("{", "[", "(", ":"))
            or bool(
                re.match(
                    r"(function|class|if|for|while|switch|try)\b", lowered
                )
            )
        )
        if opens:
            self.indent_level += 1

        return indent + self._add_operator_spacing(stripped)

    @staticmethod
    def _space_operators(segment: str) -> str:
        """Add spacing around operators in one non-string code segment."""
        multi_char_ops = ["==", "!=", "<=", ">="]
        single_char_ops = ["=", "<", ">", "+", "-", "*", "/"]

        for op in multi_char_ops:
            segment = re.sub(
                rf"(?<![\s{re.escape(op[0])}]){re.escape(op)}(?!\s)",
                f" {op} ",
                segment,
            )
        for op in single_char_ops:
            if op == "=":
                segment = re.sub(r"(?<![=!<>])=(?!=)", " = ", segment)
            elif op in ("<", ">"):
                segment = re.sub(
                    rf"(?<!\s){re.escape(op)}(?![=\s])", f" {op} ", segment
                )
            else:
                segment = re.sub(
                    rf"(?<!\s){re.escape(op)}(?!\s)", f" {op} ", segment
                )
        return re.sub(r"[ \t]{2,}", " ", segment)

    def _add_operator_spacing(self, line: str) -> str:
        """Add spacing around operators outside strings and comments."""
        if '"""' in line or "'''" in line:
            return line
        code, comment = _split_comment(line)
        spaced = _map_code_segments(code, self._space_operators).strip()
        if comment:
            return f"{spaced} {comment}" if spaced else comment
        return spaced


class SemanticHighlighter:
    """Provides semantic tokens for syntax highlighting."""

    def __init__(self, config: Any = None):
        self.config = config
        self.keywords = {
            "function",
            "class",
            "interface",
            "if",
            "else",
            "for",
            "while",
            "return",
            "import",
            "export",
        }

    def extract_tokens(self, source: str) -> List[SemanticToken]:
        """Extract semantic tokens from source."""
        tokens = []
        lines = source.split("\n")

        import re

        for line_num, line in enumerate(lines):
            # Match identifiers
            for match in re.finditer(r"\b([a-zA-Z_]\w*)\b", line):
                text = match.group(1)
                col = match.start()

                if text in self.keywords:
                    token_type = TokenType.KEYWORD
                elif text[0].isupper():
                    token_type = TokenType.CLASS
                else:
                    token_type = TokenType.VARIABLE

                tokens.append(
                    SemanticToken(
                        line=line_num,
                        start_col=col,
                        length=len(text),
                        token_type=token_type,
                    )
                )

            # Match numbers
            for match in re.finditer(r"\b\d+\.?\d*\b", line):
                tokens.append(
                    SemanticToken(
                        line=line_num,
                        start_col=match.start(),
                        length=len(match.group()),
                        token_type=TokenType.NUMBER,
                    )
                )

            # Match strings
            for match in re.finditer(r'["\'].*?["\']', line):
                tokens.append(
                    SemanticToken(
                        line=line_num,
                        start_col=match.start(),
                        length=len(match.group()),
                        token_type=TokenType.STRING,
                    )
                )

        return tokens
