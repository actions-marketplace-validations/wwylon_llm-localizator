"""Belarusian."""

from __future__ import annotations

from .base import LocaleProfile

PROFILE = LocaleProfile(
    code="be",
    name="Belarusian",
    script="cyrillic",
    letters="абвгдеёжзійклмнопрстуўфхцчшыьэюя",
    plural_categories=("one", "few", "many", "other"),
    plural_example="{n, plural, one {# файл} few {# файлы} many {# файлаў} other {# файла}}",
    gettext_plural_forms="nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);",
    expansion_band=(1.0, 1.4),
    decimal_mark=",",
    typography_prompt="Use « » for quotation marks.",
)
