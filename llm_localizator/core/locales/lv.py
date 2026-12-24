"""Latvian."""

from __future__ import annotations

from .base import LocaleProfile

PROFILE = LocaleProfile(
    code="lv",
    name="Latvian",
    name_ending=3,
    letters="āčēģīķļņšūž",
    plural_categories=("zero", "one", "other"),  # zero: 0, 10-20, 30, 40 …
    plural_example="{n, plural, zero {# failu} one {# fails} other {# faili}}",
    gettext_plural_forms=(
        "nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10==0 || (n%100>=11 && n%100<=19) ? 2 : 1);"
    ),
    gettext_file_slots=("one", "other", "zero"),  # Latvian .po files put the form for zero last
    expansion_band=(1.0, 1.4),
    decimal_mark=",",
)
