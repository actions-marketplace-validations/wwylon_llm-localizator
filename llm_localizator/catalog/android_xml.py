"""Android ``strings.xml`` catalog adapter.

Android's plural model maps cleanly onto CLDR -- ``<item quantity="one">`` uses
the CLDR category names directly -- so the bridge here is mostly mechanical. The
awkward parts are Android's own escaping rules and its resource conventions.

* Apostrophes and double quotes must be backslash-escaped, and ``@`` or ``?`` at
  the start of a value would be read as a resource reference, so it is escaped.
* ``<string translatable="false">`` marks a resource that must never be
  translated; those are skipped on load, so they can never be sent to a model.
* Android positional arguments (``%1$s``) are preserved verbatim -- they are not
  ICU placeholders and must survive untouched.
* Plural ``<item>`` bodies use ``%d``; ICU uses ``#``. Converted both ways.

* Saving changes only the resources whose text changed: comments, colours, attributes and
  other resources stay as written. A literal ``#`` in a plural is ``'#'`` in ICU.

Locale directories follow Android's ``values-<qualifier>`` convention, where the
qualifier is not the BCP-47 tag: ``pt-BR`` is ``values-pt-rBR`` and ``zh-Hant`` is
``values-b+zh+Hant``. The template handles the common case; :meth:`android_qualifier`
does the transformation.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from ..core.plurals import (
    ANDROID_QUANTITIES, PluralSet, build_icu_plural, format_to_hash, hash_to_format, older_plural_reading, parse_icu_plural,
)
from .base import Catalog, FlatMessages, Message
from .state import note_older_reading
from .splice import apply_edits, indent_at, line_span, newline_of, read_source, write_source, xml_spans
from .xml_safe import xml_parse

__all__ = ["AndroidXmlCatalog", "android_qualifier"]

_UNESCAPE_RE = re.compile(r"\\(u[0-9a-fA-F]{4}|['\"@?\\nt])")
# Android resource names: a letter, then letters, digits, underscore, or dot.
_ANDROID_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_.]*$")
# A <string-array> item is the flat key ``name[index]``.
_ARRAY_KEY = re.compile(r"^([A-Za-z][A-Za-z0-9_.]*)\[(\d+)\]$")
_RESOURCE_REF = re.compile(r"\s*@(?:[\w.]+:)?[a-z]+/[\w.]+\s*")
# <xliff:g> only protects a span from translators; flattening it is harmless.
_FLATTENABLE = frozenset({"item", "{urn:oasis:names:tc:xliff:document:1.2}g"})


def _opaque(node) -> bool:
    """A resource kept exactly as written: a reference, or inline markup."""
    if node.tag not in ("string", "string-array", "plurals"):
        return False
    if node.tag == "string" and _RESOURCE_REF.fullmatch(node.text or "") and not len(node):
        return True
    return any(
        isinstance(child.tag, str) and child.tag not in _FLATTENABLE
        for child in node.iter() if child is not node
    )


def _value(node) -> str:
    """A node's text as Android shows it.

    White space outside ``"…"`` collapses to one space and is trimmed at both ends; quotes that are not escaped
    only protect the white space between them.
    """
    raw = "".join(node.itertext())
    out: list[str] = []
    quoted = gap = False
    pos = 0
    while pos < len(raw):
        ch = raw[pos]
        if ch in " \t\r\n" and not quoted:
            gap = True
            pos += 1
            continue
        if gap and out:
            out.append(" ")
        gap = False
        if ch == '"':
            quoted = not quoted
            out.append("")  # a quoted part counts as text even when it is empty
        elif ch == "\\" and (escape := _UNESCAPE_RE.match(raw, pos)):
            out.append(escape.group(0))
            pos = escape.end()
            continue
        else:
            out.append(ch)
        pos += 1
    return _unescape("".join(out))


def _check_android_name(key: str) -> None:
    """Refuse a name that would break the ``name="..."`` attribute."""
    if not (_ANDROID_NAME.fullmatch(key) or _ARRAY_KEY.fullmatch(key)):
        raise ValueError(
            f"Android resource name {key!r} must match {_ANDROID_NAME.pattern}"
        )


def android_qualifier(locale: str) -> str:
    """BCP-47 to Android resource qualifier: ``pt-BR`` -> ``pt-rBR``, ``zh-Hant`` -> ``b+zh+Hant``."""
    if "-" not in locale:
        return locale
    lang, *rest = locale.split("-")
    if len(rest) == 1 and re.fullmatch(r"[A-Za-z]{2}", rest[0]) and re.fullmatch(r"[a-z]{2,3}", lang):
        return f"{lang}-r{rest[0].upper()}"
    return "b+" + "+".join([lang, *rest])


def _old_qualifier(locale: str) -> str:
    """The folder name written before 0.6.13; wrong for scripts and numeric regions."""
    lang, _, region = locale.partition("-")
    return f"{lang}-r{region.upper()}" if region else locale


def locale_from_qualifier(qualifier: str) -> str:
    """Inverse of :func:`android_qualifier`: ``pt-rBR`` -> ``pt-BR``."""
    if qualifier.startswith("b+"):
        return qualifier[2:].replace("+", "-")
    m = re.fullmatch(r"([a-z]{2,3})-r([A-Z]{2})", qualifier)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    old = re.fullmatch(r"([a-z]{2,3})-r([A-Z]{4}|\d{3})((?:-[A-Z]{2}|-\d{3})?)", qualifier)
    if old:  # a folder from before 0.6.13, see _old_qualifier
        return f"{old.group(1)}-{old.group(2).title()}{old.group(3)}"
    return qualifier


def _unescape(text: str) -> str:
    def one(m: re.Match) -> str:
        tok = m.group(1)
        if tok == "n":
            return "\n"
        if tok == "t":
            return "\t"
        if len(tok) == 5 and tok[0] == "u":
            return chr(int(tok[1:], 16))
        return tok

    out = _UNESCAPE_RE.sub(one, text)
    if any("\ud800" <= ch <= "\udfff" for ch in out):  # an emoji written as two \\u escapes
        out = out.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    return out


def _escape(text: str) -> str:
    # Resource refs (@/?) must be checked on the raw value — quote/backslash
    # escaping can move a leading "@" off index 0 (e.g. "@it's").
    lead = "\\" if text[:1] in ("@", "?") else ""
    out = text.replace("\\", "\\\\").replace("'", "\\'").replace('"', '\\"')
    out = lead + out.replace("\n", "\\n").replace("\t", "\\t").replace("\r", "\\u000D")
    if text != text.strip(" ") or "  " in text:
        out = f'"{out}"'  # keeps the spaces Android would trim or collapse
    return xml_escape(out, {})


_TOKEN_RE = re.compile(r"<!--(.*?)-->|<(/?)([A-Za-z][\w.-]*)([^>]*)>", re.DOTALL)
_NAME_RE = re.compile(r'\bname="([^"]+)"')
_EXACT_MARK = "llm-localizator-exact "
# Prefix/suffix text and variable/keyword around a plural (no <plurals> slot).
_ICU_MARK = "llm-localizator-icu "
_MARKS = (_EXACT_MARK, _ICU_MARK)


def _clean_comment(body: str) -> str:
    return " ".join(body.split())


def _notes_from_xml(text: str) -> dict[str, str]:
    """Map resource name to its comment note: comments directly above it, or
    on the same line after its closing tag. Multi-line comments are joined."""
    notes: dict[str, str] = {}
    pending: list[str] = []
    last_name: str | None = None
    pos = 0
    gap = ""  # text since the previous token
    for m in _TOKEN_RE.finditer(text):
        gap = text[pos:m.start()]
        pos = m.end()
        if m.group(0).startswith("<!--"):
            body = _clean_comment(m.group(1))
            if body.startswith(_MARKS):
                continue
            if last_name and "\n" not in gap and last_name not in notes and not pending:
                notes[last_name] = body  # trailing comment on the resource's line
                continue
            pending.append(body)
            continue
        closing, tag, attrs = m.group(2), m.group(3), m.group(4)
        if not closing and tag in ("string", "plurals"):
            nm = _NAME_RE.search(attrs)
            if nm and pending:
                notes[nm.group(1)] = "; ".join(p for p in pending if p)
            last_name = nm.group(1) if nm else None
        elif closing and tag in ("string", "plurals"):
            pass  # keep last_name so a trailing comment attaches to it
        else:
            last_name = None
        if not (closing and tag in ("string", "plurals")):
            pending = []
        elif pending:
            pending = []
    return notes


def _marker_comment(mark: str, data: dict) -> str:
    import json

    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    # A comment may not contain "--"; - is a valid JSON escape for "-".
    return "<!-- " + mark + payload.replace("-", "\\u002d") + " -->"


def _exact_branches_comment(branches: dict[str, str]) -> str:
    return _marker_comment(_EXACT_MARK, branches)


def _parse_icu_frame(node) -> dict[str, str]:
    import json

    for child in node:
        if child.tag is ET.Comment and isinstance(child.text, str):
            body = child.text.strip()
            if body.startswith(_ICU_MARK):
                try:
                    data = json.loads(body[len(_ICU_MARK):])
                except ValueError:
                    continue
                if isinstance(data, dict):
                    return {str(k): str(v) for k, v in data.items()}
    return {}


def _parse_exact_branches(node) -> dict[str, str]:
    import json

    out: dict[str, str] = {}
    for child in node:
        if child.tag is ET.Comment and isinstance(child.text, str):
            body = child.text.strip()
            if body.startswith(_EXACT_MARK):
                try:
                    data = json.loads(body[len(_EXACT_MARK):])
                except ValueError:
                    continue
                if isinstance(data, dict):
                    out.update({str(k): format_to_hash(str(v), "%d") for k, v in data.items()})
    return out


def _modelled(node) -> bool:
    return (node.tag in ("string", "string-array", "plurals") and bool(node.get("name"))
            and node.get("translatable") != "false" and not _opaque(node))


def _older_value(node) -> str:
    """The text as versions before 0.6.13 read it: white space as in the file."""
    raw = "".join(node.itertext())
    if len(raw) > 1 and raw[0] == raw[-1] == '"' and not raw.endswith('\\"'):
        raw = raw[1:-1]
    return _unescape(raw)


def _node_values(node, _value=_value) -> FlatMessages:
    """The flat key(s) and text(s) of one resource."""
    name = node.get("name")
    if node.tag == "string":
        return {name: _value(node)}
    if node.tag == "string-array":
        return {f"{name}[{i}]": _value(item) for i, item in enumerate(node.findall("item"))}
    branches = {
        q: format_to_hash(_value(item), "%d")
        for item in node.findall("item")
        if (q := item.get("quantity")) in ANDROID_QUANTITIES
    }
    branches.update(_parse_exact_branches(node))  # `=0` etc., see save()
    if not branches:
        return {}
    frame = _parse_icu_frame(node)
    return {name: build_icu_plural(PluralSet(
        frame.get("v", "n"), branches,
        prefix=frame.get("p", ""), suffix=frame.get("s", ""),
        keyword=frame.get("k", "plural"),
    ))}


def _render_text(name: str, value: str) -> str:
    """``<string>`` or ``<plurals>`` for one flat key, without outer indentation."""
    plural = parse_icu_plural(value)
    if plural is None:
        return f'<string name="{name}">{_escape(value)}</string>'
    lines = [f'<plurals name="{name}">']
    frame = {k: v for k, v in (("p", plural.prefix), ("s", plural.suffix)) if v}
    if plural.variable != "n":
        frame["v"] = plural.variable
    if plural.keyword != "plural":
        frame["k"] = plural.keyword
    if frame:
        lines.append("        " + _marker_comment(_ICU_MARK, frame))
    exact: dict[str, str] = {}
    for quantity, text in plural.branches.items():
        if quantity not in ANDROID_QUANTITIES:
            # Android has no slot for `=0`; keep it in a marker comment
            # so it survives a save/load cycle instead of being dropped.
            exact[quantity] = hash_to_format(text, "%d")
            continue
        lines.append(f'        <item quantity="{quantity}">{_escape(hash_to_format(text, "%d"))}</item>')
    if exact:
        lines.append("        " + _exact_branches_comment(exact))
    return "\n".join([*lines, "    </plurals>"])


def _render_array(name: str, items: dict[int, str]) -> str:
    rows = [f"        <item>{_escape(items.get(i, ''))}</item>" for i in range(max(items) + 1)]  # gaps keep positions
    return "\n".join([f'<string-array name="{name}">', *rows, "    </string-array>"])


class AndroidXmlCatalog(Catalog):
    carries_notes = True  # <!-- comments --> immediately above a <string>

    locale_from_path = staticmethod(locale_from_qualifier)

    def __init__(self, root, path_template: str, source_locale: str = "en") -> None:
        super().__init__(root, path_template, source_locale)
        self.multi_namespace = "{namespace}" in path_template

    def format_locale(self, locale: str) -> str:
        return android_qualifier(locale)

    def namespaces(self) -> list[str]:
        return self.discover_namespaces()

    # ---- reading -----------------------------------------------------------

    def _parse_xml_root(self, path: Path):
        try:
            parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
            return xml_parse(path, parser=parser).getroot()
        except ET.ParseError as exc:
            raise ValueError(f"{path} is not valid XML: {exc}") from exc

    def _read_path(self, locale: str, namespace: str | None) -> Path:
        """The file to read: a folder with the name used before 0.6.13 counts until the right one exists."""
        path = self.path_for(locale, namespace)
        if not path.exists() and _old_qualifier(locale) != android_qualifier(locale):
            old = self.root / self.path_template.format(locale=_old_qualifier(locale), namespace=namespace or "")
            if old.exists():
                return old
        return path

    def _parse(self, locale: str, namespace: str | None):
        path = self._read_path(locale, namespace)
        if not path.exists():
            return None
        return self._cached_load(path, self._parse_xml_root)

    def load(self, locale: str, namespace: str | None = None) -> FlatMessages:
        root = self._parse(locale, namespace)
        if root is None:
            return {}

        out: FlatMessages = {}
        for node in root:
            if _modelled(node):
                values = _node_values(node)
                out.update(values)
                older = _node_values(node, _older_value)
                if older != values:
                    for key, text in values.items():
                        note_older_reading(text, older[key])
                        note_older_reading(text, older_plural_reading(older[key]))
        return out

    def load_entries(self, locale: str, namespace: str | None = None) -> dict[str, Message]:
        """Comments immediately preceding a resource (single or multi-line), or
        trailing it on the same line, are its translator note."""
        path = self._read_path(locale, namespace)
        values = self.load(locale, namespace)
        notes = _notes_from_xml(path.read_text(encoding="utf-8")) if path.exists() else {}
        return {
            k: Message(key=k, value=v, note=notes.get(k, ""))
            for k, v in values.items()
        }

    # ---- writing -----------------------------------------------------------

    def save(self, locale: str, namespace: str | None, messages: FlatMessages) -> None:
        for key in messages:
            _check_android_name(key)
        path = self.path_for(locale, namespace)
        path.parent.mkdir(parents=True, exist_ok=True)
        read_from = self._read_path(locale, namespace)
        text, encoding = (read_source(read_from) if read_from.exists()
                          else ('<?xml version="1.0" encoding="utf-8"?>\n<resources>\n</resources>\n', "utf-8"))
        try:
            root, spans = xml_spans(text)
        except ET.ParseError as exc:  # never rewrite a file we cannot read
            raise ValueError(f"{path} is not valid XML: {exc}") from exc
        nl = newline_of(text)
        edits: list[tuple[int, int, str]] = []

        arrays: dict[str, dict[int, str]] = {}
        texts: dict[str, str] = {}
        for key, value in messages.items():
            am = _ARRAY_KEY.fullmatch(key)
            if am:
                arrays.setdefault(am.group(1), {})[int(am.group(2))] = value
            else:
                texts[key] = value

        present: set[str] = set()
        for node in root:
            name, span = node.get("name"), spans[node]
            if not name or node.tag not in ("string", "string-array", "plurals"):
                continue  # colours, numbers and the like
            present.add(name)
            if not _modelled(node):
                continue  # translatable="false", references and marked-up strings stay as written
            current = _node_values(node)
            wanted = ({f"{name}[{i}]": v for i, v in arrays.get(name, {}).items()} if node.tag == "string-array"
                      else {k: v for k, v in texts.items() if k == name})
            if not wanted:
                if current or node.tag != "plurals":
                    edits.append((*line_span(text, span.start, span.end), ""))  # no longer in the source: prune
            elif wanted != current:
                edits += self._change(text, spans, node, name, wanted, nl)

        added: list[str] = []
        # `translatable="false"` resources belong in every locale but must never be translated.
        source_root = self._parse(self.source_locale, namespace) if locale != self.source_locale else None
        for node in source_root if source_root is not None else []:
            if node.get("translatable") == "false" and node.get("name") not in present:
                added.append(ET.tostring(node, encoding="unicode").strip())
        added += [_render_text(k, v) for k, v in texts.items() if k not in present]
        added += [_render_array(k, items) for k, items in arrays.items() if k not in present]
        if added:
            block = "".join(f"    {item}\n" for item in added).replace("\n", nl)
            span = spans[root]
            if span.empty:
                tag = text[span.start: span.end].rstrip(">").rstrip("/").rstrip()
                edits.append((span.start, span.end, f"{tag}>{nl}{block}</resources>"))
            else:
                at = span.close - len(indent_at(text, span.close, ""))
                lead = "" if text[:at].endswith("\n") else nl
                edits.append((at, at, lead + block))
        write_source(path, apply_edits(text, edits), encoding)
        self._bust_cache(path)

    @staticmethod
    def _change(text: str, spans, node, name: str, wanted: FlatMessages, nl: str) -> list[tuple[int, int, str]]:
        """Edits that give one existing resource its new text; attributes and inner comments stay when they can."""
        span = spans[node]
        items = node.findall("item")
        value = wanted.get(name)
        plural = parse_icu_plural(value) if value is not None else None
        if node.tag == "string" and value is not None and plural is None and not span.empty:
            return [(span.open_end, span.close, _escape(value))]
        if node.tag == "string-array" and set(wanted) == {f"{name}[{i}]" for i in range(len(items))}:
            return [(spans[item].open_end, spans[item].close, _escape(wanted[f"{name}[{i}]"]))
                    if not spans[item].empty else
                    (spans[item].start, spans[item].end, f"<item>{_escape(wanted[f'{name}[{i}]'])}</item>")
                    for i, item in enumerate(items) if _value(item) != wanted[f"{name}[{i}]"]]
        if node.tag == "plurals" and plural is not None:
            old = parse_icu_plural(_node_values(node).get(name, ""))
            same_frame = old is not None and (old.variable, old.prefix, old.suffix, old.keyword) == (
                plural.variable, plural.prefix, plural.suffix, plural.keyword)
            if old is not None and same_frame and set(old.branches) == set(plural.branches) and set(plural.branches) <= ANDROID_QUANTITIES:
                return [(spans[item].open_end, spans[item].close,
                         _escape(hash_to_format(plural.branches[item.get("quantity")], "%d")))
                        for item in items if not spans[item].empty and item.get("quantity") in plural.branches
                        and old.branches[item.get("quantity")] != plural.branches[item.get("quantity")]]
        new = (_render_text(name, value) if value is not None else
               _render_array(name, {int(k[len(name) + 1:-1]): v for k, v in wanted.items()}))
        head = new[: new.index(">") + 1]
        old_head = text[span.start: span.end if span.empty else span.open_end]
        kept = re.sub(r"\s*/?>$", ">", re.sub(r"^<[\w-]+", head[: head.index(" ")], old_head))
        return [(span.start, span.end, kept + new[len(head):].replace("\n", nl))]
