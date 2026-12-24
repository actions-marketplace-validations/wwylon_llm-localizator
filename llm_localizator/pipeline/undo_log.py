"""What stood in the files before a run wrote to them, so the run can be undone (ADR-201).

``{state}/_undo/<run id>.jsonl``: one line about the run, then one line per written text with its old text, state entry,
score and flag. It is written before the catalogue, so a run that was killed has its lines as well.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..catalog.flags import FlagStore
from ..catalog.io import append_text_line
from ..catalog.jsonl import load_jsonl_objects
from ..catalog.state import now_iso, state_key

__all__ = ["RunChanges", "UndoLog", "list_runs", "read_run"]

_KEEP = 30
_ID = re.compile(r"[0-9a-f]{12}")


def _folder(cfg) -> Path:
    return cfg.state_root() / "_undo"


class UndoLog:
    """Collects the "before" lines of one run. The file appears with the first text that is written."""

    def __init__(self, cfg, run_id: str, command: str, model: str | None = None) -> None:
        self.cfg, self.run_id = cfg, run_id
        self.path = _folder(cfg) / f"{run_id}.jsonl"
        self.head = {"run": run_id, "command": command, "model": model or "", "started": now_iso()}
        # Read now: the run resolves flags and opens new ones while it works.
        self.flags = {(row.get("locale"), row.get("namespace"), row.get("key")): row
                      for row in (FlagStore(cfg.flags_path).rows() if cfg.flags_path else [])}
        self._filled: dict[tuple[str, str], dict] = {}  # per file: what this run's own saves filled in

    def note(self, catalog, state, scores, locale: str, ns: str, source: dict, existing: dict, updates: dict) -> None:
        """Call this right before *updates* go to the file; *existing* is what the file holds now."""
        rows: list[dict] = []
        if not self._filled:
            rows.append(self.head)
        if (locale, ns) not in self._filled:
            # A save also fills the texts that are not translated yet with the source text.
            self._filled[(locale, ns)] = {k: v for k, v in source.items() if k not in existing and k not in updates}
            rows.append({"locale": locale, "namespace": ns, "had_file": _has_file(catalog, locale, ns),
                         "filled": self._filled[(locale, ns)]})
        filled = self._filled[(locale, ns)]
        old_state, old_scores = state.saved(locale), scores.saved(locale)
        for key, after in updates.items():
            sk = state_key(ns, key)
            row = {"locale": locale, "namespace": ns, "key": key, "after": after, "state": old_state.get(sk),
                   "score": old_scores.get(sk), "flag": self.flags.get((locale, ns, key))}
            if key in existing and not (key in filled and existing[key] == filled[key]):
                row["before"] = existing[key]
            rows.append(row)
        first = not self.path.exists()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        append_text_line(self.path, "\n".join(json.dumps(row, ensure_ascii=False) for row in rows))
        if first:
            old = sorted(self.path.parent.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[_KEEP:]
            for path in old:
                path.unlink(missing_ok=True)


def _has_file(catalog, locale: str, ns: str) -> bool:
    path_for = getattr(catalog, "path_for", None)
    return path_for is None or Path(path_for(locale, ns)).is_file()


@dataclass
class RunChanges:
    """One run as its log tells it: the first "before" and the last "after" of every text."""

    head: dict
    texts: dict[tuple[str, str, str], dict] = field(default_factory=dict)
    files: dict[tuple[str, str], dict] = field(default_factory=dict)

    def summary(self) -> dict:
        return {**self.head, "texts": len(self.texts), "locales": sorted({locale for locale, _ns, _key in self.texts})}


def _read(path: Path) -> RunChanges | None:
    rows, _bad = load_jsonl_objects(path)
    if not rows or "run" not in rows[0]:
        return None
    out = RunChanges(rows[0])
    for row in rows[1:]:
        spot = (str(row.get("locale")), str(row.get("namespace")))
        if "key" not in row:
            out.files.setdefault(spot, row)
        elif (*spot, row["key"]) in out.texts:
            out.texts[(*spot, row["key"])]["after"] = row.get("after")
        else:
            out.texts[(*spot, row["key"])] = row
    return out


def list_runs(cfg) -> list[RunChanges]:
    """The runs that can be undone, newest first."""
    folder = _folder(cfg)
    if not folder.is_dir():
        return []
    paths = sorted(folder.glob("*.jsonl"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    return [run for run in map(_read, paths) if run is not None]


def read_run(cfg, run_id: str) -> RunChanges | None:
    if run_id == "last":
        return next(iter(list_runs(cfg)), None)
    path = _folder(cfg) / f"{run_id}.jsonl"
    return _read(path) if _ID.fullmatch(run_id) and path.exists() else None
