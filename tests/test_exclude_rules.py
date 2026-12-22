"""C-004: [exclude] key globs and source regexes."""

from __future__ import annotations

import pytest

from llm_localizator.projects.config import ConfigError, load_config


def _toml(extra: str) -> str:
    nl = chr(10)
    return nl.join([
        "[project]", 'name = "demo"', 'source_locale = "en"', "",
        "[catalog]", 'format = "json-nested"', 'path = "messages/{locale}/{namespace}.json"', "",
        "[locales]", 'targets = ["de"]', "", "[provider]", 'kind = "null"', "", extra, "",
    ])


def _cfg(tmp_path, extra):
    p = tmp_path / ".llm-localize.toml"
    p.write_text(_toml(extra), encoding="utf-8")
    return load_config(p)


def test_key_glob_and_namespace(tmp_path):
    cfg = _cfg(tmp_path, '[exclude]\nkeys = ["legal/**", "*.brand"]'.replace("\n", chr(10)))
    assert cfg.is_skipped("legal", "terms")
    assert cfg.is_skipped("legal/eu", "x")
    assert cfg.is_skipped("app", "brand")
    assert not cfg.is_skipped("app", "title")


def test_source_regex_needs_source(tmp_path):
    cfg = _cfg(tmp_path, '[exclude]\nsource_regex = ["^https?://"]')
    assert cfg.is_skipped("app", "link", "https://example.com")
    assert not cfg.is_skipped("app", "link", "Open the link")
    assert not cfg.is_skipped("app", "link")


def test_bad_regex_and_unknown_key(tmp_path):
    with pytest.raises(ConfigError, match="not a valid regex"):
        _cfg(tmp_path, '[exclude]\nsource_regex = ["("]')
    with pytest.raises(ConfigError):
        _cfg(tmp_path, '[exclude]\nbogus = ["x"]')


def test_default_is_empty(tmp_path):
    cfg = _cfg(tmp_path, "")
    assert cfg.exclude_keys == () and cfg.exclude_source == ()
    assert not cfg.is_skipped("app", "x", "anything")


def test_source_regex_hides_the_same_key_everywhere(tmp_path):
    """Code health P1: a source-text skip rule hides one key in status, translate work and the editor."""
    import json
    from types import SimpleNamespace

    from llm_localizator.catalog import catalog_for
    from llm_localizator.ops.status import collect, collect_missing
    from llm_localizator.web.index import MessageIndex

    (tmp_path / "messages" / "en").mkdir(parents=True)
    (tmp_path / "messages" / "en" / "app.json").write_text(
        json.dumps({"link": "https://example.com", "title": "Hello"}), encoding="utf-8")
    cfg = _cfg(tmp_path, '[exclude]\nsource_regex = ["^https?://"]')
    catalog = catalog_for(cfg)
    assert next(r for r in collect(cfg, catalog) if r.locale == "de").total == 1
    assert [k for _ns, k, _r in collect_missing(cfg, catalog)["de"]] == ["title"]
    st = SimpleNamespace(cfg=cfg, catalog=catalog)
    assert MessageIndex.build_row(st, ["de"], "app", "link") is None
