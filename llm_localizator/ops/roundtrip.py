"""``check-roundtrip``: does saving a message file keep everything in it? (ADR-194)

Read-only. Each file is loaded and saved into a temporary copy, see :mod:`llm_localizator.catalog.roundtrip`.
Also names texts a format carries but the engine does not translate, and Czech and Slovak plurals that a version
before 0.6.13 may have written with the wrong third form.
"""

from __future__ import annotations

from ..catalog import catalog_for, resolve_format, state_key
from ..catalog.history import HistoryStore
from ..catalog.roundtrip import lost_on_save
from ..core.plurals import parse_icu_plural
from .types import OpResult

__all__ = ["op_check_roundtrip", "wrong_third_forms"]

_SHOWN = 5


def wrong_third_forms(cfg, catalog=None) -> list[str]:
    """Keys whose third plural slot holds the fraction form ("many") instead of the one for 5 and more.

    Only gettext and Qt files in Czech and Slovak are affected. The file alone does not show the mistake: the proof is
    the original text in the edit history, which still has both forms.
    """
    if resolve_format(cfg.catalog_format) not in ("po", "qt-ts"):
        return []
    catalog = catalog or catalog_for(cfg)
    history = HistoryStore(cfg.history_root())
    found: list[str] = []
    for locale in catalog.locales_present():
        if locale.partition("-")[0] not in ("cs", "sk"):
            continue
        latest = history.latest_by_key(locale)
        for ns in catalog.namespaces():
            for key, text in catalog.load(locale, ns).items():
                now = parse_icu_plural(text)
                event = latest.get(state_key(ns, key)) if now is not None else None
                meant = parse_icu_plural(event.next) if event is not None else None
                if meant is None or now is None:
                    continue
                many, other = meant.branches.get("many"), meant.branches.get("other")
                if many and other and many != other and now.branches.get("other") == many:
                    found.append(f"{locale}\t{state_key(ns, key)}")
    return found


def op_check_roundtrip(cfg) -> OpResult:
    catalog = catalog_for(cfg)
    lines: list[str] = []
    lossy: list[dict] = []
    errors: list[dict] = []
    files = 0
    done: set = set()
    skipped_keys = getattr(catalog, "skipped_keys", None)
    for ns in catalog.namespaces():
        for locale in [cfg.source_locale, *catalog.locales_present()]:
            path = catalog.path_for(locale, ns)
            if not path.is_file():
                continue
            name = path.relative_to(cfg.root).as_posix() if path.is_relative_to(cfg.root) else str(path)
            files += path not in done
            done.add(path)
            try:
                lost = lost_on_save(catalog, locale, ns)
            except (ValueError, OSError) as exc:
                errors.append({"file": name, "locale": locale, "error": str(exc)})
                lines.append(f"error\t{name}\t{exc}")
                continue
            if lost:
                lossy.append({"file": name, "locale": locale, "lost": lost})
                more = f" (+{len(lost) - _SHOWN} more)" if len(lost) > _SHOWN else ""
                lines.append(f"loses\t{name}\t{len(lost)} item(s){more}")
                lines += [f"  - {item[:160]}" for item in lost[:_SHOWN]]
            if callable(skipped_keys) and (skipped := skipped_keys(locale, ns)):
                lines.append(f"info\t{name}\t{len(skipped)} entry(ies) kept but not translated: "
                             + ", ".join(skipped[:_SHOWN]))
    plurals = wrong_third_forms(cfg, catalog) if not errors else []
    lines += [f"plural\t{row}\tthe third form is the one for fractions; translate this text again" for row in plurals]
    ok = not (lossy or errors or plurals)
    parts = [f"{files} file(s) checked"]
    if lossy:
        parts.append(f"{len(lossy)} would lose content when saved")
    if errors:
        parts.append(f"{len(errors)} could not be checked")
    if plurals:
        parts.append(f"{len(plurals)} plural(s) with a wrong third form")
    if ok:
        parts.append("saving keeps everything")
    return OpResult(ok=ok, command="check-roundtrip", exit_code=0 if ok else 1, summary="; ".join(parts), lines=lines,
                    data={"files": files, "lossy": lossy, "errors": errors, "wrong_plurals": plurals})
