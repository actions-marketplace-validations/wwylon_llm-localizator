"""What a run left behind: scores of its texts, coverage and cost, kept in its record for comparisons (ADR-203)."""

from __future__ import annotations

from collections import Counter
from typing import Any

from ..catalog import ScoreStore, catalog_for
from ..catalog.budget import spent_here
from ..catalog.scores import quality_score_of
from .run_manifest import RunManifest
from .undo_log import read_run

__all__ = ["finish_record"]


def finish_record(cfg, manifest: RunManifest) -> None:
    """Add the outcome and write the record. Call it after ``manifest.finish``."""
    try:
        manifest.outcome = _outcome(cfg, manifest)
    except (OSError, ValueError, KeyError) as exc:
        manifest.notes.append(f"outcome not recorded: {exc}")  # the run itself is done and must not fail here
    manifest.write(cfg.state_root())


def _outcome(cfg, manifest: RunManifest) -> dict[str, Any]:
    usd, unknown = spent_here(cfg.budget_root())
    before_usd, before_unknown = manifest.spent_before.get(str(cfg.budget_root()), (0.0, 0))
    return {
        "score": _scores(cfg, manifest.run_id),
        "coverage": _coverage(cfg, manifest.locales),
        "cost": {"usd": round(usd - before_usd, 6), "unknown_calls": unknown - before_unknown},
    }


def _scores(cfg, run_id: str) -> dict[str, Any]:
    """The mean score of the texts this run wrote, and who scored them. Scores of different scorers do not compare."""
    changes = read_run(cfg, run_id)
    if changes is None:
        return {"texts": 0, "scored": 0}
    store = ScoreStore(cfg.scores_root())
    rows = [row for spot in changes.texts if (row := store.get(*spot)) and quality_score_of(row) is not None]
    out: dict[str, Any] = {"texts": len(changes.texts), "scored": len(rows)}
    if rows:
        out["mean"] = round(sum(quality_score_of(row) or 0.0 for row in rows) / len(rows), 4)
        out["scorers"] = dict(Counter(str(row.get("scorer") or "?") for row in rows))
    return out


def _coverage(cfg, locales: list[str]) -> dict[str, dict[str, int]]:
    """Per language of the run: how many texts there are and how many are translated and current."""
    from ..ops.status import collect_missing

    catalog = catalog_for(cfg)
    total = sum(not cfg.is_skipped(ns, key, src) for ns in cfg.namespaces_for(catalog)
                for key, src in catalog.load(cfg.source_locale, ns).items())
    missing = collect_missing(cfg, catalog, [loc for loc in locales if loc in cfg.targets])
    return {locale: {"total": total, "done": total - len(rows)} for locale, rows in missing.items()}
