"""Shared operations layer for CLI and web."""

from __future__ import annotations

import importlib

#: Loaded at first use: importing one small module of this package (``ops.types``, which every command needs) must
#: not load all the commands.
_HOME = {
    "OpResult": "types", "build_commands_manifest": "manifest", "dispatch_op": "dispatch", "is_streamable": "dispatch",
}

__all__ = ["OpResult", "dispatch_op", "build_commands_manifest", "is_streamable"]


def __getattr__(name: str):
    if name not in _HOME:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = globals()[name] = getattr(importlib.import_module(f".{_HOME[name]}", __name__), name)
    return value
