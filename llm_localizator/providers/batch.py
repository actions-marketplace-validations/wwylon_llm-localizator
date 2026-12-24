"""One runner for the cloud batch APIs (Anthropic Message Batches, OpenAI Batch).

Both create a batch, poll it, download a JSONL result file and match rows back by ``custom_id``. A vendor supplies a
:class:`BatchService` (the addresses and the shape of its answers); :func:`run_batch` does the rest the same way for all:

* the batch is written to the :class:`~.batch_journal.BatchJournal` before it is sent, so a run that stops for any reason
  never pays for it a second time (ADR-196);
* answers are matched text by text, so a later run with other texts still takes the ones it can use;
* what finished before a batch expired is kept, and only the rest is reported as failed (:class:`PartialBatchError`).
"""

from __future__ import annotations

import hashlib
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from .base import CompletionRequest, ProviderError
from .batch_journal import BatchJournal
from .http_retry import _error_detail, is_retryable_http

__all__ = ["PartialBatchError", "BatchPendingError", "BatchService", "BatchStatus", "BatchRow", "batch_custom_ids",
           "batch_id_of",
           "fetch_jsonl", "best_effort_cancel", "run_batch", "take_waiting",
           "settle_batches"]


class PartialBatchError(ProviderError):
    """Some batch items failed. ``results[i]`` is the text, or ``None`` on failure.

    The provider has already set ``last_usage`` for the whole batch, so the
    caller can bill it and retry only the failed items.
    """

    def __init__(self, message: str, results: list[str | None], errors: dict[int, str]) -> None:
        super().__init__(message)
        self.results = results
        self.errors = errors


class BatchPendingError(ProviderError):
    """The batch was sent and its answers are not here yet. The next run fetches them.

    Do not send the same texts another way: they are already being paid for.
    """


def batch_custom_ids(raw_ids: list[str | None]) -> list[str]:
    """API-safe, unique ``custom_id`` values (<= 64 letters, digits, ``-`` and ``_``).

    Truncation can make two ids equal; a numeric suffix keeps them distinct so
    results never overwrite each other when matched back.
    """
    out: list[str] = []
    seen: set[str] = set()
    for i, raw in enumerate(raw_ids):
        cid = re.sub(r"[^A-Za-z0-9_-]", "_", raw or f"req-{i}")[:64]
        if cid in seen:
            suffix = f"-{i}"
            cid = cid[: 64 - len(suffix)] + suffix
        seen.add(cid)
        out.append(cid)
    return out


def fetch_jsonl(
    req: urllib.request.Request,
    label: str,
    *,
    timeout: float = 120,
    attempts: int = 4,
    sleep: Callable[[float], None] = time.sleep,
) -> list[dict[str, Any]]:
    """Download and parse a JSONL result file, retrying transient failures.

    Every failure surfaces as :class:`ProviderError` (never a bare URLError or
    JSONDecodeError), so a run reports skipped keys instead of crashing.
    """
    last: Exception | None = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = resp.read()
            rows: list[dict[str, Any]] = []
            for line in payload.decode("utf-8").splitlines():
                line = line.strip()
                if line:
                    row = json.loads(line)
                    if isinstance(row, dict):
                        rows.append(row)
            return rows
        except urllib.error.HTTPError as exc:
            detail = _error_detail(exc)
            if not is_retryable_http(exc.code):
                error = ProviderError(f"{label} batch results HTTP {exc.code}: {detail}")
                error.http_code = exc.code  # type: ignore[attr-defined]
                raise error from exc
            last = exc
        except (OSError, http.client.HTTPException, ValueError) as exc:
            # ValueError covers JSONDecodeError / UnicodeDecodeError (cut-off body).
            last = exc
        if attempt + 1 < attempts:
            sleep(min(30.0, 2.0 * (2 ** attempt)))
    raise ProviderError(f"{label} batch results download failed: {last}") from last


def batch_id_of(created: dict, label: str) -> str:
    """The id in a create answer. Without one we cannot tell whether a batch exists."""
    batch_id = created.get("id")
    if not batch_id:
        error = ProviderError(f"{label} batch create returned no id")
        error.outcome_unknown = True  # type: ignore[attr-defined]
        raise error
    return str(batch_id)


def best_effort_cancel(req: urllib.request.Request) -> None:
    """Ask the API to cancel a batch we stopped waiting for; never raises."""
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            resp.read()
    except Exception:  # cancel is advisory; the timeout error is what matters  # noqa: BLE001
        pass


# ---- the runner -------------------------------------------------------------


@dataclass
class BatchStatus:
    """``state`` is ``running``, ``ended`` (there may be results) or ``failed`` (nothing ran, nothing to pay)."""
    state: str
    note: str = ""
    raw: dict = field(default_factory=dict)


@dataclass
class BatchRow:
    custom_id: str
    text: str | None = None
    error: str = ""
    usage: dict | None = None


class BatchService(Protocol):
    name: str   # saved in the journal
    label: str  # shown to people

    def create(self, entries: list[tuple[str, dict]], tag: str) -> str: ...
    def status(self, batch_id: str) -> BatchStatus: ...
    def rows(self, batch_id: str, status: BatchStatus) -> list[BatchRow]: ...
    def recent(self) -> list[dict]: ...  # newest first: {"id", "created" (epoch), "count" or None, "tag" or None}
    def cancel(self, batch_id: str) -> None: ...


class _Gone(Exception):
    """The vendor no longer knows this batch, or it was never ours."""


#: A batch made by a request whose answer was lost was created within this time of sending it (clocks differ a little).
_LOST_BEFORE_S, _LOST_AFTER_S = 120, 900


def _note(message: str) -> None:
    """One progress line on stderr (never the key or the text being translated)."""
    try:
        print(message, file=sys.stderr, flush=True)
    except OSError:
        pass


def _hash(service: BatchService, payload: dict) -> str:
    raw = json.dumps([service.name, payload], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def run_batch(
    service: BatchService, requests: list[CompletionRequest], payloads: list[dict], *,
    journal: BatchJournal | None = None,
) -> tuple[list[str], dict]:
    """Send one batch and wait. Answers in request order and the usage not yet counted.

    Raises :class:`PartialBatchError` (with ``usage``) or :class:`BatchPendingError`. Call :func:`take_waiting` first.
    """
    journal = journal or BatchJournal()
    for _ in range(3):
        record, cids = _send(service, requests, payloads, journal)
        try:
            rows = _answers(service, record, journal, requests[0].timeout_s, requests[0].options)
            break
        except _Gone:
            continue  # that batch is forgotten: send again
    else:
        raise ProviderError(f"{service.label}: the batches of this run keep disappearing at the vendor")
    journal.used[record["key"]] = {item for r in record["requests"] for item in r["items"]}
    usage = _sum_usage([u for _record, u in journal.charges.values()])
    texts: list[str | None] = []
    errors: dict[int, str] = {}
    for i, cid in enumerate(cids):
        row = rows.get(cid)
        if row is None or row.text is None:
            errors[i] = row.error if row else "missing result"
        texts.append(None if i in errors else row.text)  # type: ignore[union-attr]
    if errors:
        i, why = next(iter(errors.items()))
        partial = PartialBatchError(
            f"{service.label}: {len(errors)}/{len(texts)} item(s) failed (e.g. {cids[i]}: {why})", texts, errors)
        partial.usage = usage  # type: ignore[attr-defined]
        raise partial
    return texts, usage  # type: ignore[return-value]


def take_waiting(
    service: BatchService, journal: BatchJournal, wanted: set[str], timeout_s: float,
) -> dict[str, tuple[str, int, int]]:
    """Answers that batches of earlier runs hold for ``wanted`` texts: item id -> (answer, position, texts in it).

    Matched per text, not per request: a new text, or a neighbour that somebody translated meanwhile, changes the
    grouping and the prompt of all others, and they must not be paid for again.
    """
    out: dict[str, tuple[str, int, int]] = {}
    for record in journal.open(service.name):
        mine = {item for r in record["requests"] for item in r["items"] if item in wanted and item not in out}
        if not mine:
            continue
        if not record["batch_id"] and not _find_lost(service, record, journal):
            journal.lose(record)
            continue
        _note(f"{service.label} {record['batch_id']}: sent by an earlier run, taking {len(mine)} text(s) from it")
        try:
            rows = _answers(service, record, journal, timeout_s, {})
        except _Gone:
            continue
        except BatchPendingError:
            raise
        except ProviderError as exc:  # the vendor refused the whole batch: nothing was paid
            _note(str(exc))
            continue
        journal.used[record["key"]] = mine
        for r in record["requests"]:
            row = rows.get(r["id"])
            if row is not None and row.text is not None:
                out.update({item: (row.text, i, len(r["items"])) for i, item in enumerate(r["items"]) if item in mine})
    return out


def _answers(service, record: dict, journal, timeout_s: float, opts: dict) -> dict[str, BatchRow]:
    deadline = time.monotonic() + max(120, len(record["requests"]) * max(30, timeout_s))
    status = _wait(service, record, journal, deadline,
                   float(opts.get("batch_poll_s") or 2.0), float(opts.get("batch_progress_s") or 30.0))
    return {row.custom_id: row for row in _download(service, record, status, journal)}


def _send(service, requests, payloads, journal) -> tuple[dict, list[str]]:
    raw = [r.custom_id or None for r in requests]
    if journal.saved:
        # The hash in the id proves later that a batch found again is really this one.
        raw = [f"{(name or 'req')[:40]}-{_hash(service, p)[:20]}" for name, p in zip(raw, payloads)]
    cids = batch_custom_ids(raw)
    record = journal.add(
        service=service.name, model=requests[0].model, locale=requests[0].target_locale or "",
        requests=[{"id": cid, "items": list(r.item_ids)} for r, cid in zip(requests, cids)],
        estimate_usd=journal.price(requests))
    try:
        batch_id = service.create(list(zip(cids, payloads)), record["key"])
    except ProviderError as exc:
        if not getattr(exc, "outcome_unknown", False):
            journal.drop(record["key"])  # refused: nothing was started
            raise
        if not _find_lost(service, record, journal):
            raise BatchPendingError(
                f"{service.label}: no answer after sending ({exc}). It may have been accepted, so it is not sent "
                "again now; the next run looks for it first.") from exc
        batch_id = record["batch_id"]
    journal.update(record, batch_id=batch_id)
    _note(f"{service.label} {batch_id}: {len(cids)} request(s) submitted. Batches run "
          "asynchronously at about half price; expect minutes, not seconds.")
    return record, cids


def _find_lost(service, record: dict, journal) -> bool:
    """Look for the batch of a request whose answer never came. Sets ``batch_id`` when there is exactly one match."""
    try:
        recent = service.recent()
    except ProviderError as exc:
        raise BatchPendingError(
            f"{service.label}: cannot check whether the last batch was accepted ({exc}). The next run tries again."
        ) from exc
    known = {r["batch_id"] for r in journal.open(service.name)}
    start = float(record["started"])
    match = [b for b in recent if b["id"] not in known and (
        b.get("tag") == record["key"] if b.get("count") is None else
        b["count"] == len(record["requests"]) and start - _LOST_BEFORE_S <= b["created"] <= start + _LOST_AFTER_S)]
    if len(match) != 1:
        return False
    journal.update(record, batch_id=match[0]["id"], found_again=True)
    return True


def _wait(service, record: dict, journal, deadline: float, poll_s: float, every_s: float) -> BatchStatus:
    batch_id, name = record["batch_id"], f"{service.label} {record['batch_id']}"
    started = time.monotonic()
    next_note = started
    while True:
        try:
            status = service.status(batch_id)
        except ProviderError as exc:
            code = getattr(exc, "http_code", None)
            if code in (404, 410):
                _note(f"{name}: the vendor no longer knows this batch")
                journal.lose(record)
                raise _Gone from exc
            if code is not None and not is_retryable_http(code):
                raise BatchPendingError(f"{name}: cannot ask for its state ({exc}). The next run fetches it.") from exc
            status = BatchStatus("running", f"state unknown, asking again ({exc})")
        if status.state == "failed":
            journal.drop(record["key"])
            raise ProviderError(f"{name} failed: {status.note}")
        now = time.monotonic()
        if status.state == "ended":
            _note(f"{name}: ended after {int(now - started)}s")
            return status
        if now > deadline:
            if journal.saved:
                raise BatchPendingError(
                    f"{name} is still running after {int(now - started)}s. It is paid for and keeps running; "
                    "the next run fetches its answers.")
            service.cancel(batch_id)  # nobody will come back for it
            raise BatchPendingError(f"{name} timed out (cancel requested)")
        if now >= next_note:
            next_note = now + every_s
            _note(f"{name}: {status.note or 'waiting'}, {int(now - started)}s elapsed")
        time.sleep(poll_s)


def _download(service, record: dict, status: BatchStatus, journal) -> list[BatchRow]:
    name = f"{service.label} {record['batch_id']}"
    try:
        rows = service.rows(record["batch_id"], status)
    except ProviderError as exc:
        if getattr(exc, "http_code", None) in (404, 410):
            journal.lose(record)
            raise _Gone from exc
        raise BatchPendingError(f"{name}: its answers could not be downloaded ({exc}). The next run tries again.") from exc
    if record.get("found_again") and not {r["id"] for r in record["requests"]} & {row.custom_id for row in rows}:
        journal.lose(record)  # same size and time, but another program's batch
        raise _Gone
    if record.get("counted"):
        journal.seen_before.add(record["key"])
    else:
        journal.charges[record["key"]] = (record, _sum_usage([row.usage for row in rows if row.usage]))
    return rows


def _sum_usage(parts: list[dict]) -> dict:
    total: dict[str, Any] = {"input_tokens": 0, "output_tokens": 0}
    for usage in parts:
        for name, value in usage.items():
            if name != "batch":
                total[name] = total.get(name, 0) + value
    return {**total, "batch": True}  # priced at the batch rate


def settle_batches(service: BatchService, journal: BatchJournal) -> list[str]:
    """Count batches of earlier runs that ended since. Returns the ids of those still running.

    Their answers stay available for a later run that needs them. Never raises: this is bookkeeping.
    """
    running: list[str] = []
    for record in journal.open(service.name):
        if record.get("counted") or record["key"] in journal.charges:
            continue
        try:
            if not record["batch_id"]:
                if time.time() - float(record["started"]) < _LOST_AFTER_S:
                    continue  # sent moments ago: the vendor may list it later
                if not _find_lost(service, record, journal):
                    journal.lose(record)
                    continue
            status = service.status(record["batch_id"])
            if status.state == "running":
                running.append(record["batch_id"])
            elif status.state == "failed":
                journal.drop(record["key"])
            else:
                _download(service, record, status, journal)
        except _Gone:
            continue
        except ProviderError as exc:
            if getattr(exc, "http_code", None) in (404, 410):
                journal.lose(record)
    return running
