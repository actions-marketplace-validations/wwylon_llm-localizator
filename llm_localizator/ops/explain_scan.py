"""Why one source line was or was not reported by the hardcoded-string scanner (M6, ADR-154).

``llm-localizator explain-scan app/views.py:42`` walks the same steps as a scan, for one file: path skip rules and
``[scan] exclude``, file type, minified/unreadable files, the file's scanner, brand names and ignore directives. For a
line with no hit, each quoted literal on it gets the first filter that rejects it (translation call, API/enum token,
not prose). People use it to understand a report; agents use the JSON to decide between a fix and a directive.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ..projects import ProjectConfig
from .types import OpResult

__all__ = ["ExplainScanRequest", "op_explain_scan", "explain_line", "agent_prompt", "batch_prompt", "BATCH_MAX"]

_QUOTED = re.compile(r"""(["'`])((?:\\.|(?!\1)[^\\\n])*)\1""")

#: Lines of code shown above and below the explained line.
CONTEXT_LINES = 3

_HASH_COMMENT = {".py", ".rb", ".sh", ".yml", ".yaml", ".toml", ".r", ".pl", ".ps1", ".cfg", ".ini"}
_MARKUP_COMMENT = {".html", ".htm", ".xml", ".svg", ".xhtml"}


def _loose(text: str) -> str:
    """Compare a hit (escapes resolved, spaces folded) with the raw literal on the line."""
    return " ".join(re.sub(r"\\[nrt]", " ", text).split())


def _ignore_comment(rel: str) -> str:
    suffix = Path(rel).suffix.lower()
    if suffix in _HASH_COMMENT:
        return "# l10n-ignore"
    if suffix in _MARKUP_COMMENT:
        return "<!-- l10n-ignore -->"
    return "// l10n-ignore"


def agent_prompt(cfg: ProjectConfig, data: dict) -> str:
    """A self-contained task for a coding agent: localize the reported text on this line, or mark it ignored."""
    hits = [h for h in data.get("hits", []) if h.get("state") == "reported"] or list(data.get("hits", []))
    if not hits or not data.get("line"):
        return ""
    rel, line = data["file"], data["line"]
    catalogue = cfg.catalog_path.replace("{locale}", cfg.source_locale)
    width = len(str(max(c["line"] for c in data.get("context") or [{"line": line}])))
    code = "\n".join(f"{'>' if c['line'] == line else ' '} {c['line']:>{width}} | {c['code']}"
                     for c in data.get("context") or [])
    texts = ", ".join(repr(h["text"]) for h in hits)
    parts = [
        f"# Hardcoded text in {rel}:{line} ({cfg.name})",
        "",
        f"The llm-localizator scanner reported {texts} as text that users may see but that is not in the "
        "translation catalogue.",
        "",
        f"```\n{code}\n```",
        "",
    ]
    for h in hits:
        why = h.get("reason") or "prose outside any known UI position"
        parts.append(f"- {h['text']!r}: confidence {h['confidence']}; scanner note: {why}")
    parts += [
        "",
        "Decide first whether the text is shown to users (labels, buttons, messages, titles, errors they read).",
        "",
        "If it is shown to users:",
        f"1. Add it as English source text to `{catalogue}` under a new, descriptive key that fits the keys "
        "around it. Keep any {placeholders} as they are.",
        "2. Replace the literal in the code with the project's translation call, so the same text comes from the "
        "catalogue.",
        f"   How this project routes texts: {data.get('routingNote') or 'use the translation function the file already uses.'}",
        "3. Do not edit other languages: `llm-localizator translate` fills them in.",
        "",
        "If it is not shown to users (a log line, an identifier, a command, test data, a brand name):",
        f"- Leave the code as it is and add `{_ignore_comment(rel)}` as a comment at the end of that line "
        "(or the `-next-line` form on the line above), with a few words why.",
        "",
        f"Check: `llm-localizator explain-scan {rel}:{line}` must no longer list it as reported.",
    ]
    return "\n".join(parts) + "\n"


#: Most findings one batch prompt carries (an agent works through them in one go; more would swamp it).
BATCH_MAX = 40
#: Lines of code shown above and below each finding in a batch prompt.
BATCH_CONTEXT = 1


def _read_lines(cfg: ProjectConfig, rel: str, cache: dict) -> list[str]:
    if rel not in cache:
        path = (Path(cfg.root) / rel).resolve()
        try:
            path.relative_to(Path(cfg.root).resolve())
            cache[rel] = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except (ValueError, OSError):
            cache[rel] = []
    return cache[rel]


def batch_prompt(cfg: ProjectConfig, hits: list[dict], routing_note: str = "", total: int | None = None) -> str:
    """One task for a coding agent covering many findings: the rules once, then each finding with its code."""
    if not hits:
        return ""
    shown = hits[:BATCH_MAX]
    total = len(hits) if total is None else total
    catalogue = cfg.catalog_path.replace("{locale}", cfg.source_locale)
    files = sorted({h["file"] for h in shown})
    parts = [
        f"# Hardcoded texts in {cfg.name}: {len(shown)} finding(s) in {len(files)} file(s)",
        "",
        "The llm-localizator scanner reported these as texts users may see that are not in the translation "
        "catalogue. Go through them one by one. For each, decide first whether users see it (labels, buttons, "
        "messages, titles, errors they read).",
        "",
        "If users see it:",
        f"1. Add it as English source text to `{catalogue}` under a new, descriptive key that fits the keys "
        "around it. Reuse one key when the same text appears more than once. Keep any {placeholders}.",
        "2. Replace the literal in the code with the project's translation call.",
        f"   How this project routes texts: {routing_note or 'use the translation function the file already uses.'}",
        "3. Do not edit other languages: `llm-localizator translate` fills them in.",
        "",
        "If users never see it (a log line, an identifier, a command, test data, a brand name): leave the code and "
        "add an `l10n-ignore` comment at the end of that line (`# l10n-ignore` in Python/YAML, "
        "`<!-- l10n-ignore -->` in HTML, `// l10n-ignore` elsewhere), with a few words why.",
        "",
        "When done, run `llm-localizator agent-hardcoded` (or `explain-scan FILE:LINE` for one) and check that "
        "none of these is reported any more.",
    ]
    if total > len(shown):
        parts += ["", f"This is the first {len(shown)} of {total}; the rest follow in a later prompt."]
    cache: dict = {}
    for n, h in enumerate(shown, 1):
        rel, line = h["file"], int(h.get("line") or 0)
        why = h.get("reason") or "prose outside any known UI position"
        parts += ["", f"## {n}. {rel}:{line}", "",
                  f"Text {h['text']!r} · confidence {h.get('confidence') or 'medium'} · scanner note: {why}"]
        if h.get("existing_key"):
            parts.append(f"The catalogue already has this text at `{h['existing_key']}`: reuse that key.")
        lines = _read_lines(cfg, rel, cache)
        if 1 <= line <= len(lines):
            lo, hi = max(1, line - BATCH_CONTEXT), min(len(lines), line + BATCH_CONTEXT)
            width = len(str(hi))
            code = "\n".join(f"{'>' if k == line else ' '} {k:>{width}} | {lines[k - 1]}" for k in range(lo, hi + 1))
            parts += ["", f"```\n{code}\n```"]
    return "\n".join(parts) + "\n"


@dataclass
class ExplainScanRequest:
    target: str = ""            # ``path:line`` (``path`` alone explains every hit in the file)
    adapter: str | None = None
    text: str = ""              # the finding as the stored scan listed it (web page), for the agent prompt
    confidence: str = ""


def _split_target(target: str) -> tuple[str, int | None]:
    m = re.fullmatch(r"(.+?):(\d+)", target.strip())
    if m:
        return m.group(1), int(m.group(2))
    return target.strip(), None


def _literal_verdict(text: str, line: str) -> str:
    from ..scan.literals import _ROUTED_ARG
    from ..scan.negatives import is_non_ui_literal
    from ..scan.prose import is_prose

    if any(text == (m.group(2) or m.group(4)) for m in _ROUTED_ARG.finditer(line)):
        return "inside a translation call: already routed"
    if not text.strip() or not any(ch.isalpha() for ch in text):
        return "no letters: not text"
    if is_non_ui_literal(text):
        return "API/enum token, CSS, SQL or path data (negatives filter)"
    if not is_prose(text):
        return "not prose: one word, an identifier or a key (reported only in a known UI position)"
    return "prose, but no rule for this position reported it (not a known UI sink, or a log/debug call)"


def explain_line(cfg: ProjectConfig, rel: str, line: int | None, adapter: str | None = None) -> dict:
    """Machine-readable explanation for *rel* (relative to the project root) and optional 1-based *line*."""
    from ..core.languages import language_for_suffix
    from ..scan import scanner_from_config
    from ..scan.base import ScanResult, drop_brand_hits, path_is_skipped, read_source_lines
    from ..scan.usage_calls import EXTRA_ROUTED

    root = Path(cfg.root)
    path = (root / rel).resolve()
    out: dict = {"file": rel, "line": line, "steps": [], "hits": [], "literals": []}
    steps = out["steps"]
    try:
        rel = path.relative_to(root.resolve()).as_posix()
        out["file"] = rel
    except ValueError:
        steps.append({"step": "path", "verdict": "outside the project root"})
        return out
    if not path.is_file():
        steps.append({"step": "path", "verdict": "no such file"})
        return out
    if line is not None:
        try:
            all_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            all_lines = []
        if 1 <= line <= len(all_lines):
            lo, hi = max(1, line - CONTEXT_LINES), min(len(all_lines), line + CONTEXT_LINES)
            out["context"] = [{"line": n, "code": all_lines[n - 1]} for n in range(lo, hi + 1)]
    try:
        scanner = scanner_from_config(cfg, adapter)
    except ValueError as exc:
        if adapter:
            raise  # an unknown adapter the caller named is their error
        steps.append({"step": "scanner", "verdict": str(exc)})
        return out
    src_dirs =[d for d in scanner.src_dirs if d in (".", "") or rel == d or rel.startswith(d.rstrip("/") + "/")]
    if not src_dirs:
        steps.append({"step": "src_dirs", "verdict": f"not under [scan] src_dirs {list(scanner.src_dirs)}"})
        return out
    if path_is_skipped(path, exclude=scanner.exclude, unskip=scanner.unskip, root=root):
        steps.append({"step": "skip", "verdict": "skipped: docs/tests/tooling folder or [scan] exclude ([scan] unskip "
                                                 "brings soft-skipped folders back)"})
        return out
    lang = language_for_suffix(path.suffix)
    if lang is None and path.suffix.lower() not in (".txt", ".yml", ".yaml"):
        steps.append({"step": "language", "verdict": f"no scanner reads {path.suffix or 'extension-less'} files"})
        return out
    steps.append({"step": "language", "verdict": lang.id if lang else path.suffix.lower()[1:]})
    result = ScanResult()
    lines = read_source_lines(path, result, rel)
    if lines is None:
        steps.append({"step": "read", "verdict": (result.skipped or result.unreadable or ["unreadable"])[-1]})
        return out
    token = EXTRA_ROUTED.set(frozenset(scanner.t_functions))
    try:
        scanner.scan_file(path, lines, result)
        if lang is not None and lang.detector == "literal" and not result.hardcoded:
            from ..scan.literals import scan_literal_file

            scan_literal_file(scanner, path, lines, result)
    finally:
        EXTRA_ROUTED.reset(token)
    raw = list(result.hardcoded)
    drop_brand_hits(result, root)
    branded = [h for h in raw if h not in result.hardcoded]
    kept = list(result.hardcoded)
    suppressed: list = []
    if scanner.apply_directives:
        from ..scan.directives import apply_directives

        kept, _ = apply_directives(lines, kept, scanner.directive_aliases, rel)
        suppressed = [h for h in result.hardcoded if h not in kept]
    for hit, state in [*((h, "reported") for h in kept), *((h, "brand name: dropped") for h in branded),
                       *((h, "suppressed by an ignore directive") for h in suppressed)]:
        if line is None or hit.line == line:
            out["hits"].append({"line": hit.line, "text": hit.text, "confidence": hit.confidence,
                                "reason": hit.reason, "state": state})
    out["routingNote"] = getattr(scanner, "routing_note", "") or ""
    if line is not None and 1 <= line <= len(lines):
        source = lines[line - 1]
        out["source"] = source.strip()
        hit_texts = {_loose(h["text"]) for h in out["hits"]}
        for m in _QUOTED.finditer(source):
            text = m.group(2)
            if text and _loose(text) not in hit_texts:
                out["literals"].append({"text": text, "verdict": _literal_verdict(text, source)})
    return out


def op_explain_scan(cfg: ProjectConfig, req: ExplainScanRequest) -> OpResult:
    if not req.target.strip():
        return OpResult.fail("explain-scan", "give a file, or file:line", exit_code=2, data={})
    rel, line = _split_target(req.target)
    try:
        data = explain_line(cfg, rel, line, req.adapter)
    except ValueError as exc:   # unknown adapter
        return OpResult.fail("explain-scan", str(exc), exit_code=2, data={})
    lines = [f"{data['file']}:{data['line']}" if data["line"] else data["file"]]
    lines += [f"  {s['step']}: {s['verdict']}" for s in data["steps"]]
    if data.get("source"):
        lines.append(f"  source: {data['source']}")
    for hit in data["hits"]:
        why = hit["reason"] or ("prose literal outside any known UI sink" if hit["confidence"] == "low" else "")
        lines.append(f"  hit L{hit['line']} [{hit['confidence']}] {hit['text']!r}: {hit['state']}" + (f" - {why}" if why else ""))
    for lit in data["literals"]:
        lines.append(f"  not reported {lit['text']!r}: {lit['verdict']}")
    if not data["hits"] and not data["literals"] and len(data["steps"]) <= 1:
        lines.append("  no quoted text on this line" if data.get("source") is not None else "  nothing reported")
    finding = None
    if req.text and not any(h["text"] == req.text for h in data["hits"]):
        finding = {"line": line, "text": req.text, "confidence": req.confidence or "medium", "reason": "",
                   "state": "reported"}
    data["prompt"] = agent_prompt(cfg, {**data, "hits": [*data["hits"], finding] if finding else data["hits"]})
    reported = sum(1 for h in data["hits"] if h["state"] == "reported")
    summary = f"{reported} reported hit(s)" if data["steps"] and data["steps"][-1]["step"] == "language" else (
        data["steps"][-1]["verdict"] if data["steps"] else "")
    return OpResult(True, 0, "explain-scan", summary, lines=lines, data=data)
