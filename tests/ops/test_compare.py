"""``compare``: same strings, several models, side by side, with a cost estimate (ADR-187)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from llm_localizator.ops import compare as cmp
from llm_localizator.ops.compare import CompareRequest, model_kind, op_compare
from llm_localizator.projects.config import CONFIG_FILENAME, load_config

CONFIG = """
[project]
name = "cmpdemo"
data_home = "project"

[catalog]
format = "json-flat"
path = "locales/{locale}.json"

[locales]
targets = ["pl"]

[locales.models]
default = "claude-haiku-5-5"

[provider]
kind = "anthropic"

[privacy]
allow_cloud = true

[budget]
monthly_usd = 5
"""


@pytest.fixture()
def cfg(tmp_path: Path):
    (tmp_path / "locales").mkdir()
    source = {f"k{i:02d}": f"Save file number {i}" for i in range(20)}
    (tmp_path / "locales" / "en.json").write_text(json.dumps(source), encoding="utf-8")
    (tmp_path / "locales" / "pl.json").write_text("{}", encoding="utf-8")
    (tmp_path / CONFIG_FILENAME).write_text(CONFIG, encoding="utf-8")
    return load_config(tmp_path / CONFIG_FILENAME)


def test_model_kind() -> None:
    assert model_kind("claude-sonnet-5-5") == "anthropic"
    assert model_kind("gpt-6-astra") == "openai"
    assert model_kind("deepseek-v4-flash") == "deepseek"
    assert model_kind("qwen2.5:14b") == "ollama"
    assert model_kind("translategemma:4b") == "ollama"


def test_dry_run_samples_evenly_and_prices_each_model(cfg) -> None:
    res = op_compare(cfg, CompareRequest(models=["claude-haiku-5-5", "qwen2.5:14b"], limit=4, dry_run=True))
    assert res.ok, res.lines
    assert len(res.data["keys"]) == 4 and len(set(res.data["keys"])) == 4
    cloud, local = res.data["models"]
    assert cloud["kind"] == "anthropic" and cloud["cost_usd"] > 0
    assert local["kind"] == "ollama" and local["cost_usd"] == 0
    assert any("free (local)" in line for line in res.lines)


def test_too_many_models_and_unknown_locale_fail(cfg) -> None:
    assert not op_compare(cfg, CompareRequest(models=[f"m{i}:1b" for i in range(6)], dry_run=True)).ok
    assert not op_compare(cfg, CompareRequest(locale="xx", dry_run=True)).ok


def test_run_shows_each_model_and_marks_rejected_output(cfg, monkeypatch, tmp_path: Path) -> None:
    import llm_localizator.pipeline.scoring as scoring
    import llm_localizator.pipeline.translate as translate

    def fake_translate(provider, payload, language, locale, model, *a, **k):
        return None if model == "bad:1b" else f"[{model}] {payload.source}"

    monkeypatch.setattr(cmp, "_provider", lambda cfg, kind: SimpleNamespace(kind=kind))
    monkeypatch.setattr(translate, "_translate_payload", fake_translate)
    monkeypatch.setattr(scoring, "score_candidate", lambda *a, **k: SimpleNamespace(score=0.9, signals=[]))
    out = tmp_path / "cmp.html"
    res = op_compare(cfg, CompareRequest(models=["good:1b", "bad:1b"], keys=["messages.k01"], html_out=str(out)))
    assert res.ok, res.lines
    good, bad = res.data["models"]
    assert good["results"][0]["text"].startswith("[good:1b]")
    assert bad["results"][0]["text"] is None
    assert bad["results"][0]["signals"] == ["rejected by the validators"]
    page = out.read_text(encoding="utf-8")
    assert "good:1b" in page and "rejected by the validators" in page and "free (local)" in page


def test_cloud_model_without_budget_is_reported_unavailable(cfg, monkeypatch) -> None:
    from llm_localizator.providers import ProviderError

    def refuse(cfg, kind):
        raise ProviderError("anthropic is not available")

    monkeypatch.setattr(cmp, "_provider", refuse)
    res = op_compare(cfg, CompareRequest(models=["claude-haiku-5-5"], limit=1))
    assert res.ok
    assert "not available" in res.data["models"][0]["error"]
