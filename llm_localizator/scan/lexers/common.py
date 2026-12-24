"""Helpers shared by the literal readers: escapes, quoted strings, balanced brackets, nested comments.

Split out of ``scan/literals.py`` (M3); the rules of each language are in ``lexers/rules.py`` (step 5: E8).
"""

from __future__ import annotations

import re
from functools import lru_cache

_ESCAPES = {"n": "\n", "t": "\t", "r": ""}
_HEX_ESCAPE = re.compile(r"\\(?:u\{([0-9a-fA-F]{1,6})\}|u+([0-9a-fA-F]{4})|U([0-9a-fA-F]{8})|x([0-9a-fA-F]{2}))")
_ANY_ESCAPE = re.compile(_HEX_ESCAPE.pattern + r"|\\(.)", re.S)
_SURROGATE = re.compile("[\ud800-\udfff]")


def join_surrogates(text: str) -> str:
    """``\\ud83d\\ude00`` is one emoji; half of a pair cannot be written to a file and becomes ``\\ufffd``."""
    if _SURROGATE.search(text) is None:
        return text
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _escaped_char(m: re.Match) -> str:
    code = next((g for g in m.groups()[:4] if g), None)
    if code is not None:
        value = int(code, 16)
        return chr(value) if value <= 0x10FFFF else m.group()
    char = m.group(5)
    return _ESCAPES.get(char, char)


def unescape(raw: str) -> str:
    """The text of a string as a person reads it: ``Caf\\u00e9`` → ``Café``, ``\\"`` → ``"``."""
    if "\\" not in raw:
        return raw
    return join_surrogates(_ANY_ESCAPE.sub(_escaped_char, raw))


def skip_balanced(text: str, index: int, opener: str, closer: str) -> int:
    """Index after the bracket that closes the one at *index*, skipping nested quoted strings."""
    depth, i, n = 0, index, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            i = j
        elif c == opener:
            depth += 1
        elif c == closer:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


_COMMENT_MARK = re.compile(r"/\*|\*/")


def skip_nested(text: str, index: int) -> int:
    """Index after the ``*/`` that closes the comment at *index*, counting comments inside it."""
    depth = 0
    for m in _COMMENT_MARK.finditer(text, index):
        depth += 1 if m.group() == "/*" else -1
        if depth == 0:
            return m.end()
    return len(text)


#: The marks that open an expression inside a string: mark, opening bracket, closing bracket.
_INTERP = {"swift": ("\\(", "(", ")"), "dollar": ("${", "{", "}"), "csharp": ("{", "{", "}")}


@lru_cache(maxsize=None)
def _stops(quote: str, interp: str) -> re.Pattern[str]:
    chars = {"\\", "\n", quote}
    if interp:
        chars.add(_INTERP[interp][0][0])
    return re.compile("[" + "".join(re.escape(c) for c in sorted(chars)) + "]")


def read_quoted(
    text: str, index: int, *, multiline: bool = False, interp: str = "", escapes: str = "c",
) -> tuple[int, str] | None:
    """Read the string whose opening quote is at *index*: ``(index after it, its text)``, or None when it never closes.

    *interp* names the syntax of expressions inside the string, which may hold quotes of their own: ``swift``
    (backslash, bracket), ``dollar`` (``${…}``, Kotlin/Scala/Dart), ``csharp`` (``{…}``). An expression becomes ``{…}``;
    a C# one without quotes stays as it is written.

    *escapes*: ``c`` (backslash sequences), ``single`` (PHP ``'…'``: only ``\\'`` and ``\\\\``), ``doubled`` (C# ``@"…"``:
    ``""`` is one quote), ``raw`` (none).
    """
    quote = text[index]
    stops = _stops(quote, interp)
    parts: list[str] = []
    i = index + 1
    while (m := stops.search(text, i)) is not None:
        at = m.start()
        parts.append(text[i:at])
        ch = text[at]
        if interp and text.startswith(_INTERP[interp][0], at):
            mark, opener, closer = _INTERP[interp]
            if interp == "csharp" and text.startswith("{{", at):
                parts.append("{{")
                i = at + 2
                continue
            end = skip_balanced(text, at + len(mark) - 1, opener, closer)
            whole = text[at:end]
            if interp == "csharp" and '"' not in whole:
                parts.append(whole)
            else:
                parts.append("{…}")
            i = end
            continue
        if ch == quote:
            if escapes == "doubled" and text.startswith(quote, at + 1):
                parts.append(quote)
                i = at + 2
                continue
            return at + 1, join_surrogates("".join(parts))
        if ch == "\n":
            if not multiline:
                return None  # a stray quote must not swallow the rest of the file
            parts.append(ch)
            i = at + 1
            continue
        if ch != "\\":   # ``$name``: the first character of an expression mark, alone
            parts.append(ch)
            i = at + 1
            continue
        if escapes in ("doubled", "raw") or (escapes == "single" and text[at + 1:at + 2] not in ("'", "\\")):
            parts.append(ch)
            i = at + 1
            continue
        escape = _ANY_ESCAPE.match(text, at)
        if escape is None:
            return None  # the file ends after a backslash
        parts.append(_escaped_char(escape))
        i = escape.end()
    return None
