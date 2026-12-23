"""iOS/macOS .strings catalog adapter.

Reads and writes Apple Localizable.strings files:

    /* comment */
    "KEY" = "value";

    /* optional comment for KEY2 */
    "KEY2" = "Another value with \"quotes\" and \\backslash";

Escape sequences follow Apple's conventions:
    \\   →  backslash
    \"   →  double quote
    \n   →  newline
    \t   →  tab
    \r   →  carriage return

Objective-C / Swift format specifiers (``%@``, ``%d``, ``%1$@``) are preserved
as-is; they are not converted to ICU because that mapping is lossy and tooling
on the Apple side expects the native format.

Typical path template:

    path = "{locale}.lproj/Localizable.strings"

For a multi-namespace project:

    path = "{locale}.lproj/{namespace}.strings"
"""

from __future__ import annotations

import re
from pathlib import Path

from .base import Catalog, FlatMessages
from .splice import apply_edits, line_span, newline_of, read_source, write_source

__all__ = ["IosStringsCatalog"]

# Match: "KEY" = "VALUE"; Apple also allows a plain word as the key: KEY = "VALUE";
# Comments are matched too, so a commented-out pair is skipped; "//" inside a string
# is safe because the pair alternative consumes the whole string first.
_PAIR_RE = re.compile(
    r'/\*.*?\*/|//[^\n]*|(?:"((?:[^"\\]|\\.)*)"|([\w.$:/-]+))\s*=\s*"((?:[^"\\]|\\.)*)"\s*;',
    re.DOTALL,
)
_HEX4 = re.compile(r"[0-9a-fA-F]{4}")

_ESCAPE_MAP = {
    "\\": "\\\\",
    '"': '\\"',
    "\n": "\\n",
    "\t": "\\t",
    "\r": "\\r",
}

_UNESCAPE_MAP = {v: k for k, v in _ESCAPE_MAP.items()}


def _unescape(s: str) -> str:
    result = []
    i = 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            pair = s[i : i + 2]
            if pair == "\\'":
                result.append("'")
                i += 2
                continue
            if pair == "\\U" and _HEX4.fullmatch(s[i + 2 : i + 6]):
                result.append(chr(int(s[i + 2 : i + 6], 16)))
                i += 6
                continue
            result.append(_UNESCAPE_MAP.get(pair, pair))
            i += 2
        else:
            result.append(s[i])
            i += 1
    return "".join(result)


def _escape(s: str) -> str:
    out = []
    for ch in s:
        out.append(_ESCAPE_MAP.get(ch, ch))
    return "".join(out)


def _pairs(text: str) -> list[tuple[re.Match, str, str]]:
    """``(match, key, value)`` of every entry; group 3 of the match is the value as written."""
    out = []
    for m in _PAIR_RE.finditer(text):
        if m.group(3) is None:
            continue  # a comment
        out.append((m, m.group(2) if m.group(1) is None else _unescape(m.group(1)), _unescape(m.group(3))))
    return out


def _parse_strings(text: str) -> FlatMessages:
    return {key: value for _m, key, value in _pairs(text)}


def _read(path: Path) -> tuple[str, str]:
    """.strings files may be UTF-16 (older Xcode) or UTF-8."""
    try:
        return read_source(path)
    except UnicodeError:
        try:
            return path.read_bytes().decode("utf-16"), "utf-16"
        except UnicodeError:
            raise ValueError(f"{path}: not decodable as UTF-8 or UTF-16; refusing to treat it as empty") from None


class IosStringsCatalog(Catalog):
    """Apple .strings message files (Localizable.strings)."""

    def namespaces(self) -> list[str]:
        return self.discover_namespaces()

    def load(self, locale: str, namespace: str | None = None) -> FlatMessages:
        return self._cached_load(self.path_for(locale, namespace), self._parse_file)

    @staticmethod
    def _parse_file(path: Path) -> FlatMessages:
        if not path.exists():
            return {}
        return _parse_strings(_read(path)[0])

    def save(self, locale: str, namespace: str | None, messages: FlatMessages) -> None:
        path = self.path_for(locale, namespace)
        text, encoding = _read(path) if path.is_file() else ("", "utf-8")
        nl = newline_of(text)
        edits: list[tuple[int, int, str]] = []
        known: set[str] = set()
        for m, key, value in _pairs(text):
            known.add(key)
            if key not in messages:
                edits.append((*line_span(text, m.start(), m.end()), ""))
            elif messages[key] != value:
                edits.append((m.start(3), m.end(3), _escape(messages[key])))
        added = "".join(f'"{_escape(k)}" = "{_escape(messages[k])}";{nl}' for k in sorted(messages) if k not in known)
        if added:
            edits.append((len(text), len(text), ("" if not text or text.endswith("\n") else nl) + added))
        write_source(path, apply_edits(text, edits), encoding)
        self._bust_cache(path)
