"""``llm-localizator batches``: paid cloud batches that are still waiting (ADR-203)."""

from __future__ import annotations

import argparse
import json

from ..ops.batches import op_batches
from ..projects import resolve

__all__ = ["run"]


def run(args: argparse.Namespace) -> int:
    result = op_batches(resolve(args.project, args.config))
    if args.fmt == "json":
        print(json.dumps({"ok": result.ok, "summary": result.summary, **result.data}, indent=2, ensure_ascii=False))
    else:
        print("\n".join([result.summary, *result.lines]))
    return result.exit_code
