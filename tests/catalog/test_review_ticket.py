"""Volunteer review round trip with a signed ticket (ADR-193). No network, no server."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from llm_localizator.catalog.exchange.review_ticket import check_ticket, issue_ticket, reviewer_stamp, secret_dir
from llm_localizator.catalog.export_formats import render_export
from llm_localizator.catalog.import_formats import import_json
from llm_localizator.catalog.state import awaiting_approval, is_verified
from llm_localizator.pipeline.recording import provenance_stores

from ..pipeline.test_translate import setup_project


def _page_data(cfg, catalog) -> dict:
    body, *_ = render_export(cfg, catalog, locales=["pl"], fmt="review-html")
    block = re.search(r'<script type="application/json" id="data">(.*?)</script>', body.decode("utf-8"), re.S)
    return json.loads(block.group(1))


def _review_file(data: dict, rows: list[dict], reviewer="Anna", native=True) -> str:
    return json.dumps({"format": "llm-localizator-handoff", "version": 1, "source_locale": "en",
                       "locales": ["pl"], "rows": rows,
                       "review": {"ticket": data["ticket"], "reviewer": reviewer, "native_speaker": native}})


def _seed_state(cfg, catalog) -> None:
    """Give the existing translation a machine state entry, as a translate run would."""
    import_json(cfg, catalog, json.dumps([{"namespace": "app", "key": "greet", "pl": "Hej"}]))
    import_json(cfg, catalog, json.dumps([{"namespace": "app", "key": "greet", "pl": "Cześć"}]))


def _setup(project_root, make_config, make_catalog):
    setup_project(project_root, {"greet": "Hello", "bye": "Goodbye"}, existing={"greet": "Cześć", "bye": "Pa"})
    cfg = make_config(project_root)
    catalog = make_catalog(cfg)
    _seed_state(cfg, catalog)
    return cfg, catalog


def test_page_carries_a_signed_ticket(project_root, make_config, make_catalog) -> None:
    cfg, catalog = _setup(project_root, make_config, make_catalog)
    ticket = _page_data(cfg, catalog)["ticket"]
    assert ticket["locales"] == ["pl"] and "app.greet" in ticket["keys"]
    assert check_ticket(secret_dir(cfg), ticket) is None


def test_unchanged_approval_becomes_a_human_approval(project_root, make_config, make_catalog) -> None:
    cfg, catalog = _setup(project_root, make_config, make_catalog)
    data = _page_data(cfg, catalog)
    row = {"namespace": "app", "key": "greet", "source": "Hello", "targets": {"pl": "Cześć"}, "approved": ["pl"]}
    result = import_json(cfg, catalog, _review_file(data, [row]))
    assert result["approved"] == [{"locale": "pl", "key": "app.greet"}], result
    entry = provenance_stores(cfg).state.entry("pl", "app", "greet")
    assert is_verified(entry) and not awaiting_approval(entry)
    assert entry["verified_by"] == "review:Anna, native"


def test_edited_and_approved_row_is_written_then_approved(project_root, make_config, make_catalog) -> None:
    cfg, catalog = _setup(project_root, make_config, make_catalog)
    data = _page_data(cfg, catalog)
    row = {"namespace": "app", "key": "greet", "source": "Hello", "targets": {"pl": "Witaj"}, "approved": ["pl"]}
    result = import_json(cfg, catalog, _review_file(data, [row], native=False))
    assert result["accepted"] == 1 and result["approved"], result
    assert catalog.load("pl", "app")["greet"] == "Witaj"
    assert provenance_stores(cfg).state.entry("pl", "app", "greet")["verified_by"] == "review:Anna"


def test_forged_ticket_is_refused(project_root, make_config, make_catalog) -> None:
    cfg, catalog = _setup(project_root, make_config, make_catalog)
    data = _page_data(cfg, catalog)
    data["ticket"]["keys"].append("app.other")
    row = {"namespace": "app", "key": "greet", "source": "Hello", "targets": {"pl": "Cześć"}, "approved": ["pl"]}
    result = import_json(cfg, catalog, _review_file(data, [row]))
    assert not result.get("approved")
    assert "changed" in json.dumps(result)
    assert not is_verified(provenance_stores(cfg).state.entry("pl", "app", "greet"))


def test_approval_without_ticket_or_name_is_refused(project_root, make_config, make_catalog) -> None:
    cfg, catalog = _setup(project_root, make_config, make_catalog)
    row = {"namespace": "app", "key": "greet", "source": "Hello", "targets": {"pl": "Cześć"}, "approved": ["pl"]}
    bare = json.dumps({"format": "llm-localizator-handoff", "locales": ["pl"], "rows": [row]})
    assert "ticket" in json.dumps(import_json(cfg, catalog, bare))
    data = _page_data(cfg, catalog)
    assert "reviewer name" in json.dumps(import_json(cfg, catalog, _review_file(data, [row], reviewer=" ")))


def test_edit_only_file_from_the_page_imports_without_a_name(project_root, make_config, make_catalog) -> None:
    """The page always writes a review block; with no approvals the edits import as before."""
    cfg, catalog = _setup(project_root, make_config, make_catalog)
    data = _page_data(cfg, catalog)
    row = {"namespace": "app", "key": "greet", "source": "Hello", "targets": {"pl": "Witaj"}}
    result = import_json(cfg, catalog, _review_file(data, [row], reviewer="", native=False))
    assert result["accepted"] == 1, result
    assert catalog.load("pl", "app")["greet"] == "Witaj"
    assert "approvalErrors" not in result


def test_expired_ticket_still_imports_the_edits(project_root, make_config, make_catalog) -> None:
    cfg, catalog = _setup(project_root, make_config, make_catalog)
    data = _page_data(cfg, catalog)
    data["ticket"] = issue_ticket(secret_dir(cfg), ["pl"], ["app.greet"],
                                  now=datetime.now(timezone.utc) - timedelta(days=40))
    row = {"namespace": "app", "key": "greet", "source": "Hello", "targets": {"pl": "Witaj"}, "approved": ["pl"]}
    result = import_json(cfg, catalog, _review_file(data, [row]))
    assert result["accepted"] == 1
    assert result["approved"] == [] and "expired" in result["approvalErrors"][0]["error"]
    assert not is_verified(provenance_stores(cfg).state.entry("pl", "app", "greet"))


def test_expired_ticket(tmp_path) -> None:
    past = datetime.now(timezone.utc) - timedelta(days=40)
    ticket = issue_ticket(tmp_path, ["pl"], ["app.a"], days=30, now=past)
    assert "expired" in check_ticket(tmp_path, ticket)
    fresh = issue_ticket(tmp_path, ["pl"], ["app.a"], days=30)
    assert check_ticket(tmp_path, fresh) is None


def test_key_outside_the_ticket_is_not_approved(project_root, make_config, make_catalog) -> None:
    cfg, catalog = _setup(project_root, make_config, make_catalog)
    data = _page_data(cfg, catalog)
    data_small = dict(data)
    data_small["ticket"] = issue_ticket(secret_dir(cfg), ["pl"], ["app.bye"])
    row = {"namespace": "app", "key": "greet", "source": "Hello", "targets": {"pl": "Cześć"}, "approved": ["pl"]}
    result = import_json(cfg, catalog, _review_file(data_small, [row]))
    assert result["approved"] == []
    assert result["approvalErrors"][0]["error"] == "not in the review ticket"


def test_reviewer_stamp() -> None:
    assert reviewer_stamp("  Anna  Kowalska ", True) == "review:Anna Kowalska, native"
    assert reviewer_stamp("Anna", "yes") == "review:Anna"
    assert reviewer_stamp("", True) == ""


def test_import_command_path_reports_approvals(project_root, make_config, make_catalog) -> None:
    from llm_localizator.catalog.import_formats import format_import_report, import_documents

    cfg, catalog = _setup(project_root, make_config, make_catalog)
    data = _page_data(cfg, catalog)
    row = {"namespace": "app", "key": "greet", "source": "Hello", "targets": {"pl": "Cześć"}, "approved": ["pl"]}
    result = import_documents(cfg, catalog, [("review-pl.json", _review_file(data, [row]))])
    assert result["approved"] == [{"locale": "pl", "key": "app.greet"}]
    assert any("approved by review:Anna, native: 1" in line for line in format_import_report(result))
