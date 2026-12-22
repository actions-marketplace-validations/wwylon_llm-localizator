"""Rows whose text holds U+2028, U+2029 or U+0085 survive reading and compaction.

JSON leaves these characters raw, and ``str.splitlines()`` splits on them: one row became two broken ones and
the next compaction dropped it (new after 0.6.10, code health A2).
"""

from __future__ import annotations

import json

import pytest

from llm_localizator.catalog import action_log, translator_activity
from llm_localizator.catalog.action_log import ACTIONS_NAME, log_action
from llm_localizator.catalog.flags import FlagStore
from llm_localizator.catalog.gettext_po import GettextPoCatalog
from llm_localizator.catalog.history import HistoryStore
from llm_localizator.catalog.jsonl import jsonl_lines
from llm_localizator.catalog.review_queue import ReviewQueue
from llm_localizator.catalog.source_history import SourceHistory
from llm_localizator.catalog.tm import TranslationMemory

SEPARATORS = ["\u2028", "\u2029", "\u0085"]


@pytest.fixture(params=SEPARATORS, ids=["u2028", "u2029", "u0085"])
def odd(request) -> str:
    return f"eins{request.param}zwei"


def _rows(path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line.strip()]


def test_jsonl_lines_splits_only_on_newlines(odd):
    text = json.dumps({"t": odd}, ensure_ascii=False) + "\n\n  {}  \r\n"
    assert list(jsonl_lines(text)) == [json.dumps({"t": odd}, ensure_ascii=False), "{}"]


def test_tm_compact_and_rows_keep_the_row(tmp_path, odd):
    tm = TranslationMemory(tmp_path)
    tm.record(locale="de", source="One two", text=odd, model="m")
    tm.record(locale="de", source="Plain", text="Einfach", model="m")
    assert [entry.text for entry, _ in tm.rows("de")] == [odd, "Einfach"]
    tm.compact("de")
    assert {row["text"] for row in _rows(tm.path_for("de"))} == {odd, "Einfach"}


def test_history_compaction_keeps_the_row(tmp_path, odd):
    store = HistoryStore(tmp_path, retention=1)
    rows = [json.dumps({"namespace": "n", "key": "k", "ts": "2026-01-01", "text": odd}, ensure_ascii=False)]
    kept, total = store._retain("\n".join(rows) + "\n")
    assert (kept, total) == (rows, 1)


def test_flags_keep_an_unrelated_row(tmp_path, odd):
    path = tmp_path / "flags.jsonl"
    rows = [{"locale": "de", "namespace": "n", "key": "a", "note": odd},
            {"locale": "de", "namespace": "n", "key": "b", "note": "x"}]
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    assert FlagStore(path).resolve_many([("de", "n", "b")]) == 1
    assert _rows(path) == [rows[0]]


def test_action_log_trim_keeps_whole_rows(tmp_path, monkeypatch, odd):
    class Cfg:
        root = tmp_path / "elsewhere"

        @staticmethod
        def state_root():
            return tmp_path

    monkeypatch.setattr(action_log, "_MAX_BYTES", 0)
    monkeypatch.setattr(action_log, "_KEEP_ROWS", 2)
    for _ in range(3):
        log_action(Cfg, "translate", source="cli", user=odd)
    assert [row["user"] for row in _rows(tmp_path / ACTIONS_NAME)] == [odd, odd]


def test_activity_trim_keeps_whole_rows(tmp_path, monkeypatch, odd):
    path = tmp_path / "activity.jsonl"
    path.write_text("".join(json.dumps({"u": odd, "i": i}, ensure_ascii=False) + "\n" for i in range(3)),
                    encoding="utf-8")
    monkeypatch.setattr(translator_activity, "_MIN_ROW_BYTES", 0)
    translator_activity._trim(path, 2)
    assert [row["i"] for row in _rows(path)] == [1, 2]


def test_review_queue_keeps_both_tickets(tmp_path, odd):
    queue = ReviewQueue(tmp_path)
    first = queue.enqueue(locale="de", namespace="n", key="a", reason="r", current=odd)
    queue.enqueue(locale="de", namespace="n", key="b", reason="r", current="x")
    fresh = ReviewQueue(tmp_path)
    assert fresh.add_comment("de", first.id, "anna", "hi")
    assert {t.current for t in ReviewQueue(tmp_path).list_tickets("de")} == {odd, "x"}


def test_source_history_reads_the_row(tmp_path, odd):
    history = SourceHistory(tmp_path)
    history.path.write_text(
        json.dumps({"namespace": "n", "key": "k", "text": odd}, ensure_ascii=False) + "\n", encoding="utf-8")
    assert history.latest("n", "k")["text"] == odd


def test_po_text_survives_a_reload(tmp_path, odd):
    catalog = GettextPoCatalog(tmp_path, "{locale}.po", "en")
    catalog.save("de", None, {"greeting": odd})
    assert GettextPoCatalog(tmp_path, "{locale}.po", "en").load("de") == {"greeting": odd}
