"""Turkish."""

from __future__ import annotations

from .base import LocaleProfile

PROFILE = LocaleProfile(
    code="tr",
    name="Turkish",
    name_ending=5,
    stopwords=frozenset("ve bir bu için ile değil olarak daha veya henüz her sonra son el".split()),
    letters="çğıöşüâîûİ",
    gettext_plural_forms="nplurals=2; plural=(n > 1);",
    expansion_band=(0.95, 1.3),
    decimal_mark=",",
)
