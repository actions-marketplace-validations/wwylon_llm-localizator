"""``analytics --compare A B``: score, coverage, cost and speed of two runs side by side (ADR-203)."""

from __future__ import annotations

from typing import Any

from ..pipeline.run_manifest import iter_run_records

__all__ = ["compare_lines", "compare_runs", "run_figures"]

#: name -> (label, how it is shown)
_FIGURES = {
    "written": ("texts written", "{:.0f}"), "rejected": ("texts rejected", "{:.0f}"),
    "score": ("mean score of its texts", "{:.3f}"), "scored": ("texts with a score", "{:.0f}"),
    "coverage": ("translated and current", "{:.1%}"), "cost_usd": ("cost", "${:.4f}"),
    "unknown_calls": ("calls of unknown cost", "{:.0f}"), "usd_per_text": ("cost per text", "${:.5f}"),
    "wall_s": ("seconds", "{:.1f}"),
}


def run_figures(row: dict[str, Any]) -> dict[str, float | None]:
    """The comparable figures of one run record. None: this record does not have it."""
    metrics, outcome = row.get("metrics") or {}, row.get("outcome") or {}
    score, cost, coverage = outcome.get("score") or {}, outcome.get("cost") or {}, outcome.get("coverage") or {}
    total = sum(c["total"] for c in coverage.values())
    written = next((metrics[k] for k in ("written", "corrected", "updated") if metrics.get(k) is not None), None)
    usd = cost.get("usd")
    return {
        "written": written, "rejected": metrics.get("rejected"), "score": score.get("mean"), "scored": score.get("scored"),
        "coverage": sum(c["done"] for c in coverage.values()) / total if total else None,
        "cost_usd": usd, "unknown_calls": cost.get("unknown_calls"),
        "usd_per_text": usd / written if usd and written else None, "wall_s": row.get("wall_s"),
    }


def _pick(rows: list[dict[str, Any]], name: str) -> dict[str, Any]:
    """A run by its id, the start of its id, ``last`` or ``previous``."""
    if name in ("last", "previous"):
        at = 0 if name == "last" else 1
        if at < len(rows):
            return rows[at]
        raise ValueError(f"there is no {name} run")
    found = [row for row in rows if str(row.get("run_id") or "").startswith(name)] if name else []
    if len(found) != 1:
        raise ValueError(f"{'several runs start' if found else 'no run starts'} with {name!r}; see `analytics` for the ids")
    return found[0]


def _notes(a: dict[str, Any], b: dict[str, Any]) -> list[dict[str, str]]:
    """Why a difference may not come from the run itself."""
    out: list[dict[str, str]] = []

    def add(code: str, text: str) -> None:
        out.append({"code": code, "text": text})

    if not a.get("outcome") or not b.get("outcome"):
        add("old", "score, coverage and cost are recorded since version 0.6.14; an older run does not have them")
    if a.get("command") != b.get("command"):
        add("command", f"different commands: {a.get('command')} and {b.get('command')}")
    if set(a.get("locales") or []) != set(b.get("locales") or []):
        add("locales", f"different languages: {', '.join(a.get('locales') or [])} and {', '.join(b.get('locales') or [])}")
    kinds = [set(((r.get("outcome") or {}).get("score") or {}).get("scorers") or {}) for r in (a, b)]
    if all(kinds) and kinds[0] != kinds[1]:
        add("scorers", f"different scorers ({', '.join(sorted(kinds[0]))} and {', '.join(sorted(kinds[1]))}): "
            "their scores do not compare")
    add("texts", "each run has its own texts; to compare models on the same texts use `compare`")
    return out


def compare_runs(cfg, first: str, second: str) -> dict[str, Any]:
    """Raises ``ValueError`` when a run cannot be found."""
    rows = sorted(iter_run_records(cfg.state_root()), key=lambda r: str(r.get("started_at") or ""), reverse=True)
    a, b = _pick(rows, first), _pick(rows, second)
    left, right = run_figures(a), run_figures(b)
    figures = []
    for name, (label, shape) in _FIGURES.items():
        x, y = left[name], right[name]
        if x is None and y is None:
            continue
        figures.append({
            "name": name, "label": label, "a": x, "b": y,
            "a_text": "not recorded" if x is None else shape.format(x),
            "b_text": "not recorded" if y is None else shape.format(y),
            "change": None if x is None or y is None else round(y - x, 6),
        })
    heads = [{k: r.get(k) for k in ("run_id", "command", "started_at", "locales", "model")} for r in (a, b)]
    return {"a": heads[0], "b": heads[1], "figures": figures, "notes": _notes(a, b)}


def compare_lines(data: dict[str, Any]) -> list[str]:
    def head(run: dict[str, Any]) -> str:
        return f"{run['run_id']}  {str(run['started_at'])[:19]}  {run['command']} {','.join(run['locales'] or [])}  {run['model']}"

    lines = [f"A  {head(data['a'])}", f"B  {head(data['b'])}", f"{'':26}{'A':>14}{'B':>14}"]
    lines += [f"{row['label']:<26}{row['a_text']:>14}{row['b_text']:>14}" for row in data["figures"]]
    return [*lines, *(f"note: {note['text']}" for note in data["notes"])]
