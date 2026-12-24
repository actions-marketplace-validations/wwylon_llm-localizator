"""``llm-localizator estimate-cost`` — maximum cloud USD, no API call."""

from __future__ import annotations

import argparse
import json
import sys

from ..ops.estimate_cost import op_estimate_cost
from ..ops.types import EstimateCostRequest, parse_csv_list
from ..projects import resolve

__all__ = ["run", "run_preview"]


def run_preview(args: argparse.Namespace) -> int:
    """``llm-localizator preview``: what a translate run would do and cost (ADR-200)."""
    from ..ops.preview import op_preview
    from ..ops.types import PreviewRequest

    cfg = resolve(args.project, args.config)
    result = op_preview(cfg, PreviewRequest(
        locales=args.locales, namespaces=parse_csv_list(args.namespace), force=args.force, limit=args.limit,
        batch_size=args.batch_size or cfg.translate_batch_size or 10,
    ))
    if args.fmt == "json":
        print(json.dumps({"ok": result.ok, "summary": result.summary, **result.data}, indent=2, ensure_ascii=False))
    else:
        print("\n".join(result.lines or [result.summary]))
    return result.exit_code


def run(args: argparse.Namespace) -> int:
    cfg = resolve(args.project, args.config)
    result = op_estimate_cost(cfg, EstimateCostRequest(
        locales=args.locales,
        namespace=args.namespace,
        collection=getattr(args, "collection", None),
        keys=parse_csv_list(getattr(args, "keys", None)),
        batch_size=getattr(args, "batch_size", None) or cfg.translate_batch_size or 10,
        purpose=getattr(args, "purpose", "translate") or "translate",
        preview=getattr(args, "preview", None),
    ))
    if getattr(args, "fmt", "text") == "json":
        print(json.dumps(result.data, indent=2, ensure_ascii=False))
        return result.exit_code
    if not result.ok and result.summary:
        print(result.summary, file=sys.stderr)
    for line in result.lines:
        print(line)
    return result.exit_code
