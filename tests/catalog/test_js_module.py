"""The js-module adapter: ``web/locales/<locale>.js`` catalogues."""

from __future__ import annotations

from pathlib import Path

import pytest

from llm_localizator.catalog import build_catalog
from llm_localizator.catalog.js_module import JsModuleCatalog

SRC = """// Auto-extracted UI catalogue (xx). Edit carefully.
export default {
  accuracy: "Accuracy",
  ad_cov: (p, i, n) => `${p} packs · ${i} questions · ${n} never answered`,
  // --- a section comment
  cp_days: ["M", "T", "W"],
  case_ctHud: { Brain: "CT · brain\\nW 80 · L 40", Bone: "CT · bone" },
  cr_plural: (n) => `${n === 1 ? "marker" : "markers"} placed`,
  quote: "Say \\"hi\\"",
  badgeNum: 3,
};
"""


def _write(tmp_path: Path, text: str = SRC) -> JsModuleCatalog:
    (tmp_path / "xx.js").write_text(text, encoding="utf-8")
    return JsModuleCatalog(tmp_path, "{locale}.js", "en")


def test_loads_strings_leaves_and_exposed_functions(tmp_path: Path) -> None:
    cat = _write(tmp_path)
    got = cat.load("xx")
    assert got["accuracy"] == "Accuracy"
    assert got["ad_cov"] == "{p} packs · {i} questions · {n} never answered"
    assert got["cp_days.0"] == "M"
    assert got["case_ctHud.Brain"] == "CT · brain\nW 80 · L 40"
    assert got["quote"] == 'Say "hi"'


def test_plural_ternaries_and_numbers_are_not_exposed(tmp_path: Path) -> None:
    got = _write(tmp_path).load("xx")
    assert "cr_plural" not in got
    assert "badgeNum" not in got


def test_unchanged_save_keeps_every_untouched_entry(tmp_path: Path) -> None:
    cat = _write(tmp_path)
    cat.save("xx", None, cat.load("xx"))
    text = (tmp_path / "xx.js").read_text(encoding="utf-8")
    assert "cr_plural: (n) => `${n === 1 ? \"marker\" : \"markers\"} placed`," in text
    assert "badgeNum: 3," in text
    assert cat.load("xx") == _write(tmp_path).load("xx")


def test_translated_strings_and_placeholders_are_written_back(tmp_path: Path) -> None:
    cat = _write(tmp_path)
    msgs = cat.load("xx")
    msgs["accuracy"] = "Trefność"
    msgs["ad_cov"] = "{p} pakietów · {i} pytań · {n} bez odpowiedzi"
    cat.save("xx", None, msgs)
    text = (tmp_path / "xx.js").read_text(encoding="utf-8")
    assert 'accuracy: "Trefność"' in text
    assert "ad_cov: (p, i, n) => `${p} pakietów · ${i} pytań · ${n} bez odpowiedzi`," in text
    reloaded = cat.load("xx")
    assert reloaded["ad_cov"] == "{p} pakietów · {i} pytań · {n} bez odpowiedzi"


def test_a_placeholder_that_is_not_a_parameter_keeps_the_source(tmp_path: Path) -> None:
    cat = _write(tmp_path)
    msgs = cat.load("xx")
    msgs["ad_cov"] = "{p} pakietów · {zz}"
    cat.save("xx", None, msgs)
    text = (tmp_path / "xx.js").read_text(encoding="utf-8")
    assert "ad_cov: (p, i, n) => `${p} packs" in text


def test_nested_leaf_is_written_back_and_keeps_its_sibling(tmp_path: Path) -> None:
    cat = _write(tmp_path)
    msgs = cat.load("xx")
    msgs["case_ctHud.Brain"] = "TK · mózg"
    cat.save("xx", None, msgs)
    reloaded = cat.load("xx")
    assert reloaded["case_ctHud.Brain"] == "TK · mózg"
    assert reloaded["case_ctHud.Bone"] == "CT · bone"


def test_removed_key_is_dropped_and_new_key_is_added(tmp_path: Path) -> None:
    cat = _write(tmp_path)
    msgs = cat.load("xx")
    del msgs["quote"]
    msgs["brand_new"] = "Nowy"
    cat.save("xx", None, msgs)
    text = (tmp_path / "xx.js").read_text(encoding="utf-8")
    assert "quote:" not in text
    assert 'brand_new: "Nowy",' in text
    assert "badgeNum: 3," in text  # not translatable, kept


def test_comments_are_kept_with_the_entry_after_them(tmp_path: Path) -> None:
    cat = _write(tmp_path)
    cat.save("xx", None, cat.load("xx"))
    text = (tmp_path / "xx.js").read_text(encoding="utf-8")
    assert text.startswith("// Auto-extracted UI catalogue (xx). Edit carefully.")
    assert "  // --- a section comment\n  cp_days" in text


def test_the_file_still_parses_as_javascript_when_rewritten(tmp_path: Path) -> None:
    cat = _write(tmp_path)
    msgs = cat.load("xx")
    msgs["cp_days.1"] = "Wt"
    cat.save("xx", None, msgs)
    assert cat.load("xx")["cp_days.1"] == "Wt"


def test_a_file_without_a_default_export_is_refused(tmp_path: Path) -> None:
    cat = _write(tmp_path, "export const x = { a: 'b' };\n")
    with pytest.raises(ValueError, match="export default"):
        cat.load("xx")


def test_registered_as_a_format_name(tmp_path: Path) -> None:
    cat = build_catalog("js-module", tmp_path, "web/locales/{locale}.js", "en")
    assert isinstance(cat, JsModuleCatalog)
    assert cat.namespaces() == [""]


SOURCE_SHAPES = """export default {
  save: "Save",
  n: (n) => `${n} cards`,
  one: n => `${n} left`,
  hud: { bone: "Bone", count: (n, m) => `${n} of ${m}`, deep: { a: "A" } },
  days: ["M", "T"],
};
"""


def _pair(tmp_path: Path, target: str | None) -> JsModuleCatalog:
    (tmp_path / "en.js").write_text(SOURCE_SHAPES, encoding="utf-8")
    if target is not None:
        (tmp_path / "xx.js").write_text(target, encoding="utf-8")
    return JsModuleCatalog(tmp_path, "{locale}.js", "en")


@pytest.mark.parametrize("target", [None, "export default {\n};\n", "export default {\n  hud: { bone: \"K\" },\n  days: [\"P\"],\n};\n"])
def test_new_entries_get_the_shape_of_the_source(tmp_path: Path, target: str | None) -> None:
    """med_quiz 2026-12-22 (F-025): 109 of 109 new function texts were written as strings."""
    cat = _pair(tmp_path, target)
    cat.write("xx", None, {"n": "{n} kart", "hud.count": "{n} z {m}", "days.1": "W"})
    text = (tmp_path / "xx.js").read_text(encoding="utf-8")
    assert "n: (n) => `${n} kart`," in text
    assert "one: n => `${n} left`," in text  # not translated yet: the source text, still a function
    assert "count: (n, m) => `${n} z ${m}`" in text
    assert '"hud.' not in text and '"days.' not in text  # nested stays nested
    assert set(cat.load("xx")) == set(cat.load("en"))
    assert cat.load("xx")["days.1"] == "W"


def test_a_function_stored_as_a_string_is_repaired(tmp_path: Path) -> None:
    cat = _pair(tmp_path, 'export default {\n  save: "Zapisz",\n  n: "{n} kart",\n};\n')
    cat.write("xx", None, {})
    text = (tmp_path / "xx.js").read_text(encoding="utf-8")
    assert "n: (n) => `${n} kart`," in text
    assert 'save: "Zapisz",' in text


def test_a_new_function_text_that_cannot_be_a_template_keeps_the_source_function(tmp_path: Path) -> None:
    cat = _pair(tmp_path, None)
    cat.write("xx", None, {"n": "{other} kart"})
    assert "n: (n) => `${n} cards`," in (tmp_path / "xx.js").read_text(encoding="utf-8")
