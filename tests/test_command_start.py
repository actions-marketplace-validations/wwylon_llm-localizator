"""Starting a command loads only what it needs (code health step 6)."""

from __future__ import annotations

import random
import subprocess
import sys
from xml.sax import saxutils

import pytest

from llm_localizator.core import xmltext

from .conftest import setup_project


@pytest.mark.slow
def test_the_command_line_does_not_load_every_operation() -> None:
    code = (
        "import sys, llm_localizator.cli.main as m; m.build_parser();"
        "print('\\n'.join(sys.modules))"
    )
    loaded = set(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.split())
    heavy = {"llm_localizator.ops.dispatch", "llm_localizator.pipeline.improve", "llm_localizator.scan",
             "urllib.request", "http.client"}
    assert not heavy & loaded


@pytest.mark.slow
def test_a_command_that_reads_a_project_does_not_load_the_web_server(tmp_path) -> None:
    setup_project(tmp_path, {"a": "A"})
    (tmp_path / ".llm-localize.toml").write_text(
        '[project]\nname = "x"\n[catalog]\npath = "messages/{locale}/{namespace}.json"\n[locales]\ntargets = ["pl"]\n',
        encoding="utf-8")
    code = (
        "import sys, importlib; m = importlib.import_module('llm_localizator.cli.main');"
        f"rc = m.main(['status', '--config', {str(tmp_path / '.llm-localize.toml')!r}]);"
        "print('MODULES', rc, *sys.modules)"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    _, rc, *loaded = next(line for line in out.splitlines() if line.startswith("MODULES")).split()
    assert rc == "0"
    assert not {"llm_localizator.web", "llm_localizator.ops.dispatch", "llm_localizator.pipeline.translate"} & set(loaded)


def test_the_ops_package_still_offers_its_names() -> None:
    from llm_localizator import ops

    for name in ops.__all__:
        assert getattr(ops, name) is not None
    with pytest.raises(AttributeError):
        ops.no_such_name  # noqa: B018


def test_xml_escaping_is_the_same_as_the_standard_library() -> None:
    rng = random.Random(1)
    for _ in range(3000):
        text = "".join(rng.choice("a&<>\"'\n\r\t;é&amp;") for _ in range(rng.randint(0, 12)))
        assert xmltext.escape(text) == saxutils.escape(text)
        assert xmltext.escape(text, {'"': "&quot;"}) == saxutils.escape(text, {'"': "&quot;"})
        assert xmltext.quoteattr(text) == saxutils.quoteattr(text)
        assert xmltext.quoteattr(text, {"é": "&#233;"}) == saxutils.quoteattr(text, {"é": "&#233;"})


def test_a_provider_error_is_still_a_message_and_not_a_traceback(monkeypatch, capsys) -> None:
    import importlib
    import types

    cli = importlib.import_module("llm_localizator.cli.main")  # the package has a function of that name
    from llm_localizator.providers.base import OutputLimitError

    def fail(_args):
        raise OutputLimitError("answer was cut")

    monkeypatch.setattr(cli.importlib, "import_module", lambda *_a: types.SimpleNamespace(cmd=fail))
    monkeypatch.setattr(cli, "_DIRECT_COMMANDS", {"status": ("x", "cmd")})
    assert cli.main(["status"]) == cli.EXIT_ERRORS
    assert "answer was cut" in capsys.readouterr().err
