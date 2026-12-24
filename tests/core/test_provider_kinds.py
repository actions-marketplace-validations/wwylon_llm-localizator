"""The provider kinds are written out once (code health step 7, E4)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import llm_localizator
from llm_localizator.catalog.provenance import PROVIDERS
from llm_localizator.core.provider_kinds import CLOUD_KINDS, CLOUD_SCORER_KINDS, ENGINE_KINDS

PACKAGE = Path(llm_localizator.__file__).parent


def test_the_groups() -> None:
    assert "deepl" in CLOUD_KINDS and "deepl" not in CLOUD_SCORER_KINDS
    assert CLOUD_KINDS < ENGINE_KINDS < PROVIDERS


@pytest.mark.slow
def test_no_module_keeps_its_own_list() -> None:
    """A set or tuple with four cloud kinds is a copy that a new provider would miss."""
    copies = []
    for path in PACKAGE.rglob("*.py"):
        if path.name == "provider_kinds.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.Set, ast.Tuple, ast.List)):
                names = {n.value for n in node.elts if isinstance(n, ast.Constant)}
                if len(names & CLOUD_KINDS) >= 4:
                    copies.append(f"{path.relative_to(PACKAGE).as_posix()}:{node.lineno}")
    assert not copies, copies
