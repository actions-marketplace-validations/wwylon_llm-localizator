"""Every setting with every wrong type: one clear message, never a Python error (code health step 7, E7)."""

from __future__ import annotations

import pytest

from llm_localizator.projects import ConfigError, load_config
from llm_localizator.projects.config_schema import NUMBER, OWN, ROWS, SECTIONS, TABLE, TEXT, TEXT_OR_NUMBER, TEXTS

VALUES = {"number": "5", "list": "[1]", "table": "{ a = 1 }", "flag": "true", "text": '"x"', "blank": '""', "nan": "nan"}
OTHER_SECTIONS = ("voice", "exclude", "validate", "org", "git_host", "engine", "qa", "text_models", "text_types", "places",
                  "permissions", "ownership", "workflows", "providers", "collections")


def _load(tmp_path, tables: dict[str, dict[str, str]], first: str = ""):
    path = tmp_path / ".llm-localize.toml"
    text = first + "".join(f"[{name}]\n" + "".join(f"{k} = {v}\n" for k, v in rows.items()) for name, rows in tables.items())
    path.write_text(text, encoding="utf-8")
    return load_config(path)


def _base() -> dict[str, dict[str, str]]:
    return {"project": {"name": '"x"'}, "locales": {"targets": '["pl"]'}}


@pytest.mark.parametrize("section", SECTIONS)
def test_a_wrong_type_is_a_clear_error(tmp_path, section) -> None:
    for key, kind in SECTIONS[section].items():
        for name, value in VALUES.items():
            tables = _base()
            tables.setdefault(section, {})[key] = value
            try:
                _load(tmp_path, tables)
            except ConfigError as exc:
                assert key[:5] in str(exc) or section in str(exc), (key, name, str(exc))
                continue
            allowed = {TEXT: {"text", "blank"}, TEXTS: {"text", "blank"}, TABLE: {"table"}}.get(kind)
            assert allowed is None or name in allowed, f"[{section}] {key} = {value} was accepted"


@pytest.mark.parametrize("section", [*SECTIONS, *OTHER_SECTIONS])
def test_a_section_must_be_a_table(tmp_path, section) -> None:
    tables = {k: v for k, v in _base().items() if k != section}
    for value in ("5", "[1]", "true", '"x"'):
        with pytest.raises(ConfigError):
            _load(tmp_path, tables, f"{section} = {value}\n")


@pytest.mark.parametrize("place,row,fields", [(p, "pl" if p[0] == "locales" else "x", f) for p, f in ROWS.items()])
def test_rows_are_checked_too(tmp_path, place, row, fields) -> None:
    for key, kind in fields.items():
        for name, value in VALUES.items():
            path = tmp_path / ".llm-localize.toml"
            path.write_text('[project]\nname = "x"\n[locales]\ntargets = ["pl"]\n'
                            f"[{'.'.join(place)}.{row}]\n{key} = {value}\n", encoding="utf-8")
            try:
                load_config(path)
            except ConfigError:
                continue
            allowed = {TEXT: {"text", "blank"}, NUMBER: {"number", "nan"}, TABLE: {"table"}}.get(kind)
            assert allowed is None or name in allowed, f"{place} {key} = {value} was accepted"


@pytest.mark.parametrize("section,key,value", [
    ("text_types", "namespaces", '{ app = { b = 1 } }'), ("text_types", "collections", '{ app = ["ui"] }'),
    ("locales", "providers", "{ pl = 5 }"), ("places", "default", "5"), ("places", "x", "5"),
    ("text_models", "namespaces", "{ app = 5 }"), ("ownership", "app", "{ a = 1 }"), ("permissions", "x", "5"),
    ("workflows", "x", "5"), ("exclude", "keys", "5"), ("voice", "tone", "5"), ("org", "use", '"x"'), ("engine", "id", "5"),
])
def test_other_sections_give_a_clear_error(tmp_path, section, key, value) -> None:
    tables = _base()
    tables.setdefault(section, {})[key] = value
    with pytest.raises(ConfigError):
        _load(tmp_path, tables)


#: A correct value where "any text" is not enough.
CORRECT = {
    ("catalog", "format"): '"json-flat"', ("catalog", "path"): '"messages/{locale}.json"', ("catalog", "standard"): '"icu"',
    ("catalog", "namespaces"): '["app"]', ("locales", "fallbacks"): '{ pl = "en" }', ("locales", "pivots"): '{ pl = "en" }',
    ("locales", "prompt_family"): '{ pl = "mt_chat" }', ("locales", "providers"): '{ pl = "default" }',
    ("notify", "format"): '"slack"', ("notify", "webhook"): '"https://example.test/hook"', ("delivery", "require"): '"verified"',
    ("apply", "mode"): '"request"', ("source_policy", "decisions_in"): '"code"', ("source_policy", "source_edits"): '"never"',
    ("scan", "adapter"): '"next-intl"', ("project", "source_locale"): '"en"', ("provider", "kind"): '"ollama"',
    ("quality", "score_provider"): '"default"', ("prompt", "tm_shared"): '["a", "b"]', ("prompt", "glossary_shared"): '["a.json"]',
    ("bridge", "mode"): '"en"', ("git_host", "kind"): '"github"', ("web", "runtime_path"): '"static/i18n.js"',
}


@pytest.mark.parametrize("section", SECTIONS)
def test_a_correct_value_loads(tmp_path, section) -> None:
    """The table must not refuse what the documentation allows."""
    plain = {TEXT: '"x"', TEXTS: '["x"]', TABLE: "{ temperature = 0.2 }", NUMBER: "60", TEXT_OR_NUMBER: '"30m"'}
    for key, kind in SECTIONS[section].items():
        if kind == OWN:
            continue
        tables = _base()
        tables.setdefault(section, {})[key] = CORRECT.get((section, key), plain[kind])
        _load(tmp_path, tables)


def test_named_providers_are_checked_too(tmp_path) -> None:
    with pytest.raises(ConfigError, match=r"\[providers.fast\] url must be text"):
        _load(tmp_path, {**_base(), "providers.fast": {"url": "5"}})


def test_the_message_names_the_setting_and_the_value(tmp_path) -> None:
    with pytest.raises(ConfigError, match=r"\[prompt\] domain must be text in quotes, not 5"):
        _load(tmp_path, {**_base(), "prompt": {"domain": "5"}})


def test_keep_alive_may_be_a_number(tmp_path) -> None:
    assert _load(tmp_path, {**_base(), "provider": {"keep_alive": "-1"}}).provider.keep_alive == -1
