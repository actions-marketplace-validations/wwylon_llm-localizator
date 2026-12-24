"""One builder for :class:`TranslateRequest` from loose input: CLI arguments, a web body or an MCP call.

Before this, the CLI, the web dispatcher and MCP each listed the fields by hand, and a new option (``--engine``)
reached one entry point but not the queued run (code health phase 4). ``tests/ops/test_translate_request.py``
checks that every field of the request is read here.
"""

from __future__ import annotations

from typing import Any

from .dispatch_util import _int_or, _key_list, _ns_pair
from .types import TranslateRequest

__all__ = ["translate_request_from"]


def translate_request_from(
    params: dict[str, Any],
    *,
    batch_size: int = 10,
    submit: bool | None = None,
) -> TranslateRequest:
    """Build the request. Accepts snake_case and the web's camelCase spellings.

    ``submit`` (when given) wins over ``params``: the CLI queues every non-dry run, the web only when asked.
    A blank or missing ``batch_size`` means ``batch_size``; anything else must be a whole number
    (``FieldError``). A ``collection`` of "messages" means the catalogue itself.
    """
    def flag(name: str) -> bool:
        head, *rest = name.split("_")
        camel = head + "".join(part.title() for part in rest)
        return bool(params.get(name) or params.get(camel))

    namespace, namespaces = _ns_pair(params)
    collection = params.get("collection") or None
    body = dict(params)
    if body.get("batch_size") in (None, "") and body.get("batchSize") not in (None, ""):
        body["batch_size"] = body["batchSize"]
    multi = params.get("multi_sample")
    return TranslateRequest(
        locales=_key_list(params.get("locales")),
        collection=None if collection == "messages" else collection,
        namespace=namespace,
        namespaces=namespaces,
        model=params.get("model") or None,
        batch_size=_int_or(body, "batch_size", batch_size),
        force=flag("force"),
        flagged=flag("flagged"),
        dry_run=flag("dry_run"),
        multi_sample=int(multi) if multi not in (None, "") else None,
        manifest=params.get("manifest") or None,
        preview=str(params.get("preview") or "").strip() or None,
        submit=flag("submit") if submit is None else submit,
        keys=_key_list(params.get("keys")),
        pre_translate=flag("pre_translate"),
        tags=_key_list(params.get("tags")),
        inline=flag("inline"),
        icu_only=flag("icu_only"),
        plain_only=flag("plain_only"),
        sample=params.get("sample") or None,
        only_missing=flag("only_missing"),
        sync=flag("sync"),
        engine=(str(params.get("engine") or "")).strip() or None,
    )
