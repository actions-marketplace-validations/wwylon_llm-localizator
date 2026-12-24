"""The one parser of ``one {a} other {b}`` (code health step 7, E9)."""

from __future__ import annotations

import pytest

from llm_localizator.core.icu import brace_end, read_branches


def _read(text: str) -> tuple[dict[str, str], str]:
    branches, stop = read_branches(text)
    return {b.selector: text[b.start:b.end] for b in branches}, text[stop:]


@pytest.mark.parametrize("text,found,rest", [
    ("one {a} other {b}", {"one": "a", "other": "b"}, ""),
    (" =0 {none}\n other{# files} ", {"=0": "none", "other": "# files"}, " "),
    ("male {he {name}} other {{x, plural, one {1} other {2}}}", {"male": "he {name}", "other": "{x, plural, one {1} other {2}}"}, ""),
    ("en-US {color} other {colour}", {"en-US": "color", "other": "colour"}, ""),
    ("one {a} other {b", {"one": "a"}, " other {b"),
    ("one {a} } other {b}", {"one": "a"}, " } other {b}"),
    ("= {a}", {}, "= {a}"),
    ("", {}, ""),
])
def test_read_branches(text, found, rest) -> None:
    assert _read(text) == (found, rest)


def test_brace_end() -> None:
    assert brace_end("a {b {c}} d", 2) == 8
    assert brace_end("a {b {c} d", 2) == -1
