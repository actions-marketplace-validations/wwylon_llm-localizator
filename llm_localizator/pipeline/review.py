"""LLM review pass: promote machine translations to reviewed.

A second, independent look at translations the first pass produced. Keys carry a
``status`` in the state file; this pass moves ``machine`` to ``llm_reviewed``
when the reviewer agrees, applies a correction when it offers one, and marks
``needs_better_model`` when it rejects outright -- which is the signal to route
that locale to a larger model rather than retry the same one.

The reviewer's verdict is only accepted if the corrected text still passes
:func:`validate_translation`. A reviewer that "fixes" a string by dropping a
placeholder must not be trusted over the validator.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from ..catalog import Catalog, StateStore
from ..catalog.history import HistoryEvent
from ..catalog.mutation_lock import project_mutation_lock
from ..catalog.state import is_locked, is_verified
from ..core.cldr import language_name
from ..core.hash import src_hash
from ..core.quality import score_translation
from ..core.standards import get_standard
from ..core.validate import validate_translation  # noqa: F401 — kept for callers/tests
from .run_outcome import finish_record
from .undo_log import UndoLog
from .candidates import validate_candidate
from ..projects import ContextNotes, ProjectConfig, glossary_prompt_block
from ..providers import CompletionRequest, Provider, ProviderError, metered_complete
from ..providers._prompt_utils import parse_json_array
from ..reporting import log_heartbeat, progress_line, report as default_report, report_metric, report_run_summary
from ._shared import WorkItem, glossary_lookup
from .checkpoint import flush_pending
from .recording import ProvenanceStores, provenance_stores, record_candidate
from .run_manifest import RunManifest, config_fingerprint
from .translate_run import batch_glossary

__all__ = ["ReviewResult", "run_review", "STATUS_MACHINE", "STATUS_REVIEWED", "STATUS_REJECTED"]

Reporter = Callable[[str], None]

STATUS_MACHINE = "machine"
STATUS_REVIEWED = "llm_reviewed"
STATUS_REJECTED = "needs_better_model"

#: Statuses a review pass will pick up.
REVIEWABLE = frozenset({STATUS_MACHINE, STATUS_REJECTED})

#: Soft cap on EN+TR chars per review request. JSON-schema decode on small
#: local models is slow; packing by count alone still times out on long keys.
REVIEW_BATCH_CHARS = 2000

_VERDICT_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "index": {"type": "integer"},
            "verdict": {"type": "string", "enum": ["ok", "fixed", "reject"]},
            "text": {"type": "string"},
        },
        "required": ["index", "verdict"],
    },
}


@dataclass
class ReviewResult:
    checked: int = 0
    approved: int = 0
    corrected: int = 0
    rejected: list[str] = field(default_factory=list)
    unanswered: int = 0
    #: Answers dropped because the text changed while the model was working.
    changed: int = 0
    unknown_keys: list[str] = field(default_factory=list)


def build_review_prompt(items: list[tuple[str, str]], language: str, domain: str,
                        glossary_block: str) -> str:
    lines = [f"{i}. EN: {en}\n   {language}: {tr}" for i, (en, tr) in enumerate(items)]
    glossary_line = f"{glossary_block}\n" if glossary_block else ""
    return (
        f"You are a senior reviewer of {language} translations for {domain}.\n"
        f"{glossary_line}"
        f"Review each numbered translation below.\n"
        f"\n"
        f"For each item return an object with:\n"
        f'  "index":   the item number exactly as shown (numbering starts at 0)\n'
        f'  "verdict": "ok" if the translation is correct and natural,\n'
        f'             "fixed" if you are supplying a better translation,\n'
        f'             "reject" if it is wrong and you cannot repair it\n'
        f'  "text":    required when verdict is "fixed" -- the corrected translation\n'
        f"\n"
        f"Rules:\n"
        f"1. Output ONLY a JSON array of {len(items)} objects.\n"
        f"2. ICU placeholders are English code identifiers in `{{name}}` form — keep every "
        f"one exactly as in the source (Latin letters, same spelling) in any correction.\n"
        f"3. Prefer 'ok' -- only correct a genuine error, not a stylistic preference.\n"
        f"\n"
        + "\n".join(lines)
    )


#: One text to review: namespace, key, source text, translation.
_Item = tuple[str, str, str, str]


@dataclass
class _Review:
    """What the steps of one review run share."""
    cfg: ProjectConfig
    catalog: Catalog
    provider: Provider
    locale: str
    model: str
    report: Reporter
    notes: ContextNotes
    glossary_of: Callable[[object], dict]
    stores: ProvenanceStores
    result: ReviewResult
    undo: UndoLog | None = None

    @property
    def language(self) -> str:
        return language_name(self.locale)

    def still_open(self, item: _Item) -> bool:
        """The file and the record are as they were when the item was picked."""
        ns, key, en, tr = item
        return (
            self.catalog.load(self.locale, ns).get(key) == tr
            and self.catalog.load(self.cfg.source_locale, ns).get(key) == en
            and _open_for_review(self.stores.state.entry(self.locale, ns, key))
        )


def _collect(rv: _Review, ns_list: list[str], named: set[tuple[str, str]] | None) -> list[_Item]:
    """Every text to review, picked up front so progress denominators stay honest.

    `needs_better_model` is re-reviewed as well as `machine`: that status means a previous reviewer rejected the text
    outright, and the usual response is to retry against a larger model rather than leave it permanently unreviewed.
    """
    cfg, state = rv.cfg, rv.stores.state

    def already_rejected(ns: str, key: str, text: str) -> bool:
        # A rejection by this same model of this same text would only repeat:
        # it waits for a larger model or a changed translation instead.
        entry = state.entry(rv.locale, ns, key) or {}
        return (
            entry.get("status") == STATUS_REJECTED
            and entry.get("rejected_by") == rv.model
            and entry.get("rejected_sha") == src_hash(text)
        )

    picked: list[_Item] = []
    for ns in ns_list:
        source = rv.catalog.load(cfg.source_locale, ns)
        target = rv.catalog.load(rv.locale, ns)
        picked.extend(
            (ns, key, source[key], target[key])
            for key in source
            if key in target
            and not cfg.is_skipped(ns, key, source[key] if isinstance(source[key], str) else None)
            and (named is None or (ns, key) in named)
            and _open_for_review(state.entry(rv.locale, ns, key))
            and not already_rejected(ns, key, target[key])
        )
    if named:
        found = {(ns, key) for ns, key, _, _ in picked}
        rv.result.unknown_keys = sorted(f"{ns}.{key}" for ns, key in named - found)
        for name in rv.result.unknown_keys:
            rv.report(f"  named key not reviewable for {rv.locale}: {name}")
    return picked


def _ask(rv: _Review, pairs: list[tuple[str, str]], glossary_block: str) -> list[dict | None]:
    """One question to the reviewer: a verdict per pair, ``None`` where it gave no clear one."""
    with log_heartbeat(f"waiting on {rv.model} ({len(pairs)} keys)", reporter=rv.report):
        raw = metered_complete(rv.cfg, rv.provider, rv.locale, CompletionRequest(
            prompt=build_review_prompt(pairs, rv.language, rv.cfg.domain, glossary_block), model=rv.model,
            schema=_VERDICT_SCHEMA, timeout_s=rv.cfg.provider.timeout_batch_s,
            options={"target_lang": rv.locale, "locale": rv.locale},
        ))
    return _parse(raw, len(pairs))


def _ask_batch(rv: _Review, batch: list[_Item], glossary_block: str) -> list[dict | None]:
    """Verdicts for a batch.

    A missing, duplicate or out-of-range index is asked once more, for just those items. Never treat silence as
    approval.
    """
    pairs = [(en, tr) for _, _, en, tr in batch]
    verdicts = _ask(rv, pairs, glossary_block)
    missing = [i for i, v in enumerate(verdicts) if v is None]
    if not missing:
        return verdicts
    rv.report(f"    WARN: {len(missing)} of {len(batch)} verdict(s) missing or ambiguous; retrying once")
    try:
        retry = _ask(rv, [pairs[i] for i in missing], glossary_block)
    except ProviderError as exc:
        # Keep what the first call answered; only the gaps stay open.
        rv.report(f"    WARN: retry for missing verdicts failed: {exc}")
        retry = [None] * len(missing)
    for slot, verdict in zip(missing, retry):
        verdicts[slot] = verdict
    left = sum(1 for v in verdicts if v is None)
    if left:
        rv.result.unanswered += left
        rv.report(f"    WARN: {left} not answered by {rv.model}")
    return verdicts


def _apply(rv: _Review, batch: list[_Item], verdicts: list[dict | None]) -> bool:
    """Write the answers under the lock, without those whose text changed meanwhile. True when history was written."""
    answered = [(item, verdict) for item, verdict in zip(batch, verdicts) if verdict is not None]
    with project_mutation_lock(rv.cfg):
        current = [(item, verdict) for item, verdict in answered if rv.still_open(item)]
        if len(current) != len(answered):
            rv.result.changed += len(answered) - len(current)
            rv.report(f"    skipped {len(answered) - len(current)} answer(s): the text changed during the review")
        return _write_verdicts(
            rv.cfg, rv.catalog, rv.stores, rv.glossary_of, rv.locale, rv.model, current, rv.result, rv.report,
            undo=rv.undo)


def _review_batches(rv: _Review, batches: list[list[_Item]], total: int) -> int:
    """Ask and apply batch by batch; returns the number of texts that were still open.

    The model is asked without the lock, so people can go on editing; the lock is held only to write an answer,
    and an answer about a text that changed meanwhile is dropped (code health A7).
    """
    result, report = rv.result, rv.report
    done = 0
    corrected = False
    while batches:
        picked = batches.pop(0)
        batch = [item for item in picked if rv.still_open(item)]
        if len(batch) != len(picked):
            total -= len(picked) - len(batch)
            report(f"    skipped {len(picked) - len(batch)} key(s) changed since the scan")
        if not batch:
            continue
        report(progress_line(done, total, f"batch of {len(batch)} ({batch[0][0]})"))
        items = [WorkItem(namespace=ns, locale=rv.locale, key=key, source=en) for ns, key, en, _tr in batch]
        glossary_block = glossary_prompt_block(
            batch_glossary(rv.cfg, rv.notes, items), rv.locale, rv.language, sources=[item.source for item in items])
        chars = len(build_review_prompt(
            [(en, tr) for _, _, en, tr in batch], rv.language, rv.cfg.domain, glossary_block))
        report(f"    → {rv.model}: {len(batch)} key(s), {chars} chars")
        try:
            verdicts = _ask_batch(rv, batch, glossary_block)
        except ProviderError as exc:
            _abort_provider(rv.provider, rv.model)
            failed = f"    WARN: review batch failed ({chars} chars, n={len(batch)}): {exc}"
            if len(batch) > 1 and _looks_like_capacity_error(exc):
                mid = max(1, len(batch) // 2)
                report(f"{failed}; splitting into {mid}+{len(batch) - mid}")
                batches[:0] = [batch[:mid], batch[mid:]]
                continue
            report(failed)
            label = "skipped batch after error"
        else:
            corrected |= _apply(rv, batch, verdicts)
            label = f"{batch[-1][0]}.{batch[-1][1]}"
        result.checked += len(batch)
        done += len(batch)
        report(progress_line(done, total, label))
        report_metric(done=done, total=total)
    if corrected:
        rv.stores.history.compact(rv.locale)
    return total


def _dry_run_batches(rv: _Review, batches: list[list[_Item]], total: int) -> None:
    done = 0
    for batch in batches:
        rv.report(progress_line(done, total, f"batch of {len(batch)} ({batch[0][0]})"))
        rv.result.checked += len(batch)
        done += len(batch)
        rv.report(progress_line(done, total, f"would review {len(batch)} key(s)"))
        report_metric(done=done, total=total)


def _finish(cfg: ProjectConfig, manifest: RunManifest, result: ReviewResult, total: int) -> ReviewResult:
    try:
        manifest.finish(
            processed=result.checked, total=total, approved=result.approved, corrected=result.corrected,
            rejected=len(result.rejected),
        )
        finish_record(cfg, manifest)
        report_run_summary(manifest)
    except OSError:
        pass
    return result


def run_review(
    cfg: ProjectConfig,
    catalog: Catalog,
    provider: Provider,
    *,
    locale: str,
    namespaces: list[str] | None = None,
    batch_size: int = 5,
    model: str | None = None,
    dry_run: bool = False,
    keys: list[str] | None = None,
    report: Reporter = default_report,
) -> ReviewResult:
    from .improve import _parse_named_keys

    result = ReviewResult()
    notes = ContextNotes(cfg.context_dir)
    review_model = model or cfg.judge_model_for(locale) or cfg.model_for(locale)
    rv = _Review(
        cfg=cfg, catalog=catalog, provider=provider, locale=locale, model=review_model, report=report, notes=notes,
        glossary_of=glossary_lookup(cfg, notes), stores=provenance_stores(cfg), result=result,
    )
    ns_list = namespaces or cfg.namespaces_for(catalog)
    pending = _collect(rv, ns_list, set(_parse_named_keys(keys, ns_list)) if keys else None)

    total = len(pending)
    manifest = RunManifest.start(
        command="review",
        locales=[locale],
        model=review_model,
        config_hash=config_fingerprint({
            "domain": cfg.domain,
            "judge_model": getattr(cfg, "judge_model", None),
        }),
        source_locale=cfg.source_locale,
    )
    manifest.bump("work", total)
    rv.undo = UndoLog(cfg, manifest.run_id, "review", review_model)
    prefix = "DRY RUN - " if dry_run else ""
    report(progress_line(0, total, f"{prefix}Reviewing {total} key(s) for {locale}"))
    if total == 0:
        report("(100%) Reviewed 0: 0 approved, 0 corrected, 0 rejected.")
        return _finish(cfg, manifest, result, 0)

    batches = _pack_review_batches(pending, max(1, batch_size))
    if dry_run:
        _dry_run_batches(rv, batches, total)
    else:
        provider.ensure_ready(review_model, report=report)
        total = _review_batches(rv, batches, total)
    report(
        f"(100%) Reviewed {result.checked}: {result.approved} approved, "
        f"{result.corrected} corrected, {len(result.rejected)} rejected."
        + (f" {result.unanswered} not answered." if result.unanswered else "")
        + (f" {result.changed} changed meanwhile, left as they are." if result.changed else "")
    )
    return _finish(cfg, manifest, result, total)


def _write_verdicts(
    cfg: ProjectConfig, catalog: Catalog, stores: ProvenanceStores, glossary_of: Callable[[object], dict], locale: str,
    review_model: str,
    answers: list[tuple[tuple[str, str, str, str], dict]], result: ReviewResult, report: Reporter,
    *, undo: UndoLog | None = None,
) -> bool:
    """Record one batch of verdicts. The caller holds the lock and checked the texts. True when history was written."""
    state = stores.state
    standard = get_standard(getattr(cfg, "catalog_standard", None))
    pending: dict[tuple[str, str], dict[str, str]] = {}
    baselines: dict[tuple[str, str], dict[str, str | None]] = {}
    pending_history: list[tuple[str, HistoryEvent]] = []
    for (ns, key, en, tr), verdict in answers:
        kind = verdict.get("verdict")
        if kind == "ok":
            _set_status(state, locale, ns, key, STATUS_REVIEWED)
            result.approved += 1
        elif kind == "fixed":
            fixed = str(verdict.get("text", "")).strip()
            glossary = glossary_of(WorkItem(namespace=ns, locale=locale, key=key, source=en))
            text, reason = (
                validate_candidate(en, fixed, locale, glossary, standard=standard) if fixed
                else (None, "empty correction"))
            if text is None:
                report(f"    REJECT correction for {ns}.{key}: {reason}")
                # The reviewer judged the text wrong but could not repair it
                # validly: surface it for a larger model, not as untouched.
                _set_status(state, locale, ns, key, STATUS_REJECTED, rejected_by=review_model, text=tr)
                result.rejected.append(f"{locale}/{ns}.{key}")
                continue
            quality = score_translation(en, text, locale, glossary, standard=standard)
            record_candidate(
                state=state, scores=stores.scores, history=stores.history,
                locale=locale, namespace=ns, key=key, source=en, previous=tr, text=text,
                model=review_model, quality_score=quality.score, quality_signals=quality.signals,
                trigger="review", dimensions=quality.dimensions, status=STATUS_REVIEWED,
                provider=cfg.provider_kind_for(locale), pending_history=pending_history,
            )
            pending.setdefault((ns, locale), {})[key] = text
            baselines.setdefault((ns, locale), {})[key] = tr
        elif kind == "reject":
            _set_status(state, locale, ns, key, STATUS_REJECTED, rejected_by=review_model, text=tr)
            result.rejected.append(f"{locale}/{ns}.{key}")
    if not pending:
        state.save(locale)
        return False
    outcome = flush_pending(
        cfg, catalog, state, stores.scores, pending, stores.history, pending_history,
        baselines=baselines, compact_history=False, use_journal=False, undo=undo,
    )
    result.corrected += len(outcome.flushed)
    result.changed += len(outcome.skipped_external)
    for message in outcome.refused:
        report(f"    {message}")
    return bool(outcome.flushed)


def _pack_review_batches(
    pending: list[tuple[str, str, str, str]],
    batch_size: int,
    *,
    max_chars: int = REVIEW_BATCH_CHARS,
) -> list[list[tuple[str, str, str, str]]]:
    """Partition review work by count and EN+TR character budget."""
    batches: list[list[tuple[str, str, str, str]]] = []
    current: list[tuple[str, str, str, str]] = []
    chars = 0
    for item in pending:
        item_chars = len(item[2]) + len(item[3])
        would_overflow = current and (
            len(current) >= batch_size or chars + item_chars > max_chars
        )
        if would_overflow:
            batches.append(current)
            current = []
            chars = 0
        current.append(item)
        chars += item_chars
    if current:
        batches.append(current)
    return batches


def _abort_provider(provider: Provider, model: str) -> None:
    """Best-effort cancel/unload after a failed request (frees a stuck runner)."""
    stop = getattr(provider, "stop", None)
    if callable(stop):
        try:
            stop(model)
        except Exception:  # noqa: BLE001
            return


def _looks_like_capacity_error(exc: ProviderError) -> bool:
    """Timeouts and context overflows — worth retrying with a smaller batch."""
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "timed out",
            "timeout",
            "context length",
            "too long",
            "too large",
            "maximum context",
            "n_ctx",
        )
    )


def _open_for_review(entry: dict | None) -> bool:
    """Reviewable status, and no person locked or verified the string."""
    return (entry or {}).get("status") in REVIEWABLE and not is_locked(entry) and not is_verified(entry)


def _set_status(
    state: StateStore, locale: str, ns: str, key: str, status: str,
    *, rejected_by: str | None = None, text: str | None = None,
) -> None:
    entry = state.entry(locale, ns, key)
    if entry is not None:
        entry["status"] = status
        if status == STATUS_REJECTED and rejected_by and text is not None:
            entry["rejected_by"] = rejected_by
            entry["rejected_sha"] = src_hash(text)
        else:
            entry.pop("rejected_by", None)
            entry.pop("rejected_sha", None)


def _parse(raw: str, expected: int) -> list[dict | None]:
    """Verdicts by item index. Missing, out-of-range or duplicated -> ``None``.

    A duplicated index is ambiguous (two answers for one item), so neither is
    used. Order in the array does not matter.
    """
    parsed = parse_json_array(raw)
    if parsed is None:
        return [None] * expected
    out: list[dict | None] = [None] * expected
    seen: set[int] = set()
    for item in parsed:
        if isinstance(item, dict) and isinstance(item.get("index"), int):
            index = item["index"]
            if 0 <= index < expected:
                if index in seen:
                    out[index] = None
                else:
                    out[index] = item
                seen.add(index)
    return out
