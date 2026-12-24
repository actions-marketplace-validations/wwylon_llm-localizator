"""Hungarian."""

from __future__ import annotations

from .base import LocaleProfile

PROFILE = LocaleProfile(
    code="hu",
    name="Hungarian",
    name_ending=5,
    stopwords=frozenset("az és nem egy hogy van meg vagy csak ez még ha minden után".split()),
    letters="áéíóöőúüű",
    decimal_mark=",",
    english_word_collisions=frozenset({"a", "is"}),
    typography_prompt="Use „ ” for quotation marks.",
)
