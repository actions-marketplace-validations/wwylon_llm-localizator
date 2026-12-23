"""JavaScript module catalogue adapter: ``export default { key: "text", fn: (p) => <template> }``.

Hand-written UI catalogues in web apps (``web/locales/<locale>.js``) look like this. The
adapter reads them without running them. A write re-emits the object: entries that did
not change keep their source text, comments stay attached to the entry that follows them.

What is translatable (flat key -> text):

- string literals ``key: "text"``                     -> ``key``
- nested string leaves ``key: { a: "x" }``, ``[...]`` -> ``key.a``, ``key.0``
- arrow functions whose body is one template literal whose ``${…}`` holes are plain
  parameter names: ``(p, n) => <template ${p} of ${n}>`` -> ``key`` = ``"{p} of {n}"``

What is kept as written and never shown to translators: every other expression,
including plural ternaries inside holes, nested templates and escapes. A removed key
is dropped on write; a new key is appended as a string.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .base import Catalog, FlatMessages, warn_comments_lost
from .splice import write_like

__all__ = ["JsModuleCatalog"]

_IDENT = re.compile(r"[A-Za-z_$][\w$]*\Z")   # a whole key or parameter name
_IDENT_AT = re.compile(r"[A-Za-z_$][\w$]*")  # an identifier at a position in the source
_ARROW_HEAD = re.compile(r"\s*(\(([^()]*)\)|([A-Za-z_$][\w$]*))\s*=>\s*")
_HOLE = re.compile(r"\$\{\s*([A-Za-z_$][\w$]*)\s*\}")
_ICU = re.compile(r"\{([A-Za-z_$][\w$]*)\}")
_EXPORT = re.compile(r"export\s+default\s*\{")


_SIMPLE_ESC = {"\\": "\\", "'": "'", '"': '"', "n": "\n", "t": "\t", "r": "\r"}


def _single_quoted(raw: str) -> str | None:
    """Text of a 'single-quoted' literal; None for escapes we do not decode."""
    parts = re.split(r"\\(.)", raw[1:-1], flags=re.DOTALL)
    if any(esc not in _SIMPLE_ESC for esc in parts[1::2]):
        return None
    return "".join(_SIMPLE_ESC[part] if n % 2 else part for n, part in enumerate(parts))


class _Node:
    """A parsed value. ``kind`` is str, fn, obj, arr or raw."""

    __slots__ = ("kind", "raw", "value", "children", "comments", "tail", "text", "params")

    def __init__(self, kind, raw, *, value=None, children=None, text=None, params=None):
        self.kind = kind
        self.raw = raw                 # source text as found (str/fn/raw/containers)
        self.value = value             # decoded text for str
        self.children = children or [] # obj: (key_raw, key, node); arr: (None, index, node)
        self.comments: list[list[str]] = [[] for _ in self.children]  # comments before each child
        self.tail: list[str] = []      # comments before the closing brace
        self.text = text               # ICU text of an exposed function, else None
        self.params = params


class _Parser:
    """Recursive descent over the subset of JavaScript a locale module uses."""

    def __init__(self, src: str) -> None:
        self.s = src
        self.i = 0
        self.pending: list[str] = []
        self.skipped_comments = False

    # ---- low level ---------------------------------------------------------

    def ws(self) -> None:
        s, n = self.s, len(self.s)
        while self.i < n:
            c = s[self.i]
            if c.isspace():
                self.i += 1
            elif s.startswith("//", self.i):
                j = s.find("\n", self.i)
                end = n if j < 0 else j
                self.pending.append(s[self.i:end].rstrip("\r"))
                self.i = n if j < 0 else j + 1
            elif s.startswith("/*", self.i):
                j = s.find("*/", self.i + 2)
                if j < 0:
                    raise ValueError("js-module: unterminated /* comment")
                self.pending.append(s[self.i:j + 2])
                self.i = j + 2
            else:
                break

    def take_comments(self) -> list[str]:
        out, self.pending = self.pending, []
        return out

    def fail(self, what: str) -> ValueError:
        line = self.s.count("\n", 0, self.i) + 1
        return ValueError(f"js-module: expected {what} at line {line}")

    def string_end(self, j: int) -> int:
        q = self.s[j]
        k = j + 1
        while True:
            if k >= len(self.s):
                raise ValueError("js-module: unterminated string")
            c = self.s[k]
            if c == "\\":
                k += 2
            elif c == q:
                return k + 1
            else:
                k += 1

    def template_end(self, j: int) -> int:
        k = j + 1
        while True:
            if k >= len(self.s):
                raise ValueError("js-module: unterminated template literal")
            c = self.s[k]
            if c == "\\":
                k += 2
            elif c == "`":
                return k + 1
            elif c == "$" and self.s.startswith("${", k):
                k = self.brace_end(k + 1)
            else:
                k += 1

    def brace_end(self, j: int) -> int:
        """Index just past the ``{…}`` group opening at ``j``; strings and templates skipped."""
        depth = 0
        k = j
        while True:
            if k >= len(self.s):
                raise ValueError("js-module: unbalanced braces")
            c = self.s[k]
            if c in "\"'":
                k = self.string_end(k)
                continue
            if c == "`":
                k = self.template_end(k)
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return k + 1
            k += 1

    def expr_end(self, j: int) -> int:
        """End of an expression starting at ``j``: the first top-level ``,`` ``}`` or ``]``."""
        k = j
        depth = 0
        while k < len(self.s):
            c = self.s[k]
            if c in "\"'":
                k = self.string_end(k)
                continue
            if c == "`":
                k = self.template_end(k)
                continue
            if c in "([{":
                depth += 1
            elif c in ")]}":
                if depth == 0:
                    return k
                depth -= 1
            elif c == "," and depth == 0:
                return k
            k += 1
        return k

    # ---- grammar -----------------------------------------------------------

    def parse_module(self) -> tuple[str, _Node]:
        m = _EXPORT.search(self.s)
        if not m:
            raise ValueError("js-module: no `export default {` object in the file")
        header = self.s[: m.start()]
        self.i = m.end() - 1
        node = self.value()
        if node.kind != "obj":
            raise ValueError("js-module: `export default` is not an object literal")
        return header, node

    def value(self) -> _Node:
        self.ws()
        self.pending = []
        s, i = self.s, self.i
        if i >= len(s):
            raise self.fail("a value")
        c = s[i]
        if c == "{":
            return self.obj()
        if c == "[":
            return self.arr()
        if c in "\"'":
            end = self.string_end(i)
            raw = s[i:end]
            self.i = end
            if c == '"':
                try:
                    return _Node("str", raw, value=json.loads(raw))
                except ValueError:
                    pass
            text = _single_quoted(raw) if c == "'" else None
            return _Node("raw", raw) if text is None else _Node("str", raw, value=text)
        head = _ARROW_HEAD.match(s, i)
        end = self.expr_end(i)
        raw = s[i:end].rstrip()
        self.i = i + len(raw)
        if head and head.start() == i:
            return self.fn_node(raw)
        return _Node("raw", raw)

    def obj(self) -> _Node:
        start = self.i
        self.i += 1  # {
        children: list = []
        comments: list[list[str]] = []
        while True:
            self.ws()
            if self.s[self.i] == "}":
                tail = self.take_comments()
                self.i += 1
                break
            before = self.take_comments()
            key_start = self.i
            if self.s[self.i] in "\"'":
                end = self.string_end(self.i)
                key_raw = self.s[key_start:end]
                key = json.loads(key_raw) if key_raw[0] == '"' else key_raw[1:-1]
                self.i = end
            else:
                m = _IDENT_AT.match(self.s, self.i)
                if not m:
                    raise self.fail("a key")
                key_raw = key = m.group(0)
                self.i = m.end()
            self.ws()
            if self.s[self.i] != ":":
                raise self.fail("':'")
            self.i += 1
            node = self.value()
            children.append((key_raw, key, node))
            comments.append(before)
            self.ws()
            if self.s[self.i] == ",":
                self.i += 1
        out = _Node("obj", self.s[start:self.i], children=children)
        out.comments = comments
        out.tail = tail
        self.skipped_comments = self.skipped_comments or bool(sum(map(len, comments)) or tail)
        return out

    def arr(self) -> _Node:
        start = self.i
        self.i += 1  # [
        children: list = []
        idx = 0
        while True:
            self.ws()
            if self.s[self.i] == "]":
                self.i += 1
                break
            node = self.value()
            children.append((None, idx, node))
            idx += 1
            self.ws()
            if self.s[self.i] == ",":
                self.i += 1
        return _Node("arr", self.s[start:self.i], children=children)

    @staticmethod
    def fn_node(raw: str) -> _Node:
        head = _ARROW_HEAD.match(raw)
        if head is None:
            return _Node("fn", raw)
        body = raw[head.end():]
        if head.group(2) is not None:
            params = [p.strip() for p in head.group(2).split(",") if p.strip()]
        else:
            params = [head.group(3)]
        if not all(_IDENT.match(p) for p in params):
            return _Node("fn", raw)
        if len(body) < 2 or body[0] != "`" or body[-1] != "`":
            return _Node("fn", raw)
        text = _template_to_icu(body[1:-1], set(params))
        if text is None:
            return _Node("fn", raw)
        return _Node("fn", raw, text=text, params=params)


def _template_to_icu(body: str, params: set[str]) -> str | None:
    """``${p} of ${n}`` -> ``{p} of {n}``; None when the body is not that simple."""
    stripped = _HOLE.sub("", body)
    if "\\" in body or "{" in stripped or "}" in stripped or "`" in stripped or "$" in stripped:
        return None
    for m in _HOLE.finditer(body):
        if m.group(1) not in params:
            return None
    return _HOLE.sub(lambda m: "{" + m.group(1) + "}", body)


def _icu_to_template(text: str, params: list[str]) -> str | None:
    """Inverse of :func:`_template_to_icu`; None if the text cannot be written back safely."""
    names = set(_ICU.findall(text))
    if not names <= set(params):
        return None
    if "${" in text or "\\" in text or "`" in text:
        return None
    if "{" in _ICU.sub("", text) or "}" in _ICU.sub("", text) or "$" in _ICU.sub("", text):
        return None
    return _ICU.sub(lambda m: "${" + m.group(1) + "}", text)


def _str_literal(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)


def _key_raw(key: str) -> str:
    return key if _IDENT.match(key) else _str_literal(key)


def _leaves(node: _Node, prefix: str, out: dict) -> None:
    """Translatable leaves of *node*: flat key -> current text."""
    if node.kind == "str":
        out[prefix] = node.value
    elif node.kind == "fn" and node.text is not None:
        out[prefix] = node.text
    elif node.kind in ("obj", "arr"):
        for _key_raw, key, child in node.children:
            _leaves(child, f"{prefix}.{key}", out)


def _render(node: _Node, messages: FlatMessages, prefix: str, depth: int) -> tuple[str, bool]:
    """Source for *node* with translatable leaves taken from *messages*; (text, changed)."""
    if node.kind == "str":
        new = messages.get(prefix, node.value)
        if new == node.value:
            return node.raw, False
        return _str_literal(new), True
    if node.kind == "fn" and node.text is not None:
        new = messages.get(prefix, node.text)
        if new == node.text:
            return node.raw, False
        body = _icu_to_template(new, node.params)
        if body is None:
            return node.raw, False  # a placeholder that cannot be written back: keep the source
        head = "(" + ", ".join(node.params) + ") => " if node.params else "() => "
        return f"{head}`{body}`", True
    if node.kind in ("obj", "arr"):
        leaves: dict = {}
        _leaves(node, prefix, leaves)
        added: list[tuple[str, str]] = []
        if node.kind == "obj":
            children = {str(key): child for _raw, key, child in node.children}
            for full in messages:
                if not full.startswith(prefix + ".") or full in leaves:
                    continue
                rest = full[len(prefix) + 1 :]
                head, dot, _tail = rest.partition(".")
                if dot and head in children and children[head].kind in ("obj", "arr"):
                    continue  # the nested container takes it
                added.append((rest, messages[full]))
        if not any(k in messages for k in leaves) and leaves and not added:
            return "", True  # every translatable value of this container was removed
        changed = False
        inner = "  " * (depth + 1)
        lines: list[str] = []
        for idx, (key_raw, key, child) in enumerate(node.children):
            sub = f"{prefix}.{key}"
            child_leaves: dict = {}
            _leaves(child, sub, child_leaves)
            if child_leaves and not any(k in messages for k in child_leaves):
                changed = True
                continue
            text, c = _render(child, messages, sub, depth + 1)
            changed = changed or c
            for comment in node.comments[idx] if idx < len(node.comments) else []:
                lines.append(inner + comment)
            if node.kind == "obj":
                lines.append(f"{inner}{key_raw}: {text},")
            else:
                lines.append(f"{inner}{text},")
        for rest, value in added:
            changed = True
            lines.append(f"{inner}{_key_raw(rest)}: {_str_literal(value)},")
        if not changed:
            return node.raw, False
        close = "  " * depth
        if not lines:
            return ("{}" if node.kind == "obj" else "[]"), True
        opener, closer = ("{", "}") if node.kind == "obj" else ("[", "]")
        return opener + "\n" + "\n".join(lines) + "\n" + close + closer, True
    return node.raw, False


class JsModuleCatalog(Catalog):
    """One ``export default {…}`` module per locale (single file, no namespaces)."""

    multi_namespace = False

    def namespaces(self) -> list[str]:
        return [""]

    def load(self, locale: str, namespace: str | None = None) -> FlatMessages:
        return self._cached_load(self.path_for(locale, namespace), self._parse)

    @staticmethod
    def _parse(path: Path) -> FlatMessages:
        _header, root = _Parser(path.read_text(encoding="utf-8-sig")).parse_module()
        out: dict = {}
        for _key_raw, key, node in root.children:
            _leaves(node, str(key), out)
        return out

    def save(self, locale: str, namespace: str | None, messages: FlatMessages) -> None:
        path = self.path_for(locale, namespace)
        text = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
        if text:
            parser = _Parser(text)
            header, root = parser.parse_module()
            if parser.skipped_comments:
                warn_comments_lost(path, "js-module", lambda _t: False)
        else:
            header, root = "", _Node("obj", "", children=[])
        lines: list[str] = []
        known: set[str] = set()
        for idx, (key_raw, key, node) in enumerate(root.children):
            top = str(key)
            leaves: dict = {}
            _leaves(node, top, leaves)
            known.update(leaves)
            grows = node.kind == "obj" and any(
                k.startswith(top + ".") and k not in leaves for k in messages
            )
            if leaves and not grows and not any(k in messages for k in leaves):
                continue  # every translatable value of this entry was removed
            if grows:
                known.update(k for k in messages if k.startswith(top + "."))
            for comment in root.comments[idx]:
                lines.append("  " + comment)
            rendered, _changed = _render(node, messages, top, 1)
            lines.append(f"  {key_raw}: {rendered},")
        for key, value in messages.items():
            if key in known:
                continue
            lines.append(f"  {_key_raw(key)}: {_str_literal(value)},")
        for comment in root.tail:
            lines.append("  " + comment)
        body = "export default {\n" + "\n".join(lines) + ("\n" if lines else "") + "};\n"
        write_like(path, header + body)
        self._bust_cache(path)
