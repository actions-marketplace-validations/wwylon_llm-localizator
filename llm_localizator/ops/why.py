"""Why one text is or is not translated, per language, and what is known about it (ADR-199). Read-only."""

from __future__ import annotations

from ..catalog import catalog_for
from ..catalog.drafts import DraftStore, draft_id
from ..catalog.flags import FlagStore
from ..catalog.scores import quality_score_of
from ..catalog.state import state_key
from ..pipeline.decide import DUE, REASONS, decide
from ..pipeline.recording import provenance_stores
from ..projects import ContextNotes, ProjectConfig
from .catalogue_gaps import edited_outside
from .types import OpResult

__all__ = ["why_text"]


def _notes(cfg: ProjectConfig, scores, locale: str, ns: str, key: str, text: object, entry: dict | None) -> list[dict]:
    """What else a person should know: code, words and the detail that goes with them."""
    out: list[dict] = []

    def add(code: str, text: str, detail: str = "") -> None:
        out.append({"code": code, "text": f"{text}: {detail}" if detail else text, "detail": detail})

    if entry and entry.get("status") == "rejected":
        add("rejected", "a review rejected this text", str(entry.get("rejected_by") or ""))
    if entry and isinstance(text, str) and text.strip() and edited_outside(entry, text):
        add("edited_outside", "somebody changed the text in the file without this tool")
    if cfg.flags_path:
        for row in FlagStore(cfg.flags_path).rows():
            if (row.get("locale"), row.get("namespace"), row.get("key")) == (locale, ns, key):
                add("flagged", "it is on the list of texts to look at", str(row.get("reason") or ""))
    score = quality_score_of(scores.get(locale, ns, key))
    if score is not None and score < cfg.quality_threshold:
        add("low_score", "its score is under the limit", f"{score:.2f} < {cfg.quality_threshold:.2f}")
    if draft_id(locale, ns, key) in DraftStore.for_project(cfg).items():
        add("draft", "a draft waits for a person to accept it")
    return out


def why_text(cfg: ProjectConfig, namespace: str, key: str, locales: list[str] | None = None) -> OpResult:
    from .explain_skip import explain_key

    catalog = catalog_for(cfg)
    source_map = catalog.load(cfg.source_locale, namespace)
    name = state_key(namespace, key)
    if key not in source_map:
        return OpResult.fail("explain-skip", f"no text named {name} in {cfg.source_locale}", exit_code=64)
    source = source_map[key]
    stores, notes = provenance_stores(cfg), ContextNotes(cfg.context_dir)
    answers = []
    for locale in locales or cfg.targets:
        text, entry = catalog.load(locale, namespace).get(key), stores.state.entry(locale, namespace, key)
        code = decide(cfg, notes, namespace, key, source, text, entry)
        if code in DUE and cfg.is_frozen(locale):
            code = "frozen"
        reason = REASONS[code]
        if code == "skipped":
            rules = explain_key(cfg, namespace, key, source if isinstance(source, str) else None)["reasons"]
            reason += f" ({', '.join(rules)})" if rules else ""
        events = stores.history.events_for(locale, namespace, key, limit=1)
        last = events[-1] if events else None
        answers.append({
            "locale": locale, "code": code, "due": code in DUE, "reason": reason,
            "notes": _notes(cfg, stores.scores, locale, namespace, key, text, entry),
            "last": None if last is None else {"ts": last.ts, "trigger": last.trigger, "model": last.model},
        })
    lines = []
    for row in answers:
        lines.append(f"{row['locale']}: {'will be translated' if row['due'] else 'will not be translated'}: {row['reason']}")
        lines += [f"    {note['text']}" for note in row["notes"]]
        if row["last"]:
            lines.append(f"    last step: {row['last']['ts']} by {row['last']['trigger']} ({row['last']['model']})")
    return OpResult(ok=True, exit_code=0, command="explain-skip", summary=f"{name}: {len(answers)} language(s)",
                    lines=lines, data={"namespace": namespace, "key": key, "source": source, "answers": answers})
