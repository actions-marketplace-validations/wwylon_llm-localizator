"""Every setting of ``.llm-localize.toml`` and its type, in one table (code health step 7, E7).

``check_types`` runs once, before any section is read, so a wrong type is one clear message and never a Python
error or a silent surprise (``domain = 5``, ``[prompt]`` written as ``prompt = "x"``). ``OWN`` marks a setting whose
reader checks more than the type (a range, a choice, a list of texts) and words its own message.
"""

from __future__ import annotations

import math
from pathlib import Path

from .config import ConfigError, ProviderConfig

__all__ = ["ROWS", "SECTIONS", "check_types", "read_float", "read_int", "read_number", "reject_unknown"]

OWN = "checked by its reader"
TEXT = "text in quotes"
TEXTS = "text in quotes or a list of texts"
TEXT_OR_NUMBER = "text in quotes or a number"
NUMBER = "a number"
TABLE = "a table"

_PROVIDER = {
    "kind": TEXT, "url": TEXT, "keep_alive": TEXT_OR_NUMBER, "options": TABLE, "timeout_batch_s": NUMBER,
    "timeout_single_s": NUMBER, "timeout_shorten_s": NUMBER, "model_path": TEXT, "api_key_env": TEXT,
}
assert set(_PROVIDER) == set(ProviderConfig.__dataclass_fields__)

SECTIONS: dict[str, dict[str, str]] = {
    "project": {"data_home": OWN, "display_name": OWN, "name": TEXT, "source_locale": TEXT},
    "catalog": {
        "allow_lossy_writes": OWN, "format": TEXT, "namespaces": TEXTS, "path": TEXT, "skip_keys": OWN,
        "skip_namespaces": OWN, "source_branch": TEXT, "standard": TEXT,
    },
    "locales": {
        "asap": OWN, "fallbacks": TABLE, "frozen": OWN, "length_sensitive": OWN, "models": OWN, "pivots": TABLE,
        "prompt_family": TABLE, "providers": TABLE, "roles": OWN, "targets": OWN,
    },
    "provider": _PROVIDER,
    "prompt": {
        "audience": OWN, "catalogue_semantic": OWN, "context_dir": TEXT, "description": OWN, "domain": TEXT,
        "examples_file": TEXT, "family": OWN, "glossary": TEXT, "glossary_conflict": OWN, "glossary_domains": OWN,
        "glossary_shared": TEXTS, "localize": OWN, "models": OWN, "register": TEXT, "style_preset": OWN,
        "style_presets": OWN, "styles": OWN, "tm_dir": TEXT, "tm_semantic": OWN, "tm_shared": TEXTS, "tm_write": TEXT,
        "ui_context": OWN,
    },
    "state": {"dir": TEXT, "flags": TEXT, "history": TEXT, "scores": TEXT},
    "scan": {
        "adapter": TEXT, "content_globs": OWN, "directive_aliases": OWN, "exclude": OWN, "out_dir": TEXT,
        "routing_note": TEXT, "server_dirs": OWN, "src_dirs": OWN, "surfaces": OWN, "t_functions": OWN, "unskip": OWN,
        "unused_allow": OWN,
    },
    "documents": {"dir": TEXT, "model": TEXT, "state_dir": TEXT},
    "quality": {
        "band_approve": OWN, "band_flag": OWN, "band_retranslate": OWN, "bt_batch_size": OWN,
        "bt_cloud_batch_size": OWN, "bt_workers": OWN, "catalogue_semantic": OWN, "defer_scoring": OWN,
        "high_risk_patterns": OWN, "improve_limit": OWN, "improve_model": TEXT, "improve_multi_sample": OWN,
        "improve_reject_cooldown_hours": OWN, "improve_skip_rejected": OWN, "judge_model": TEXT, "judge_risky": OWN,
        "length_sensitive": OWN, "multi_sample": OWN, "score_model": TEXT, "score_provider": TEXT, "threshold": OWN,
        "thresholds": OWN, "tiers": OWN, "tm_semantic": OWN, "vision_model": TEXT, "write_floor": OWN,
    },
    "budget": {
        "cloud_batch": OWN, "mode": OWN, "monthly_usd": OWN, "output_expansion": OWN, "rates": OWN, "run_usd": OWN,
        "thinking_tokens": OWN,
    },
    "gather": {"auto_stub": OWN},
    "translate": {
        "approach": OWN, "batch_size": OWN, "cloud_batch_size": OWN, "enabled": OWN, "history_compact_every": OWN,
        "max_consecutive_rejects": OWN, "min_keys": OWN, "short_batch": OWN, "soft_retry": OWN,
    },
    "visual": {"findings_path": TEXT},
    "web": {
        "accounts": OWN, "docs_url": TEXT, "overlay_edit": OWN, "profile": OWN, "qa_locales": OWN,
        "refresh_command": TEXT, "runtime_path": TEXT,
    },
    "privacy": {"allow_cloud": OWN, "local_only": OWN},
    "notify": {"format": TEXT, "webhook": TEXT},
    "tasks": {"contribute_in_tasks_only": OWN},
    "delivery": {"require": TEXT},
    "review": {"escalate_after_days": OWN, "require_approval_for": OWN, "sample_percent": OWN},
    "apply": {"mode": TEXT},
    "source_policy": {"decisions_in": TEXT, "source_edits": TEXT, "target_branch": TEXT},
    "bridge": {"locale": TEXT, "mode": TEXT, "model": TEXT, "store": OWN},
    "git_host": {"base": TEXT, "branch_prefix": TEXT, "enabled": OWN, "kind": TEXT, "remote": TEXT},
}

#: Tables with one row per name (``[locales.roles.pl]``, ``[budget.rates.my-model]``): the settings of a row.
ROWS: dict[tuple[str, ...], dict[str, str]] = {
    ("providers",): {**_PROVIDER, "name": TEXT},
    ("collections",): {"dir": TEXT, "format": TEXT, "kind": OWN},
    ("locales", "roles"): {"judge": TEXT, "prefer_secondary": OWN, "primary": TEXT, "secondary": TEXT},
    ("budget", "rates"): {
        "input": NUMBER, "long_after_tokens": NUMBER, "long_input": NUMBER, "long_output": NUMBER, "output": NUMBER,
        "thinking": OWN, "usd_per_million_chars": NUMBER,
    },
}


def reject_unknown(section: str, values: object, known: set[str], path: Path) -> None:
    if not isinstance(values, dict):
        raise ConfigError(f"{path}: [{section}] must be a table")
    unknown = set(values) - known
    if unknown:
        raise ConfigError(
            f"{path}: unknown [{section}] field(s): {', '.join(sorted(unknown))}"
        )


def read_number(label: str, raw: object, path: Path, section: str) -> float:
    """A finite TOML number; a quoted number is accepted, as before."""
    try:
        if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
            raise ValueError
        value = float(raw)
        if not math.isfinite(value):
            raise ValueError
    except ValueError:
        raise ConfigError(f"{path}: [{section}] {label} must be a number, not {raw!r}") from None
    return value


def read_float(label: str, raw: object, default: float, path: Path, section: str) -> float:
    return default if raw is None else read_number(label, raw, path, section)


def read_int(label: str, raw: object, default: int, path: Path, section: str) -> int:
    if raw is None:
        return default
    value = read_number(label, raw, path, section)
    if value != int(value):
        raise ConfigError(f"{path}: [{section}] {label} must be a whole number, not {raw!r}")
    return int(value)


def _fits(kind: str, value: object) -> bool:
    text, number = isinstance(value, str), isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == TEXT:
        return text
    if kind == TEXTS:
        return text or isinstance(value, list) and all(isinstance(v, str) for v in value)
    if kind == TEXT_OR_NUMBER:
        return text or number
    if kind == NUMBER:
        return number
    if kind == TABLE:
        return isinstance(value, dict)
    return True


def _check(section: str, values: object, fields: dict[str, str], path: Path) -> None:
    reject_unknown(section, values, set(fields), path)
    for key, value in dict(values).items():  # type: ignore[call-overload]
        if not _fits(fields[key], value):
            raise ConfigError(f"{path}: [{section}] {key} must be {fields[key]}, not {value!r}")


def check_types(raw: dict, path: Path) -> None:
    """Refuse a section that is not a table, an unknown setting, and a setting of the wrong type."""
    for section, fields in SECTIONS.items():
        if section in raw:
            _check(section, raw[section], fields, path)
    for place, fields in ROWS.items():
        table: object = raw
        for part in place:
            table = table.get(part, {}) if isinstance(table, dict) else table
        name = ".".join(place)
        if not isinstance(table, dict):
            raise ConfigError(f"{path}: [{name}] must be a table")
        for row, values in table.items():
            _check(f"{name}.{row}", values, fields, path)
    for locale, provider in raw.get("locales", {}).get("providers", {}).items():
        if not isinstance(provider, str):
            raise ConfigError(f"{path}: [locales.providers] {locale} must be {TEXT}, not {provider!r}")
