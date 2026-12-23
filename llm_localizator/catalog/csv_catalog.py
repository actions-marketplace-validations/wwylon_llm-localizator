"""CSV catalog adapter.

One CSV file per namespace; the header row names the columns:

    key,en,pl,de,ar
    loginTitle,Sign in,Zaloguj się,Anmelden,تسجيل الدخول
    registerTitle,Create account,...

The ``key`` column is always first. Locale columns may appear in any order.
Missing cells are treated as untranslated (empty string). Saving changes only the
cells of the saved locale: other columns, rows without a key, quoting and line
endings stay as they are.

Typical path template:

    path = "messages/{namespace}.csv"

For a single-namespace project:

    path = "messages/translations.csv"
"""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from .base import Catalog, FlatMessages
from .splice import apply_edits, newline_of, read_source, write_source

__all__ = ["CsvCatalog"]

_KEY_COL = "key"


_CELL = re.compile(r'"(?:[^"]|"")*"[^,\r\n]*|[^,\r\n]*')


def _rows(text: str) -> list[tuple[int, list[tuple[int, int]]]]:
    """``(end of row with its line end, [cell start/end])`` for every row that is not blank."""
    out: list[tuple[int, list[tuple[int, int]]]] = []
    pos = 0
    while pos < len(text):
        cells: list[tuple[int, int]] = []
        while True:
            match = _CELL.match(text, pos)
            assert match is not None
            cells.append(match.span())
            pos = match.end()
            if text[pos: pos + 1] != ",":
                break
            pos += 1
        pos += 2 if text.startswith("\r\n", pos) else 1
        if len(cells) > 1 or cells[0][0] != cells[0][1]:
            out.append((min(pos, len(text)), cells))
    return out


def _read_cell(raw: str) -> str:
    return next(csv.reader(io.StringIO(raw, newline="")), [""])[0] if raw else ""


def _write_cell(value: str, quoted: bool = False) -> str:
    if quoted or any(ch in value for ch in ',"\r\n'):
        return '"' + value.replace('"', '""') + '"'
    return value


class CsvCatalog(Catalog):
    """Translations stored as CSV; one column per locale."""

    def namespaces(self) -> list[str]:
        return self.discover_namespaces()

    # ---- path: no {locale} segment -----------------------------------------

    def path_for(self, locale: str, namespace: str | None = None) -> Path:
        template = self.path_template.replace("{locale}/", "").replace("{locale}", "")
        if namespace is not None and "{namespace}" in template:
            template = template.replace("{namespace}", namespace)
        return self.root / template

    def discover_namespaces(self) -> list[str]:  # type: ignore[override]
        template = self.path_template.replace("{locale}/", "").replace("{locale}", "")
        if "{namespace}" not in template:
            return [""]
        prefix, _, suffix = template.partition("{namespace}")
        base = (self.root / prefix).resolve()
        if not base.is_dir():
            return []
        results = []
        for p in sorted(base.iterdir()):
            tail = suffix.lstrip("/")
            if p.is_file() and tail and p.name.endswith(tail) and p.name != tail:
                results.append(p.name[: -len(tail)])
        return results

    # ---- load ---------------------------------------------------------------

    def load(self, locale: str, namespace: str | None = None) -> FlatMessages:
        path = self.path_for(locale, namespace)
        # Cache the full matrix (all locales), then slice by locale.
        matrix = self._cached_load(path, self._parse_all)
        return {key: row[locale]
                for key, row in matrix.items()  # type: ignore[attr-defined]
                if locale in row and row[locale]}

    @staticmethod
    def _parse_all(path: Path) -> dict:  # type: ignore[return-value]
        """Return {key: {locale: value}} for the whole CSV."""
        if not path.exists():
            return {}
        text = path.read_text(encoding="utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        if reader.fieldnames is None or _KEY_COL not in reader.fieldnames:
            return {}
        matrix: dict[str, dict[str, str]] = {}
        for row in reader:
            key = row.get(_KEY_COL, "").strip()
            if not key:
                continue
            matrix[key] = {col: row[col] for col in reader.fieldnames
                           if col != _KEY_COL and (row.get(col) or "").strip()}
        return matrix  # type: ignore[return-value]

    # ---- save ---------------------------------------------------------------

    def save(self, locale: str, namespace: str | None, messages: FlatMessages) -> None:
        path = self.path_for(locale, namespace)
        text, encoding = read_source(path) if path.exists() else ("", "utf-8")
        nl = newline_of(text)
        if not text.strip():
            text = f"{_KEY_COL},{_write_cell(locale)}{nl}"
        rows = _rows(text)
        names = [_read_cell(text[a:b]) for a, b in rows[0][1]]
        if _KEY_COL not in names:
            raise ValueError(f"{path}: the first row has no {_KEY_COL!r} column (is the file separated by commas?); "
                             "refusing to write it")
        key_at = names.index(_KEY_COL)
        source_at = names.index(self.source_locale) if self.source_locale in names else None
        new_column = locale not in names
        column = len(names) if new_column else names.index(locale)
        edits: list[tuple[int, int, str]] = []
        if new_column:
            edits.append((rows[0][1][-1][1], rows[0][1][-1][1], "," + _write_cell(locale)))

        def cell(cells: list[tuple[int, int]], at: int | None) -> str:
            return _read_cell(text[slice(*cells[at])]) if at is not None and at < len(cells) else ""

        last = {cell(cells, key_at).strip(): i for i, (_end, cells) in enumerate(rows) if i}
        for i, (end, cells) in enumerate(rows[1:], 1):
            key = cell(cells, key_at).strip()
            if (key and key not in messages and cell(cells, column).strip()
                    and (locale == self.source_locale or not cell(cells, source_at).strip())):
                edits.append((cells[0][0], end, ""))  # the text is no longer in the source language
                continue
            value = messages.get(key, "") if key else ""
            if key and last[key] != i:
                value = cell(cells, column)  # the same key again further down: that row counts
            if column < len(cells):
                raw = text[slice(*cells[column])]
                if key and _read_cell(raw) != value and (value or _read_cell(raw).strip()):
                    edits.append((*cells[column], _write_cell(value, raw.startswith('"'))))
            elif value or (new_column and len(cells) == len(names)):
                gap = "," * (column - len(cells) + 1)
                edits.append((cells[-1][1], cells[-1][1], gap + _write_cell(value)))
        added = ""
        for key in messages:  # new keys go at the end
            if key not in last:
                row = [""] * max(len(names), column + 1)
                row[key_at], row[column] = _write_cell(key), _write_cell(messages[key])
                added += ",".join(row) + nl
        if added:
            edits.append((len(text), len(text), ("" if text.endswith(("\n", "\r")) else nl) + added))
        write_source(path, apply_edits(text, edits), encoding)
        self._bust_cache(path)

    # ---- locales_present ----------------------------------------------------

    def locales_present(self) -> list[str]:
        found: set[str] = set()
        for ns in self.namespaces():
            path = self.path_for("", ns)
            if not path.exists():
                continue
            text = path.read_text(encoding="utf-8-sig")
            reader = csv.DictReader(io.StringIO(text))
            if reader.fieldnames:
                for col in reader.fieldnames:
                    if col != _KEY_COL and col != self.source_locale:
                        found.add(col)
        return sorted(found)
