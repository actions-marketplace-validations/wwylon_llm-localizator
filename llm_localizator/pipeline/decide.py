"""Will a run translate this text, and if not, why? One rule for the run, the preview and ``why`` (ADR-199)."""

from __future__ import annotations

from ..catalog.state import context_fingerprint, is_locked, is_verified, needs_translation, same_text
from .tiers import TIER_HUMAN, tier_for

__all__ = ["DUE", "REASONS", "decide"]

#: Every answer, in the words shown to people.
REASONS: dict[str, str] = {
    "new": "there is no translation yet",
    "source_changed": "the source text changed after it was translated",
    "context_changed": "the note, screen or length limit for translators changed after it was translated",
    "forced": "it is up to date, but the run was told to translate everything again",
    "named": "the run was told to translate this text",
    "current": "it is translated and up to date",
    "gone": "it was translated, but the text is missing in the file now",
    "unrecorded": "the file already had a translation that this tool did not write",
    "locked": "it is locked",
    "approved": "a reviewer approved it",
    "person": "it is meant for a person to translate",
    "person_due": "it needs a translation, but it is meant for a person to translate",
    "on_request": "it is in a place that is translated only on request",
    "not_named": "the run was limited to other texts",
    "skipped": "the settings say not to translate it",
    "empty": "the source has no text",
    "frozen": "the language is frozen, so a run leaves it alone unless you name it",
}
#: The answers that mean "yes, the run translates it".
DUE = frozenset({"new", "source_changed", "context_changed", "forced", "named"})


def _due(source: str, entry: dict | None, force: bool, context: dict) -> str | None:
    if not needs_translation(source, entry, force, **context):
        return None
    if entry is None:
        return "new"
    if not same_text(entry.get("src_sha"), source):
        return "source_changed"
    now, before = context_fingerprint(**context), entry.get("context_sha")
    return "context_changed" if now is not None and before is not None and now != before else "forced"


def decide(
    cfg, notes, namespace: str, key: str, source: object, current: object, entry: dict | None, *,
    force: bool = False, named: bool | None = None, skip_unrecorded: bool = True,
) -> str:
    """A code of :data:`REASONS`. ``named``: None for a normal run, else whether the run's list holds this text."""
    if not isinstance(source, str) or not source.strip():
        return "skipped" if cfg.is_skipped(namespace, key, None) else "empty"
    if cfg.is_skipped(namespace, key, source):
        return "skipped"
    if tier_for(cfg, notes, namespace, key) == TIER_HUMAN:
        waiting = not is_locked(entry) and not is_verified(entry) and needs_translation(
            source, entry, force, **notes.stale_args(namespace, key))
        return "person_due" if waiting else "person"
    if named is False:
        return "not_named"
    if named is None and cfg.is_request_only(namespace, key):
        return "on_request"
    if is_locked(entry):
        return "locked"
    if not force and is_verified(entry):
        return "approved"
    if named:
        return _due(source, entry, force, notes.stale_args(namespace, key)) or "named"
    text = current if isinstance(current, str) else ""
    if skip_unrecorded and not force and entry is None and text.strip() and text != source:
        return "unrecorded"
    why = _due(source, entry, force, notes.stale_args(namespace, key))
    return why or ("current" if text.strip() else "gone")
