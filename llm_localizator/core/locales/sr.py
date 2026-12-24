"""Serbian."""

from __future__ import annotations

from dataclasses import replace

from .base import LocaleProfile

PROFILE = LocaleProfile(
    code="sr",
    name="Serbian",
    script="cyrillic",
    letters="абвгдђежзијклљмнњопрстћуфхцчџш",
    plural_categories=("one", "few", "other"),
    plural_example="{n, plural, one {# фајл} few {# фајла} other {# фајлова}}",
    gettext_plural_forms="nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);",
    expansion_band=(1.0, 1.4),
    decimal_mark=",",
    typography_prompt="Use „ “ for quotation marks.",
)

#: Serbian is written in both alphabets; ``sr`` alone means Cyrillic, as in CLDR.
VARIANTS = {
    "sr-Latn": replace(
        PROFILE,
        code="sr-Latn",
        name="Serbian (Latin)",
        script="latin",
        letters="čćđšž",
        name_ending=3,
        plural_example="{n, plural, one {# fajl} few {# fajla} other {# fajlova}}",
        english_word_collisions=frozenset({"a", "to"}),
    ),
}
