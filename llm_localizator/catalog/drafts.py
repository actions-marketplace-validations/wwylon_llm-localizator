"""Model drafts waiting for a person to accept them (ADR-91).

A draft is one model translation for one key, kept apart from the catalogue, state, history
and TM until accepted. The record carries the source text it was made from, so a draft whose
source has since changed is recognised as stale and never applied. Callers hold the project
mutation lock (ADR-24) to write.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .json_items_store import JsonItemsStore
from .state import now_iso

__all__ = ["DraftStore", "draft_id", "drafts_path"]


def draft_id(locale: str, namespace: str, key: str) -> str:
    return f"{locale}:{namespace}.{key}"


def drafts_path(cfg) -> Path:
    return cfg.state_root() / "drafts.json"


class DraftStore(JsonItemsStore):
    @classmethod
    def for_project(cls, cfg) -> "DraftStore":
        return cls(drafts_path(cfg))

    def put(self, locale: str, namespace: str, key: str, **fields: Any) -> dict[str, Any]:
        """Store a draft; a newer draft for the same key replaces the older one."""
        entry = {
            "locale": locale, "namespace": namespace, "key": key, "ts": now_iso(), **fields,
        }
        with self._mutating():
            items = self.items()
            items[draft_id(locale, namespace, key)] = entry
            self._write(items)
        return entry

    def discard(self, did: str) -> bool:
        return self._remove(did)
