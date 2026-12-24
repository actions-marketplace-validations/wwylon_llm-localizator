"""scripts/pre_commit.py: staged-file checks (M5)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import pre_commit  # noqa: E402


def _run(monkeypatch, tmp_path, files: dict[str, bytes], env: dict | None = None) -> int:
    for name, data in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(data)
    monkeypatch.setattr(pre_commit, "ROOT", tmp_path)
    monkeypatch.setattr(pre_commit, "staged", lambda: list(files))
    monkeypatch.delenv("ALLOW_USER_FILES", raising=False)
    for k, v in (env or {}).items():
        monkeypatch.setenv(k, v)
    return pre_commit.main()


def test_clean_files_pass(monkeypatch, tmp_path) -> None:
    assert _run(monkeypatch, tmp_path, {"a.py": b"x = 1\n"}) == 0


def test_control_byte_and_syntax_error_fail(monkeypatch, tmp_path, capsys) -> None:
    assert _run(monkeypatch, tmp_path, {"a.py": b"r = 're\x08x'\n", "b.py": b"def (:\n"}) == 1
    err = capsys.readouterr().err
    assert "0x08" in err and "does not compile" in err


def test_user_files_need_an_override(monkeypatch, tmp_path) -> None:
    files = {"uv.lock": b"x\n"}
    assert _run(monkeypatch, tmp_path, files) == 1
    assert _run(monkeypatch, tmp_path, files, {"ALLOW_USER_FILES": "1"}) == 0


def test_package_code_is_type_checked(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(pre_commit, "_types", lambda: ["type check failed"])
    assert _run(monkeypatch, tmp_path, {"tests/a.py": b"x = 1\n"}) == 0
    assert _run(monkeypatch, tmp_path, {"llm_localizator/a.py": b"x = 1\n"}) == 1


def test_planning_files_stay_short_and_open() -> None:
    names = ["plan/NOW.md", "plan/problems_open.md"]
    good = {names[0]: "line\n" * pre_commit.NOW_MAX_LINES,
            names[1]: "# open\n\n## F-1\n- **Status:** open; fixed in part\n"}
    assert pre_commit.check_records(names, good.get) == []
    bad = {names[0]: "line\n" * (pre_commit.NOW_MAX_LINES + 1),
           names[1]: "# open\n\n## F-1\n- **Status:** fixed 2026-01-01\n\n## F-2\n- **Status:** open\n"}
    problems = pre_commit.check_records(names, bad.get)
    assert len(problems) == 2 and "F-1" in problems[1]
    assert pre_commit.check_records(["README.md"], bad.get) == []
