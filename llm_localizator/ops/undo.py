"""``undo``: bring back the texts from before one run (ADR-201).

Lists the runs without ``run``; previews without ``confirm``. A text that somebody changed, approved or locked after
the run stays as it is and is listed. The undo is a run of its own, so it can be undone too.
"""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from pathlib import Path

from ..catalog import catalog_for
from ..catalog.flags import FlagStore
from ..catalog.history import make_history_event
from ..catalog.mutation_lock import lock_when
from ..catalog.roundtrip import LossyWriteError
from ..catalog.state import is_protected, is_verified, src_hash, state_key
from ..pipeline.recording import provenance_stores
from ..pipeline.undo_log import RunChanges, UndoLog, list_runs, read_run
from ..projects import ProjectConfig
from .types import OpResult, UndoRequest

__all__ = ["KEPT", "op_undo"]

KEPT = {
    "changed_since": "the text was changed after the run",
    "approved_since": "a person approved or locked it after the run",
    "gone": "the text no longer exists in the source",
    "refused": "the file cannot be written without losing something",
}
Slot = tuple[str, str, str]


def _by_person(entry: dict | None) -> bool:
    return is_protected(entry) or is_verified(entry)


def op_undo(cfg: ProjectConfig, req: UndoRequest) -> OpResult:
    if not req.run:
        runs = [run.summary() for run in list_runs(cfg)]
        lines = [f"{r['run']}  {r['started']}  {r['command']}  {r['texts']} text(s)  {', '.join(r['locales'])}"
                 for r in runs]
        return OpResult(ok=True, exit_code=0, command="undo", summary=f"{len(runs)} run(s) can be undone", lines=lines,
                        data={"runs": runs})
    run = read_run(cfg, req.run)
    if run is None:
        return OpResult.fail("undo", f"no run {req.run} to undo; `undo` without --run lists them", exit_code=64)
    with lock_when(cfg, req.confirm):
        return _undo(cfg, req, run)


def _undo(cfg: ProjectConfig, req: UndoRequest, run: RunChanges) -> OpResult:
    catalog, stores = catalog_for(cfg), provenance_stores(cfg)
    names = set(req.keys or [])
    todo: dict[tuple[str, str], dict[str, dict]] = defaultdict(dict)
    kept: list[dict] = []

    def keep(slot: Slot, why: str) -> None:
        kept.append({"locale": slot[0], "namespace": slot[1], "key": slot[2], "why": why, "reason": KEPT[why]})

    for slot, row in run.texts.items():
        locale, ns, key = slot
        if (req.locales and locale not in req.locales) or (names and state_key(ns, key) not in names):
            continue
        entry = stores.state.entry(locale, ns, key)
        if key not in catalog.load(cfg.source_locale, ns):
            keep(slot, "gone")
        elif catalog.load(locale, ns).get(key) != row.get("after"):
            keep(slot, "changed_since")
        elif _by_person(entry) and not _by_person(row.get("state")):
            keep(slot, "approved_since")
        else:
            todo[(locale, ns)][key] = row
    ready = [{"locale": loc, "namespace": ns, "key": key, "from": row.get("after"), "to": row.get("before")}
             for (loc, ns), rows in todo.items() for key, row in rows.items()]

    restored: list[dict] = []
    messages: list[str] = []
    if req.confirm and ready:
        log = UndoLog(cfg, uuid.uuid4().hex[:12], "undo", run.head.get("model"))
        for (locale, ns), rows in todo.items():
            try:
                _write(catalog, stores, log, locale, ns, rows, {} if names else run.files.get((locale, ns), {}))
            except LossyWriteError as exc:
                messages.append(str(exc))
                for key in rows:
                    keep((locale, ns, key), "refused")
                continue
            restored += [row for row in ready if (row["locale"], row["namespace"]) == (locale, ns)]
            _sidecars(cfg, stores, run, locale, ns, rows, catalog.load(cfg.source_locale, ns))
        done = sorted({row["locale"] for row in restored})
        stores.state.save_all(done)
        stores.scores.save_all(done)

    why = Counter(row["why"] for row in kept)
    verb = f"brought back {len(restored)}" if req.confirm else f"{len(ready)} can be brought back"
    summary = f"run {run.head['run']} ({run.head['command']}, {run.head['started']}): {verb}, {len(kept)} stay as they are"
    shown = [f"  {r['locale']}/{state_key(r['namespace'], r['key'])}: {r['from']!r} -> "
             + ("(no text)" if r["to"] is None else repr(r["to"])) for r in ready[:50]]
    lines = [summary, *shown, *(f"  stay: {n} because {KEPT[code]}" for code, n in why.items()), *messages]
    if ready and not req.confirm:
        lines.append("Add --confirm to do it.")
    return OpResult(
        ok=True, exit_code=0, command="undo", summary=summary, lines=lines,
        data={"run": run.summary(), "ready": ready, "kept": kept, "restored": restored, "applied": bool(restored)})


def _write(catalog, stores, log: UndoLog, locale: str, ns: str, rows: dict[str, dict], file_row: dict) -> None:
    source, existing = catalog.load(catalog.source_locale, ns), catalog.load(locale, ns)
    merged = catalog.merge_for_write(source, existing, {k: r["before"] for k, r in rows.items() if "before" in r})
    was_filled = file_row.get("filled") or {}
    for key in list(merged):
        own = rows.get(key)
        if own is not None and "before" not in own:
            del merged[key]
        elif own is None and (key not in existing or (
                key in was_filled and merged[key] == was_filled[key] and not stores.state.entry(locale, ns, key))):
            del merged[key]  # only the source text that a save fills in
    log.note(catalog, stores.state, stores.scores, locale, ns, {}, existing, {k: r.get("before") for k, r in rows.items()})
    if not merged and file_row.get("had_file") is False:
        Path(catalog.path_for(locale, ns)).unlink(missing_ok=True)  # the run made this file
        catalog.invalidate()
        return
    catalog.save(locale, ns, merged)


def _sidecars(cfg, stores, run: RunChanges, locale: str, ns: str, rows: dict[str, dict], source: dict) -> None:
    flags = FlagStore(cfg.flags_path) if cfg.flags_path else None
    if flags is not None:
        flags.resolve_many([(locale, ns, key) for key in rows])
    for key, row in rows.items():
        entry, score = row.get("state"), row.get("score")
        if entry:
            stores.state.record(locale, ns, key, entry)
        else:
            stores.state.drop(locale, ns, key)
        if score:
            stores.scores.load(locale)[state_key(ns, key)] = score
        else:
            stores.scores.forget(locale, ns, key)
        if flags is not None and row.get("flag"):
            flags.append(row["flag"])
        stores.history.append(locale, make_history_event(
            namespace=ns, key=key, prev=row.get("after"), next_text=row.get("before") or "",
            model=str((entry or {}).get("model") or run.head.get("model") or "undo"),
            status=str((entry or {}).get("status") or "missing"), src_sha=src_hash(str(source.get(key) or "")),
            trigger="undo", provider=(entry or {}).get("provider")))
    # Without this the next run would take the same texts from the memory again.
    cfg.open_tm().forget(
        locale, {(src_hash(str(source.get(key) or "")), str(row.get("after") or "")) for key, row in rows.items()},
        since=str(run.head["started"]))
