"""Compaction must not lose a row appended by another process mid-compaction (code health review P0).

Deterministic barrier, no sleeps: the module's ``update_text_locked`` is wrapped so that a second writer
appends a row right before the locked read-transform-write runs. Before the fix, each store read the file
first and rewrote it later, so that row vanished.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from llm_localizator.catalog import action_log, flags, history, io, review_queue, tm


def _inject_append_before_lock(monkeypatch, module, path_line: tuple[Path, str] | None = None, make=None):
    """Patch ``module.update_text_locked`` to append one row (from ``make()``) before taking the lock."""
    real = io.update_text_locked

    def wrapped(path, transform):
        line = make() if make else path_line[1]
        io.append_text_line(Path(path), line)
        return real(path, transform)

    monkeypatch.setattr(module, "update_text_locked", wrapped)


def test_tm_compaction_keeps_a_concurrent_append(tmp_path: Path, monkeypatch) -> None:
    store = tm.TranslationMemory(tmp_path)
    store.record(locale="pl", source="Hello", text="Cześć", model="m")
    store.record(locale="pl", source="Hello", text="Witaj", model="m")  # duplicate key: latest wins
    other = tm.TranslationMemory(tmp_path)

    def late_row() -> str:
        other.record(locale="pl", source="Bye", text="Pa", model="m")
        return ""  # record() already appended the row

    real = io.update_text_locked

    def wrapped(path, transform):
        late_row()
        return real(path, transform)

    monkeypatch.setattr(tm, "update_text_locked", wrapped)
    store.compact("pl")
    rows = [json.loads(x) for x in store.path_for("pl").read_text(encoding="utf-8").splitlines() if x.strip()]
    texts = sorted(r.get("text") or r.get("target") or "" for r in rows)
    assert "Pa" in texts, "row appended during compaction was lost"
    assert "Witaj" in texts and "Cześć" not in texts, "duplicate key must keep only the latest"


def test_history_compaction_keeps_a_concurrent_append(tmp_path: Path, monkeypatch) -> None:
    store = history.HistoryStore(tmp_path, retention=1)

    def event(key: str, text: str) -> history.HistoryEvent:
        return history.make_history_event(
            namespace="", key=key, prev=None, next_text=text, model="m",
            status="ok", src_sha="x", trigger="translate",
        )

    store.append("pl", event("a", "1"))
    store.append("pl", event("a", "2"))  # retention=1: compaction has work to do
    _inject_append_before_lock(monkeypatch, history, make=lambda: event("b", "late").to_json())
    store.compact("pl")
    rows = [json.loads(x) for x in store.path_for("pl").read_text(encoding="utf-8").splitlines() if x.strip()]
    assert {r["key"] for r in rows} == {"a", "b"}, "row appended during compaction was lost"
    assert len([r for r in rows if r["key"] == "a"]) == 1


def test_flags_resolve_keeps_a_concurrent_flag(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "flags.jsonl"
    store = flags.FlagStore(path)
    store.append({"locale": "pl", "namespace": "", "key": "a", "check": "x"})
    late = json.dumps({"locale": "pl", "namespace": "", "key": "b", "check": "x"})
    _inject_append_before_lock(monkeypatch, flags, make=lambda: late)
    assert store.resolve_many([("pl", "", "a")]) == 1
    keys = [json.loads(x)["key"] for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert keys == ["b"], "flag opened during resolve was lost"


def test_review_queue_rewrite_keeps_a_concurrent_ticket(tmp_path: Path, monkeypatch) -> None:
    queue = review_queue.ReviewQueue(tmp_path)
    first = queue.enqueue(locale="pl", namespace="", key="a", reason="r")
    peer = review_queue.ReviewQueue(tmp_path)

    def late_ticket() -> str:
        ticket = review_queue.ReviewTicket.from_dict({
            **json.loads(first.to_json()), "id": "late-ticket", "key": "b",
        })
        assert ticket is not None
        return ticket.to_json()

    _inject_append_before_lock(monkeypatch, review_queue, make=late_ticket)
    assert queue.set_status("pl", first.id, review_queue.STATUS_IN_PROGRESS)
    ids = {t.id: t.status for t in peer.list_tickets("pl")}
    assert "late-ticket" in ids, "ticket appended during rewrite was lost"
    assert ids[first.id] == review_queue.STATUS_IN_PROGRESS


def test_action_log_trim_keeps_rows_written_meanwhile(tmp_path: Path, monkeypatch) -> None:
    real = io.update_text_locked
    seen: list[str] = []

    def wrapped(path, transform):
        io.append_text_line(Path(path), json.dumps({"command": "late"}))
        result = real(path, transform)
        seen.append(Path(path).read_text(encoding="utf-8"))
        return result

    monkeypatch.setattr(action_log, "update_text_locked", wrapped)
    path = tmp_path / "actions.jsonl"
    for i in range(3):
        io.append_text_line(path, json.dumps({"command": f"c{i}"}))
    io_text = path.read_text(encoding="utf-8")
    action_log.update_text_locked(path, lambda text: "\n".join(text.splitlines()[-2:]) + "\n")
    assert '"late"' in seen[0], "row written during trim was lost"
    assert io_text  # sanity: the file existed before the trim


@pytest.mark.parametrize("module", [tm, history, flags, review_queue, action_log])
def test_no_store_uses_the_unlocked_read_then_rewrite(module) -> None:
    assert not hasattr(module, "rewrite_text_locked"), f"{module.__name__} still rewrites outside the lock"


def test_json_item_stores_keep_a_change_made_by_a_second_writer(tmp_path: Path, monkeypatch) -> None:
    """Drafts (the shared JsonItemsStore lock also used by discussions and scan decisions): writer B's change, made while writer A is between
    its read and its write, survives because B must wait for A's lock (barrier via a second thread)."""
    import threading

    from llm_localizator.catalog import json_items_store
    from llm_localizator.catalog.drafts import DraftStore

    path = tmp_path / "drafts.json"
    a, b = DraftStore(path), DraftStore(path)
    real_write = json_items_store.JsonItemsStore._write
    peer: list[threading.Thread] = []

    def write_with_peer(self, items):
        if not peer:
            peer.append(threading.Thread(target=lambda: b.put("pl", "app", "b", text="B")))
            peer[0].start()
            peer[0].join(0.3)  # B is now blocked on A's lock (with no lock it would finish here)
        return real_write(self, items)

    monkeypatch.setattr(json_items_store.JsonItemsStore, "_write", write_with_peer)
    a.put("pl", "app", "a", text="A")
    peer[0].join(10)
    assert sorted(e["key"] for e in DraftStore(path).items().values()) == ["a", "b"]
