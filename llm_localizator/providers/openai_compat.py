"""OpenAI Chat Completions client, also used for DeepSeek.

Keys come from the environment only. Never from TOML or an MCP argument.

OpenAI: automatic prompt caching on a stable system prefix; Batch API (~50%).
DeepSeek: automatic disk KV cache on identical prefixes; no vendor Batch API —
``complete_many`` stays sequential. Translation disables thinking by default.
"""

from __future__ import annotations

import json
import urllib.request

from .base import CompletionRequest, OutputLimitError, Provider, ProviderError
from .batch import (
    BatchRow, BatchStatus, PartialBatchError, batch_id_of, best_effort_cancel, fetch_jsonl, run_batch,
)
from .http_retry import urlopen_json
from .keys import candidate_vars, resolve_api_key

__all__ = ["OpenAICompatibleProvider"]

OPENAI_URL = "https://api.openai.com/v1/chat/completions"
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"


def chat_completions_url(base: str) -> str:
    """``https://host/v1`` -> ``https://host/v1/chat/completions``; a full endpoint is kept as is."""
    url = base.strip().rstrip("/")
    return url if url.endswith("/chat/completions") else f"{url}/chat/completions"


OPENAI_FILES_URL = "https://api.openai.com/v1/files"
OPENAI_BATCHES_URL = "https://api.openai.com/v1/batches"
_TAG = "llm_localizator"


def _usage_dict(kind: str, usage: dict | None) -> dict | None:
    if not isinstance(usage, dict):
        return None
    out = {
        "input_tokens": int(usage.get("prompt_tokens") or 0),
        "output_tokens": int(usage.get("completion_tokens") or 0),
    }
    # OpenAI: prompt_tokens_details.cached_tokens
    details = usage.get("prompt_tokens_details")
    if isinstance(details, dict) and details.get("cached_tokens"):
        out["cached_tokens"] = int(details["cached_tokens"])
    # DeepSeek: prompt_cache_hit_tokens / prompt_cache_miss_tokens
    if usage.get("prompt_cache_hit_tokens"):
        out["prompt_cache_hit_tokens"] = int(usage["prompt_cache_hit_tokens"])
    if usage.get("prompt_cache_miss_tokens"):
        out["prompt_cache_miss_tokens"] = int(usage["prompt_cache_miss_tokens"])
    return out


def _choice_text(kind: str, body: dict) -> str:
    choices = body.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        raise ProviderError(f"{kind} returned no choices")
    choice = choices[0]
    if choice.get("finish_reason") == "length":
        raise OutputLimitError(
            f"{kind} hit the token limit (finish_reason=length)"
        )
    message = choice.get("message") or {}
    text = str(message.get("content") or "").strip()
    if not text:
        raise ProviderError(f"{kind} returned an empty response")
    return text


class _OpenAIBatches:
    """Addresses and answers of the OpenAI Batch API for :func:`~.batch.run_batch`."""

    name = "openai"
    label = "OpenAI batch"

    def __init__(self, api_key: str) -> None:
        self.auth = {"Authorization": f"Bearer {api_key}"}

    def _request(self, url: str, method: str = "GET", body: dict | None = None) -> urllib.request.Request:
        return urllib.request.Request(
            url, headers={**self.auth, "Content-Type": "application/json"}, method=method,
            data=json.dumps(body).encode("utf-8") if body is not None else None)

    def create(self, entries: list[tuple[str, dict]], tag: str) -> str:
        jsonl = "".join(json.dumps({
            "custom_id": cid, "method": "POST", "url": "/v1/chat/completions", "body": payload,
        }) + "\n" for cid, payload in entries).encode("utf-8")
        boundary = "----llmLocalizeBatch"
        multipart = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="purpose"\r\n\r\n'
            f"batch\r\n"
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; '
            f'filename="batch.jsonl"\r\n'
            f"Content-Type: application/jsonl\r\n\r\n"
        ).encode("utf-8") + jsonl + f"\r\n--{boundary}--\r\n".encode("utf-8")
        upload = urllib.request.Request(
            OPENAI_FILES_URL, data=multipart, method="POST",
            headers={**self.auth, "Content-Type": f"multipart/form-data; boundary={boundary}"})
        try:
            file_id = urlopen_json(upload, 120, "openai").get("id")
        except ProviderError as exc:
            exc.outcome_unknown = False  # type: ignore[attr-defined]  # an upload alone starts nothing
            raise
        if not file_id:
            raise ProviderError("OpenAI Batch file upload returned no id")
        return batch_id_of(urlopen_json(self._request(OPENAI_BATCHES_URL, "POST", {
            "input_file_id": file_id,
            "endpoint": "/v1/chat/completions",
            "completion_window": "24h",
            "metadata": {_TAG: tag},
        }), 60, "openai", resend=False), "OpenAI")

    def status(self, batch_id: str) -> BatchStatus:
        body = urlopen_json(self._request(f"{OPENAI_BATCHES_URL}/{batch_id}"), 60, "openai")
        state = str(body.get("status") or "waiting")
        if state == "failed":
            return BatchStatus("failed", json.dumps(body.get("errors") or state)[:300], body)
        # An expired or cancelled batch still has the answers that were ready, and they are billed.
        ended = state in {"completed", "expired", "cancelled"}
        return BatchStatus("ended" if ended else "running", state, body)

    def rows(self, batch_id: str, status: BatchStatus) -> list[BatchRow]:
        out = []
        for file_id in (status.raw.get("output_file_id"), status.raw.get("error_file_id")):
            if not file_id:
                continue
            for row in fetch_jsonl(self._request(f"{OPENAI_FILES_URL}/{file_id}/content"), "OpenAI"):
                body = (row.get("response") or {}).get("body")
                body = body if isinstance(body, dict) else {}
                item = BatchRow(str(row.get("custom_id") or ""), usage=_usage_dict("openai", body.get("usage")))
                if row.get("error"):
                    item.error = str(row["error"])
                else:
                    try:
                        item.text = _choice_text("openai", body)
                    except ProviderError as exc:
                        item.error = str(exc)
                out.append(item)
        return out

    def recent(self) -> list[dict]:
        rows = urlopen_json(self._request(f"{OPENAI_BATCHES_URL}?limit=100"), 60, "openai").get("data") or []
        return [{"id": r["id"], "created": float(r.get("created_at") or 0), "count": None,
                 "tag": (r.get("metadata") or {}).get(_TAG)} for r in rows]

    def cancel(self, batch_id: str) -> None:
        best_effort_cancel(self._request(f"{OPENAI_BATCHES_URL}/{batch_id}/cancel", "POST"))


class OpenAICompatibleProvider(Provider):
    def __init__(
        self,
        *,
        kind: str,
        api_key: str | None = None,
        env_var: str,
        url: str,
        default_model: str,
        reasoning: bool = False,
        disable_thinking: bool = False,
        api_key_env: str | None = None,
    ) -> None:
        self.kind = kind
        self.api_key_env = api_key_env
        if api_key is None:
            self.api_key = resolve_api_key(env_var, api_key_env).strip()
        else:
            self.api_key = api_key.strip()
        self.env_var = " or ".join(candidate_vars(env_var, api_key_env))
        self.url = url
        self.default_model = default_model
        self.reasoning = reasoning
        self.disable_thinking = disable_thinking
        self.last_usage: dict | None = None

    def __repr__(self) -> str:
        return (
            f"OpenAICompatibleProvider(kind={self.kind!r}, api_key='***', "
            f"default_model={self.default_model!r})"
        )

    def _auth_headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

    def _chat_payload(self, request: CompletionRequest) -> dict:
        model = request.model or self.default_model
        messages: list[dict] = []
        system_text = (request.system or "").strip()
        if not system_text and request.schema is not None:
            system_text = "Respond with ONLY the requested JSON. No markdown fences."
        if system_text:
            # Stable system message first → automatic prefix cache (OpenAI / DeepSeek).
            messages.append({"role": "system", "content": system_text})
        messages.append({"role": "user", "content": request.prompt})
        payload: dict = {"model": model, "messages": messages}
        # OpenAI optional cache key keeps routing sticky for long runs.
        cache_key = request.options.get("prompt_cache_key")
        if cache_key and self.kind == "openai":
            payload["prompt_cache_key"] = str(cache_key)
        temp = request.options.get("temperature")
        if temp is not None:
            payload["temperature"] = float(temp)
        if self.reasoning:
            payload["reasoning_effort"] = "low"
        # DeepSeek JSON MT: disable thinking (plan + vendor translation guides).
        if self.disable_thinking:
            payload["thinking"] = {"type": "disabled"}
        max_tokens = request.options.get("max_tokens")
        if max_tokens is not None:
            payload["max_tokens"] = int(max_tokens)
        else:
            payload["max_tokens"] = 4096
        return payload

    def complete(self, request: CompletionRequest) -> str:
        if not self.api_key:
            raise ProviderError(
                f"{self.kind} API key missing — set {self.env_var} in the environment"
            )
        self.last_usage = None
        payload = self._chat_payload(request)
        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers=self._auth_headers(),
            method="POST",
        )
        body = urlopen_json(req, request.timeout_s, self.kind)
        self.last_usage = _usage_dict(self.kind, body.get("usage"))
        return _choice_text(self.kind, body)

    def complete_many(self, requests: list[CompletionRequest]) -> list[str]:
        """OpenAI Batch API when kind=openai and N≥2; else sequential.

        DeepSeek has no Batch API — lean on prefix cache + off-peak scheduling.
        """
        if not requests:
            return []
        if not self.batch_api or len(requests) == 1:
            return [self.complete(r) for r in requests]
        if not self.api_key:
            raise ProviderError(
                f"{self.kind} API key missing — set {self.env_var} in the environment"
            )
        self.last_usage = None
        payloads = [self._chat_payload(r) for r in requests]
        try:
            texts, self.last_usage = run_batch(self.batch_service(), requests, payloads, journal=self.batch_journal)
        except PartialBatchError as exc:
            self.last_usage = exc.usage  # type: ignore[attr-defined]
            raise
        return texts

    @property
    def batch_api(self) -> bool:  # type: ignore[override]
        """Only OpenAI's own address: a custom one must not see its texts sent to OpenAI (code health B5)."""
        return self.kind == "openai" and self.url == OPENAI_URL

    def batch_service(self) -> _OpenAIBatches:
        return _OpenAIBatches(self.api_key)

    def health_check(self) -> bool:
        return bool(self.api_key)
