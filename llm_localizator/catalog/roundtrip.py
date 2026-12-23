"""Would saving this message file lose something? (ADR-194)

The check loads a file, saves the same texts into a temporary copy and compares the two files. The comparison never
uses the adapter's own reader, because an adapter does not see what it drops: JSON, YAML and XML are read with their
general parsers, text formats line by line. Additions are fine; anything that is gone is a loss.

:class:`~llm_localizator.catalog.base.Catalog` runs it before the first write to a file and refuses the write on a
loss. ``[catalog] allow_lossy_writes = true`` lets a person switch the refusal off.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from .splice import read_source

__all__ = ["LossyWriteError", "inventory", "lost_on_save"]

_JSON = (".json", ".arb", ".xcstrings")
_XML = (".xml", ".resx", ".xlf", ".xliff", ".ts", ".stringsdict")
_YAML = (".yml", ".yaml")


class LossyWriteError(ValueError):
    """Saving would drop content that is not one of the texts."""


def _json_items(node, path: str = "") -> list[str]:
    if isinstance(node, dict) and node:
        return [item for k, v in node.items() for item in _json_items(v, f"{path}/{k}")]
    if isinstance(node, list) and node:
        return [item for i, v in enumerate(node) for item in _json_items(v, f"{path}[{i}]")]
    if node is None or node == "" or node == {} or node == []:
        return []  # a place for a text that is not there yet
    return [f"{path}: {json.dumps(node, ensure_ascii=False)}"]


def _xml_items(text: str) -> list[str]:
    from .xml_safe import xml_fromstring

    xml_fromstring(text)  # refuses entity tricks before the comment-keeping parser reads the file
    root = ET.fromstring(text, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True)))
    out: list[str] = []

    def visit(node, path: str) -> None:
        if not isinstance(node.tag, str):
            out.append(f"comment {(node.text or '').strip()}")
            return
        here = f"{path}/{node.tag.rpartition('}')[2]}"
        for name, value in node.attrib.items():
            out.append(f"{here}@{name.rpartition('}')[2]}={value}")
        if (node.text or "").strip():
            out.append(f"{here}: {' '.join((node.text or '').split())}")
        for child in node:
            visit(child, here)
            if (child.tail or "").strip():
                out.append(f"{here}: {' '.join((child.tail or '').split())}")

    visit(root, "")
    return out


def _yaml_items(text: str) -> list[str]:
    import yaml

    out: list[str] = []
    spans: list[tuple[int, int]] = []

    def visit(node, path: str, depth: int) -> None:
        if depth > 64:
            raise ValueError("nested too deeply")
        if isinstance(node, yaml.MappingNode) and node.value:
            for key, value in node.value:
                visit(key, "", depth + 1) if not isinstance(key, yaml.ScalarNode) else spans.append(
                    (key.start_mark.index, key.end_mark.index))
                visit(value, f"{path}.{getattr(key, 'value', '')}", depth + 1)
        elif isinstance(node, yaml.SequenceNode) and node.value:
            for i, value in enumerate(node.value):
                visit(value, f"{path}[{i}]", depth + 1)
        else:
            end = node.end_mark.index
            if isinstance(node, yaml.ScalarNode):
                if node.style in ("|", ">"):
                    end = node.start_mark.index + len(text[node.start_mark.index: end].rstrip())
                spans.append((node.start_mark.index, end))
            if node.value and node.tag != "tag:yaml.org,2002:null":  # else a place for a text that is not there yet
                out.append(f"{path}: {node.tag.rpartition(':')[2]} {node.value}")

    root = yaml.compose(text, Loader=yaml.SafeLoader)
    if root is not None:
        visit(root, "", 0)
    masked = list(text)
    for start, end in spans:
        masked[start:end] = "x" * (end - start)
    out += [f"comment {m.group(1).strip()}" for m in re.finditer(r"(?:^|(?<=\s))#([^\r\n]*)", "".join(masked))]
    return out


def _po_items(text: str) -> list[str]:
    out: list[str] = []
    field = value = ""
    for line in [*text.splitlines(), ""]:
        line = line.strip()
        if line.startswith('"') and field:
            value += line[1:].removesuffix('"')
            continue
        if field and value:
            parts = value.split("\\n") if field == "header" else [value]
            out += [f"{field} {p}" for p in parts if p and not p.startswith(("Plural-Forms:", "Language:"))]
        match = re.match(r'(msg\w+(?:\[\d+\])?)\s+"(.*?)"?$', line)
        if match:
            header = field == "msgid" and not value and match.group(1) == "msgstr"
            field, value = ("header" if header else match.group(1)), match.group(2)
            continue
        field = value = ""
        if line.startswith("#"):
            out.append(line)
    return out


def _csv_items(text: str) -> list[str]:
    import csv
    import io

    return [cell for row in csv.reader(io.StringIO(text, newline="")) for cell in row if cell.strip()]


def yaml_comments(text: str) -> list[str]:
    return [item for item in _yaml_items(text) if item.startswith("comment ")]


def inventory(path: Path) -> Counter[str]:
    """Everything of value in the file, each piece as one readable line."""
    raw = path.read_bytes()
    suffix = path.suffix.lower()
    if raw.startswith(b"bplist"):
        import plistlib

        return Counter(_json_items(json.loads(json.dumps(plistlib.loads(raw), default=str))))
    try:
        text = read_source(path)[0]
    except UnicodeDecodeError:
        text = raw.decode("iso-8859-1")
    if suffix in _JSON:
        items = _json_items(json.loads(text)) if text.strip() else []
    elif suffix in _XML:
        items = _xml_items(text) if text.strip() else []
    elif suffix in _YAML:
        items = _yaml_items(text)
    elif suffix in (".po", ".pot"):
        items = _po_items(text)
    elif suffix == ".csv":
        items = _csv_items(text)
    elif suffix in (".js", ".mjs"):
        items = re.findall(r"\w+", text)  # the layout of the module may change
    else:
        items = [line.strip().rstrip(",") for line in re.split(r"\r\n|\n|\r", text) if line.strip().rstrip(",")]
    return Counter(items)


def lost_on_save(catalog, locale: str, namespace: str | None = None) -> list[str]:
    """What saving the unchanged texts of one file would drop; ``[]`` when nothing is lost.

    Raises ``ValueError`` when the file cannot be read, and ``OSError`` when no temporary copy can be made.
    """
    path = catalog.path_for(locale, namespace)
    if not path.is_file() or path.suffix == ".pot":  # a template is never written
        return []
    root = Path(catalog.root).resolve()
    with tempfile.TemporaryDirectory(prefix="llm-loc-roundtrip-") as tmp:
        base = Path(tmp).resolve()
        copy_root = base / "a" / "b" / "c" / "d" / "e"  # room for a template that starts with "../"
        copy_root.mkdir(parents=True)

        def copied(original: Path) -> Path:
            target = Path(_relative(original.resolve(), root, copy_root)).resolve()
            if not target.is_relative_to(base):
                raise OSError(f"{original} is outside the project folder")
            return target

        for original in {path, catalog.path_for(catalog.source_locale, namespace)}:
            if original.is_file():
                target = copied(original)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(original, target)
        twin = type(catalog)(copy_root, catalog.path_template, catalog.source_locale)
        twin.write_guard = False
        twin.allow_lossy = True  # measure the loss, do not refuse it
        target = copied(path)
        if twin.path_for(locale, namespace).resolve() != target:
            raise OSError(f"{path} is outside the project folder")
        existing = twin.load(locale, namespace)
        source = twin.load(catalog.source_locale, namespace)
        # What a real write does with untouched texts: missing ones may be filled, none is removed.
        twin.save(locale, namespace, {**twin.merge_for_write(source, existing, {}), **existing})
        if target.read_bytes() == path.read_bytes():
            return []
        try:
            return sorted((inventory(path) - inventory(target)).elements())
        except (ET.ParseError, SyntaxError) as exc:
            raise ValueError(f"{path} cannot be read: {exc}") from exc


def _relative(path: Path, root: Path, copy_root: Path) -> str:
    import os

    try:
        return os.path.join(copy_root, os.path.relpath(path, root))
    except ValueError as exc:  # another drive
        raise OSError(f"{path} is on another drive than the project") from exc
