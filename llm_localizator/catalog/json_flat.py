"""Flat-JSON catalog adapter.

One JSON object per (locale, namespace) with no nesting -- the i18next default,
and the shape most hand-rolled catalogues use. Keys containing dots are treated
as opaque strings rather than paths, which is the difference from
``json-nested``: ``{"a.b": "x"}`` stays one key here and becomes ``{"a":{"b":…}}``
there.

For a single-file project, omit ``{namespace}`` from the path template:

    path = "locales/{locale}.json"
"""

from __future__ import annotations

import json
from pathlib import Path

from .base import Catalog, FlatMessages
from .io import load_json_object
from .splice import write_like

__all__ = ["JsonFlatCatalog"]


def _is_meta(key: str) -> bool:
    """JSON metadata such as ``$schema`` (inlang/Paraglide message files): never a message to translate."""
    return key.startswith("$")


class JsonFlatCatalog(Catalog):
    def __init__(self, root, path_template: str, source_locale: str = "en") -> None:
        super().__init__(root, path_template, source_locale)
        self.multi_namespace = "{namespace}" in path_template

    def namespaces(self) -> list[str]:
        return self.discover_namespaces()

    def load(self, locale: str, namespace: str | None = None) -> FlatMessages:
        return self._cached_load(self.path_for(locale, namespace), self._parse)

    @staticmethod
    def _parse(path: Path) -> FlatMessages:
        raw = load_json_object(path)
        return {k: v for k, v in raw.items() if isinstance(v, str) and not _is_meta(k)}

    def save(self, locale: str, namespace: str | None, messages: FlatMessages) -> None:
        path = self.path_for(locale, namespace)
        path.parent.mkdir(parents=True, exist_ok=True)
        messages = {k: v for k, v in messages.items() if not _is_meta(k)}
        data: dict = dict(messages)
        old = load_json_object(path) if path.exists() else {}
        if not old and locale != self.source_locale:
            # A new language file gets the source file's metadata ("$schema" for Paraglide/inlang).
            source = self.path_for(self.source_locale, namespace)
            if source.exists():
                old = {k: v for k, v in load_json_object(source).items() if _is_meta(k)}
        if any(not isinstance(v, str) or _is_meta(k) for k, v in old.items()):
            # Numbers, arrays, objects and "$" metadata keys are not messages: keep them, in place.
            data = {k: v if not isinstance(v, str) or _is_meta(k) else messages[k]
                    for k, v in old.items() if not isinstance(v, str) or _is_meta(k) or k in messages}
            data.update({k: v for k, v in messages.items()})
        payload = json.dumps(data, ensure_ascii=False, indent=2)
        write_like(path, payload + "\n")
        self._bust_cache(path)
