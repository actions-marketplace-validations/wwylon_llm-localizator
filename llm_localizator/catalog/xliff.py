"""XLIFF 1.2 / 2.0 catalogue adapter: one ``.xlf`` file per locale (C-044, ADR-97).

Each file holds one ``<file>`` of translation units. The source-locale file carries the
text in ``<source>``; a target-locale file carries it in ``<target>`` beside a copy of the
source. The version is detected per file; new files are written as XLIFF 1.2.

* Saving splices into the existing text, like ``resx``: the header, ``<file>`` attributes,
  notes, ``approved``/``state`` attributes, inline markup of unchanged values and units
  the engine does not model (``translate="no"``) survive byte for byte.
* A changed target gets ``state="translated"``; an unchanged one is not rewritten.
* ``<note>`` text is the key's note. Inline markup (``<g>``, ``<x/>``, ``<ph>``) is flattened
  to its text when a unit is read; a value rewritten by the engine is plain text.
* A unit removed from the source is pruned from target files.
* An id used in several ``<file>`` elements is several texts: their keys are ``file name<EOT>id``. Every other key
  stays the plain id.

Path template: ``i18n/{namespace}.{locale}.xlf`` (or without ``{namespace}``).
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape
from xml.sax.saxutils import quoteattr

from .base import Catalog, FlatMessages, Message
from .splice import apply_edits, indent_at, line_span, newline_of, read_source, write_source, xml_spans
from .xml_safe import xml_fromstring

__all__ = ["XliffCatalog"]

SEP = "\x04"
_VERSION = re.compile(r"<xliff\b[^>]*\bversion\s*=\s*[\"']([^\"']+)[\"']")
_STATE_ATTR = re.compile(r"\s+state\s*=\s*(\"[^\"]*\"|'[^']*')")


def _is_v2(text: str) -> bool:
    match = _VERSION.search(text)
    return bool(match) and match.group(1).strip().startswith("2")


def _text(el) -> str:
    return "".join(el.itertext()) if el is not None else ""


def _notes(unit) -> str:
    parts = []
    for note in [*unit.findall("{*}note"), *unit.findall("{*}notes/{*}note")]:
        text = "".join(note.itertext()).strip()
        if text:
            parts.append(text)
    return " ".join(parts)


def _field(unit, v2: bool, name: str) -> str:
    if v2:
        return "".join(_text(seg.find(f"{{*}}{name}")) for seg in unit.findall("{*}segment"))
    return _text(unit.find(f"{{*}}{name}"))


def _modelled(unit) -> bool:
    # A multi-segment 2.0 unit cannot take one value back, so it is left as written.
    return (bool(unit.get("id")) and unit.get("translate") != "no"
            and len(unit.findall("{*}segment")) <= 1)


def _file_name(node) -> str:
    return node.get("original") or node.get("id") or ""


def _units(root, v2: bool) -> list[tuple[ET.Element, ET.Element]]:
    """``(file element, unit element)`` for every unit the engine models, in file order."""
    files = root.findall("{*}file") or [root]
    return [(f, u) for f in files for u in f.findall(".//{*}unit" if v2 else ".//{*}trans-unit") if _modelled(u)]


def _repeated_ids(root, v2: bool) -> set[str]:
    """Ids that stand in more than one ``<file>``."""
    seen: dict[str, set[str]] = {}
    for file, unit in _units(root, v2):
        seen.setdefault(unit.get("id") or "", set()).add(_file_name(file))
    return {uid for uid, names in seen.items() if len(names) > 1}


def _file_xml(name: str, source: str, target: str | None, v2: bool, body: str) -> str:
    if v2:
        return f"  <file id={quoteattr(name)}>\n{body}  </file>\n"
    attrs = f"original={quoteattr(name)} source-language={quoteattr(source)}"
    if target:
        attrs += f" target-language={quoteattr(target)}"
    return f'  <file {attrs} datatype="plaintext">\n    <body>\n{body}    </body>\n  </file>\n'


def _header(source: str, target: str | None, name: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<xliff version="1.2" xmlns="urn:oasis:names:tc:xliff:document:1.2">\n'
        f'{_file_xml(name, source, target, False, "")}</xliff>\n'
    )


def _render(uid: str, source: str, target: str | None, note: str, v2: bool) -> str:
    note_xml = ""
    if note:
        note_xml = (
            f"      <notes><note>{xml_escape(note)}</note></notes>\n" if v2
            else f"        <note>{xml_escape(note)}</note>\n"
        )
    tgt = "" if target is None else f"<target>{xml_escape(target)}</target>"
    if v2:
        seg = f"        <source>{xml_escape(source)}</source>\n"
        if tgt:
            seg += f"        {tgt}\n"
        return (
            f"    <unit id={quoteattr(uid)}>\n{note_xml}      <segment>\n{seg}      </segment>\n    </unit>\n"
        )
    out = f"      <trans-unit id={quoteattr(uid)}>\n{note_xml}"
    out += f"        <source>{xml_escape(source)}</source>\n"
    if tgt:
        out += f"        {tgt}\n"
    return out + "      </trans-unit>\n"


def _text_edits(text: str, spans, unit, v2: bool, field: str, value: str) -> list[tuple[int, int, str]]:
    """Replace the text of ``<source>`` or ``<target>`` in one unit."""
    esc = xml_escape(value)
    holder = unit.find("{*}segment") if v2 else unit
    if holder is None:
        return []
    node, source = holder.find(f"{{*}}{field}"), holder.find("{*}source")
    edits: list[tuple[int, int, str]] = []
    if v2 and field == "target":
        at = spans[holder]
        tag = _STATE_ATTR.sub("", text[at.start: at.open_end])
        edits.append((at.start, at.open_end, tag[:-1].rstrip() + ' state="translated">'))
    if node is None and source is None:
        return []
    if node is None:
        at = spans[source]
        state = "" if v2 else ' state="translated"'
        pad = indent_at(text, at.start, "        ")
        return [*edits, (at.end, at.end, f"{newline_of(text)}{pad}<target{state}>{esc}</target>")]
    at = spans[node]
    tag = text[at.start: at.open_end].rstrip(">").rstrip("/").rstrip()
    if field == "target":
        tag = _STATE_ATTR.sub("", tag) + ("" if v2 else ' state="translated"')
    return [*edits, (at.start, at.end, f"{tag}>{esc}</{field}>")]


class XliffCatalog(Catalog):
    carries_notes = True  # <note>

    def __init__(self, root, path_template: str, source_locale: str = "en") -> None:
        super().__init__(root, path_template, source_locale)
        self.multi_namespace = "{namespace}" in path_template
        self._namespace_of: dict[str, str] = {}

    def path_for(self, locale: str, namespace: str | None = None) -> Path:
        path = super().path_for(locale, namespace)
        self._namespace_of[str(path)] = namespace or ""
        return path

    def namespaces(self) -> list[str]:
        return self.discover_namespaces()

    # ---- reading -----------------------------------------------------------

    def _repeated(self, path: Path, root, v2: bool) -> set[str]:
        """Ids repeated in this file or in the source file: the key must be the same in every language."""
        found = _repeated_ids(root, v2)
        namespace = self._namespace_of.get(str(path))
        src = self.path_for(self.source_locale, namespace) if namespace is not None else path
        if src != path and src.exists():
            try:
                raw = read_source(src)[0]
                found |= _repeated_ids(xml_fromstring(raw), _is_v2(raw))
            except (ET.ParseError, ValueError):
                pass
        return found

    @staticmethod
    def _key(file, unit, repeated: set[str]) -> str:
        uid = unit.get("id")
        return f"{_file_name(file)}{SEP}{uid}" if uid in repeated else uid

    def _entries(self, path: Path, locale: str) -> dict[str, Message]:
        raw = path.read_text(encoding="utf-8-sig")
        try:
            tree = xml_fromstring(raw)
        except ET.ParseError as exc:
            raise ValueError(f"{path} is not valid XLIFF: {exc}") from exc
        v2 = _is_v2(raw)
        field = "source" if locale == self.source_locale else "target"
        out: dict[str, Message] = {}
        repeated = self._repeated(path, tree, v2)
        for file, unit in _units(tree, v2):
            key = self._key(file, unit, repeated)
            if key not in out:
                out[key] = Message(key=key, value=_field(unit, v2, field), note=_notes(unit))
        return out

    def load_entries(self, locale: str, namespace: str | None = None) -> dict[str, Message]:
        path = self.path_for(locale, namespace)
        return self._entries(path, locale) if path.exists() else {}

    def load(self, locale: str, namespace: str | None = None) -> FlatMessages:
        path = self.path_for(locale, namespace)
        if not path.exists():
            return {}
        return self._cached_load(
            path, lambda p: {k: m.value for k, m in self._entries(p, locale).items()}
        )

    # ---- writing -----------------------------------------------------------

    def save(self, locale: str, namespace: str | None, messages: FlatMessages) -> None:
        path = self.path_for(locale, namespace)
        path.parent.mkdir(parents=True, exist_ok=True)
        is_source = locale == self.source_locale
        sources: dict[str, Message] = {}
        if not is_source:
            src = self.path_for(self.source_locale, namespace)
            if src.exists():
                sources = self._entries(src, self.source_locale)
        if path.exists():
            text, encoding = read_source(path)
        else:
            text, encoding = _header(self.source_locale, None if is_source else locale, namespace or path.stem), "utf-8"
        try:
            root, spans = xml_spans(text)
        except ET.ParseError as exc:  # never rewrite a file we cannot read
            raise ValueError(f"{path} is not valid XLIFF: {exc}") from exc
        v2 = _is_v2(text)
        field = "source" if is_source else "target"
        pending = dict(messages)
        repeated = self._repeated(path, root, v2)
        if text.startswith("<", spans[root].start) and ":" in text[spans[root].start: spans[root].open_end].split()[0]:
            raise ValueError(f"{path}: prefixed XLIFF elements are not supported; refusing to rewrite the file")

        for unit in root.findall(".//{*}unit" if v2 else ".//{*}trans-unit"):
            if not _modelled(unit):
                pending.pop(unit.get("id"), None)  # translate="no" or several segments: stays as written
        edits: list[tuple[int, int, str]] = []
        seen: set[str] = set()
        for file, unit in _units(root, v2):
            key = self._key(file, unit, repeated)
            if key in seen:
                continue  # the same id twice in one <file>: only the first is modelled
            seen.add(key)
            if key not in messages:
                span = spans[unit]
                edits.append((*line_span(text, span.start, span.end), ""))  # no longer in the source: prune
                continue
            pending.pop(key, None)
            if _field(unit, v2, field) != messages[key]:
                edits += _text_edits(text, spans, unit, v2, field, messages[key])

        nl = newline_of(text)
        groups: dict[str | None, str] = {}
        for key, value in pending.items():
            name, sep, uid = key.partition(SEP)
            origin = sources.get(key)
            group = name if sep else None
            groups[group] = groups.get(group, "") + (
                _render(uid if sep else key, value, None, "", v2) if is_source else
                _render(uid if sep else key, origin.value if origin else "", value, origin.note if origin else "", v2))
        files = root.findall("{*}file")
        for group, added in groups.items():
            file = next((f for f in files if group is None or _file_name(f) == group), None)
            if file is None:
                at = spans[root].close
                added = _file_xml(group or namespace or path.stem, self.source_locale, None if is_source else locale,
                                  v2, added)
            else:
                body = file if v2 else file.find("{*}body")
                span = spans[body if body is not None else file]
                if span.empty:
                    tag = text[span.start: span.end].rstrip(">").rstrip("/").rstrip()
                    edits.append((span.start, span.end, f"{tag}>{nl}{added.replace(chr(10), nl)}    </"
                                  f"{'file' if body is None or v2 else 'body'}>"))
                    continue
                at = span.close
            at -= len(indent_at(text, at, ""))
            edits.append((at, at, added.replace("\n", nl)))
        text = apply_edits(text, edits)
        try:
            xml_fromstring(text)
        except ET.ParseError as exc:
            raise ValueError(f"{path}: refusing to write malformed XML ({exc})") from exc
        write_source(path, text, encoding)
        self._bust_cache(path)
