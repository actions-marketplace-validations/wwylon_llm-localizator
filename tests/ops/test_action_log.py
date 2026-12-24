"""Action history (ADR-169): web ops, CLI runs, page-load calls left out."""

from __future__ import annotations

from llm_localizator.catalog.action_log import log_action, read_actions
import importlib

import pytest

# The module, not the cli.main() wrapper function: `from llm_localizator.cli import main` gives the function or the
# module depending on whether another test imported llm_localizator.cli.main first.
cli_main = importlib.import_module("llm_localizator.cli.main")
from llm_localizator.ops import dispatch_op

from tests.pipeline.test_translate import setup_project


def _cfg(project_root, make_config):
    setup_project(project_root, {"greet": "Hello"}, existing={"greet": "Hej"})
    cfg = make_config(project_root)
    cfg.state_root().mkdir(parents=True, exist_ok=True)
    return cfg


def test_web_op_is_recorded_newest_first(project_root, make_config) -> None:
    cfg = _cfg(project_root, make_config)
    dispatch_op(cfg, "status", {}, actor_role="Admin")
    dispatch_op(cfg, "reconcile", {"dry_run": True, "locales": ["pl"]}, actor_role="Admin")
    rows = read_actions(cfg)
    assert [r["command"] for r in rows] == ["reconcile", "status"]
    assert rows[0]["source"] == "web" and rows[0]["locales"] == ["pl"]
    assert rows[0]["summary"].startswith("preview: ")
    assert read_actions(cfg, command="status")[0]["command"] == "status"


@pytest.mark.slow
def test_page_load_calls_are_not_recorded(project_root, make_config) -> None:
    cfg = _cfg(project_root, make_config)
    for command, body in (("guide", {"skip_provider": True}), ("source-review-queue", {}),
                          ("engine", {"action": "list"}), ("approach", {}), ("undo", {}), ("batches", {}),
                          ("analytics", {"runs_only": True}), ("explain-skip", {})):
        dispatch_op(cfg, command, body, actor_role="Admin")
    assert read_actions(cfg) == []


def test_cli_run_is_recorded(project_root, make_config, monkeypatch) -> None:
    cfg = _cfg(project_root, make_config)
    monkeypatch.setattr("llm_localizator.projects.resolve", lambda *a, **k: cfg)
    monkeypatch.setattr(cli_main, "_run", lambda args: 0)
    assert cli_main.main(["reconcile", "testproj", "--dry-run"]) == 0
    row = read_actions(cfg)[0]
    assert (row["command"], row["source"], row["summary"]) == ("reconcile", "cli", "preview")


def test_log_failure_is_swallowed() -> None:
    class Broken:
        def state_root(self):
            raise OSError("no disk")

    log_action(Broken(), "status", source="cli")
