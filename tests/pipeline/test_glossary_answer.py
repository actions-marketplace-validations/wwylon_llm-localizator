"""A label that is one glossary term gets the approved word, no model (ADR-128)."""

from __future__ import annotations

import json

from llm_localizator.catalog import build_catalog
from llm_localizator.core.validate import glossary_answer
from llm_localizator.pipeline.translate import run_translation
from llm_localizator.providers import NullProvider

G = {"terms": {"ten": {"pl": "dziesiątka"}, "hearts": {"pl": "kier"}, "bid": {"pl": "zapowiedź"},
               "upscale": {"pl_forbidden": ["ulepsz"]}}}


def test_glossary_answer() -> None:
    assert glossary_answer("Ten", G, "pl") == "Dziesiątka"
    assert glossary_answer("bid", G, "pl") == "zapowiedź"
    assert glossary_answer("Bid:", G, "pl") == "Zapowiedź:"
    assert glossary_answer("Ten of hearts", G, "pl") is None
    assert glossary_answer("Upscale", G, "pl") is None  # no approved word
    assert glossary_answer("Ten", G, "de") is None


def test_translate_uses_the_glossary_without_the_model(tmp_path, make_config) -> None:
    (tmp_path / "locales").mkdir()
    (tmp_path / "locales" / "en.json").write_text(json.dumps({"c.ten": "Ten", "c.hearts": "Hearts"}),
                                                  encoding="utf-8")
    (tmp_path / "glossary.json").write_text(json.dumps(G, ensure_ascii=False), encoding="utf-8")
    cfg = make_config(tmp_path, catalog_format="json-flat", catalog_path="locales/{locale}.json",
                      targets=["pl"], state_dir=tmp_path / ".state", glossary_path=tmp_path / "glossary.json")
    calls = []

    def handler(request):
        calls.append(request.prompt)
        return "WRONG"

    catalog = build_catalog(cfg.catalog_format, cfg.root, cfg.catalog_path, cfg.source_locale)
    run_translation(cfg, catalog, NullProvider(handler=handler), batch_size=5, report=lambda *a, **k: None)
    pl = catalog.load("pl", None)
    assert pl == {"c.ten": "Dziesiątka", "c.hearts": "Kier"}
    assert not calls


def test_glossary_shortcut_leaves_a_key_verified_after_selection(monkeypatch) -> None:
    """Code health P0: like the TM path, the glossary shortcut re-checks the key's record before
    recording. A key a person verified after the run picked it gets no state, score or history row."""
    from types import SimpleNamespace

    from llm_localizator.pipeline import translate_process as tp

    recorded: list = []
    queued: list = []
    monkeypatch.setattr(tp, "record_candidate", lambda **kw: recorded.append(kw))
    monkeypatch.setattr(tp, "_item_glossary", lambda cfg, notes, item: G)
    verified = {"verified_at": "2026-12-21T00:00:00Z", "src_sha": "x"}
    st = SimpleNamespace(
        cfg=None, force=False, only_keys=None, done=0,
        notes=SimpleNamespace(entry=lambda ns, key: None, stale_args=lambda ns, key: {}),
        state=SimpleNamespace(entry=lambda loc, ns, key: verified),
        catalog=SimpleNamespace(load=lambda loc, ns: {"c.ten": "Dycha"}),
        queue_write=lambda item, text: queued.append(text),
        result=SimpleNamespace(touched=set(), written=0), report=lambda *a, **k: None,
        scores=None, history=None, pending_history=None,
    )
    item = SimpleNamespace(namespace="", key="c.ten", source="Ten", locale="pl")
    assert tp._try_glossary_answer(st, SimpleNamespace(locale="pl"), item) is True
    assert recorded == [] and queued == [] and st.result.written == 0
