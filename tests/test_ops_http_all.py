"""Every Operations command through the real web route ``POST /api/ops/<name>``.

``tests/ops/test_dispatch_all.py`` calls ``dispatch_op`` directly; this file goes through the
HTTP handler the browser uses (body parsing, role and locale checks, server-side caches), so a
command that works in dispatch but breaks on the web route is caught. Bodies are the same
safe, dry-run bodies.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from llm_localizator.cli.main import build_parser
from llm_localizator.ops import build_commands_manifest
from llm_localizator.projects import load_config
from llm_localizator.web import build_state
from llm_localizator.web.server import _Handler

from .conftest import setup_project
from .ops.test_dispatch_all import _safe_body

CONFIG = """
[project]
name = "demo"

[catalog]
path = "messages/{locale}/{namespace}.json"

[locales]
targets = ["pl"]

[provider]
kind = "null"

[state]
dir = "messages/.state"
"""

_COMMANDS = sorted(build_commands_manifest(build_parser())["commands"])


@pytest.fixture(scope="module")
def http_project(tmp_path_factory):
    root = tmp_path_factory.mktemp("ops_http_all")
    (root / ".llm-localize.toml").write_text(CONFIG, encoding="utf-8")
    setup_project(root, {"a": "A"}, existing={"a": "B"})
    cfg = load_config(root / ".llm-localize.toml")
    handler = type("Handler", (_Handler,), {
        "states": {"demo": build_state(cfg)},
        "default_project": "demo",
    })
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield root, server.server_address[1]
    server.shutdown()


def _post(port: int, path: str, body: dict) -> tuple[int, str]:
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")


@pytest.mark.slow
@pytest.mark.parametrize("command", _COMMANDS)
def test_every_ops_command_over_http(http_project, command: str) -> None:
    root, port = http_project
    status, text = _post(port, f"/api/ops/{command}", _safe_body(command, root))
    assert status < 500, f"{command}: HTTP {status}: {text[:300]}"
    assert "Traceback" not in text, f"{command}: {text[:300]}"
    if text.lstrip().startswith("{"):
        payload = json.loads(text)
        assert "unknown operation" not in str(payload.get("error") or ""), command
        assert payload.get("ok") is True or payload.get("error") or payload.get("summary"), command
