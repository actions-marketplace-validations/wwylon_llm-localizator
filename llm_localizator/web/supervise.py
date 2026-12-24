"""Agent supervision: group a coding agent's catalogue edits into reviewable batches.

An agent writes through ``/api/save`` with ``provider=agent`` (or edits files and runs
``adopt``); either way history records an event whose provider is ``agent`` or whose
trigger is ``agent-edit`` (``web/key_edits.py``). This module reads those events and
answers one question for the Home page: what did the agent change that no person has
approved yet?

A batch is a run of agent events for one locale and one agent identity with no gap
longer than ``gap_minutes``. Only keys still pending (status ``agent``, not verified)
count, so approving every key in a batch makes it disappear. Notes for the agent are
review tickets with reason :data:`AGENT_NOTE_REASON`; ``agent-backlog`` hands the open
ones back to the agent on its next run.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from ..catalog.review_queue import AGENT_NOTE_REASON, agent_notes
from ..catalog.state import awaiting_approval

if TYPE_CHECKING:
    from ..projects import ProjectConfig
    from .server import AppState

__all__ = ["AGENT_NOTE_REASON", "agent_batches", "open_agent_notes", "reject_agent_edits"]
RISK_HIGH = 0.6
RISK_MID = 0.8
_MAX_KEYS_LISTED = 200


def _is_agent_event(event) -> bool:
    return (
        (event.provider or "") == "agent"
        or (event.trigger or "") == "agent-edit"
        or (event.status or "") == "agent"
    )


def _parse_ts(ts: str) -> datetime | None:
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None


def _risk(score: float | None) -> str:
    if score is None:
        return "unscored"
    if score < RISK_HIGH:
        return "high"
    if score < RISK_MID:
        return "mid"
    return "ok"


def agent_batches(
    st: AppState,
    locales: list[str],
    *,
    gap_minutes: float = 30.0,
    limit: int = 20,
) -> dict[str, Any]:
    """Pending agent batches, newest first.

    Each batch: ``id``, ``locale``, ``agent``, ``started``, ``ended``, ``total``,
    ``risk`` counts (high / mid / ok / unscored) and ``keys`` (namespace, key, score,
    risk, value), worst first.
    """
    history = st.history_store()
    scores = st.scores_store()
    batches: list[dict[str, Any]] = []
    for locale in locales:
        open_batch: dict[str, Any] | None = None
        last_ts: datetime | None = None
        seen_in_locale: dict[str, dict[str, Any]] = {}
        for sk, event, _raw in history.iter_events(locale):
            if not _is_agent_event(event):
                continue
            ts = _parse_ts(event.ts)
            agent = event.edited_by_name or event.edited_by or event.model or "agent"
            gap = (
                ts is None or last_ts is None
                or (ts - last_ts).total_seconds() > gap_minutes * 60
            )
            if open_batch is None or gap or open_batch["agent"] != agent:
                open_batch = {
                    "id": f"{locale}:{event.ts}",
                    "locale": locale,
                    "agent": agent,
                    "started": event.ts,
                    "ended": event.ts,
                    "_keys": {},
                }
                batches.append(open_batch)
            open_batch["ended"] = event.ts
            last_ts = ts or last_ts
            # A key edited again later belongs to the later batch only.
            prior = seen_in_locale.get(sk)
            if prior is not None and prior is not open_batch:
                prior["_keys"].pop(sk, None)
            seen_in_locale[sk] = open_batch
            open_batch["_keys"][sk] = (event.namespace, event.key)

    out: list[dict[str, Any]] = []
    for batch in batches:
        locale = batch["locale"]
        keys: list[dict[str, Any]] = []
        for _sk, (ns, key) in batch.pop("_keys").items():
            entry = st.store.entry(locale, ns, key) if st.store else None
            if entry is None or entry.get("status") != "agent" or not awaiting_approval(entry):
                continue  # approved, overwritten by a person, or gone
            row = scores.get(locale, ns, key) if scores else None
            score = None
            if row and row.get("quality_score") is not None:
                try:
                    score = float(row["quality_score"])
                except (TypeError, ValueError):
                    score = None
            # The text goes along, so "Approve all" approves what was there when the inbox was opened.
            keys.append({"namespace": ns, "key": key, "score": score, "risk": _risk(score),
                         "value": st.catalog.load(locale, ns).get(key) or ""})
        if not keys:
            continue
        order = {"high": 0, "mid": 1, "unscored": 2, "ok": 3}
        keys.sort(key=lambda k: (order[k["risk"]], k["score"] if k["score"] is not None else 2.0))
        risk = {"high": 0, "mid": 0, "ok": 0, "unscored": 0}
        for k in keys:
            risk[k["risk"]] += 1
        batch.update(total=len(keys), risk=risk, keys=keys[:_MAX_KEYS_LISTED])
        out.append(batch)
    out.sort(key=lambda b: b["ended"], reverse=True)
    pending = sum(b["total"] for b in out)
    return {"ok": True, "batches": out[:limit], "pendingKeys": pending, "pendingBatches": len(out)}


def _value_before_agent(st: AppState, locale: str, ns: str, key: str) -> str | None:
    """The value the key had before its latest run of agent edits (None = it had none)."""
    events = st.history_store().events_for(locale, ns, key)
    before: str | None = None
    for event in reversed(events):
        if not _is_agent_event(event):
            break
        before = event.prev
    return before or None


def reject_agent_edits(
    st: AppState,
    locale: str,
    keys: list[dict[str, str]],
    *,
    edited_by: str | None = None,
    edited_by_name: str | None = None,
) -> dict[str, Any]:
    """Undo pending agent edits: restore each key's pre-agent value, or make it untranslated again.

    Only keys still awaiting approval are touched, so a key a person already approved or
    rewrote is left alone.
    """
    from ..catalog.history import HistoryEvent
    from ..catalog.mutation_lock import project_mutation_lock
    from ..catalog.state import now_iso
    from .key_edits import revert_key

    restored, removed, skipped = 0, 0, 0
    for item in keys:
        ns, key = str(item.get("namespace", "")), str(item.get("key", ""))
        entry = st.store.entry(locale, ns, key) if st.store else None
        if entry is None or entry.get("status") != "agent" or not awaiting_approval(entry):
            skipped += 1
            continue
        before = _value_before_agent(st, locale, ns, key)
        source_text = st.catalog.load(st.cfg.source_locale, ns).get(key)
        # Untranslated keys hold the source text as a fallback: that is "no translation", not a value.
        if before is not None and before != source_text:
            result = revert_key(
                st, locale, ns, key, to_text=before,
                edited_by=edited_by, edited_by_name=edited_by_name,
            )
            if result.get("ok"):
                restored += 1
            else:
                skipped += 1
            continue
        with project_mutation_lock(st.cfg):
            current = st.catalog.load(locale, ns)
            value = current.pop(key, None)
            if before is not None:
                current[key] = before  # put the source fallback back where it was
            st.catalog.save(locale, ns, current)
            st.store.drop(locale, ns, key)
            st.store.save(locale)
            st.history_store().append(locale, HistoryEvent(
                ts=now_iso(), namespace=ns, key=key, prev=value, next="",
                model="", status="missing", src_sha=str(entry.get("src_sha") or ""),
                trigger="agent-reject", edited_by=edited_by, edited_by_name=edited_by_name,
            ))
        removed += 1
    if removed:
        from .server_logic import invalidate_caches

        invalidate_caches(st)
    return {"ok": True, "restored": restored, "removed": removed, "skipped": skipped}


def open_agent_notes(cfg: ProjectConfig, locales: list[str]) -> list[dict[str, Any]]:
    """Open reviewer notes addressed to the agent (review tickets, reason ``for-agent``)."""
    return agent_notes(cfg, locales)
