"""Stamp or clear a human verification (ADR-19). Lives in ``catalog`` so imports can approve without ``ops``."""

from __future__ import annotations

from ..projects import ProjectConfig
from . import catalog_for
from .history import HistoryStore, make_history_event
from .mutation_lock import lock_when
from .state import StateStore, now_iso

__all__ = ["verify_translation"]


def verify_translation(
    cfg: ProjectConfig,
    *,
    locale: str,
    namespace: str,
    key: str,
    verified_by: str = "web",
    verify: bool = True,
    dry_run: bool = False,
    edited_by: str | None = None,
    edited_by_name: str | None = None,
    expected: str | None = None,
) -> dict:
    """Stamp or clear verification. Leaves ``provider`` on the state entry.

    ``expected`` is the text the approver saw. When the file holds another text now, nothing is stamped and the reply
    carries ``conflict`` and ``current``, as a save does.
    """
    if not locale or not key:
        return {"ok": False, "error": "locale and key are required"}
    with lock_when(cfg, not dry_run):
        return _stamp(
            cfg, locale, namespace, key, (verified_by or "web").strip() or "web", verify, dry_run,
            edited_by, edited_by_name, expected)


def _stamp(
    cfg: ProjectConfig, locale: str, namespace: str, key: str, who: str, verify: bool, dry_run: bool,
    edited_by: str | None, edited_by_name: str | None, expected: str | None,
) -> dict:
    """Read and stamp under one lock, so the stamp lands on the record and the text that were checked."""
    current = catalog_for(cfg).load(locale, namespace).get(key)
    if verify and expected is not None and (current or "") != expected:
        return {"ok": False, "conflict": True, "current": current or "",
                "error": "This string changed since you opened it; review the new value and approve again."}
    store = StateStore(cfg.state_root())
    entry = dict(store.entry(locale, namespace, key) or {})
    if not entry and verify:
        return {"ok": False, "error": "no state entry to verify"}
    provider_before = entry.get("provider")
    if verify:
        entry["verified_at"] = now_iso()
        entry["verified_by"] = who
        trigger = "workflow-verify" if who == "workflow" else "web-verify"
    else:
        entry.pop("verified_at", None)
        entry.pop("verified_by", None)
        trigger = "web-unverify"
    if dry_run:
        return {
            "ok": True,
            "verified": verify,
            "verified_by": who if verify else None,
            "provider": provider_before,
            "dry_run": True,
        }
    store.record(locale, namespace, key, entry)
    store.save(locale)
    HistoryStore(cfg.history_root()).append(
        locale,
        make_history_event(
            namespace=namespace,
            key=key,
            prev=current,
            next_text=current or "",
            model=entry.get("model", "human"),
            status=entry.get("status", "human"),
            src_sha=entry.get("src_sha", ""),
            trigger=trigger,
            quality_score=None,
            provider=entry.get("provider"),
            edited_by=edited_by,
            edited_by_name=edited_by_name,
        ),
    )
    return {
        "ok": True,
        "verified": verify,
        "verified_by": who if verify else None,
        "provider": entry.get("provider"),
        "verifiedAt": entry.get("verified_at"),
    }
