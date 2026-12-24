"""The one reader of request bodies (code health step 7, E10): every handler gets the same types.

A page, a script and an agent send the same field in different shapes: ``"de"`` or ``["de"]``, ``"false"`` or
``false``, ``"20"`` or ``20``. Handlers used to convert them one by one, and the ones that forgot read ``"de"`` as
the languages ``d`` and ``e`` or ``"false"`` as yes. A value that cannot be converted is a :class:`FieldError`
(HTTP 400), never a guess.
"""

from __future__ import annotations

from dataclasses import fields, is_dataclass

from . import types as _types

__all__ = ["FieldError", "read_body", "read_list"]


class FieldError(ValueError):
    """A request field with the wrong type. ``dispatch_op`` turns it into an error result (HTTP 400), not a 500."""


_LISTS = frozenset({"locales", "namespaces", "keys", "tags", "models", "reasons", "steps", "pages", "targets",
                    "names", "assign"})
_INTS = frozenset({"limit", "review_limit", "batch_size", "budget_tokens", "file_count", "k", "max_hits", "min_locales",
                   "min_occurrences", "quality", "step", "findings_limit", "last", "purge_machine_older_than",
                   "port", "web_port"})
_NUMBERS = frozenset({"threshold", "below_score", "length_factor", "min_similarity", "vram"})

#: Fields that mean something else for one command.
_NOT_A_LIST = {"metrics": frozenset({"models"})}
_EXTRA_FLAGS = {"metrics": frozenset({"models"}), "concordance": frozenset({"source", "target"})}

#: Commands about one language: ``locales`` with one entry stands for ``locale``. Set here, before the permission
#: checks, so the check and the handler read the same language.
_ONE_LOCALE = frozenset({"apply_near", "compare", "draft", "find_replace", "source_diff", "suggest"})


def _flag_names() -> frozenset[str]:
    """Every field that is a yes/no in all request types, and the few that handlers read without a request type.

    ``write``, ``repair`` and ``translate`` are left out on purpose: they start work that changes files, and their
    handlers accept only a real ``true``.
    """
    seen: dict[str, bool] = {}
    for cls in vars(_types).values():
        if isinstance(cls, type) and is_dataclass(cls):
            for f in fields(cls):
                seen[f.name] = seen.get(f.name, True) and str(f.type) == "bool"
    return frozenset(n for n, flag in seen.items() if flag) - {"write", "repair", "translate"} | {
        "accept_unbenchmarked", "accept_unverified", "gpu_busy", "no_serve", "no_source", "no_target", "skip_crawl",
        "skip_ollama", "skip_static", "changed_only"}


_FLAGS = _flag_names()
_YES = frozenset({"1", "true", "yes", "on"})
_NO = frozenset({"0", "false", "no", "off", ""})


def read_list(name: str, value) -> list[str] | None:
    """``"a, b"`` or ``["a", "b"]``. Blank text means "not given"; an empty list stays empty (it can mean "none").

    Only text is split at commas: an entry of a list may contain one (a key can be a sentence).
    """
    if value is None:
        return None
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()] or None
    if not isinstance(value, (list, tuple)) or any(isinstance(v, (dict, list, tuple)) for v in value):
        raise FieldError(f"{name} must be a list of texts")
    return [str(v).strip() for v in value if v is not None and str(v).strip()]


def _flag(name: str, value):
    if not isinstance(value, str):
        return value
    text = value.strip().lower()
    if text in _YES or text in _NO:
        return text in _YES
    raise FieldError(f"{name} must be true or false, not {value!r}")


def _number(name: str, value, kind: type):
    if value is None or isinstance(value, str) and not value.strip():
        return None
    what = "a whole number" if kind is int else "a number"
    if isinstance(value, bool):
        raise FieldError(f"{name} must be {what}")
    if kind is int and isinstance(value, float) and value.is_integer():
        return int(value)
    try:
        return kind(str(value).strip())
    except ValueError:
        raise FieldError(f"{name} must be {what}, not {value!r}") from None


def read_body(command: str, body: dict) -> dict:
    """A copy of *body* with every known field in its own type. Reading it twice gives the same result."""
    command = command.replace("-", "_").removeprefix("run_")
    flags = _FLAGS | _EXTRA_FLAGS.get(command, frozenset())
    lists = _LISTS - _NOT_A_LIST.get(command, frozenset())
    out = dict(body)
    for name, value in body.items():
        if name in flags:
            out[name] = _flag(name, value)
        elif name in lists:
            if name == "assign" and isinstance(value, dict):
                value = [f"{k}={v}" for k, v in value.items()]
            out[name] = read_list(name, value)
        elif name in _INTS:
            out[name] = _number(name, value, int)
        elif name in _NUMBERS:
            out[name] = _number(name, value, float)
    if command in _ONE_LOCALE and not out.get("locale") and out.get("locales"):
        out["locale"] = out["locales"][0]
    return out
