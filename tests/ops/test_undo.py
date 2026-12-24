"""``undo`` brings back what stood before one run, and leaves later work of people alone (ADR-201)."""

from __future__ import annotations

import json

import pytest

from llm_localizator.catalog import StateStore, catalog_for
from llm_localizator.catalog.flags import FlagStore
from llm_localizator.catalog.scores import ScoreStore
from llm_localizator.catalog.state import make_entry
from llm_localizator.ops.dispatch import dispatch_op
from llm_localizator.pipeline.translate import run_translation
from llm_localizator.providers import NullProvider

from tests.catalog.test_adapter_contract import FORMATS
from tests.conftest import tagged

SOURCE = {"a": "Apple", "b": "New pear", "c": "Plum", "d": "Fig tree"}
BEFORE = {"b": "Gruszka", "d": "Figowiec"}


def _start(cfg, ns="app"):
    catalog = catalog_for(cfg)
    catalog.save("en", ns, dict(SOURCE))
    catalog.save("pl", ns, dict(BEFORE))
    state, scores = StateStore(cfg.state_root()), ScoreStore(cfg.scores_root())
    state.record("pl", ns, "b", make_entry("Pear", "m0", target_value="Gruszka"))
    state.record("pl", ns, "d", make_entry("Fig tree", "m0", target_value="Figowiec"))
    scores.record("pl", ns, "b", score=0.4, signals=["x"], text="Gruszka")
    state.save("pl")
    scores.save("pl")
    return catalog


def _translate(cfg, **more):
    return run_translation(cfg, catalog_for(cfg), NullProvider(handler=tagged), locales=["pl"],
                           ignore_min_keys=True, report=lambda _m: None, **more)


def _files(cfg) -> dict[str, bytes]:
    skip = (cfg.state_root(), cfg.scores_root(), cfg.history_root(), cfg.tm_root())
    return {str(p.relative_to(cfg.root)): p.read_bytes() for p in sorted(cfg.root.rglob("*"))
            if p.is_file() and not any(p.is_relative_to(s) for s in skip) and p.suffix != ".jsonl"}


def _side(cfg) -> tuple[dict, dict]:
    return dict(StateStore(cfg.state_root()).load("pl")), dict(ScoreStore(cfg.scores_root()).load("pl"))


def _undo(cfg, **body):
    return dispatch_op(cfg, "undo", {"run": "last", "locales": ["pl"], **body}, actor_role="Admin")


@pytest.fixture
def project(project_root, make_config):
    cfg = make_config(project_root, flags_path=project_root / "flags.jsonl")
    _start(cfg)
    return cfg


@pytest.mark.parametrize("fmt", sorted(set(FORMATS) - {"js-module"}))
def test_files_state_and_scores_are_as_before(fmt, project_root, make_config) -> None:
    path = {"chrome-messages": "_locales/{locale}/messages.json"}.get(fmt, FORMATS[fmt])
    cfg = make_config(project_root, catalog_format=fmt, catalog_path=path)
    ns = "" if fmt == "chrome-messages" else "app"
    _start(cfg, ns)
    files, side = _files(cfg), _side(cfg)
    assert _translate(cfg).written == 3
    assert _files(cfg) != files
    out = _undo(cfg, confirm=True)
    assert out["ok"] and len(out["data"]["restored"]) == 3, out
    assert _side(cfg) == side
    assert catalog_for(cfg).load("pl", ns) == BEFORE
    if fmt != "qt-ts":  # Qt lists every message; one without a text stays as an empty "unfinished" entry
        assert _files(cfg) == files


def test_without_confirm_nothing_changes(project) -> None:
    _translate(project)
    files, side = _files(project), _side(project)
    out = _undo(project)
    assert len(out["data"]["ready"]) == 3 and not out["data"]["restored"]
    assert (_files(project), _side(project)) == (files, side)


def test_later_work_of_people_stays(project) -> None:
    _translate(project)
    catalog = catalog_for(project)
    catalog.write("pl", "app", {"a": "Jabłko"})
    state = StateStore(project.state_root())
    state.load("pl")["app.c"]["verified_at"] = "2026-01-01T00:00:00Z"
    state.save("pl")
    out = _undo(project, confirm=True)
    assert {(r["key"], r["why"]) for r in out["data"]["kept"]} == {("a", "changed_since"), ("c", "approved_since")}
    texts = catalog_for(project).load("pl", "app")
    assert (texts["a"], texts["b"], texts["c"]) == ("Jabłko", "Gruszka", "[xx] Plum")


def test_the_text_does_not_come_back_from_the_memory(project) -> None:
    _translate(project)
    assert project.open_tm().exact("pl", "Apple") is not None
    _undo(project, confirm=True)
    assert project.open_tm().exact("pl", "Apple") is None


def test_an_undo_can_be_undone(project) -> None:
    _translate(project)
    after = catalog_for(project).load("pl", "app")
    _undo(project, confirm=True)
    assert _undo(project, confirm=True)["ok"]
    assert {k: v for k, v in catalog_for(project).load("pl", "app").items()} == after


def test_the_flag_comes_back(project) -> None:
    FlagStore(project.flags_path).append({"locale": "pl", "namespace": "app", "key": "b", "reason": "wrong fruit"})
    _translate(project, only_keys={"pl": {"app.b"}})
    assert not FlagStore(project.flags_path).rows()
    _undo(project, confirm=True)
    assert [r["reason"] for r in FlagStore(project.flags_path).rows()] == ["wrong fruit"]


def test_a_killed_run_can_be_undone(project) -> None:
    def handler(request):
        if request.prompt.strip().endswith("Plum"):
            raise KeyboardInterrupt
        return tagged(request)

    with pytest.raises(KeyboardInterrupt):
        run_translation(project, catalog_for(project), NullProvider(handler=handler), locales=["pl"], batch_size=1,
                        ignore_min_keys=True, report=lambda _m: None)
    changed = {k for k, v in catalog_for(project).load("pl", "app").items() if v.startswith("[xx]")}
    assert changed and "c" not in changed
    assert _undo(project, confirm=True)["ok"]
    assert catalog_for(project).load("pl", "app") == BEFORE


def test_list_and_errors(project) -> None:
    assert dispatch_op(project, "undo", {}, actor_role="Admin")["data"]["runs"] == []
    assert not _undo(project)["ok"]
    _translate(project)
    (run,) = dispatch_op(project, "undo", {}, actor_role="Admin")["data"]["runs"]
    assert (run["command"], run["texts"], run["locales"]) == ("translate", 3, ["pl"])
    for bad in ("../../x", "0123456789ab"):
        assert not _undo(project, run=bad)["ok"]
    assert dispatch_op(project, "undo", {"run": run["run"], "confirm": True}, actor_role="Translator")["exit_code"] == 77


def test_only_the_named_texts(project) -> None:
    _translate(project)
    _undo(project, keys=["app.b"], confirm=True)
    texts = catalog_for(project).load("pl", "app")
    assert texts["b"] == "Gruszka" and texts["a"] == "[xx] Apple"


def test_history_names_the_undo(project) -> None:
    _translate(project)
    _undo(project, confirm=True)
    rows = [json.loads(x) for x in (project.history_root() / "pl.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows[-1]["trigger"] == "undo"


def test_improve_and_review_can_be_undone(project) -> None:
    from llm_localizator.pipeline.improve import run_improve
    from llm_localizator.pipeline.review import run_review

    quiet = {"report": lambda _m: None}
    catalog, scores = catalog_for(project), ScoreStore(project.scores_root())
    scores.record("pl", "app", "d", score=0.1, signals=[], text="Figowiec")
    scores.save("pl")
    state, before = _side(project)
    better = NullProvider(handler=lambda r: "Drzewo figowe" if "back to English" not in r.prompt
                          else "Fig tree" if "Drzewo" in r.prompt else "Delete everything")
    assert run_improve(project, catalog, better, keys=["app.d"], **quiet).improved == 1
    assert _undo(project, confirm=True)["data"]["run"]["command"] == "improve"
    assert _side(project) == (state, before)
    fix = NullProvider(handler=lambda _r: json.dumps([{"index": 0, "verdict": "fixed", "text": "Figa"}]))
    assert run_review(project, catalog_for(project), fix, locale="pl", keys=["app.d"], **quiet).corrected == 1
    assert _undo(project, confirm=True)["data"]["run"]["command"] == "review"
    assert catalog_for(project).load("pl", "app")["d"] == "Figowiec" and _side(project) == (state, before)
