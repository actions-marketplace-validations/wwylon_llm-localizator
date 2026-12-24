"""Burmese."""

from __future__ import annotations

from .base import LocaleProfile

PROFILE = LocaleProfile(
    code="my",
    name="Burmese",
    script="myanmar",
    segmented=False,
    plural_categories=("other",),
    gettext_plural_forms="nplurals=1; plural=0;",
    typography_prompt="No spaces between words. Use ။ for the sentence end.",
)
