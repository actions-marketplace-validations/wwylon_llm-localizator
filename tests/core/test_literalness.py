"""V54 mirrored-structure hint (ADR-191). Pure."""

from __future__ import annotations

import json

from llm_localizator.core.literalness import check_mirrored_structure
from llm_localizator.core.validate import validate_translation_detailed

SRC = "Find every text, in every file: buttons, menus and errors, then send it for review."
MIRROR = "Znajdz kazdy tekst, w kazdym pliku: przyciski, menu i bledy, potem wyslij go do przegladu."
REWRITE = "Kazdy tekst w kazdym pliku, od przyciskow po bledy, trafia do przegladu."


def test_mirrored_marketing_text_is_flagged() -> None:
    assert "word for word" in check_mirrored_structure(SRC, MIRROR, "marketing")


def test_restructured_text_is_not_flagged() -> None:
    assert check_mirrored_structure(SRC, REWRITE, "marketing") is None


def test_only_marketing_and_docs() -> None:
    for kind in ("ui", "legal", None, ""):
        assert check_mirrored_structure(SRC, MIRROR, kind) is None
    assert check_mirrored_structure(SRC, MIRROR, "docs")


def test_short_or_unpunctuated_text_is_ignored() -> None:
    assert check_mirrored_structure("Save, close, quit.", "Zapisz, zamknij, wyjdz.", "marketing") is None
    plain = "Find every text in every file and send it for review by a person who knows the language well."
    assert check_mirrored_structure(plain, plain.upper(), "marketing") is None


def test_default_validate_run_reports_v54(project_root, make_config) -> None:
    from llm_localizator.ops.types import ValidateRequest
    from llm_localizator.ops.validate import op_validate

    from tests.pipeline.test_translate import setup_project

    setup_project(project_root, {"pitch": SRC}, existing={"pitch": MIRROR})
    tagged = make_config(project_root, namespace_types={"app": "marketing"})
    result = op_validate(tagged, ValidateRequest(locales=["pl"], detail="full"))
    assert "V54" in json.dumps(result.to_dict())
    plain = make_config(project_root)
    assert "V54" not in json.dumps(op_validate(plain, ValidateRequest(locales=["pl"], detail="full")).to_dict())


def test_validate_adds_v54_only_with_a_text_type() -> None:
    _, with_type = validate_translation_detailed(SRC, MIRROR, "pl", {}, text_type="marketing")
    _, without = validate_translation_detailed(SRC, MIRROR, "pl", {})
    assert any(f.id == "V54" and f.severity == "warning" for f in with_type)
    assert not any(f.id == "V54" for f in without)
