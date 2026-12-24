"""``--changed-only`` path helpers."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from llm_localizator.ops.git_scope import git_changed_paths, normalize_repo_paths


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=root,
        check=True,
        capture_output=True,
    )


def test_normalize_keeps_existing_relative_files(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    f = tmp_path / "src" / "a.tsx"
    f.write_text("x", encoding="utf-8")
    assert normalize_repo_paths(tmp_path, ["src/a.tsx", "missing.ts"]) == ["src/a.tsx"]


def test_git_changed_paths_sees_untracked(tmp_path: Path) -> None:
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "tracked.txt").write_text("a\n", encoding="utf-8")
    _git(tmp_path, "add", "tracked.txt")
    _git(tmp_path, "commit", "-m", "init")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "new.tsx").write_text("hello", encoding="utf-8")
    changed = git_changed_paths(tmp_path)
    assert "src/new.tsx" in changed


def test_git_changed_paths_sees_staged_and_unstaged(tmp_path: Path) -> None:
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "a.txt").write_text("a\n", encoding="utf-8")
    _git(tmp_path, "add", "a.txt")
    _git(tmp_path, "commit", "-m", "init")
    (tmp_path / "a.txt").write_text("a2\n", encoding="utf-8")
    (tmp_path / "b.txt").write_text("b\n", encoding="utf-8")
    _git(tmp_path, "add", "b.txt")
    changed = git_changed_paths(tmp_path)
    assert "a.txt" in changed
    assert "b.txt" in changed


@pytest.mark.slow
def test_git_changed_paths_since_includes_committed(tmp_path: Path) -> None:
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "base.txt").write_text("base\n", encoding="utf-8")
    _git(tmp_path, "add", "base.txt")
    _git(tmp_path, "commit", "-m", "base")
    base = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=tmp_path, check=True, capture_output=True, text=True,
    ).stdout.strip()
    (tmp_path / "later.txt").write_text("later\n", encoding="utf-8")
    _git(tmp_path, "add", "later.txt")
    _git(tmp_path, "commit", "-m", "later")
    assert "later.txt" in git_changed_paths(tmp_path, since=base)
    assert git_changed_paths(tmp_path) == []


def test_git_changed_paths_empty_outside_repo(tmp_path: Path) -> None:
    (tmp_path / "x.txt").write_text("x", encoding="utf-8")
    assert git_changed_paths(tmp_path) == []
