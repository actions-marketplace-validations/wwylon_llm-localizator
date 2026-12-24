"""A run records its score, coverage and cost; two runs can be put side by side (ADR-203)."""

from __future__ import annotations

import json

import pytest

from llm_localizator.catalog import ScoreStore, catalog_for
from llm_localizator.catalog.budget import BudgetStore
from llm_localizator.ops.dispatch import dispatch_op
from llm_localizator.pipeline.run_manifest import RunManifest, iter_run_records
from llm_localizator.pipeline.run_outcome import finish_record
from llm_localizator.pipeline.translate import run_translation
from llm_localizator.providers import NullProvider

from tests.conftest import setup_project, tagged


@pytest.fixture
def cfg(project_root, make_config):
    setup_project(project_root, {"a": "Apple", "b": "New pear", "c": "Plum"})
    return make_config(project_root, targets=["pl", "de"])


def _run(cfg, *keys, locale="pl", **more):
    run_translation(cfg, catalog_for(cfg), NullProvider(handler=tagged), locales=[locale],
                    only_keys={locale: set(keys)} if keys else None,
                    ignore_min_keys=True, report=lambda _m: None, **more)
    return iter_run_records(cfg.state_root())[0]


def _compare(cfg, *runs):
    return dispatch_op(cfg, "analytics", {"compare": list(runs)}, actor_role="Admin")


def _figures(result) -> dict:
    return {row["name"]: (row["a"], row["b"]) for row in result["data"]["compare"]["figures"]}


def test_a_run_records_its_outcome(cfg) -> None:
    first = _run(cfg, "app.a", "app.b")["outcome"]
    assert first["coverage"] == {"pl": {"total": 3, "done": 2}}
    assert first["cost"] == {"usd": 0.0, "unknown_calls": 0}
    rows = [ScoreStore(cfg.scores_root()).get("pl", "app", key)["quality_score"] for key in "ab"]
    assert first["score"]["texts"] == first["score"]["scored"] == 2
    assert first["score"]["mean"] == pytest.approx(sum(rows) / 2, abs=1e-4) and first["score"]["scorers"]
    second = _run(cfg)["outcome"]
    assert second["coverage"]["pl"]["done"] == 3 and second["score"]["texts"] == 1  # only the text it wrote


def test_cost_is_what_was_spent_during_the_run(cfg) -> None:
    store = BudgetStore(cfg.budget_root())
    store.record(5.0, locale="pl", model="m")
    manifest = RunManifest.start(command="review", locales=["pl"])
    store.record(0.25, locale="pl", model="m")
    store.record_unknown(locale="pl", model="m", count=2)
    manifest.finish(processed=1)
    finish_record(cfg, manifest)
    saved = json.loads((cfg.state_root() / "_runs" / f"{manifest.run_id}.json").read_text(encoding="utf-8"))
    assert saved["outcome"]["cost"] == {"usd": 0.25, "unknown_calls": 2}
    assert "spent_before" not in saved and "_t0" not in saved


def test_compare_two_runs(cfg) -> None:
    a, b = _run(cfg, "app.a"), _run(cfg)
    result = _compare(cfg, a["run_id"], b["run_id"][:8])
    assert result["ok"] and _figures(result)["written"] == (1, 2)
    assert _figures(result)["coverage"] == (pytest.approx(1 / 3), 1.0)
    assert dispatch_op(cfg, "analytics", {"compare": f"{a['run_id']}, {b['run_id']}"}, actor_role="Admin")["ok"]
    assert not any("different" in note["text"] for note in result["data"]["compare"]["notes"])


def test_an_old_run_shows_not_recorded(cfg) -> None:
    old = _run(cfg, "app.a")
    path = cfg.state_root() / "_runs" / f"{old['run_id']}.json"
    row = json.loads(path.read_text(encoding="utf-8"))
    del row["outcome"]
    path.write_text(json.dumps(row), encoding="utf-8")
    new = _run(cfg, "app.a", locale="de")
    result = _compare(cfg, old["run_id"], new["run_id"])
    cells = {r["name"]: r["a_text"] for r in result["data"]["compare"]["figures"]}
    assert cells["score"] == cells["cost_usd"] == cells["coverage"] == "not recorded" and cells["written"] == "1"
    notes = " ".join(note["text"] for note in result["data"]["compare"]["notes"])
    assert "older run" in notes and "different languages" in notes


def test_runs_that_do_not_exist(cfg) -> None:
    assert "no run starts" in _compare(cfg, "nope", "last")["summary"]
    _run(cfg)
    assert "no previous run" in _compare(cfg, "last", "previous")["summary"]
    assert _compare(cfg, "last")["exit_code"] == 64


def test_a_broken_outcome_does_not_lose_the_record(cfg, monkeypatch) -> None:
    def broken(*_a):
        raise ValueError("no")

    monkeypatch.setattr("llm_localizator.pipeline.run_outcome._coverage", broken)
    row = _run(cfg)
    assert row["outcome"] == {} and "outcome not recorded" in row["notes"][-1] and row["metrics"]["written"] == 3
