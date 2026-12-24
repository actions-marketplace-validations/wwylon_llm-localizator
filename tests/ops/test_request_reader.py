"""One typed reader for request bodies (code health step 7: E10, O13)."""

from __future__ import annotations

import pytest

from llm_localizator.ops import dispatch, dispatch_cmds
from llm_localizator.ops.dispatch import dispatch_op
from llm_localizator.projects import load_config

from tests.conftest import setup_project


@pytest.fixture
def cfg(tmp_path):
    setup_project(tmp_path, {"greet": "Hello", "bye": "Bye"})
    path = tmp_path / ".llm-localize.toml"
    path.write_text(
        '[project]\nname = "x"\n[catalog]\npath = "messages/{locale}/{namespace}.json"\n'
        '[locales]\ntargets = ["pl", "de"]\n', encoding="utf-8")
    return load_config(path)


@pytest.fixture
def seen(monkeypatch):
    """What each handler is given, without running it."""
    got: dict = {}
    for name in dispatch_cmds._REGISTRY:
        monkeypatch.setitem(
            dispatch._REGISTRY, name, lambda cfg, body, report, name=name: got.update({name: body}) or {"ok": True})
    return got


@pytest.mark.parametrize("command", sorted(set(dispatch_cmds._REGISTRY) - {"verify"}))
def test_a_language_given_as_text_is_one_language(cfg, seen, command) -> None:
    assert dispatch_op(cfg, command, {"locales": "de", "namespaces": "app,web", "keys": " a , b "}, actor_role="Admin")["ok"]
    body = seen[command]
    assert (body["locales"], body["namespaces"], body["keys"]) == (["de"], ["app", "web"], ["a", "b"])


def test_an_empty_list_stays_empty_and_blank_text_means_not_given(cfg, seen) -> None:
    dispatch_op(cfg, "translate", {"locales": [], "keys": "", "limit": ""}, actor_role="Admin")
    assert seen["translate"]["locales"] == [] and seen["translate"]["keys"] is None and seen["translate"]["limit"] is None


def test_a_key_with_a_comma_in_a_list_is_kept(cfg, seen) -> None:
    dispatch_op(cfg, "draft", {"keys": ["app.Hello, you"]}, actor_role="Admin")
    assert seen["draft"]["keys"] == ["app.Hello, you"]


@pytest.mark.parametrize("command,flag", [("translate", "confirm"), ("bulk_clear", "confirm"), ("sync", "dry_run"), ("metrics", "models")])
def test_the_text_false_is_false(cfg, seen, command, flag) -> None:
    dispatch_op(cfg, command, {flag: "false"}, actor_role="Admin")
    assert seen[command][flag] is False
    dispatch_op(cfg, command, {flag: "true"}, actor_role="Admin")
    assert seen[command][flag] is True


@pytest.mark.parametrize("command,flag", [("glossary_learn", "write"), ("normalize", "write"), ("cycle", "translate"), ("cycle", "repair")])
def test_flags_that_must_be_a_real_true_are_not_converted(cfg, seen, command, flag) -> None:
    dispatch_op(cfg, command, {flag: "true"}, actor_role="Admin")
    assert seen[command][flag] == "true"


@pytest.mark.parametrize("body", [
    {"limit": "abc"}, {"limit": True}, {"review_limit": "x"}, {"purge_machine_older_than": "soon"},
    {"min_similarity": "high"}, {"confirm": "maybe"}, {"locales": {"de": 1}}, {"keys": [{"key": "a"}]},
])
def test_a_wrong_type_is_an_error_not_a_guess(cfg, seen, body) -> None:
    out = dispatch_op(cfg, "bulk_clear", body, actor_role="Admin")
    assert out["ok"] is False and out["exit_code"] == 64 and next(iter(body)) in out["error"]
    assert not seen


def test_the_task_check_and_the_handler_read_the_same_language(cfg, seen) -> None:
    """``draft accept`` checked ``locale`` and then used ``locales[0]``."""
    cfg.tasks_only = True
    body = {"action": "accept", "locales": ["pl"], "namespace": "app", "key": "greet"}
    out = dispatch_op(cfg, "draft", body, actor_role="Translator", actor_name="tr")
    assert out["ok"] is False and "in pl" in out["error"]


def test_the_callers_body_is_not_changed(cfg, seen) -> None:
    body = {"locales": "de"}
    dispatch_op(cfg, "status", body, actor_role="Admin")
    assert body == {"locales": "de"}
