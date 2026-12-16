"""``compare``: the same strings through several models, side by side, with a cost estimate (ADR-187).

Nothing is written to the catalogue, state or TM. Each model's output is checked by the same validators a real run
uses (a rejected output is shown as rejected, not hidden), scored with the heuristic scorer, and priced for the whole
locale. Cloud models need ``[privacy] allow_cloud`` and a ``[budget] monthly_usd`` like any cloud run.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from typing import Any

from ..catalog import catalog_for
from ..core.cldr import language_name
from ..projects import ContextNotes, ProjectConfig, glossary_prompt_block
from ..providers import ProviderError
from .types import OpResult

__all__ = ["CompareRequest", "model_kind", "op_compare", "sample_keys"]

DEFAULT_LIMIT = 8
MAX_MODELS = 5


@dataclass
class CompareRequest:
    locale: str = ""
    models: list[str] = field(default_factory=list)
    namespace: str = ""
    keys: list[str] = field(default_factory=list)  # "namespace.key"
    limit: int = DEFAULT_LIMIT
    html_out: str = ""
    dry_run: bool = False


def model_kind(model: str) -> str:
    """Provider kind a model id belongs to: hosted ids by prefix, everything else is a local Ollama tag."""
    name = (model or "").strip().lower()
    if ":" in name:
        return "ollama"
    if name.startswith("claude-"):
        return "anthropic"
    if name.startswith(("gpt-", "o1", "o3", "o4")):
        return "openai"
    if name.startswith("deepseek-"):
        return "deepseek"
    return "ollama"


def sample_keys(cfg: ProjectConfig, catalog, req: CompareRequest) -> list[tuple[str, str, str]]:
    """``(namespace, key, source)`` to compare: the named keys, else an even spread over the namespace(s)."""
    src = cfg.source_locale
    if req.keys:
        out = []
        for ref in req.keys:
            ns, _, key = ref.partition(".")
            value = catalog.load(src, ns).get(key) if key else None
            if isinstance(value, str) and value.strip():
                out.append((ns, key, value))
        return out
    namespaces = [req.namespace] if req.namespace else cfg.namespaces_for(catalog)
    pool = []
    for ns in namespaces:
        for key, value in sorted(catalog.load(src, ns).items()):
            if isinstance(value, str) and value.strip() and not cfg.is_skipped(ns, key, value):
                pool.append((ns, key, value))
    limit = max(1, int(req.limit or DEFAULT_LIMIT))
    if len(pool) <= limit:
        return pool
    step = len(pool) / limit
    return [pool[int(i * step)] for i in range(limit)]


def _provider(cfg: ProjectConfig, kind: str):
    """Provider for ``kind`` behind the same cloud gates as a translation run."""
    from ..providers import _gated_build

    entry = next((p.as_provider_config() for p in (cfg.providers or {}).values()
                  if getattr(p.as_provider_config(), "kind", "") == kind), None)
    if entry is None:
        entry = cfg.provider
    built = _gated_build(cfg, entry, kind, label="compare")
    actual = str(getattr(built, "kind", "") or "").lower()
    if kind != "ollama" and actual and actual != kind:
        raise ProviderError(f"{kind} is not available (needs [privacy] allow_cloud and [budget] monthly_usd)")
    return built


def _cost(cfg: ProjectConfig, locale: str, kind: str, model: str, sources: list[str]) -> float:
    if kind == "ollama":
        return 0.0
    from ..catalog.cloud_cost import preamble_chars
    from ..catalog.pricing import PricingError, price_sources

    try:
        figures = price_sources(
            sources, kind=kind, model=model, batch_size=int(getattr(cfg, "translate_cloud_batch_size", 0) or 20),
            preamble_chars=preamble_chars(cfg, locale),
            output_expansion=float(getattr(cfg, "budget_output_expansion", 2.0) or 2.0),
            thinking_tokens=int(getattr(cfg, "budget_thinking_tokens", 1024) or 0),
            overrides=getattr(cfg, "budget_rates", None) or None, locale=locale,
        )
    except PricingError:
        return -1.0
    return float(figures.batch_usd)


def _all_sources(cfg: ProjectConfig, catalog, namespace: str) -> list[str]:
    namespaces = [namespace] if namespace else cfg.namespaces_for(catalog)
    return [v for ns in namespaces for k, v in catalog.load(cfg.source_locale, ns).items()
            if isinstance(v, str) and v.strip() and not cfg.is_skipped(ns, k, v)]


def _fail(summary: str, code: int = 64) -> OpResult:
    return OpResult(ok=False, exit_code=code, command="compare", summary=summary, lines=[summary])


def op_compare(cfg: ProjectConfig, req: CompareRequest) -> OpResult:
    locale = req.locale or (cfg.active_targets() or [""])[0]
    if locale not in cfg.targets:
        return _fail(f"unknown target locale {locale!r}")
    models = [m.strip() for m in req.models if m.strip()]
    if not models:
        models = [cfg.model_for(locale, req.namespace)]
    if len(models) > MAX_MODELS:
        return _fail(f"compare at most {MAX_MODELS} models at once")
    catalog = catalog_for(cfg)
    rows = sample_keys(cfg, catalog, req)
    if not rows:
        return _fail("no source strings to compare (check --namespace / --keys)")
    full = _all_sources(cfg, catalog, req.namespace)
    scope = f"namespace {req.namespace}" if req.namespace else "all namespaces"
    columns: list[dict[str, Any]] = []
    for model in models:
        kind = model_kind(model)
        columns.append({"model": model, "kind": kind, "cost_usd": _cost(cfg, locale, kind, model, full),
                        "results": []})
    lines = [f"compare {locale}: {len(rows)} string(s), {len(models)} model(s); cost for {len(full)} strings "
             f"({scope})"]
    for col in columns:
        cost = col["cost_usd"]
        price = "free (local)" if col["kind"] == "ollama" else ("no price known" if cost < 0 else f"~${cost:.4f}")
        lines.append(f"  {col['model']} [{col['kind']}]: {price}")
    if req.dry_run:
        lines.append("dry run: no model called")
        return OpResult(ok=True, exit_code=0, command="compare", summary="dry run", lines=lines,
                        data={"locale": locale, "keys": [f"{n}.{k}" for n, k, _ in rows], "models": columns})

    from ..pipeline._shared import WorkItem, _item_glossary, _payload
    from ..pipeline.scoring import score_candidate
    from ..pipeline.translate import _translate_payload

    notes = ContextNotes(cfg.context_dir)
    language = language_name(locale)
    register, _style = cfg.style_for(locale)
    for col in columns:
        log: list[str] = []
        try:
            provider = _provider(cfg, col["kind"])
        except (ProviderError, ValueError) as exc:
            col["error"] = str(exc)
            lines.append(f"  {col['model']}: unavailable: {exc}")
            continue
        for ns, key, source in rows:
            item = WorkItem(namespace=ns, locale=locale, key=key, source=source)
            glossary = _item_glossary(cfg, notes, item)
            payload = _payload(cfg, catalog, notes, {}, cfg.pivots.get(locale), item, None, {}, locale,
                               glossary=glossary)
            block = glossary_prompt_block(glossary, locale, language, sources=[source])
            entry: dict[str, Any] = {"key": f"{ns}.{key}", "text": None, "score": None, "signals": []}
            try:
                text = _translate_payload(provider, payload, language, locale, col["model"], cfg, block, register,
                                          log.append, glossary=glossary, llm_score=False)
            except ProviderError as exc:
                entry["signals"] = [f"error: {exc}"]
                text = None
            if text:
                q = score_candidate(provider, source=source, translated=text, locale=locale, language=language,
                                    glossary=glossary, cfg=cfg, max_chars=payload.max_chars, message_key=key,
                                    context=payload.context, llm_score=False)
                entry.update(text=text, score=q.score, signals=list(q.signals))
            elif not entry["signals"]:
                entry["signals"] = ["rejected by the validators"]
            col["results"].append(entry)
    for i, (ns, key, source) in enumerate(rows):
        lines += ["", f"{ns}.{key}", f"  en: {source}"]
        for col in columns:
            if col.get("error"):
                continue
            r = col["results"][i]
            shown = r["text"] if r["text"] else f"({'; '.join(r['signals'])})"
            score = f" [{r['score']:.2f}]" if isinstance(r["score"], (int, float)) else ""
            lines.append(f"  {col['model']}{score}: {shown}")
    data = {"locale": locale, "rows": [{"key": f"{n}.{k}", "source": s} for n, k, s in rows], "models": columns}
    if req.html_out:
        Path(req.html_out).write_text(render_compare_html(data), encoding="utf-8")
        lines.append(f"wrote {req.html_out}")
    return OpResult(ok=True, exit_code=0, command="compare", summary=f"compared {len(columns)} model(s)",
                    lines=lines, data=data)


def render_compare_html(data: dict) -> str:
    """One self-contained page: a row per string, a column per model, cost in the header."""
    cols = data["models"]

    def _price(c: dict) -> str:
        if c["kind"] == "ollama":
            return "free (local)"
        return "no price known" if c["cost_usd"] < 0 else "~$%.4f" % c["cost_usd"]

    head = "".join(
        f"<th>{escape(c['model'])}<br><small>{escape(c['kind'])} · {_price(c)}</small></th>" for c in cols
    )
    body = []
    for i, row in enumerate(data["rows"]):
        cells = []
        for c in cols:
            if c.get("error"):
                cells.append(f"<td class=err>{escape(c['error'])}</td>")
                continue
            r = c["results"][i]
            text = escape(r["text"]) if r["text"] else f"<em>{escape('; '.join(r['signals']))}</em>"
            score = f"<small>{r['score']:.2f}</small>" if isinstance(r["score"], (int, float)) else ""
            cells.append(f"<td>{text} {score}</td>")
        body.append(f"<tr><th>{escape(row['key'])}<br><small>{escape(row['source'])}</small></th>{''.join(cells)}</tr>")
    return (
        "<!doctype html><html lang=en><meta charset=utf-8><title>Model comparison</title>"
        "<style>body{font:14px system-ui;margin:1rem}table{border-collapse:collapse}"
        "td,th{border:1px solid #ccc;padding:.4rem;vertical-align:top;text-align:left}.err{color:#a00}</style>"
        f"<h1>Model comparison — {escape(data['locale'])}</h1>"
        "<p>Cost is the estimate for translating every string in scope with that model.</p>"
        f"<table><tr><th>String</th>{head}</tr>{''.join(body)}</table></html>\n"
    )
