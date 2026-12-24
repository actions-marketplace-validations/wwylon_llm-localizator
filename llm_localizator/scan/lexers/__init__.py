"""String readers for the languages without a framework scanner (split from ``scan/literals.py``, M3).

``rules.py`` holds one table of string and comment rules per language and the loop that reads it; Python has its own
parser (``python.py``). ``iter_tokens`` yields each string with its place, ``iter_literals`` only ``(line, text)``.
"""

from __future__ import annotations

from ...core.languages import SourceLanguage
from .python import read_python, read_python_like
from .rules import Token, read_tokens

__all__ = ["Token", "iter_literals", "iter_tokens"]


def iter_tokens(text: str, lang: SourceLanguage):
    """Yield a :class:`Token` for every string of one source file."""
    if lang.quotes == "none":
        return
    if lang.id == "python":
        yield from read_python(text)
    elif lang.quotes == "python":
        yield from read_python_like(text)   # GDScript
    else:
        yield from read_tokens(text, lang)


def iter_literals(text: str, lang: SourceLanguage):
    """Yield ``(line, literal)`` for one source file. Line numbers start at 1."""
    for token in iter_tokens(text, lang):
        yield token.line, token.text
