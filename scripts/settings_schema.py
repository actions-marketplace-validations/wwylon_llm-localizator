"""Build ``llm_localizator/projects/settings.schema.json``: editor help for ``.llm-localize.toml`` (ADR-202).

Usage:
    python scripts/settings_schema.py            # say whether the file is current (exit 1 when not)
    python scripts/settings_schema.py --write    # write it

The settings and simple types come from ``projects/config_schema.py``, the choices from the code that checks them,
and the help texts from the tables in ``docs/configuration.md``. Only the settings its reader checks itself (``OWN``)
are described here.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from llm_localizator.catalog import KNOWN_FORMATS  # noqa: E402
from llm_localizator.core.workflow_rules import WORKFLOW_KEYS  # noqa: E402
from llm_localizator.ops.notify import NOTIFY_FORMATS  # noqa: E402
from llm_localizator.pipeline.prompts import PROMPT_FAMILIES  # noqa: E402
from llm_localizator.pipeline.text_types import TEXT_TYPES  # noqa: E402
from llm_localizator.projects import config_schema as types  # noqa: E402
from llm_localizator.projects.config import APPROACH_IDS, PLACE_POLICIES, STYLE_PRESETS  # noqa: E402
from llm_localizator.projects.config_load import _SURFACE_MODES, APPROVAL_STATUSES, TIERS  # noqa: E402
from llm_localizator.projects.qa_config import LOCALE_MODES, QA_KEYS  # noqa: E402

OUT = ROOT / "llm_localizator" / "projects" / "settings.schema.json"
DOC = ROOT / "docs" / "configuration.md"

TEXT = {"type": "string"}
FLAG = {"type": "boolean"}
NUMBER = {"type": "number"}
WHOLE = {"type": "integer"}
TEXTS = {"type": "array", "items": TEXT}
TEXT_OR_TEXTS = {"type": ["string", "array"], "items": TEXT}
TABLE = {"type": "object"}


def choice(values) -> dict:
    return {"type": "string", "enum": list(values)}


def each(value: dict) -> dict:
    """A table with free names, one ``value`` per name."""
    return {"type": "object", "additionalProperties": value}


def table(**fields: dict) -> dict:
    return {"type": "object", "properties": fields, "additionalProperties": False}


KINDS = {types.TEXT: TEXT, types.TEXTS: TEXT_OR_TEXTS, types.TEXT_OR_NUMBER: {"type": ["string", "number"]},
         types.NUMBER: NUMBER, types.TABLE: TABLE}

#: Settings whose type is not in the table of ``config_schema``, and closer descriptions of some that are.
OWN: dict[str, dict] = {
    **dict.fromkeys((
        "budget.cloud_batch", "catalog.allow_lossy_writes", "bridge.store", "gather.auto_stub", "git_host.enabled",
        "privacy.allow_cloud", "privacy.local_only", "prompt.catalogue_semantic", "prompt.tm_semantic",
        "prompt.ui_context", "quality.catalogue_semantic", "quality.defer_scoring", "quality.improve_skip_rejected",
        "quality.judge_risky", "quality.tm_semantic", "scan.directive_aliases", "tasks.contribute_in_tasks_only",
        "translate.enabled", "translate.short_batch", "translate.soft_retry", "web.accounts", "web.overlay_edit",
        "web.profile", "locales.roles.prefer_secondary", "budget.rates.thinking",
    ), FLAG),
    **dict.fromkeys((
        "catalog.skip_keys", "catalog.skip_namespaces", "locales.asap", "locales.frozen", "locales.length_sensitive",
        "locales.targets", "quality.high_risk_patterns", "quality.length_sensitive", "scan.content_globs",
        "scan.exclude", "scan.server_dirs", "scan.src_dirs", "scan.t_functions", "scan.unskip", "scan.unused_allow",
        "web.qa_locales",
    ), TEXTS),
    **dict.fromkeys((
        "budget.monthly_usd", "budget.output_expansion", "budget.run_usd", "quality.band_approve",
        "quality.band_flag", "quality.band_retranslate", "quality.threshold", "quality.write_floor",
    ), NUMBER),
    **dict.fromkeys((
        "budget.thinking_tokens", "quality.bt_batch_size", "quality.bt_cloud_batch_size", "quality.bt_workers",
        "quality.improve_limit", "quality.improve_multi_sample", "quality.improve_reject_cooldown_hours",
        "quality.multi_sample", "review.escalate_after_days", "translate.batch_size", "translate.cloud_batch_size",
        "translate.history_compact_every", "translate.max_consecutive_rejects", "translate.min_keys",
    ), WHOLE),
    "review.sample_percent": {"type": "integer", "minimum": 0, "maximum": 100},
    "review.require_approval_for": {"type": "array", "items": choice(APPROVAL_STATUSES)},
    "project.data_home": choice(("engine", "project")),
    "project.display_name": {"type": "string", "maxLength": 120},
    "catalog.format": choice(KNOWN_FORMATS),
    "locales.models": each(TEXT),
    "locales.providers": each(TEXT),
    "locales.pivots": each(TEXT),
    "locales.fallbacks": each(TEXT),
    "locales.prompt_family": each(choice(sorted(PROMPT_FAMILIES))),
    "prompt.audience": {"type": "string", "maxLength": 300},
    "prompt.description": {"type": "string", "maxLength": 2000},
    "prompt.family": choice(sorted(PROMPT_FAMILIES)),
    "prompt.glossary_conflict": choice(("own", "shared", "flag")),
    "prompt.glossary_domains": each(TEXT_OR_TEXTS),
    "prompt.localize": choice(("source", "target", "per-model")),
    "prompt.models": each(table(text=TEXT, localize=FLAG)),
    "prompt.style_preset": choice(("", *STYLE_PRESETS)),
    "prompt.style_presets": each(choice(STYLE_PRESETS)),
    "prompt.styles": each(table(register=choice(("", "informal", "formal")), notes={"type": "string", "maxLength": 500})),
    "quality.thresholds": each({"type": "number", "minimum": 0, "maximum": 1}),
    "quality.tiers": each(choice(TIERS)),
    "scan.surfaces": each({**table(paths={**TEXTS, "minItems": 1}, mode=choice(_SURFACE_MODES)), "required": ["paths"]}),
    "budget.mode": choice(("on_request", "dynamic")),
    "translate.approach": choice(("", *APPROACH_IDS)),
    "notify.format": choice(NOTIFY_FORMATS),
    "delivery.require": choice(("none", "verified", "reviewed")),
    "apply.mode": choice(("manual", "request", "auto")),
    "source_policy.source_edits": choice(("never", "patch", "agent-branch")),
    "source_policy.decisions_in": choice(("state", "code")),
    "git_host.kind": choice(("github",)),
    "bridge.mode": choice(("none", "en", "custom")),
    "collections.kind": choice(("remote",)),
}

_QA: dict[str, dict] = {
    "start": TEXT_OR_TEXTS, "pages": TEXT_OR_TEXTS, "layout_locales": TEXT_OR_TEXTS, "clicks": each(TEXT_OR_TEXTS),
    "wait_for": each(TEXT), "locale_mode": choice(LOCALE_MODES), "ready_timeout": NUMBER,
}
_WORKFLOW: dict[str, dict] = {"high": NUMBER, "low": NUMBER}

#: Sections that have their own reader.
SECTIONS: dict[str, dict] = {
    "engine": table(id=TEXT),
    "exclude": table(keys=TEXTS, source_regex=TEXTS),
    "org": table(use=FLAG, contribute=FLAG),
    "ownership": each(TEXT),
    "permissions": each({"type": "array", "items": FLAG, "minItems": 4, "maxItems": 4}),
    "places": {"type": "object", "properties": {"default": choice(PLACE_POLICIES)},
               "additionalProperties": table(policy=choice(PLACE_POLICIES))},
    "qa": table(**{key: _QA.get(key, TEXT) for key in sorted(QA_KEYS)}),
    "text_models": table(namespaces=each(TEXT), collections=each(TEXT)),
    "text_types": table(namespaces=each(choice(TEXT_TYPES)), collections=each(choice(TEXT_TYPES))),
    "validate": table(severity=each(choice(("off", "warning", "error")))),
    "voice": table(description={"type": "string", "maxLength": 2000}, audience={"type": "string", "maxLength": 300},
                   tone={"type": "string", "maxLength": 300}),
    "workflows": each(table(**{key: _WORKFLOW.get(key, {}) for key in sorted(WORKFLOW_KEYS)})),
}


def plain(text: str) -> str:
    """Table cell -> hover text: links and emphasis go, the words stay."""
    text = re.sub(r"\s*\(?\[ADR-\d+\]\([^)]*\)\)?", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    return re.sub(r"\*\*|`", "", text).replace("\\|", "|").strip()


def help_texts() -> dict[str, str]:
    """``section.setting`` -> its row in ``docs/configuration.md``."""
    out: dict[str, str] = {}
    section, columns = "", []
    for line in DOC.read_text(encoding="utf-8").splitlines():
        head = re.match(r"#{2,4} `\[([\w.]+?)(?:\.<\w+>)?\]`", line)
        if line.startswith("#"):
            section, columns = head[1] if head else "", []
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]] if line.startswith("|") else []
        if cells and not columns:
            columns = cells
        if len(cells) == 3 and (name := re.fullmatch(r"`(\w+\.\w+)`", cells[0])):  # the table of all other settings
            out[name[1]] = plain(cells[2]) + f"\nDefault: {plain(cells[1])}"
            continue
        key = re.fullmatch(r"`(\w+)`", cells[0]) if cells else None
        if section and key and len(cells) == 3:
            default = plain(cells[1]) if columns[1] == "Default" else ""
            out[f"{section}.{key[1]}"] = plain(cells[2]) + (f"\nDefault: {default}" if default else "")
    return out


def build() -> dict:
    docs = help_texts()

    def fields(place: str, rows: dict[str, str]) -> dict:
        props = {}
        for key, kind in rows.items():
            if (place, key) in types.ROWS:
                continue  # added below
            name = f"{place}.{key}"
            rule = OWN.get(name) or KINDS.get(kind)
            if rule is None:
                raise SystemExit(f"[{place}] {key} has no type here: add it to OWN in {Path(__file__).name}")
            props[key] = {**rule, **({"description": docs[name]} if name in docs else {})}
        return {"type": "object", "properties": props, "additionalProperties": False}

    sections = {name: fields(name, rows) for name, rows in types.SECTIONS.items()}
    sections["project"]["required"] = ["name"]
    for place, rows in types.ROWS.items():
        row = each(fields(".".join(place), rows))
        if ".".join(place) in docs:
            row["description"] = docs[".".join(place)]
        if len(place) == 1:
            sections[place[0]] = row
        else:
            sections[place[0]]["properties"][place[1]] = row
    for name, rule in SECTIONS.items():
        for key, prop in rule.get("properties", {}).items():
            if f"{name}.{key}" in docs:
                rule["properties"][key] = {**prop, "description": docs[f"{name}.{key}"]}
        sections[name] = rule
    return {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "Settings of llm-localizator (.llm-localize.toml)",
        "type": "object", "required": ["project"], "additionalProperties": False,
        "properties": dict(sorted(sections.items())),
    }


def text() -> str:
    return json.dumps(build(), indent=1, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true", help="Write the file instead of only checking it")
    args = parser.parse_args()
    if args.write:
        OUT.write_text(text(), encoding="utf-8", newline="\n")
        print(f"wrote {OUT.relative_to(ROOT).as_posix()}")
        return 0
    current = OUT.exists() and OUT.read_text(encoding="utf-8") == text()
    print("current" if current else "out of date: run python scripts/settings_schema.py --write")
    return 0 if current else 1


if __name__ == "__main__":
    raise SystemExit(main())
