"""Code health step 5, C13-C14: each key is judged by its own glossary, and records say what really happened."""

from __future__ import annotations

import json
import re
from types import SimpleNamespace

import pytest

from llm_localizator.catalog import ScoreStore, StateStore, make_entry
from llm_localizator.catalog.history import HistoryStore
from llm_localizator.catalog.state import needs_translation
from llm_localizator.pipeline import checkpoint
from llm_localizator.pipeline.improve import _score_candidates, collect_improve_keys
from llm_localizator.pipeline.review import run_review
from llm_localizator.pipeline.scoring import PendingScoreItem, _dedupe_pending
from llm_localizator.pipeline.translate import run_translation
from llm_localizator.projects.config import LocaleRole
from llm_localizator.providers import CompletionRequest, NullProvider

from ..conftest import setup_project, tagged, write_json


def _two_domains(root, make_config, **more):
    """The shop says "koszyk" for cart; the toys glossary, read last, forbids that very word."""
    gdir = root / "glossary"
    write_json(gdir / "global.json", {"terms": {}})
    write_json(gdir / "shop.json", {"terms": {"cart": {"pl": "koszyk"}}})
    write_json(gdir / "toys.json", {"terms": {"cart": {"pl": "wózek", "pl_forbidden": ["koszyk"]}},
                                     "doNotTranslate": ["Open"]})
    return make_config(root, glossary_path=gdir, glossary_domains={"app": ["shop"]},
                       scores_dir=root / ".llm-scores", history_dir=root / ".llm-history", **more)


def _by_a_machine(cfg, source: str) -> None:
    state = StateStore(cfg.state_dir)
    state.record("pl", "app", "a", make_entry(source, "testmodel"))
    state.save("pl")


# --- C13

def test_c13_deferred_scoring_uses_the_glossary_of_the_key(project_root, make_config, make_catalog, silent) -> None:
    setup_project(project_root, {"a": "Open your cart now"})
    cfg = _two_domains(project_root, make_config, defer_scoring=True, score_model="scorer")

    def handler(request: CompletionRequest) -> str:
        return "Open your cart now" if "back to English" in request.prompt else "Otwórz teraz swój koszyk"

    run_translation(cfg, make_catalog(cfg), NullProvider(handler=handler), report=silent)
    row = ScoreStore(cfg.scores_dir).get("pl", "app", "a")
    assert row["scorer"] != "heuristic" and row["quality_score"] > 0.8, row


def test_c13_rescore_uses_the_glossary_of_the_key(project_root, make_config, make_catalog, monkeypatch) -> None:
    from llm_localizator.ops import rescore

    setup_project(project_root, {"a": "Open your cart now"}, existing={"a": "Otwórz teraz swój koszyk"})
    cfg = _two_domains(project_root, make_config)
    monkeypatch.setattr(rescore, "project_provider", lambda _cfg: NullProvider(handler=lambda _r: "Open your cart now"))
    assert rescore.execute_rescore(cfg, report=lambda *_a: None).ok
    assert ScoreStore(cfg.scores_dir).get("pl", "app", "a")["quality_score"] > 0.8


def test_c13_review_uses_the_glossary_of_the_key(project_root, make_config, make_catalog, silent) -> None:
    setup_project(project_root, {"a": "Open your cart now"}, existing={"a": "Otwórz karta"})
    cfg = _two_domains(project_root, make_config)
    _by_a_machine(cfg, "Open your cart now")
    prompts: list[str] = []

    def handler(request: CompletionRequest) -> str:
        prompts.append(request.prompt)
        return json.dumps([{"index": 0, "verdict": "fixed", "text": "Otwórz teraz swój koszyk"}])

    result = run_review(cfg, make_catalog(cfg), NullProvider(handler=handler), locale="pl", report=silent)
    assert result.corrected == 1
    assert "Never translate" not in prompts[0]  # "Open" is a toys name


# --- C14

def test_c14_a_refused_correction_is_counted_as_rejected(project_root, make_config, make_catalog, silent) -> None:
    setup_project(project_root, {"a": "Hello {name}"}, existing={"a": "Witaj {name}"})
    cfg = make_config(project_root)
    _by_a_machine(cfg, "Hello {name}")
    provider = NullProvider(handler=lambda _r: json.dumps([{"index": 0, "verdict": "fixed", "text": "Czesc"}]))
    result = run_review(cfg, make_catalog(cfg), provider, locale="pl", report=silent)
    assert (result.approved, result.corrected, result.rejected) == (0, 0, ["pl/app.a"])


def test_c14_texts_of_people_do_not_use_up_the_improve_limit(project_root, make_config, make_catalog) -> None:
    source = {"a": "Save one", "b": "Save two"}
    setup_project(project_root, source, existing={"a": "Zly a", "b": "Zly b"})
    cfg = make_config(project_root, scores_dir=project_root / ".llm-scores", quality_threshold=0.5)
    state, scores = StateStore(cfg.state_dir), ScoreStore(cfg.scores_dir)
    state.record("pl", "app", "a", make_entry("Save one", "human", "human"))
    for key, score in (("a", 0.1), ("b", 0.3)):
        scores.record("pl", "app", key, score=score, signals=[], text=f"Zly {key}")
    work = collect_improve_keys(cfg, make_catalog(cfg), state, scores, locales=["pl"], namespaces=["app"], limit=1)
    assert [row[2] for row in work] == ["b"]


def _baseline_scorer(tmp_path, make_config, stored: str, text: str):
    scores = ScoreStore(tmp_path / "scores")
    scores.record("pl", "app", "a", score=0.4, signals=["judge"], text=stored, scorer="lqs")
    _score_candidates(
        make_config(tmp_path), NullProvider(handler=lambda _r: "Save the whole file now"), scores, {}, lambda *_a: None,
        set(), True, locale="pl", ns="app", key="a", en="Save the whole file now", old_score=0.4, prev=text,
        language="Polish", max_chars=None, payload=SimpleNamespace(message_key="app.a", context=""),
        raw_candidates=["Zapisz teraz cały plik"], label="a",
    )
    return scores.get("pl", "app", "a")


def test_c14_a_judge_score_is_not_replaced_by_a_back_translation(tmp_path, make_config) -> None:
    row = _baseline_scorer(tmp_path, make_config, "Zapisz plik", "Zapisz plik")
    assert (row["scorer"], row["quality_score"]) == ("lqs", 0.4)
    # A judge score of another text says nothing about this one.
    assert _baseline_scorer(tmp_path, make_config, "Stary tekst", "Zapisz plik")["scorer"] == "bt"


def test_c14_a_stale_key_with_the_right_word_stops_being_stale(project_root, make_config, make_catalog, silent) -> None:
    setup_project(project_root, {"a": "Hearts"}, existing={"a": "Kier"})
    write_json(project_root / "glossary.json", {"terms": {"hearts": {"pl": "kier"}}})
    cfg = make_config(project_root, glossary_path=project_root / "glossary.json")
    state = StateStore(cfg.state_dir)
    state.record("pl", "app", "a", make_entry("Heart", "testmodel"))
    state.save("pl")
    provider = NullProvider(handler=lambda _r: "WRONG")
    run_translation(cfg, make_catalog(cfg), provider, report=silent)
    assert make_catalog(cfg).load("pl", "app") == {"a": "Kier"} and not provider.calls
    assert not needs_translation("Hearts", StateStore(cfg.state_dir).entry("pl", "app", "a"))


def test_c14_the_memory_only_keeps_what_was_written(project_root, make_config, make_catalog, silent, monkeypatch) -> None:
    setup_project(project_root, {"a": "Save", "b": "Open"})
    cfg = make_config(project_root)
    real = checkpoint._filter_external_edits

    def edited_meanwhile(catalog, pending, baselines):
        kept, skipped = real(catalog, pending, baselines)
        for (ns, locale), texts in list(kept.items()):
            if texts.pop("a", None) is not None:
                skipped.append((locale, ns, "a"))
        return kept, skipped

    monkeypatch.setattr(checkpoint, "_filter_external_edits", edited_meanwhile)
    run_translation(cfg, make_catalog(cfg), NullProvider(handler=tagged), report=silent)
    tm = cfg.open_tm()
    assert [entry.source for entry, _shared in tm.rows("pl")] == ["Open"]


def test_c14_a_rescued_text_carries_the_model_that_wrote_it(project_root, make_config, make_catalog, silent) -> None:
    setup_project(project_root, {"a": "Hello there {name}"})
    cfg = make_config(project_root, roles={"pl": LocaleRole(primary="testmodel", secondary="bigmodel")},
                      history_dir=project_root / ".llm-history")

    def handler(request: CompletionRequest) -> str:
        if "back to English" in request.prompt:
            return "Hello there {name}"
        return "Witaj {name}" if request.model == "bigmodel" else "Witaj"

    result = run_translation(cfg, make_catalog(cfg), NullProvider(handler=handler), report=silent)
    assert result.escalated == ["pl/app.a"]
    assert StateStore(cfg.state_dir).entry("pl", "app", "a")["model"] == "bigmodel"
    assert [e.model for e, _shared in cfg.open_tm().rows("pl")] == ["bigmodel"]
    assert HistoryStore(cfg.history_dir).latest_by_key("pl")["app.a"].model == "bigmodel"


def test_pending_items_stay_hashable_and_unique() -> None:
    item = PendingScoreItem(locale="pl", namespace="app", key="a", source="A", translated="B")
    assert _dedupe_pending([item, item]) == [item]


@pytest.mark.parametrize("flags", [{}, {"semantic": True}])
@pytest.mark.parametrize("standard, expected", [("icu", ["a"]), ("brace", [])])
def test_c12_validate_reports_the_apostrophe_once(project_root, make_config, flags, standard, expected) -> None:
    from llm_localizator.ops.types import ValidateRequest
    from llm_localizator.ops.validate import op_validate

    setup_project(project_root, {"a": "Name of {name}", "b": "File '{name}'"},
                  existing={"a": "Nazwa d'{name}", "b": "Plik '{name}'"})
    cfg = make_config(project_root, catalog_standard=standard)
    text = json.dumps(op_validate(cfg, ValidateRequest(locales=["pl"], detail="full", **flags)).data)
    assert re.findall(r'"V55", "severity": "warning", "locale": "pl", "namespace": "app", "key": "(\w+)"', text) == expected, text
