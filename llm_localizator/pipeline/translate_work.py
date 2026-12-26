"""Which keys a translate run works on: collection, missing keys, key filters, the min-keys floor, locale order and the dry-run report (split from translate.py, code health phase 4)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any, NamedTuple

Reporter = Callable[[str], None]

from ..catalog import Catalog, StateStore
from ..catalog.state import state_key, translation_status
from ..core.icu import needs_icu_decomposition
from ..core.standards import get_standard, uses_icu
from ..projects import (
    ContextNotes,
    ProjectConfig,
)
from ._shared import WorkItem
from .decide import DUE, decide
from .planning import dry_run_messages
from .translate_process import (  # noqa: F401  (re-exported: tests and ops import them from here)
    ICU_FAILED, _Loc, _append_flag, _dual_candidate, _process_translation, _split_blocked, _try_glossary_answer,
    _try_tm_hit,
)
from .translate_run import (  # noqa: F401
    batch_glossary as _batch_glossary,
    start_manifest as _start_manifest,
    summary_line as _summary_line,
)


def min_keys_skip_message(
    pending: int,
    min_keys: int,
    *,
    force: bool = False,
    flagged: bool = False,
    ignore_min_keys: bool = False,
    locale: str | None = None,
) -> str | None:
    """Return a skip reason when backlog is below ``min_keys``, else None.

    Operator-initiated runs pass ``ignore_min_keys=True`` (or ``--force`` /
    ``--flagged``). The floor only applies to automated sync→translate chains
    so tiny overnight backlogs do not warm the GPU.
    """
    if force or flagged or ignore_min_keys or min_keys <= 0:
        return None
    if pending >= min_keys:
        return None
    where = f"{locale}: " if locale else ""
    return f"skip {where}{pending} pending < min_keys {min_keys}"


def word_count(text: str) -> int:
    return len(text.split())


class Spot(NamedTuple):
    """One text in one language, as the files and the state have it."""

    namespace: str
    locale: str
    key: str
    source: Any
    raw: Any
    entry: dict | None


def iter_decisions(
    cfg: ProjectConfig, catalog: Catalog, state: StateStore, *, locales: list[str], namespaces: list[str],
    force: bool = False, only_keys: dict[str, set[str]] | None = None, skip_unrecorded: bool = True,
) -> Iterator[tuple[str, Spot]]:
    """Every text with the code of :func:`decide`, in the order a run works."""
    notes = ContextNotes(cfg.context_dir)
    for ns in namespaces:
        source = catalog.load(cfg.source_locale, ns)
        for locale in locales:
            target = catalog.load(locale, ns)
            allowed = only_keys.get(locale, set()) if only_keys is not None else None
            for key, value in source.items():
                spot = Spot(ns, locale, key, value, target.get(key), state.entry(locale, ns, key))
                yield decide(
                    cfg, notes, ns, key, value, spot.raw, spot.entry, force=force, skip_unrecorded=skip_unrecorded,
                    named=None if allowed is None else state_key(ns, key) in allowed,
                ), spot


def work_item(spot: Spot) -> WorkItem:
    current = spot.raw if isinstance(spot.raw, str) else ""
    status = translation_status(spot.source, current if spot.raw is not None else None, spot.entry)
    return WorkItem(spot.namespace, spot.locale, spot.key, spot.source, current, status)


def collect_work(
    cfg: ProjectConfig,
    catalog: Catalog,
    state: StateStore,
    *,
    locales: list[str],
    namespaces: list[str],
    force: bool = False,
    only_keys: dict[str, set[str]] | None = None,
    held: list[WorkItem] | None = None,
    skip_unrecorded: bool = True,
    unrecorded: list[WorkItem] | None = None,
) -> list[WorkItem]:
    """Everything needing translation, computed up front for honest progress.

    ``human``-tier keys (ADR-52) never enter the list; when ``held`` is given the
    ones that would otherwise have been work are appended to it.

    A target value that differs from the source but has no state record (a project
    that already had catalogues before it used this tool) is an existing translation,
    not a gap. It stays out of a broad run so it is never overwritten; when
    ``unrecorded`` is given those items are appended to it. ``force``, naming the key
    (``only_keys``) or ``skip_unrecorded=False`` retranslates them.
    """
    work: list[WorkItem] = []
    for why, spot in iter_decisions(
        cfg, catalog, state, locales=locales, namespaces=namespaces, force=force, only_keys=only_keys,
        skip_unrecorded=skip_unrecorded,
    ):
        into = work if why in DUE else held if why == "person_due" else unrecorded if why == "unrecorded" else None
        if into is not None:
            into.append(work_item(spot))
    return work


def missing_keys(
    cfg: ProjectConfig,
    catalog: Catalog,
    *,
    locales: list[str],
    namespaces: list[str],
) -> dict[str, set[str]]:
    """Per locale, the keys without a translation (``--only-missing``): absent, empty, or still the source text
    with no record of a translation.

    Every write fills the gaps of a file with the source text, so a run that stops early leaves such copies behind.
    ``status`` and a broad run count them as missing too. A text a person or a run recorded as equal stays.

    Same shape as ``only_keys``. Keys the source itself leaves empty or the
    project skips are not gaps.
    """
    from ..catalog.state import state_key

    state = StateStore(cfg.state_dir)
    out: dict[str, set[str]] = {}
    for ns in namespaces:
        source = catalog.load(cfg.source_locale, ns)
        for locale in locales:
            target = catalog.load(locale, ns)
            for key, value in source.items():
                if not isinstance(value, str) or not value.strip():
                    continue
                if cfg.is_skipped(ns, key, value):
                    continue
                current = target.get(key)
                empty = not isinstance(current, str) or not current.strip()
                if empty or (current == value and state.entry(locale, ns, key) is None):
                    out.setdefault(locale, set()).add(state_key(ns, key))
    return out


def _order_locales(cfg: ProjectConfig, locales: list[str]) -> list[str]:
    """Pivot-safe order; ASAP preferred among ready locales (ADR-47)."""
    if hasattr(cfg, "order_locales"):
        return cfg.order_locales(list(locales))
    ordered: list[str] = []
    remaining = list(locales)
    while remaining:
        progressed = False
        for locale in list(remaining):
            reference = cfg.pivot_for(locale)
            if reference in remaining and reference != locale:
                continue
            ordered.append(locale)
            remaining.remove(locale)
            progressed = True
        if not progressed:
            ordered.extend(remaining)
            break
    return ordered


def _resolve_only_keys(
    cfg: ProjectConfig,
    catalog: Catalog,
    targets: list[str],
    ns_list: list[str],
    only_keys: dict[str, set[str]] | None,
    *,
    named_keys: list[str] | None,
    only_missing: bool,
) -> dict[str, set[str]] | None:
    """Narrow the run to named keys and/or keys missing from the catalogue."""
    if named_keys:
        from ..catalog.state import split_operator_key, state_key

        resolved = {
            state_key(*split_operator_key(raw, set(ns_list)))
            for raw in named_keys
        }
        only_keys = {loc: set(resolved) for loc in targets}
    if only_missing:
        gaps = missing_keys(cfg, catalog, locales=targets, namespaces=ns_list)
        if only_keys is None:
            only_keys = gaps
        else:
            only_keys = {
                loc: keys & gaps.get(loc, set()) for loc, keys in only_keys.items()
            }
    return only_keys


def _report_unrecorded(unrecorded: list[WorkItem], report: Reporter) -> None:
    if not unrecorded:
        return
    counts: dict[str, int] = {}
    for item in unrecorded:
        counts[item.locale] = counts.get(item.locale, 0) + 1
    report(
        "left as is: "
        + ", ".join(f"{loc} {n}" for loc, n in sorted(counts.items()))
        + " existing translation(s) with no state record; "
        "run `adopt` to record them, or --force / --keys to retranslate"
    )


def _filter_work(
    cfg: ProjectConfig, work: list[WorkItem], *, icu_only: bool, plain_only: bool,
    report: Reporter,
) -> list[WorkItem]:
    """Drop sources with syntax errors; apply the ICU / plain residual lane."""
    spec = get_standard(getattr(cfg, "catalog_standard", None))
    kept: list[WorkItem] = []
    for item in work:
        err = spec.syntax_error(item.source)
        if err:
            report(f"    SKIP {item.namespace}.{item.key}: {err}")
            continue
        kept.append(item)
    if not (icu_only or plain_only):
        return kept
    if not uses_icu(getattr(cfg, "catalog_standard", None)):
        return kept
    lane_items = [
        item for item in kept
        if bool(needs_icu_decomposition(item.source)) == bool(icu_only)
    ]
    lane = "icu-only" if icu_only else "plain-only"
    report(f"    residual lane={lane}: {len(lane_items)} key(s)")
    return lane_items


def _apply_min_keys_floor(
    cfg: ProjectConfig, work: list[WorkItem], *, force: bool, flagged: bool,
    ignore_min_keys: bool, report: Reporter,
) -> tuple[list[WorkItem], bool]:
    """Skip locales with fewer pending keys than ``translate_min_keys``."""
    min_keys = int(getattr(cfg, "translate_min_keys", 50) or 0)
    by_locale: dict[str, list[WorkItem]] = {}
    for item in work:
        by_locale.setdefault(item.locale, []).append(item)
    kept: list[WorkItem] = []
    skipped = False
    for loc, items in by_locale.items():
        skip_msg = min_keys_skip_message(
            len(items), min_keys,
            force=force, flagged=flagged,
            ignore_min_keys=ignore_min_keys, locale=loc,
        )
        if skip_msg:
            report(skip_msg)
            skipped = True
            continue
        kept.extend(items)
    return kept, skipped


def _probe_locale(targets, work, pending_bt) -> str:
    if targets:
        return targets[0]
    if work:
        return work[0].locale
    if pending_bt:
        return pending_bt[0].locale
    return ""


def _report_dry_run(work: list[WorkItem], pending_bt: list, report: Reporter) -> None:
    for message in dry_run_messages(
        work,
        label_of=lambda item: (
            f"{item.namespace}.{item.key} -> {item.locale}"
            f" [{item.status}] current={item.current!r}"
        ),
    ):
        report(message)
    if pending_bt:
        report(f"Would also deferred-score {len(pending_bt)} key(s).")
    report(f"(100%) Dry run complete. Would translate {len(work)} key(s).")
