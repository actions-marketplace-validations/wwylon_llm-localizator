"""CLI command manifest for web UI form generation."""

from __future__ import annotations

import argparse
from typing import Any

from .command_descriptor import submit_ops
from .permissions import DEFAULT_MATRIX, ROLE_ADMIN, ROLES


def _action_fields(action: argparse.Action) -> dict[str, Any]:
    opts = list(action.option_strings)
    name = action.dest
    if name in ("help", "version", "command"):
        return {}
    field: dict[str, Any] = {
        "name": name,
        "flags": opts,
        "required": bool(getattr(action, "required", False)),
    }
    if action.choices:
        field["choices"] = list(action.choices)
    if action.default is not None and action.default != argparse.SUPPRESS:
        if not callable(action.default):
            field["default"] = action.default
    if isinstance(action, argparse._StoreTrueAction):
        field["type"] = "bool"
    elif isinstance(action, argparse._StoreFalseAction):
        field["type"] = "bool"
    elif action.type is not None:
        field["type"] = getattr(action.type, "__name__", str(action.type))
    else:
        field["type"] = "str"
    if action.help:
        field["help"] = action.help.split(".")[0]
    return field


# One list. The operations page reads ``group``; it does not keep its own names. Groups follow
# what the user wants to do (ADR-165, layout part 3), in this order on the page.
_GROUPS = {
    "Check": ("validate", "status", "cycle", "review-risk", "doctor", "verify"),
    "Find strings": ("scan", "agent-hardcoded", "hardcoded-hunt", "discover", "places", "ingest-visual",
                    "capture-screens"),
    "Translate": ("preview", "translate", "undo", "improve", "review", "rescore", "documents", "sync", "pseudo"),
    "Agent": ("agent-backlog", "adopt", "reconcile", "patch", "apply"),
    "Import and export": (
        "export", "import", "tm-import", "tm-export", "concordance", "release-freeze",
        "release-diff", "migrate-state",
    ),
    "Glossary and terms": ("glossary-propose", "glossary-learn", "term-report", "impact", "normalize"),
    "Reports": ("report", "metrics", "analytics", "estimate-cost", "batches", "compare", "org"),
    "Project": (
        "guide", "init", "projects", "rename-placeholder", "hard-keys", "source-diff",
        "source-review-queue", "open-pr", "acknowledge-flush", "bakeoff",
    ),
}
_GROUP_OF = {name: group for group, names in _GROUPS.items() for name in names}
_GROUP_NAMES = list(_GROUPS.keys()) + ["Other"]
_LLM_OPS = ("translate", "improve", "review", "rescore", "documents", "bakeoff")
# Queue + inline LLM ops (run-* still need a model).
_REQUIRES_LLM = frozenset(_LLM_OPS) | frozenset(f"run-{name}" for name in _LLM_OPS)

# Commands with a page of their own: Operations links there instead of listing a form.
HAS_PAGE = {
    "glossary-export": "/app/glossary",
    "glossary-import": "/app/glossary",
    "scan-decide": "/app/hardcoded",
    "explain-scan": "/app/hardcoded",
    "explain-skip": "/app/editor",
    "engine": "/app/settings#llm",
    "queue-engine": "/app/queue",
    "find-replace": "/app/editor",
    "apply-near": "/app/editor",
    "bulk-clear": "/app/editor",
    "draft": "/app/editor",
    "suggest": "/app/editor",
    "flag-source": "/app/editor",
    "screenshot-link": "/app/editor",
    "discuss": "/app/review",
    "task": "/app/review",
}

# ``--submit`` is not a CLI flag. These dispatch bodies read ``body["submit"]``.
_SUBMIT = submit_ops()


def _roles_for(name: str) -> list[str]:
    flags = DEFAULT_MATRIX.get(name)
    if flags is None:
        return [ROLE_ADMIN]
    return [role for role, allowed in zip(ROLES, flags) if allowed]


def _help_by_name(sub_action: argparse._SubParsersAction) -> dict[str, str]:
    out: dict[str, str] = {}
    for action in getattr(sub_action, "_choices_actions", []) or []:
        dest = getattr(action, "dest", None)
        if dest:
            out[str(dest)] = (action.help or "").strip()
    return out


# CLI / HTTP ops that are not driven from the Operations carousel.
_OPS_EXCLUDED = frozenset({"badge", "compile", "web", "git-merge", "mcp", "add-locale", "watch", "check", "workflow", "quality",
                           "runtime", "check-keys", "check-roundtrip", "settings-schema", "approach", "localize-project",
                           "help", "skill", "set", "onboard", "demo",
                           "context-propose", "context-note", "server-copy",
                           "import-review", "users",
                           "pack", "unpack"})  # CLI-only here: ADR-118, 123, 160, 166; pack has its own dialog (174)


def build_commands_manifest(parser: argparse.ArgumentParser) -> dict:
    """Introspect the CLI parser built by ``cli.main.build_parser``."""
    from .dispatch import is_streamable

    commands: dict[str, Any] = {}
    sub_action = next(
        (a for a in parser._actions if isinstance(a, argparse._SubParsersAction)),
        None,
    )
    if sub_action is None:
        return {
            "commands": commands,
            "groups": list(_GROUP_NAMES),
            "group_order": {g: list(n) for g, n in _GROUPS.items()},
        }
    helps = _help_by_name(sub_action)
    for name, sub in sub_action.choices.items():
        if name in _OPS_EXCLUDED:
            continue
        fields = []
        for action in sub._actions:
            if isinstance(action, argparse._SubParsersAction):
                continue
            f = _action_fields(action)
            if f:
                fields.append(f)
        dests = {f["name"] for f in fields}
        group = _GROUP_OF.get(name, "Other")
        entry: dict[str, Any] = {
            "fields": fields,
            "group": group,
            "submit": name in _SUBMIT or "submit" in dests or "submit_translate" in dests,
            "stream": is_streamable(name),
            "description": helps.get(name) or (getattr(sub, "description", None) or ""),
            # Top-level flag for the UI badge — not the argparse ``--llm`` field.
            "requires_llm": name in _REQUIRES_LLM,
            "llm": name in _REQUIRES_LLM,
            "roles": _roles_for(name),
        }
        if name == "export":
            entry["kind"] = "file-export"
        elif name == "import":
            entry["kind"] = "file-import"
        if name in HAS_PAGE:
            entry["page"] = HAS_PAGE[name]
        if name.startswith("run-"):
            # Folded into its parent on the page ("Run here, not in the queue").
            entry["run_alias_of"] = name[len("run-"):]
        commands[name] = entry
    return {
        "commands": commands,
        "groups": list(_GROUP_NAMES),
        "group_order": {g: list(n) for g, n in _GROUPS.items()},
    }
