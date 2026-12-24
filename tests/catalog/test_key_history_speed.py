"""One text's history is read without parsing the rows of every other text (code health step 6)."""

from __future__ import annotations

import json

import pytest

from llm_localizator.catalog import history as history_mod
from llm_localizator.catalog.history import HistoryStore
from llm_localizator.catalog.source_history import SourceHistory

KEYS = [("app", "menu.save"), ("app", "Zapisz ósmy"), ("app", 'say "hi"'), ("", "bare"), ("app.menu", "open"),
        ("app", "tab\there"), ("app", "a\\b")]


def _row(ns: str, key: str, i: int) -> dict:
    return {"ts": "2026-12-01T00:00:00Z", "namespace": ns, "key": key, "prev": "x", "next": f"n{i}", "model": "m",
            "status": "ok", "src_sha": "ab", "trigger": "translate", "prev_src": "a", "next_src": f"n{i}"}


@pytest.mark.parametrize("ascii_only", [False, True])
def test_every_kind_of_key_is_still_found(tmp_path, ascii_only) -> None:
    rows = [_row(ns, key, i) for i in range(3) for ns, key in KEYS]
    text = "".join(json.dumps(r, ensure_ascii=ascii_only) + "\n" for r in rows)
    store = HistoryStore(tmp_path)
    store.path_for("pl").write_text(text, encoding="utf-8")
    source = SourceHistory(tmp_path)
    source.path.write_text(text, encoding="utf-8")
    for ns, key in KEYS:
        assert [e.next for e in store.events_for("pl", ns, key)] == ["n0", "n1", "n2"], key
        assert source.latest(ns, key)["next_src"] == "n2"
    # The same frozen state key, split in another place.
    assert len(store.events_for("pl", "app", "menu.open")) == 3
    assert store.events_for("pl", "app", "nothing") == [] and source.latest("app", "nothing") is None


def test_other_rows_are_not_parsed(tmp_path, monkeypatch) -> None:
    store = HistoryStore(tmp_path)
    store.path_for("pl").write_text(
        "".join(json.dumps(_row("app", f"key{i:04}", i)) + "\n" for i in range(1000)), encoding="utf-8")
    parsed = []
    real = history_mod._parse_history_line
    monkeypatch.setattr(history_mod, "_parse_history_line", lambda line, f: parsed.append(1) or real(line, f))
    assert len(store.events_for("pl", "app", "key0077")) == 1
    assert len(parsed) == 1
