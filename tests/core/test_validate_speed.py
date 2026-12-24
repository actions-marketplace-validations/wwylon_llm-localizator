"""Validating many texts against a big glossary compiles each pattern once (code health step 6)."""

from __future__ import annotations

import re

from llm_localizator.core.validate import glossary_violations


def test_a_big_glossary_is_compiled_once(monkeypatch) -> None:
    # More terms than the 512 patterns ``re`` keeps, all of them in the text.
    terms = {f"term{i}": {"pl": f"słowo{i}", "pl_forbidden": [f"zły{i}"]} for i in range(600)}
    source, translated = " ".join(terms), " ".join(f"słowo{i}" for i in range(600))
    glossary = {"terms": terms}
    assert glossary_violations(source, translated, glossary, "pl") == []

    compiled: list[str] = []
    original = re._compiler.compile
    monkeypatch.setattr(re._compiler, "compile", lambda p, flags=0: compiled.append(p) or original(p, flags))
    assert glossary_violations(source, translated, glossary, "pl") == []
    assert len(compiled) < 20, compiled[:5]
