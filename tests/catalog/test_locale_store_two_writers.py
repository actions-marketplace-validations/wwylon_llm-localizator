"""Code health P1: two writers on one per-locale sidecar file (state, scores...).

Disjoint edits must both survive; on the same key the later save wins. The race case uses a deterministic
barrier: writer B saves exactly between writer A's merge read and A's write.
"""

from __future__ import annotations

import json
from pathlib import Path

from llm_localizator.catalog import _locale_json_store as mod
from llm_localizator.catalog._locale_json_store import LocaleJsonStore


def _seed(tmp_path: Path) -> None:
    (tmp_path / "pl.json").write_text(json.dumps({"base": 1}), encoding="utf-8")


def _disk(tmp_path: Path) -> dict:
    return json.loads((tmp_path / "pl.json").read_text(encoding="utf-8"))


def test_disjoint_edits_both_survive_sequential_saves(tmp_path: Path) -> None:
    _seed(tmp_path)
    a, b = LocaleJsonStore(tmp_path), LocaleJsonStore(tmp_path)
    a.load("pl")["x"] = "A"
    b.load("pl")["y"] = "B"
    b.save("pl")
    a.save("pl")
    assert _disk(tmp_path) == {"base": 1, "x": "A", "y": "B"}


def test_same_key_later_save_wins(tmp_path: Path) -> None:
    _seed(tmp_path)
    a, b = LocaleJsonStore(tmp_path), LocaleJsonStore(tmp_path)
    a.load("pl")["k"] = "A"
    b.load("pl")["k"] = "B"
    a.save("pl")
    b.save("pl")
    assert _disk(tmp_path)["k"] == "B"


def test_save_landing_between_merge_and_write_is_not_lost(tmp_path: Path, monkeypatch) -> None:
    _seed(tmp_path)
    a, b = LocaleJsonStore(tmp_path), LocaleJsonStore(tmp_path)
    a.load("pl")["x"] = "A"
    b.load("pl")["y"] = "B"
    import threading

    real_write = mod.atomic_write_text
    peer: list[threading.Thread] = []
    peer_started = threading.Event()

    def write_with_peer(path, text):
        if not peer and Path(path).name == "pl.json":
            # Writer B starts saving after A merged but before A writes. It must wait for A's lock.
            def run_b() -> None:
                peer_started.set()
                b.save("pl")

            peer.append(threading.Thread(target=run_b))
            peer[0].start()
            peer_started.wait(5)
        return real_write(path, text)

    monkeypatch.setattr(mod, "atomic_write_text", write_with_peer)
    a.save("pl")
    peer[0].join(10)
    assert not peer[0].is_alive()
    assert _disk(tmp_path) == {"base": 1, "x": "A", "y": "B"}
