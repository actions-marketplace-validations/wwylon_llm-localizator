# Packaging for package managers

Drafts for a human to submit. Nothing here is published or posted by the repo.

| Manager | File | Who submits | Notes |
|---------|------|-------------|-------|
| Homebrew | `homebrew/llm-localizator.rb` | Tap created 2026-12-11: `wwylon/homebrew-llm-localizator` (`Formula/llm-localizator.rb`, copy this file there after each release) | Pinned to the 0.6.5 PyPI sdist and its two runtime deps. Run `brew audit --new --strict` and `brew test` on macOS before the tap push. |
| AUR | `aur/PKGBUILD` | Owner, with an AUR account (`makepkg --printsrcinfo > .SRCINFO`). AUR registration was closed on 2026-12-11; retry later | Builds the 0.6.5 sdist with hatchling. Run `namcap` and `makepkg` on Arch first. |
| Scoop | `scoop/llm-localizator.json` | Owner: put it in a bucket repository (for example `wwylon/scoop-llm-localizator`, folder `bucket/`) | Installs the PyPI wheel into its own venv. Its two steps were run by hand on Windows; not yet run through Scoop. |
| winget | none | Blocked on standalone binaries (roadmap p9) | winget needs an installer or executable file to download; a Python package has none. |
| Winget | none | n/a | Winget needs an installer (exe/msi/zip). The package is pure Python on PyPI, so there is nothing to point a manifest at. `pipx install llm_localizator` is the Windows route; a PyInstaller build would be a separate project. |
| VS Code, npm, Packagist, WordPress | `../integrations/` | Owner | Published 2026-12-10 (WordPress in review). The n8n node is still a draft. See each README. |

After each release, bump the version, URL and sha256 in the Homebrew, AUR and Scoop files (the sha256 is on the PyPI release page).
Untested here: neither file was built (no macOS or Arch on this machine).
