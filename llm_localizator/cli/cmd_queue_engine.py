"""``llm-localizator queue-engine`` -- rewrite existing tqdaemon blueprints for one engine (W3)."""

from __future__ import annotations

import argparse

from ..ops.queue import op_queue_engine
from ..projects import resolve
from .output import print_result

__all__ = ["run"]


def run(args: argparse.Namespace) -> int:
    cfg = resolve(args.project, args.config)
    result = op_queue_engine(cfg, args.engine_id, dry_run=bool(getattr(args, "dry_run", False)))
    return print_result(result)
