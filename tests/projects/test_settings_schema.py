"""Editor help for ``.llm-localize.toml``: the schema and the reader must agree (ADR-202)."""

from __future__ import annotations

import json
import runpy
import tomllib
from pathlib import Path

import pytest

from llm_localizator.cli.cmd_settings_schema import LINE, NAME, SCHEMA
from llm_localizator.cli.main import main
from llm_localizator.projects import ConfigError, load_config
from llm_localizator.projects.config_schema import OWN, ROWS, SECTIONS

from test_config_types import CORRECT, OTHER_SECTIONS, VALUES

BUILDER = runpy.run_path(str(Path(__file__).parents[2] / "scripts" / "settings_schema.py"), run_name="builder")
START = '[project]\nname = "x"\n[locales]\ntargets = ["pl"]\n'


@pytest.fixture(scope="module")
def problems():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    jsonschema.Draft7Validator.check_schema(schema)
    checker = jsonschema.Draft7Validator(schema)
    return lambda text: [e.message for e in checker.iter_errors(tomllib.loads(text))]


def _with(section: str, key: str, value: str) -> str:
    raw = {"project": {"name": '"x"'}, "locales": {"targets": '["pl"]'}}
    raw.setdefault(section, {})[key] = value
    return "".join(f"[{name}]\n" + "".join(f"{k} = {v}\n" for k, v in rows.items()) for name, rows in raw.items())


def test_the_packaged_file_is_current() -> None:
    assert SCHEMA.read_text(encoding="utf-8") == BUILDER["text"](), "run: python scripts/settings_schema.py --write"


def test_it_covers_every_section_and_setting_with_help() -> None:
    sections = json.loads(SCHEMA.read_text(encoding="utf-8"))["properties"]
    assert set(sections) == set(SECTIONS) | set(OTHER_SECTIONS)
    for name, rule in sections.items():
        assert name not in SECTIONS or set(rule["properties"]) == set(SECTIONS[name])
        missing = [key for key, prop in rule.get("properties", {}).items() if not prop.get("description")]
        assert not missing, f"[{name}] describe in docs/configuration.md: {missing}"


@pytest.mark.slow
def test_what_loads_is_not_marked(problems, tmp_path) -> None:
    """A valid file must never look wrong in the editor. Blank texts for a choice are the only exception."""
    path = tmp_path / ".llm-localize.toml"
    marked = []
    for section, rows in SECTIONS.items():
        for key in rows:
            for value in {*VALUES.values(), CORRECT.get((section, key), '""')}:
                text = _with(section, key, value)
                if value == '""' or not (found := problems(text)):
                    continue
                path.write_text(text, encoding="utf-8")
                try:
                    load_config(path)
                except ConfigError:
                    continue
                marked.append((section, key, value, found))
    # A pattern that is a number is a mistake; the reader happens to turn it into text.
    assert [m[:3] for m in marked] == [("quality", "high_risk_patterns", "[1]")], marked


def test_a_wrong_type_is_marked(problems) -> None:
    kinds = {"string": '"x"', "boolean": "true", "integer": "5", "number": "5", "array": '["x"]', "object": "{ a = 1 }"}
    sections = json.loads(SCHEMA.read_text(encoding="utf-8"))["properties"]
    for section, rows in SECTIONS.items():
        for key, kind in rows.items():
            allowed = sections[section]["properties"][key]["type"]
            allowed = {allowed} if isinstance(allowed, str) else set(allowed)
            allowed |= {"integer", "number"} if allowed & {"integer", "number"} else set()
            for name in set(kinds) - allowed:
                assert problems(_with(section, key, kinds[name])), f"[{section}] {key} = {kinds[name]} ({kind})"


@pytest.mark.parametrize("text", [
    "[prompt]\ndomian = 'x'\n", "[promt]\n", "[locales.roles.pl]\nprimry = 'x'\n", "[budget.rates.m]\ninput = 'x'\n",
    "[catalog]\nformat = 'jsn'\n", "[places]\ndefault = 'maybe'\n", "[text_types.namespaces]\napp = 'uii'\n",
    "[permissions]\ntranslate = [true]\n", "[scan.surfaces.ui]\nmode = 'fix'\n", "[providers.fast]\nurl = 5\n",
])
def test_mistakes_are_marked(problems, text) -> None:
    base = '[project]\nname = "x"\n'
    assert not problems(base) and problems(base + text)


def test_the_examples_in_the_docs_are_not_marked(problems) -> None:
    import re

    doc = (Path(__file__).parents[2] / "docs" / "configuration.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```toml\n(.*?)```", doc, re.S)
    assert len(blocks) > 15
    for block in blocks:
        raw = tomllib.loads(block)
        text = block if "project" in raw else '[project]\nname = "x"\n' + block
        assert not problems(text), block


def test_every_own_setting_is_described_by_the_builder() -> None:
    known = {f"{s}.{k}" for s, rows in SECTIONS.items() for k in rows}
    known |= {f"{'.'.join(place)}.{k}" for place, rows in ROWS.items() for k in rows}
    assert not set(BUILDER["OWN"]) - known
    assert OWN not in BUILDER["KINDS"]


def test_the_command_adds_one_line_and_keeps_the_rest(tmp_path, capsys) -> None:
    path = tmp_path / ".llm-localize.toml"
    body = START.replace("\n", "\r\n").encode() + b"[prompt]\r\ndomian = 5 # a mistake\r\n"
    path.write_bytes(body)
    assert main(["settings-schema", "--config", str(path)]) == 0
    assert path.read_bytes() == body and not (tmp_path / NAME).exists()
    for _ in range(2):  # the second time adds nothing
        assert main(["settings-schema", "--config", str(path), "--write"]) == 0
        assert path.read_bytes() == LINE.encode() + b"\r\n" + body
    assert (tmp_path / NAME).read_text(encoding="utf-8") == SCHEMA.read_text(encoding="utf-8")
    capsys.readouterr()
    assert main(["settings-schema", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["title"]


def test_another_schema_stays(tmp_path) -> None:
    path = tmp_path / ".llm-localize.toml"
    path.write_text("# ours\n#:schema https://example.test/s.json\n" + START, encoding="utf-8")
    assert main(["settings-schema", "--config", str(path), "--write"]) == 1
    assert not (tmp_path / NAME).exists() and "example.test" in path.read_text(encoding="utf-8")
    assert main(["settings-schema", "--config", str(tmp_path / "no.toml")]) == 64
