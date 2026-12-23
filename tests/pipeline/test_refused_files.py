"""A file that would lose content is left alone by every way of writing; the others are written (ADR-194)."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from llm_localizator.catalog import catalog_for
from llm_localizator.catalog.json_nested import JsonNestedCatalog
from llm_localizator.catalog.roundtrip import LossyWriteError
from llm_localizator.catalog.state import StateStore, make_entry, needs_translation
from llm_localizator.catalog.yaml_nested import YamlNestedCatalog
from llm_localizator.core.hash import src_hash
from llm_localizator.core.plurals import format_to_hash, hash_to_format, older_plural_reading
from llm_localizator.pipeline.improve import run_improve
from llm_localizator.pipeline.translate import run_translation
from llm_localizator.projects import load_config
from llm_localizator.providers import NullProvider

from ..conftest import tagged

CONFIG = """
[project]
name = "demo"
data_home = "project"
[catalog]
format = "{fmt}"
path = "{path}"
[locales]
targets = ["pl"]
[state]
dir = ".state"
"""


@pytest.fixture
def two_files(tmp_path: Path, monkeypatch):
    """``bad`` holds something the adapter drops (a stand-in: every real adapter keeps everything)."""
    (tmp_path / ".llm-localize.toml").write_text(
        CONFIG.format(fmt="json-nested", path="m/{locale}/{namespace}.json"), encoding="utf-8")
    for loc, name, data in (("en", "good", {"a": "Open"}), ("en", "bad", {"b": "Close"}),
                            ("pl", "good", {}), ("pl", "bad", {"DROP": "precious"})):
        path = tmp_path / "m" / loc / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    real = JsonNestedCatalog.load
    monkeypatch.setattr(JsonNestedCatalog, "load", lambda self, loc, ns=None: {
        k: v for k, v in real(self, loc, ns).items() if k != "DROP"})
    save = JsonNestedCatalog.save.__wrapped__

    def forgetful(self, locale, namespace, messages):
        self.path_for(locale, namespace).unlink(missing_ok=True)
        save(self, locale, namespace, messages)

    forgetful.__name__ = "save"
    cls = type("Forgetful", (JsonNestedCatalog,), {"save": forgetful})
    from llm_localizator import catalog as package

    monkeypatch.setattr(package, "build_catalog", lambda _fmt, *a, **k: cls(*a, **k), raising=False)
    cfg = load_config(tmp_path / ".llm-localize.toml")
    return cfg, cls(cfg.root, "m/{locale}/{namespace}.json", "en"), tmp_path / "m" / "pl"


def _provider() -> NullProvider:
    return NullProvider(handler=tagged)


def test_translate_skips_the_refused_file_before_paying(two_files, silent) -> None:
    cfg, catalog, pl = two_files
    lines: list[str] = []
    provider = _provider()
    result = run_translation(cfg, catalog, provider, ignore_min_keys=True, report=lines.append)
    assert json.loads((pl / "bad.json").read_text(encoding="utf-8")) == {"DROP": "precious"}
    assert json.loads((pl / "good.json").read_text(encoding="utf-8")).keys() == {"a"}, lines
    assert result.written == 1 and len(result.refused) == 1 and result.exit_code == 1
    assert not [c for c in provider.calls if "Close" in c.prompt]
    assert any("bad.json is not written" in line and "precious" in line for line in lines)


def test_a_refusal_at_flush_leaves_state_alone_and_writes_the_rest(two_files, monkeypatch) -> None:
    cfg, catalog, pl = two_files
    monkeypatch.setattr(type(catalog), "refused", lambda self, *_a: None)  # as if found only while writing
    result = run_translation(cfg, catalog, _provider(), ignore_min_keys=True, report=lambda _l: None)
    assert json.loads((pl / "bad.json").read_text(encoding="utf-8")) == {"DROP": "precious"}
    assert json.loads((pl / "good.json").read_text(encoding="utf-8")).keys() == {"a"}
    store = StateStore(cfg.state_root())
    assert store.entry("pl", "good", "a") and not store.entry("pl", "bad", "b")
    assert result.written == 1 and len(result.refused) == 1
    again = run_translation(cfg, catalog, _provider(), ignore_min_keys=True, report=lambda _l: None)
    assert not again.aborted and again.total == 1  # no half-written flush blocks the next run


def test_improve_skips_the_refused_file(two_files) -> None:
    cfg, catalog, pl = two_files
    before = {"b": "Zamknij", "DROP": "precious"}
    (pl / "bad.json").write_text(json.dumps(before), encoding="utf-8")
    store = StateStore(cfg.state_root())
    store.record("pl", "bad", "b", make_entry("Close", "x"))
    store.save("pl")
    provider = _provider()
    result = run_improve(cfg, catalog, provider, keys=["bad.b"], report=lambda _l: None)
    assert result.exit_code == 1 and "is not written" in result.details[0] and not provider.calls
    assert json.loads((pl / "bad.json").read_text(encoding="utf-8")) == before


def test_web_save_says_why(two_files) -> None:
    from llm_localizator.web import build_state
    from llm_localizator.web.server import _Handler

    cfg, catalog, pl = two_files
    app = build_state(cfg)
    app.catalog = catalog
    handler = type("Handler", (_Handler,), {
        "states": {"demo": app}, "default_project": "demo", "session_token": "secret-token"})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        body = {"project": "demo", "locale": "pl", "namespace": "bad", "key": "b", "value": "Zamknij"}
        request = urllib.request.Request(f"{base}/api/save", json.dumps(body).encode(), {
            "Content-Type": "application/json", "X-LLM-Token": "secret-token"})
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(request, timeout=10)
        answer = json.loads(err.value.read())
        assert err.value.code == 409 and "would lose" in answer["error"] and "Traceback" not in answer["error"]
    finally:
        server.shutdown()
        server.server_close()
    assert json.loads((pl / "bad.json").read_text(encoding="utf-8")) == {"DROP": "precious"}


def test_a_whole_file_rewrite_obeys_the_rule(tmp_path: Path) -> None:
    path = tmp_path / "pl.yml"
    text = "a: &x {k: Jeden}  # keep me\nb: *x\n"
    path.write_text(text, encoding="utf-8")
    cat = YamlNestedCatalog(tmp_path, "{locale}.yml", "en")
    with pytest.raises(LossyWriteError, match="keep me"):
        cat.save("pl", "", {"a.k": "Dwa", "b.k": "Trzy"})
    assert path.read_text(encoding="utf-8") == text
    cat.allow_lossy = True
    cat.save("pl", "", {"a.k": "Dwa", "b.k": "Trzy"})
    assert cat.load("pl", "") == {"a.k": "Dwa", "b.k": "Trzy"}


@pytest.mark.parametrize("fmt", ["%d", "%n", "%(n)s"])
@pytest.mark.parametrize("shape", [
    "{} files", "'{}' files", "''{}'' x", "'{}", "{}'", "l'{} a", "# {}", "'#' {}", "'#", "#'{}'", "{}{}", "##", "'#'{}'#'"])
def test_number_and_literal_hash_survive(fmt: str, shape: str) -> None:
    text = shape.replace("{}", fmt)
    assert hash_to_format(format_to_hash(text, fmt), fmt) == text
    assert older_plural_reading(format_to_hash(text, fmt)) == text.replace(fmt, "#")


def test_texts_read_differently_since_0_6_13_are_not_outdated(tmp_path: Path) -> None:
    (tmp_path / "res/values-en").mkdir(parents=True)
    (tmp_path / "res/values-en/strings.xml").write_text(
        "<resources>\n<string name=\"a\">One\n        two</string>\n<plurals name=\"p\"><item quantity=\"other\">#1:\n"
        "  %d</item></plurals></resources>", encoding="utf-8")
    (tmp_path / ".llm-localize.toml").write_text(
        CONFIG.format(fmt="android-xml", path="res/values-{locale}/strings.xml"), encoding="utf-8")
    source = catalog_for(load_config(tmp_path / ".llm-localize.toml")).load("en", "")
    assert source["a"] == "One two"
    old = {"a": "One\n        two", "p": "{n, plural, other {#1:\n  #}}"}
    for key, text in old.items():
        entry = {**make_entry(text, "x", status="human"), "src_sha": src_hash(text)}
        assert not needs_translation(source[key], entry), key
        assert needs_translation(source[key] + " new", entry), key
