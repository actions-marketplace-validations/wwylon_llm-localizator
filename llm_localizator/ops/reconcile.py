"""Reconcile state with catalogues edited outside the engine (the web "Sync" button, ADR-168)."""

from __future__ import annotations

from collections import Counter

from ..catalog import StateStore, catalog_for
from ..catalog.mutation_lock import lock_when
from ..projects import ProjectConfig
from .adopt import stamp_gaps
from .catalogue_gaps import CatalogueGap, edited_outside, iter_catalogue_gaps
from .types import AdoptRequest, OpResult

__all__ = ["op_reconcile"]


def _classify(gap: CatalogueGap, entry: dict | None) -> str:
    """``record`` to stamp the value, otherwise why it is left alone."""
    changed = entry is not None and edited_outside(entry, gap.target or "")
    if entry is not None and not changed:
        return "outdated"  # the translation was not touched: it still needs a translate run
    if entry is not None and (entry.get("status") in ("human", "intentional") or entry.get("locked")):
        return "conflict"
    if (gap.target or "").strip() == gap.source.strip():
        return "same_as_source"  # e.g. English copied in by ``apply``
    return "record"


def op_reconcile(cfg: ProjectConfig, req: AdoptRequest) -> OpResult:
    """Record translations written outside the engine. Never rewrites catalogue files."""
    with lock_when(cfg, not req.dry_run):
        return _reconcile(cfg, req)


def _reconcile(cfg: ProjectConfig, req: AdoptRequest) -> OpResult:
    catalog = catalog_for(cfg)
    state = StateStore(cfg.state_dir) if cfg.state_dir else None
    locales = req.locales if req.locales is not None else cfg.active_targets()

    groups: dict[str, list[CatalogueGap]] = {
        "record": [], "outdated": [], "conflict": [], "same_as_source": [],
    }
    for gap in iter_catalogue_gaps(
        cfg, locales=locales, reasons=("no_state", "external_edit", "stale"),
        catalog=catalog, state=state,
    ):
        entry = state.entry(gap.locale, gap.namespace, gap.key) if state else None
        groups[_classify(gap, entry)].append(gap)

    by_locale: dict[str, dict[str, int]] = {}
    for name, gaps in groups.items():
        for locale, n in Counter(g.locale for g in gaps).items():
            by_locale.setdefault(locale, dict.fromkeys(groups, 0))[name] = n
    lines = [
        f"{loc}: {c['record']} to record, {c['outdated']} still outdated, "
        f"{c['same_as_source']} same as source, {c['conflict']} protected"
        for loc, c in sorted(by_locale.items())
    ]
    totals = {name: len(gaps) for name, gaps in groups.items()}

    if not req.dry_run and groups["record"]:
        stamp_gaps(cfg, groups["record"], req, catalog, trigger="reconcile")

    verb = "would record" if req.dry_run else "recorded"
    return OpResult(
        ok=True,
        exit_code=0,
        command="reconcile",
        summary=f"{verb} {totals['record']} translation(s); {totals['outdated']} still outdated",
        lines=lines,
        data={
            "dryRun": req.dry_run,
            "totals": totals,
            "checked": list(locales),
            "notChecked": [x for x in cfg.targets if x not in locales],
            "byLocale": by_locale,
            "conflicts": [
                {"locale": g.locale, "namespace": g.namespace, "key": g.key}
                for g in groups["conflict"]
            ],
        },
    )
