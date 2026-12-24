"""Which cloud batches were sent and are not finished with yet (ADR-196).

A batch is paid for when it is sent, and it keeps running at the vendor when our run stops. ``batches.json`` next to the
spend ledger remembers its id and a hash of every text in it, so the next run fetches the answers instead of paying
again. It holds no text and no key.
"""

from __future__ import annotations

import json
import os
import secrets
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..catalog.io import atomic_write_text, read_json
from ..catalog.mutation_lock import mutation_lock

__all__ = ["BatchJournal", "FILE_NAME", "KEEP_S"]

FILE_NAME = "batches.json"
#: Anthropic keeps results 29 days and OpenAI 30: an older record cannot be fetched any more.
KEEP_S = 28 * 24 * 3600


class BatchJournal:
    """Records under ``path``; in memory only when ``path`` is None (a provider used without a project).

    A record: ``key`` (ours), ``service``, ``batch_id`` ("" until the vendor answered), ``started``, ``model``,
    ``locale``, ``estimate_usd`` (None when not known; absent in older records), ``requests`` (``id`` + ``items``, one hash per text, "" once its answer is saved) and ``counted`` (its cost is in the ledger).
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        #: Estimates what a list of requests costs; set where the project's prices are known.
        self.price: Callable[[list], float | None] = lambda _requests: None
        self._memory: list[dict] = []
        #: Usage to put in the ledger: record key -> (record, usage).
        self.charges: dict[str, tuple[dict, dict]] = {}
        #: Batches whose cost will never be known.
        self.lost: list[dict] = []
        #: Record key -> texts whose answers this run took, and the records an earlier run had already counted.
        self.used: dict[str, set[str]] = {}
        self.seen_before: set[str] = set()

    @property
    def saved(self) -> bool:
        return self.path is not None

    def _load(self) -> list[dict]:
        if self.path is None:
            return self._memory
        if not self.path.exists():
            return []
        try:
            rows = read_json(self.path)["batches"]
            return [r for r in rows if isinstance(r, dict) and r.get("key") and isinstance(r.get("requests"), list)]
        except (ValueError, KeyError, TypeError):
            # Keep the damaged file for a person to look at; an unreadable one must not stop every run.
            os.replace(self.path, self.path.with_name(self.path.name + ".broken"))
            return []

    def _change(self, edit) -> Any:
        if self.path is None:
            result, self._memory = edit(self._memory)
            return result
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with mutation_lock(self.path.with_name(".batches.lock"), timeout_s=60.0):
            before = self._load()
            result, after = edit([dict(r) for r in before])
            if after != before:
                atomic_write_text(self.path, json.dumps({"version": 1, "batches": after}, indent=1) + "\n")
            return result

    def rows(self) -> list[dict]:
        """Every record as it stands. Only reads: a damaged file is an error here, and nothing is moved or dropped."""
        if self.path is None or not self.path.exists():
            return []
        return [r for r in read_json(self.path)["batches"] if isinstance(r, dict) and r.get("key")]

    def open(self, service: str) -> list[dict]:
        """Records of ``service``, oldest first. Those too old to fetch are dropped."""
        limit = time.time() - KEEP_S

        def edit(rows):
            old = [r for r in rows if float(r.get("started") or 0) < limit]
            self.lost.extend(r for r in old if not r.get("counted"))
            rows = [r for r in rows if r not in old]
            return [dict(r) for r in rows if r.get("service") == service], rows

        return self._change(edit)

    def add(self, *, service: str, model: str, locale: str, requests: list[dict],
            estimate_usd: float | None = None) -> dict:
        record = {"key": secrets.token_hex(8), "service": service, "batch_id": "", "started": time.time(),
                  "model": model, "locale": locale, "estimate_usd": estimate_usd, "requests": requests, "counted": False}
        self._change(lambda rows: (None, [*rows, dict(record)]))
        return record

    def update(self, record: dict, **values) -> None:
        record.update(values)
        self._change(lambda rows: (None, [{**r, **values} if r["key"] == record["key"] else r for r in rows]))

    def drop(self, *keys: str) -> None:
        self._change(lambda rows: (None, [r for r in rows if r["key"] not in keys]))

    def lose(self, record: dict) -> None:
        """Forget a batch that cannot be fetched. Unless it was counted, its cost stays unknown."""
        self.drop(record["key"])
        self.charges.pop(record["key"], None)
        if not record.get("counted"):
            self.lost.append(record)

    def finish(self, *, aborted: bool = False) -> None:
        """The answers taken by this run are saved in the message files: forget them.

        A batch stays while it holds answers for texts that this run did not ask for.

        After an aborted run they are kept once, for the texts that were not reached. A second abort on the same
        answers drops them, or the run would stop at the same place for ever.
        """
        done = {k: v for k, v in self.used.items() if not aborted or k in self.seen_before}
        self.used = {}
        if not done:
            return

        def edit(rows):
            kept = []
            for row in rows:
                taken = done.get(row["key"])
                if taken is not None:
                    row = {**row, "requests": [
                        {**r, "items": ["" if item in taken else item for item in r["items"]]} for r in row["requests"]]}
                    if not any(item for r in row["requests"] for item in r["items"]):
                        continue
                kept.append(row)
            return None, kept

        self._change(edit)
