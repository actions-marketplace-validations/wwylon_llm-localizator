"""Per-item translation steps: glossary and memory shortcuts, blocked splits, dual candidates, the item pass
(split from ``translate.py``, which re-exports these names)."""

from __future__ import annotations

import functools
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..catalog import FlagStore
from .checkpoint import accept_allowed
from ..catalog.review_queue import STATUS_BLOCKED, open_review_queue
from ..catalog.state import needs_translation
from ..core.hyphens import apply_soft_hyphens
from ..core.icu import needs_icu_decomposition
from ..core.quality import with_consistency
from ..core.standards import uses_icu
from ..core.validate import check_translation_length
from ..reporting import report_metric, report_progress
from .write_policy import hold_as_draft, hold_reason
from ._shared import WorkItem, _item_context, _item_glossary
from .ensemble import CandidateRecord, needs_secondary_pass, pick_better
from .translate_icu import _translate_icu_whole
from .frame_samples import has_icu_choice
from .translate_items import (
    _candidate,
    _retry_rejected,
    _shorten,
    _soft_retry,
    _translate_payload,
    reject_duplicate_batch_outputs,
)


from .recording import record_candidate
from .scoring import (
    PendingScoreItem,
    improve_score_cut,
    score_candidate,
)

# Public names live in pipeline.translate; this module holds its helpers.
__all__ = [
    "WorkItem",
    "reject_duplicate_batch_outputs",
]

Reporter = Callable[[str], None]

#: Flag reason for a key whose ICU message failed whole, by fragments and on the secondary.

if TYPE_CHECKING:
    from .translate import _Run


ICU_FAILED = "icu_failed"


def _append_flag(
    store: FlagStore,
    locale: str,
    namespace: str,
    key: str,
    reason: str,
    *,
    opened: set[tuple[str, str, str]] | None = None,
) -> None:
    store.append({
        "locale": locale, "namespace": namespace, "key": key, "reason": reason,
    })
    if opened is not None:
        opened.add((locale, namespace, key))


@dataclass
class _Loc:
    """Per-locale (and per-batch glossary) context."""
    locale: Any = None
    model: Any = None
    loc_provider: Any = None
    language: Any = None
    register: Any = None
    glossary_block: Any = None
    score_llm: Any = None
    cloud_kind: Any = None
    # Model last warmed by a secondary pass; None means the primary is warm.
    warm: Any = None

def _try_glossary_answer(st: _Run, lc: _Loc, item) -> bool:
    """A label that is one glossary term gets the approved word, no model (ADR-128)."""
    from ..core.validate import glossary_answer

    item_glossary = _item_glossary(st.cfg, st.notes, item)
    trigger = "glossary"
    answer = None
    # A person-approved translation in the key's context entry wins (ADR-137):
    # {"card.name": {"note": "...", "approved": {"pl": "{rank} {suit}"}}}. It still
    # passes the candidate gate, so a stale entry (source changed) is not written.
    entry = st.notes.entry(item.namespace, item.key)
    approved = entry.get("approved") if isinstance(entry, dict) else None
    if isinstance(approved, dict) and isinstance(approved.get(lc.locale), str):
        from .candidates import validate_candidate

        answer, _why = validate_candidate(item.source, approved[lc.locale], lc.locale, item_glossary)
        trigger = "context"
    if not answer:
        answer = glossary_answer(item.source, item_glossary, lc.locale)
        trigger = "glossary"
    if not answer:
        return False
    locale = lc.locale
    # Same re-check as the TM path: a person may have verified or edited the key since it was selected.
    if not accept_allowed(
        item.source, st.state.entry(locale, item.namespace, item.key),
        force=st.force, allow_current=st.only_keys is not None,
        context=st.notes.stale_args(item.namespace, item.key),
    ):
        st.done += 1
        return True
    prev = st.catalog.load(locale, item.namespace).get(item.key)
    st.done += 1
    if prev == answer and not st.force and not needs_translation(
        item.source, st.state.entry(locale, item.namespace, item.key), False,
        **st.notes.stale_args(item.namespace, item.key),
    ):
        return True  # right and up to date; a stale key is recorded below, or it would stay stale for ever
    record_candidate(
        state=st.state, scores=st.scores, history=st.history,
        locale=locale, namespace=item.namespace, key=item.key,
        source=item.source, previous=prev, text=answer, model=trigger,
        quality_score=1.0, quality_signals=[f"{trigger} approved translation"],
        trigger=trigger, provider=trigger, scorer="heuristic",
        pending_history=st.pending_history,
        **st.notes.stale_args(item.namespace, item.key),
    )
    st.queue_write(item, answer)
    st.result.touched.add((item.namespace, locale))
    st.result.written += 1
    st.report(f"    {trigger.upper()}: {item.namespace}.{item.key}/{locale} -> {answer}")
    return True


def _try_tm_hit(st: _Run, lc: _Loc, item) -> bool:
    """Serve ``item`` from an exact TM hit; True when it was consumed (written or skipped)."""
    cfg = st.cfg
    catalog = st.catalog
    state = st.state
    history = st.history
    scores = st.scores
    tm = st.tm
    notes = st.notes
    result = st.result
    report = st.report
    force = st.force
    only_keys = st.only_keys
    work = st.work
    pending_history = st.pending_history
    native_notes = st.native_notes
    locale = lc.locale
    model = lc.model
    context = _item_context(notes, native_notes.get(item.namespace), item)
    if not force:
        hit = tm.exact(locale, item.source, context=context)
        if hit and (hit.text or "").strip():
            item_glossary = _item_glossary(cfg, notes, item)
            accepted, reason = _candidate(cfg, 
                item.source, hit.text, locale, item_glossary,
                check_html=True if notes.html(item.namespace, item.key) else None,
            )
            if accepted is not None:
                entry_now = state.entry(locale, item.namespace, item.key)
                if not accept_allowed(
                    item.source, entry_now,
                    force=force, allow_current=only_keys is not None,
                    context=notes.stale_args(item.namespace, item.key),
                ):
                    st.done += 1
                    return True
                st.done += 1
                report_progress(
                    st.done, len(work),
                    f"{item.namespace}.{item.key} -> {item.locale} (tm)",
                )
                report_metric(done=st.done, total=len(work))
                st.consecutive_fail = 0
                prev = catalog.load(locale, item.namespace).get(item.key)
                record_candidate(
                    state=state, scores=scores, history=history,
                    locale=locale, namespace=item.namespace, key=item.key,
                    source=item.source, previous=prev, text=accepted,
                    model=hit.model or model,
                    quality_score=(
                        hit.quality_score
                        if hit.quality_score is not None
                        else 0.0
                    ),
                    quality_signals=(
                        ["tm exact hit"]
                        if hit.quality_score is not None
                        else ["tm exact hit", "tm unscored"]
                    ),
                    trigger="tm-hit",
                    provider=hit.provider or "import",
                    scorer="tm" if hit.quality_score is not None else "heuristic",
                    pending_history=pending_history,
                    **notes.stale_args(item.namespace, item.key),
                )
                st.queue_write(item, accepted)
                result.touched.add((item.namespace, locale))
                result.written += 1
                st.tm_hits += 1
                report(
                    f"    TM HIT: {item.namespace}.{item.key}/{locale}"
                )
                return True
    return False



def _split_blocked(st: _Run, lc: _Loc, llm_items, payloads):
    """Report and ticket needs_context items; return the items still to translate."""
    cfg = st.cfg
    result = st.result
    report = st.report
    work = st.work
    flag_store = st.flag_store
    flags_opened = st.flags_opened
    locale = lc.locale
    review_q = open_review_queue(cfg)
    active_items: list[WorkItem] = []
    active_payloads: list = []
    blocked_tickets: list[dict] = []
    for item, payload in zip(llm_items, payloads):
        if payload.block_translate:
            reasons = ",".join(payload.incomplete or ["needs_context"])
            report(
                f"    BLOCK needs_context: {item.namespace}.{item.key}/{locale} "
                f"-- {reasons}"
            )
            blocked_tickets.append({
                "locale": locale,
                "namespace": item.namespace,
                "key": item.key,
                "reason": f"needs_context:{reasons}",
                "source": item.source,
                "status": STATUS_BLOCKED,
            })
            _append_flag(
                flag_store, locale, item.namespace, item.key,
                f"needs_context:{reasons}",
                opened=flags_opened,
            )
            st.done += 1
            report_progress(
                st.done, len(work),
                f"{item.namespace}.{item.key} -> {item.locale} (needs_context)",
            )
            result.blocked.append(f"{locale}/{item.namespace}.{item.key}")
            continue
        active_items.append(item)
        active_payloads.append(payload)
    review_q.enqueue_many(blocked_tickets)
    llm_items = active_items
    payloads = active_payloads
    return llm_items, payloads



def _dual_candidate(st: _Run, lc: _Loc, idx: int, item, translated, quality,
                    item_glossary, max_chars, payloads, written_by: str):
    """Optionally generate a secondary-model candidate; return the winner.

    ``written_by`` is the model that wrote ``translated``: the secondary one after a rescue, which is not asked again.

    Returns ``(translated, quality, used_model, candidates_payload)``."""
    cfg = st.cfg
    notes = st.notes
    report = st.report
    locale = lc.locale
    model = lc.model
    loc_provider = lc.loc_provider
    language = lc.language
    register = lc.register
    glossary_block = lc.glossary_block
    score_llm = lc.score_llm
    cloud_kind = lc.cloud_kind
    used_model = written_by
    candidates_payload: list[dict] | None = None
    role = cfg.role_for(locale)
    if not cloud_kind and needs_secondary_pass(
        cfg, locale,
        source=item.source, translated=translated,
        quality=quality, role=role,
    ) and role.secondary != written_by:
        secondary_model = role.secondary
        assert secondary_model  # guarded by needs_secondary_pass
        report(
            f"    dual-candidate secondary={secondary_model} "
            f"for {item.namespace}.{item.key}/{locale}"
        )
        if lc.warm != secondary_model:
            # Warm once and stay: swapping back per item reloads both models
            # for every key. The primary is re-warmed at the next batch.
            # Unload the resident primary first — on 6 GiB GPUs, loading the
            # secondary while aya is still pinned often kills Ollama.
            from ..providers.residency import ResidencyTracker, switch

            tracker = ResidencyTracker(lc.warm or model)
            switch(
                loc_provider, to=secondary_model, tracker=tracker, report=report,
            )
            lc.warm = secondary_model if secondary_model != model else None
        payload = payloads[idx]
        sec = _translate_payload(
            loc_provider, payload, language, locale, secondary_model,
            cfg, glossary_block, register, report,
            glossary=item_glossary, n_samples=1,
            threshold=improve_score_cut(cfg, scorer=quality.scorer, locale=locale),
            llm_score=score_llm,
        )
        secondary_rec: CandidateRecord | None = None
        if sec:
            sec, _reason = _candidate(cfg, 
                item.source, sec, locale, item_glossary,
                placeholder_mask=payload.placeholder_mask,
                frame_samples=payload.frame_samples,
                check_html=True if payload.html else None,
            )
            if sec is not None:
                if max_chars and len(sec) > max_chars:
                    sec = _shorten(
                        loc_provider, item, sec, language, max_chars,
                        secondary_model, cfg, glossary_block, notes,
                        register, report,
                        glossary=item_glossary,
                        check_html=True if payload.html else None,
                    )
                sec = apply_soft_hyphens(sec, locale)
                sec_quality = score_candidate(
                    loc_provider,
                    source=item.source, translated=sec, locale=locale,
                    language=language, glossary=item_glossary, cfg=cfg,
                    max_chars=max_chars,
                    message_key=payload.message_key,
                    context=payload.context,
                    llm_score=score_llm,
                )
                secondary_rec = CandidateRecord(
                    text=sec,
                    model=secondary_model,
                    score=sec_quality.score,
                    provider=cfg.provider_kind_for(locale),
                    signals=list(sec_quality.signals),
                )
        primary_rec = CandidateRecord(
            text=translated,
            model=written_by,
            score=quality.score,
            provider=cfg.provider_kind_for(locale),
            signals=list(quality.signals),
        )
        winner, cand_payload = pick_better(primary_rec, secondary_rec)
        candidates_payload = (
            cand_payload if secondary_rec is not None else None
        )
        if winner.model != used_model or winner.text != translated:
            translated = winner.text
            used_model = winner.model
            if secondary_rec is not None and winner.model == secondary_model:
                quality = sec_quality
    return translated, quality, used_model, candidates_payload


@dataclass
class _Job:
    """One text on its way through get, check, choose and save."""
    item: Any
    payload: Any
    glossary: Any
    max_chars: int | None
    secondary: str | None  # the model to ask when the first one fails; None: there is no other
    written_by: str  # the model whose text this is, for the state, the history and the memory

    @property
    def name(self) -> str:
        return f"{self.item.namespace}.{self.item.key}"

    @property
    def slot(self) -> str:
        return f"{self.item.locale}/{self.name}"


def _checked(st: _Run, lc: _Loc, job: _Job, text: str) -> tuple[str | None, str | None]:
    """The accept gate: ``(clean text, None)`` or ``(None, reason)``."""
    return _candidate(
        st.cfg, job.item.source, text, lc.locale, job.glossary,
        placeholder_mask=job.payload.placeholder_mask,
        frame_samples=job.payload.frame_samples,
        check_html=True if job.payload.html else None,
    )


def _scored(st: _Run, lc: _Loc, job: _Job, text: str):
    return score_candidate(
        lc.loc_provider,
        source=job.item.source, translated=text, locale=lc.locale,
        language=lc.language, glossary=job.glossary, cfg=st.cfg,
        max_chars=job.max_chars, message_key=job.payload.message_key,
        context=job.payload.context, llm_score=lc.score_llm,
    )


def _ask_again(st: _Run, lc: _Loc, job: _Job, why: str, model: str) -> tuple[str | None, str | None]:
    return _retry_rejected(
        lc.loc_provider, job.payload, why, lc.language, lc.locale, model, st.cfg,
        lc.glossary_block, lc.register, st.report, glossary=job.glossary,
    )


def _escalate(st: _Run, lc: _Loc, job: _Job, why: str) -> tuple[str | None, str | None]:
    """Whole-message retry with the locale's secondary model (ADR-21)."""
    if not job.secondary:
        return None, why
    st.report(f"    ESCALATE: {job.name}/{lc.locale} -> {job.secondary} -- {why}")
    if uses_icu(getattr(st.cfg, "catalog_standard", None)) and has_icu_choice(job.item.source):
        # Plural/select: the secondary gets the ICU whole-message prompt (ADR-124).
        out, why2, _dead = _translate_icu_whole(
            lc.loc_provider, job.payload, lc.language, lc.locale, job.secondary, st.cfg,
            lc.glossary_block, lc.register, st.report, glossary=job.glossary, rejection=why,
        )
    else:
        out, why2 = _ask_again(st, lc, job, why, job.secondary)
    if out is not None:
        st.result.escalated.append(job.slot)
        job.written_by = job.secondary
    return out, why2


def _get_missing(st: _Run, lc: _Loc, job: _Job) -> str | None:
    """The model gave no text: ask again, then the secondary model. None: skipped, and noted as such.

    A skip does not count toward the consecutive-reject breaker.
    """
    if job.payload.icu_failure is not None:
        # The ICU route already tried the whole message and then fragments on the primary model (ADR-124); only the
        # secondary model is left. A final failure is flagged icu_failed, not counted as a provider error.
        text, reason = _escalate(st, lc, job, job.payload.icu_failure)
        if text is None:
            st.report(f"    SKIP (icu_failed): {job.name}/{lc.locale} -- {reason}")
            st.result.icu_failed.append(job.slot)
            _append_flag(
                st.flag_store, lc.locale, job.item.namespace, job.item.key, ICU_FAILED, opened=st.flags_opened)
        return text
    why = "the previous attempt returned nothing; translate the whole message"
    text, reason = _ask_again(st, lc, job, why, lc.model)
    if text is None:
        text, reason = _escalate(st, lc, job, reason or why)
    if text is None:
        st.report(f"    SKIP (provider): {job.name}/{lc.locale} -- {reason}")
        st.result.skipped.append(job.slot)
    return text


def _check_answer(st: _Run, lc: _Loc, job: _Job, answer: str) -> tuple[str | None, str | None]:
    """Gate the model's answer; a refused one is asked again with the reason, last on the secondary model."""
    text, reason = _checked(st, lc, job, answer)
    if (text is None and reason and uses_icu(getattr(st.cfg, "catalog_standard", None))
            and needs_icu_decomposition(job.item.source)):
        # A long ICU message rejected by the per-key gate (e.g. a forbidden term the
        # batch glossary lacked): a whole-text retry drops arguments, so go back
        # through the ICU strategies with this key's glossary (ADR-132).
        from .translate_items import _translate_icu_message

        st.report(f"    RETRY (ICU): {job.name}/{lc.locale} -- {reason}")
        retried = _translate_icu_message(
            lc.loc_provider, job.payload, lc.language, lc.locale, lc.model, st.cfg, lc.glossary_block,
            lc.register, st.report, glossary=job.glossary,
        )
        if retried is not None:
            # The same gate as the first answer: the retry used to be saved unchecked (code health A5).
            text, reason = _checked(st, lc, job, retried)
    if text is None and reason:
        st.report(f"    RETRY: {job.name}/{lc.locale} -- {reason}")
        text, reason = _ask_again(st, lc, job, reason, lc.model)
    if text is None and reason:
        text, reason = _escalate(st, lc, job, reason)
    return text, reason


def _note_reject(st: _Run, lc: _Loc, job: _Job, reason: str | None) -> bool:
    """Count a rejected text; True when too many in a row stop the run."""
    st.report(f"    REJECT: {job.name}/{lc.locale} -- {reason}")
    st.result.rejected.append(job.slot)
    st.consecutive_fail += 1
    if not st.max_consec or st.consecutive_fail < st.max_consec:
        return False
    st.report(
        f"abort: {st.consecutive_fail} consecutive rejects/skips — "
        "check model/prompt (missing pin, wrong model, or few-shot bleed)"
    )
    st.result.aborted = True
    st.abort_run = True
    return True


def _fit_length(st: _Run, lc: _Loc, job: _Job, text: str) -> tuple[str, list[dict]]:
    """Shorten a text over its limit; ``(text, history rows)`` where a row keeps the long form."""
    item, notes = job.item, st.notes
    warn = check_translation_length(item.source, text, lc.locale, job.max_chars)
    if warn:
        st.report(f"    WARN: {job.name}/{lc.locale} -- {warn}")
    long_text = text
    if job.max_chars and len(text) > job.max_chars:
        text = _shorten(
            lc.loc_provider, item, text, lc.language, job.max_chars, lc.model,
            st.cfg, lc.glossary_block, notes, lc.register, st.report,
            glossary=job.glossary, check_html=True if job.payload.html else None,
        )
    text = apply_soft_hyphens(text, lc.locale)
    full_key = notes.full_key(item.namespace, item.key)
    if (full_key and job.max_chars and long_text != text
            and lc.locale in getattr(st.cfg, "length_sensitive", ["de"])):
        # Keep the unshortened string in history metadata only —
        # never write a sibling fullKey via this short-key path.
        return text, [{"role": "unshortened", "fullKey": full_key, "text": long_text}]
    return text, []


def _choose(st: _Run, lc: _Loc, idx: int, job: _Job, text: str, llm_items, payloads):
    """Score the text; a weak one competes with a second try and with the secondary model.

    Returns ``(text, quality, used_model, candidates)``.
    """
    quality = _scored(st, lc, job, text)
    cut = improve_score_cut(st.cfg, scorer=quality.scorer, locale=lc.locale)
    if len(llm_items) > 1 and quality.score < cut:
        alt = _translate_payload(
            lc.loc_provider, job.payload, lc.language, lc.locale, lc.model, st.cfg,
            lc.glossary_block, lc.register, st.report,
            glossary=job.glossary, n_samples=st.n_samples, threshold=cut, llm_score=lc.score_llm,
        )
        alt = _checked(st, lc, job, alt)[0] if alt else None
        if alt is not None:
            alt_quality = _scored(st, lc, job, alt)
            if alt_quality.score > quality.score:
                text, quality, job.written_by = alt, alt_quality, lc.model
    return _dual_candidate(
        st, lc, idx, job.item, text, quality, job.glossary, job.max_chars, payloads, job.written_by,
    )


def _held_back(st: _Run, lc: _Loc, job: _Job, text: str, quality, used_model: str, prev) -> bool:
    """Flag a low score; True when the text only becomes a draft because it must not replace the current one."""
    item = job.item
    if quality.score < improve_score_cut(st.cfg, scorer=quality.scorer, locale=lc.locale):
        reason = quality.signals[0] if quality.signals else "low quality score"
        _append_flag(st.flag_store, lc.locale, item.namespace, item.key, reason, opened=st.flags_opened)
        st.result.flagged_low_score.append(job.slot)
        st.report(f"    LOW SCORE {quality.score:.2f}: {reason}")
    held = hold_reason(
        st.cfg, source=item.source, previous=prev,
        entry=st.state.entry(lc.locale, item.namespace, item.key),
        old_score=st.scores.get(lc.locale, item.namespace, item.key),
        text=text, quality=quality,
    )
    if not held:
        return False
    hold_as_draft(
        st.cfg, locale=lc.locale, namespace=item.namespace, key=item.key,
        source=item.source, text=text, score=quality.score, model=used_model, reason=held,
    )
    st.result.held.append(job.slot)
    st.report(f"    HOLD {job.name}/{lc.locale}: {held} (kept as draft)")
    return True


def _still_wanted(st: _Run, lc: _Loc, job: _Job) -> bool:
    """False when the text was verified or became current while the model was working."""
    item = job.item
    if accept_allowed(
        item.source, st.state.entry(lc.locale, item.namespace, item.key),
        force=st.force, allow_current=st.only_keys is not None,
        context=st.notes.stale_args(item.namespace, item.key),
    ):
        return True
    st.report(f"    SKIP {job.name}/{lc.locale}: no longer needs write (verified or already current)")
    return False


def _edited_outside(st: _Run, lc: _Loc, job: _Job) -> bool:
    """True when somebody changed the text in the file since this run picked it."""
    item = job.item
    fresh = st.catalog.load(lc.locale, item.namespace).get(item.key)
    if (not item.current or not isinstance(fresh, str) or fresh == item.current
            or item.key in st.pending.get((item.namespace, lc.locale), {})):
        return False
    st.report(f"    SKIP {job.name}/{lc.locale}: target was edited outside the run; run adopt to keep it")
    st.result.external_edit.append(job.slot)
    return True


def _record(st: _Run, lc: _Loc, job: _Job, text: str, prev, **details) -> dict:
    """Record the text and stage its write."""
    item = job.item
    entry = record_candidate(
        state=st.state, scores=st.scores, history=st.history,
        locale=lc.locale, namespace=item.namespace, key=item.key,
        source=item.source, previous=prev, text=text,
        provider=st.cfg.provider_kind_for(lc.locale), pending_history=st.pending_history,
        **details, **st.notes.stale_args(item.namespace, item.key),
    )
    st.queue_write(item, text)
    st.result.touched.add((item.namespace, lc.locale))
    st.result.written += 1
    return entry


def _save(st: _Run, lc: _Loc, job: _Job, text: str, quality, used_model: str, candidates, prev) -> None:
    item, context = job.item, job.payload.context
    quality = with_consistency(quality, job.payload.sample_consistency)
    entry = _record(
        st, lc, job, text, prev,
        model=used_model, quality_score=quality.score, quality_signals=quality.signals, trigger=st.trigger,
        dimensions=quality.dimensions, scorer=quality.scorer, issues=quality.issues, candidates=candidates,
    )
    st.pending_tm.append(((lc.locale, item.namespace, item.key), functools.partial(
        st.tm.record,
        locale=lc.locale, source=item.source, text=text, model=used_model, context=context,
        provider=st.cfg.provider_kind_for(lc.locale), quality_score=quality.score,
        verified=bool(entry.get("verified_at")),
    )))
    if st.defer_scoring:
        st.phase_a_written.append(PendingScoreItem(
            locale=lc.locale, namespace=item.namespace, key=item.key, source=item.source, translated=text,
            max_chars=job.max_chars, message_key=job.payload.message_key, context=context,
        ))


def _process_translation(st: _Run, lc: _Loc, idx: int, item, translated, llm_items, payloads) -> bool:
    """Take one generated translation through get, check, choose and save; True means abort the run."""
    st.done += 1
    report_progress(st.done, len(st.work), f"{item.namespace}.{item.key} -> {item.locale}")
    report_metric(done=st.done, total=len(st.work))

    secondary = None if lc.cloud_kind else st.cfg.secondary_model_for(lc.locale)
    job = _Job(
        item=item, payload=payloads[idx], glossary=_item_glossary(st.cfg, st.notes, item),
        max_chars=st.notes.max_chars(item.namespace, item.key),
        secondary=secondary if secondary != lc.model else None, written_by=lc.model,
    )

    reason = None
    if translated is None:
        text = _get_missing(st, lc, job)
        if text is None:
            return False
    else:
        text, reason = _check_answer(st, lc, job, translated)
    if text is not None and getattr(st.cfg, "translate_soft_retry", True):
        first = text
        text = _soft_retry(
            lc.loc_provider, job.payload, item, text, job.glossary, lc.language, lc.locale,
            lc.model, st.cfg, lc.glossary_block, lc.register, st.report,
        )
        if text != first:
            job.written_by = lc.model
    if text is None:
        return _note_reject(st, lc, job, reason)
    st.consecutive_fail = 0

    text, long_form = _fit_length(st, lc, job, text)
    prev = st.catalog.load(lc.locale, item.namespace).get(item.key)
    if st.pre_translate:
        if _still_wanted(st, lc, job):
            _record(
                st, lc, job, text, prev, model=job.written_by, quality_score=0.0, quality_signals=[],
                trigger="pre-translate", status="machine", record_score=False,
            )
        return False

    text, quality, used_model, candidates = _choose(st, lc, idx, job, text, llm_items, payloads)
    if not st.defer_scoring and _held_back(st, lc, job, text, quality, used_model, prev):
        return False
    if _still_wanted(st, lc, job) and not _edited_outside(st, lc, job):
        if long_form:
            candidates = list(candidates or []) + long_form
        _save(st, lc, job, text, quality, used_model, candidates, prev)
    return False
