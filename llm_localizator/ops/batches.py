"""``batches``: paid cloud batches that were sent and whose answers are not saved yet. Read-only (ADR-203)."""

from __future__ import annotations

import time
from datetime import datetime, timezone

from ..providers.batch_journal import FILE_NAME, KEEP_S, BatchJournal
from .types import OpResult

__all__ = ["op_batches"]


def op_batches(cfg) -> OpResult:
    """What our own record says. The vendor is not asked, so a finished batch still shows as waiting."""
    path = cfg.budget_root() / FILE_NAME
    try:
        records = BatchJournal(path).rows()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return OpResult.fail("batches", f"cannot read {path}: {exc}")
    now = time.time()
    rows = []
    for record in sorted(records, key=lambda r: float(r.get("started") or 0)):
        started = float(record.get("started") or 0)
        rows.append({
            "batch": record.get("batch_id") or "", "service": record.get("service"), "model": record.get("model"),
            "locale": record.get("locale"),
            "sent": datetime.fromtimestamp(started, timezone.utc).isoformat(timespec="seconds"),
            "hours": round((now - started) / 3600, 1),
            "texts": sum(1 for r in record.get("requests") or [] for item in r.get("items") or [] if item),
            "estimate_usd": record.get("estimate_usd"), "counted": bool(record.get("counted")),
            "expired": now - started > KEEP_S,
        })
    open_usd = [r["estimate_usd"] for r in rows if not r["counted"]]
    known = [usd for usd in open_usd if usd is not None]
    total = {"batches": len(rows), "texts": sum(r["texts"] for r in rows), "estimate_usd": round(sum(known), 6),
             "without_estimate": len(open_usd) - len(known)}
    if not rows:
        return OpResult(ok=True, exit_code=0, command="batches", summary="no batch is waiting",
                        data={"batches": [], "total": total})
    lines = [f"{r['sent'][:16]}  {r['service']} {r['batch'] or '(id not known yet)'}  {r['locale']}  {r['model']}  "
             f"{r['texts']} text(s)  {_cost(r)}" for r in rows]
    if any(r["expired"] for r in rows):
        lines.append("A batch older than 28 days cannot be fetched any more; the next run drops it.")
    lines.append("The next `translate` for the same texts takes the answers and does not send them again.")
    more = f", {total['without_estimate']} without an estimate" if total["without_estimate"] else ""
    return OpResult(
        ok=True, exit_code=0, command="batches",
        summary=f"{len(rows)} batch(es) waiting, about ${total['estimate_usd']:.4f} not in the ledger yet{more}",
        lines=lines, data={"batches": rows, "total": total})


def _cost(row: dict) -> str:
    if row["counted"]:
        return "cost is in the ledger"
    return "estimate not recorded" if row["estimate_usd"] is None else f"about ${row['estimate_usd']:.4f}"
