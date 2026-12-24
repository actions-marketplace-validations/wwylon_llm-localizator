"""Lithuanian."""

from __future__ import annotations

from .base import LocaleProfile

PROFILE = LocaleProfile(
    code="lt",
    name="Lithuanian",
    name_ending=4,
    letters="ąčęėįšųūž",
    plural_categories=("one", "few", "many", "other"),  # many: fractions
    plural_example="{n, plural, one {# failas} few {# failai} many {# failo} other {# failų}}",
    gettext_plural_forms=(
        "nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && (n%100<10 || n%100>=20) ? 1 : 2);"
    ),
    expansion_band=(1.0, 1.4),
    decimal_mark=",",
    english_word_collisions=frozenset({"to"}),
    typography_prompt="Use „ “ for quotation marks.",
)
