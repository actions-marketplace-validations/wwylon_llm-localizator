"""Static export of the public marketing pages (GitHub Pages / custom domain).

``scripts/build_site.py`` calls :func:`build_site`. The in-app marketing port
keeps rendering with ``site=None``; a :class:`StaticSite` switches the pages to
public mode: base-path links, public call-to-actions instead of the loopback
editor, a slim stylesheet and no reads from ``plan/``.
"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from .marketing_formats import format_page_dirs

DEFAULT_SITE_URL = "https://llm-localizator.dev"

# Renderer id -> path under the base path ("" is the landing page).
PAGE_DIRS: dict[str, str] = {
    "landing": "",
    "how-it-works": "how-it-works/",
    "roadmap": "roadmap/",
    "api-docs": "api-docs/",
    "tools": "tools/",
    "vs-hosted-tms": "vs/hosted-tms/",
    "faq": "faq/",
    "hardcoded-strings": "hardcoded-strings/",
    "screenshots": "screenshots/",
    "for-coding-agents": "for-coding-agents/",
    "engines": "engines/",
    "guide-nextjs-ollama": "guides/nextjs-ollama/",
    "guide-pseudo-localization": "guides/pseudo-localization/",
}
PAGE_DIRS.update(format_page_dirs())

_REPO = Path(__file__).resolve().parents[2]
_APP_CSS = Path(__file__).resolve().parent / "static" / "app.css"
_SOCIAL_PNG = _REPO / "docs" / "assets" / "social.png"
SOCIAL_IMAGE_PATH = "docs/assets/social.png"

_SYSTEM_FONTS = (
    ":root{"
    "--font-body:system-ui,-apple-system,\"Segoe UI\",Roboto,\"Helvetica Neue\",Arial,sans-serif;"
    "--font-heading:system-ui,-apple-system,\"Segoe UI\",Roboto,\"Helvetica Neue\",Arial,sans-serif;"
    "--font-mono:ui-monospace,\"Cascadia Code\",Menlo,Consolas,monospace}\n"
)


#: Every language the site can be built in: English at the root, each other one under ``/<code>/``.
#: Only UI catalogues a person can read (no pseudo-locale ``en-XX``).
ALL_SITE_LOCALES: tuple[str, ...] = ("en", "de", "fr", "pl", "ar")
#: Languages the public site is published in. English only since 2026-12-15: the translated text was never
#: reviewed by a native speaker (plan/positioning-rethink.md, A). A language comes back after human approval.
SITE_LOCALES: tuple[str, ...] = ("en",)
RTL_LOCALES = frozenset({"ar"})
_OG_LOCALE = {"en": "en_US", "de": "de_DE", "fr": "fr_FR", "pl": "pl_PL", "ar": "ar_AR"}


def locale_dir(locale: str) -> str:
    """Folder prefix of a site language ("" for English)."""
    return "" if locale == "en" else f"{locale}/"


@dataclass(frozen=True)
class StaticSite:
    """Public-mode settings for one export."""

    base_path: str = "/"
    site_url: str = DEFAULT_SITE_URL
    locale: str = "en"
    locales: tuple[str, ...] = SITE_LOCALES

    def __post_init__(self) -> None:
        base = "/" + self.base_path.strip("/") + "/"
        object.__setattr__(self, "base_path", base.replace("//", "/"))
        object.__setattr__(self, "site_url", self.site_url.rstrip("/"))

    def with_locale(self, locale: str) -> "StaticSite":
        return StaticSite(base_path=self.base_path, site_url=self.site_url, locale=locale, locales=self.locales)

    def page_path(self, route_id: str, locale: str | None = None) -> str:
        """Path of a page relative to the base path, in this (or the given) language."""
        return locale_dir(self.locale if locale is None else locale) + PAGE_DIRS[route_id]

    def page(self, route_id: str) -> str:
        """Base-path link to a page (directory index)."""
        return self.base_path + self.page_path(route_id)

    def asset(self, name: str) -> str:
        return self.base_path + name.lstrip("/")

    def absolute(self, path: str) -> str:
        """Absolute URL of a path relative to the base path."""
        return self.site_url + self.base_path + path.lstrip("/")


# ---- SEO head ----------------------------------------------------------------

#: Icon and promo image files shipped with the site (published path -> docs/assets/).
ICON_FILES = {
    "docs/assets/favicon.svg": _REPO / "docs" / "assets" / "favicon.svg",
    "docs/assets/apple-touch-icon.png": _REPO / "docs" / "assets" / "apple-touch-icon.png",
    "docs/assets/logo.svg": _REPO / "docs" / "assets" / "logo.svg",
    "docs/assets/shot-review.png": _REPO / "docs" / "assets" / "shot-review.png",
    "docs/assets/shot-hardcoded.png": _REPO / "docs" / "assets" / "shot-hardcoded.png",
    "docs/assets/shot-engine.png": _REPO / "docs" / "assets" / "shot-engine.png",
    "docs/assets/shot-screens.png": _REPO / "docs" / "assets" / "shot-screens.png",
    "docs/assets/demo.gif": _REPO / "docs" / "assets" / "demo.gif",
    "docs/assets/scanner-accuracy.svg": _REPO / "docs" / "assets" / "scanner-accuracy.svg",
}
FAVICON_PATH = "docs/assets/favicon.svg"
APPLE_ICON_PATH = "docs/assets/apple-touch-icon.png"


def seo_head(
    site: StaticSite, route_id: str, *, title: str, description: str,
    brand: str, repo_url: str, version: str,
) -> str:
    """Meta description, canonical, Open Graph, Twitter card, favicon and JSON-LD."""
    import json
    from html import escape

    url = site.absolute(site.page_path(route_id))
    alternates = [
        f'<link rel="alternate" hreflang="{loc}" href="{escape(site.absolute(site.page_path(route_id, loc)))}">'
        for loc in site.locales
    ] if len(site.locales) > 1 else []
    if alternates:
        alternates.append(
            f'<link rel="alternate" hreflang="x-default" '
            f'href="{escape(site.absolute(site.page_path(route_id, "en")))}">'
        )
    image = site.absolute(SOCIAL_IMAGE_PATH)
    ld = {
        "@context": "https://schema.org",
        "@type": "SoftwareApplication",
        "name": brand,
        "applicationCategory": "DeveloperApplication",
        "operatingSystem": "Windows, macOS, Linux",
        "softwareVersion": version,
        "license": "https://opensource.org/licenses/MIT",
        "url": site.absolute(""),
        "codeRepository": repo_url,
        "description": description,
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
    }
    ld_json = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
    tags = [
        f'<meta name="description" content="{escape(description)}">',
        f'<link rel="canonical" href="{escape(url)}">',
        *alternates,
        f'<link rel="icon" type="image/svg+xml" href="{escape(site.absolute(FAVICON_PATH))}">',
        f'<link rel="apple-touch-icon" href="{escape(site.absolute(APPLE_ICON_PATH))}">',
        '<meta property="og:type" content="website">',
        f'<meta property="og:site_name" content="{escape(brand)}">',
        f'<meta property="og:title" content="{escape(title)}">',
        f'<meta property="og:description" content="{escape(description)}">',
        f'<meta property="og:url" content="{escape(url)}">',
        f'<meta property="og:locale" content="{_OG_LOCALE.get(site.locale, "en_US")}">',
        f'<meta property="og:image" content="{escape(image)}">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{escape(title)}">',
        f'<meta name="twitter:description" content="{escape(description)}">',
        f'<meta name="twitter:image" content="{escape(image)}">',
        f'<script type="application/ld+json">{ld_json}</script>',
    ]
    return "".join(tags)


# ---- slim stylesheet ---------------------------------------------------------

_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_CLASS = re.compile(r"\.(-?[_a-zA-Z][\w-]*)")
_ID = re.compile(r"#(-?[_a-zA-Z][\w-]*)")


def _blocks(css: str) -> list[tuple[str, str]]:
    """Split CSS into top-level ``(prelude, body)`` pairs by brace depth."""
    out: list[tuple[str, str]] = []
    depth = 0
    start = 0
    prelude = ""
    for i, ch in enumerate(css):
        if ch == "{":
            if depth == 0:
                prelude = css[start:i].strip()
                start = i + 1
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                out.append((prelude, css[start:i]))
                start = i + 1
    return out


def _keep_selector(sel: str, classes: set[str], ids: set[str]) -> bool:
    sel_classes = set(_CLASS.findall(sel))
    sel_ids = set(_ID.findall(sel))
    if sel_ids - ids:
        return False
    return sel_classes <= classes


def _filter(css: str, classes: set[str], ids: set[str]) -> list[str]:
    kept: list[str] = []
    for prelude, body in _blocks(css):
        if prelude.startswith("@"):
            if prelude.startswith("@media") or prelude.startswith("@supports"):
                inner = _filter(body, classes, ids)
                if inner:
                    kept.append(f"{prelude}{{{''.join(inner)}}}")
            # @font-face, @keyframes, @import: never in the public sheet.
            continue
        selectors = [s.strip() for s in prelude.split(",") if s.strip()]
        live = [s for s in selectors if _keep_selector(s, classes, ids)]
        if live:
            body = re.sub(r"\s+", " ", body).strip()
            kept.append(f"{','.join(live)}{{{body}}}\n")
    return kept


def used_names(pages: dict[str, str]) -> tuple[set[str], set[str]]:
    classes: set[str] = set()
    ids: set[str] = set()
    for html in pages.values():
        for value in re.findall(r'class="([^"]*)"', html):
            classes.update(value.split())
        ids.update(re.findall(r'id="([^"]*)"', html))
    return classes, ids


def slim_css(pages: dict[str, str], source: Path = _APP_CSS) -> str:
    """Only the app.css rules the exported pages use, with system fonts."""
    css = _COMMENT.sub("", source.read_text(encoding="utf-8"))
    classes, ids = used_names(pages)
    rules = _filter(css, classes, ids)
    header = "/* Generated by scripts/build_site.py from the app stylesheet (app.css). */\n"
    return header + "".join(rules) + _SYSTEM_FONTS


# ---- export ------------------------------------------------------------------


def render_pages(site: StaticSite) -> dict[str, str]:
    from .marketing import MARKETING_ROUTES, render_public

    route_ids = list(dict.fromkeys(MARKETING_ROUTES.values()))
    return {rid: render_public(rid, site=site) for rid in route_ids}


def _content_date() -> str:
    """Date of the last commit (not today), so the sitemap only changes when the content does."""
    import subprocess
    from datetime import datetime, timezone

    try:
        out = subprocess.run(
            ["git", "log", "-1", "--format=%cs"], cwd=Path(__file__).parent, capture_output=True,
            text=True, timeout=10, check=False,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        out = ""
    return out if len(out) == 10 else datetime.now(timezone.utc).strftime("%Y-%m-%d")


_IMG_SRC = re.compile(r'src="([^"]*docs/assets/[^"]+[.](?:png|gif|jpg))"')


def _page_images(site: StaticSite, html: str) -> str:
    """Image-sitemap entries for the screenshots a page really shows."""
    seen: list[str] = []
    for src in _IMG_SRC.findall(html):
        loc = site.absolute(src[src.index("docs/assets/"):])
        if loc not in seen:
            seen.append(loc)
    return "".join(f"<image:image><image:loc>{loc}</image:loc></image:image>" for loc in seen)


def _sitemap(
    site: StaticSite, route_ids: list[str], pages: dict[str, str] | None = None,
    locales: tuple[str, ...] = ("en",),
) -> str:
    lastmod = _content_date()

    def alternates(rid: str) -> str:
        if len(locales) < 2:
            return ""
        links = [
            f'<xhtml:link rel="alternate" hreflang="{loc}" href="{site.absolute(site.page_path(rid, loc))}"/>'
            for loc in locales
        ]
        links.append(
            f'<xhtml:link rel="alternate" hreflang="x-default" href="{site.absolute(site.page_path(rid, "en"))}"/>'
        )
        return "".join(links)

    urls = "".join(
        f"<url><loc>{site.absolute(site.page_path(rid, loc))}</loc>"
        f"<lastmod>{lastmod}</lastmod>{alternates(rid)}"
        f"{_page_images(site, (pages or {}).get(rid, '')) if loc == 'en' else ''}</url>"
        for loc in locales
        for rid in route_ids
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:xhtml="http://www.w3.org/1999/xhtml" '
        'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">'
        f"{urls}</urlset>\n"
    )


def build_site(out: Path, site: StaticSite) -> list[Path]:
    """Write the public site into ``out``; returns the files written."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    pages = render_pages(site)
    written: list[Path] = []

    def write(rel: str, text: str) -> None:
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(path)

    for rid, html in pages.items():
        write(PAGE_DIRS[rid] + "index.html", html)
    every_page = dict(pages)
    for loc in site.locales:
        if loc == "en":
            continue
        for rid, html in render_pages(site.with_locale(loc)).items():
            write(locale_dir(loc) + PAGE_DIRS[rid] + "index.html", html)
            every_page[f"{loc}:{rid}"] = html
    # Old URLs of languages no longer published: redirect to the English page, not indexed.
    for loc in ALL_SITE_LOCALES:
        if loc in site.locales:
            continue
        for rid in pages:
            target = site.absolute(site.page_path(rid, "en"))
            write(locale_dir(loc) + PAGE_DIRS[rid] + "index.html",
                  '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="robots" content="noindex">'
                  f'<link rel="canonical" href="{target}"><meta http-equiv="refresh" content="0; url={target}">'
                  f'<title>Moved</title><a href="{target}">Moved to {target}</a></html>\n')
    write("site.css", slim_css(every_page))
    write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {site.absolute('sitemap.xml')}\n")
    write("sitemap.xml", _sitemap(site, list(pages), pages, site.locales))
    # Old brand-named path: a redirect stub that search engines are told not to index.
    new_url = site.absolute(PAGE_DIRS["vs-hosted-tms"])
    write("vs-lokalise/index.html",
          '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="robots" content="noindex">'
          f'<link rel="canonical" href="{new_url}"><meta http-equiv="refresh" content="0; url={new_url}">'
          f'<title>Moved</title><a href="{new_url}">Moved to {new_url}</a></html>\n')
    write(".nojekyll", "")
    host = urlsplit(site.site_url).hostname or ""
    if host and not host.endswith("github.io") and site.base_path == "/":
        write("CNAME", host + "\n")
    assets = {SOCIAL_IMAGE_PATH: _SOCIAL_PNG, **ICON_FILES}
    for rel, source in assets.items():
        if source.is_file():
            target = out / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            written.append(target)
    for name in ("llms.txt", "llms-full.txt"):
        src = _REPO / name
        if src.is_file():
            target = out / name
            shutil.copyfile(src, target)
            written.append(target)
    return written
