"""Code health step 5, C10-C12: glossary names, plural forms, Polish checks and ICU apostrophes."""

from __future__ import annotations

import gettext

import pytest

from llm_localizator.core.cldr import required_plural_categories
from llm_localizator.core.icu import extract_placeholders, quoted_placeholders, top_level_brace_spans
from llm_localizator.core.locales import all_profiles, profile
from llm_localizator.core.normalize import normalize_candidate
from llm_localizator.core.plural import cldr_categories, plural_category
from llm_localizator.core.plurals import gettext_slot_order, nplurals_from_header
from llm_localizator.core.standards import get_standard
from llm_localizator.core.validate import (
    check_locale_grammar, glossary_violations, validate_translation, validate_translation_detailed,
)

_NAMES = {"doNotTranslate": ["GitHub", "Go", "Pass"], "terms": {}}


# --- C10: a protected name with a particle or an ending

@pytest.mark.parametrize("locale, text", [
    ("ko", "GitHub에서 열기"), ("ar", "افتح في وGitHub"), ("fi", "Avaa GitHubissa"), ("fi", "Avaa GitHub:ssa"),
    ("hu", "Megnyitás a GitHubban"), ("tr", "GitHub'da aç"), ("pl", "Otwórz w GitHubie"), ("de", "GitHubs Seite öffnen"),
    ("ru", "Открыть в GitHub"), ("ja", "GitHubで開く"),
])
def test_c10_a_name_with_an_ending_is_still_there(locale, text) -> None:
    assert not glossary_violations("Open in GitHub", text, _NAMES, locale)


@pytest.mark.parametrize("locale, source, text", [
    ("ko", "Open in GitHub", "깃허브에서 열기"), ("fi", "Open in GitHub", "Avaa GitHubissamme"),
    ("fi", "Written in Go", "Hae Googlesta"), ("de", "Your Pass", "Ihr Passwort"), ("pl", "Open in GitHub", "Otwórz MyGitHub"),
])
def test_c10_another_word_is_not_the_name(locale, source, text) -> None:
    assert [i.kind for i in glossary_violations(source, text, _NAMES, locale)] == ["missing-dnt"]


# --- C11: plural forms

@pytest.mark.parametrize("item", all_profiles(), ids=lambda p: p.code)
def test_c11_every_language_has_the_cldr_forms(item) -> None:
    assert set(item.plural_categories) == set(cldr_categories(item.code))
    used = {plural_category(item.code, n) for n in (*range(201), 0.5, 1.5, 2.1, 5.25)}
    assert used == set(item.plural_categories)


@pytest.mark.parametrize("item", [p for p in all_profiles() if p.gettext_plural_forms], ids=lambda p: p.code)
def test_c11_the_gettext_rule_puts_each_number_in_its_form(item) -> None:
    header = item.gettext_plural_forms
    pick = gettext.c2py(header.split("plural=", 1)[1].rstrip(";"))
    order = gettext_slot_order(item.code, nplurals_from_header(header))
    wrong = [n for n in range(201) if order[pick(n)] != plural_category(item.code, n)]
    # Turkish files use "n > 1" everywhere; both forms read the same after a number.
    assert wrong == ([0] if item.code == "tr" else [])


@pytest.mark.parametrize("locale, forms", [
    ("he", {"one", "two", "other"}), ("sr", {"one", "few", "other"}), ("bs", {"one", "few", "other"}),
    ("be", {"one", "few", "many", "other"}), ("lt", {"one", "few", "many", "other"}), ("lv", {"zero", "one", "other"}),
    ("ga", {"one", "two", "few", "many", "other"}), ("cy", {"zero", "one", "two", "few", "many", "other"}),
    ("mt", {"one", "two", "few", "many", "other"}), ("km", {"other"}), ("sr-Latn-RS", {"one", "few", "other"}),
])
def test_c11_required_forms(locale, forms) -> None:
    assert required_plural_categories(locale) == forms


@pytest.mark.parametrize("locale, n, category", [
    ("he", 20, "other"), ("is", 21, "one"), ("da", 1.5, "one"), ("hr", 2.1, "one"), ("lt", 11, "other"), ("lt", 1.5, "many"),
    ("lv", 0, "zero"), ("lv", 21, "one"), ("cy", 6, "many"), ("ga", 7, "many"), ("br", 71, "other"), ("fr", 1_000_000, "other"),
    ("pt-PT", 0, "other"), ("pt-BR", 0, "one"), ("pt-AO", 0, "other"),
])
def test_c11_numbers(locale, n, category) -> None:
    assert plural_category(locale, n) == category


def test_c11_correct_hebrew_plural_is_accepted_and_old_files_keep_their_forms() -> None:
    source = "{n, plural, one {# file} other {# files}}"
    text = "{n, plural, one {קובץ אחד} two {שני קבצים} other {# קבצים}}"
    assert validate_translation(source, text, "he", {})[0]
    assert gettext_slot_order("he", 4) == ["one", "two", "many", "other"]
    assert gettext_slot_order("he", 3) == ["one", "two", "other"]
    assert gettext_slot_order("lv", 3) == gettext_slot_order("lv") == ["one", "other", "zero"]


def test_c11_serbian_alphabets() -> None:
    assert profile("sr").script == "cyrillic" and profile("sr-Latn").script == "latin"


@pytest.mark.parametrize("text", [
    "5 dni", "Ważne przez 14 dni", "2,5 minuty", "1.5 godziny", "Stolik 2 przy oknie", "0,2 pracy", "godzina 2 nocy",
    "ponad 2 tysięcy", "122 pliki", "Wersja 2.5 modele", "Numer 3 trzy",
])
def test_c11_correct_polish_is_not_flagged(text) -> None:
    assert check_locale_grammar(text, "pl") is None


@pytest.mark.parametrize("text", ["112 pliki", "21 pliki", "105 punkty", "Kilka pliki", "3 członkowie", "4 pracownicy"])
def test_c11_wrong_polish_is_still_flagged(text) -> None:
    assert check_locale_grammar(text, "pl")


# --- C12: ICU apostrophes

def test_c12_an_apostrophe_before_a_brace_quotes_it() -> None:
    assert quoted_placeholders("Le nom d'{name} est pris") == {"name"}
    assert quoted_placeholders("L''{name} est là, c'est tout") == set()
    assert quoted_placeholders("d'{a}' et {b}") == {"a"}
    assert quoted_placeholders("It's {name}") == set()


def test_c12_model_output_gets_a_typographic_apostrophe() -> None:
    assert normalize_candidate("Name of {name}", "Nom d'{name}", "fr") == ("Nom d’{name}", ["apostrophe"])
    for same in ("L''{name}", "Le '{name}' est là", "'nom'{name}", "C'est {name}"):
        assert normalize_candidate("It {name}", same, "fr")[0] == same


def test_c12_stored_text_is_reported() -> None:
    def codes(source: str, text: str, standard: str = "icu") -> list[str]:
        _ok, found = validate_translation_detailed(source, text, "fr", {}, standard=get_standard(standard))
        return [f.id for f in found]

    assert "V55" in codes("Name of {name}", "Nom d'{name}")
    assert "V55" not in codes("Name of {name}", "Nom d''{name}")
    assert "V55" not in codes("File '{name}'", "Fichier '{name}'")   # the source prints the braces too
    assert "V55" not in codes("Name of {name}", "Nom d'{name}", "brace")


def test_c12_a_quoted_brace_is_not_a_syntax_error() -> None:
    icu = get_standard("icu")
    assert icu.syntax_error("Use '{' to open {name}") is None
    assert icu.syntax_error("Use { to open {name}")
    assert top_level_brace_spans("Use '{' to open {name}") == ["{name}"]
    assert extract_placeholders("Use '{' to open {name}") == {"name"}


# --- files and texts made before the CLDR table

@pytest.mark.parametrize("locale", ["km", "lo", "my", "ms", "vi", "ja", "cy", "lv", "lt", "sr", "mt", "he", "pl"])
def test_c11_a_two_form_file_holds_one_and_other(locale) -> None:
    """Many tools write ``nplurals=2; plural=(n != 1);`` for every language."""
    assert gettext_slot_order(locale, 2) == ["one", "other"]


@pytest.mark.parametrize("locale, text", [
    ("he", "{n, plural, one {קובץ} two {שני קבצים} many {# קבצים} other {# קבצים}}"),
    ("km", "{n, plural, one {# ឯកសារ} other {# ឯកសារ}}"),
])
def test_c11_a_text_with_a_form_too_many_stays_valid(locale, text) -> None:
    assert validate_translation("{n, plural, one {# file} other {# files}}", text, locale, {})[0]
