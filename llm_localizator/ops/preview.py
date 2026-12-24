"""``preview``: what a translate run would do, per language, and what it would cost at most (ADR-200).

No model is called. The list is saved under a short id; ``translate --preview ID`` then works on exactly these
texts, and leaves out (and names) the ones whose source changed or that were translated in the meantime.
"""

from __future__ import annotations

from collections import Counter, defaultdict

from ..catalog import StateStore, catalog_for
from ..pipeline.checkpoint import drop_refused
from ..pipeline.decide import DUE, REASONS
from ..pipeline.manifest import build_manifest, save_preview
from ..pipeline.translate_work import iter_decisions, work_item
from ..projects import ProjectConfig
from .estimate_cost import billed_texts, quote_texts
from .types import OpResult, PreviewRequest, resolve_namespaces

__all__ = ["op_preview"]


def _words(counts: dict[str, int]) -> list[str]:
    return [f"    {n} left alone: {REASONS[code]}" if code not in DUE else f"    {n} because {REASONS[code]}"
            for code, n in sorted(counts.items(), key=lambda row: (row[0] not in DUE, -row[1]))]


def op_preview(cfg: ProjectConfig, req: PreviewRequest) -> OpResult:
    catalog, state = catalog_for(cfg), StateStore(cfg.state_root())
    locales = cfg.resolve_locales(req.locales)
    namespaces = resolve_namespaces(req.namespace, req.namespaces) or cfg.namespaces_for(catalog)
    counts: dict[str, Counter] = {locale: Counter() for locale in locales}
    work, why_of = [], {}
    for why, spot in iter_decisions(cfg, catalog, state, locales=locales, namespaces=namespaces, force=req.force):
        counts[spot.locale][why] += 1
        if why in DUE:
            work.append(work_item(spot))
            why_of[(spot.locale, spot.namespace, spot.key)] = why
    warnings: list[str] = []
    work, refused = drop_refused(catalog, work, lambda i: (i.locale, i.namespace), warnings.append)

    rows = [(item.locale, item.namespace, item.key, item.source) for item in work]
    cost = quote_texts(cfg, locales, billed_texts(cfg, rows), batch_size=req.batch_size, named=True)
    if not cost.ok:
        return OpResult.fail("preview", cost.summary, lines=cost.lines)

    plan = build_manifest(cfg, catalog, state, locales=locales, namespaces=namespaces, work=work)
    plan["force"] = req.force
    plan_id = save_preview(cfg, plan) if work else ""
    due = Counter(item.locale for item in work)
    samples: dict[str, list[dict]] = defaultdict(list)
    for item in work:
        if len(samples[item.locale]) < max(0, req.limit):
            why = why_of[(item.locale, item.namespace, item.key)]
            samples[item.locale].append({
                "locale": item.locale, "namespace": item.namespace, "key": item.key, "source": item.source,
                "current": item.current, "code": why, "reason": REASONS[why]})

    price = cost.data
    if price.get("local"):
        money = "no cloud cost (local model)"
    else:
        money = f"at most ${price['max_usd']:.4f} of ${price['remaining_usd']:.4f} left this month"
    summary = f"{len(work)} text(s) to translate in {len(due)} language(s), {money}"
    lines = [summary]
    for locale in locales:
        lines.append(f"{locale}: {due[locale]} to translate" + (" (frozen language)" if cfg.is_frozen(locale) else ""))
        lines += _words(counts[locale])
        lines += [f"      {row['namespace']}.{row['key']}: {row['source'][:70]}" for row in samples[locale]]
    lines += warnings
    if not price.get("allowed", True):
        lines.append("The cost is over the limit in [budget], so this run would be refused.")
    if plan_id:
        lines.append(f"To translate exactly these: llm-localizator translate {cfg.name} --preview {plan_id}")
    return OpResult(ok=True, exit_code=0, command="preview", summary=summary, lines=lines, data={
        "preview": plan_id, "due": len(work), "force": req.force, "cost": price, "refused": refused,
        "locales": [{"locale": loc, "due": due[loc], "reasons": dict(counts[loc])} for loc in locales],
        "samples": [row for loc in locales for row in samples[loc]],
    })
