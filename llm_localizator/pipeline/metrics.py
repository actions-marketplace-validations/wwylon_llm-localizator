"""Process metrics (ADR-52): how much human editing the machine output needs.

Everything is derived from the per-key history files, so it is read-only and only as deep as
history retention. Edit rate is per key: of the keys a machine translated in the window, the
share a person then edited. Cycle time is the gap between those two events.
"""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from ..catalog.history import HistoryEvent

__all__ = ["MACHINE_TRIGGERS", "LocaleMetrics", "compute_locale_metrics", "compute_model_metrics",
           "parse_since", "recommend_models"]

MACHINE_TRIGGERS = frozenset({"translate", "pre-translate", "improve"})
HUMAN_TRIGGER = "web-edit"
_SINCE = re.compile(r"^(\d+)\s*([hdw])$")
_UNITS = {"h": "hours", "d": "days", "w": "weeks"}


def parse_since(value: str | None, now: datetime) -> datetime | None:
    """``30d`` / ``12h`` / ``2w`` relative to ``now``, or an ISO date; ``None`` for no bound."""
    if not value:
        return None
    match = _SINCE.match(value.strip().lower())
    if match:
        return now - timedelta(**{_UNITS[match.group(2)]: int(match.group(1))})
    parsed = _when(value)
    if parsed is None:
        raise ValueError(f"--since must look like 30d, 12h, 2w or an ISO date, got {value!r}")
    return parsed


def _when(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        out = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return out if out.tzinfo else out.replace(tzinfo=timezone.utc)


@dataclass
class LocaleMetrics:
    locale: str
    machine_keys: int = 0
    edited_keys: int = 0
    cycle_hours: list[float] | None = None
    coverage: list[dict] | None = None
    weekly: list[dict] | None = None

    @property
    def edit_rate(self) -> float | None:
        return round(self.edited_keys / self.machine_keys, 4) if self.machine_keys else None

    def to_dict(self) -> dict:
        hours = self.cycle_hours or []
        return {
            "locale": self.locale,
            "machineKeys": self.machine_keys,
            "editedKeys": self.edited_keys,
            "editRate": self.edit_rate,
            "cycleHoursMean": round(statistics.fmean(hours), 2) if hours else None,
            "cycleHoursMedian": round(statistics.median(hours), 2) if hours else None,
            "coverageTrend": self.coverage or [],
            "editRateWeekly": self.weekly or [],
        }


def compute_locale_metrics(
    locale: str,
    events: list[HistoryEvent],
    *,
    total_keys: int,
    now: datetime,
    since: datetime | None = None,
    trend_days: int = 90,
) -> LocaleMetrics:
    """Metrics for one locale from its history events (any order)."""
    per_key: dict[tuple[str, str], list[tuple[datetime, HistoryEvent]]] = {}
    for event in events:
        moment = _when(event.ts)
        if moment is not None:
            per_key.setdefault((event.namespace, event.key), []).append((moment, event))

    out = LocaleMetrics(locale, cycle_hours=[])
    first_seen: list[datetime] = []
    outcomes: list[tuple[datetime, bool]] = []
    for rows in per_key.values():
        rows.sort(key=lambda row: row[0])
        first_seen.append(rows[0][0])
        machine = next(
            (m for m, e in rows if e.trigger in MACHINE_TRIGGERS and (since is None or m >= since)),
            None,
        )
        if machine is None:
            continue
        out.machine_keys += 1
        edit = next(
            (m for m, e in rows if m > machine and e.trigger == HUMAN_TRIGGER and e.status == "human"),
            None,
        )
        outcomes.append((machine, edit is not None))
        if edit is not None:
            out.edited_keys += 1
            out.cycle_hours.append((edit - machine).total_seconds() / 3600.0)

    out.coverage = _coverage_trend(first_seen, total_keys, now, trend_days)
    out.weekly = _weekly_edit_rate(outcomes, now)
    return out


MIN_REVIEWED_FOR_PICK = 20
# Text changes no person made: they do not count as a correction of the model.
_AUTOMATIC = frozenset({"normalize", "propagated", "reconcile", "tm-hit", "adopt-catalogue", "agent-reject",
                        "review"})


def compute_model_metrics(
    locale: str,
    events: list[HistoryEvent],
    *,
    kind_of,
    verified,
    since: datetime | None = None,
) -> list[dict]:
    """Per (kind of text, model): of the keys a person reviewed, the share they had to edit (ADR-192).

    A key counts as reviewed when a person edited it after the machine wrote it, or when it is now verified.
    Keys nobody looked at are left out: no review is not a good result. ``kind_of(ns)`` returns the
    ``[text_types]`` kind or "" and ``verified(ns, key)`` the current approval.
    """
    per_key: dict[tuple[str, str], list[tuple[datetime, HistoryEvent]]] = {}
    for event in events:
        moment = _when(event.ts)
        if moment is not None:
            per_key.setdefault((event.namespace, event.key), []).append((moment, event))
    rows: dict[tuple[str, str], dict] = {}
    for (ns, key), items in per_key.items():
        items.sort(key=lambda row: row[0])
        machine = [(m, e) for m, e in items if e.trigger in MACHINE_TRIGGERS and e.model
                   and (since is None or m >= since)]
        if not machine:
            continue
        moment, event = machine[-1]   # the latest machine text is the one people saw
        written = (event.next or "").strip()
        # Any later change by a person counts: an editor save, or an import from a review file or a vendor.
        edited = any(m > moment and e.trigger not in MACHINE_TRIGGERS and e.trigger not in _AUTOMATIC
                     and (e.next or "").strip() != written for m, e in items)
        if not edited and not verified(ns, key):
            continue
        kind = kind_of(ns) or "untagged"
        row = rows.setdefault((kind, event.model), {
            "locale": locale, "kind": kind, "model": event.model, "reviewed": 0, "edited": 0,
        })
        row["reviewed"] += 1
        row["edited"] += int(edited)
    out = []
    for row in rows.values():
        row["editRate"] = round(row["edited"] / row["reviewed"], 4)
        out.append(row)
    return sorted(out, key=lambda r: (r["kind"], r["editRate"], -r["reviewed"], r["model"]))


def recommend_models(rows: list[dict], *, minimum: int = MIN_REVIEWED_FOR_PICK) -> list[dict]:
    """Per (locale, kind): the model people edited least, among models with ``minimum`` reviewed keys."""
    groups: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        groups.setdefault((row["locale"], row["kind"]), []).append(row)
    picks = []
    for (locale, kind), items in sorted(groups.items()):
        enough = [r for r in items if r["reviewed"] >= minimum]
        if not enough:
            picks.append({"locale": locale, "kind": kind, "model": None,
                          "reason": f"no data yet: no model has {minimum} human-reviewed keys"})
            continue
        best = min(enough, key=lambda r: (r["editRate"], -r["reviewed"]))
        reason = (f"people edited {best['edited']} of {best['reviewed']} reviewed keys "
                  f"({best['editRate'] * 100:.0f}%)")
        if len(enough) == 1:
            reason += "; the only model with enough reviews, compare others with `compare`"
        picks.append({"locale": locale, "kind": kind, "model": best["model"], "reason": reason})
    return picks


def _weekly_edit_rate(outcomes: list[tuple[datetime, bool]], now: datetime, weeks: int = 12) -> list[dict]:
    """Per week: of keys first machine-translated that week, the share a person later edited."""
    points: list[dict] = []
    for step in range(weeks - 1, -1, -1):
        end = now - timedelta(weeks=step)
        start = end - timedelta(weeks=1)
        batch = [edited for moment, edited in outcomes if start < moment <= end]
        points.append({
            "weekEnding": end.date().isoformat(),
            "machineKeys": len(batch),
            "editRate": round(sum(batch) / len(batch), 4) if batch else None,
        })
    return points


def _coverage_trend(first_seen: list[datetime], total: int, now: datetime, days: int) -> list[dict]:
    """Share of the current source keys that had a value by each week's end (approximate)."""
    if not total:
        return []
    points: list[dict] = []
    weeks = max(1, days // 7)
    for step in range(weeks, -1, -1):
        edge = now - timedelta(weeks=step)
        have = sum(1 for moment in first_seen if moment <= edge)
        points.append({
            "weekEnding": edge.date().isoformat(),
            "coverage": round(min(1.0, have / total), 4),
        })
    return points
