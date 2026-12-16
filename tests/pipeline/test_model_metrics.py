"""metrics --models: model picks from human review, never from auto scores (ADR-192). Pure."""

from __future__ import annotations

from llm_localizator.catalog.history import HistoryEvent
from llm_localizator.pipeline.metrics import compute_model_metrics, recommend_models


def _ev(ns, key, trigger, model="", status="machine", ts="2026-12-01T10:00:00+00:00", text="x"):
    return HistoryEvent(ts=ts, namespace=ns, key=key, prev=None, next=text, model=model,
                        status=status, src_sha="s", trigger=trigger)


def _events(model, n, edited, ns="app"):
    out = []
    for i in range(n):
        out.append(_ev(ns, f"{model}{i}", "translate", model=model))
        if i < edited:
            out.append(_ev(ns, f"{model}{i}", "web-edit", status="human", ts="2026-12-02T10:00:00+00:00",
                           text="fixed"))
    return out


def test_imported_correction_then_verify_counts_as_an_edit() -> None:
    events = [_ev("app", "k", "translate", model="m1"),
              _ev("app", "k", "import-json", status="imported", ts="2026-12-02T10:00:00+00:00", text="better"),
              _ev("app", "k", "web-verify", status="imported", ts="2026-12-02T11:00:00+00:00", text="better")]
    rows = _rows(events)
    assert rows[0]["reviewed"] == 1 and rows[0]["edited"] == 1


def test_verify_without_change_is_not_an_edit() -> None:
    events = [_ev("app", "k", "translate", model="m1"),
              _ev("app", "k", "web-verify", ts="2026-12-02T11:00:00+00:00")]
    assert _rows(events)[0]["edited"] == 0


def _rows(events, verified=lambda ns, key: True, kind=lambda ns: "marketing" if ns == "site" else ""):
    return compute_model_metrics("pl", events, kind_of=kind, verified=verified)


def test_unreviewed_keys_are_left_out() -> None:
    rows = _rows(_events("m1", 5, 0), verified=lambda ns, key: False)
    assert rows == []


def test_edit_rate_per_model_and_kind() -> None:
    rows = _rows(_events("m1", 10, 4) + _events("m2", 10, 1, ns="site"))
    by = {(r["kind"], r["model"]): r for r in rows}
    assert by[("untagged", "m1")]["editRate"] == 0.4
    assert by[("marketing", "m2")]["reviewed"] == 10 and by[("marketing", "m2")]["edited"] == 1


def test_pick_needs_enough_reviews() -> None:
    picks = recommend_models(_rows(_events("m1", 5, 0)))
    assert picks[0]["model"] is None and "no data yet" in picks[0]["reason"]


def test_pick_is_the_least_edited_model() -> None:
    rows = _rows(_events("good", 25, 2) + _events("bad", 25, 15))
    picks = recommend_models(rows)
    assert picks == [{"locale": "pl", "kind": "untagged", "model": "good",
                      "reason": "people edited 2 of 25 reviewed keys (8%)"}]


def test_edited_but_not_verified_still_counts() -> None:
    rows = _rows(_events("m1", 3, 3), verified=lambda ns, key: False)
    assert rows[0]["reviewed"] == 3 and rows[0]["edited"] == 3


def test_agent_self_stamp_is_not_a_human_review() -> None:
    from llm_localizator.ops.metrics import _human_approved

    stamp = "2026-12-01T00:00:00Z"
    assert not _human_approved({"status": "agent", "verified_at": stamp,
                                "verified_by": "cursor-agent", "self_verified_by": "cursor-agent"})
    assert _human_approved({"status": "agent", "verified_at": stamp,
                            "verified_by": "anna", "self_verified_by": "cursor-agent"})
    assert not _human_approved(None)
