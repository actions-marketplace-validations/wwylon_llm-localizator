"""Work manifest: an inspectable list of what a translate run would do.

``sync --diff`` writes it, ``translate --manifest`` reads it. It is a plain JSON
file, so a CI job can attach it to a pull request. It never touches the catalogue.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from ..catalog import Catalog, StateStore
from ..catalog.io import atomic_write_text
from ..catalog.state import src_hash, state_key
from ..projects import ProjectConfig
from .decide import DUE
from .translate import collect_work
from .translate_work import iter_decisions
from ..catalog.io import read_json

__all__ = [
    "MANIFEST_NAME", "Plan", "build_manifest", "manifest_path", "only_keys_from", "read_plan", "save_preview",
    "write_manifest",
]

MANIFEST_NAME = "work_manifest.json"


def manifest_path(cfg: ProjectConfig) -> Path:
    return cfg.state_root() / MANIFEST_NAME


def build_manifest(
    cfg: ProjectConfig,
    catalog: Catalog,
    state: StateStore,
    *,
    locales: list[str],
    namespaces: list[str],
    work: list | None = None,
) -> dict:
    """Added, changed and removed keys, each with the locales that need work.

    ``work`` is the ``collect_work(force=False)`` list for the same scope when the
    caller already has it (sync), so the catalogue is scanned once.
    """
    if work is None:
        work = collect_work(cfg, catalog, state, locales=locales, namespaces=namespaces, force=False)
    added: dict[tuple[str, str], dict] = {}
    changed: dict[tuple[str, str], dict] = {}
    for item in work:
        entry = state.entry(item.locale, item.namespace, item.key) or {}
        ident = (item.namespace, item.key)
        if item.status == "stale":
            row = changed.setdefault(ident, {
                "namespace": item.namespace, "key": item.key,
                "old": entry.get("src_text") or "", "new": item.source, "sha": src_hash(item.source), "locales": [],
            })
        else:
            row = added.setdefault(ident, {
                "namespace": item.namespace, "key": item.key,
                "source": item.source, "sha": src_hash(item.source), "locales": [],
            })
        row["locales"].append(item.locale)

    removed: dict[tuple[str, str], dict] = {}
    total = 0
    for ns in namespaces:
        source = catalog.load(cfg.source_locale, ns)
        total += len(source)
        for locale in locales:
            for key in catalog.load(locale, ns):
                if key not in source and not cfg.is_skipped(ns, key):
                    removed.setdefault((ns, key), {"namespace": ns, "key": key})
    touched = len({*added, *changed})
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "locales": list(locales),
        "added": sorted(added.values(), key=lambda r: (r["namespace"], r["key"])),
        "changed": sorted(changed.values(), key=lambda r: (r["namespace"], r["key"])),
        "removed": sorted(removed.values(), key=lambda r: (r["namespace"], r["key"])),
        "unchanged_count": max(0, total - touched),
    }


def write_manifest(cfg: ProjectConfig, manifest: dict, path: Path | None = None) -> Path:
    target = path or manifest_path(cfg)
    target.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(target, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return target


def _rows(data: dict):
    for section in ("added", "changed"):
        for row in data.get(section, []):
            for locale in row.get("locales", []):
                yield locale, state_key(row["namespace"], row["key"]), row


def only_keys_from(path: Path) -> dict[str, set[str]]:
    """The ``only_keys`` selector ``collect_work`` understands, from a manifest file."""
    out: dict[str, set[str]] = {}
    for locale, name, _row in _rows(read_json(path)):
        out.setdefault(locale, set()).add(name)
    return out


_KEEP = 50
_ID = re.compile(r"[0-9a-f]{12}")


def _previews(cfg: ProjectConfig) -> Path:
    return cfg.state_root() / "_previews"


def save_preview(cfg: ProjectConfig, plan: dict) -> str:
    """Keep *plan* under a short id; the oldest ones go when there are more than :data:`_KEEP`."""
    text = json.dumps(plan, ensure_ascii=False, indent=2) + "\n"
    name = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    folder = _previews(cfg)
    folder.mkdir(parents=True, exist_ok=True)
    atomic_write_text(folder / f"{name}.json", text)
    old = sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[_KEEP:]
    for path in old:
        path.unlink(missing_ok=True)
    return name


@dataclass
class Plan:
    """A saved work list, compared with the files as they are now."""

    only_keys: dict[str, set[str]] = field(default_factory=dict)
    texts: list[tuple[str, str, str, str]] = field(default_factory=list)  # locale, namespace, key, source
    force: bool = False
    locales: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)  # the source text is not the one that was planned
    done: list[str] = field(default_factory=list)  # nothing to do any more: translated, locked, approved, removed

    def messages(self) -> list[str]:
        out = []
        for names, words in ((self.changed, "the source text changed since the preview; run it again to include them"),
                             (self.done, "no longer waiting for a translation")):
            if names:
                more = f" and {len(names) - 10} more" if len(names) > 10 else ""
                out.append(f"left out {len(names)}: {words}: {', '.join(names[:10])}{more}")
        return out


def read_plan(
    cfg: ProjectConfig, catalog: Catalog, state: StateStore, *, path: str | None = None, preview: str | None = None,
    force: bool = False,
) -> Plan:
    """The texts of a manifest or preview that still are what was planned. ``ValueError`` when there is none."""
    if preview:
        if not _ID.fullmatch(preview):
            raise ValueError(f"{preview!r} is not a preview id")
        file = _previews(cfg) / f"{preview}.json"
        if not file.exists():
            raise ValueError(f"there is no preview {preview}; run `preview` again")
    else:
        file = Path(str(path))
    data = read_json(file)
    plan = Plan(force=force or data.get("force") is True, locales=list(data.get("locales") or []))
    planned: dict[tuple[str, str], str | None] = {
        (locale, name): row.get("sha") for locale, name, row in _rows(data)}
    locales = sorted({locale for locale, _name in planned})
    spaces = {row["namespace"] for _loc, _name, row in _rows(data)}
    for why, spot in iter_decisions(
        cfg, catalog, state, locales=locales, force=plan.force,
        namespaces=[ns for ns in cfg.namespaces_for(catalog) if ns in spaces],
    ):
        name = state_key(spot.namespace, spot.key)
        if (spot.locale, name) not in planned:
            continue
        sha = planned.pop((spot.locale, name))
        if sha and (not isinstance(spot.source, str) or src_hash(spot.source) != sha):
            plan.changed.append(f"{spot.locale}/{name}")
        elif why in DUE:
            plan.only_keys.setdefault(spot.locale, set()).add(name)
            plan.texts.append((spot.locale, spot.namespace, spot.key, spot.source))
        else:
            plan.done.append(f"{spot.locale}/{name}")
    plan.done += [f"{locale}/{name}" for locale, name in planned]
    return plan
