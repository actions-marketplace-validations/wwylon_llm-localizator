"""Bosnian."""

from __future__ import annotations

from .base import LocaleProfile

PROFILE = LocaleProfile(
    code="bs",
    name="Bosnian",
    name_ending=3,
    letters="čćđšž",
    plural_categories=("one", "few", "other"),
    plural_example="{n, plural, one {# fajl} few {# fajla} other {# fajlova}}",
    gettext_plural_forms="nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);",
    expansion_band=(1.0, 1.4),
    decimal_mark=",",
    english_word_collisions=frozenset({"a", "to"}),
    typography_prompt="Use „ ” for quotation marks.",
)
