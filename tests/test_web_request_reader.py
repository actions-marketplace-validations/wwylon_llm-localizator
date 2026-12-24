"""Wrong or mixed request fields over HTTP (code health step 7)."""

from __future__ import annotations

import pytest

from .test_w08 import _request, auth_server  # noqa: F401  (fixture re-export)
from .test_web_authz import _owner, _session


@pytest.mark.parametrize("command", ["find-replace", "suggest", "draft", "source-diff", "apply-near", "bulk-clear"])
def test_the_single_language_is_checked_next_to_the_list(auth_server, command) -> None:
    """Handlers of one text prefer ``locale``; a permitted ``locales`` next to it must not open another language."""
    port, cfg = auth_server
    _owner(port)
    sess = _session(cfg, "tr", "Supervisor", ["pl"])
    body = {"locales": ["pl"], "locale": "de", "namespace": "app", "key": "greet", "find": "a", "replace": "b",
            "dry_run": True}
    status, payload, _ = _request(port, f"/api/ops/{command}", method="POST", body=body, session=sess)
    assert status == 403 and "de" in payload["error"], (status, payload)


def test_a_wrong_number_is_a_400(auth_server) -> None:
    port, _cfg = auth_server
    _owner(port)
    sess = _session(_cfg, "boss", "Admin", [])
    status, payload, _ = _request(port, "/api/ops/review-risk", method="POST", body={"limit": "abc"}, session=sess)
    assert status == 400 and "limit" in payload["error"], (status, payload)


def test_retranslate_takes_one_language_as_text(auth_server) -> None:
    port, cfg = auth_server
    _owner(port)
    sess = _session(cfg, "boss", "Admin", [])
    status, payload, _ = _request(port, "/api/retranslate", method="POST", session=sess,
                                  body={"locales": "pl", "dry_run": True})
    assert status == 200, payload
