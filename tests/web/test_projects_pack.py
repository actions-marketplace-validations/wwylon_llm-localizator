"""ADR-174: back up, preview a restore and relocate from the web."""

from __future__ import annotations

import base64
from pathlib import Path

import pytest

from llm_localizator.projects.demo import DEMO_NAME, seed_demo
from llm_localizator.web.post_policy import POST_POLICY
from llm_localizator.web.projects_pack import pack_download, relocate, restore_pack


@pytest.mark.slow
def test_download_preview_and_restore_as_copy(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LLM_LOCALIZE_HOME", str(tmp_path / "home"))
    config = seed_demo()
    download = pack_download({"name": DEMO_NAME})
    assert download["ok"], download
    file = tmp_path / "demo.llmpack"
    file.write_bytes(base64.b64decode(download["file_base64"]))

    preview = restore_pack({"file": str(file)})
    assert preview["ok"] and preview["preview"] and preview["blocked"]
    assert restore_pack({"file": str(file), "confirm": True})["ok"] is False
    copy = restore_pack({"file": str(file), "as_name": "second", "confirm": True})
    assert copy["ok"], copy

    moved = tmp_path / "moved"
    config.parent.rename(moved)
    assert relocate({"name": DEMO_NAME, "folder": str(moved)})["ok"]
    assert relocate({"name": DEMO_NAME, "folder": str(tmp_path / "nowhere")})["ok"] is False


def test_routes_are_admin_only() -> None:
    for route in ("/api/projects/pack", "/api/projects/restore", "/api/projects/relocate"):
        assert POST_POLICY[route] == "admin"
