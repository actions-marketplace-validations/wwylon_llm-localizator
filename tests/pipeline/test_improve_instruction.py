"""Reviewer instruction for an improve pass (ADR-189) and the per-run spending limit (ADR-190). No network."""

from __future__ import annotations

import json

from llm_localizator.catalog import ScoreStore
from llm_localizator.ops.cloud_gate import cloud_gate, run_cap_message
from llm_localizator.ops.estimate_cost import op_estimate_cost
from llm_localizator.ops.types import EstimateCostRequest
from llm_localizator.pipeline.improve import clean_instruction, run_improve, with_instruction
from llm_localizator.projects.config import ProviderConfig
from llm_localizator.providers import CompletionRequest, NullProvider

from ..conftest import setup_project

SRC = {"a": "Save one"}
BAD = {"a": "Zly a"}


def _handler(seen: list[str]):
    def handler(request: CompletionRequest) -> str:
        seen.append(request.prompt)
        if "back to English" in request.prompt:
            return "Save one"
        return "Zapisz jeden"
    return handler


def _setup(root, make_config, make_catalog):
    setup_project(root, SRC, existing=BAD)
    cfg = make_config(root, scores_dir=root / ".llm-scores", history_dir=root / ".llm-history",
                      quality_threshold=0.5, improve_model="testmodel")
    scores = ScoreStore(cfg.scores_dir)
    scores.record("pl", "app", "a", score=0.2, signals=[], text=BAD["a"])
    scores.save("pl")
    return cfg, make_catalog(cfg)


def test_instruction_reaches_the_prompt(project_root, make_config, make_catalog, silent) -> None:
    cfg, cat = _setup(project_root, make_config, make_catalog)
    seen: list[str] = []
    run_improve(cfg, cat, NullProvider(handler=_handler(seen)), keys=["app.a"],
                instruction="less literal, shorter", report=silent)
    writes = [p for p in seen if "back to English" not in p]
    assert writes and all("Reviewer instruction for this pass" in p for p in writes)
    assert all("less literal, shorter" in p for p in writes)


def test_no_instruction_leaves_the_prompt_alone(project_root, make_config, make_catalog, silent) -> None:
    cfg, cat = _setup(project_root, make_config, make_catalog)
    seen: list[str] = []
    run_improve(cfg, cat, NullProvider(handler=_handler(seen)), keys=["app.a"], report=silent)
    assert seen and not any("Reviewer instruction" in p for p in seen)


def test_instruction_accepts_a_candidate_that_does_not_beat_the_baseline(
    project_root, make_config, make_catalog, silent,
) -> None:
    """Both texts back-translate perfectly, so the score cannot rise: kept without, accepted with (ADR-189)."""
    seen: list[str] = []
    cfg, cat = _setup(project_root, make_config, make_catalog)
    plain = run_improve(cfg, cat, NullProvider(handler=_handler(seen)), keys=["app.a"], report=silent)
    assert plain.improved == 0 and plain.kept_previous == 1
    assert cat.load("pl", "app")["a"] == BAD["a"]
    steered = run_improve(cfg, cat, NullProvider(handler=_handler(seen)), keys=["app.a"],
                          instruction="less literal", include_rejected=True, report=silent)
    assert steered.improved == 1
    assert cat.load("pl", "app")["a"] == "Zapisz jeden"


def test_verified_named_key_is_reported_not_silently_skipped(
    project_root, make_config, make_catalog,
) -> None:
    from llm_localizator.pipeline.recording import provenance_stores

    cfg, cat = _setup(project_root, make_config, make_catalog)
    state = provenance_stores(cfg).state
    state.record("pl", "app", "a", {"status": "agent", "verified_at": "2026-12-01T00:00:00Z",
                                    "verified_by": "cursor-agent"})
    state.save("pl")
    lines: list[str] = []
    result = run_improve(cfg, cat, NullProvider(handler=_handler([])), keys=["app.a"],
                         instruction="shorter", report=lines.append)
    assert result.improved == 0
    assert any("1 named key(s) skipped" in line for line in lines)


def test_queued_instruction_survives_the_blueprint(project_root, make_config) -> None:
    import yaml

    from llm_localizator.projects.taskqueue import generate_blueprint

    setup_project(project_root, SRC)
    cfg = make_config(project_root)
    text = 'say "Zapisz": no #hashtags, keep {count}'
    blueprint = generate_blueprint(cfg, "improve", task_id="t1", extra_args={"--instruction": text},
                                   vram_overrides={"testmodel": 4.0})
    tasks = yaml.safe_load(blueprint)
    args = json.dumps(tasks)
    assert json.dumps(text)[1:-1] in args


def test_clean_instruction_is_one_short_line() -> None:
    assert clean_instruction("  less\nliteral\t ") == "less literal"
    assert clean_instruction("--keys x") == "keys x"
    assert len(clean_instruction("x" * 2000)) == 500
    assert clean_instruction(None) == ""


def test_with_instruction_keeps_the_style_head() -> None:
    assert with_instruction("formal", "") == "formal"
    head, _, extra = with_instruction("formal", "shorter").partition("\n")
    assert head == "formal" and "shorter" in extra
    head, _, extra = with_instruction("", "shorter").partition("\n")
    assert head == "" and "shorter" in extra


def _cloud(root, make_config, **overrides):
    setup_project(root, {"hello": "Hello"})
    values = dict(allow_cloud=True, budget_monthly_usd=50.0, budget_mode="dynamic",
                  provider=ProviderConfig(kind="anthropic"))
    values.update(overrides)
    return make_config(root, **values)


def test_run_cap_message() -> None:
    from types import SimpleNamespace

    assert run_cap_message(SimpleNamespace(budget_run_usd=0), "improve", 99.0) == ""
    assert run_cap_message(SimpleNamespace(budget_run_usd=1.0), "improve", 0.5) == ""
    assert "per-run limit" in run_cap_message(SimpleNamespace(budget_run_usd=1.0), "improve", 1.5)


def test_estimate_refuses_over_the_run_limit(tmp_path, make_config) -> None:
    cfg = _cloud(tmp_path, make_config, budget_run_usd=1e-9)
    result = op_estimate_cost(cfg, EstimateCostRequest(locales=["pl"]))
    assert result.ok and result.data["local"] is False
    assert result.data["allowed"] is False
    assert "per-run limit" in result.summary


def test_estimate_allows_under_the_run_limit(tmp_path, make_config) -> None:
    cfg = _cloud(tmp_path, make_config, budget_run_usd=40.0)
    assert op_estimate_cost(cfg, EstimateCostRequest(locales=["pl"])).data["allowed"] is True


def test_cloud_gate_refuses_over_the_run_limit(tmp_path, make_config) -> None:
    setup_project(tmp_path, {"hello": "Hello"}, existing={"hello": "Cześć"})
    cfg = make_config(tmp_path, allow_cloud=True, budget_monthly_usd=50.0, budget_mode="dynamic",
                      provider=ProviderConfig(kind="anthropic"), budget_run_usd=1e-9)
    blocked, hold = cloud_gate(cfg, "improve", locales=["pl"])
    assert blocked is not None and hold is None
    assert "per-run limit" in blocked.summary


def test_quote_uses_the_dearest_text_model(tmp_path, make_config) -> None:
    from llm_localizator.catalog.cloud_cost import quote_locale

    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    cheap = _cloud(tmp_path / "a", make_config, namespace_models={"app": "claude-haiku-5-5"})
    dear = _cloud(tmp_path / "b", make_config, namespace_models={"app": "claude-opus-5"})
    sources = ["Hello world, this is a sentence."] * 20
    low, _, _ = quote_locale(cheap, "pl", sources, batch_size=5)
    high, _, model = quote_locale(dear, "pl", sources, batch_size=5)
    assert model == "claude-opus-5"
    assert high.max_usd > low.max_usd
