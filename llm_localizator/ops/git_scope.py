"""Resolve git-changed paths for ``--changed-only`` / ``--diff-scope`` sugar."""

from __future__ import annotations

import subprocess
from pathlib import Path

__all__ = ["git_changed_paths", "normalize_repo_paths"]


def normalize_repo_paths(root: Path, paths: list[str] | list[Path]) -> list[str]:
    """Return paths relative to *root* as posix strings (existing files only)."""
    root = root.resolve()
    out: list[str] = []
    seen: set[str] = set()
    for raw in paths:
        p = Path(raw)
        if not p.is_absolute():
            p = root / p
        try:
            rel = p.resolve().relative_to(root).as_posix()
        except ValueError:
            continue
        if rel in seen:
            continue
        seen.add(rel)
        if (root / rel).is_file():
            out.append(rel)
    return out


def git_changed_paths(root: Path, *, since: str | None = None) -> list[str]:
    """Files changed in the working tree (and vs *since* when set).

    Uses ``git diff --name-only`` against ``HEAD`` (unstaged + staged) and,
    when *since* is set, also ``git diff --name-only <since>...HEAD``.
    Returns paths relative to *root*, also when *root* is a subfolder of the repository. Without *since* the list
    is empty when git is unavailable or the directory is not a repository; a *since* git cannot resolve raises
    ``ValueError``, because an empty list would read as "nothing changed" (code health O9).
    """
    if since is not None and since.startswith("-"):
        raise ValueError(f"--since needs a branch, tag or commit, not {since!r}")
    root = root.resolve()
    names: list[str] = []
    seen: set[str] = set()

    def _run(args: list[str], *, must: bool = False) -> None:
        try:
            proc = subprocess.run(
                ["git", *args],
                cwd=root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        except OSError as exc:
            if must:
                raise ValueError(f"git is needed for --since: {exc}") from exc
            return
        if proc.returncode != 0:
            if must:
                why = (proc.stderr or "").strip().splitlines()
                raise ValueError(f"git cannot compare with {since!r}: {why[0] if why else 'unknown error'}")
            return
        for rel in proc.stdout.split("\0"):
            if not rel or rel in seen:
                continue
            seen.add(rel)
            if (root / rel).is_file():
                names.append(rel)

    # Unstaged + staged vs HEAD.
    _run(["diff", "--relative", "--name-only", "-z", "HEAD"])
    _run(["diff", "--relative", "--name-only", "-z", "--cached"])
    # Untracked files that are not ignored.
    _run(["ls-files", "--others", "--exclude-standard", "-z"])
    if since:
        _run(["diff", "--relative", "--name-only", "-z", f"{since}...HEAD", "--"], must=True)
    return names
