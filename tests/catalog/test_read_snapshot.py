"""Code health phase 3: a read pass checks each store file once, and the next pass sees outside changes."""

from __future__ import annotations

import json
import os
from pathlib import Path

from llm_localizator.catalog.io import read_snapshot
from llm_localizator.catalog.state import StateStore
from llm_localizator.catalog.tm import TranslationMemory


def _write_state(path: Path, value: str) -> None:
    path.write_text(json.dumps({"app\x1fk": {"src": value}}), encoding="utf-8")


def test_state_store_checks_its_file_once_per_pass(tmp_path: Path, monkeypatch) -> None:
    _write_state(tmp_path / "pl.json", "one")
    store = StateStore(tmp_path)
    stats: list[str] = []
    real_stat = Path.stat

    def counting_stat(self, *a, **kw):
        if self.name == "pl.json":
            stats.append(self.name)
        return real_stat(self, *a, **kw)

    monkeypatch.setattr(Path, "stat", counting_stat)
    with read_snapshot():
        for _ in range(50):
            store.load("pl")
    assert len(stats) == 1
    stats.clear()
    for _ in range(3):
        store.load("pl")
    assert len(stats) == 3  # outside a pass every lookup still checks the file


def test_next_pass_sees_a_change_made_by_another_process(tmp_path: Path) -> None:
    path = tmp_path / "pl.json"
    _write_state(path, "one")
    store = StateStore(tmp_path)
    with read_snapshot():
        assert next(iter(store.load("pl").values()))["src"] == "one"
        _write_state(path, "two")
        st = path.stat()
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 10_000_000))
        assert next(iter(store.load("pl").values()))["src"] == "one"  # same pass: the snapshot holds
    with read_snapshot():
        assert next(iter(store.load("pl").values()))["src"] == "two"


def test_save_inside_a_pass_keeps_a_peer_change(tmp_path: Path) -> None:
    """A save never merges from the snapshot: a key another process wrote during the pass survives."""
    path = tmp_path / "pl.json"
    path.write_text(json.dumps({"mine": {"v": 1}}), encoding="utf-8")
    store = StateStore(tmp_path)
    with read_snapshot():
        store.load("pl")
        path.write_text(json.dumps({"mine": {"v": 1}, "peer": {"v": 2}}), encoding="utf-8")
        st = path.stat()
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 10_000_000))
        store.load("pl")["mine"] = {"v": 3}
        store.save("pl")
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert on_disk == {"mine": {"v": 3}, "peer": {"v": 2}}


def test_tm_near_scores_equal_token_overlap(tmp_path: Path) -> None:
    """The cached-token Jaccard in ``near`` must give exactly the old ``token_overlap`` score."""
    from llm_localizator.core.quality import token_overlap

    tm = TranslationMemory(tmp_path)
    sources = ["Save file", "Save the FILE_NAME now", "Delete file", "Open settings page", "save, save FILE"]
    for i, src in enumerate(sources):
        tm.record(locale="pl", source=src, text=f"t{i}", model="m")
    query = "Save file now"
    hits = tm.near("pl", query, min_overlap=0.0, limit=50)
    assert hits
    for entry, score in hits:
        assert score == token_overlap(query, entry.source)


def test_tm_record_inside_a_pass_is_found(tmp_path: Path) -> None:
    tm = TranslationMemory(tmp_path)
    with read_snapshot():
        assert tm.exact("pl", "Save") is None
        tm.record(locale="pl", source="Save", text="Zapisz", model="m")
        hit = tm.exact("pl", "Save")
    assert hit is not None and hit.text == "Zapisz"
