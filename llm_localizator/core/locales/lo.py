"""Lao."""

from __future__ import annotations

from .base import LocaleProfile

PROFILE = LocaleProfile(
    code="lo",
    name="Lao",
    script="lao",
    segmented=False,
    plural_categories=("other",),
    gettext_plural_forms="nplurals=1; plural=0;",
    typography_prompt="No spaces between words.",
)
