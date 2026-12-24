"""Strings of Python files, read with Python's own parser (step 5: C8).

``ast`` knows prefixes, escapes, joined strings (``"a " "b"`` is one text) and which strings are docstrings. A file it
cannot read (Python 2, a syntax error) and GDScript, which only looks like Python, go through the small reader below.
"""

from __future__ import annotations

import ast
import re

from ..base import line_number
from .common import read_quoted, unescape
from .rules import Token

__all__ = ["read_python", "read_python_like"]


def read_python(text: str):
    from ..py_sinks import _parse

    tree = _parse(text)   # shared with the sink rules: one parse per file
    if tree is None:
        yield from read_python_like(text)
        return
    lines = text.split("\n")
    found: list[tuple[int, int, str]] = []
    stack: list[ast.AST] = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, ast.Expr) and isinstance(node.value, (ast.Constant, ast.JoinedStr)):
            continue  # a docstring, or a string used as a comment
        if isinstance(node, ast.Constant):
            if isinstance(node.value, str):
                found.append((node.lineno, node.col_offset, node.value))
            continue
        if isinstance(node, ast.JoinedStr):
            found.append((node.lineno, node.col_offset, _fstring(node, lines)))
            stack.extend(v.value for v in node.values if isinstance(v, ast.FormattedValue))
            continue
        stack.extend(ast.iter_child_nodes(node))
    found.sort(key=lambda item: item[:2])
    for lineno, col, value in found:
        yield Token(lineno, value, -1, _written(lines, lineno, col))


def _fstring(node: ast.JoinedStr, lines: list[str]) -> str:
    """The text with its expressions as they are written: ``Hello {name}, {count:.2f} left``."""
    parts = []
    for value in node.values:
        if isinstance(value, ast.Constant):
            parts.append(str(value.value))
        else:
            parts.append(_slice(lines, value) or "{…}")
    return "".join(parts)


def _slice(lines: list[str], node: ast.expr) -> str | None:
    """Source of a one-line node; columns count UTF-8 bytes."""
    if node.lineno != node.end_lineno or not 0 < node.lineno <= len(lines):
        return None
    line = lines[node.lineno - 1]
    a, b = node.col_offset, node.end_col_offset or 0
    source = line[a:b] if line.isascii() else line.encode("utf-8")[a:b].decode("utf-8", "replace")
    return source if source[:1] == "{" and source[-1:] == "}" else None


_OPENING = re.compile(r"""[A-Za-z]{0,3}("{3}|'{3}|["'])""")


def _written(lines: list[str], lineno: int, col: int) -> str:
    """The first piece of the string as its line spells it."""
    line = lines[lineno - 1] if 0 < lineno <= len(lines) else ""
    if not line.isascii():
        col = len(line.encode("utf-8")[:col].decode("utf-8", "replace"))
    m = _OPENING.match(line, col)
    if m is None:
        return ""
    end = m.end()
    while (end := line.find(m.group(1), end)) > 0 and line[end - 1] == "\\":
        end += 1
    return line[m.end():end if end > 0 else len(line)]


_TOKEN = re.compile(r"""\#[^\n]*|(?<!\w)([rRuUbBfF]{0,2})("{3}|'{3}|["'])""")


def read_python_like(text: str):
    """Prefixes, triple quotes and raw strings; a triple-quoted string that opens its line is a docstring."""
    i = 0
    while (m := _TOKEN.search(text, i)) is not None:
        if m.group(2) is None:
            i = m.end()
            continue
        prefix, opener, start = m.group(1).lower(), m.group(2), m.start(2)
        if len(opener) == 3:
            end = text.find(opener, m.end())
            while end > 0 and text[end - 1] == "\\" and "r" not in prefix:
                end = text.find(opener, end + 1)
            if end < 0:
                i = m.end()   # never closed: read on after the quotes
                continue
            value, i = text[m.end():end], end + 3
            if "r" not in prefix:
                value = unescape(value)
            if text[text.rfind("\n", 0, m.start()) + 1:m.start()].strip() == "":
                continue
        else:
            read = read_quoted(text, start, escapes="raw" if "r" in prefix else "c")
            if read is None:
                i = start + 1
                continue
            i, value = read
        if "b" in prefix:
            continue
        yield Token(line_number(text, start), value, start, text[m.end():max(m.end(), i - len(opener))].split("\n", 1)[0])
