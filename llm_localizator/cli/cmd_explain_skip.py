"""``llm-localizator explain-skip namespace.key``: why a text is or is not translated, per language (ADR-199)."""

from __future__ import annotations

import argparse
import json

from ..catalog import catalog_for
from ..catalog.state import split_operator_key
from ..ops.explain_skip import ExplainSkipRequest, op_explain_skip
from ..projects import resolve

__all__ = ["run"]


def run(args: argparse.Namespace) -> int:
    cfg = resolve(args.project, args.config)
    namespace, key = args.namespace, None
    if args.key:
        namespace, key = split_operator_key(args.key, set(cfg.namespaces_for(catalog_for(cfg))))
    result = op_explain_skip(cfg, ExplainSkipRequest(
        namespace=namespace, key=key, locales=cfg.resolve_locales(args.locales) if args.locales else None,
        limit=args.limit))
    if args.fmt == "json":
        print(json.dumps({"ok": result.ok, "summary": result.summary, **result.data}, indent=2, ensure_ascii=False))
    else:
        print("\n".join([result.summary, *result.lines]) if result.ok else result.summary)
    return result.exit_code
