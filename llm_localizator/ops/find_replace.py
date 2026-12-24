"""``find-replace``: literal find and replace over one locale's translations (C-020).

Previews every changed key with its before and after text. Without ``confirm`` nothing is
written. Applying needs ``keys`` (``namespace.key``), so the person ticks what to change.
A text that is no longer the one in ``expected`` (what the person saw in the preview) is skipped.
Each result is checked by the normal validator, verified and locked keys are skipped, and
writes are stamped as human edits with ``trigger=find-replace`` (ADR-19, ADR-48).
"""

from __future__ import annotations

import re

from ..catalog import catalog_for
from ..catalog.mutation_lock import lock_when
from ..catalog.state import is_locked, is_verified
from ..core.standards import get_standard
from ..core.validate import check_max_chars, validate_translation
from ..pipeline.recording import provenance_stores, record_candidate
from ..projects import ContextNotes, ProjectConfig
from .types import FindReplaceRequest, OpResult, resolve_namespaces

__all__ = ["op_find_replace"]

MAX_ROWS = 500


def _fail(summary: str) -> OpResult:
    return OpResult.fail("find-replace", summary, exit_code=64, lines=[summary])


def _replace(text: str, find: str, repl: str, case_sensitive: bool) -> str:
    if case_sensitive:
        return text.replace(find, repl)
    # Not positions in text.lower(): "\u0130" lowers to two characters and shifted every later cut (code health O7).
    def fold(s: str) -> str:
        return s.lower().replace("i\u0307", "i")

    wanted = fold(find)
    # re.IGNORECASE also equates "i" with the Turkish dotless "\u0131", a different letter: the fold check keeps it.
    return re.sub(
        re.escape(find), lambda m: repl if fold(m.group()) == wanted else m.group(), text, flags=re.IGNORECASE)


def op_find_replace(cfg: ProjectConfig, req: FindReplaceRequest) -> OpResult:
    with lock_when(cfg, req.confirm and not req.dry_run):
        return _find_replace(cfg, req)


def _find_replace(cfg: ProjectConfig, req: FindReplaceRequest) -> OpResult:
    locale = req.locale
    if not req.find:
        return _fail("find-replace needs text to find")
    if not locale or locale not in cfg.targets:
        return _fail(f"unknown target locale {locale!r}")
    if cfg.is_frozen(locale):
        return _fail(f"{locale} is frozen")
    catalog = catalog_for(cfg)
    stores = provenance_stores(cfg)
    notes = ContextNotes(cfg.context_dir)
    glossary_cache = cfg.glossary_cache()
    standard = get_standard(getattr(cfg, "catalog_standard", None))
    rows: list[dict] = []
    scope = resolve_namespaces(req.namespace, req.namespaces)
    for ns in cfg.namespaces_for(catalog):
        if scope and ns not in scope:
            continue
        source_map = catalog.load(cfg.source_locale, ns)
        target = catalog.load(locale, ns)
        for key, current in target.items():
            src = source_map.get(key)
            if not isinstance(current, str) or not isinstance(src, str):
                continue
            after = _replace(current, req.find, req.replace, req.case_sensitive)
            if after == current:
                continue
            row = {"namespace": ns, "key": key, "before": current, "after": after, "skip": None}
            entry = stores.state.entry(locale, ns, key)
            if (req.expected or {}).get(f"{ns}.{key}", current) != current:
                row["skip"] = "changed since the preview"
            elif is_locked(entry):
                row["skip"] = "locked"
            elif is_verified(entry):
                row["skip"] = "verified"
            else:
                ok, reason = validate_translation(
                    src, after, locale, glossary_cache.get(cfg.glossary_domains_for(ns)),
                    check_html=True if notes.html(ns, key) else None, standard=standard,
                )
                if not ok:
                    row["skip"] = f"fails validation: {reason}"
                elif check_max_chars(after, notes.max_chars(ns, key)):
                    row["skip"] = "over maxChars"
            rows.append(row)
    rows.sort(key=lambda r: (r["namespace"], r["key"]))
    total = len(rows)
    rows = rows[:MAX_ROWS]

    chosen = set(req.keys or [])
    todo = [r for r in rows if r["skip"] is None and f"{r['namespace']}.{r['key']}" in chosen]
    apply = bool(req.confirm and not req.dry_run and todo)
    written: list[str] = []
    if apply:
        pending: list = []
        by_ns: dict[str, dict[str, str]] = {}
        for r in todo:
            by_ns.setdefault(r["namespace"], {})[r["key"]] = r["after"]
        for ns, updates in by_ns.items():
            catalog.write(locale, ns, updates, source=catalog.load(cfg.source_locale, ns))
        for r in todo:
            ns, key = r["namespace"], r["key"]
            record_candidate(
                state=stores.state, scores=stores.scores, history=stores.history,
                locale=locale, namespace=ns, key=key,
                source=catalog.load(cfg.source_locale, ns)[key],
                previous=r["before"], text=r["after"], model="human", quality_score=1.0,
                quality_signals=[f"find-replace {req.find!r}"], trigger="find-replace",
                status="human", provider="human", pending_history=pending,
                record_score=False,
            )
            written.append(f"{ns}.{key}")
        for loc, event in pending:
            stores.history.append(loc, event)
        stores.state.save_all([locale])
    lines = [
        f"{r['namespace']}.{r['key']}: {r['before']} -> {r['after']}"
        + (f"  [skipped: {r['skip']}]" if r["skip"] else "")
        for r in rows
    ]
    if apply:
        summary = f"changed {len(written)} key(s)"
    else:
        ready = sum(1 for r in rows if r["skip"] is None)
        summary = f"{total} key(s) match, {ready} can change (name them in keys and confirm to apply)"
    return OpResult(
        ok=True, exit_code=0, command="find-replace", summary=summary, lines=lines,
        data={"rows": rows, "written": written, "applied": apply, "total": total},
    )
