"""LLM backends behind a single interface."""

from __future__ import annotations

import threading
import logging

from ..core.provider_kinds import CLOUD_KINDS
from .anthropic import AnthropicProvider
from .base import CompletionRequest, Provider, ProviderError
from .chaos import ChaosProvider
from .ctranslate2 import CTranslate2Provider
from .deepl import DeepLProvider
from .null import NullProvider
from .ollama import OllamaProvider
from .openai_compat import DEEPSEEK_URL, OPENAI_URL, OpenAICompatibleProvider, chat_completions_url

from ..catalog.budget import BudgetStore
from ..catalog.cloud_cost import is_paid_cloud
from ..catalog.pricing import CLOUD_DEFAULT_MODEL, actual_usd

__all__ = [
    "AnthropicProvider",
    "ChaosProvider",
    "CompletionRequest",
    "CTranslate2Provider",
    "DeepLProvider",
    "NullProvider",
    "OllamaProvider",
    "OpenAICompatibleProvider",
    "Provider",
    "ProviderError",
    "build_provider",
    "provider_for_locale",
    "score_provider_for",
    "project_provider",
    "record_provider_spend",
    "metered_complete",
    "metered_complete_many",
    "waiting_answers",
    "finish_batches",
    "settle_waiting_batches",
    "complete_for",
]

_log = logging.getLogger(__name__)
_OLLAMA_DEFAULTS = frozenset({
    "http://localhost:11434",
    "http://127.0.0.1:11434",
})


def _compat_url(configured: str, default: str) -> str:
    """Use a custom OpenAI-compat base URL when it is not the Ollama default."""
    url = (configured or "").strip().rstrip("/")
    if not url or url in _OLLAMA_DEFAULTS:
        return default
    return url


def build_provider(cfg, *, kind: str | None = None, register: str = "informal") -> Provider:
    """Instantiate the provider named by ``kind`` (default: ``cfg.kind``).

    ``cfg`` is a :class:`~llm_localizator.projects.config.ProviderConfig`-like
    object. Cloud providers read API keys from the environment only.
    """
    resolved = kind or getattr(cfg, "kind", "ollama") or "ollama"
    if resolved == "null":
        return NullProvider()
    if resolved == "ollama":
        return OllamaProvider(
            url=getattr(cfg, "url", "http://localhost:11434"),
            options=dict(getattr(cfg, "options", None) or {}),
            keep_alive=getattr(cfg, "keep_alive", "30m"),
        )
    if resolved == "ctranslate2":
        opts = dict(getattr(cfg, "options", None) or {})
        return CTranslate2Provider(
            model_path=getattr(cfg, "model_path", "") or "",
            device=str(opts.get("device", "auto")),
            compute_type=str(opts.get("compute_type", "default")),
            spm_model=opts.get("spm_model"),
            beam_size=int(opts.get("beam_size", 4)),
        )
    key_env = (getattr(cfg, "api_key_env", "") or "").strip() or None
    if resolved == "anthropic":
        return AnthropicProvider(default_model=CLOUD_DEFAULT_MODEL["anthropic"], api_key_env=key_env)
    if resolved == "deepl":
        formality = "prefer_more" if register == "formal" else "prefer_less"
        source = getattr(cfg, "source_locale", None) or "en"
        return DeepLProvider(formality=formality, source_locale=str(source), api_key_env=key_env)
    if resolved == "openai":
        url = _compat_url(getattr(cfg, "url", ""), OPENAI_URL)
        return OpenAICompatibleProvider(
            kind="openai",
            env_var="OPENAI_API_KEY",
            url=url,
            default_model=CLOUD_DEFAULT_MODEL["openai"],
            reasoning=True,
            api_key_env=key_env,
        )
    if resolved == "deepseek":
        url = _compat_url(getattr(cfg, "url", ""), DEEPSEEK_URL)
        return OpenAICompatibleProvider(
            kind="deepseek",
            env_var="DEEPSEEK_API_KEY",
            url=url,
            default_model=CLOUD_DEFAULT_MODEL["deepseek"],
            disable_thinking=True,
            api_key_env=key_env,
        )
    if resolved == "openai_compat":
        # Any service that speaks the OpenAI Chat Completions API (Gemini's compatibility endpoint,
        # Mistral, Groq, OpenRouter, a self-hosted gateway...). The endpoint is required; the model comes
        # from [locales.models] and its price from [budget.rates].
        base = (getattr(cfg, "url", "") or "").strip()
        if not base or base.rstrip("/") in _OLLAMA_DEFAULTS:
            raise ValueError(
                "provider kind 'openai_compat' needs url = \"https://host/v1\" (the OpenAI-compatible endpoint)"
            )
        return OpenAICompatibleProvider(
            kind="openai_compat",
            env_var="OPENAI_COMPAT_API_KEY",
            url=chat_completions_url(base),
            default_model="",
            disable_thinking=True,
            api_key_env=key_env,
        )
    known = "anthropic, ctranslate2, deepseek, deepl, null, ollama, openai, openai_compat"
    raise ValueError(f"unknown provider {resolved!r} (known: {known})")


def provider_for_locale(project, locale: str, *, report=None) -> Provider:
    """Resolve the provider for one locale, honouring budget gate for cloud.

    When ``[budget] monthly_usd = 0`` (dogfood default), cloud kinds fall back
    to the project ``[provider]`` so strings stay local unless the operator
    explicitly opens a budget. Named provider URLs come from ADR-47 entries.
    """
    entry_cfg = (
        project.provider_config_for(locale)
        if hasattr(project, "provider_config_for")
        else project.provider
    )
    kind = getattr(entry_cfg, "kind", None) or project.provider_kind_for(locale)
    return _gated_build(project, entry_cfg, kind, label=locale, report=report)


def score_provider_for(project, *, report=None) -> Provider | None:
    """Provider for BT scoring, the judge and improve scoring, from ``[quality] score_provider``.

    ``None`` when unset: callers keep the translator's provider. The value is a named provider id
    (ADR-47) or a bare kind. Cloud kinds pass the same allow_cloud / budget gate as translation.
    """
    ref = (getattr(project, "score_provider", None) or "").strip()
    if not ref:
        return None
    registry = getattr(project, "providers", None) or {}
    if ref in registry:
        entry_cfg = registry[ref].as_provider_config()
        kind = entry_cfg.kind or "ollama"
    else:
        entry_cfg, kind = project.provider_config_for_kind(ref), ref
    return _gated_build(project, entry_cfg, kind, label="scoring", report=report)


def _gated_build(project, entry_cfg, kind: str, *, label: str, report=None) -> Provider:
    """Build ``kind``; a cloud kind falls back to the project provider without allow_cloud or budget."""
    locale = label
    allow_cloud = bool(getattr(project, "allow_cloud", False))
    # Staying "on the project provider" only helps when that one is local (code health B1).
    no_local = is_paid_cloud(project.provider)
    if kind in CLOUD_KINDS and getattr(project, "local_only", False):
        raise ProviderError(f"{kind} is blocked by [privacy] local_only = true")
    fallback_cfg = project.provider
    if kind in CLOUD_KINDS and not allow_cloud:
        if no_local:
            raise ProviderError(f"{kind} requires [privacy] allow_cloud = true")
        if report:
            report(
                f"note: {kind} stays off until [privacy] allow_cloud = true "
                f"— staying on ollama"
            )
        kind = "ollama"
        budget = 0.0
        entry_cfg = fallback_cfg
    else:
        budget = float(getattr(project, "budget_monthly_usd", 0) or 0)
    if kind in CLOUD_KINDS and budget <= 0:
        if no_local:
            raise ProviderError(_NO_BUDGET.format(kind=kind))
        if report:
            report(
                f"note: locale {locale} requests provider {kind!r} but "
                f"budget.monthly_usd=0 — staying on {project.provider.kind!r}"
            )
        kind = project.provider.kind or "ollama"
        entry_cfg = fallback_cfg
    elif kind in CLOUD_KINDS and budget > 0:
        remaining = BudgetStore(project.budget_root()).remaining(budget)
        if remaining <= 0:
            if no_local:
                raise ProviderError(
                    f"{kind}: the monthly cloud budget is used up and [provider] is a cloud too, so there is no "
                    "local model to stay on. Raise [budget] monthly_usd or wait for the next month."
                )
            if report:
                report(
                    f"note: monthly budget exhausted for {locale} — "
                    f"staying on {project.provider.kind!r}"
                )
            kind = project.provider.kind or "ollama"
            entry_cfg = fallback_cfg
        elif report:
            report(
                f"note: using external provider {kind!r} for {locale} "
                f"(budget.monthly_usd={budget}, remaining={remaining:.4f})"
            )
    return build_provider(
        entry_cfg,
        kind=kind,
        register=getattr(project, "register", "informal"),
    )


_NO_BUDGET = "{kind} is a paid cloud and [budget] monthly_usd is 0: set a budget to use it, or a local [provider]"


def project_provider(project) -> Provider:
    """Project default provider. Cloud kinds need ``[privacy] allow_cloud`` and a budget (without one, spend is
    neither checked nor recorded)."""
    kind = (project.provider.kind or "ollama").strip().lower()
    if kind in CLOUD_KINDS and getattr(project, "local_only", False):
        raise ProviderError(f"{kind} is blocked by [privacy] local_only = true")
    if kind in CLOUD_KINDS and not getattr(project, "allow_cloud", False):
        raise ProviderError(
            f"{kind} requires [privacy] allow_cloud = true"
        )
    if is_paid_cloud(project.provider) and float(getattr(project, "budget_monthly_usd", 0) or 0) <= 0:
        raise ProviderError(_NO_BUDGET.format(kind=kind))
    return build_provider(
        project.provider,
        kind=kind,
        register=getattr(project, "register", "informal"),
    )


def record_provider_spend(
    project, provider: Provider, locale: str, *, model: str, possibly_billed: int = 0, usage: dict | None = None,
) -> None:
    """Meter spend after a cloud completion. The one guard for every caller.

    Local providers and projects without ``allow_cloud`` are never metered.
    A model with no known price is counted at the highest published rate and
    reported, so it can only over-count against the cap, never record 0.
    ``usage`` defaults to what the provider reported for its last call.
    """
    budget = float(getattr(project, "budget_monthly_usd", 0) or 0)
    if budget <= 0 or not getattr(project, "allow_cloud", False):
        return
    kind = (getattr(provider, "kind", "") or "").strip().lower()
    if kind not in CLOUD_KINDS:
        return
    if possibly_billed > 0:
        # Attempts sent and then timed out or cut off (retried or not): the provider may have billed them
        # with no usage returned. Logged as unknown, never as an invented amount (code health P0).
        BudgetStore(project.budget_root()).record_unknown(
            locale=locale, model=model, count=possibly_billed,
            note=f"{type(provider).__name__}: sent, no usage returned (timeout or cut off)",
        )
    if usage is None:
        usage = provider.usage()
    if not isinstance(usage, dict) or not usage:
        return
    from ..catalog.pricing import PricingError, fallback_usd

    note = type(provider).__name__
    try:
        amount = actual_usd(
            kind, model, usage,
            overrides=getattr(project, "budget_rates", None) or None,
        )
    except PricingError as exc:
        amount = fallback_usd(kind, usage)
        note += " (fallback rate)"
        _log.warning(
            "no price for %s/%s; counting %.6f USD at the highest known rate (%s)",
            kind, model, amount, exc,
        )
    if amount <= 0:
        return
    def _count(name: str) -> int | None:
        value = usage.get(name)
        return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None

    BudgetStore(project.budget_root()).record(
        amount, locale=locale, model=model, note=note, kind=kind,
        input_tokens=_count("input_tokens"), output_tokens=_count("output_tokens"),
        characters=_count("billed_characters"),
        # Absent means "the API reported none" (the providers drop zero counts).
        cache_read_tokens=next((n for n in map(_count, (
            "cache_read_input_tokens", "prompt_cache_hit_tokens", "cached_tokens")) if n is not None), None),
        cache_write_tokens=_count("cache_creation_input_tokens"),
    )


def complete_for(project, provider: Provider, locale: str, request: CompletionRequest) -> str:
    """``metered_complete`` when the caller has a project, else a bare call (tests, ad-hoc tools)."""
    if project is None:
        return provider.complete(request)
    return metered_complete(project, provider, locale, request)


_SPEND_LOCK = threading.Lock()


def metered_complete(project, provider: Provider, locale: str, request: CompletionRequest) -> str:
    """Call ``provider.complete`` and record cloud spend when applicable.

    Safe to call from several threads when each thread has its own provider object
    (``last_usage`` is per object); the spend ledger write is serialized.
    """
    from .http_retry import take_possibly_billed

    take_possibly_billed()  # start from zero for this call
    try:
        text = provider.complete(request)
    except Exception:
        # A call can fail after the provider billed it (e.g. cut off at the
        # token limit); usage is only set once a response arrived.
        with _SPEND_LOCK:
            record_provider_spend(project, provider, locale, model=request.model,
                                  possibly_billed=take_possibly_billed())
        raise
    with _SPEND_LOCK:
        record_provider_spend(project, provider, locale, model=request.model,
                              possibly_billed=take_possibly_billed())
    return text


def _journal(project, provider: Provider):
    from .batch_journal import FILE_NAME, BatchJournal

    from ..catalog.pricing import batch_estimate_usd

    provider.batch_journal = BatchJournal(project.budget_root() / FILE_NAME)
    provider.batch_journal.price = lambda requests: batch_estimate_usd(
        requests, output_expansion=float(getattr(project, "budget_output_expansion", 2.0) or 2.0),
        thinking_tokens=int(getattr(project, "budget_thinking_tokens", 1024) or 0),
        overrides=getattr(project, "budget_rates", None) or None)
    return provider.batch_journal


def _count_batches(project, provider: Provider, journal) -> None:
    """Put what the runner found out in the ledger, each batch once and under its own model and language."""
    with _SPEND_LOCK:
        for record, usage in list(journal.charges.values()):
            record_provider_spend(project, provider, record["locale"], model=record["model"], usage=usage)
            journal.update(record, counted=True)
        for record in journal.lost:
            record_provider_spend(project, provider, record["locale"], model=record["model"], possibly_billed=1, usage={})
        journal.charges, journal.lost = {}, []


def metered_complete_many(project, provider: Provider, locale: str, requests: list[CompletionRequest]) -> list[str]:
    """``complete_many`` with every paid answer counted, also when it fails or stops half-way.

    Call :func:`waiting_answers` before it, and :func:`finish_batches` once the answers are saved: until then a new
    run can take them again for free.
    """
    if len(requests) < 2 or not provider.batch_api:
        return [metered_complete(project, provider, locale, r) for r in requests]
    journal = provider.batch_journal or _journal(project, provider)
    try:
        return provider.complete_many(requests)
    finally:
        _count_batches(project, provider, journal)


def waiting_answers(
    project, provider: Provider, wanted: set[str], timeout_s: float, *, settle: bool = True,
) -> dict[str, tuple[str, int, int]]:
    """Answers for ``wanted`` item ids that batches of earlier runs hold (``batch.take_waiting``), counted.

    ``settle`` also counts batches nobody needs any more. Raises ``BatchPendingError`` when a needed batch is not ready.
    """
    from .batch import settle_batches, take_waiting

    journal = _journal(project, provider)  # a new one: nothing taken for another language is finished with this one
    if not provider.batch_api or not provider.api_key or not journal.path.exists():
        return {}
    service = provider.batch_service()
    try:
        found = take_waiting(service, journal, wanted, timeout_s)
        if settle:
            settle_batches(service, journal)
        return found
    finally:
        _count_batches(project, provider, journal)


def finish_batches(provider: Provider, *, aborted: bool = False) -> None:
    """The answers of :func:`waiting_answers` and :func:`metered_complete_many` are written to the message files."""
    journal = getattr(provider, "batch_journal", None)
    if journal is not None:
        journal.finish(aborted=aborted)


def settle_waiting_batches(project, provider: Provider) -> list[str]:
    """Count batches an earlier run left behind, for a run that sends none itself. Returns those still running."""
    from .batch import settle_batches

    service = getattr(provider, "batch_service", None)
    if service is None or not getattr(provider, "batch_api", False) or not getattr(provider, "api_key", ""):
        return []
    journal = _journal(project, provider)
    if not journal.path.exists():
        return []
    try:
        return settle_batches(service(), journal)
    finally:
        _count_batches(project, provider, journal)
