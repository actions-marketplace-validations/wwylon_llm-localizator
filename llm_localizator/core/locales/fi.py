"""Finnish."""

from __future__ import annotations

from .base import LocaleProfile

PROFILE = LocaleProfile(
    code="fi",
    name="Finnish",
    stopwords=frozenset("ja ei on että tai ovat tämä kun jos myös vain sekä voit".split()),
    letters="äöå",
    name_ending=5,
    expansion_band=(1.2, 1.7),
    hyphenate=True,
    decimal_mark=",",
    typography_prompt="Use ” ” (the same closing mark on both sides) for quotation marks.",
)
