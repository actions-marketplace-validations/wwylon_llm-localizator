"""Welsh."""

from __future__ import annotations

from .base import LocaleProfile

PROFILE = LocaleProfile(
    code="cy",
    name="Welsh",
    plural_categories=("zero", "one", "two", "few", "many", "other"),
    plural_example=(
        "{n, plural, zero {# ffeil} one {# ffeil} two {# ffeil} few {# ffeil} many {# ffeil} other {# ffeil}}"
    ),
    gettext_plural_forms=(
        "nplurals=6; plural=(n==0 ? 0 : n==1 ? 1 : n==2 ? 2 : n==3 ? 3 : n==6 ? 4 : 5);"
    ),
    expansion_band=(1.0, 1.4),
    decimal_mark=".",
    english_word_collisions=frozenset({"a", "am", "i", "is"}),
)
