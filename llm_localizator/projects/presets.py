"""Framework presets for ``init --framework``: one entry per i18n library (ADR-178).

A preset says where the library keeps its message files, which catalogue adapter reads them, which scanner
reads the code, where the code lives, and which translate helpers the code calls. ``init`` uses it when it
finds no message files of its own; when it does find them, the detected layout wins and only the scan
settings come from the preset.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Preset:
    name: str
    title: str
    catalog_format: str
    catalog_path: str
    adapter: str
    src_dirs: tuple[str, ...]
    t_functions: tuple[str, ...] = ()
    notes: tuple[str, ...] = field(default_factory=tuple)
    #: ``[scan] exclude`` globs: build output and dependencies when the preset scans the whole folder.
    exclude: tuple[str, ...] = ()


_WP_FUNCTIONS = (
    "__", "_e", "_x", "_ex", "_n", "_nx", "esc_html__", "esc_html_e", "esc_html_x",
    "esc_attr__", "esc_attr_e", "esc_attr_x",
)

PRESETS: dict[str, Preset] = {p.name: p for p in (
    Preset("next-intl", "next-intl (Next.js)", "json-nested", "messages/{locale}/{namespace}.json",
           "next-intl", ("app", "src", "components")),
    Preset("react-i18next", "react-i18next / i18next", "json-flat", "public/locales/{locale}/{namespace}.json",
           "source", ("src",), ("t", "i18n.t")),
    Preset("vue-i18n", "vue-i18n (Vue, Nuxt)", "json-nested", "src/locales/{locale}.json",
           "source", ("src",), ("t", "$t", "tc", "$tc")),
    Preset("laravel", "Laravel", "laravel", "lang/{locale}/{namespace}.php",
           "source", ("app", "resources/views"), ("__", "trans", "trans_choice", "@lang"),
           ("lang/{locale}.json (sentence keys) is read too, as the namespace `_json`.",)),
    Preset("wordpress", "WordPress theme or plugin", "po", "languages/{namespace}-{locale}.po",
           "source", (".",), _WP_FUNCTIONS,
           ("{namespace} is the text domain. After translating, run `llm-localizator compile`: it writes the "
            ".mo, .l10n.php and script JSON files WordPress loads.",)),
    Preset("hugo", "Hugo (static sites and blogs)", "toml", "i18n/{locale}.toml",
           "source", ("layouts", "themes"), ("i18n", "T")),
    Preset("nuxt-i18n", "@nuxtjs/i18n (Nuxt)", "json-nested", "i18n/locales/{locale}.json",
           "source", ("pages", "components", "layouts", "app"), ("t", "$t", "tc", "$tc")),
    Preset("svelte-i18n", "svelte-i18n (Svelte, SvelteKit)", "json-nested", "src/locales/{locale}.json",
           "source", ("src",), ("$_", "$t", "$format")),
    Preset("angular", "Angular with ngx-translate", "json-nested", "src/assets/i18n/{locale}.json",
           "source", ("src",), ("translate", "instant"),
           ("Angular's built-in i18n uses XLIFF instead: run init with --format xliff "
            "--path 'src/locale/messages.{locale}.xlf'.",)),
    Preset("lingui", "Lingui (React)", "po", "src/locales/{locale}/messages.po",
           "source", ("src",), ("t", "Trans"),
           ("The key is the source message, as Lingui writes it. Run `lingui extract` first, then translate, "
            "then `lingui compile`.",)),
    Preset("paraglide", "Paraglide JS (inlang)", "json-flat", "messages/{locale}.json",
           "source", ("src",), ("m",),
           ("The `$schema` line is kept and copied into new language files; it is never translated.",)),
    Preset("astro", "Astro (with Paraglide messages)", "json-flat", "messages/{locale}.json",
           "source", ("src",), ("m",),
           ("Astro's own i18n routing has no message files; this preset uses the Paraglide layout Astro "
            "recommends.",)),
    Preset("symfony", "Symfony (Twig, translator)", "yaml", "translations/{namespace}.{locale}.yaml",
           "source", ("templates", "src"), ("trans",),
           ("{namespace} is the translation domain (`messages` by default).",)),
    Preset("jekyll", "Jekyll (data files)", "yaml", "_data/i18n/{locale}.yml",
           "source", (".",), (),
           ("Templates read strings as {{ site.data.i18n[page.lang].key }}.",),
           ("_site", ".jekyll-cache", "vendor", "node_modules")),
    Preset("ghost", "Ghost theme", "json-flat", "locales/{locale}.json",
           "source", (".",), ("t",),
           ("Ghost keys are the English sentences: {{t \"Read more\"}}.",),
           ("assets/built", "node_modules")),
    Preset("django", "Django", "po", "locale/{locale}/LC_MESSAGES/{namespace}.po",
           "source", (".",), ("_", "gettext", "gettext_lazy", "ngettext", "pgettext", "trans", "translate"),
           ("{namespace} is `django` (Python and templates) or `djangojs`. Run `django-admin makemessages` first; "
            "after translating run `llm-localizator compile` or `django-admin compilemessages`.",
            "Language folders use Django's names, such as pt_BR."),
           (".venv", "venv", "node_modules", "staticfiles", "migrations")),
    Preset("flask", "Flask (Flask-Babel)", "po", "translations/{locale}/LC_MESSAGES/{namespace}.po",
           "source", (".",), ("_", "gettext", "lazy_gettext", "ngettext", "pgettext"),
           ("{namespace} is `messages` by default. Create the files with `pybabel extract` and `pybabel init` first; "
            "after translating run `llm-localizator compile` or `pybabel compile`.",),
           (".venv", "venv", "node_modules")),
)}

#: ``detect_framework`` names (from package.json) -> preset name.
DETECTED_TO_PRESET: dict[str, str] = {
    "next-intl": "next-intl",
    "react-i18next": "react-i18next",
    "i18next": "react-i18next",
    "vue-i18n": "vue-i18n",
}


def preset_names() -> list[str]:
    return sorted(PRESETS)


def get_preset(name: str) -> Preset:
    try:
        return PRESETS[name]
    except KeyError:
        raise ValueError(f"unknown framework {name!r} (known: {', '.join(preset_names())})") from None


def has_source_files(root, preset: Preset, source_locale: str) -> bool:
    """True when the preset's message-file path already holds files for *source_locale*."""
    from pathlib import Path

    pattern = preset.catalog_path.format(locale=source_locale, namespace="*")
    return any(Path(root).glob(pattern))


def existing_src_dirs(root, preset: Preset) -> list[str]:
    """The preset's code folders that exist under *root*; the first one when none does."""
    from pathlib import Path

    found = [d for d in preset.src_dirs if (Path(root) / d).is_dir()]
    return found or [preset.src_dirs[0]]
