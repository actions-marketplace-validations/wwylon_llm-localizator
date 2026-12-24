"""``escape`` and ``quoteattr`` as in ``xml.sax.saxutils``, which loads the HTTP and e-mail libraries at import.

Every command loads the catalogue adapters, so that import was a third of the start time (code health step 6).
"""

from __future__ import annotations

__all__ = ["escape", "quoteattr"]


def escape(data: str, entities: dict[str, str] | None = None) -> str:
    """``&``, ``<`` and ``>`` as entities, then the replacements of ``entities``."""
    data = data.replace("&", "&amp;").replace(">", "&gt;").replace("<", "&lt;")
    for old, new in (entities or {}).items():
        data = data.replace(old, new)
    return data


def quoteattr(data: str, entities: dict[str, str] | None = None) -> str:
    """The text escaped and put in quotes, for an attribute value."""
    data = escape(data, {**(entities or {}), "\n": "&#10;", "\r": "&#13;", "\t": "&#9;"})
    if '"' not in data:
        return f'"{data}"'
    if "'" not in data:
        return f"'{data}'"
    return '"' + data.replace('"', "&quot;") + '"'
