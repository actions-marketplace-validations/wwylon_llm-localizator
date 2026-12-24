"""String and comment rules of each language as one table, and the single loop that reads them (step 5: C3, E8).

A rule is ``(pattern, reader)``. The loop finds the next place where any pattern of the language matches and hands it to
that rule's reader, which answers ``(end, text)``; ``text`` is None for what is skipped (comments, character literals).
A reader that answers None found a stray mark (an apostrophe in a comment-like text, a quote that is never closed): the
loop then goes on one character later, so a stray mark never hides the rest of the file.

To teach the scanner a language, add its rules to ``_RULES``; do not write another loop.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from functools import lru_cache
from typing import NamedTuple

from ...core.languages import SourceLanguage
from ..base import line_number
from .common import read_quoted, skip_nested

__all__ = ["Token", "read_tokens"]


class Token(NamedTuple):
    """One string of a source file."""

    line: int
    text: str
    #: Index of the opening quote, or -1 when the reader does not know it.
    start: int
    #: The text as it is written on its first line: what a search in that line can find.
    written: str


Reader = Callable[[str, re.Match], "tuple[int, str | None] | None"]
Rule = tuple[str, Reader]


# ---------------------------------------------------------------- readers
def _skip(_text: str, m: re.Match) -> tuple[int, None]:
    """The match itself is the whole thing: a character literal, a line comment."""
    return m.end(), None


def _skip_to(closer: str) -> Reader:
    def read(text: str, m: re.Match):
        end = text.find(closer, m.end())
        return (len(text) if end < 0 else end + len(closer)), None

    return read


def _skip_nested(text: str, m: re.Match):
    return skip_nested(text, m.start()), None


def _quoted(*, multiline: bool = False, interp: str = "", escapes: str = "c") -> Reader:
    """A string that opens with the last character of the match."""
    def read(text: str, m: re.Match):
        return read_quoted(text, m.end() - 1, multiline=multiline, interp=interp, escapes=escapes)

    return read


def _block(closer: Callable[[str], str], *, collapse: bool = True) -> Reader:
    """Raw text up to the mark that *closer* makes from the opening mark; *collapse* drops the indentation."""
    def read(text: str, m: re.Match):
        mark = closer(m.group())
        end = text.find(mark, m.end())
        if end < 0:
            return None
        body = text[m.end():end]
        return end + len(mark), " ".join(body.split()) if collapse else body

    return read


def _heredoc(pattern: re.Pattern[str]) -> Reader:
    def read(text: str, m: re.Match):
        found = pattern.match(text, m.start())
        return (found.end(), " ".join(found.group(2).split())) if found else None

    return read


# ---------------------------------------------------------------- shared rules
_LINE = (r"//[^\n]*", _skip)
_BLOCK = (r"/\*", _skip_to("*/"))
_NESTED = (r"/\*", _skip_nested)          # Rust, Swift, Kotlin, Scala and Dart allow a comment inside a comment
_HASH = (r"\#[^\n]*", _skip)
#: ``'a'``, ``'"'``, ``'\''``, ``'\u{1F600}'``. A Rust lifetime (``'a``) or a digit mark does not match.
_CHAR = (
    r"'(?:\\(?:u\{[0-9a-fA-F]+\}|u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|x[0-9a-fA-F]{2}|[0-7]{3}|[^\n])|[^'\\\n])'", _skip)
_TRIPLE = (r'"""', _block(lambda _open: '"""'))
_DOUBLE = (r'"', _quoted())
_SINGLE = (r"'", _quoted())
_BACKTICK = (r"`", _quoted(multiline=True))

#: PHP heredoc/nowdoc: ``<<<EOT … EOT;``
_PHP_HEREDOC = re.compile(r"""<<<[ \t]*['"]?(\w+)['"]?[ \t]*\r?\n(.*?)\r?\n[ \t]*\1\b;?""", re.S)
#: Ruby heredoc: ``<<~TEXT … TEXT`` (also ``<<-`` and quoted ids).
_RUBY_HEREDOC = re.compile(r"""<<[~-]?['"]?([A-Z_]\w*)['"]?[ \t]*\r?\n(.*?)\r?\n[ \t]*\1\b""", re.S)
_PHP_OPEN = re.compile(r"<\?(?:php\b|=|(?!xml))")


def _csharp_raw(opening: str) -> str:
    return '"' * opening.count('"')


def _hash_closer(opening: str) -> str:
    """``#"`` closes with ``"#``; Rust's ``r##"`` with ``"##``; Swift's ``#\"\"\"`` with ``\"\"\"#``."""
    return opening.lstrip("bcr#") + "#" * opening.count("#")


def _lua_closer(opening: str) -> str:
    return "]" + "=" * opening.count("=") + "]"


def _lua_comment(text: str, m: re.Match):
    mark = _lua_closer(m.group())
    end = text.find(mark, m.end())
    return (len(text) if end < 0 else end + len(mark)), None


_RULES: dict[str, tuple[Rule, ...]] = {
    "go": (_LINE, _BLOCK, (r"`", _block(lambda _open: "`", collapse=False)), _CHAR, _DOUBLE),
    "cpp": (
        _LINE, _BLOCK,
        (r'(?<!\w)(?:u8|[uUL])?R"\w{0,16}\(', _block(
            lambda opening: ")" + opening[opening.index('"') + 1:-1] + '"', collapse=False)),
        (r"(?<!\w)\d\w*(?:'\w+)+", _skip),       # 1'000'000
        (r"'(?:\\.|[^'\\\n])+'", _skip),        # also 'ABCD'
        _DOUBLE,
    ),
    "csharp": (
        _LINE, _BLOCK, _CHAR,
        (r'(?:\$@|@\$)"', _quoted(multiline=True, interp="csharp", escapes="doubled")),
        (r'@"', _quoted(multiline=True, escapes="doubled")),
        (r'\$*"{3,}', _block(_csharp_raw)),
        (r'\$"', _quoted(interp="csharp")),
        _DOUBLE,
    ),
    "java": (_LINE, _BLOCK, _CHAR, _TRIPLE, _DOUBLE),
    "kotlin": (_LINE, _NESTED, _CHAR, _TRIPLE, (r'"', _quoted(interp="dollar"))),
    "scala": (_LINE, _NESTED, _CHAR, _TRIPLE, (r'"', _quoted(interp="dollar"))),
    "swift": (
        _LINE, _NESTED,
        (r'\#+(?:"""|")', _block(_hash_closer)),
        _TRIPLE, (r'"', _quoted(interp="swift")),
    ),
    "dart": (
        _LINE, _NESTED,
        (r"(?:(?<!\w)r)?'''", _block(lambda _open: "'''")), (r'(?:(?<!\w)r)?"""', _block(lambda _open: '"""')),
        (r"""(?<!\w)r['"]""", _quoted(escapes="raw")),
        (r"""['"]""", _quoted(interp="dollar")),
    ),
    "rust": (
        _LINE, _NESTED,
        (r'(?<!\w)[bc]?r\#*"', _block(_hash_closer, collapse=False)),
        _CHAR, (r'"', _quoted(multiline=True)),
    ),
    "lua": (
        (r"--\[=*\[", _lua_comment), (r"--[^\n]*", _skip),
        (r"\[=*\[", _block(_lua_closer)), _DOUBLE, _SINGLE,
    ),
    "ruby": (
        (r"(?m:^)=begin\b(?s:.*?)(?:\n=end\b[^\n]*|\Z)", _skip), _HASH,
        (r"<<", _heredoc(_RUBY_HEREDOC)), _DOUBLE, _SINGLE, _BACKTICK,
    ),
    "php": (
        # A page: what stands outside ``<?php … ?>`` is markup, where an apostrophe is only an apostrophe.
        (r"\?>(?s:.*?)(?:<\?(?:php\b|=|(?!xml))|\Z)", _skip),
        (r"(?://|\#)(?:(?!\?>)[^\n])*", _skip), _BLOCK,
        (r"<<<", _heredoc(_PHP_HEREDOC)),
        (r'"', _quoted(multiline=True)), (r"'", _quoted(multiline=True, escapes="single")), _BACKTICK,
    ),
    "elixir": (_HASH, (r"""(?<!\w)\?\\?["']""", _skip), _TRIPLE, _DOUBLE, _SINGLE, _BACKTICK),
}
_RULES["objc"] = _RULES["cpp"]
#: Languages without an entry (templ, TypeScript cut out of other files).
_DEFAULT: tuple[Rule, ...] = (_LINE, _BLOCK, _TRIPLE, _DOUBLE, _SINGLE, _BACKTICK)


@lru_cache(maxsize=None)
def _compiled(lang_id: str) -> tuple[re.Pattern[str], dict[str, Reader]]:
    rules = _RULES.get(lang_id, _DEFAULT)
    pattern = "|".join(f"(?P<r{i}>{source})" for i, (source, _reader) in enumerate(rules))
    return re.compile(pattern), {f"r{i}": reader for i, (_source, reader) in enumerate(rules)}


def read_tokens(text: str, lang: SourceLanguage):
    """Every string of *text* in the order it is written."""
    pattern, readers = _compiled(lang.id)
    i = 0
    if lang.id == "php" and (first := _PHP_OPEN.search(text)):
        i = first.end()
    while (m := pattern.search(text, i)) is not None:
        found = readers[m.lastgroup or ""](text, m)
        if found is None:
            i = m.start() + 1
            continue
        end, value = found
        i = max(end, m.start() + 1)
        if value is not None:
            start = m.end() - 1
            # A heredoc is spelled ``<<~MD`` on its line: what stands before the whole mark says what it is for.
            at = m.start() if m.group().startswith("<<") else m.end()
            yield Token(line_number(text, m.start()), value, start, text[at:max(at, end - 1)].split("\n", 1)[0].rstrip("\r"))
