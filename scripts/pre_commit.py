"""Pre-commit checks on the staged files only (M5). Fast: no pytest, no scanner.

    git config core.hooksPath .githooks        # once per clone, opt-in

1. No stray control bytes (a heredoc-mangled ``\\b`` becomes 0x08; see check_control_bytes.py).
2. Every staged ``.py`` file compiles.
3. Staged ``.py`` files pass ``ruff check`` (project rules; skipped if ruff is not installed).
4. When code of the package is staged: no new type errors (``check_types.py``).
5. When they are staged: ``plan/NOW.md`` fits on a few screens and ``plan/problems_open.md`` holds open problems only.
6. Nothing staged from the paths the user keeps uncommitted (``web/locales/pl.json``, ``uv.lock`` …) unless
   ``ALLOW_USER_FILES=1`` is set for that commit.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_control_bytes import SUFFIXES, find  # noqa: E402

#: Files that hold the user's own uncommitted work; staging them is almost always an accident (``git add <dir>``).
USER_FILES = ("llm_localizator/web/locales/pl.json", "uv.lock")


def staged() -> list[str]:
    out = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if line]


def _ruff(paths: list[Path]) -> list[str]:
    """Ruff on staged Python files with the project's rules; skipped when ruff is absent."""
    if not paths:
        return []
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "ruff", "check", "--quiet", "--output-format", "concise",
             *[str(p) for p in paths]],
            cwd=ROOT, capture_output=True, text=True,
        )
    except OSError:
        return []
    if proc.returncode == 0 or "No module named ruff" in proc.stderr:
        return []
    return [line for line in proc.stdout.splitlines() if line.strip()] or [proc.stderr.strip()]


def _types() -> list[str]:
    """The type-check ratchet; skipped when mypy is absent."""
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_types.py")],
                          cwd=ROOT, capture_output=True, text=True)
    if proc.returncode == 0 or "No module named mypy" in proc.stdout + proc.stderr:
        return []
    return ["type check failed, run scripts/check_types.py:", *proc.stdout.splitlines()[-15:]]


#: NOW.md says what is next; history belongs in plan/archive/.
NOW_MAX_LINES = 130


def check_records(files: list[str], read) -> list[str]:
    """Problems in the staged planning files; ``read(name)`` gives the staged text."""
    out = []
    if "plan/NOW.md" in files:
        lines = len(read("plan/NOW.md").splitlines())
        if lines > NOW_MAX_LINES:
            out.append(f"plan/NOW.md: {lines} lines, at most {NOW_MAX_LINES}: move finished items to plan/archive/")
    if "plan/problems_open.md" in files:
        for section in re.split(r"(?m)^(?=## )", read("plan/problems_open.md"))[1:]:
            status = re.search(r"(?mi)^- \*\*Status:\*\*\s*(\w+)", section)
            if status and status.group(1).lower() in ("fixed", "closed", "done"):
                title = section.splitlines()[0].removeprefix("## ")
                out.append(f"plan/problems_open.md: {title!r} is {status.group(1)}: move it to problems_fixed.md")
    return out


def _staged_text(name: str) -> str:
    return subprocess.run(["git", "show", f":{name}"], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8")


def main() -> int:
    files = staged()
    problems: list[str] = []
    sources = [ROOT / f for f in files if Path(f).suffix in SUFFIXES and (ROOT / f).is_file()]
    problems += find(sources)
    for path in sources:
        if path.suffix == ".py":
            try:
                compile(path.read_bytes(), str(path), "exec")
            except SyntaxError as exc:
                problems.append(f"{path.relative_to(ROOT)}:{exc.lineno}: does not compile: {exc.msg}")
    problems += _ruff([p for p in sources if p.suffix == ".py"])
    if any(f.startswith("llm_localizator/") and f.endswith(".py") for f in files):
        problems += _types()
    problems += check_records(files, _staged_text)
    if os.environ.get("ALLOW_USER_FILES") != "1":
        problems += [f"{f}: staged a file that holds uncommitted user work (ALLOW_USER_FILES=1 to override)"
                     for f in files if f in USER_FILES]
    for line in problems:
        print(line, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
