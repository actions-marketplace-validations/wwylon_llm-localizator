"""ADR-174: a bare ``web`` with no project of one's own opens the packed demo."""

from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from llm_localizator.cli import cmd_web
from llm_localizator.projects import ConfigError
from llm_localizator.projects.demo import DEMO_NAME
from llm_localizator.projects.registry import unregister_project


@pytest.mark.slow
def test_first_run_second_run_and_removed(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LLM_LOCALIZE_HOME", str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)
    served: list[str] = []
    monkeypatch.setattr(cmd_web, "serve", lambda cfg, **_: served.append(cfg.name) or 0)
    args = argparse.Namespace(project=None, config=None, port=0, no_browser=True, no_marketing=True,
                              paranoid=False)
    assert cmd_web.run(args) == 0
    assert cmd_web.run(args) == 0
    assert served == [DEMO_NAME, DEMO_NAME]
    unregister_project(DEMO_NAME)
    with pytest.raises(ConfigError):
        cmd_web.run(args)
