"""``preview`` and the run it promises agree (ADR-200)."""

from __future__ import annotations

import json

import pytest

from llm_localizator.catalog import StateStore, catalog_for
from llm_localizator.catalog.state import make_entry
from llm_localizator.ops import translate as translate_op
from llm_localizator.ops.dispatch import dispatch_op
from llm_localizator.providers import NullProvider

from tests.conftest import setup_project, tagged, write_json


@pytest.fixture
def project(project_root, make_config, monkeypatch):
    setup_project(project_root, {"a": "Apple", "b": "Pear", "c": "Plum", "d": "Fig"}, existing={"d": "Figa"})
    cfg = make_config(project_root)
    state = StateStore(cfg.state_root())
    state.record("pl", "app", "d", make_entry("Fig", "m", target_value="Figa"))
    state.save("pl")
    monkeypatch.setattr(translate_op, "provider_for_locale", lambda *_a, **_k: NullProvider(handler=tagged))
    monkeypatch.setattr(translate_op, "check_ollama_model", lambda *_a, **_k: None)
    return cfg


def _run(cfg, command, **body):
    return dispatch_op(cfg, command, body, actor_role="Admin")


def _texts(cfg) -> dict:
    return json.loads((cfg.root / "messages" / "pl" / "app.json").read_text(encoding="utf-8"))


def _translate(cfg, plan_id, **more):
    return _run(cfg, "translate", preview=plan_id, inline=True, confirm=True, locales=["pl"], **more)


def test_counts_reasons_samples_and_price(project) -> None:
    out = _run(project, "preview", locales=["pl"], limit=2)
    data = out["data"]
    assert data["due"] == 3 and data["locales"] == [{"locale": "pl", "due": 3, "reasons": {"new": 3, "current": 1}}]
    assert [s["key"] for s in data["samples"]] == ["a", "b"]
    assert data["cost"]["local"] is True and data["cost"]["keys"] == 3
    assert _texts(project) == {"d": "Figa"}


def test_the_run_does_exactly_the_preview(project) -> None:
    plan = _run(project, "preview", locales=["pl"])["data"]["preview"]
    write_json(project.root / "messages" / "en" / "app.json",
               {"a": "Apple", "b": "Green pear", "c": "Plum", "d": "Fig", "e": "Late"})
    catalog = catalog_for(project)
    catalog.write("pl", "app", {"c": "Śliwka"})
    state = StateStore(project.state_root())
    state.record("pl", "app", "c", make_entry("Plum", "human", "human", target_value="Śliwka"))
    state.save("pl")

    out = _translate(project, plan)
    assert out["ok"], out
    texts = _texts(project)
    assert texts["a"] == "[xx] Apple"
    assert texts["c"] == "Śliwka" and texts["d"] == "Figa"
    assert texts["b"] in ("Pear", "Green pear") and texts["e"] == "Late"  # still the source text
    said = "\n".join(out["lines"])
    assert "pl/app.b" in said and "changed since the preview" in said and "pl/app.c" in said


def test_the_estimate_prices_only_the_preview(project) -> None:
    plan = _run(project, "preview", locales=["pl"])["data"]["preview"]
    write_json(project.root / "messages" / "en" / "app.json",
               {"a": "Apple", "b": "Pear", "c": "Plum", "d": "Fig", "e": "Late", "f": "Later"})
    assert _run(project, "estimate-cost", locales=["pl"])["data"]["keys"] == 5
    assert _run(project, "estimate-cost", preview=plan)["data"]["keys"] == 3
    assert not _run(project, "estimate-cost", preview=plan, keys=["app.a"])["ok"]
    assert not _run(project, "estimate-cost", preview="0123456789ab")["ok"]


def test_a_used_preview_has_nothing_left(project) -> None:
    plan = _run(project, "preview", locales=["pl"])["data"]["preview"]
    assert _translate(project, plan)["ok"]
    assert "nothing" in _translate(project, plan)["summary"]


@pytest.mark.parametrize("plan, more, word", [
    ("0123456789ab", {}, "no preview"), ("../../x", {}, "not a preview id"), ("0123456789ab", {"keys": ["app.a"]}, "--keys"),
])
def test_a_bad_request_is_refused(project, plan, more, word) -> None:
    out = _translate(project, plan, **more)
    assert not out["ok"] and word in out["summary"]


def test_on_request_cloud_accepts_a_preview_and_prices_only_it(project) -> None:
    project.allow_cloud, project.budget_monthly_usd, project.budget_mode = True, 5.0, "on_request"
    project.provider.kind, project.provider.model = "anthropic", "claude-haiku-5-5"
    out = _run(project, "preview", locales=["pl"])
    cost = out["data"]["cost"]
    assert cost["local"] is False and cost["keys"] == 3 and cost["max_usd"] > 0
    req = translate_op.TranslateRequest(locales=["pl"], preview=out["data"]["preview"])
    assert translate_op._cloud_block(project, req, translate_op._plan(project, req)) is None
    assert translate_op._cloud_block(project, translate_op.TranslateRequest(locales=["pl"])) is not None


def test_the_queued_run_gets_the_preview(project, monkeypatch) -> None:
    seen = {}

    def enqueue(_cfg, _job, overrides, _ns, *, locales):
        seen.update(overrides, locales=locales)
        return True, ["ok"], ["t"]

    monkeypatch.setattr(translate_op, "enqueue_namespace_jobs", enqueue)
    monkeypatch.setattr(translate_op, "should_enqueue", lambda **_k: True)
    plan = _run(project, "preview", locales=["pl"])["data"]["preview"]
    assert _run(project, "translate", preview=plan, submit=True)["ok"]
    assert seen["--preview"] == plan and seen["locales"] == ["pl"]
