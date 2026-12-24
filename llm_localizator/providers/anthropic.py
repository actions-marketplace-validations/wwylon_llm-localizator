"""Anthropic Messages API backend (Claude).

Requires ``ANTHROPIC_API_KEY`` in the environment. Never reads secrets from TOML.
Supports prompt caching (``cache_control``) and Message Batches (~50% off).
"""

from __future__ import annotations

import json
import urllib.request
from datetime import datetime

from .base import CompletionRequest, OutputLimitError, Provider, ProviderError
from .batch import (
    BatchRow, BatchStatus, PartialBatchError, batch_id_of, best_effort_cancel, fetch_jsonl, run_batch,
)
from .http_retry import urlopen_json
from .keys import candidate_vars, resolve_api_key

__all__ = ["AnthropicProvider"]

VENDOR_VAR = "ANTHROPIC_API_KEY"
DEFAULT_MODEL = "claude-haiku-5-5"
API_URL = "https://api.anthropic.com/v1/messages"
BATCHES_URL = "https://api.anthropic.com/v1/messages/batches"
API_VERSION = "2023-06-01"
# Prompt-cache + Message Batches beta headers.
CACHE_BETA = "prompt-caching-2024-07-31"
BATCH_BETA = "message-batches-2024-09-24"
#: Room for adaptive thinking plus the answer on thinking models (S1.9 smoke: a one-word key hit max_tokens).
THINKING_MIN_MAX_TOKENS = 4096


def _usage_from_body(usage: dict | None) -> dict | None:
    if not isinstance(usage, dict):
        return None
    out = {
        "input_tokens": int(usage.get("input_tokens", 0)),
        "output_tokens": int(usage.get("output_tokens", 0)),
    }
    # Anthropic reports cache fields alongside uncached input_tokens.
    for src, dst in (
        ("cache_read_input_tokens", "cache_read_input_tokens"),
        ("cache_creation_input_tokens", "cache_creation_input_tokens"),
    ):
        if usage.get(src):
            out[dst] = int(usage[src])
    return out


def _text_from_message(body: dict) -> str:
    parts = body.get("content") or []
    return "".join(
        p.get("text", "") for p in parts if isinstance(p, dict) and p.get("type") == "text"
    ).strip()


class _MessageBatches:
    """Addresses and answers of the Message Batches API for :func:`~.batch.run_batch`."""

    name = "anthropic"
    label = "Anthropic batch"

    def __init__(self, headers: dict[str, str]) -> None:
        self.headers = headers

    def _request(self, path: str = "", method: str = "GET", body: dict | None = None) -> urllib.request.Request:
        return urllib.request.Request(
            f"{BATCHES_URL}{path}", headers=self.headers, method=method,
            data=json.dumps(body).encode("utf-8") if body is not None else None)

    def create(self, entries: list[tuple[str, dict]], tag: str) -> str:
        body = {"requests": [{"custom_id": cid, "params": payload} for cid, payload in entries]}
        return batch_id_of(urlopen_json(self._request("", "POST", body), 300, "Anthropic", resend=False), "Anthropic")

    def status(self, batch_id: str) -> BatchStatus:
        body = urlopen_json(self._request(f"/{batch_id}"), 60, "Anthropic")
        state = body.get("processing_status") or "waiting"
        counts = body.get("request_counts") or {}
        done = sum(int(counts.get(k) or 0) for k in ("succeeded", "errored", "canceled", "expired"))
        # A cancelled or expired batch also ends as "ended"; each result says what became of it.
        return BatchStatus("ended" if state == "ended" else "running", f"{state}, {done} done", body)

    def rows(self, batch_id: str, status: BatchStatus) -> list[BatchRow]:
        out = []
        for row in fetch_jsonl(self._request(f"/{batch_id}/results"), "Anthropic"):
            result = row.get("result") if isinstance(row.get("result"), dict) else {}
            message = result.get("message") if isinstance(result.get("message"), dict) else {}
            item = BatchRow(str(row.get("custom_id") or ""), usage=_usage_from_body(message.get("usage")))
            if result.get("type") != "succeeded":
                err = result.get("error") or {}
                item.error = f"{err.get('type', result.get('type'))} {err.get('message', '')}".strip()
            elif message.get("stop_reason") == "max_tokens":
                item.error = "hit token limit"
            else:
                item.text = _text_from_message(message) or None
                item.error = "" if item.text else "returned empty text"
            out.append(item)
        return out

    def recent(self) -> list[dict]:
        # The API stores no label of ours: a lost batch is recognised by its size and time, then by its custom ids.
        rows = urlopen_json(self._request("?limit=100"), 60, "Anthropic").get("data") or []
        return [{"id": r["id"], "created": _epoch(r.get("created_at")),
                 "count": sum(int(v or 0) for v in (r.get("request_counts") or {}).values())} for r in rows]

    def cancel(self, batch_id: str) -> None:
        best_effort_cancel(self._request(f"/{batch_id}/cancel", "POST"))


def _epoch(stamp: object) -> float:
    try:
        return datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


class AnthropicProvider(Provider):
    kind = "anthropic"
    batch_api = True

    def __init__(
        self,
        api_key: str | None = None,
        *,
        default_model: str = DEFAULT_MODEL,
        max_tokens: int = 4096,
        api_key_env: str | None = None,
    ) -> None:
        self.api_key_env = api_key_env
        # None → read env; explicit "" stays empty (do not fall through to env).
        if api_key is None:
            self.api_key = resolve_api_key(VENDOR_VAR, api_key_env).strip()
        else:
            self.api_key = api_key.strip()
        self.default_model = default_model
        self.max_tokens = max_tokens
        self.last_usage: dict | None = None

    def __repr__(self) -> str:
        return f"AnthropicProvider(api_key='***', default_model={self.default_model!r})"

    def _missing_key_message(self) -> str:
        names = " or ".join(candidate_vars(VENDOR_VAR, self.api_key_env))
        return f"Anthropic API key missing — set {names} in the environment"

    def _headers(self, *, batch: bool = False) -> dict[str, str]:
        betas = [CACHE_BETA]
        if batch:
            betas.append(BATCH_BETA)
        return {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": API_VERSION,
            "anthropic-beta": ",".join(betas),
        }

    def _message_payload(self, request: CompletionRequest, *, cache_ttl: str) -> dict:
        model = request.model or self.default_model
        payload: dict = {
            "model": model,
            "max_tokens": int(request.options.get("max_tokens", self.max_tokens)),
            "messages": [{"role": "user", "content": request.prompt}],
        }
        system_text = (request.system or "").strip()
        if not system_text and request.schema is not None:
            item = request.schema.get("items", {}) if isinstance(request.schema, dict) else {}
            if isinstance(item, dict) and item.get("properties"):
                shape = "JSON objects matching the requested schema"
            else:
                shape = "a JSON array of strings matching the requested length"
            system_text = f"Respond with ONLY {shape}. No markdown fences."
        if system_text:
            # Opt-in cache breakpoint on the stable system block (ADR cloud cost).
            payload["system"] = [{
                "type": "text",
                "text": system_text,
                "cache_control": {"type": "ephemeral", "ttl": cache_ttl},
            }]
        temp = request.options.get("temperature")
        if temp is not None:
            payload["temperature"] = float(temp)
        from ..catalog.pricing import model_thinks
        if model_thinks(model):
            payload.pop("temperature", None)
            payload["output_config"] = {"effort": "low"}
            # Thinking (on by default on Haiku 5.5, even at low effort) counts against max_tokens, so a cap sized for
            # the answer alone (len*4+64) truncates short keys. Only used tokens are billed, so a floor costs nothing.
            payload["max_tokens"] = max(payload["max_tokens"], THINKING_MIN_MAX_TOKENS)
        return payload

    def complete(self, request: CompletionRequest) -> str:
        if not self.api_key:
            raise ProviderError(self._missing_key_message())
        self.last_usage = None
        # Sync Messages: 5-minute ephemeral cache. Batch path uses 1h.
        ttl = str(request.options.get("cache_ttl") or "5m")
        payload = self._message_payload(request, cache_ttl=ttl)
        req = urllib.request.Request(
            API_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers=self._headers(),
            method="POST",
        )
        body = urlopen_json(req, request.timeout_s, "Anthropic")
        text = _text_from_message(body)
        self.last_usage = _usage_from_body(body.get("usage"))
        if body.get("stop_reason") == "max_tokens":
            raise OutputLimitError("Anthropic hit the token limit (stop_reason=max_tokens)")
        if not text:
            raise ProviderError("Anthropic returned an empty response")
        return text

    def complete_many(self, requests: list[CompletionRequest]) -> list[str]:
        """Submit via Message Batches (~50% off). Falls back to sequential when N<2."""
        if not requests:
            return []
        if len(requests) == 1:
            return [self.complete(requests[0])]
        if not self.api_key:
            raise ProviderError(self._missing_key_message())
        self.last_usage = None
        # Batch cache TTL is 1h so a long poll still reuses the prefix.
        payloads = [self._message_payload(r, cache_ttl="1h") for r in requests]
        try:
            texts, self.last_usage = run_batch(self.batch_service(), requests, payloads, journal=self.batch_journal)
        except PartialBatchError as exc:
            self.last_usage = exc.usage  # type: ignore[attr-defined]
            raise
        return texts

    def batch_service(self) -> _MessageBatches:
        return _MessageBatches(self._headers(batch=True))

    def health_check(self) -> bool:
        return bool(self.api_key)
