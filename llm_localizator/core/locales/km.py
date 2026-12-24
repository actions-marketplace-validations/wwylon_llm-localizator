"""Khmer."""

from __future__ import annotations

from .base import LocaleProfile

PROFILE = LocaleProfile(
    code="km",
    name="Khmer",
    script="khmer",
    segmented=False,
    plural_categories=("other",),
    gettext_plural_forms="nplurals=1; plural=0;",
    typography_prompt="No spaces between words. Use ។ (Khmer full stop) for sentence-end punctuation.",
)
