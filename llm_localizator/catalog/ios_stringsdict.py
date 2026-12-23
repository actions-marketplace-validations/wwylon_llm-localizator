"""Apple ``.stringsdict`` catalog adapter (plural rules).

A ``.stringsdict`` is an XML plist. Each top-level key maps to::

    NSStringLocalizedFormatKey = "%#@items@"
    items = { NSStringFormatSpecTypeKey = NSStringPluralRuleType,
              NSStringFormatValueTypeKey = d, one = "%d item", other = "%d items" }

It is flattened to one ICU plural message per key, with the ``%#@var@`` token
replaced by ``{var, plural, one {...} other {...}}`` so the engine's plural
validation applies. Entries that do not fit that shape (several variables, nested
or non-plural rules) are not translated: :meth:`IosStringsdictCatalog.skipped_keys`
names them, and saving leaves them exactly as they are. Comments stay as well.

Path template: ``{locale}.lproj/Localizable.stringsdict``.
"""

from __future__ import annotations

import plistlib
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from .base import Catalog, FlatMessages
from .splice import apply_edits, indent_at, line_span, newline_of, read_source, write_source, xml_spans

__all__ = ["IosStringsdictCatalog"]

_TOKEN_RE = re.compile(r"%#@([A-Za-z_][A-Za-z0-9_]*)@")
_FMT_KEY = "NSStringLocalizedFormatKey"
_SPEC = "NSStringFormatSpecTypeKey"
_VALUE = "NSStringFormatValueTypeKey"
_PLURAL = "NSStringPluralRuleType"


def _entry_to_icu(entry: object) -> str | None:
    """The ICU message of one entry, or ``None`` when it is not one plain plural rule."""
    if not isinstance(entry, dict) or not isinstance(entry.get(_FMT_KEY), str):
        return None
    fmt = entry[_FMT_KEY]
    tokens = _TOKEN_RE.findall(fmt)
    if len(tokens) != 1:
        return None
    var = tokens[0]
    rule = entry.get(var)
    if not isinstance(rule, dict) or rule.get(_SPEC) != _PLURAL:
        return None
    texts = {cat: text for cat, text in rule.items() if cat not in (_SPEC, _VALUE)}
    if not texts or any(not isinstance(t, str) or _TOKEN_RE.search(t) for t in texts.values()):
        return None  # a rule inside a rule
    branches = " ".join(f"{cat} {{{text}}}" for cat, text in texts.items())
    return _TOKEN_RE.sub(lambda _m: f"{{{var}, plural, {branches}}}", fmt, count=1)


def _find_plural_block(icu: str) -> tuple[int, int, str, str] | None:
    """(start, end, var, body) of the first top-level ``{var, plural, ...}``."""
    depth = 0
    start = -1
    for i, ch in enumerate(icu):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start >= 0:
                inner = icu[start + 1 : i]
                m = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*plural\s*,(.*)$", inner, re.S)
                if m:
                    return start, i + 1, m.group(1), m.group(2)
                start = -1
    return None


def _split_branches(body: str) -> dict[str, str]:
    out: dict[str, str] = {}
    pos = 0
    while True:
        m = re.compile(r"\s*(=\d+|\w+)\s*\{").match(body, pos)
        if not m:
            break
        depth = 1
        j = m.end()
        while j < len(body) and depth:
            depth += {"{": 1, "}": -1}.get(body[j], 0)
            j += 1
        out[m.group(1)] = body[m.end() : j - 1]
        pos = j
    return out


def _apple_categories(key: str, branches: dict[str, str]) -> dict[str, str]:
    """ICU exact matches as stringsdict keys: iOS reads only category names.

    Apple applies ``zero`` to the number 0 in every language, so ``=0`` maps there;
    ``=1`` becomes ``one`` when there is no ``one``. Other exact values have no key.
    """
    out = {k: v for k, v in branches.items() if not k.startswith("=")}
    for exact, category in (("=0", "zero"), ("=1", "one")):
        if exact in branches:
            out.setdefault(category, branches[exact])
    other = sorted(k for k in branches if k.startswith("=") and k not in ("=0", "=1"))
    if other:
        raise ValueError(f"{key!r}: stringsdict has no key for ICU {', '.join(other)}; use plural categories")
    return out


def _icu_to_entry(key: str, icu: str, old: dict | None, source: dict | None = None) -> dict:
    block = _find_plural_block(icu)
    if block is None:
        raise ValueError(f"{key!r}: a stringsdict entry must hold a plural message, got {icu[:40]!r}")
    start, end, var, body = block
    value_type = "d"
    for known in (source, old):  # the type of the number: "lu", "lld", …
        for rule in known.values() if isinstance(known, dict) else ():
            if isinstance(rule, dict) and rule.get(_VALUE):
                value_type = rule[_VALUE]
    new: dict = {_SPEC: _PLURAL, _VALUE: value_type}
    new.update(_apple_categories(key, _split_branches(body)))
    old_vars = set(_TOKEN_RE.findall(str(old.get(_FMT_KEY)))) if isinstance(old, dict) else set()
    extra = {k: v for k, v in (old or {}).items() if k != _FMT_KEY and k not in old_vars}
    return {_FMT_KEY: icu[:start] + f"%#@{var}@" + icu[end:], var: new, **extra}


def _entry_xml(key: str, entry: dict, nl: str) -> str:
    """One ``<key>`` + ``<dict>`` pair, one tab deep, without the first indentation."""
    lines = plistlib.dumps({key: entry}, sort_keys=False).decode("utf-8").split("\n")
    first, last = lines.index("<dict>"), len(lines) - 1 - lines[::-1].index("</dict>")
    return nl.join(lines[first + 1: last])


def _dict_items(node) -> dict[str, tuple[object, object]]:
    """``{key text: (key element, value element)}`` of a plist ``<dict>``."""
    children = list(node)
    return {"".join(k.itertext()): (k, v) for k, v in zip(children[::2], children[1::2], strict=True)}


class IosStringsdictCatalog(Catalog):
    """Apple .stringsdict plural files."""

    def namespaces(self) -> list[str]:
        return self.discover_namespaces()

    def load(self, locale: str, namespace: str | None = None) -> FlatMessages:
        return self._cached_load(self.path_for(locale, namespace), self._parse_file)

    @staticmethod
    def _read_plist(path: Path) -> dict:
        data = plistlib.loads(path.read_bytes())
        if not isinstance(data, dict):
            raise ValueError(f"{path}: stringsdict root is not a dictionary")
        return data

    @staticmethod
    def _parse_file(path: Path) -> FlatMessages:
        if not path.exists():
            return {}
        texts = {key: _entry_to_icu(entry) for key, entry in IosStringsdictCatalog._read_plist(path).items()}
        return {key: text for key, text in texts.items() if text is not None}

    def skipped_keys(self, locale: str, namespace: str | None = None) -> list[str]:
        """Entries this adapter carries through without translating them."""
        path = self.path_for(locale, namespace)
        if not path.is_file():
            return []
        return [key for key, entry in self._read_plist(path).items() if _entry_to_icu(entry) is None]

    def save(self, locale: str, namespace: str | None, messages: FlatMessages) -> None:
        path = self.path_for(locale, namespace)
        old = self._read_plist(path) if path.is_file() else {}
        src = self.path_for(self.source_locale, namespace)
        source = self._read_plist(src) if src != path and src.is_file() else {}
        text, encoding = plistlib.dumps({}).decode("utf-8").replace("<dict/>", "<dict>\n</dict>"), "utf-8"
        if path.is_file():
            if path.read_bytes().startswith(b"bplist"):
                text = plistlib.dumps(old, sort_keys=False).decode("utf-8")
            else:
                text, encoding = read_source(path)
        nl = newline_of(text)
        try:
            root, spans = xml_spans(text)
        except ET.ParseError as exc:
            raise ValueError(f"{path} is not a valid property list: {exc}") from exc
        top = root.find("dict")
        items = _dict_items(top)
        edits: list[tuple[int, int, str]] = []
        for key, (key_node, node) in items.items():
            current = _entry_to_icu(old[key])
            if current is None or messages.get(key) == current:
                continue
            start, end = spans[key_node].start, spans[node].end
            if key not in messages:
                edits.append((*line_span(text, start, end), ""))
                continue
            entry = _icu_to_entry(key, messages[key], old[key], source.get(key))
            small = self._text_edits(spans, node, old[key], entry)
            edits += small if small is not None else [(start, end, _entry_xml(key, entry, nl).lstrip())]
        added = [_entry_xml(k, _icu_to_entry(k, v, None, source.get(k)), nl) + nl
                 for k, v in sorted(messages.items()) if k not in items]
        if added:
            span = spans[top]
            if span.empty:
                edits.append((span.start, span.end, f"<dict>{nl}{''.join(added)}</dict>"))
            else:
                at = span.close - len(indent_at(text, span.close, ""))
                edits.append((at, at, "".join(added)))
        out = apply_edits(text, edits)
        plistlib.loads(out.encode(encoding))  # never put a malformed list on disk
        write_source(path, out, encoding)
        self._bust_cache(path)

    @staticmethod
    def _text_edits(spans, node, old: dict, new: dict) -> list[tuple[int, int, str]] | None:
        """Only the changed ``<string>`` texts, or ``None`` when the shape of the entry changes."""
        if set(old) != set(new):
            return None
        edits: list[tuple[int, int, str]] = []
        for name, (_key, value) in _dict_items(node).items():
            if isinstance(new[name], dict) and isinstance(old[name], dict):
                inner = IosStringsdictCatalog._text_edits(spans, value, old[name], new[name])
                if inner is None:
                    return None
                edits += inner
            elif old[name] != new[name]:
                edits.append((spans[value].start, spans[value].end, f"<string>{xml_escape(str(new[name]))}</string>"))
        return edits
