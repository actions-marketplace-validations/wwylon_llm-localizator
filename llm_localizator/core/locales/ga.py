"""Irish."""

from __future__ import annotations

from .base import LocaleProfile

PROFILE = LocaleProfile(
    code="ga",
    name="Irish",
    letters="áéíóú",
    plural_categories=("one", "two", "few", "many", "other"),
    plural_example="{n, plural, one {# chomhad} two {# chomhad} few {# chomhad} many {# gcomhad} other {# comhad}}",
    gettext_plural_forms=(
        "nplurals=5; plural=(n==1 ? 0 : n==2 ? 1 : n>=3 && n<=6 ? 2 : n>=7 && n<=10 ? 3 : 4);"
    ),
    expansion_band=(1.0, 1.4),
    decimal_mark=".",
    english_word_collisions=frozenset({"a", "an", "as", "do", "is"}),
)
