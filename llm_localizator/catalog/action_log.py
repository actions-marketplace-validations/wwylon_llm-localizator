"""Append-only record of what was run on a project (ADR-169).

Lives at ``{state}/actions.jsonl``. One row per operation: names and counts only, never tokens,
request bodies or translated text. Writing it must never fail the operation it records.
"""

from __future__ import annotations

import json
import logging

from .io import append_text_line, update_text_locked
from .jsonl import iter_jsonl_objects, jsonl_lines
from .state import now_iso

__all__ = ["ACTIONS_NAME", "log_action", "read_actions"]

ACTIONS_NAME = "actions.jsonl"
_MAX_BYTES = 2_000_000
_KEEP_ROWS = 4_000
_log = logging.getLogger(__name__)


def log_action(
    cfg,
    command: str,
    *,
    source: str,
    user: str = "",
    locales=None,
    exit_code: int = 0,
    seconds: float = 0.0,
    summary: str = "",
) -> None:
    """Record one action for *cfg*. Errors are logged and swallowed."""
    try:
        if isinstance(locales, str):
            locales = [part.strip() for part in locales.split(",") if part.strip()]
        row = {
            "ts": now_iso(),
            "command": command.replace("_", "-"),
            "source": source,
            "user": user or "",
            "locales": [str(x) for x in (locales or [])],
            "exit": int(exit_code),
            "seconds": round(float(seconds), 2),
            "summary": " ".join(str(summary or "").split())[:200],
        }
        path = cfg.state_root() / ACTIONS_NAME
        # History alone never creates a state folder inside the consumer's repo.
        if not path.parent.is_dir() and path.parent.is_relative_to(cfg.root):
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        append_text_line(path, json.dumps(row, ensure_ascii=False))
        if path.stat().st_size > _MAX_BYTES:
            # Trim under the append lock so a row written meanwhile is kept (code health P0).
            update_text_locked(path, lambda text: "\n".join(list(jsonl_lines(text))[-_KEEP_ROWS:]) + "\n")
    except Exception:  # noqa: BLE001 - history is best effort
        _log.warning("could not record action %s", command, exc_info=True)


def read_actions(cfg, *, limit: int = 200, command: str = "") -> list[dict]:
    """Newest first."""
    path = cfg.state_root() / ACTIONS_NAME
    if not path.is_file():
        return []
    rows = [raw for raw, _line in iter_jsonl_objects(path)
            if not command or raw.get("command") == command]
    return rows[::-1][:max(1, limit)]
