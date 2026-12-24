"""Key references for i18n libraries the framework scanners do not cover (ADR-180).

The generic ``source`` scanner finds hardcoded text in every language; this pass adds the *used keys* so
backreferences and the unused-key check (V41) work for:

* i18next / react-i18next: ``useTranslation('ns')`` (or ``['ns', ...]``), ``t('key')``, ``t('ns:key')``,
  ``i18n.t('key')``, ``<Trans i18nKey="key">``;
* vue-i18n: ``$t('key')``, ``t('key')``, ``$tc``/``tc``, ``<i18n-t keypath="key">``;
* svelte-i18n: ``$_('key')``;
* Laravel: ``__('file.key')``, ``trans('file.key')``, ``trans_choice('file.key', n)``, ``@lang('file.key')``;
* WordPress: ``__('Text', 'domain')`` and the ``_e``/``_x``/``_n``/``esc_html__`` family (the key is the text, the
  namespace is the text domain, ``_x`` keys carry their context like gettext);
* Hugo templates: ``{{ T "key" }}``, ``{{ i18n "key" }}``;
* ADR-182: ngx-translate (``'key' | translate``, ``translate.instant``), Lingui (``t`…```, ``<Trans>…</Trans>``),
  Paraglide (``m.key()``), Symfony (``'key'|trans``, ``->trans()``), Jekyll (``site.data.i18n[…].key``), Ghost
  (``{{t "…"}}``) and WordPress ``_n`` (the singular is the key);
* Django and Flask-Babel: ``_()``/``gettext``/``ngettext``/``pgettext`` and their lazy forms in Python, ``{% trans %}``,
  ``{% translate %}`` and ``{{ _('…') }}`` in templates (the key is the text).

A key with no known namespace is emitted with namespace ``""`` and the full dotted key; the unused-key check compares
``namespace.key`` strings, so ``auth.failed`` matches namespace ``auth`` / key ``failed`` and a single-file
catalogue's key ``nav.home`` alike. Only literal string arguments count: a key built at run time is never guessed.
"""

from __future__ import annotations

import re

from .base import ScanResult, Usage, line_number

__all__ = ["add_library_usages", "library_usages"]

_Q = r"""(?P<q>["'`])(?P<key>(?:\\.|(?!(?P=q))[^\\\n])+)(?P=q)"""

_JS_SUFFIXES = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".astro")
_PHP_SUFFIXES = (".php",)
_TEMPLATE_SUFFIXES = (".html", ".htm", ".gohtml", ".tmpl", ".twig", ".hbs", ".handlebars", ".liquid")

_I18NEXT_NS = re.compile(r"""\buseTranslation\(\s*\[?\s*["']([\w./-]+)["']""")
_JS_CALL = re.compile(r"""(?<![\w$.])(?:i18n\.t|i18next\.t|\$t|\$tc|tc|t|\$_)\(\s*""" + _Q)
_JS_ATTR = re.compile(r"""\b(?:i18nKey|keypath)\s*=\s*(?:\{\s*)?""" + _Q)

_WP_SIMPLE = ("__", "_e", "esc_html__", "esc_html_e", "esc_attr__", "esc_attr_e")
_WP_CONTEXT = ("_x", "_ex", "esc_html_x", "esc_attr_x")
_PHP_STR = r"""(?:'((?:\\.|[^'\\\n])*)'|"((?:\\.|[^"\\\n])*)")"""
_PHP_CALL = re.compile(r"""(?<![\w>$:])(@?[A-Za-z_]+)\(\s*""" + _PHP_STR + r"""\s*(?:,\s*""" + _PHP_STR
                       + r""")?\s*(?:,\s*""" + _PHP_STR + r""")?""")
_LARAVEL = ("__", "trans", "trans_choice", "@lang")

_HUGO = re.compile(r"""\{\{-?\s*(?:T|i18n)\s+"((?:\\.|[^"\\])+)\"""")

# ngx-translate: {{ 'key' | translate }}, translate.instant('key'); Twig: {{ 'key'|trans }} or |trans({}, 'domain').
_NGX_PIPE = re.compile(r"""(["'])([\w.\-:]+)\1\s*\|\s*translate\b""")
_NGX_CALL = re.compile(r"""\btranslate(?:Service)?\.(?:instant|get|stream)\(\s*(["'])([\w.\-:]+)\1""")
_TWIG = re.compile(r"""(["'])([\w.\-:]+)\1\s*\|\s*trans\b(?:\s*\(\s*\{[^}]*\}\s*,\s*["']([\w.\-]+)["'])?""")
# Symfony PHP: $translator->trans('key'[, [...], 'domain']).
_SYMFONY_PHP = re.compile(r"""->trans\(\s*""" + _PHP_STR + r"""(?:\s*,\s*\[[^\]]*\]\s*,\s*""" + _PHP_STR + r""")?""")
# WordPress plurals: _n('One item', '%s items', $n, 'domain'); the gettext key is the singular.
_WP_PLURAL = re.compile(r"""(?<![\w>$:])_n\(\s*""" + _PHP_STR + r"""\s*,\s*""" + _PHP_STR
                        + r"""\s*,[^,()]*(?:\([^()]*\))?[^,()]*,\s*""" + _PHP_STR)
# Lingui: t`Message`, msg`Message`, <Trans>Message</Trans> (the source message is the key).
_JS_TAGGED = re.compile(r"""(?<![\w$.])(?:t|msg)`([^`$\\\n]+)`""")
_JS_TRANS_CHILD = re.compile(r"""<Trans>([^<>{}\n]+)</Trans>""")
# Paraglide: m.key() or m["key"]().
_PARAGLIDE = re.compile(r"""(?<![\w$.])m\.([A-Za-z_$][\w$]*)\s*\(""")
_PARAGLIDE_INDEX = re.compile(r"""(?<![\w$.])m\[\s*["']([^"'\n]+)["']\s*\]\s*\(""")
# Jekyll data files: {{ site.data.i18n[page.lang].nav.home }}; Ghost: {{t "Read more"}}.
_JEKYLL = re.compile(r"""\bsite\.data\.i18n\[[^\]\n]+\]\.([\w.\-]+)""")
_GHOST = re.compile(r"""\{\{\s*t\s+(?:"((?:\\.|[^"\\])+)"|'((?:\\.|[^'\\])+)')""")


_PY_SUFFIXES = (".py",)
_PY_SIMPLE = re.compile(r"""(?<![\w.])(?:_|gettext|gettext_lazy|gettext_noop|lazy_gettext|ngettext|ngettext_lazy)\(\s*"""
                        + _PHP_STR)
_PY_CONTEXT = re.compile(r"""(?<![\w.])(?:pgettext|pgettext_lazy|npgettext)\(\s*""" + _PHP_STR
                         + r"""\s*,\s*""" + _PHP_STR)
_DJANGO_TAG = re.compile(r"""\{%-?\s*(?:trans|translate)\s+""" + _PHP_STR)
_JINJA_CALL = re.compile(r"""(?<![\w.])(?:_|gettext|ngettext)\(\s*""" + _PHP_STR)


class _Found:
    """Usages of one file. The patterns run over the whole text, so a call spread over several lines is one match; the
    line reported is the one where the call begins."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.rows: list[tuple[int, str, str]] = []

    def add(self, m: re.Match, namespace: str, key: str) -> None:
        self.rows.append((line_number(self.text, m.start()), namespace, key))

    def in_order(self) -> list[tuple[int, str, str]]:
        return sorted(self.rows, key=lambda row: row[0])


def _py_usages(text: str) -> list[tuple[int, str, str]]:
    out = _Found(text)
    for m in _PY_SIMPLE.finditer(text):
        if key := _php_text(m.group(1), m.group(2)):
            out.add(m, "", key)
    for m in _PY_CONTEXT.finditer(text):
        context, key = _php_text(m.group(1), m.group(2)), _php_text(m.group(3), m.group(4))
        if context and key:
            out.add(m, "", f"{context}\x04{key}")
    return out.in_order()


def _php_text(single: str | None, double: str | None) -> str | None:
    if single is not None:
        return single.replace("\\'", "'").replace("\\\\", "\\")
    if double is not None:
        return double.replace('\\"', '"').replace("\\\\", "\\")
    return None


def _js_usages(text: str) -> list[tuple[int, str, str]]:
    namespaces = _I18NEXT_NS.findall(text)
    # ``m.mount(`` and a stray backtick are everywhere: read these forms only in files that import the library.
    tagged = (_JS_TAGGED,) if "@lingui" in text else ()
    paraglide = (_PARAGLIDE, _PARAGLIDE_INDEX) if "paraglide" in text else ()
    default_ns = namespaces[0] if len(set(namespaces)) == 1 else None
    out = _Found(text)
    for rx in (_JS_CALL, _JS_ATTR):
        for m in rx.finditer(text):
            if m.group("q") == "`" and "${" in m.group("key"):
                continue
            key = m.group("key")
            if ":" in key and not key.startswith(":") and " " not in key:
                out.add(m, *key.split(":", 1))
            else:
                out.add(m, default_ns or "", key)
    for rx in (_NGX_PIPE, _NGX_CALL):
        for m in rx.finditer(text):
            out.add(m, "", m.group(2))
    for rx in (*tagged, _JS_TRANS_CHILD):
        for m in rx.finditer(text):
            if m.group(1).strip():
                out.add(m, "", " ".join(m.group(1).split()))
    for rx in paraglide:
        for m in rx.finditer(text):
            out.add(m, "", m.group(1))
    return out.in_order()


def _php_usages(text: str) -> list[tuple[int, str, str]]:
    out = _Found(text)
    for m in _PHP_CALL.finditer(text):
        fn = m.group(1)
        first = _php_text(m.group(2), m.group(3))
        second = _php_text(m.group(4), m.group(5))
        third = _php_text(m.group(6), m.group(7))
        if not first:
            continue
        if fn in _WP_SIMPLE and second:
            out.add(m, second, first)
        elif fn in _WP_CONTEXT and second and third:
            out.add(m, third, f"{second}\x04{first}")
        elif fn in _LARAVEL:
            out.add(m, "", first)
    for m in _WP_PLURAL.finditer(text):
        single, domain = _php_text(m.group(1), m.group(2)), _php_text(m.group(5), m.group(6))
        if single and domain:
            out.add(m, domain, single)
    for m in _SYMFONY_PHP.finditer(text):
        key, domain = _php_text(m.group(1), m.group(2)), _php_text(m.group(3), m.group(4))
        if key:
            out.add(m, domain or "messages", key)
    return out.in_order()


def _template_usages(text: str) -> list[tuple[int, str, str]]:
    out = _Found(text)
    for rx in (_HUGO, _JEKYLL):
        for m in rx.finditer(text):
            out.add(m, "", m.group(1))
    for rx in (_DJANGO_TAG, _JINJA_CALL):
        for m in rx.finditer(text):
            if key := _php_text(m.group(1), m.group(2)):
                out.add(m, "", key)
    for m in _NGX_PIPE.finditer(text):
        out.add(m, "", m.group(2))
    for m in _TWIG.finditer(text):
        out.add(m, m.group(3) or "messages", m.group(2))
    for m in _GHOST.finditer(text):
        out.add(m, "", (m.group(1) or m.group(2)).replace('\\"', '"').replace("\\'", "'"))
    return out.in_order()


def library_usages(rel: str, lines: list[str]) -> list[tuple[int, str, str]]:
    """``(line, namespace, key)`` for every literal key reference in one file."""
    low = rel.lower()
    for suffixes, read in (
        (_PY_SUFFIXES, _py_usages), (_PHP_SUFFIXES, _php_usages), (_JS_SUFFIXES, _js_usages),
        (_TEMPLATE_SUFFIXES, _template_usages),
    ):
        if low.endswith(suffixes):
            return read("\n".join(lines))
    return []


def add_library_usages(rel: str, lines: list[str], result: ScanResult, start: int) -> None:
    """Append usages not already reported for the same line by a framework scanner (from index *start*)."""
    seen = {(u.line, u.namespace + "." + u.key if u.namespace else u.key) for u in result.usages[start:]
            if u.file == rel}
    for lineno, ns, key in library_usages(rel, lines):
        sk = f"{ns}.{key}" if ns else key
        if (lineno, sk) in seen:
            continue
        seen.add((lineno, sk))
        result.usages.append(Usage(ns, key, rel, lineno))
