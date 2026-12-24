"""Monthly API spend ledger for cloud translation providers.

Cross-process safe: every read-modify-write takes ``.spend.lock`` under the
budget root (same flock/msvcrt scheme as ADR-24). Pre-flight callers
``reserve`` a ceiling so concurrent runs cannot both see the same remaining
balance; ``record`` meters actual spend and ``release`` drops unused hold.
"""

from __future__ import annotations

import json
import secrets
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from .io import atomic_write_text
from .mutation_lock import mutation_lock
from .pricing import token_usd
from .io import read_json

__all__ = ["BudgetStore", "active_hold", "all_spent_here", "estimate_anthropic_usd", "spent_here"]

_MAX_EVENTS = 5000
_LOCK_NAME = ".spend.lock"
# A hold older than this belongs to a run that was killed before its ``finally: release`` (tq cap, stop,
# crash). The longest queued run is capped well below it, so a live run's hold never expires.
HOLD_TTL_S = 24 * 3600

# The reservation of the run executing in this context. Remaining-budget checks inside that run leave it
# out (it is money set aside for this very run), and spend recorded by the run uses it up, so the run's
# spend is never counted twice for other runs (code health P0). Threads that do not inherit the context
# fall back to the old, stricter count.
_ACTIVE_HOLD: ContextVar[str | None] = ContextVar("llm_localize_active_hold", default=None)


@contextmanager
def active_hold(hold_id: str | None) -> Iterator[None]:
    """Mark ``hold_id`` as the current run's reservation for the duration of the block."""
    token = _ACTIVE_HOLD.set(hold_id)
    try:
        yield
    finally:
        _ACTIVE_HOLD.reset(token)


def estimate_anthropic_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """USD for an Anthropic call. Unknown models raise; they are not priced as Haiku."""
    return token_usd(model, input_tokens, output_tokens)


#: Spend recorded by this process per ledger folder: (USD, calls of unknown cost). A run reads it before and after.
_SPENT: dict[str, tuple[float, int]] = {}


def _spend(root: Path, usd: float, unknown: int) -> None:
    """Call this inside the ledger lock."""
    had = _SPENT.get(str(root), (0.0, 0))
    _SPENT[str(root)] = (had[0] + usd, had[1] + unknown)


def spent_here(root: Path) -> tuple[float, int]:
    return _SPENT.get(str(root), (0.0, 0))


def all_spent_here() -> dict[str, tuple[float, int]]:
    return dict(_SPENT)


class BudgetStore:
    """Append-only monthly spend at ``<root>/spend.json``."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.path = self.root / "spend.json"
        self._lock = threading.Lock()

    def _month_key(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m")

    @contextmanager
    def _ledger(self) -> Iterator[None]:
        """In-process then cross-process exclusion for ledger RMW."""
        self.root.mkdir(parents=True, exist_ok=True)
        with self._lock:
            with mutation_lock(self.root / _LOCK_NAME, timeout_s=60.0):
                yield

    def _load(self, strict: bool = False) -> dict:
        if not self.path.exists():
            return {}
        try:
            data = read_json(self.path)
        except (OSError, json.JSONDecodeError) as exc:
            if strict:
                # record() must not persist {} over an unreadable ledger: that
                # would erase spend history (and the cap that depends on it).
                raise RuntimeError(f"spend ledger unreadable: {self.path} ({exc})") from exc
            return {}
        return data if isinstance(data, dict) else {}

    def _save(self, data: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        atomic_write_text(self.path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")

    def _row(self, data: dict, key: str) -> dict:
        row = data.setdefault(key, {"total_usd": 0.0, "events": [], "holds": {}})
        if not isinstance(row.get("holds"), dict):
            row["holds"] = {}
        self._expire_holds(row)
        return row

    @staticmethod
    def _expire_holds(row: dict) -> bool:
        """Drop holds older than ``HOLD_TTL_S``. Creation times live in ``hold_ts`` (old readers ignore it)."""
        holds = row.get("holds")
        stamps = row.get("hold_ts")
        if not isinstance(holds, dict) or not isinstance(stamps, dict):
            return False
        now = datetime.now(timezone.utc)
        dropped = False
        for hold_id, ts in list(stamps.items()):
            try:
                age = (now - datetime.fromisoformat(str(ts))).total_seconds()
            except ValueError:
                continue
            if age > HOLD_TTL_S:
                holds.pop(hold_id, None)
                stamps.pop(hold_id, None)
                dropped = True
        return dropped

    def _reserved(self, row: dict, exclude_hold: str | None = None) -> float:
        holds = row.get("holds") or {}
        return round(sum(
            float(v) for k, v in holds.items()
            if isinstance(v, (int, float)) and k != exclude_hold
        ), 6)

    def _remaining_unlocked(self, row: dict, cap_usd: float, exclude_hold: str | None = None) -> float:
        spent = float(row.get("total_usd", 0.0))
        return max(0.0, float(cap_usd) - spent - self._reserved(row, exclude_hold))

    def month_total(self, month: str | None = None) -> float:
        key = month or self._month_key()
        with self._ledger():
            row = self._load().get(key) or {}
            return float(row.get("total_usd", 0.0))

    def months(self) -> list[str]:
        """Month keys present in the ledger, oldest first."""
        with self._ledger():
            return sorted(k for k in self._load() if isinstance(k, str))

    def events(self, month: str | None = None) -> list[dict]:
        """Ledger events for ``month`` (default: current). Old events lack kind/tokens."""
        with self._ledger():
            row = self._load().get(month or self._month_key()) or {}
            found = row.get("events") if isinstance(row, dict) else None
            return [e for e in (found or []) if isinstance(e, dict)]

    def remaining(self, cap_usd: float, *, exclude_hold: str | None = None) -> float:
        """Cap minus spend minus holds.

        The caller's own reservation (``exclude_hold``, else the run's :func:`active_hold`) is left out, and
        holds of killed runs (older than ``HOLD_TTL_S``) do not count.
        """
        with self._ledger():
            row = self._load().get(self._month_key()) or {}
            row = dict(row) if isinstance(row, dict) else {}
            if isinstance(row.get("holds"), dict):
                row["holds"] = dict(row["holds"])
                self._expire_holds(row)
            return self._remaining_unlocked(row, cap_usd, exclude_hold or _ACTIVE_HOLD.get())

    def reserve(self, amount_usd: float, *, cap_usd: float) -> str | None:
        """Hold ``amount_usd`` against the monthly cap. Returns a hold id, or None."""
        amount = float(amount_usd)
        if amount <= 0 or float(cap_usd) <= 0:
            return None
        with self._ledger():
            data = self._load(strict=True)
            key = self._month_key()
            row = self._row(data, key)
            if self._remaining_unlocked(row, cap_usd) < amount:
                return None
            hold_id = secrets.token_hex(8)
            row["holds"][hold_id] = round(amount, 6)
            stamps = row.get("hold_ts")
            if not isinstance(stamps, dict):
                stamps = row["hold_ts"] = {}
            stamps[hold_id] = datetime.now(timezone.utc).isoformat()
            self._save(data)
            return hold_id

    def release(self, hold_id: str | None) -> None:
        """Drop an unused (or leftover) reservation.

        A corrupt ledger must not raise out of ``finally: release`` paths and
        must not rewrite ``spend.json`` as ``{}`` (that would erase history).
        """
        if not hold_id:
            return
        with self._ledger():
            try:
                data = self._load(strict=True)
            except RuntimeError:
                return
            key = self._month_key()
            row = data.get(key)
            if not isinstance(row, dict):
                return
            holds = row.get("holds")
            if not isinstance(holds, dict) or hold_id not in holds:
                return
            del holds[hold_id]
            if isinstance(row.get("hold_ts"), dict):
                row["hold_ts"].pop(hold_id, None)
            self._save(data)

    def record_unknown(self, *, locale: str, model: str, note: str = "", count: int = 1) -> None:
        """Log a call that may have been billed but returned no usage (``usd`` 0, ``unknown`` true).

        The total is not changed: an invented figure would be wrong either way. ``unknown_events`` lets
        reports say "plus N calls of unknown cost" instead of claiming an exact spend.
        """
        with self._ledger():
            data = self._load(strict=True)
            row = self._row(data, self._month_key())
            events = row.setdefault("events", [])
            events.append({
                "ts": datetime.now(timezone.utc).isoformat(), "usd": 0.0, "unknown": True,
                "locale": locale, "model": model, "note": note, "calls": int(count),
            })
            if len(events) > _MAX_EVENTS:
                row["events"] = events[-_MAX_EVENTS:]
            row["unknown_calls"] = int(row.get("unknown_calls") or 0) + int(count)
            self._save(data)
            _spend(self.root, 0.0, int(count))

    def unknown_calls(self, month: str | None = None) -> int:
        """Calls this month that failed with no usage returned, so their cost is unknown."""
        with self._ledger():
            row = self._load().get(month or self._month_key()) or {}
            return int(row.get("unknown_calls") or 0) if isinstance(row, dict) else 0

    def record(
        self, amount_usd: float, *, locale: str, model: str, note: str = "",
        kind: str = "", input_tokens: int | None = None,
        output_tokens: int | None = None, characters: int | None = None,
        cache_read_tokens: int | None = None, cache_write_tokens: int | None = None,
    ) -> float:
        # Always meter a call that already happened, even past the monthly
        # cap — remaining()/reserve refuse new work; the ledger stays truthful.
        if amount_usd <= 0:
            return self.month_total()
        with self._ledger():
            data = self._load(strict=True)
            key = self._month_key()
            row = self._row(data, key)
            amount = float(amount_usd)
            row["total_usd"] = round(float(row.get("total_usd", 0.0)) + amount, 6)
            # Spend by a run uses up that run's reservation, so it is not counted twice (spend + full hold).
            own = _ACTIVE_HOLD.get()
            holds = row.get("holds")
            if own and isinstance(holds, dict) and isinstance(holds.get(own), (int, float)):
                holds[own] = round(max(0.0, float(holds[own]) - amount), 6)
            events = row.setdefault("events", [])
            event = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "usd": round(amount, 6),
                "locale": locale,
                "model": model,
                "note": note,
            }
            if kind:
                event["kind"] = kind
            if input_tokens is not None:
                event["input_tokens"] = int(input_tokens)
            if output_tokens is not None:
                event["output_tokens"] = int(output_tokens)
            if cache_read_tokens is not None:
                event["cache_read_tokens"] = int(cache_read_tokens)
            if cache_write_tokens is not None:
                event["cache_write_tokens"] = int(cache_write_tokens)
            if characters is not None:
                event["characters"] = int(characters)
            events.append(event)
            if len(events) > _MAX_EVENTS:
                row["events"] = events[-_MAX_EVENTS:]
            self._save(data)
            _spend(self.root, amount, 0)
            return float(row["total_usd"])
