from __future__ import annotations

from llm_localizator.catalog.jsonl import append_jsonl, load_jsonl_objects


def test_load_jsonl_counts_malformed(tmp_path) -> None:
    path = tmp_path / "x.jsonl"
    path.write_text(
        '{"a":1}\nnot-json\n{"b":2}\n[]\n',
        encoding="utf-8",
    )
    rows, bad = load_jsonl_objects(path)
    assert [r for r in rows] == [{"a": 1}, {"b": 2}]
    assert bad == 2


def test_append_jsonl_roundtrip(tmp_path) -> None:
    path = tmp_path / "y.jsonl"
    append_jsonl(path, {"k": 1})
    append_jsonl(path, {"k": 2})
    rows, bad = load_jsonl_objects(path)
    assert bad == 0
    assert rows == [{"k": 1}, {"k": 2}]
