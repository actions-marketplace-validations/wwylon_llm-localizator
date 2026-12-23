"""TOML catalog adapter (Hugo ``i18n/{locale}.toml``, go-i18n v2 in TOML) — ADR-179.

Hugo accepts three shapes per message id::

    home = "Home"                     # plain string

    [readingTime]                     # plural table (CLDR categories)
    one = "One minute to read"
    other = "{{ .Count }} minutes to read"
    description = "Shown under the post title"

    [legacy]
    translation = "Old style"         # Hugo < 0.60 form

Like ``go-i18n``, a plural table is handed to the pipeline as a JSON string of its forms so the layers above treat
it as one opaque message; a table with only ``other`` is a plain string. Saving changes only the entries whose text
changed: comments, order and fields this adapter does not model (``description``, ``hash``) stay. New plain strings
go before the first table, as TOML needs.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import tomlkit

from .base import Catalog, FlatMessages
from .go_i18n import _PLURAL_KEYS, _load_translation, _save_translation
from .splice import newline_of, read_source, write_source

__all__ = ["HugoTomlCatalog"]


def _entry_text(value) -> str | None:
    if isinstance(value, str):
        return value
    if not isinstance(value, dict):
        return None
    if isinstance(value.get("translation"), (str, dict)):
        return _load_translation(value["translation"])
    forms = {k: v for k, v in value.items() if k in _PLURAL_KEYS and isinstance(v, str)}
    if not forms:
        return None
    if set(forms) == {"other"}:
        return forms["other"]
    return _load_translation(forms)


class HugoTomlCatalog(Catalog):
    carries_notes = False

    def namespaces(self) -> list[str]:
        return self.discover_namespaces()

    def load(self, locale: str, namespace: str | None = None) -> FlatMessages:
        return self._cached_load(self.path_for(locale, namespace), self._parse)

    @staticmethod
    def _parse(path: Path) -> FlatMessages:
        if not path.exists():
            return {}
        try:
            raw = tomllib.loads(read_source(path)[0])
        except tomllib.TOMLDecodeError as exc:
            raise ValueError(f"{path} is not valid TOML: {exc}") from exc
        out: FlatMessages = {}
        for key, value in raw.items():
            text = _entry_text(value)
            if text is not None:
                out[key] = text
        return out

    def save(self, locale: str, namespace: str | None, messages: FlatMessages) -> None:
        path = self.path_for(locale, namespace)
        path.parent.mkdir(parents=True, exist_ok=True)
        text, encoding = read_source(path) if path.exists() else ("", "utf-8")
        if text:
            self._parse(path)  # raises on a file we cannot read
        doc = tomlkit.parse(text)
        for key in list(doc):
            current = _entry_text(doc[key])
            if current is not None and key not in messages:
                doc.remove(key)
        for key in [k for k in doc if k in messages] + sorted(k for k in messages if k not in doc):
            old, value = doc.get(key), messages[key]
            if old is not None and _entry_text(old) == value:
                continue
            new = _save_translation(value)
            if isinstance(old, dict):
                self._change_table(old, new)
            elif isinstance(new, dict):
                if old is not None:
                    doc.remove(key)
                doc.append(key, self._table(new))
            else:
                doc[key] = new
        out = tomlkit.dumps(doc)
        if newline_of(text) == "\r\n":
            out = re.sub(r"(?<!\r)\n", "\r\n", out)
        read_back = {k: v for k, v in ((k, _entry_text(v)) for k, v in tomllib.loads(out).items()) if v is not None}
        if read_back != messages:
            raise ValueError(f"{path}: the change does not survive a round trip through TOML; the file is not written")
        write_source(path, out, encoding)
        self._bust_cache(path)

    @staticmethod
    def _table(forms: dict):
        table = tomlkit.table()
        for k in ("zero", "one", "two", "few", "many", "other"):
            if k in forms:
                table[k] = forms[k]
        return table

    @staticmethod
    def _change_table(old, new) -> None:
        if "translation" in old:
            old["translation"] = new
            return
        forms = new if isinstance(new, dict) else {"other": new}
        for k in [k for k in old if k in _PLURAL_KEYS and k not in forms]:
            old.remove(k)
        for k, text in forms.items():
            if old.get(k) != text:
                old[k] = text
