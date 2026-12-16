"""V54: a translation that mirrors the source's structure exactly (ADR-191). Pure; no language lists.

Word-for-word output was the failure of the translated README: right words, English sentence shape. The check is
language-neutral on purpose (no calque phrase lists: nobody here can vouch for them in every language). It fires only
when a longer text keeps the source's exact sentence count and the exact sequence of inner punctuation, which an
idiomatic rewrite of marketing or documentation prose rarely does. It is a hint for a native reviewer, never an error,
and the caller enables it only for ``[text_types]`` marketing and docs: short UI strings are rightly literal.
"""

from __future__ import annotations

import re

__all__ = ["LITERAL_TEXT_TYPES", "MIN_WORDS", "MIN_MARKS", "check_mirrored_structure"]

LITERAL_TEXT_TYPES = frozenset({"marketing", "docs"})
MIN_WORDS = 12
MIN_MARKS = 3

# Inner punctuation that a rewrite tends to move: commas, colons, semicolons, dashes, brackets, quotes.
_MARK_CLASSES = {
    ",": ",", "،": ",", "、": ",", "，": ",",
    ":": ":", "：": ":",
    ";": ";", "؛": ";",
    "—": "-", "–": "-",
    "(": "(", ")": ")", "（": "(", "）": ")",
}
_SENTENCE_END = re.compile(r"[.!?。！？؟]+(?=\s|$)")
_PLACEHOLDER = re.compile(r"\{[^{}]*\}|%\d*\$?[sdif]|<[^<>]+>")


def _marks(text: str) -> list[str]:
    return [_MARK_CLASSES[ch] for ch in text if ch in _MARK_CLASSES]


def _sentences(text: str) -> int:
    return len(_SENTENCE_END.findall(text.strip())) or 1


def check_mirrored_structure(en_val: str, translated: str, text_type: str | None) -> str | None:
    """Return a warning when ``translated`` copies the source's sentence and punctuation shape, else None."""
    if (text_type or "") not in LITERAL_TEXT_TYPES or not en_val or not translated:
        return None
    src = _PLACEHOLDER.sub(" ", en_val)
    tgt = _PLACEHOLDER.sub(" ", translated)
    if len(src.split()) < MIN_WORDS:
        return None
    src_marks = _marks(src)
    if len(src_marks) < MIN_MARKS or src_marks != _marks(tgt):
        return None
    if _sentences(src) != _sentences(tgt):
        return None
    return ("may be word for word: same sentences and the same punctuation order as the source "
            f"({len(src_marks)} marks); {text_type} text usually reads better restructured. Ask a native reviewer")
