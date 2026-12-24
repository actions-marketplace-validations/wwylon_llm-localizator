"""Every job that loads a model can be queued (ADR-28), and queue files run commands that exist."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from llm_localizator.cli.main import build_parser
from llm_localizator.ops.manifest import build_commands_manifest
from llm_localizator.projects.config import ProjectConfig
from llm_localizator.projects.taskqueue import generate_blueprint

_BLUEPRINTS = Path(__file__).resolve().parents[2] / "experiments" / "operator_queue"
_MODEL_JOBS = ("translate", "improve", "review", "documents", "rescore", "bakeoff")


def _queued_commands() -> dict[str, set[str]]:
    """``{command: {queue files}}`` for the files that start our own program."""
    found: dict[str, set[str]] = {}
    for path in _BLUEPRINTS.glob("*.yaml"):
        task = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        program = re.split(r"[\\/]", str(task.get("command") or ""))[-1].removesuffix(".exe")
        if program in ("llm-localizator", "llm-localize") and task.get("args"):
            found.setdefault(str(task["args"][0]), set()).add(path.name)
    return found


@pytest.mark.parametrize("job", _MODEL_JOBS)
def test_every_model_job_can_be_queued(job) -> None:
    cfg = ProjectConfig(root=Path("/proj"), name="demo", targets=["pl"], models={"default": "llama3.2"})
    command = yaml.safe_load(generate_blueprint(cfg, job))["args"][0]
    assert command == f"run-{job}"
    assert command in build_commands_manifest(build_parser())["commands"]


@pytest.mark.skipif(not _BLUEPRINTS.is_dir(), reason="the queue files are not in the public repository")
def test_queue_files_run_commands_that_exist() -> None:
    known = set(build_commands_manifest(build_parser())["commands"])
    unknown = {name: files for name, files in _queued_commands().items() if name not in known}
    assert not unknown


def test_manifest_marks_llm_commands() -> None:
    cmds = build_commands_manifest(build_parser())["commands"]
    for name in ("translate", "improve", "rescore"):
        assert cmds[name].get("llm") is True or cmds[name].get("group") in {"Translate", "LLM Pipeline", "LLM"}
