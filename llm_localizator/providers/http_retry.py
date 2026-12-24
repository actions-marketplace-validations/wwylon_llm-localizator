"""Shared HTTP retry for cloud providers (W-12 / F.7).

Retries only 429 and 5xx with capped exponential backoff. Other 4xx fail
once. Honours a sane Retry-After header. Ollama does not use this helper.
"""

from __future__ import annotations

import http.client
import json
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from .base import ProviderError

__all__ = [
    "DEFAULT_MAX_ATTEMPTS",
    "DEFAULT_MAX_DELAY_S",
    "is_retryable_http",
    "retry_after_delay",
    "urlopen_json",
]

DEFAULT_MAX_ATTEMPTS = 4
DEFAULT_BASE_DELAY_S = 1.0
DEFAULT_MAX_DELAY_S = 8.0

SleepFn = Callable[[float], None]
UrlOpenFn = Callable[..., Any]


def is_retryable_http(code: int) -> bool:
    """True for 429 and 5xx only."""
    return code == 429 or 500 <= code <= 599


def retry_after_delay(headers: Any, fallback: float, *, max_delay: float = DEFAULT_MAX_DELAY_S) -> float:
    """Parse Retry-After (seconds). Invalid or missing → *fallback*, capped."""
    raw = None
    if headers is not None:
        try:
            raw = headers.get("Retry-After")
        except Exception:  # noqa: BLE001
            raw = None
    if raw is None or raw == "":
        return min(max(fallback, 0.0), max_delay)
    try:
        seconds = float(str(raw).strip())
    except (TypeError, ValueError):
        return min(max(fallback, 0.0), max_delay)
    if seconds < 0:
        return min(max(fallback, 0.0), max_delay)
    return min(seconds, max_delay)


def _error_detail(exc: urllib.error.HTTPError) -> str:
    try:
        return exc.read().decode("utf-8", errors="replace")[:400]
    except (OSError, http.client.HTTPException):
        return ""


#: 5xx answers that say the request was not taken on: safe to send again.
_NOT_STARTED = frozenset({503, 529})

_BILLING = threading.local()


def take_possibly_billed() -> int:
    """Attempts of this thread's last ``urlopen_json`` call that were sent but returned no usable answer.

    Timeouts and broken connections after sending count (the provider may have billed them); HTTP 4xx and
    "cannot connect" do not. Reading resets the count (code health P0).
    """
    n = int(getattr(_BILLING, "possibly_billed", 0) or 0)
    _BILLING.possibly_billed = 0
    return n


def urlopen_json(
    req: urllib.request.Request,
    timeout_s: float | int,
    kind: str,
    *,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    base_delay_s: float = DEFAULT_BASE_DELAY_S,
    max_delay_s: float = DEFAULT_MAX_DELAY_S,
    sleep: SleepFn = time.sleep,
    urlopen: UrlOpenFn | None = None,
    resend: bool = True,
) -> dict:
    """POST/GET *req* and return parsed JSON, with cloud retry policy.

    ``resend=False`` is for a request that must not run twice (creating a batch): when it was sent and the answer is
    lost, the error carries ``outcome_unknown = True`` instead of a second try.
    """
    opener = urlopen or urllib.request.urlopen
    attempts = max(1, int(max_attempts))
    delay = float(base_delay_s)
    last_error: ProviderError | None = None
    _BILLING.possibly_billed = 0
    for attempt in range(attempts):
        try:
            with opener(req, timeout=timeout_s) as response:
                body = json.loads(response.read())
                if not isinstance(body, dict):
                    raise ValueError("the answer is not a JSON object")
                return body
        except urllib.error.HTTPError as exc:
            detail = _error_detail(exc)
            last_error = ProviderError(f"{kind} HTTP {exc.code}: {detail}")
            # Attach code for callers that special-case 400 (DeepL formality).
            last_error.http_code = exc.code  # type: ignore[attr-defined]
            last_error.http_detail = detail  # type: ignore[attr-defined]
            if not resend and exc.code >= 500 and exc.code not in _NOT_STARTED:
                last_error.outcome_unknown = True  # type: ignore[attr-defined]
                raise last_error from exc
            if not is_retryable_http(exc.code) or attempt >= attempts - 1:
                raise last_error from exc
            wait = retry_after_delay(exc.headers, delay, max_delay=max_delay_s)
            sleep(wait)
            delay = min(delay * 2, max_delay_s)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            # Transient network failure: retried like a 5xx, then reported.
            if isinstance(exc, urllib.error.URLError):
                last_error = ProviderError(f"{kind} unreachable: {exc}")  # never reached the API: not billed
            else:
                # Sent, then timed out or cut off: the provider may have billed it with no usage returned.
                _BILLING.possibly_billed += 1
                last_error = ProviderError(f"{kind} request failed: {exc}")
                if not resend:
                    last_error.outcome_unknown = True  # type: ignore[attr-defined]
                    raise last_error from exc
            if attempt >= attempts - 1:
                raise last_error from exc
            sleep(min(delay, max_delay_s))
            delay = min(delay * 2, max_delay_s)
        except (OSError, http.client.HTTPException, ValueError) as exc:
            # HTTPException: the body stopped half-way (IncompleteRead). ValueError: not JSON, or cut inside a letter.
            _BILLING.possibly_billed += 1  # a response started arriving, so the request was processed
            last_error = ProviderError(f"{kind} request failed: {exc}")
            last_error.outcome_unknown = True  # type: ignore[attr-defined]
            raise last_error from exc
    if last_error is not None:
        raise last_error
    raise ProviderError(f"{kind} request failed")
