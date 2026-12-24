"""``llm-localizator pack`` / ``unpack`` — move projects to another computer (ADR-174)."""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from ..projects import ConfigError
from ..projects.packfile import PACK_SUFFIX, PackError, pack_projects, plan_unpack, unpack
from ..projects.registry import load_registry

__all__ = ["run_pack", "run_unpack"]


def run_pack(args: argparse.Namespace) -> int:
    try:
        names = sorted(load_registry()) if args.all else list(args.names)
        if args.all and args.names:
            raise PackError("give project names or --all, not both")
        label = names[0] if len(names) == 1 else "projects"
        out = Path(args.out or f"{label}-{datetime.now():%Y%m%d}{PACK_SUFFIX}").resolve()
        report = pack_projects(names, out, data_only=args.data_only)
    except (PackError, ConfigError, OSError) as exc:
        print(f"error: {exc}")
        return 1
    for row in report["projects"]:
        print(f"packed {row['name']}: {row['files']} file(s), {row['bytes'] / 1024:.0f} KiB")
    for line in report["skipped"]:
        print(f"left out: {line}")
    print("not packed: passwords, tokens, caches, shared organisation memory/glossary, custom engines")
    print(f"written: {report['out']}")
    return 0


def run_unpack(args: argparse.Namespace) -> int:
    options = {"project": args.project_name, "dest": Path(args.dest) if args.dest else None,
               "as_name": args.as_name, "replace": args.replace}
    try:
        plans = plan_unpack(Path(args.file), **options)
        for plan in plans:
            print(f"{plan.name}: {len(plan.files)} file(s) -> {plan.dest}")
            if plan.data_dir != plan.dest:
                print(f"  data -> {plan.data_dir}")
            for line in plan.clashes:
                print(f"  clash: {line}")
            for line in plan.warnings:
                print(f"  warning: {line}")
        if args.dry_run:
            print("dry run: nothing written")
            return 0
        result = unpack(Path(args.file), **options)
    except (PackError, ConfigError, OSError) as exc:
        print(f"error: {exc}")
        return 1
    for row in result["projects"]:
        if row["backup"]:
            print(f"backup of the previous state: {row['backup']}")
        if row["backup_files"]:
            print(f"backup of the replaced files: {row['backup_files']}")
        print(f"unpacked {row['name']} -> {row['dest']}")
    return 0
