"""Cross-section checks on a parsed :class:`ProjectConfig` (formats, locale sets, pivots, local-only).

Split out of ``config_load.py`` (code health phase 4); ``config_load`` re-exports these names.
"""

from __future__ import annotations

from pathlib import Path

from .config import ConfigError, ProjectConfig

__all__ = ["_check_local_only", "_is_loopback_url", "_validate_config"]


def _is_loopback_url(url: str) -> bool:
    import ipaddress
    from urllib.parse import urlparse

    host = (urlparse(url if "//" in url else f"//{url}").hostname or "").strip("[]").lower()
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _check_local_only(cfg: "ProjectConfig", path: Path) -> None:
    """``[privacy] local_only`` (C-023, ADR-69): nothing may leave this machine."""
    from ..catalog.cloud_cost import CLOUD_KINDS

    if cfg.allow_cloud:
        raise ConfigError(
            f"{path}: [privacy] local_only = true contradicts allow_cloud = true; set one"
        )
    endpoints = [("[provider]", cfg.provider.kind, cfg.provider.url)]
    endpoints += [
        (f"[providers.{pid}]", entry.kind, entry.url) for pid, entry in cfg.providers.items()
    ]
    for label, kind, url in endpoints:
        kind = (kind or "").strip().lower()
        if kind in CLOUD_KINDS:
            raise ConfigError(
                f"{path}: {label} uses cloud provider {kind!r}, which [privacy] local_only forbids"
            )
        if kind in ("ollama",) and url and not _is_loopback_url(url):
            raise ConfigError(
                f"{path}: {label} url {url!r} is not on this machine; [privacy] local_only "
                "allows only localhost endpoints"
            )
    if cfg.notify_webhook and not _is_loopback_url(cfg.notify_webhook):
        raise ConfigError(
            f"{path}: [notify] webhook leaves this machine; [privacy] local_only forbids it"
        )


def _validate_config(cfg: ProjectConfig, path: Path) -> None:
    """Cross-section rules checked once the whole config is parsed (formats, locale sets, pivots, fallbacks)."""
    if cfg.local_only:
        _check_local_only(cfg, path)
    from ..providers.preflight import model_fit_errors

    misfits = model_fit_errors(cfg)
    if misfits:
        raise ConfigError(f"{path}: model does not fit its provider:\n  " + "\n  ".join(misfits))

    # Validate the format name here rather than at first use, so a typo fails
    # immediately with the list of alternatives instead of deep inside a run.
    from ..catalog import KNOWN_FORMATS

    if cfg.catalog_format not in KNOWN_FORMATS:
        raise ConfigError(
            f"{path}: unknown [catalog] format {cfg.catalog_format!r}. "
            f"Known formats: {', '.join(KNOWN_FORMATS)}"
        )
    from ..catalog import resolve_format
    from ..core.languages import standard_allowed, standard_ids

    resolved_format = resolve_format(cfg.catalog_format)
    if not standard_allowed(resolved_format, cfg.catalog_standard):
        raise ConfigError(
            f"{path}: [catalog] standard {cfg.catalog_standard!r} is not allowed "
            f"for format {cfg.catalog_format!r}. "
            f"Known standards: {', '.join(standard_ids())}"
        )

    if "{locale}" not in cfg.catalog_path:
        raise ConfigError(f"{path}: [catalog] path must contain a {{locale}} placeholder")
    if cfg.source_locale in cfg.targets:
        raise ConfigError(
            f"{path}: source locale {cfg.source_locale!r} must not also be a target"
        )
    unknown_frozen = [loc for loc in cfg.frozen if loc not in cfg.targets]
    if unknown_frozen:
        raise ConfigError(
            f"{path}: [locales] frozen must be a subset of targets; "
            f"unknown: {', '.join(unknown_frozen)}"
        )
    unknown_asap = [loc for loc in cfg.asap if loc not in cfg.targets]
    if unknown_asap:
        raise ConfigError(
            f"{path}: [locales] asap must be a subset of targets; "
            f"unknown: {', '.join(unknown_asap)}"
        )
    both = sorted(set(cfg.asap) & set(cfg.frozen))
    if both:
        raise ConfigError(
            f"{path}: [locales] asap and frozen are mutually exclusive; "
            f"overlap: {', '.join(both)}"
        )
    if cfg.frozen and not cfg.active_targets():
        raise ConfigError(
            f"{path}: [locales] frozen covers every target; leave at least one active"
        )
    for variant, reference in cfg.pivots.items():
        if reference not in cfg.targets and reference != cfg.source_locale:
            raise ConfigError(
                f"{path}: pivot {variant!r} references {reference!r}, "
                "which is neither a target locale nor the source locale"
            )
    if cfg.bridge_mode != "none":
        if cfg.bridge_locale != cfg.source_locale and cfg.bridge_locale not in cfg.targets:
            raise ConfigError(
                f"{path}: [bridge] locale {cfg.bridge_locale!r} must be a target "
                "locale (or the source locale)"
            )
        if not cfg.bridge_store and cfg.bridge_locale != cfg.source_locale:
            raise ConfigError(
                f"{path}: [bridge] store = false is only valid when the bridge "
                "locale is the source locale; a target locale is always stored"
            )
        if cfg.bridge_locale in cfg.pivots:
            raise ConfigError(
                f"{path}: bridge locale {cfg.bridge_locale!r} cannot itself have a pivot"
            )
    for variant, reference in cfg.fallbacks.items():
        if variant not in cfg.targets:
            raise ConfigError(
                f"{path}: fallback {variant!r} is not a target locale"
            )
        if reference == variant:
            raise ConfigError(
                f"{path}: fallback {variant!r} cannot point at itself"
            )
        if reference not in cfg.targets and reference != cfg.source_locale:
            raise ConfigError(
                f"{path}: fallback {variant!r} references {reference!r}, "
                "which is neither a target locale nor the source locale"
            )
    for start in cfg.fallbacks:
        walked: set[str] = set()
        current = start
        while current in cfg.fallbacks:
            if current in walked:
                raise ConfigError(
                    f"{path}: [locales.fallbacks] cycle includes {start!r}"
                )
            walked.add(current)
            current = cfg.fallbacks[current]
    unknown_roles = [loc for loc in cfg.roles if loc not in cfg.targets]
    if unknown_roles:
        raise ConfigError(
            f"{path}: [locales.roles] keys must be target locales; "
            f"unknown: {', '.join(sorted(unknown_roles))}"
        )
    unknown_thresholds = [loc for loc in cfg.quality_thresholds if loc not in cfg.targets]
    if unknown_thresholds:
        raise ConfigError(
            f"{path}: [quality.thresholds] keys must be target locales; "
            f"unknown: {', '.join(sorted(unknown_thresholds))}"
        )
    if cfg.glossary_path is not None and cfg.glossary_path.exists():
        from .context import load_glossary

        try:
            load_glossary(cfg.glossary_path)
        except (OSError, ValueError) as exc:
            raise ConfigError(f"{path}: glossary {cfg.glossary_path}: {exc}") from exc
