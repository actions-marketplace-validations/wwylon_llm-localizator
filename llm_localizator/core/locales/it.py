"""Italian."""

from __future__ import annotations

from .base import LocaleProfile

PROFILE = LocaleProfile(
    code="it",
    name="Italian",
    stopwords=frozenset("il di che per con non una sono gli della nel più questo senza le la in a est sud del o al i e mai solo".split()),
    letters="àèéìíîòóùú",
    gettext_plural_forms="nplurals=2; plural=(n != 1);",
    gettext_three_slots=("one", "many", "other"),  # "many": 1 000 000
    decimal_mark=",",
    english_word_collisions=frozenset({"a", "in"}),
)
