"""``init --framework``: one preset per i18n library, checked on the sample apps in examples/frameworks (ADR-178)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from llm_localizator.catalog import catalog_for
from llm_localizator.ops.init import op_init
from llm_localizator.ops.status import op_status
from llm_localizator.ops.types import InitRequest, StatusRequest
from llm_localizator.projects import load_config
from llm_localizator.projects.presets import PRESETS, get_preset, preset_names
from llm_localizator.scan import build_scanner, scanner_from_config

SAMPLES = Path(__file__).resolve().parent.parent / "examples" / "frameworks"

# preset -> (format written, the one hardcoded text in the sample app, source keys in the catalogue)
EXPECTED = {
    "next-intl": ("json-nested", "Your account settings were saved successfully.", 2),
    "react-i18next": ("json-flat", "Your password must contain at least eight characters.", 2),
    "vue-i18n": ("json-nested", "Your subscription renews automatically every month.", 2),
    "laravel": ("laravel", "Log in to your account", 3),
    "wordpress": ("po", "Sorry, no posts matched your search criteria.", 3),
    "hugo": ("toml", "Subscribe to our newsletter for weekly updates.", 2),
    "nuxt-i18n": ("json-nested", "Your order has been shipped and will arrive soon.", 2),
    "svelte-i18n": ("json-nested", "Your changes will be lost if you leave this page.", 2),
    "angular": ("json-nested", "Your session will expire in five minutes.", 2),
    "lingui": ("po", "Your trial ends in three days.", 2),
    "paraglide": ("json-flat", "Your download will start in a few seconds.", 2),
    "astro": ("json-flat", "All talks are recorded and posted the next day.", 2),
    "symfony": ("yaml", "Your password was changed successfully.", 2),
    "jekyll": ("yaml", "New posts appear here every Friday morning.", 2),
    "ghost": ("json-flat", "Thanks for reading, see you next week.", 2),
    "django": ("po", "Your order history appears on this page.", 2),
    "flask": ("po", "Forgotten passwords can be reset by email.", 2),
}


def _init(tmp_path: Path, name: str, **kw):
    app = tmp_path / name
    shutil.copytree(SAMPLES / name, app)
    result = op_init(InitRequest(directory=str(app), framework=name, no_register=True, targets=["pl"], **kw))
    return app, result


def test_every_preset_has_a_sample_app():
    assert set(EXPECTED) == set(PRESETS)
    for name in preset_names():
        assert (SAMPLES / name).is_dir(), name


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_preset_sets_up_a_working_project(tmp_path, name):
    app, result = _init(tmp_path, name)
    assert result.ok, result.lines
    cfg = load_config(app / ".llm-localize.toml")
    fmt, hardcoded, keys = EXPECTED[name]
    preset = get_preset(name)
    assert cfg.catalog_format == fmt
    assert cfg.scan_adapter == preset.adapter
    assert list(cfg.scan_t_functions) == list(preset.t_functions)
    assert cfg.scan_src_dirs and all((app / d).is_dir() for d in cfg.scan_src_dirs)

    found = [h.text for h in scanner_from_config(cfg).scan().hardcoded]
    assert found == [hardcoded]  # translated calls are not reported

    catalog = catalog_for(cfg)
    namespaces = catalog.namespaces() or [None]
    assert sum(len(catalog.load(cfg.source_locale, ns)) for ns in namespaces) == keys
    assert op_status(cfg, StatusRequest()).ok


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_every_key_in_the_sample_app_is_seen_as_used(tmp_path, name):
    from llm_localizator.ops.unused import find_unused

    app, result = _init(tmp_path, name)
    assert result.ok
    cfg = load_config(app / ".llm-localize.toml")
    usages = scanner_from_config(cfg).scan().usages
    assert len(usages) == EXPECTED[name][2]
    findings, note = find_unused(cfg, catalog_for(cfg), None)
    assert note is None
    assert findings == []


def test_whole_folder_presets_skip_build_output(tmp_path):
    app, result = _init(tmp_path, "jekyll")
    assert result.ok
    built = app / "_site" / "index.html"
    built.parent.mkdir()
    built.write_text("<p>New posts appear here every Friday morning.</p>\n", encoding="utf-8")
    cfg = load_config(app / ".llm-localize.toml")
    assert "_site" in cfg.scan_exclude
    assert [h.file for h in scanner_from_config(cfg).scan().hardcoded] == ["_layouts/default.html"]


def test_preset_without_message_files_marks_the_catalogue_pending(tmp_path):
    app = tmp_path / "theme"
    app.mkdir()
    (app / "index.php").write_text("<?php esc_html_e( 'Read more', 'theme' ); ?>\n", encoding="utf-8")
    result = op_init(InitRequest(directory=str(app), framework="wordpress", no_register=True, targets=["pl"]))
    assert result.ok
    assert any("no message files yet" in line for line in result.lines)
    text = (app / ".llm-localize.toml").read_text(encoding="utf-8")
    assert "Not created yet" in text and 'path = "languages/{namespace}-{locale}.po"' in text


def test_unknown_framework_is_a_usage_error(tmp_path):
    result = op_init(InitRequest(directory=str(tmp_path), framework="nope", no_register=True))
    assert result.exit_code == 64
    assert not (tmp_path / ".llm-localize.toml").exists()


def test_force_with_preset_replaces_scan_settings(tmp_path):
    app, first = _init(tmp_path, "react-i18next")
    assert first.ok
    cfg_path = app / ".llm-localize.toml"
    cfg_path.write_text(cfg_path.read_text(encoding="utf-8").replace('adapter = "source"', 'adapter = "raw-js"'),
                        encoding="utf-8")
    again = op_init(InitRequest(directory=str(app), framework="react-i18next", no_register=True, force=True))
    assert again.ok
    assert load_config(cfg_path).scan_adapter == "source"


def test_plain_init_suggests_the_preset(tmp_path):
    app = tmp_path / "next-intl"
    shutil.copytree(SAMPLES / "next-intl", app)
    result = op_init(InitRequest(directory=str(app), no_register=True))
    assert any("--framework next-intl" in line for line in result.lines)


def test_i18next_adapter_name_written_by_older_init_still_builds(tmp_path):
    (tmp_path / "src").mkdir()
    scanner = build_scanner("i18next", tmp_path, ["src"])
    assert scanner.scan().files_scanned == 0
