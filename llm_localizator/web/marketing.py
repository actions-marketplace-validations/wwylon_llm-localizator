"""Public marketing pages: landing, how-it-works, roadmap, API docs.

Served on the marketing loopback port (ADR-45). Format names come from the
registry. The landing demo transcript is an illustration, not a measured
catalogue count. Fixture test counts stay out of the HTML (W-11).
"""

from __future__ import annotations

import re
from contextvars import ContextVar
from datetime import datetime, timezone
import json
from html import escape
from pathlib import Path

from .. import __version__
from ..catalog import KNOWN_FORMATS, resolve_format
from .api_routes import (
    API_DETAILS, API_GROUP_ORDER, API_ROUTES, api_anchor, api_group,
)
from .assets import document_style_links
from .marketing_sections import (
    FORMAT_BLURBS, bench_section, builtin_engines, engines_section, roadmap_list,
    shots_section,
)
from .marketing_formats import FORMAT_BY_ID, FORMAT_PAGES, format_page_dirs, format_route
from .static_site import RTL_LOCALES, StaticSite, seo_head

#: Language of the page being rendered (set by render_public from StaticSite.locale).
_PAGE_LOCALE: ContextVar[str] = ContextVar("mkt_page_locale", default="en")


def _mkt_labels() -> dict[str, str]:
    """UI catalogue in the page language over English; marketing copy lives here so SSR has no prose literals."""
    from .translator import _load_web_ui_en, _load_web_ui_target

    labels = dict(_load_web_ui_en())
    locale = _PAGE_LOCALE.get()
    if locale != "en":
        labels.update({k: v for k, v in _load_web_ui_target(locale).items() if v})
    return labels


def _t(labels: dict[str, str], key: str) -> str:
    return labels.get(key, key)


_REPO = Path(__file__).resolve().parents[2]
_PHASE_DIR = _REPO / "plan" / "web-platform"
_DOCS_INSTALL = _REPO / "docs" / "getting-started.md"
_PACKAGED = Path(__file__).resolve().parent / "marketing_content"
_PACKAGED_PHASES = _PACKAGED / "phases.json"
BRAND = "llm-localizator"
GITHUB_URL = "https://github.com/wwylon/llm-localizator"
LEADERBOARD_URL = "https://huggingface.co/spaces/wwylon/llm_localizator"
PIP_INSTALL = "pip install llm_localizator"  # PyPI dist name; llm-localize on PyPI is another project
_GITHUB = GITHUB_URL
_BRANCH = "main"  # public default branch (the local checkout uses master)
_DOCS = f"{_GITHUB}/blob/{_BRANCH}/docs"

DEFAULT_APP_PORT = 8770

# One-page landing scroll targets (match index.dc.html).
_LANDING_NAV = (
    ("#how", "mkt_nav_how"),
    ("#agents", "mkt_nav_supervise"),
    ("#features", "mkt_nav_features"),
    ("#compare", "mkt_nav_compare"),
    ("#formats", "mkt_nav_formats"),
    ("#install", "mkt_nav_install"),
)

# Landing comparison table: (row label, ours, hosted TMS, extractors).
_COMPARE_ROWS = (
    ("mkt_cmp_row_find", "mkt_cmp_find_us", "mkt_cmp_find_tms", "mkt_cmp_find_ext"),
    ("mkt_cmp_row_translate", "mkt_cmp_translate_us", "mkt_cmp_translate_tms", "mkt_cmp_translate_ext"),
    ("mkt_cmp_row_privacy", "mkt_cmp_privacy_us", "mkt_cmp_privacy_tms", "mkt_cmp_privacy_ext"),
    ("mkt_cmp_row_price", "mkt_cmp_price_us", "mkt_cmp_price_tms", "mkt_cmp_price_ext"),
    ("mkt_cmp_row_agent", "mkt_cmp_agent_us", "mkt_cmp_agent_tms", "mkt_cmp_agent_ext"),
)

# Supervise-your-agent loop: (title, body).
_AGENT_STEPS = (
    ("mkt_sup_1_t", "mkt_sup_1_b"),
    ("mkt_sup_2_t", "mkt_sup_2_b"),
    ("mkt_sup_3_t", "mkt_sup_3_b"),
    ("mkt_sup_4_t", "mkt_sup_4_b"),
)

_PIPELINE_STEPS = (
    ("mkt_pipeline_discover", "mkt_pipeline_discover_body"),
    ("mkt_pipeline_translate", "mkt_pipeline_translate_body"),
    ("mkt_pipeline_validate", "mkt_pipeline_validate_body"),
    ("mkt_pipeline_review", "mkt_pipeline_review_body"),
)

_LANDING_FEATURES = (
    ("01", "mkt_feat_01_t", "mkt_feat_01_b"),
    ("02", "mkt_feat_02_t", "mkt_feat_02_b"),
    ("03", "mkt_feat_03_t", "mkt_feat_03_b"),
    ("04", "mkt_feat_05_t", "mkt_feat_05_b"),
    ("05", "mkt_feat_06_t", "mkt_feat_06_b"),
    ("06", "mkt_feat_07_t", "mkt_feat_07_b"),
)


def _packaged_snapshot() -> dict:
    if not _PACKAGED_PHASES.is_file():
        return {}
    try:
        raw = json.loads(_PACKAGED_PHASES.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, dict) else {}


def install_command() -> str:
    """First command of the install fence in docs/getting-started.md.

    Matches "## Install" and numbered headings such as "## 1. Install the tool";
    falls back to the packaged snapshot, then :data:`PIP_INSTALL`.
    """
    if _DOCS_INSTALL.exists():
        text = _DOCS_INSTALL.read_text(encoding="utf-8")
        match = re.search(
            r"^##\s+(?:\d+\.\s*)?Install\b[^\n]*\n\s*```(?:bash|shell|sh)?\s*\n(.*?)```",
            text,
            flags=re.DOTALL | re.MULTILINE,
        )
        if match:
            lines = [
                ln.strip() for ln in match.group(1).splitlines()
                if ln.strip() and not ln.strip().startswith("#")
            ]
            if lines:
                return lines[0]
    snap = _packaged_snapshot().get("install")
    if isinstance(snap, str) and snap.strip():
        return snap.strip()
    return PIP_INSTALL


def format_ids() -> list[str]:
    """Canonical adapter ids shown on the landing page (subset of registry)."""
    return sorted(fmt for fmt in KNOWN_FORMATS if resolve_format(fmt) == fmt)


def phase_statuses(*, use_plan: bool = True) -> list[dict[str, str]]:
    """W-01…W-12 from phase file ``**Status:**`` headers (or packaged snapshot)."""
    rows: list[dict[str, str]] = []
    if use_plan and _PHASE_DIR.is_dir():
        for path in sorted(_PHASE_DIR.glob("phase-*.md")):
            match = re.match(r"phase-(\d+)-(.+)\.md$", path.name)
            if not match:
                continue
            num, slug = match.groups()
            text = path.read_text(encoding="utf-8")
            status_m = re.search(r"\*\*Status:\*\*\s*(\w+)", text)
            title_m = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
            status = (status_m.group(1) if status_m else "todo").lower()
            title = title_m.group(1).strip() if title_m else slug.replace("-", " ")
            title = re.sub(r"^W-\d+\s*[—–-]\s*", "", title)
            rows.append({
                "id": f"W-{int(num):02d}",
                "title": title,
                "status": status,
                "done": "yes" if status == "done" else "no",
            })
        return rows
    snap = _packaged_snapshot().get("phases")
    if isinstance(snap, list):
        return [row for row in snap if isinstance(row, dict)]
    return rows


def app_base(app_port: int = DEFAULT_APP_PORT) -> str:
    return f"http://127.0.0.1:{int(app_port)}"


# Public stand-in for the loopback server in exported API samples.
PUBLIC_SERVER = "http://your-host:8770"


def _html_open(site: StaticSite | None) -> str:
    """``<html>`` with the page language (and right-to-left for Arabic)."""
    locale = site.locale if site is not None else "en"
    rtl = ' dir="rtl"' if locale in RTL_LOCALES else ""
    return f'<html lang="{escape(locale)}"{rtl}>'


def _language_links(site: StaticSite | None, current_id: str, *, short: bool = False) -> str:
    """Links to the same page in the other site languages (export only).

    ``short`` is the header form (EN DE …); the footer spells the names out."""
    if site is None or len(site.locales) < 2:
        return ""
    names = {"en": "English", "de": "Deutsch", "fr": "Français", "pl": "Polski", "ar": "العربية"}
    links = []
    for loc in site.locales:
        full = escape(names.get(loc, loc))
        name = loc.upper() if short else full
        if loc == site.locale:
            links.append(f'<strong lang="{loc}" title="{full}">{name}</strong>')
        else:
            href = site.base_path + site.page_path(current_id, loc)
            links.append(f'<a lang="{loc}" hreflang="{loc}" title="{full}" href="{escape(href)}">{name}</a>')
    cls = "mkt-langs mkt-langs-top" if short else "mkt-langs"
    return f'<nav class="{cls}" aria-label="Language">{" · ".join(links)}</nav>'


def _page_href(site: StaticSite | None, route_id: str) -> str:
    """Link to a marketing page: marketing-port path in-app, base path in the export."""
    if site is not None:
        return site.page(route_id)
    if route_id == "formats" or route_id.startswith("format-"):
        return "/" + format_page_dirs()[route_id].rstrip("/")
    return "/" if route_id == "landing" else f"/{route_id}"


def _editor_cta(site: StaticSite | None, app: str) -> tuple[str, str]:
    """(href, label key) of the 'open the editor' call-to-action.

    In-app it opens the loopback editor; the public export has no server, so it
    points at the getting-started guide instead.
    """
    if site is not None:
        return _DOCS + "/getting-started.md", "mkt_read_docs"
    return f"{app}/app", "mkt_open_editor"


def _public_chrome(
    current_id: str,
    title: str,
    main_html: str,
    *,
    app_port: int = DEFAULT_APP_PORT,
    site: StaticSite | None = None,
    description: str | None = None,
) -> str:
    app = app_base(app_port)
    labels = _mkt_labels()
    editor_href, editor_key = _editor_cta(site, app)
    # Landing is one scrolling page; secondary pages link back to those anchors.
    prefix = "" if current_id == "landing" else _page_href(site, "landing")
    nav: list[str] = []
    for href, key in _LANDING_NAV:
        nav.append(
            f'<a class="public-nav-link" href="{escape(prefix + href)}">'
            f"{escape(_t(labels, key))}</a>"
        )
    year = datetime.now(timezone.utc).year
    footer = (
        '<footer class="mkt-footer">'
        '<div class="mkt-wrap mkt-footer-grid">'
        "<div>"
        f'<div class="mkt-footer-brand">{escape(BRAND)}</div>'
        f'<p class="mkt-footer-lede">{escape(_t(labels, "mkt_footer_lede"))}</p>'
        f'<code class="mkt-footer-cmd">{escape(PIP_INSTALL)}</code>'
        "</div>"
        "<div>"
        f'<div class="mkt-footer-head">{escape(_t(labels, "mkt_footer_product"))}</div>'
        '<div class="mkt-footer-links">'
        f'<a href="{escape(prefix)}#features">{escape(_t(labels, "mkt_nav_features"))}</a>'
        f'<a href="{escape(_page_href(site, "how-it-works"))}">{escape(_t(labels, "mkt_how_title"))}</a>'
        f'<a href="{escape(_page_href(site, "engines"))}">{escape(_t(labels, "mkt_nav_engines"))}</a>'
        f'<a href="{escape(_page_href(site, "engines"))}#benchmark">{escape(_t(labels, "mkt_nav_benchmark"))}</a>'
        f'<a href="{escape(prefix)}#formats">{escape(_t(labels, "mkt_nav_formats"))}</a>'
        f'<a href="{escape(prefix)}#studio">{escape(_t(labels, "mkt_shots_kicker"))}</a>'
        "</div></div>"
        "<div>"
        f'<div class="mkt-footer-head">{escape(_t(labels, "mkt_footer_links"))}</div>'
        '<div class="mkt-footer-links">'
        f'<a href="{escape(_GITHUB)}" target="_blank" rel="noopener">{escape(_t(labels, "mkt_github"))}</a>'
        f'<a href="{escape(_page_href(site, "roadmap"))}">{escape(_t(labels, "mkt_roadmap"))}</a>'
        f'<a href="{escape(_page_href(site, "api-docs"))}">{escape(_t(labels, "mkt_api_docs"))}</a>'
        f'<a href="{escape(_page_href(site, "tools"))}">{escape(_t(labels, "mkt_free_tools"))}</a>'
        f'<a href="{LEADERBOARD_URL}" target="_blank" rel="noopener">'
        f'{escape(_t(labels, "mkt_nav_leaderboard"))}</a>'
        f'<a href="{escape(_page_href(site, "for-coding-agents"))}">{escape(_t(labels, "mkt_nav_agents"))}</a>'
        f'<a href="{escape(_page_href(site, "hardcoded-strings"))}">{escape(_t(labels, "mkt_nav_hardcoded"))}</a>'
        f'<a href="{escape(_page_href(site, "screenshots"))}">{escape(_t(labels, "mkt_nav_screens"))}</a>'
        f'<a href="{escape(_page_href(site, "vs-hosted-tms"))}">{escape(_t(labels, "mkt_nav_vs_tms"))}</a>'
        f'<a href="{escape(_GITHUB)}/blob/{_BRANCH}/LICENSE" target="_blank" '
        f'rel="noopener">{escape(_t(labels, "mkt_mit_license"))}</a>'
        "</div></div>"
        "</div>"
        '<div class="mkt-wrap mkt-footer-bar">'
        f"<span>{escape(_t(labels, 'mkt_footer_copyright').format(year=year, brand=BRAND))} "
        f"{escape(_t(labels, 'mkt_mit_license'))}.</span>"
        f'<a href="{escape(editor_href)}">{escape(_t(labels, editor_key))}</a>'
        "</div>"
        "</footer>"
    )
    page_title = f"{title} — {BRAND}"
    meta_desc = description or _t(labels, "mkt_meta_description")
    if site is None:
        head_extra = document_style_links()
    else:
        if current_id == "landing":
            page_title = _t(labels, "mkt_meta_title")
        head_extra = (
            seo_head(
                site, current_id, title=page_title,
                description=meta_desc,
                brand=BRAND, repo_url=GITHUB_URL, version=__version__,
            )
            + f'<link rel="stylesheet" href="{escape(site.asset("site.css"))}">'
        )
    return (
        "<!DOCTYPE html>"
        f"{_html_open(site)}"
        "<head>"
        '<meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(page_title)}</title>"
        f"{head_extra}"
        "</head>"
        '<body class="public-body mkt-body">'
        '<header class="public-header mkt-header">'
        f'<a class="brand" href="{escape(_page_href(site, "landing"))}">{escape(BRAND)}</a>'
        f'<nav class="public-nav" aria-label="{escape(_t(labels, "mkt_on_this_page"))}">{"".join(nav)}</nav>'
        f'<a class="btn btn-ghost mkt-gh" href="{escape(_GITHUB)}" '
        f'target="_blank" rel="noopener">{escape(_t(labels, "mkt_github"))}</a>'
        f'<a class="btn btn-primary public-open" href="{escape(editor_href)}">'
        f'{escape(_t(labels, editor_key))}</a>'
        f"{_language_links(site, current_id, short=True)}"
        "</header>"
        f"{main_html}"
        f"{footer}"
        f"{_language_links(site, current_id)}"
        "</body>"
        "</html>"
    )


def _stat(num: str, label: str, *, accent: bool = False) -> str:
    cls = "mkt-stat-num accent" if accent else "mkt-stat-num"
    return (
        '<div class="mkt-stat">'
        f'<div class="{cls}">{escape(num)}</div>'
        f'<div class="mkt-stat-label">{escape(label)}</div>'
        "</div>"
    )


def _hero_demo(labels: dict[str, str], shown_app: str) -> str:
    """Before/after: one hardcoded button label becomes three validated locales.

    Illustrative strings only (the same sentence in each language); no invented
    catalogue counts (W-11).
    """
    def line(cls: str, text: str) -> str:
        return f'<span class="{cls}">{escape(text)}</span>'

    rows = "\n".join((
        line("demo-comment", "// src/Checkout.tsx"),
        line("demo-hit", "<button>Pay {total} now</button>"),
        "",
        line("demo-cmd", "$ llm-localizator agent-hardcoded"),
        line("demo-warn", "! high confidence · Checkout.tsx:42"),
        "",
        line("demo-cmd", "$ llm-localizator translate --locales de,pl,ja"),
        line("demo-ok", "de  Jetzt {total} bezahlen"),
        line("demo-ok", "pl  Zapłać {total} teraz"),
        line("demo-ok", "ja  今すぐ{total}を支払う"),
        "",
        line("demo-cmd", "$ llm-localizator validate"),
        line("demo-ok", "✓ placeholders · plurals · markup · length"),
        "",
        line("demo-cmd", "$ llm-localizator web"),
        line("demo-comment", f"  → {shown_app}"),
    ))
    return (
        '<div class="mkt-terminal card mkt-demo">'
        f'<div class="mkt-terminal-bar">{escape(_t(labels, "mkt_terminal"))}</div>'
        f'<pre class="mkt-terminal-body"><code>{rows}</code></pre>'
        "</div>"
    )


def _agents_section(labels: dict[str, str], site: StaticSite | None) -> str:
    steps = "".join(
        '<li class="mkt-sup-step">'
        f'<span class="mkt-sup-num">{i:02d}</span>'
        f'<strong>{escape(_t(labels, t))}</strong>'
        f"<span>{escape(_t(labels, b))}</span></li>"
        for i, (t, b) in enumerate(_AGENT_STEPS, start=1)
    )
    return (
        '<section class="mkt-section mkt-section-dark" id="agents">'
        '<div class="mkt-wrap mkt-sup-grid">'
        "<div>"
        f'<span class="kicker">{escape(_t(labels, "mkt_nav_supervise"))}</span>'
        f'<h2>{escape(_t(labels, "mkt_sup_h2"))}</h2>'
        f'<p class="lede">{escape(_t(labels, "mkt_sup_lede"))}</p>'
        f'<a class="btn btn-on-accent" href="{escape(_page_href(site, "for-coding-agents"))}">'
        f'{escape(_t(labels, "mkt_sup_cta"))}</a>'
        "</div>"
        f'<ol class="mkt-sup-steps">{steps}</ol>'
        "</div></section>"
    )


def _compare_section(labels: dict[str, str], site: StaticSite | None) -> str:
    heads = '<th scope="col"></th>' + "".join(
        f'<th scope="col"{" class=\"is-us\"" if key == "mkt_cmp_col_us" else ""}>{escape(_t(labels, key))}</th>'
        for key in ("mkt_cmp_col_us", "mkt_cmp_col_tms", "mkt_cmp_col_ext")
    )
    rows = "".join(
        f'<tr><th scope="row">{escape(_t(labels, row))}</th>'
        f'<td class="is-us">{escape(_t(labels, us))}</td>'
        f"<td>{escape(_t(labels, tms))}</td><td>{escape(_t(labels, ext))}</td></tr>"
        for row, us, tms, ext in _COMPARE_ROWS
    )
    return (
        '<section class="mkt-section" id="compare">'
        '<div class="mkt-wrap">'
        f'<span class="kicker">{escape(_t(labels, "mkt_nav_compare"))}</span>'
        f'<h2>{escape(_t(labels, "mkt_cmp_h2"))}</h2>'
        '<div class="mkt-table-wrap"><table class="api-table mkt-compare">'
        f"<thead><tr>{heads}</tr></thead><tbody>{rows}</tbody></table></div>"
        f'<p class="public-meta"><a href="{escape(_page_href(site, "vs-hosted-tms"))}">'
        f'{escape(_t(labels, "mkt_cmp_more"))}</a> · '
        f'<a href="{escape(_page_href(site, "engines"))}">{escape(_t(labels, "mkt_cmp_engines_link"))}</a></p>'
        "</div></section>"
    )


def render_engines(*, app_port: int = DEFAULT_APP_PORT, site: StaticSite | None = None) -> str:
    """Engines table and scanner benchmark: the detail page behind the landing."""
    labels = _mkt_labels()
    main = (
        '<main class="mkt-main" id="engines-page" data-page="engines">'
        '<div class="mkt-wrap mkt-page-head">'
        f'<h1>{escape(_t(labels, "mkt_engines_page_title"))}</h1>'
        "</div>"
        f"{engines_section(labels)}"
        f"{bench_section(labels, _DOCS)}"
        "</main>"
    )
    return _public_chrome(
        "engines", _t(labels, "mkt_engines_page_title"), main,
        app_port=app_port, site=site, description=_t(labels, "mkt_engines_page_meta"),
    )


def render_landing(*, app_port: int = DEFAULT_APP_PORT, site: StaticSite | None = None) -> str:
    labels = _mkt_labels()
    formats = format_ids()
    n_formats = len(formats)
    cmd = install_command()
    app = app_base(app_port)
    editor_href, editor_key = _editor_cta(site, app)
    shown_app = app if site is None else _t(labels, "mkt_web_opens")

    format_cells = "".join(
        f'<div class="mkt-format-cell" data-format="{escape(fmt)}">'
        + (
            f'<a class="mkt-format-id" href="{escape(_page_href(site, format_route(fmt)))}">{escape(fmt)}</a>'
            if fmt in FORMAT_BY_ID else f'<div class="mkt-format-id">{escape(fmt)}</div>'
        )
        + f'<div class="mkt-format-blurb">{escape(_t(labels, FORMAT_BLURBS[fmt]) if fmt in FORMAT_BLURBS else "")}</div>'
        + "</div>"
        for fmt in formats
    )
    feature_html = "".join(
        f'<li class="feature-card card mkt-feature">'
        f'<div class="card-kicker">{escape(num)}</div>'
        f'<div class="card-title">{escape(_t(labels, title_key))}</div>'
        f'<div class="card-body">{escape(_t(labels, body_key))}</div></li>'
        for num, title_key, body_key in _LANDING_FEATURES
    )
    how_steps = (
        ("01", "mkt_how_01_t", "mkt_how_01_b", "mkt_how_01_c"),
        ("02", "mkt_how_02_t", "mkt_how_02_b", "mkt_how_02_c"),
        ("03", "mkt_how_03_t", "mkt_how_03_b", "mkt_how_03_c"),
        ("04", "mkt_how_04_t", "mkt_how_04_b", "mkt_how_04_c"),
    )
    how_html = "".join(
        '<div class="mkt-how-card">'
        f'<div class="mkt-how-num">{escape(num)}</div>'
        f'<div class="mkt-how-title">{escape(_t(labels, title_key))}</div>'
        f'<p class="mkt-how-body">{escape(_t(labels, body_key))}</p>'
        f'<div class="mkt-how-cmd">{escape(_t(labels, cmd_key))}</div>'
        "</div>"
        for num, title_key, body_key, cmd_key in how_steps
    )
    cta_points = ("mkt_cta_1", "mkt_cta_2", "mkt_cta_3", "mkt_cta_4")
    n_engines = len(builtin_engines())
    cta_html = "".join(
        f'<div class="mkt-cta-point"><span class="mkt-check" aria-hidden="true">'
        f"</span><span>{escape(_t(labels, key))}</span></div>"
        for key in cta_points
    )
    reqs = ("mkt_req_1", "mkt_req_2", "mkt_req_3")
    reqs_html = "".join(
        f'<div class="mkt-req"><span class="mkt-check accent" aria-hidden="true">'
        f"</span>{escape(_t(labels, key))}</div>"
        for key in reqs
    )
    quick_start = "\n".join((
        f"# 1. {_t(labels, 'mkt_qs_install')}",
        f"$ {PIP_INSTALL}",
        "",
        f"# 2. {_t(labels, 'mkt_qs_project')}",
        "$ cd my-app",
        "$ llm-localizator init",
        "",
        f"# 3. {_t(labels, 'mkt_qs_find')}",
        "$ llm-localizator agent-hardcoded",
        "",
        f"# 4. {_t(labels, 'mkt_qs_validate')}",
        "$ llm-localizator validate",
        "",
        f"# 5. {_t(labels, 'mkt_qs_engine')}",
        "$ llm-localizator engine recommend",
        "$ llm-localizator translate --locales de,pl",
        "",
        f"# 6. {_t(labels, 'mkt_qs_review')}",
        "$ llm-localizator web",
        f"  → {shown_app}",
    ))

    main = (
        '<main class="mkt-main" id="landing" data-page="landing">'
        '<section class="mkt-hero">'
        '<div class="mkt-wrap hero-grid">'
        "<div>"
        f'<p class="kicker mkt-badge">{escape(_t(labels, "mkt_badge_oss"))}</p>'
        f'<h1>{escape(_t(labels, "mkt_hero_v2_h1"))}</h1>'
        f'<p class="lede">{escape(_t(labels, "mkt_hero_v2_lede"))}</p>'
        '<div class="mkt-hero-actions">'
        f'<a class="btn btn-primary" href="#install">{escape(_t(labels, "mkt_cta_get_started"))}</a>'
        f'<a class="btn btn-ghost" href="#studio">{escape(_t(labels, "mkt_cta_see_studio"))}</a>'
        "</div>"
        f'<pre class="install-cmd"><code>{escape(cmd)}</code></pre>'
        f'<p class="public-meta">{escape(_t(labels, "mkt_package"))} '
        f'<span data-version="{escape(__version__)}">'
        f"{escape(_t(labels, 'mkt_version_prefix'))}{escape(__version__)}</span> · "
        f'<a href="{escape(_GITHUB)}" target="_blank" rel="noopener">{escape(_t(labels, "mkt_star_github"))}</a></p>'
        "</div>"
        f"{_hero_demo(labels, shown_app)}"
        "</div>"
        "</section>"
        f'<section class="mkt-stats" aria-label="{escape(_t(labels, "mkt_highlights"))}">'
        '<div class="mkt-wrap mkt-stats-grid">'
        f"{_stat('$0', _t(labels, 'mkt_stat_v2_price'), accent=True)}"
        f"{_stat('0', _t(labels, 'mkt_stat_v2_telemetry'))}"
        f"{_stat(str(n_formats), _t(labels, 'mkt_stat_formats'))}"
        f"{_stat(str(n_engines), _t(labels, 'mkt_stat_engines'))}"
        "</div>"
        "</section>"
        '<section class="mkt-section" id="how">'
        '<div class="mkt-wrap">'
        f'<span class="kicker">{escape(_t(labels, "mkt_nav_how"))}</span>'
        f'<h2>{escape(_t(labels, "mkt_how_v2_h2"))}</h2>'
        f'<p class="lede">{escape(_t(labels, "mkt_how_v2_lede"))}</p>'
        f'<div class="mkt-how-grid">{how_html}</div>'
        "</div>"
        "</section>"
        f"{_agents_section(labels, site)}"
        '<section class="mkt-section mkt-section-alt" id="features">'
        '<div class="mkt-wrap">'
        '<div class="mkt-section-head">'
        "<div>"
        f'<span class="kicker">{escape(_t(labels, "mkt_nav_features"))}</span>'
        f'<h2>{escape(_t(labels, "mkt_features_h2"))}</h2>'
        "</div>"
        f'<p class="lede">{escape(_t(labels, "mkt_features_lede"))}</p>'
        "</div>"
        f'<ul class="feature-grid mkt-feature-grid">{feature_html}</ul>'
        "</div>"
        "</section>"
        f"{shots_section(labels, site)}"
        f"{_compare_section(labels, site)}"
        '<section class="mkt-section" id="formats">'
        '<div class="mkt-wrap">'
        f'<span class="kicker">{escape(_t(labels, "mkt_formats_kicker"))}</span>'
        f'<div class="mkt-format-grid">{format_cells}</div>'
        f'<p><a href="{escape(_page_href(site, "formats"))}">{escape(_t(labels, "mkt_fp_hub_link"))} →</a></p>'
        f'<p class="lede">{escape(_t(labels, "mkt_formats_lede"))}</p>'
        "</div>"
        "</section>"
        '<section class="mkt-section mkt-section-alt" id="install">'
        '<div class="mkt-wrap mkt-install-grid">'
        "<div>"
        f'<span class="kicker">{escape(_t(labels, "mkt_get_started"))}</span>'
        f'<h2>{escape(_t(labels, "mkt_install_h2"))}</h2>'
        f'<p class="lede">{escape(_t(labels, "mkt_install_lede"))}</p>'
        f'<div class="mkt-reqs">{reqs_html}</div>'
        f'<h3 class="mkt-ask-agent-h">{escape(_t(labels, "mkt_ask_agent_h3"))}</h3>'
        f'<p class="lede">{escape(_t(labels, "mkt_ask_agent_lede"))}</p>'
        f'<pre class="install-cmd"><code>{escape(_t(labels, "mkt_ask_agent_prompt"))}</code></pre>'
        f'<a class="btn btn-primary" href="{escape(_GITHUB)}" target="_blank" '
        f'rel="noopener">{escape(_t(labels, "mkt_star_github"))}</a>'
        "</div>"
        '<div class="mkt-terminal card">'
        f'<div class="mkt-terminal-bar">{escape(_t(labels, "mkt_quick_start"))}</div>'
        f'<pre class="mkt-terminal-body"><code>{escape(quick_start)}</code></pre>'
        "</div>"
        "</div>"
        "</section>"
        '<section class="mkt-cta">'
        '<div class="mkt-wrap mkt-cta-grid">'
        "<div>"
        f'<h2>{escape(_t(labels, "mkt_cta_h2"))}</h2>'
        f'<p class="mkt-cta-lede">{escape(_t(labels, "mkt_cta_lede"))}</p>'
        '<div class="mkt-hero-actions">'
        f'<a class="btn btn-on-accent" href="{escape(_GITHUB)}" target="_blank" '
        f'rel="noopener">{escape(_t(labels, "mkt_view_github_arrow"))}</a>'
        f'<a class="btn btn-ghost-on-accent" href="{escape(editor_href)}">'
        f'{escape(_t(labels, "mkt_try_demo" if site is None else editor_key))}</a>'
        "</div>"
        "</div>"
        f'<div class="mkt-cta-points">{cta_html}</div>'
        "</div>"
        "</section>"
        "</main>"
    )
    return _public_chrome("landing", "Landing", main, app_port=app_port, site=site)


def render_how_it_works(*, app_port: int = DEFAULT_APP_PORT, site: StaticSite | None = None) -> str:
    labels = _mkt_labels()
    steps = "".join(
        f'<li class="pipeline-step card"><h2>{escape(_t(labels, title_key))}</h2>'
        f"<p>{escape(_t(labels, body_key))}</p></li>"
        for title_key, body_key in _PIPELINE_STEPS
    )
    href, key = _editor_cta(site, app_base(app_port))
    if site is None:
        key = "mkt_open_review"
    main = (
        '<main class="public-main" id="how-it-works" data-page="how-it-works">'
        f'<h1>{escape(_t(labels, "mkt_how_title"))}</h1>'
        f'<p class="lede">{escape(_t(labels, "mkt_how_sub"))}</p>'
        f'<ol class="pipeline-list">{steps}</ol>'
        f'<p><a class="btn btn-primary" href="{escape(href)}">'
        f'{escape(_t(labels, key))}</a></p>'
        "</main>"
    )
    return _public_chrome(
        "how-it-works", _t(labels, "mkt_how_title"), main, app_port=app_port, site=site,
    )


def render_roadmap(*, app_port: int = DEFAULT_APP_PORT, site: StaticSite | None = None) -> str:
    # Public roadmap from marketing_content/roadmap.json in both modes; the
    # internal W-01..W-12 phases stay available through phase_statuses().
    labels = _mkt_labels()
    main = (
        '<main class="public-main" id="roadmap" data-page="roadmap">'
        f'<h1>{escape(_t(labels, "mkt_roadmap"))}</h1>'
        f'<p class="lede">{escape(_t(labels, "mkt_roadmap_lede"))}</p>'
        f"{roadmap_list(labels, _PAGE_LOCALE.get())}"
        "</main>"
    )
    return _public_chrome(
        "roadmap", _t(labels, "mkt_roadmap"), main, app_port=app_port, site=site,
    )


def _api_code(text: str) -> str:
    """Escape a sample and colour keys, strings, numbers and // comments."""
    tokens = re.compile(
        r'(?P<c>//[^\n]*)|(?P<k>"[^"\n]*"(?=\s*:))|(?P<s>"[^"\n]*"|\'[^\'\n]*\')'
        r"|(?P<v>\b(?:true|false|null|\d+(?:\.\d+)?)\b)"
    )
    out: list[str] = []
    pos = 0
    for m in tokens.finditer(text):
        out.append(escape(text[pos:m.start()]))
        out.append(f'<span class="{m.lastgroup}">{escape(m.group())}</span>')
        pos = m.end()
    out.append(escape(text[pos:]))
    return f'<pre class="api-code"><code>{"".join(out)}</code></pre>'


def _api_label(text: str) -> str:
    return f'<div class="api-label">{escape(text)}</div>'


def _api_method(method: str) -> str:
    return f'<span class="api-method {escape(method.lower())}">{escape(method)}</span>'


def render_api_docs(*, app_port: int = DEFAULT_APP_PORT, site: StaticSite | None = None) -> str:
    labels = _mkt_labels()
    base = app_base(app_port) if site is None else PUBLIC_SERVER
    grouped: dict[str, list[tuple[str, str, str]]] = {g: [] for g in API_GROUP_ORDER}
    for route in API_ROUTES:
        grouped[api_group(route[1])].append(route)

    side: list[str] = []
    quick: list[str] = []
    for group, routes in grouped.items():
        if not routes:
            continue
        side.append(f'<div class="api-side-head">{escape(group)}</div>')
        quick.append(
            f'<tr class="api-group-row"><th colspan="3">{escape(group)}</th></tr>'
        )
        for method, path, purpose in routes:
            anchor = api_anchor(method, path)
            # Only endpoints with a detail section get an anchor link.
            if (method, path) in API_DETAILS:
                side.append(
                    f'<a class="api-side-link" href="#{anchor}">'
                    f"{_api_method(method)}<span>{escape(path)}</span></a>"
                )
                path_cell = (
                    f'<a class="api-path" href="#{anchor}" '
                    f'data-api-path="{escape(path)}">{escape(path)}</a>'
                )
            else:
                path_cell = (
                    f'<code class="api-path" data-api-path="{escape(path)}">'
                    f"{escape(path)}</code>"
                )
            quick.append(
                "<tr>"
                f"<td>{_api_method(method)}</td>"
                f"<td>{path_cell}</td>"
                f"<td>{escape(purpose)}</td>"
                "</tr>"
            )

    purposes = {(m, p): t for m, p, t in API_ROUTES}
    details: list[str] = []
    for (method, path), info in API_DETAILS.items():
        head = (
            '<div class="api-endpoint-head">'
            f"{_api_method(method)}<code>{escape(path)}</code>"
            f"<span>{escape(purposes.get((method, path), ''))}</span></div>"
        )
        left: list[str] = []
        if info.get("params"):
            rows = "".join(
                f"<tr><td><code>{escape(n)}</code></td><td>{escape(d)}</td></tr>"
                for n, d in info["params"]
            )
            left.append(
                _api_label(_t(labels, "mkt_api_query_params"))
                + f'<table class="api-params">{rows}</table>'
            )
        def sample(text: str) -> str:
            # The export has no loopback server; samples name a placeholder host.
            return text if site is None else text.replace(app_base(), PUBLIC_SERVER)

        left.append(_api_label(_t(labels, "mkt_api_example_req")) + _api_code(sample(info["request"])))
        right = [_api_label(_t(labels, "mkt_api_response")) + _api_code(sample(info["response"]))]
        note_key = info.get("note_key")
        if note_key:
            right.append(f'<div class="api-note">{_t(labels, note_key)}</div>')
        elif info.get("note"):
            right.append(f'<div class="api-note">{sample(info["note"])}</div>')
        details.append(
            f'<section class="api-endpoint" id="{api_anchor(method, path)}">'
            f'{head}<div class="api-cols"><div>{"".join(left)}</div>'
            f'<div>{"".join(right)}</div></div></section>'
        )

    chips = (
        ("mkt_api_base_url", base),
        ("mkt_api_auth_header", _t(labels, "mkt_api_token_sample")),
        ("mkt_api_content_type", "application/json"),
        ("mkt_api_version", f"v{__version__}"),
    )
    chips_html = "".join(
        f'<div class="api-chip">{_api_label(_t(labels, label_key))}<code>{escape(value)}</code></div>'
        for label_key, value in chips
    )
    main = (
        '<main class="api-docs" id="api-docs" data-page="api-docs">'
        '<header class="api-hero"><div class="mkt-wrap">'
        f'<h1>{escape(_t(labels, "mkt_api_ref"))}</h1>'
        f'<p class="lede">{escape(_t(labels, "mkt_api_lede"))}</p>'
        f'<div class="api-chips">{chips_html}</div>'
        "</div></header>"
        '<div class="mkt-wrap api-layout">'
        f'<aside class="api-side" aria-label="{escape(_t(labels, "mkt_endpoints"))}">'
        f'{"".join(side)}</aside>'
        '<div class="api-content">'
        f'{"".join(details)}'
        '<section class="api-quick">'
        f'{_api_label(_t(labels, "mkt_api_quick"))}'
        '<table class="api-table"><thead><tr>'
        f'<th>{escape(_t(labels, "mkt_th_method"))}</th>'
        f'<th>{escape(_t(labels, "mkt_th_path"))}</th>'
        f'<th>{escape(_t(labels, "mkt_th_desc"))}</th></tr></thead>'
        f'<tbody>{"".join(quick)}</tbody></table>'
        f'<p class="public-meta">{escape(_t(labels, "mkt_see_also"))} '
        f'{_t(labels, "chrome_docs_web_md_and_docs_cli_md")} '
        f'{escape(_t(labels, "mkt_in_repo"))}</p>'
        "</section></div></div>"
        "</main>"
    )
    return _public_chrome(
        "api-docs", _t(labels, "mkt_api_docs"), main, app_port=app_port, site=site,
    )


_TOOLS_SCRIPT = r"""
(function () {
  var PRICES = __PRICES__;
  var PH = /\{\{?\s*[\w.]+\s*\}\}?|%(?:\d+\$)?[sdif@]|\$\{[^}]+\}/g;
  function toks(t) { return (t.match(PH) || []).slice().sort(); }
  function diff(a, b) {
    var left = b.slice(), out = [];
    a.forEach(function (x) {
      var i = left.indexOf(x);
      if (i < 0) out.push(x); else left.splice(i, 1);
    });
    return { missing: out, extra: left };
  }
  var src = document.getElementById("tool-src"),
      tgt = document.getElementById("tool-tgt"),
      res = document.getElementById("tool-ph-result");
  function check() {
    var d = diff(toks(src.value), toks(tgt.value));
    if (!src.value && !tgt.value) { res.textContent = ""; return; }
    res.textContent = (d.missing.length || d.extra.length)
      ? "Missing: " + (d.missing.join(" ") || "none") +
        " | Unexpected: " + (d.extra.join(" ") || "none")
      : "Placeholders match.";
  }
  src.addEventListener("input", check);
  tgt.addEventListener("input", check);
  var chars = document.getElementById("tool-chars"),
      model = document.getElementById("tool-model"),
      cost = document.getElementById("tool-cost");
  Object.keys(PRICES).forEach(function (m) {
    var o = document.createElement("option");
    o.value = m; o.textContent = m; model.appendChild(o);
  });
  function price() {
    var p = PRICES[model.value], n = Math.max(0, +chars.value || 0);
    if (!p) { cost.textContent = ""; return; }
    var tok = n / 4;
    var usd = (tok * p[0] + tok * p[1]) / 1e6;
    cost.textContent = "About $" + usd.toFixed(usd < 1 ? 4 : 2) +
      " (" + Math.round(tok) + " tokens in, same out)";
  }
  chars.addEventListener("input", price);
  model.addEventListener("change", price);
  price();
})();
"""


def render_tools(*, app_port: int = DEFAULT_APP_PORT, site: StaticSite | None = None) -> str:
    """Free utility pages: placeholder check and cost calculator, client-side only."""
    from ..catalog.pricing import PRICE_AS_OF, _TOKEN_PRICES

    prices = {
        m: [p.input_per_million, p.output_per_million]
        for m, p in sorted(_TOKEN_PRICES.items())
    }
    script = _TOOLS_SCRIPT.replace(
        "__PRICES__", json.dumps(prices).replace("</", "<" + chr(92) + "/"),
    )
    labels = _mkt_labels()
    main = (
        '<main class="public-main" id="tools" data-page="tools">'
        f'<h1>{escape(_t(labels, "mkt_free_tools"))}</h1>'
        f'<p class="lede">{escape(_t(labels, "mkt_tools_lede"))}</p>'
        f'<section class="card"><h2>{escape(_t(labels, "mkt_placeholder_check"))}</h2>'
        f'<label for="tool-src">{escape(_t(labels, "mkt_tool_source"))}</label>'
        '<textarea id="tool-src" rows="3"></textarea>'
        f'<label for="tool-tgt">{escape(_t(labels, "mkt_tool_translation"))}</label>'
        '<textarea id="tool-tgt" rows="3"></textarea>'
        '<p id="tool-ph-result" role="status"></p></section>'
        f'<section class="card"><h2>{escape(_t(labels, "mkt_cloud_cost"))}</h2>'
        f'<label for="tool-chars">{escape(_t(labels, "mkt_chars_translate"))}</label>'
        '<input id="tool-chars" type="number" min="0" value="10000">'
        f'<label for="tool-model">{escape(_t(labels, "mkt_tool_model"))}</label>'
        '<select id="tool-model"></select>'
        '<p id="tool-cost" role="status"></p>'
        f'<p>{escape(_t(labels, "mkt_tools_prices").format(as_of=PRICE_AS_OF))}</p></section>'
        f"{_tqdaemon_card(labels, 'mkt_tq_body')}"
        f"<script>{script}</script>"
        "</main>"
    )
    return _public_chrome(
        "tools", _t(labels, "mkt_free_tools"), main, app_port=app_port, site=site,
    )


TQDAEMON_URL = "https://tqdaemon.dev/"


def _tqdaemon_card(labels: dict[str, str], body_key: str) -> str:
    """Card telling readers that long jobs can run in tqdaemon (optional queue)."""
    return (
        f'<section class="card" id="tqdaemon"><h2>{escape(_t(labels, "mkt_tq_title"))}</h2>'
        f"<p>{escape(_t(labels, body_key))}</p>"
        f'<p><a href="{TQDAEMON_URL}" rel="noopener">{escape(_t(labels, "mkt_tq_link"))}</a></p></section>'
    )


def _topic_page(
    route_id: str,
    *,
    title_key: str,
    lede_key: str,
    body_keys: list[str],
    meta_key: str,
    app_port: int,
    site: StaticSite | None,
    extra: str = "",
) -> str:
    """Simple keyword landing: h1, lede, then one section per body key (plus optional ready-made ``extra`` HTML)."""
    labels = _mkt_labels()
    sections = "".join(
        f"<section class=\"card\"><p>{escape(_t(labels, key))}</p></section>"
        for key in body_keys
    ) + extra
    cta = (
        f'<p><a class="btn btn-primary" href="{escape(_page_href(site, "landing"))}">'
        f'{escape(_t(labels, "mkt_try_demo"))}</a></p>'
    )
    main = (
        f'<main class="public-main" id="{escape(route_id)}" data-page="{escape(route_id)}">'
        f"<h1>{escape(_t(labels, title_key))}</h1>"
        f'<p class="lede">{escape(_t(labels, lede_key))}</p>'
        f"{sections}{cta}</main>"
    )
    return _public_chrome(
        route_id, _t(labels, title_key), main,
        app_port=app_port, site=site, description=_t(labels, meta_key),
    )


def render_vs_hosted_tms(*, app_port: int = DEFAULT_APP_PORT, site: StaticSite | None = None) -> str:
    return _topic_page(
        "vs-hosted-tms",
        title_key="mkt_vs_title",
        lede_key="mkt_vs_lede",
        body_keys=["mkt_vs_body_1", "mkt_vs_body_2", "mkt_vs_body_3"],
        meta_key="mkt_vs_meta",
        app_port=app_port, site=site,
    )


def render_hardcoded_strings(*, app_port: int = DEFAULT_APP_PORT, site: StaticSite | None = None) -> str:
    return _topic_page(
        "hardcoded-strings",
        title_key="mkt_hc_title",
        lede_key="mkt_hc_lede",
        body_keys=["mkt_hc_body_1", "mkt_hc_body_2", "mkt_hc_body_3", "mkt_hc_body_4"],
        meta_key="mkt_hc_meta",
        app_port=app_port, site=site,
    )


def render_screenshots(*, app_port: int = DEFAULT_APP_PORT, site: StaticSite | None = None) -> str:
    return _topic_page(
        "screenshots",
        title_key="mkt_scr_title",
        lede_key="mkt_scr_lede",
        body_keys=["mkt_scr_body_1", "mkt_scr_body_2", "mkt_scr_body_3", "mkt_scr_body_4"],
        meta_key="mkt_scr_meta",
        app_port=app_port, site=site,
    )


def render_for_coding_agents(*, app_port: int = DEFAULT_APP_PORT, site: StaticSite | None = None) -> str:
    return _topic_page(
        "for-coding-agents",
        title_key="mkt_agents_title",
        lede_key="mkt_agents_lede",
        body_keys=["mkt_agents_body_1", "mkt_agents_body_2", "mkt_agents_body_3"],
        meta_key="mkt_agents_meta",
        app_port=app_port, site=site,
        extra=_tqdaemon_card(_mkt_labels(), "mkt_tq_agents_body"),
    )


def render_guide_nextjs(*, app_port: int = DEFAULT_APP_PORT, site: StaticSite | None = None) -> str:
    return _topic_page(
        "guide-nextjs-ollama",
        title_key="mkt_g_next_title",
        lede_key="mkt_g_next_lede",
        body_keys=["mkt_g_next_body_1", "mkt_g_next_body_2", "mkt_g_next_body_3"],
        meta_key="mkt_g_next_meta",
        app_port=app_port, site=site,
    )


def render_guide_pseudo(*, app_port: int = DEFAULT_APP_PORT, site: StaticSite | None = None) -> str:
    return _topic_page(
        "guide-pseudo-localization",
        title_key="mkt_g_pseudo_title",
        lede_key="mkt_g_pseudo_lede",
        body_keys=["mkt_g_pseudo_body_1", "mkt_g_pseudo_body_2", "mkt_g_pseudo_body_3"],
        meta_key="mkt_g_pseudo_meta",
        app_port=app_port, site=site,
    )


FAQ_ITEMS = (("mkt_faq_q1", "mkt_faq_a1"), ("mkt_faq_q2", "mkt_faq_a2"),
             ("mkt_faq_q3", "mkt_faq_a3"), ("mkt_faq_q4", "mkt_faq_a4"))


def faq_jsonld(labels: dict[str, str]) -> str:
    """FAQPage structured data; it repeats exactly what the page shows."""
    import json

    data = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": _t(labels, q),
             "acceptedAnswer": {"@type": "Answer", "text": _t(labels, a)}}
            for q, a in FAQ_ITEMS
        ],
    }
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "</script>"


def render_faq(*, app_port: int = DEFAULT_APP_PORT, site: StaticSite | None = None) -> str:
    labels = _mkt_labels()
    sections = "".join(
        f'<section class="card"><h2>{escape(_t(labels, q))}</h2><p>{escape(_t(labels, a))}</p></section>'
        for q, a in FAQ_ITEMS
    )
    main = (
        '<main class="public-main" id="faq" data-page="faq">'
        f"<h1>{escape(_t(labels, 'mkt_faq_title'))}</h1>"
        f'<p class="lede">{escape(_t(labels, "mkt_faq_lede"))}</p>{sections}</main>'
    )
    html = _public_chrome(
        "faq", _t(labels, "mkt_faq_title"), main,
        app_port=app_port, site=site, description=_t(labels, "mkt_faq_meta"),
    )
    return html.replace("</head>", faq_jsonld(labels) + "</head>", 1)


def _fill(text: str, **slots: str) -> str:
    """Put values into ``{slot}`` places of a catalogue string (str.format would choke on stray braces)."""
    for name, value in slots.items():
        text = text.replace("{" + name + "}", value)
    return text


def _format_links(site: StaticSite | None, labels: dict[str, str], skip: str = "") -> str:
    items = "".join(
        f'<li><a href="{escape(_page_href(site, format_route(p.fmt)))}">{escape(p.name)}</a> '
        f'<code>{escape(p.fmt)}</code></li>'
        for p in FORMAT_PAGES if p.fmt != skip
    )
    return f'<ul class="mkt-format-links">{items}</ul>'


def render_formats_hub(*, app_port: int = DEFAULT_APP_PORT, site: StaticSite | None = None) -> str:
    labels = _mkt_labels()
    count = str(len(FORMAT_PAGES))
    title = _t(labels, "mkt_fp_hub_title")
    main = (
        '<main class="public-main" id="formats-hub" data-page="formats">'
        f"<h1>{escape(title)}</h1>"
        f'<p class="lede">{escape(_fill(_t(labels, "mkt_fp_hub_lede"), count=count))}</p>'
        f'<section class="card">{_format_links(site, labels)}</section></main>'
    )
    return _public_chrome(
        "formats", title, main, app_port=app_port, site=site,
        description=_fill(_t(labels, "mkt_fp_hub_meta"), count=count),
    )


def _render_format_page(fmt: str, *, app_port: int, site: StaticSite | None) -> str:
    labels = _mkt_labels()
    page = FORMAT_BY_ID[fmt]
    name = page.name
    title = _fill(_t(labels, "mkt_fp_title"), name=name)
    parts = [f'<p class="lede">{escape(_fill(_t(labels, "mkt_fp_lede"), name=name))}</p>']
    if page.aliases:
        parts.append(f"<p>{escape(_fill(_t(labels, 'mkt_fp_aliases'), aliases=', '.join(page.aliases)))}</p>")
    config = f'[catalog]\nformat = "{page.fmt}"\npath = "{page.layout}"'
    parts.append(
        f'<section class="card"><h2>{escape(_t(labels, "mkt_fp_setup_h"))}</h2>'
        f'<p>{escape(_t(labels, "mkt_fp_setup_p"))}</p><pre><code>{escape(config)}</code></pre>'
        f'<p>{escape(_fill(_t(labels, "mkt_fp_notes_yes" if page.notes_in_file else "mkt_fp_notes_no"), name=name))}</p>'
        + (f'<p>{escape(_fill(_t(labels, "mkt_fp_plurals"), plurals=page.plurals))}</p>' if page.plurals else "")
        + "</section>"
    )
    parts.append(
        f'<section class="card"><h2>{escape(_t(labels, "mkt_fp_checks_h"))}</h2>'
        f'<p>{escape(_t(labels, "mkt_fp_checks_p"))}</p></section>'
    )
    commands = (
        f"{PIP_INSTALL}\nllm-localizator init\n"
        "llm-localizator translate --locales de,fr\nllm-localizator validate\nllm-localizator web"
    )
    parts.append(
        f'<section class="card"><h2>{escape(_t(labels, "mkt_fp_run_h"))}</h2>'
        f"<pre><code>{escape(commands)}</code></pre></section>"
    )
    parts.append(
        f'<section class="card"><h2>{escape(_t(labels, "mkt_fp_other_h"))}</h2>'
        f"{_format_links(site, labels, skip=fmt)}</section>"
    )
    parts.append(
        f'<p><a class="btn btn-primary" href="{escape(_page_href(site, "landing"))}">'
        f'{escape(_t(labels, "mkt_try_demo"))}</a></p>'
    )
    main = (
        f'<main class="public-main" id="format-{escape(fmt)}" data-page="format">'
        f"<h1>{escape(title)}</h1>{''.join(parts)}</main>"
    )
    return _public_chrome(
        format_route(fmt), title, main, app_port=app_port, site=site,
        description=_fill(_t(labels, "mkt_fp_meta"), name=name),
    )


def _format_renderer(fmt: str):
    def render(*, app_port: int = DEFAULT_APP_PORT, site: StaticSite | None = None) -> str:
        return _render_format_page(fmt, app_port=app_port, site=site)
    return render


_RENDERERS = {
    "formats": render_formats_hub,
    **{format_route(p.fmt): _format_renderer(p.fmt) for p in FORMAT_PAGES},
    "tools": render_tools,
    "landing": render_landing,
    "how-it-works": render_how_it_works,
    "roadmap": render_roadmap,
    "api-docs": render_api_docs,
    "vs-hosted-tms": render_vs_hosted_tms,
    "faq": render_faq,
    "hardcoded-strings": render_hardcoded_strings,
    "screenshots": render_screenshots,
    "for-coding-agents": render_for_coding_agents,
    "engines": render_engines,
    "guide-nextjs-ollama": render_guide_nextjs,
    "guide-pseudo-localization": render_guide_pseudo,
}

# App-port path → marketing path (ADR-45 redirects).
MARKETING_REDIRECTS: dict[str, str] = {
    "/landing": "/",
    "/how-it-works": "/how-it-works",
    "/roadmap": "/roadmap",
    "/api-docs": "/api-docs",
    "/tools": "/tools",
    "/vs-lokalise": "/vs/hosted-tms",
    "/vs/hosted-tms": "/vs/hosted-tms",
    "/faq": "/faq",
    "/hardcoded-strings": "/hardcoded-strings",
    "/screenshots": "/screenshots",
    "/for-coding-agents": "/for-coding-agents",
    "/engines": "/engines",
    "/guides/nextjs-ollama": "/guides/nextjs-ollama",
    "/guides/pseudo-localization": "/guides/pseudo-localization",
}

# Marketing-port path → renderer id.
MARKETING_ROUTES: dict[str, str] = {
    "/": "landing",
    "/landing": "landing",
    "/how-it-works": "how-it-works",
    "/roadmap": "roadmap",
    "/api-docs": "api-docs",
    "/tools": "tools",
    "/vs/hosted-tms": "vs-hosted-tms",
    "/faq": "faq",
    "/hardcoded-strings": "hardcoded-strings",
    "/screenshots": "screenshots",
    "/for-coding-agents": "for-coding-agents",
    "/engines": "engines",
    "/guides/nextjs-ollama": "guide-nextjs-ollama",
    "/guides/pseudo-localization": "guide-pseudo-localization",
    "/formats": "formats",
    **{f"/formats/{p.fmt}": format_route(p.fmt) for p in FORMAT_PAGES},
}


def render_public(
    route_id: str, *, app_port: int = DEFAULT_APP_PORT, site: StaticSite | None = None,
) -> str:
    """Render a Public-group page, or raise KeyError."""
    token = _PAGE_LOCALE.set(site.locale if site is not None else "en")
    try:
        return _RENDERERS[route_id](app_port=app_port, site=site)
    finally:
        _PAGE_LOCALE.reset(token)


# Touch KNOWN_FORMATS so importers can assert format_ids ⊆ registry.
assert set(format_ids()) <= set(KNOWN_FORMATS)
