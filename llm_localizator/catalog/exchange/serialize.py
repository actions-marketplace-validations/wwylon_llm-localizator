"""Export-side serialisers: rows to CSV, XLSX, JSON and XLIFF text.

Moved out of ``export_formats.py`` (GEN-11 P22); that module re-exports every name."""

from __future__ import annotations

import csv
import io
import json
from ...core.xmltext import escape, quoteattr

from ...catalog.state import (
    split_operator_key,
)
from ...projects import ProjectConfig


_META_COLUMNS = ["note", "llmNote", "maxChars", "screen", "image", "fullKey"]


def _fieldnames(locales: list[str]) -> list[str]:
    return (
        ["namespace", "key", "source"]
        + list(locales)
        + _META_COLUMNS
        + [f"status_{loc}" for loc in locales]
        + [f"score_{loc}" for loc in locales]
    )


def _expected_width(n_locales: int) -> int:
    return 3 + n_locales + len(_META_COLUMNS) + 2 * n_locales


def _csv_safe(value: object) -> str:
    """Neutralize Excel formula injection on export cells.

    Only ``=``, ``+``, ``@``, tab, and CR are genuine injection triggers.
    ``-`` is intentionally excluded: negative numbers and hyphen-prefixed
    translations are legitimate content and must round-trip without corruption.
    """
    text = "" if value is None else str(value)
    if text[:1] in {"=", "+", "@", "\t", "\r"}:
        return "'" + text
    return text


def _flat_rows(locales: list[str], rows: list[dict]) -> list[dict]:
    """Handoff rows as flat, formula-safe cell dicts (shared by CSV and xlsx)."""
    out = []
    for row in rows:
        flat = {
            "namespace": row["namespace"],
            "key": row["key"],
            "source": _csv_safe(row["source"]),
            "note": _csv_safe(row["note"]),
            "llmNote": _csv_safe(row["llmNote"]),
            "maxChars": row["maxChars"],
            "screen": row["screen"],
            "image": row["image"],
            "fullKey": row["fullKey"],
        }
        for loc in locales:
            flat[loc] = _csv_safe(row["targets"].get(loc, ""))
            flat[f"status_{loc}"] = row["status"].get(loc, "")
            score = row["score"].get(loc)
            flat[f"score_{loc}"] = "" if score is None else str(score)
        out.append(flat)
    return out


def _csv_text(locales: list[str], rows: list[dict]) -> str:
    columns = _fieldnames(locales)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for flat in _flat_rows(locales, rows):
        writer.writerow(flat)
    return buf.getvalue()


def _xlsx_bytes(locales: list[str], rows: list[dict]) -> bytes:
    """One sheet per namespace, same columns as the CSV handoff."""
    from ..xlsx_exchange import grid_to_xlsx

    flat = _flat_rows(locales, rows)
    by_ns: dict[str, list[dict]] = {}
    for record in flat:
        by_ns.setdefault(record["namespace"], []).append(record)
    sheets = [(ns or "default", recs) for ns, recs in by_ns.items()]
    return grid_to_xlsx(_fieldnames(locales), sheets)


def _json_text(cfg: ProjectConfig, locales: list[str], rows: list[dict]) -> str:
    payload = {
        "format": "llm-localizator-handoff",
        "version": 1,
        "source_locale": cfg.source_locale,
        "locales": list(locales),
        "rows": [
            {
                "namespace": row["namespace"],
                "key": row["key"],
                "source": row["source"],
                "targets": {loc: row["targets"].get(loc, "") for loc in locales},
                "note": row["note"],
                "status": {loc: row["status"].get(loc, "") for loc in locales},
                "score": {loc: row["score"].get(loc) for loc in locales},
            }
            for row in rows
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def _xliff_text(cfg: ProjectConfig, locales: list[str], rows: list[dict]) -> str:
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<xliff version="1.2" xmlns="urn:oasis:names:tc:xliff:document:1.2">',
    ]
    for loc in locales:
        parts.append(
            f"  <file original={quoteattr(cfg.name or 'messages')} "
            f"source-language={quoteattr(cfg.source_locale)} "
            f"target-language={quoteattr(loc)} datatype=\"plaintext\">"
        )
        parts.append("    <body>")
        for row in rows:
            uid = _unit_id(row["namespace"], row["key"])
            meta = " ".join(p for p in (row["note"], row["llmNote"]) if p)
            parts.append(f"      <trans-unit id={quoteattr(uid)}>")
            if meta:
                parts.append(f"        <note>{escape(meta)}</note>")
            parts.append(f"        <source>{escape(row['source'])}</source>")
            parts.append(f"        <target>{escape(row['targets'].get(loc, ''))}</target>")
            parts.append("      </trans-unit>")
        parts.append("    </body>")
        parts.append("  </file>")
    parts.append("</xliff>")
    return "\n".join(parts) + "\n"


def _xliff2_text(cfg: ProjectConfig, locales: list[str], rows: list[dict]) -> str:
    """XLIFF 2.0: one ``file`` per locale; ICU plural messages travel as text."""
    parts = ['<?xml version="1.0" encoding="UTF-8"?>']
    for loc in locales:
        parts.append(
            '<xliff version="2.0" xmlns="urn:oasis:names:tc:xliff:document:2.0" '
            f"srcLang={quoteattr(cfg.source_locale)} trgLang={quoteattr(loc)}>"
        )
        parts.append(f"  <file id={quoteattr('f-' + loc)}>")
        for row in rows:
            uid = _unit_id(row["namespace"], row["key"])
            meta = " ".join(p for p in (row["note"], row["llmNote"]) if p)
            parts.append(f"    <unit id={quoteattr(uid)}>")
            if meta:
                parts.append(f"      <notes><note>{escape(meta)}</note></notes>")
            parts.append("      <segment>")
            parts.append(f"        <source>{escape(row['source'])}</source>")
            parts.append(f"        <target>{escape(row['targets'].get(loc, ''))}</target>")
            parts.append("      </segment>")
            parts.append("    </unit>")
        parts.append("  </file>")
        parts.append("</xliff>")
    return "\n".join(parts) + "\n"


def _unit_id(namespace: str, key: str) -> str:
    return f"{namespace}.{key}" if namespace else key


def _xliff_note_text(unit) -> str:
    parts = []
    for note in [*unit.findall("{*}note"), *unit.findall("{*}notes/{*}note")]:
        text = "".join(note.itertext()).strip()
        if text:
            parts.append(text)
    return " ".join(parts)


def _parse_unit_id(unit_id: str, namespaces: set[str] | None = None) -> tuple[str, str]:
    return split_operator_key(unit_id, namespaces)


def _ext(fmt: str) -> str:
    return {"csv": "csv", "json": "json", "review-html": "html", "xliff": "xliff", "xlsx": "xlsx"}.get(fmt, "csv")
