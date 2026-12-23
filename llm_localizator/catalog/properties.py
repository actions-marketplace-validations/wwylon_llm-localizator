"""Java .properties catalog adapter (Spring, Java ResourceBundle).

Reads and writes ISO-8859-1 / UTF-8 .properties files:

    # comment
    ! also a comment
    loginTitle=Sign in
    registerTitle=Create account
    greet=Hello {0}!

Key and value may be separated by ``=``, ``:`` or whitespace.
Trailing whitespace is stripped from values.
Line continuation with a backslash at end of line is supported.
Standard Java escapes (``\\n``, ``\\t``, ``\\\\``, ``\\=``, ``\\uXXXX``) are decoded
on load; on save, backslashes, newlines and non-ASCII characters are re-escaped
so a value round-trips.

Saving changes only the lines whose value changed; comments, blank lines and the
order of the file stay. New keys go at the end, sorted.

Typical path template (Spring Boot convention):

    path = "src/main/resources/messages_{locale}.properties"

Or with a messages/ directory:

    path = "src/main/resources/messages/{locale}.properties"
"""

from __future__ import annotations

import re
from pathlib import Path

from .base import Catalog, FlatMessages
from .splice import apply_edits, newline_of, write_source

__all__ = ["PropertiesCatalog"]

_COMMENT_RE = re.compile(r"^[#!]")
_ESCAPE_RE = re.compile(r"\\(u[0-9A-Fa-f]{4}|.)", re.DOTALL)
_SIMPLE_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "f": "\f"}


def _unescape(s: str) -> str:
    def repl(m: re.Match) -> str:
        tok = m.group(1)
        if len(tok) == 5 and tok[0] == "u":
            return chr(int(tok[1:], 16))
        return _SIMPLE_ESCAPES.get(tok, tok)

    text = _ESCAPE_RE.sub(repl, s)
    if any("\ud800" <= c <= "\udfff" for c in text):  # surrogate pair from 😀
        text = text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    return text


def _escape(s: str, *, key: bool = False) -> str:
    out = []
    for i, ch in enumerate(s):
        if ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\f":
            out.append("\\f")
        elif ord(ch) > 127:
            cp = ord(ch)
            if cp > 0xFFFF:
                cp -= 0x10000
                out.append(f"\\u{0xD800 + (cp >> 10):04X}\\u{0xDC00 + (cp & 0x3FF):04X}")
            else:
                out.append(f"\\u{cp:04X}")
        elif key and ch in "=: #!":
            out.append("\\" + ch)
        elif ch == " " and i == 0:
            out.append("\\ ")  # a leading space would be eaten as separator padding
        else:
            out.append(ch)
    return "".join(out)


def _continues(line: str) -> bool:
    """True for an odd run of trailing backslashes (an escaped one does not continue)."""
    return (len(line) - len(line.rstrip("\\"))) % 2 == 1


_LINE_RE = re.compile(r"[^\r\n]*(?:\r\n|\n|\r|$)")


def _logical_lines(text: str) -> list[tuple[int, int, str]]:
    """``(start, end, joined text)`` per entry line. A comment line never continues, whatever it ends with."""
    out: list[tuple[int, int, str]] = []
    pos = 0
    while pos < len(text):
        start = pos
        match = _LINE_RE.match(text, pos)
        assert match is not None
        pos = match.end()
        line = match.group(0).rstrip("\r\n")
        if not _COMMENT_RE.match(line.lstrip(" \t\f")):
            while _continues(line) and pos < len(text):
                match = _LINE_RE.match(text, pos)
                assert match is not None
                pos = match.end()
                line = line[:-1] + match.group(0).rstrip("\r\n").lstrip(" \t\f")
        out.append((start, pos, line))
    return out


def _split_pair(line: str) -> tuple[str, str] | None:
    """Split on the first unescaped ``=``, ``:`` or whitespace."""
    i, n = 0, len(line)
    while i < n:
        ch = line[i]
        if ch == "\\":
            i += 2
            continue
        if ch in "=: \t":
            break
        i += 1
    key = line[:i]
    if not key:
        return None
    rest = line[i:].lstrip(" \t")
    if rest[:1] in ("=", ":"):
        rest = rest[1:].lstrip(" \t")
    return key, rest


def _entries(text: str) -> list[tuple[int, int, str, str]]:
    """``(start, end, key, value)`` of every entry, in file order."""
    out: list[tuple[int, int, str, str]] = []
    for start, end, line in _logical_lines(text):
        stripped = line.lstrip(" \t\f")
        if not stripped or _COMMENT_RE.match(stripped):
            continue
        pair = _split_pair(stripped)
        if pair is not None:
            out.append((start, end, _unescape(pair[0]), _unescape(pair[1].rstrip())))
    return out


def _parse_properties(text: str) -> FlatMessages:
    return {key: value for _start, _end, key, value in _entries(text)}


def _render_line(key: str, value: str) -> str:
    return f"{_escape(key, key=True)}={_escape(value)}"


def _decode(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig"), "utf-8-sig"
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("iso-8859-1"), "iso-8859-1"


class PropertiesCatalog(Catalog):
    """Java/Spring .properties message files."""

    def namespaces(self) -> list[str]:
        return self.discover_namespaces()

    def load(self, locale: str, namespace: str | None = None) -> FlatMessages:
        return self._cached_load(self.path_for(locale, namespace), self._parse_file)

    @staticmethod
    def _parse_file(path: Path) -> FlatMessages:
        if not path.exists():
            return {}
        return _parse_properties(_decode(path)[0])

    def save(self, locale: str, namespace: str | None, messages: FlatMessages) -> None:
        path = self.path_for(locale, namespace)
        text, encoding = _decode(path) if path.exists() else ("", "utf-8")
        nl = newline_of(text)
        edits: list[tuple[int, int, str]] = []
        known: set[str] = set()
        for start, end, key, value in _entries(text):
            known.add(key)
            if key not in messages:
                edits.append((start, end, ""))
            elif messages[key] != value:
                edits.append((start, end, _render_line(key, messages[key]) + nl))
        added = "".join(_render_line(k, messages[k]) + nl for k in sorted(messages) if k not in known)
        if added:
            edits.append((len(text), len(text), ("" if not text or text.endswith(("\n", "\r")) else nl) + added))
        write_source(path, apply_edits(text, edits), encoding)
        self._bust_cache(path)
