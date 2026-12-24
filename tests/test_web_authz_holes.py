"""Code health review 2026-12-05: pending accounts, per-item locales, Translator limits, collection paths."""

from __future__ import annotations

import pytest

from llm_localizator.projects.accounts import AccountStore
from llm_localizator.projects.collections import safe_collection_path

from .conftest import setup_project
from .test_w08 import _request, auth_server  # noqa: F401  (fixture re-export)
from .test_web_authz import _owner, _session


@pytest.mark.parametrize("path", ["/api/settings", "/api/project-config", "/api/glossary", "/api/setup-state"])
def test_pending_account_reads_nothing(auth_server, path) -> None:
    port, cfg = auth_server
    _owner(port)
    store = AccountStore(cfg.state_root())
    store.register("waiting", "password1")
    user = next(u for u in store.list_users() if u.username == "waiting")
    session = store.create_session(store.find_by_id(user.id))
    status, payload, _ = _request(port, path, session=session)
    assert status == 403, (path, payload)


@pytest.mark.parametrize("path", ["/api/verify", "/api/lock"])
def test_item_locales_are_checked(auth_server, path) -> None:
    port, cfg = auth_server
    _owner(port)
    sess = _session(cfg, "tr", "Translator", ["pl"])
    body = {"items": [{"locale": "de", "namespace": "app", "key": "greet"}], "verify": True, "locked": True}
    status, payload, _ = _request(port, path, method="POST", body=body, session=sess)
    assert status == 200 and payload["done"] == 0, payload
    assert "not allowed" in payload["results"][0]["error"]


def test_the_editors_batch_bodies_approve_and_lock(auth_server) -> None:
    """The bodies the page sends: the language once, a list of texts (code health step 6)."""
    port, cfg = auth_server
    _owner(port)
    sess = _session(cfg, "tr", "Translator", ["pl"])
    value = "Dzień dobry"  # saved by a person, so there is a state entry to approve
    saved = {"locale": "pl", "namespace": "app", "key": "greet", "value": value}
    assert _request(port, "/api/save", method="POST", body=saved, session=sess)[0] == 200
    for locked in (True, False):
        body = {"locale": "pl", "locked": locked, "items": [{"namespace": "app", "key": "greet"}]}
        status, payload, _ = _request(port, "/api/lock", method="POST", body=body, session=sess)
        assert status == 200 and payload["results"][0]["ok"] and payload["results"][0]["locked"] is locked, payload
    seen = {"namespace": "app", "key": "greet", "expectedValue": value}
    body = {"locale": "pl", "verify": True, "items": [seen, {**seen, "expectedValue": "another text"}]}
    status, payload, _ = _request(port, "/api/verify", method="POST", body=body, session=sess)
    assert status == 200 and [r["ok"] for r in payload["results"]] == [True, False], payload
    assert payload["results"][1]["conflict"]


@pytest.mark.parametrize("path,body", [
    ("/api/branches/merge", {}),
    ("/api/branches/delete", {}),
    ("/api/branches/archive", {}),
    ("/api/tm/import", {"locale": "pl", "tmx": "<tmx/>"}),
    ("/api/ops/task", {"action": "create", "name": "mine", "assign": ["pl=tr"]}),
    ("/api/ops/task", {"action": "delete", "id": "t1"}),
])
def test_translator_cannot_do_supervisor_work(auth_server, path, body) -> None:
    port, cfg = auth_server
    _owner(port)
    sess = _session(cfg, "tr", "Translator", ["pl"])
    status, payload, _ = _request(port, path, method="POST", body=body, session=sess)
    assert status == 403, (path, payload)


def test_collection_file_write_stays_in_the_callers_locales(auth_server) -> None:
    port, cfg = auth_server
    _owner(port)
    sess = _session(cfg, "tr", "Translator", ["pl"])
    body = {"collection": "docs", "path": "a.md", "text": "x"}  # no locale means the source locale
    status, payload, _ = _request(port, "/api/collection-file", method="POST", body=body, session=sess)
    assert status == 403, payload


@pytest.mark.parametrize("locale", ["../..", "..", "C:/Windows", "/etc", "pl/../..", "xx"])
def test_collection_locale_must_be_configured(tmp_path, make_config, locale) -> None:
    setup_project(tmp_path, {"greet": "Hello"})
    (tmp_path / "docs" / "en").mkdir(parents=True)
    (tmp_path / "docs" / "en" / "a.md").write_text("# a\n", encoding="utf-8")
    cfg = make_config(tmp_path, documents_dir=tmp_path / "docs")
    with pytest.raises(ValueError, match="invalid locale"):
        safe_collection_path(cfg, "legal", locale, "a.md")


def test_collection_path_for_a_configured_locale_still_works(tmp_path, make_config) -> None:
    setup_project(tmp_path, {"greet": "Hello"})
    (tmp_path / "docs" / "en").mkdir(parents=True)
    cfg = make_config(tmp_path, documents_dir=tmp_path / "docs")
    assert safe_collection_path(cfg, "legal", "pl", "a.md") == (tmp_path / "docs" / "pl" / "a.md").resolve()
