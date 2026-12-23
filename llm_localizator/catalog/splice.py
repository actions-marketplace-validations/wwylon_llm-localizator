"""Change single entries inside an existing file and leave every other byte alone (code health step 2).

Adapters used to render the whole file again, which lost comments and everything they do not model. With these
helpers an adapter says *which part of the text* holds each value; only those parts are replaced.

* :func:`read_source` / :func:`write_source` keep the encoding mark (BOM, UTF-16) and the line endings.
* :func:`apply_edits` replaces ``(start, end, text)`` parts.
* :func:`line_span` widens an entry to its whole line, for deleting it.
* :func:`xml_spans` pairs every element of an XML text with its exact position. It uses the XML parser's own
  positions, so an entry repeated in a comment or in CDATA is never mistaken for a real one (A3).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from xml.parsers import expat

from .io import atomic_write_text
from .xml_safe import xml_fromstring

__all__ = ["Span", "apply_edits", "indent_at", "line_span", "newline_of", "read_source", "write_like", "write_source",
           "xml_spans"]

Edit = tuple[int, int, str]


def read_source(path: Path) -> tuple[str, str]:
    """``(text, encoding)`` with line endings untouched; the encoding writes the same file back."""
    raw = Path(path).read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig"), "utf-8-sig"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16"), "utf-16"
    return raw.decode("utf-8"), "utf-8"


def write_source(path: Path, text: str, encoding: str = "utf-8") -> None:
    atomic_write_text(path, text, encoding=encoding)


def write_like(path: Path, text: str) -> None:
    """Write a newly rendered file with the encoding mark and line endings the file on disk already has."""
    encoding, nl = "utf-8", "\n"
    if Path(path).is_file():
        try:
            old, encoding = read_source(path)
            nl = newline_of(old)
        except UnicodeError:
            pass
    write_source(path, text if nl == "\n" else text.replace("\r\n", "\n").replace("\n", nl), encoding)


def newline_of(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def apply_edits(text: str, edits: Iterable[Edit]) -> str:
    """*text* with each ``(start, end, replacement)`` applied. Edits at one position keep their given order."""
    out: list[str] = []
    pos = 0
    for start, end, new in sorted(edits, key=lambda e: (e[0], e[1])):
        if start < pos:
            raise ValueError("overlapping edits")
        out += (text[pos:start], new)
        pos = end
    out.append(text[pos:])
    return "".join(out)


def line_span(text: str, start: int, end: int) -> tuple[int, int]:
    """*start*/*end* widened to the whole line(s) when nothing else stands on them."""
    left = start
    while left and text[left - 1] in " \t":
        left -= 1
    right = end
    while right < len(text) and text[right] in " \t":
        right += 1
    at_line_start = left == 0 or text[left - 1] == "\n"
    if at_line_start and text.startswith("\r\n", right):
        return left, right + 2
    if at_line_start and text.startswith("\n", right):
        return left, right + 1
    return start, end


def indent_at(text: str, pos: int, default: str = "    ") -> str:
    """The white space in front of *pos* when *pos* starts its line."""
    left = pos
    while left and text[left - 1] in " \t":
        left -= 1
    return text[left:pos] if left == 0 or text[left - 1] == "\n" else default


@dataclass
class Span:
    """Where one element stands: ``<tag …>`` is ``start:open_end``, ``</tag>`` is ``close:end``.

    A self-closed ``<tag/>`` has ``open_end == close == end``.
    """

    start: int
    open_end: int = 0
    close: int = 0
    end: int = 0

    @property
    def empty(self) -> bool:
        return self.close == self.end


_OPEN_TAG = re.compile(r"<(?:[^<>\"']|\"[^\"]*\"|'[^']*')*>")


def xml_spans(text: str):
    """``(root, {element: Span})`` for an XML text. Raises ``ET.ParseError`` on malformed input."""
    root = xml_fromstring(text)
    data = text.encode("utf-8")
    ascii_only = len(data) == len(text)
    starts: list[Span] = []
    open_stack: list[Span] = []

    parser = expat.ParserCreate("utf-8")

    def on_start(_name, _attrs) -> None:
        span = Span(parser.CurrentByteIndex)
        starts.append(span)
        open_stack.append(span)

    def on_end(_name) -> None:
        open_stack.pop().close = parser.CurrentByteIndex

    parser.StartElementHandler = on_start
    parser.EndElementHandler = on_end
    parser.Parse(data, True)
    if not ascii_only:  # byte positions -> character positions
        wanted = sorted({p for s in starts for p in (s.start, s.close)})
        at: dict[int, int] = {}
        chars = prev = 0
        for pos in wanted:
            chars += len(data[prev:pos].decode("utf-8"))
            prev = pos
            at[pos] = chars
        for s in starts:
            s.start, s.close = at[s.start], at[s.close]
    for s in starts:
        match = _OPEN_TAG.match(text, s.start)
        assert match is not None
        s.open_end = match.end()
        if match.group(0).endswith("/>"):
            s.close = s.end = s.open_end
        else:
            s.end = text.index(">", s.close) + 1
    elements = list(root.iter())
    if len(elements) != len(starts):
        raise ValueError("XML with entity-defined elements is not supported")
    return root, dict(zip(elements, starts, strict=True))
