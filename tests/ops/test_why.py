"""``why`` gives the same answer as the run (ADR-199)."""

from __future__ import annotations

import json

import pytest

from llm_localizator.catalog import StateStore, catalog_for
from llm_localizator.catalog.flags import FlagStore
from llm_localizator.catalog.history import HistoryStore, make_history_event
from llm_localizator.catalog.state import make_entry
from llm_localizator.ops.dispatch import dispatch_op
from llm_localizator.pipeline.decide import DUE, REASONS
from llm_localizator.pipeline.translate_work import collect_work

from tests.conftest import setup_project

SOURCE = {
    "fresh": "Hello", "ok": "Save", "old": "New words", "noted": "Close", "kept": "Open", "signed": "Send",
    "mine": "Home", "ask": "Rare", "brand": "Acme", "blank": " ", "found": "Search", "gone": "Print",
}
TARGET = {
    "ok": "Zapisz", "old": "Stare", "noted": "Zamknij", "kept": "Otwórz", "signed": "Wyślij", "found": "Szukaj",
}
WANT = {
    "fresh": "new", "ok": "current", "old": "source_changed", "noted": "context_changed", "kept": "locked",
    "signed": "approved", "mine": "person_due", "ask": "on_request", "brand": "skipped", "blank": "empty",
    "found": "unrecorded", "gone": "gone",
}


@pytest.fixture
def project(project_root, make_config):
    setup_project(project_root, SOURCE, existing=TARGET)
    cfg = make_config(
        project_root, skip_keys={"brand"}, places={"app:ask": "request"}, quality_tiers={"app.mine": "human"},
        flags_path=project_root / "flags.jsonl", context_dir=project_root / "context",
    )
    cfg.context_dir.mkdir(parents=True, exist_ok=True)
    (cfg.context_dir / "app.json").write_text(json.dumps({"noted": {"note": "a door"}}), encoding="utf-8")
    state = StateStore(cfg.state_dir)
    for key in ("ok", "kept", "signed", "gone"):
        state.record("pl", "app", key, make_entry(SOURCE[key], "m", target_value=TARGET.get(key, "x")))
    state.record("pl", "app", "old", make_entry("Old words", "m", target_value="Stare"))
    state.record("pl", "app", "noted", make_entry(
        "Close", "m", note="", screen="", target_value="Zamknij"))
    state.load("pl")["app.kept"]["locked"] = True
    state.load("pl")["app.signed"]["verified_at"] = "2026-01-01T00:00:00Z"
    state.save("pl")
    return cfg


def _why(cfg, key, **body):
    out = dispatch_op(cfg, "explain-skip", {"namespace": "app", "key": key, "locales": ["pl"], **body}, actor_role="Admin")
    assert out["ok"], out
    return out["data"]["answers"][0]


def test_every_case_and_the_run_agree(project) -> None:
    got = {key: _why(project, key) for key in SOURCE}
    assert {key: row["code"] for key, row in got.items()} == WANT
    catalog = catalog_for(project)
    work = {i.key for i in collect_work(project, catalog, StateStore(project.state_dir), locales=["pl"], namespaces=["app"])}
    assert {key for key, row in got.items() if row["due"]} == work
    assert all(row["reason"].startswith(REASONS[row["code"]]) for row in got.values())


def test_flag_score_and_last_change_are_named(project) -> None:
    FlagStore(project.flags_path).append({"locale": "pl", "namespace": "app", "key": "ok", "reason": "lost {name}"})
    row = _why(project, "ok")
    assert [n["code"] for n in row["notes"]] == ["flagged"]
    assert "lost {name}" in row["notes"][0]["text"]
    assert row["last"] is None
    HistoryStore(project.history_root()).append("pl", make_history_event(
        namespace="app", key="ok", prev="a", next_text="b", model="m", status="machine", src_sha="x", trigger="improve"))
    assert _why(project, "ok")["last"]["trigger"] == "improve"


def test_frozen_language_is_not_due(project) -> None:
    project.frozen = frozenset({"pl"})
    row = _why(project, "fresh")
    assert row["code"] == "frozen" and row["due"] is False


def test_unknown_text_is_an_error(project) -> None:
    out = dispatch_op(project, "explain-skip", {"namespace": "app", "key": "nope"}, actor_role="Admin")
    assert not out["ok"] and "nope" in out["summary"]


def test_words_cover_every_code() -> None:
    assert DUE < set(REASONS)
