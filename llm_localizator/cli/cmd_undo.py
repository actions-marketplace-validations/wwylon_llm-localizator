"""``llm-localizator undo``: bring back the texts from before one run (ADR-201)."""

from __future__ import annotations

import argparse
import json

from ..ops.types import UndoRequest
from ..ops.undo import op_undo
from ..projects import resolve

__all__ = ["run"]


def run(args: argparse.Namespace) -> int:
    result = op_undo(resolve(args.project, args.config), UndoRequest(
        run=args.run, locales=args.locales, keys=args.keys, confirm=args.confirm))
    if args.fmt == "json":
        print(json.dumps({"ok": result.ok, "summary": result.summary, **result.data}, indent=2, ensure_ascii=False))
    else:
        print("\n".join([result.summary, *result.lines] if not args.run else result.lines or [result.summary]))
    return result.exit_code
