"""No translated public text without a recorded human approval (plan/positioning-rethink.md, D).

A translated README or a site language is published only when ``i18n/public-text-approvals.json`` has an entry for
that locale, approved by a native speaker.
"""

from __future__ import annotations

import json
from pathlib import Path

from llm_localizator.web.static_site import SITE_LOCALES

ROOT = Path(__file__).resolve().parents[1]


def _approved() -> dict[str, dict]:
    data = json.loads((ROOT / "i18n" / "public-text-approvals.json").read_text(encoding="utf-8"))
    approvals = data["approvals"]
    for loc, entry in approvals.items():
        assert entry.get("approved_by") and entry.get("date"), loc
        assert entry.get("native_speaker") is True, loc
    return approvals


def test_every_published_site_language_is_approved() -> None:
    approved = _approved()
    missing = [loc for loc in SITE_LOCALES if loc != "en" and loc not in approved]
    assert not missing, f"site languages without human approval: {missing}"


def test_every_translated_readme_is_approved() -> None:
    approved = _approved()
    readmes = sorted(p.name for p in ROOT.glob("README.*.md"))
    missing = [name for name in readmes if name.split(".")[1] not in approved]
    assert not missing, f"translated READMEs without human approval: {missing}"
    manifest_path = ROOT / "publish.manifest.yaml"
    if not manifest_path.is_file():  # the public export does not ship the private publish manifest
        return
    manifest = manifest_path.read_text(encoding="utf-8")
    for line in manifest.splitlines():
        name = line.strip().removeprefix("- ").strip()
        if name.startswith("README.") and name.count(".") == 2:
            assert name.split(".")[1] in approved, name
