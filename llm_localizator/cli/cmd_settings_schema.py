"""``llm-localizator settings-schema``: editor help for ``.llm-localize.toml`` (ADR-202)."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from ..catalog.io import atomic_write_text
from ..projects import config_schema
from ..projects.config import discover_config
from ..projects.registry import resolve_project

__all__ = ["run"]

SCHEMA = Path(config_schema.__file__).with_name("settings.schema.json")
#: Next to the settings file.
NAME = ".llm-localize.schema.json"
LINE = f"#:schema ./{NAME}"


def _named_schema(text: str) -> str | None:
    """The schema the file names already. It must stand before the first setting."""
    for line in text.splitlines():
        if found := re.match(r"#:schema\s+(\S+)", line):
            return found[1]
        if line.strip() and not line.startswith("#"):
            break
    return None


def run(args: argparse.Namespace) -> int:
    schema = SCHEMA.read_text(encoding="utf-8")
    if args.json:
        sys.stdout.write(schema)
        return 0
    # The settings are not loaded: this must also work while they have a mistake.
    config = Path(args.config) if args.config else resolve_project(args.project) if args.project else discover_config()
    if not config.is_file():
        print(f"error: no settings file at {config}", file=sys.stderr)
        return 64
    raw = config.read_bytes()
    try:
        named = _named_schema(raw.decode("utf-8"))
    except UnicodeDecodeError:
        print(f"error: {config} is not UTF-8 text", file=sys.stderr)
        return 64
    ours = named in (NAME, f"./{NAME}")
    target = config.with_name(NAME)
    if named and not ours:
        print(f"{config} already names another schema ({named}); nothing was changed")
        return 1
    if not args.write:
        print(f"would write {target}")
        if not ours:
            print(f"would add this first line to {config}: {LINE}")
        print("nothing was written; add --write to do it")
        return 0
    atomic_write_text(target, schema)
    print(f"wrote {target}")
    if not ours:
        end = b"\r\n" if b"\r\n" in raw else b"\n"
        config.write_bytes(LINE.encode() + end + raw)
        print(f"added the first line to {config}: {LINE}")
    return 0
