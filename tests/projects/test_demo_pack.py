"""The shipped demo pack (ADR-174): nothing private, current, and seeded once."""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

import pytest

from llm_localizator.projects.demo import DEMO_NAME, DEMO_PACK, seed_demo
from llm_localizator.projects.packfile import read_pack
from llm_localizator.projects.registry import load_registry, unregister_project

REPO = Path(__file__).resolve().parents[2]
PREFIX = f"projects/{DEMO_NAME}/"
# Machine paths only; the checks for private names live outside the published tree.
PRIVATE = re.compile(rb"[A-Za-z]:[\\/]{1,2}(Users|llm-demo)|/home/\w", re.IGNORECASE)
FORBIDDEN_PARTS = (".llm-history", ".llm-tm", ".llm-budget", "actions.jsonl", ".usage", "users.json", "token")


def test_pack_holds_nothing_private() -> None:
    read_pack(DEMO_PACK)
    with zipfile.ZipFile(DEMO_PACK) as zf:
        names = zf.namelist()
        assert not [n for n in names if any(part in n for part in FORBIDDEN_PARTS)]
        hits = [n for n in names if not n.endswith(".webp") and PRIVATE.search(zf.read(n))]
        assert not hits
        config = zf.read(PREFIX + "repo/.llm-localize.toml").decode()
        assert "allow_cloud = false" in config and "[qa]" not in config
        assert any(n.endswith(".webp") for n in names)


def test_pack_stays_under_two_megabytes() -> None:
    # It ships inside the wheel; repo audits flag committed files over 2 MB.
    assert DEMO_PACK.stat().st_size < 2_000_000, "slim the demo data before rebuilding the pack"


@pytest.mark.parametrize("locale", ["en", "pl", "de", "ar", "fr"])
def test_pack_is_not_older_than_the_ui_catalogues(locale: str) -> None:
    rel = f"llm_localizator/web/locales/{locale}.json"
    with zipfile.ZipFile(DEMO_PACK) as zf:
        packed = json.loads(zf.read(f"{PREFIX}repo/{rel}"))
    current = json.loads((REPO / rel).read_text(encoding="utf-8"))
    assert packed == current, "rebuild: python scripts/build_demo_pack.py"


@pytest.mark.slow
def test_demo_is_seeded_once_and_reset_restores_it(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LLM_LOCALIZE_HOME", str(tmp_path / "home"))
    config = seed_demo()
    assert config is not None and config.is_file()
    assert seed_demo() == config
    unregister_project(DEMO_NAME)
    assert seed_demo() is None and DEMO_NAME not in load_registry()
    assert seed_demo(reset=True) is not None and DEMO_NAME in load_registry()
