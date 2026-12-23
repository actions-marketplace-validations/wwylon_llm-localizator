"""Qt Linguist ``.ts`` catalogue adapter: one file per locale (ADR-140).

A ``.ts`` file groups ``<message>`` elements in ``<context>`` blocks. Qt identifies a message by
(context, source text, disambiguation comment), so the flat key is ``context<EOT>source`` and, when a
disambiguation ``<comment>`` exists, ``context<EOT>source<EOT>comment`` (EOT is gettext's own separator).
A message in the default context (no ``<name>``) has the bare source text as its key. Messages that differ only in
their ``id`` attribute get the id as a fourth part; all other keys never mention the id.

* The source-locale file may leave ``<translation>`` empty (Qt projects keep English in ``<source>``);
  its value is then the source text. A target value is the ``<translation>`` text; unfinished and
  vanished/obsolete messages with no text are skipped when loading.
* ``numerus="yes"`` messages (``%n``) are ICU plurals: ``<numerusform>`` slots map to CLDR categories in
  gettext order (``gettext_slot_order``); ``%n`` is written as ``#`` and back.
* Saving splices into the existing text, so ``<location>``, comments, ``<extracomment>`` and the header
  survive byte for byte; a changed translation loses ``type="unfinished"``. A message removed from the
  source is pruned; vanished and obsolete ones are kept. A message without a translation stays ``unfinished``.

Path template: ``translations/app_{locale}.ts`` (``de-DE`` is written ``de_DE``).
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape
from xml.sax.saxutils import quoteattr

from ..core.plurals import (
    PluralSet, build_icu_plural, fill_catchall_categories, format_to_hash, gettext_plural_forms, gettext_slot_order,
    hash_to_format, nplurals_from_header, parse_icu_plural,
)
from .base import Catalog, FlatMessages, Message
from .splice import apply_edits, indent_at, line_span, newline_of, read_source, write_source, xml_spans
from .xml_safe import xml_fromstring

__all__ = ["QtTsCatalog"]

SEP = "\x04"
_DEAD = {"vanished", "obsolete"}


def _key(context: str, source: str, comment: str, msg_id: str = "") -> str:
    if msg_id:
        return SEP.join([context, source, comment, msg_id])
    if not context and not comment:
        return source
    return SEP.join([context, source] + ([comment] if comment else []))


def _split(key: str) -> tuple[str, str, str, str]:
    parts = key.split(SEP)
    if len(parts) == 1:
        return "", parts[0], "", ""
    context, source, comment = (parts + ["", ""])[:3]
    return context, source, comment, SEP.join(parts[3:])


def _text(el) -> str:
    return "".join(el.itertext()) if el is not None else ""


def _identity(context: str, msg) -> str:
    return _key(context, _text(msg.find("source")), _text(msg.find("comment")))


def _messages(root) -> list[tuple[str, ET.Element]]:
    return [(_text(ctx.find("name")), msg) for ctx in root.findall("context") for msg in ctx.findall("message")]


def _repeated(root) -> set[str]:
    """Keys shared by live messages with different ids (code health A11)."""
    ids: dict[str, set[str]] = {}
    for name, msg in _messages(root):
        tr = msg.find("translation")
        if tr is None or tr.get("type") not in _DEAD:
            ids.setdefault(_identity(name, msg), set()).add(msg.get("id") or "")
    return {key for key, found in ids.items() if len(found) > 1}


def _translation_value(msg, locale: str, is_source: bool) -> str | None:
    """The ICU value of one message, or None when it has no text to offer."""
    tr = msg.find("translation")
    source = _text(msg.find("source"))
    numerus = msg.get("numerus") == "yes"
    ttype = tr.get("type") if tr is not None else None
    if ttype in _DEAD:
        return None
    if numerus:
        forms = [_text(f) for f in tr.findall("numerusform")] if tr is not None else []
        if not any(forms):
            if not is_source:
                return None
            forms = [source, source]
        order = gettext_slot_order(locale, len(forms))
        branches = {order[i]: format_to_hash(f, "%n") for i, f in enumerate(forms) if i < len(order) and f}
        return build_icu_plural(PluralSet("n", fill_catchall_categories(branches, locale))) if branches else None
    value = _text(tr)
    if value:
        return value
    return source if is_source else None


def _header(source: str, target: str | None) -> str:
    lang = f' language="{(target or source).replace("-", "_")}"'
    return (f'<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE TS>\n'
            f'<TS version="2.1"{lang} sourcelanguage="{source.replace("-", "_")}">\n</TS>\n')


class QtTsCatalog(Catalog):
    carries_notes = True  # <extracomment>

    def __init__(self, root, path_template: str, source_locale: str = "en") -> None:
        super().__init__(root, path_template, source_locale)
        self.multi_namespace = "{namespace}" in path_template
        self._namespace_of: dict[str, str] = {}

    def namespaces(self) -> list[str]:
        return self.discover_namespaces()

    def format_locale(self, locale: str) -> str:
        return locale.replace("-", "_")

    @staticmethod
    def locale_from_path(fragment: str) -> str:
        return fragment.replace("_", "-")

    def path_for(self, locale: str, namespace: str | None = None) -> Path:
        path = super().path_for(locale, namespace)
        self._namespace_of[str(path)] = namespace or ""
        return path

    # ---- reading -----------------------------------------------------------

    def _repeated_keys(self, path: Path, root) -> set[str]:
        """Repeated in this file or in the source file: the key must be the same in every language."""
        found = _repeated(root)
        src = self.path_for(self.source_locale, self._namespace_of.get(str(path), ""))
        if src != path and src.exists():
            try:
                found |= _repeated(xml_fromstring(read_source(src)[0]))
            except (ET.ParseError, ValueError):
                pass
        return found

    @staticmethod
    def _message_key(context: str, msg, repeated: set[str]) -> str:
        key = _identity(context, msg)
        if key not in repeated or not msg.get("id"):
            return key
        return _key(context, _text(msg.find("source")), _text(msg.find("comment")), msg.get("id"))

    def _entries(self, path: Path, locale: str) -> dict[str, Message]:
        raw = path.read_text(encoding="utf-8-sig")
        try:
            tree = xml_fromstring(raw)
        except ET.ParseError as exc:
            raise ValueError(f"{path} is not valid Qt Linguist XML: {exc}") from exc
        is_source = locale == self.source_locale
        repeated = self._repeated_keys(path, tree)
        out: dict[str, Message] = {}
        for name, msg in _messages(tree):
            value = _translation_value(msg, locale, is_source)
            if value is None:
                continue
            key = self._message_key(name, msg, repeated)
            if key not in out:
                out[key] = Message(key=key, value=value, note=_text(msg.find("extracomment")).strip())
        return out

    def load_entries(self, locale: str, namespace: str | None = None) -> dict[str, Message]:
        path = self.path_for(locale, namespace)
        return self._entries(path, locale) if path.exists() else {}

    def load(self, locale: str, namespace: str | None = None) -> FlatMessages:
        path = self.path_for(locale, namespace)
        if not path.exists():
            return {}
        return self._cached_load(path, lambda p: {k: m.value for k, m in self._entries(p, locale).items()})

    # ---- writing -----------------------------------------------------------

    def merge_for_write(self, source: FlatMessages, existing: FlatMessages, updates: FlatMessages) -> FlatMessages:
        """No source fallback: Qt Linguist would show the English as a finished translation (code health A11)."""
        known = {**existing, **updates}
        return {k: known[k] for k in source if k in known}

    def _translation_xml(self, locale: str, value: str, numerus: bool, nforms: int, indent: str, nl: str = "\n") -> str:
        plural = parse_icu_plural(value) if numerus else None
        if plural is not None:
            order = gettext_slot_order(locale, nforms or nplurals_from_header(gettext_plural_forms(locale)))
            forms = "".join(
                f"{nl}{indent}    <numerusform>{xml_escape(hash_to_format(t, '%n'))}</numerusform>"
                for t in plural.ordered(order)
            )
            return f"<translation>{forms}{nl}{indent}</translation>"
        return f"<translation>{xml_escape(value)}</translation>"

    def save(self, locale: str, namespace: str | None, messages: FlatMessages) -> None:
        path = self.path_for(locale, namespace)
        path.parent.mkdir(parents=True, exist_ok=True)
        is_source = locale == self.source_locale
        if path.exists():
            text, encoding = read_source(path)
        else:
            text, encoding = _header(self.source_locale, None if is_source else locale), "utf-8"
        try:
            root, spans = xml_spans(text)
        except ET.ParseError as exc:  # never rewrite a file we cannot read
            raise ValueError(f"{path} is not valid Qt Linguist XML: {exc}") from exc
        pending = dict(messages)
        nl = newline_of(text)
        repeated = self._repeated_keys(path, root)
        source_keys = self.load(self.source_locale, namespace) if not is_source else {}
        edits: list[tuple[int, int, str]] = []
        seen: set[str] = set()
        for context, node in _messages(root):
            tr = node.find("translation")
            if tr is not None and tr.get("type") in _DEAD:
                continue
            key, span = self._message_key(context, node, repeated), spans[node]
            if key in seen:
                continue
            seen.add(key)
            current = _translation_value(node, locale, is_source)
            if key not in messages:
                if current is None and (key in source_keys or not source_keys):
                    continue  # not translated yet: stays "unfinished"
                if key in source_keys:  # the translation was cleared, the message itself is still in the source
                    empty = "".join("<numerusform></numerusform>" for _ in tr.findall("numerusform"))
                    edits.append((spans[tr].start, spans[tr].end, f'<translation type="unfinished">{empty}</translation>'))
                    continue
                edits.append((*line_span(text, span.start, span.end), ""))  # no longer in the source: prune
                continue
            value = pending.pop(key)
            if current == value:
                continue
            numerus = node.get("numerus") == "yes" or parse_icu_plural(value) is not None
            nforms = len(tr.findall("numerusform")) if tr is not None else 0
            indent = indent_at(text, span.start) + "    "
            new_tr = self._translation_xml(locale, value, numerus, nforms, indent, nl)
            if numerus and node.get("numerus") != "yes":
                at = span.start + len("<message")
                edits.append((at, at, ' numerus="yes"'))
            if tr is not None:
                edits.append((spans[tr].start, spans[tr].end, new_tr))
            elif not span.empty:
                at = span.close - len(indent_at(text, span.close, ""))
                edits.append((at, at, f"{indent}{new_tr}{nl}"))
        by_ctx: dict[str, str] = {}
        for key, value in pending.items():
            ctx, source, comment, msg_id = _split(key)
            numerus = parse_icu_plural(value) is not None
            attr = (f" id={quoteattr(msg_id)}" if msg_id else "") + (' numerus="yes"' if numerus else "")
            com = f"        <comment>{xml_escape(comment)}</comment>\n" if comment else ""
            tr_xml = self._translation_xml(locale, value, numerus, 0, "        ")
            by_ctx[ctx] = by_ctx.get(ctx, "") + (
                f"    <message{attr}>\n        <source>{xml_escape(source)}</source>\n{com}"
                f"        {tr_xml}\n    </message>\n")
        for ctx, body in by_ctx.items():
            block = next((c for c in root.findall("context") if _text(c.find("name")) == ctx), None)
            if block is None:
                body = f"<context>\n    <name>{xml_escape(ctx)}</name>\n{body}</context>\n"
                block = root
            if spans[block].empty:
                raise ValueError(f"{path} has no closing </{block.tag}>")
            at = spans[block].close - len(indent_at(text, spans[block].close, ""))
            edits.append((at, at, body.replace("\n", nl)))
        text = apply_edits(text, edits)
        try:  # never put malformed XML on disk
            xml_fromstring(text)
        except ET.ParseError as exc:
            raise ValueError(f"{path}: refusing to write malformed XML ({exc})") from exc
        write_source(path, text, encoding)
        self._bust_cache(path)
