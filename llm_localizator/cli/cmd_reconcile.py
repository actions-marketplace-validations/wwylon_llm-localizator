"""``llm-localizator reconcile`` — record translations written outside the engine."""

from __future__ import annotations

import argparse
import json

from ..ops.reconcile import op_reconcile
from ..ops.types import AdoptRequest
from ..projects import resolve
from .output import print_result

__all__ = ["run"]


def run(args: argparse.Namespace) -> int:
    cfg = resolve(args.project, args.config)
    result = op_reconcile(cfg, AdoptRequest(locales=args.locales, dry_run=args.dry_run))
    if args.fmt == "json":
        print(json.dumps(result.data, indent=2))
    else:
        return print_result(result)
    return result.exit_code
