"""Without the ``tq`` command (taskqueue / tqdaemon not installed).

Ordinary commands run in this process (``ops/queue_policy.should_enqueue``). The few that
only make sense as queued jobs refuse with a clear message instead of failing obscurely.
"""

from __future__ import annotations

import shutil

import pytest

from llm_localizator.ops import dispatch_op
from llm_localizator.projects import taskqueue

from tests.conftest import setup_project

_REAL_WHICH = shutil.which


@pytest.fixture
def no_tq(monkeypatch):
    def which(name, *args, **kwargs):
        if name in ("tq", "tqdaemon", "taskqueue"):
            return None
        return _REAL_WHICH(name, *args, **kwargs)

    monkeypatch.setattr(taskqueue.shutil, "which", which)
    assert not taskqueue.tq_available()


@pytest.fixture
def cfg(project_root, make_config):
    setup_project(project_root, {"a": "A", "b": "B"}, existing={"a": "B"})
    return make_config(project_root)


def _refused(out: dict) -> str:
    assert out.get("ok") is False, out
    return " ".join(str(x) for x in (out.get("error"), out.get("summary"), *(out.get("lines") or [])))


def test_translate_runs_here_without_tq(no_tq, cfg) -> None:
    out = dispatch_op(cfg, "translate", {"locales": ["pl"], "dry_run": True}, actor_role="Admin")
    assert out.get("ok") is True, out


def test_sync_runs_but_refuses_to_queue_translate(no_tq, cfg) -> None:
    assert dispatch_op(cfg, "sync", {"locales": ["pl"]}, actor_role="Admin").get("ok") is True
    text = _refused(dispatch_op(cfg, "sync", {"locales": ["pl"], "submit_translate": True},
                                actor_role="Admin"))
    assert "tq" in text


def test_documents_run_here_without_tq(no_tq, cfg, project_root) -> None:
    doc = project_root / "docs" / "en" / "intro.md"
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text("# Hello\n\nWorld.\n", encoding="utf-8")
    out = dispatch_op(cfg, "documents", {
        "locales": ["pl"], "doc_dir": str(doc.parent.parent), "submit": True, "confirm": True,
    }, actor_role="Admin")
    assert out.get("ok") is True, out  # like translate, improve and review (code health O12)


def test_web_model_eval_refuses(no_tq, monkeypatch) -> None:
    from llm_localizator.web import model_eval

    monkeypatch.setattr(model_eval, "tq_available", lambda: False)
    out = model_eval.run_bakeoff()
    assert out["ok"] is False
    assert "tq is not on PATH" in out["error"]
