"""Code health phase 4: CLI, web and MCP build the same TranslateRequest through one builder."""

from __future__ import annotations

import dataclasses

import pytest

from llm_localizator.cli.main import build_parser
from llm_localizator.ops.dispatch_util import FieldError
from llm_localizator.ops.translate_request import translate_request_from
from llm_localizator.ops.types import TranslateRequest


def _cli_request(argv: list[str]) -> TranslateRequest:
    """What ``cmd_translate.run_submit`` builds, without running it."""
    from llm_localizator.cli.cmd_translate import request_from_args

    return request_from_args(build_parser().parse_args(["translate", *argv]))


def test_cli_and_web_build_the_same_request() -> None:
    cli = _cli_request([
        "--locales", "pl,de", "--namespace", "app", "--keys", "a,b", "--engine", "local-4gb",
        "--force", "--only-missing", "--batch-size", "7",
    ])
    web = translate_request_from({
        "locales": ["pl", "de"], "namespace": "app", "keys": "a,b", "engine": "local-4gb",
        "force": True, "onlyMissing": True, "batch_size": "7", "submit": True,
    })
    assert cli == web
    assert cli.engine == "local-4gb"


def test_every_request_field_is_read_by_the_builder() -> None:
    """A new TranslateRequest field must be wired here, or CLI/web/MCP silently drop it (the --engine bug)."""
    probe = {
        "locales": "pl", "collection": "docs", "namespace": "app", "namespaces": "app", "model": "m",
        "batch_size": 3, "force": 1, "flagged": 1, "dry_run": 1, "multi_sample": 2, "manifest": "m.json", "preview": "p",
        "submit": 1, "keys": "k", "pre_translate": 1, "tags": "t", "inline": 1, "icu_only": 1,
        "plain_only": 1, "sample": "layout", "only_missing": 1, "sync": 1, "engine": "e",
    }
    built = translate_request_from(probe)
    default = TranslateRequest()
    unread = [f.name for f in dataclasses.fields(TranslateRequest)
              if getattr(built, f.name) == getattr(default, f.name)]
    assert unread == []


def test_request_engine_reloads_the_project_with_that_engine(project_root, make_config, monkeypatch) -> None:
    """A web request with ``engine`` loads the project with it before the cost gate and the run."""
    import llm_localizator.projects as projects
    from llm_localizator.ops import translate as op_mod
    from tests.conftest import setup_project

    setup_project(project_root, {"greet": "Hello"})
    cfg = make_config(project_root)
    cfg.config_path = project_root / ".llm-localize.toml"
    seen: list = []

    def fake_load(path, *, engine_override=None):
        seen.append(engine_override)
        cfg.engine_override = engine_override
        return cfg

    monkeypatch.setattr(projects, "load_config", fake_load)
    monkeypatch.setattr(op_mod, "_cloud_block", lambda *a, **k: None)
    op_mod.op_translate(cfg, TranslateRequest(locales=["pl"], dry_run=True, engine="local-4gb"))
    assert seen == ["local-4gb"]
    seen.clear()
    op_mod.op_translate(cfg, TranslateRequest(locales=["pl"], dry_run=True, engine="local-4gb"))
    assert seen == []  # already loaded with that engine: no second reload


def test_web_batch_size_must_be_a_whole_number() -> None:
    with pytest.raises(FieldError):
        translate_request_from({"batch_size": "ten"})
    assert translate_request_from({"batch_size": ""}, batch_size=12).batch_size == 12

