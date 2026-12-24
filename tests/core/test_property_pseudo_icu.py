"""Property tests (hypothesis): pseudo text and the JSON catalogue keep their invariants for any input."""

from __future__ import annotations

import re
import tempfile
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from llm_localizator.catalog import build_catalog
from llm_localizator.core.source_quality import pseudo_text

# Text pieces that stress braces, markup, bidi marks and quoting. No ICU syntax here: that is generated below.
PIECES = st.sampled_from([
    "Save", "file", "{name}", "{count}", "%s", "<b>", "</b>", "'", '"', "\\",
    chr(0x202B), chr(0x2067), "😀", "日本語", "مرحبا", " ", "  ", "\n",
])
PLAIN = st.lists(PIECES, min_size=1, max_size=8).map("".join)
ICU = st.builds(
    lambda a, b: "{n, plural, one {# " + a + "} other {# " + b + "}}",
    st.sampled_from(["file", "item", "Datei"]), st.sampled_from(["files", "items", "Dateien"]),
)
SIMPLE = re.compile(r"\{\w+\}|%s|</?b>")


@settings(max_examples=150, suppress_health_check=[HealthCheck.too_slow])
@given(PLAIN)
def test_frame_styles_never_change_the_text(value: str) -> None:
    assert pseudo_text(value, {"%s"}, style="brackets") == "⟦" + value + "⟧"
    assert pseudo_text(value, {"%s"}, style="rtl") == chr(0x202B) + value + chr(0x202C)


@settings(max_examples=150, suppress_health_check=[HealthCheck.too_slow])
@given(PLAIN, ICU)
def test_xxxx_keeps_placeholders_tags_and_icu_keywords(plain: str, icu: str) -> None:
    value = plain + " " + icu
    out = pseudo_text(value, {"%s"}, style="xxxx")
    assert SIMPLE.findall(out) == SIMPLE.findall(value)
    assert "{n, plural, one {# " in out and "} other {# " in out
    # Every ASCII letter outside placeholders, tags and the ICU keywords became an X.
    stripped = SIMPLE.sub("", out)
    for keyword in ("{n, plural, one {", "} other {"):
        stripped = stripped.replace(keyword, "")
    assert not re.search(r"[a-wy-zA-WY-Z]", stripped)


@pytest.mark.slow
@pytest.mark.parametrize("fmt, template", [("json-flat", "{locale}.json")])
@settings(max_examples=60, deadline=None)
@given(data=st.dictionaries(
    st.from_regex(r"[a-z]{1,6}", fullmatch=True),
    st.text(st.characters(blacklist_categories=("Cs", "Cc")), max_size=30),
    min_size=1, max_size=6,
))
def test_json_catalogue_save_load_cycle(data: dict[str, str], fmt: str, template: str) -> None:
    with tempfile.TemporaryDirectory() as raw:
        folder = Path(raw)
        cat = build_catalog(fmt, folder, template, "en")
        cat.save("pl", None, data)
        assert cat.load("pl") == data
