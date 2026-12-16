"""Signed review tickets for the offline review page (ADR-193).

A volunteer reviewer has no account and cannot reach the localhost server, so the review round trip stays offline:
``export --format review-html`` embeds a ticket (id, expiry, locales and the exact keys sent), signed with a secret
kept in the user's own llm-localizator home (``secrets/<project>/``), never in the project folder. The downloaded review file carries the ticket back. ``import`` turns a
row the reviewer marked "Approve" into a human approval only when the signature matches, the ticket has not expired
and the key was in the ticket. Anyone with the page can still edit text; edits go through the normal import
validation and are never auto-approved by the ticket alone.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

__all__ = ["DEFAULT_DAYS", "issue_ticket", "check_ticket", "reviewer_stamp", "secret_dir"]

DEFAULT_DAYS = 30
_SECRET_FILE = "review_secret"


def secret_dir(cfg) -> Path:
    """Per-user folder for the signing secret: never inside the project, whose state may be committed."""
    from ...projects.registry import registry_home

    name = "".join(c if c.isalnum() or c in "-_." else "_" for c in str(cfg.name or "project"))
    return registry_home() / "secrets" / name


def _secret(state_root: Path) -> bytes:
    path = Path(state_root) / _SECRET_FILE
    if path.is_file():
        text = path.read_text(encoding="utf-8").strip()
        if len(text) >= 32:
            return text.encode("ascii")
    path.parent.mkdir(parents=True, exist_ok=True)
    text = secrets.token_hex(32)
    path.write_text(text + "\n", encoding="utf-8")
    return text.encode("ascii")


def _body(ticket: dict) -> bytes:
    fields = {name: ticket.get(name) for name in ("id", "expires", "locales", "keys")}
    return json.dumps(fields, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def issue_ticket(state_root: Path, locales: list[str], keys: list[str], *, days: int = DEFAULT_DAYS,
                 now: datetime | None = None) -> dict:
    """A ticket for ``keys`` (``namespace.key``) in ``locales``, valid for ``days``."""
    moment = now or datetime.now(timezone.utc)
    ticket = {
        "id": secrets.token_hex(8),
        "expires": (moment + timedelta(days=max(1, int(days)))).replace(microsecond=0).isoformat(),
        "locales": sorted(set(locales)),
        "keys": sorted(set(keys)),
    }
    ticket["sig"] = hmac.new(_secret(state_root), _body(ticket), hashlib.sha256).hexdigest()
    return ticket


def check_ticket(state_root: Path, ticket: object, *, now: datetime | None = None) -> str | None:
    """``None`` when the ticket is genuine and current, else the reason it is not."""
    if not isinstance(ticket, dict) or not isinstance(ticket.get("sig"), str):
        return "the review file has no review ticket"
    if not (Path(state_root) / _SECRET_FILE).is_file():
        return "this project never issued a review ticket"
    expected = hmac.new(_secret(state_root), _body(ticket), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, ticket["sig"]):
        return "the review ticket is not from this project, or the file was changed"
    try:
        expires = datetime.fromisoformat(str(ticket.get("expires")))
    except ValueError:
        return "the review ticket has no valid expiry"
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if (now or datetime.now(timezone.utc)) > expires:
        return f"the review ticket expired on {expires.date().isoformat()}"
    return None


def reviewer_stamp(name: object, native_speaker: object) -> str:
    """``verified_by`` for an approval from the review page: ``review:<name>`` (+ ``, native``)."""
    clean = " ".join(str(name or "").split())[:60]
    if not clean:
        return ""
    return f"review:{clean}" + (", native" if native_speaker is True else "")
