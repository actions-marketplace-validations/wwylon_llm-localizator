"""[text_models]: a model per kind of text (ADR-186, plan/positioning-rethink.md C1)."""

from __future__ import annotations

from pathlib import Path

import pytest

from llm_localizator.projects.config import CONFIG_FILENAME, ConfigError, load_config

BASE = """
[project]
name = "demo"

[catalog]
path = "messages/{locale}/{namespace}.json"

[locales]
targets = ["pl", "de"]

[locales.models]
default = "claude-haiku-5-5"
de = "claude-haiku-5-5"

[provider]
kind = "anthropic"

[privacy]
allow_cloud = true
"""


def _load(tmp_path: Path, extra: str = ""):
    (tmp_path / CONFIG_FILENAME).write_text(BASE + extra, encoding="utf-8")
    return load_config(tmp_path / CONFIG_FILENAME)


def test_without_text_models_nothing_changes(tmp_path: Path) -> None:
    cfg = _load(tmp_path)
    assert cfg.model_for("pl", "marketing") == "claude-haiku-5-5"
    assert cfg.text_model_for("marketing") is None


def test_namespace_and_glob_and_collection_models(tmp_path: Path) -> None:
    cfg = _load(tmp_path, """
[text_models.namespaces]
marketing = "claude-sonnet-5-5"
"legal/*" = "claude-opus-5-5"
"legal/privacy*" = "claude-fable-5-2"

[text_models.collections]
help = "claude-sonnet-5-5"
""")
    assert cfg.model_for("pl", "marketing") == "claude-sonnet-5-5"
    assert cfg.model_for("de", "marketing") == "claude-sonnet-5-5"  # wins over the locale model
    assert cfg.model_for("pl", "legal/terms") == "claude-opus-5-5"
    assert cfg.model_for("pl", "legal/privacy_eu") == "claude-fable-5-2"  # longer glob wins
    assert cfg.model_for("pl", "settings") == "claude-haiku-5-5"  # no match -> locale roster
    assert cfg.model_for("pl", collection="help") == "claude-sonnet-5-5"
    assert cfg.model_for("pl") == "claude-haiku-5-5"


@pytest.mark.parametrize("extra", [
    "[text_models]\nnamespace = {}\n",
    "[text_models.namespaces]\nmarketing = \"\"\n",
    "[text_models]\nnamespaces = \"x\"\n",
])
def test_bad_text_models_fail_loudly(tmp_path: Path, extra: str) -> None:
    with pytest.raises(ConfigError):
        _load(tmp_path, extra)


def test_a_local_tag_on_a_cloud_provider_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="text_models"):
        _load(tmp_path, '[text_models.namespaces]\nmarketing = "qwen2.5:14b"\n')


def test_documents_use_the_collection_model(tmp_path: Path) -> None:
    from llm_localizator.ops.documents import _collection_model

    (tmp_path / "help").mkdir()
    cfg = _load(tmp_path, """
[collections.help]
dir = "help"
format = "markdown"

[text_models.collections]
help = "claude-sonnet-5-5"
""")
    assert _collection_model(cfg, tmp_path / "help") == "claude-sonnet-5-5"
    assert _collection_model(cfg, tmp_path / "other") is None


def test_text_types_add_an_instruction_to_the_prompt(tmp_path: Path) -> None:
    from llm_localizator.pipeline.text_types import TEXT_TYPES, text_type_note

    cfg = _load(tmp_path, """
[text_types.namespaces]
marketing = "marketing"
"legal/*" = "legal"

[text_types.collections]
help = "docs"
""")
    assert cfg.text_type_for("marketing") == "marketing"
    assert cfg.text_type_for("legal/terms") == "legal"
    assert cfg.text_type_for(collection="help") == "docs"
    assert cfg.text_type_for("settings") is None
    assert "not word for word" in text_type_note("marketing")
    assert text_type_note(None) == ""
    assert set(TEXT_TYPES) == {"ui", "marketing", "legal", "docs"}


def test_unknown_text_type_fails(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="text_types"):
        _load(tmp_path, '[text_types.namespaces]\nmarketing = "poetry"\n')
