"""YAML catalog adapter (vue-i18n, Rails, and similar).

Structurally the same as ``json-nested``: nested mappings flattened to dotted
keys. YAML-specific wrinkles it has to handle:

**A locale-root wrapper.** Rails and vue-i18n conventionally nest the whole file
under its locale code::

    en:
      nav:
        home: Home

That wrapper is not part of the key path, so it is stripped on load and restored
on save. Detection is deliberately narrow -- a single top-level key equal to the
locale -- so a legitimate namespace that happens to share the locale's name is
not mangled.

**Implicit typing.** YAML reads ``yes``, ``no``, ``on``, ``off``, and ``1.0`` as
non-strings. Values are written with explicit quoting so a translation of "No"
does not round-trip into a boolean. Keys are always read as the text in the file
(``no:`` is the key ``no``, not ``False``).

**Everything else stays.** Saving replaces only the values that changed, at the
positions the YAML parser reports. Comments, lists, numbers, anchors and quoting
of other entries are untouched. The result is parsed again before it is written;
when the change cannot be made in place (an anchor shared by texts that now
differ), the file is rendered again from its node tree, which keeps all data but
not the comments.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .base import Catalog, FlatMessages
from .json_nested import unflatten_messages
from .splice import apply_edits, indent_at, line_span, newline_of, read_source, write_source

__all__ = ["YamlNestedCatalog"]

_STR = "tag:yaml.org,2002:str"
_MERGE = "tag:yaml.org,2002:merge"
_MAX_DEPTH = 64
_PROPERTIES = re.compile(r"(?:[&!]\S*\s+)*")  # anchor and tag in front of a value
_SIDE_COMMENT = re.compile(r"[ \t]+#[^\r\n]*")


class _CannotSplice(Exception):
    """The change cannot be made in place."""


@dataclass
class _Leaf:
    """One non-mapping value and how it is reached."""

    path: str
    key: yaml.Node
    value: yaml.Node
    parent: yaml.MappingNode
    shared: bool = False  # reached through an alias or a merge key
    merged_into: yaml.MappingNode | None = None  # the mapping whose ``<<`` brings it in

    @property
    def is_text(self) -> bool:
        return isinstance(self.value, yaml.ScalarNode) and self.value.tag == _STR


@dataclass
class _Tree:
    root: yaml.MappingNode | None
    leaves: dict[str, _Leaf] = field(default_factory=dict)
    mappings: dict[str, tuple[yaml.MappingNode, bool]] = field(default_factory=dict)  # path -> node, shared
    repeated: list[_Leaf] = field(default_factory=list)  # earlier entries of a key written twice

    def texts(self) -> FlatMessages:
        return {path: leaf.value.value for path, leaf in self.leaves.items() if leaf.is_text}

    def others(self) -> dict[str, str]:
        return {path: yaml.serialize(leaf.value, Dumper=yaml.SafeDumper)
                for path, leaf in self.leaves.items() if not leaf.is_text}


def _key_text(node: yaml.Node) -> str:
    if not isinstance(node, yaml.ScalarNode):
        raise ValueError(f"line {node.start_mark.line + 1}: a list or mapping used as a key is not supported")
    return node.value


def _walk(tree: _Tree, node: yaml.MappingNode, prefix: str, shared: bool, depth: int = 0) -> None:
    if depth > _MAX_DEPTH:
        raise ValueError(f"nesting deeper than {_MAX_DEPTH} levels")
    tree.mappings[prefix] = (node, shared)
    for key, value in node.value:
        if key.tag != _MERGE:
            continue
        for base in value.value if isinstance(value, yaml.SequenceNode) else [value]:
            if isinstance(base, yaml.MappingNode):
                before = set(tree.leaves)
                own = tree.mappings[prefix]
                _walk(tree, base, prefix, True, depth + 1)
                tree.mappings[prefix] = own
                for path in set(tree.leaves) - before:
                    leaf = tree.leaves[path]
                    if leaf.parent is base:
                        leaf.merged_into = node
    for key, value in node.value:
        if key.tag == _MERGE:
            continue
        name = _key_text(key)
        path = f"{prefix}.{name}" if prefix else name
        via = shared or value.start_mark.index < key.start_mark.index  # an alias points back to its anchor
        if isinstance(value, yaml.MappingNode) and value.value:
            _walk(tree, value, path, via, depth + 1)
            continue
        old = tree.leaves.pop(path, None)
        if old is not None and old.parent is node:
            tree.repeated.append(old)
        tree.leaves[path] = _Leaf(path, key, value, node, via)


def _compose(text: str) -> yaml.Node | None:
    return yaml.compose(text, Loader=yaml.SafeLoader)


def _has_locale_root(root: yaml.Node | None, locale: str) -> bool:
    return (isinstance(root, yaml.MappingNode) and len(root.value) == 1
            and isinstance(root.value[0][0], yaml.ScalarNode) and root.value[0][0].value == locale
            and isinstance(root.value[0][1], yaml.MappingNode))


def _tree_of(text: str, locale: str) -> _Tree:
    root = _compose(text)
    if root is None or (isinstance(root, yaml.ScalarNode) and root.tag == "tag:yaml.org,2002:null"):
        return _Tree(None)
    if not isinstance(root, yaml.MappingNode):
        raise ValueError("must contain a mapping at the top level")
    if _has_locale_root(root, locale):
        root = root.value[0][1]
    tree = _Tree(root)
    _walk(tree, root, "", False)
    return tree


def _quoted(value: str) -> str:
    out = yaml.serialize(yaml.ScalarNode(_STR, value, style='"'), Dumper=yaml.SafeDumper, allow_unicode=True,
                         width=float("inf"))
    return out.removesuffix("\n").removesuffix("\n...")


def _end(text: str, node: yaml.Node) -> int:
    """Where a value really ends; the parser's mark of a block collection is at the next entry."""
    if isinstance(node, (yaml.MappingNode, yaml.SequenceNode)) and not node.flow_style and node.value:
        last = node.value[-1]
        start = node.start_mark.index
        if isinstance(last, tuple):
            key, value = last
            if value.start_mark.index < key.start_mark.index:  # "key: *alias"
                return _alias_end(text, key)
            return max(_end(text, value), key.end_mark.index + 1)
        if last.start_mark.index < start:
            raise _CannotSplice
        return _end(text, last)
    end = node.end_mark.index
    if isinstance(node, yaml.ScalarNode) and node.style in ("|", ">"):
        end = node.start_mark.index + len(text[node.start_mark.index: end].rstrip())
    return end


def _alias_end(text: str, key: yaml.Node) -> int:
    match = re.compile(r"\s*:\s*\*[^\s,\]}]+").match(text, key.end_mark.index)
    if match is None:
        raise _CannotSplice
    return match.end()


def _line_end(text: str, pos: int) -> int:
    """*pos* moved behind a comment on the same line."""
    match = _SIDE_COMMENT.match(text, pos)
    return match.end() if match else pos


def _dump_block(tree: dict, indent: str, nl: str) -> str:
    text = yaml.safe_dump(_quote_all(tree), allow_unicode=True, sort_keys=False, default_flow_style=False,
                          width=float("inf"))
    return nl.join(indent + line for line in text.rstrip("\n").split("\n"))


def _dump_flow(tree: dict) -> str:
    text = yaml.safe_dump(_quote_all(tree), allow_unicode=True, sort_keys=False, default_flow_style=True,
                          width=float("inf"))
    return text.strip()[1:-1]


class _QuotedStr(str):
    """Marker so the dumper always quotes translated values."""


def _represent_quoted(dumper: yaml.Dumper, data: _QuotedStr):
    return dumper.represent_scalar(_STR, str(data), style='"')


yaml.add_representer(_QuotedStr, _represent_quoted)
yaml.add_representer(_QuotedStr, _represent_quoted, Dumper=yaml.SafeDumper)


def _quote_all(node):
    if isinstance(node, dict):
        return {k: _quote_all(v) for k, v in node.items()}
    return _QuotedStr(node) if isinstance(node, str) else node


class _Splicer:
    def __init__(self, text: str, tree: _Tree, messages: FlatMessages) -> None:
        self.text, self.tree, self.messages = text, tree, messages
        self.nl = newline_of(text)
        self.edits: list[tuple[int, int, str]] = []
        self.added: dict[str, str] = {}

    def run(self) -> str:
        if self.tree.root is None or not self.tree.root.value:
            raise _CannotSplice
        by_node: dict[int, list[_Leaf]] = {}
        for leaf in self.tree.leaves.values():
            by_node.setdefault(id(leaf.value), []).append(leaf)
        gone: list[_Leaf] = []
        for leaves in by_node.values():
            self._change(leaves, gone)
        for path in self.messages:
            if path not in self.tree.leaves:
                self.added[path] = self.messages[path]
        self._delete(gone)
        self._insert()
        return apply_edits(self.text, self.edits)

    def _change(self, leaves: list[_Leaf], gone: list[_Leaf]) -> None:
        """One value in the file, used by one path or (through anchors) by several."""
        if not leaves[0].is_text and not any(leaf.path in self.messages for leaf in leaves):
            return
        now = leaves[0].value.value if leaves[0].is_text else None
        if all(self.messages.get(leaf.path) == now and now is not None for leaf in leaves):
            return
        home = next((leaf for leaf in leaves if not leaf.shared), None)
        if home is None:
            raise _CannotSplice
        want = self.messages.get(home.path)
        if want is None:
            if len(leaves) > 1:
                raise _CannotSplice
            gone.append(home)
            return
        for leaf in leaves:
            own = self.messages.get(leaf.path)
            if leaf is home or own == want:
                continue
            target = leaf.merged_into
            if own is None or target is None or self.tree.mappings[leaf.path.rpartition(".")[0]][1]:
                raise _CannotSplice
            self.added[leaf.path] = own  # written next to the "<<", where it wins over the shared text
        if want != now:
            self._replace(home, want)

    def _replace(self, leaf: _Leaf, value: str) -> None:
        node = leaf.value
        if not isinstance(node, yaml.ScalarNode):
            raise _CannotSplice
        start, end = node.start_mark.index, _end(self.text, node)
        if start == end:  # "key:" without a value
            self.edits.append((leaf.key.end_mark.index + 1, leaf.key.end_mark.index + 1, " " + _quoted(value)))
            return
        properties = _PROPERTIES.match(self.text, start)
        if properties and node.tag == _STR and properties.end() < end:
            start = properties.end()
        self.edits.append((start, end, self._scalar(leaf, value)))

    def _scalar(self, leaf: _Leaf, value: str) -> str:
        """Keeps ``|`` for text of several lines; anything else is quoted."""
        body = value[:-1] if value.endswith("\n") else value
        if (leaf.value.style != "|" or "\n" not in body or body.endswith("\n") or body[:1].isspace()
                or not all(ch.isprintable() or ch == "\n" for ch in body)):
            return _quoted(value)
        pad = indent_at(self.text, leaf.key.start_mark.index, "") + "  "
        lines = [pad + line if line else "" for line in body.split("\n")]
        return ("|" if value.endswith("\n") else "|-") + self.nl + self.nl.join(lines)

    def _delete(self, gone: list[_Leaf]) -> None:
        removed = {id(leaf.key) for leaf in gone}
        removed |= {id(old.key) for old in self.tree.repeated if old.path not in self.messages}

        def empty_after(node: yaml.Node) -> bool:
            return (isinstance(node, yaml.MappingNode) and bool(node.value)
                    and all(id(k) in removed or empty_after(v) for k, v in node.value))

        def visit(node: yaml.MappingNode, path: str) -> None:
            for key, value in node.value:
                if value.start_mark.index < key.start_mark.index or key.tag == _MERGE:
                    continue
                name = f"{path}.{key.value}" if path else key.value
                if id(key) in removed or (empty_after(value) and not any(k.startswith(name + ".") for k in self.added)):
                    self._cut(node, key, value)
                elif isinstance(value, yaml.MappingNode):
                    visit(value, name)

        if removed:
            assert self.tree.root is not None
            visit(self.tree.root, "")

    def _cut(self, parent: yaml.MappingNode, key: yaml.Node, value: yaml.Node) -> None:
        start = key.start_mark.index
        end = max(_end(self.text, value), key.end_mark.index + 1)
        if parent.flow_style:
            after = re.compile(r"\s*,[ \t]*").match(self.text, end)
            if after:
                self.edits.append((start, after.end(), ""))
                return
            before = re.compile(r",\s*$").search(self.text, 0, start)
            self.edits.append((before.start() if before else start, end, ""))
            return
        self.edits.append((*line_span(self.text, start, _line_end(self.text, end)), ""))

    def _insert(self) -> None:
        groups: dict[int, tuple[yaml.MappingNode, FlatMessages]] = {}
        for path, value in self.added.items():
            parts = path.split(".")
            for cut in range(len(parts) - 1, -1, -1):
                found = self.tree.mappings.get(".".join(parts[:cut]))
                if found is not None:
                    break
            else:  # pragma: no cover - the root is always there
                raise _CannotSplice
            if found[1]:
                raise _CannotSplice
            groups.setdefault(id(found[0]), (found[0], {}))[1][".".join(parts[cut:])] = value
        for node, flat in groups.values():
            tree = unflatten_messages(flat)
            if node.flow_style:
                at = node.end_mark.index - 1
                at -= len(self.text[:at]) - len(self.text[:at].rstrip())
                self.edits.append((at, at, ("" if self.text[at - 1] in "{," else ", ") + _dump_flow(tree)))
                continue
            at = _line_end(self.text, _end(self.text, node))
            block = _dump_block(tree, " " * node.value[0][0].start_mark.column, self.nl)
            last_cut = next((e for e in self.edits if e[0] < at <= e[1] and not e[2]), None)
            if last_cut is None:
                self.edits.append((at, at, self.nl + block))
            else:  # the last entry goes: the new ones take its place
                self.edits.remove(last_cut)
                whole_line = self.text[last_cut[0] - 1: last_cut[0]] in ("", "\n")
                self.edits.append((*last_cut[:2], block + self.nl if whole_line else block.lstrip(" ")))


def _rebuilt(tree: _Tree, messages: FlatMessages) -> yaml.MappingNode:
    """The whole content as a new node tree; lists, numbers and tagged values are taken over."""
    root = yaml.MappingNode("tag:yaml.org,2002:map", [], flow_style=False)

    def put(path: list[str], value: yaml.Node) -> None:
        node = root
        for part in path[:-1]:
            child = next((v for k, v in node.value if k.value == part), None)
            if not isinstance(child, yaml.MappingNode):
                if child is not None:
                    raise ValueError(f"key {'.'.join(path)!r} collides with {part!r}")
                child = yaml.MappingNode("tag:yaml.org,2002:map", [], flow_style=False)
                node.value.append((yaml.ScalarNode(_STR, part), child))
            node = child
        if any(k.value == path[-1] for k, _v in node.value):
            raise ValueError(f"key {'.'.join(path)!r} is there twice")
        node.value.append((yaml.ScalarNode(_STR, path[-1]), value))

    for path, leaf in tree.leaves.items():
        if path in messages:
            put(path.split("."), yaml.ScalarNode(_STR, messages[path], style='"'))
        elif not leaf.is_text:
            put(path.split("."), leaf.value)
    for path, text in messages.items():
        if path not in tree.leaves:
            put(path.split("."), yaml.ScalarNode(_STR, text, style='"'))
    return root


class YamlNestedCatalog(Catalog):
    def __init__(self, root, path_template: str, source_locale: str = "en") -> None:
        super().__init__(root, path_template, source_locale)
        self.multi_namespace = "{namespace}" in path_template

    def namespaces(self) -> list[str]:
        return self.discover_namespaces()

    def load(self, locale: str, namespace: str | None = None) -> FlatMessages:
        path = self.path_for(locale, namespace)
        return self._cached_load(path, lambda p: self._read_tree(p, locale)[1].texts())

    @staticmethod
    def _read_tree(path: Path, locale: str) -> tuple[str, _Tree, str]:
        text, encoding = read_source(path)
        try:
            return text, _tree_of(text, locale), encoding
        except yaml.YAMLError as exc:
            raise ValueError(f"{path} is not valid YAML: {exc}") from exc
        except ValueError as exc:
            raise ValueError(f"{path}: {exc}") from exc

    def save(self, locale: str, namespace: str | None, messages: FlatMessages) -> None:
        path = self.path_for(locale, namespace)
        path.parent.mkdir(parents=True, exist_ok=True)
        text, tree, encoding = "", _Tree(None), "utf-8"
        if path.exists():
            # Raises on a file we cannot parse: overwriting it would lose the user's content (code health P1).
            text, tree, encoding = self._read_tree(path, locale)
        try:
            out = _Splicer(text, tree, messages).run()
            after = _tree_of(out, locale)
            kept = {p: v for p, v in tree.others().items() if p not in messages}
            if after.texts() != messages or any(after.others().get(p) != v for p, v in kept.items()):
                raise _CannotSplice
        except (_CannotSplice, yaml.YAMLError):
            out = self._render(path, locale, namespace, text, tree, messages)
        write_source(path, out, encoding)
        self._bust_cache(path)

    def _render(self, path: Path, locale: str, namespace: str | None, text: str, tree: _Tree,
                messages: FlatMessages) -> str:
        if text.strip():
            from .roundtrip import yaml_comments

            self._rewritten(path, yaml_comments(text))
        # Preserve the file's existing wrapper convention rather than imposing
        # ours: a file that had a locale root keeps it, one that did not stays
        # flat. New files follow the source locale's shape.
        body = _rebuilt(tree, messages)
        if self._wraps_by_convention(locale, namespace):
            body = yaml.MappingNode("tag:yaml.org,2002:map", [(yaml.ScalarNode(_STR, locale), body)], flow_style=False)
        out = yaml.serialize(body, Dumper=yaml.SafeDumper, allow_unicode=True, width=float("inf"))
        return out.replace("\n", newline_of(text))

    # ---- helpers -----------------------------------------------------------

    def _wraps_by_convention(self, locale: str, namespace: str | None) -> bool:
        for probe_locale in (locale, self.source_locale):
            path = self.path_for(probe_locale, namespace)
            if not path.exists():
                continue
            try:
                root = _compose(read_source(path)[0])
            except yaml.YAMLError:
                continue
            if isinstance(root, yaml.MappingNode):
                return _has_locale_root(root, probe_locale)
        return False
