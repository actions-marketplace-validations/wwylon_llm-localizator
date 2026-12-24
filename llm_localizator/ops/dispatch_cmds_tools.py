"""Web/API handlers for catalogue tools: TM, glossary, release, review helpers, bulk edits (split from dispatch_cmds, code health phase 4)."""

from __future__ import annotations

from ..projects import ProjectConfig
from .tm import op_concordance, op_tm_export, op_tm_import
from .glossary import op_glossary_export, op_glossary_import
from .source_ops import op_glossary_propose, op_impact, op_pseudo
from .terminology import op_term_report
from .release import op_release_diff, op_release_freeze
from .analytics import op_analytics
from .org import op_org
from .screenshot_link import op_screenshot_link
from .source_diff import op_source_diff
from .apply_near import op_apply_near
from .draft import op_draft
from .find_replace import op_find_replace
from .task import op_task
from .discuss import op_discuss
from .bulk_clear import op_bulk_clear
from .placeholder_rename import op_rename_placeholder
from .scan_decide import op_scan_decide
from .source_review import op_flag_source, op_source_review_queue
from .suggest import op_suggest
from .types import (
    request_from_mapping,
    AnalyticsRequest,
    ApplyNearRequest,
    DraftRequest,
    ScreenshotLinkRequest,
    FindReplaceRequest,
    TaskRequest,
    DiscussRequest,
    BulkClearRequest,
    PlaceholderRenameRequest,
    ScanDecideRequest,
    FlagSourceRequest,
    SourceReviewQueueRequest,
    SuggestRequest,
    TmExportRequest,
    TmImportRequest,
    GlossaryExportRequest,
    GlossaryImportRequest,
    PseudoRequest,
    ConcordanceRequest,
    parse_csv_list,
)
from .dispatch_util import (
    Reporter,
    _float_or,
    _int_or,
    _key_list,
)


def _cmd_concordance(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    source = body.get("source", True)
    target = body.get("target", True)
    if body.get("no_source"):
        source = False
    if body.get("no_target"):
        target = False
    return op_concordance(cfg, ConcordanceRequest(
        locale=str(body.get("locale") or ""),
        query=str(body.get("query") or ""),
        source=bool(source),
        target=bool(target),
        limit=_int_or(body, "limit", 20) or 20,
        namespace=body.get("namespace") or None,
        key=body.get("key") or None,
        mode=str(body.get("mode") or "substring"),
        min_similarity=_float_or(body.get("min_similarity"), 0.55),
    )).to_dict()


def _cmd_tm_export(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_tm_export(cfg, TmExportRequest(
        locale=str(body.get("locale") or ""),
        path=body.get("path") or body.get("out") or None,
    )).to_dict()


def _cmd_tm_import(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_tm_import(cfg, TmImportRequest(
        locale=str(body.get("locale") or ""),
        path=body.get("path") or body.get("file") or None,
        tmx=body.get("tmx") or None,
        conflict=str(body.get("conflict") or "skip"),
        dry_run=bool(body.get("dry_run")),
    )).to_dict()


def _cmd_glossary_export(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_glossary_export(cfg, GlossaryExportRequest(
        format=str(body.get("format") or "csv"),
        file=body.get("file") or body.get("out") or None,
    )).to_dict()


def _cmd_glossary_import(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_glossary_import(cfg, GlossaryImportRequest(
        format=str(body.get("format") or ""),
        file=body.get("file") or None,
        text=body.get("text") or body.get("csv") or body.get("tbx") or None,
        conflict=str(body.get("conflict") or "skip"),
        dry_run=bool(body.get("dry_run")),
    )).to_dict()


def _cmd_glossary_propose(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_glossary_propose(
        cfg,
        locale=body.get("locale"),
        min_occurrences=_int_or(body, "min_occurrences", 5) or 5,
        out=body.get("out"),
    ).to_dict()


def _cmd_impact(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_impact(cfg).to_dict()


def _cmd_pseudo(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_pseudo(cfg, PseudoRequest(
        locale=str(body.get("locale") or "en-XA"),
        length_factor=_float_or(body.get("length_factor"), 1.4),
        style=str(body.get("style") or ""),
        key_ids=bool(body.get("key_ids")),
    )).to_dict()


def _cmd_hardcoded_hunt(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .hardcoded_hunt import op_hardcoded_hunt

    return op_hardcoded_hunt(
        cfg,
        skip_crawl=bool(body.get("skip_crawl")),
        skip_static=bool(body.get("skip_static")),
        no_serve=body.get("no_serve", True) is not False,
    ).to_dict()


def _cmd_term_report(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_term_report(cfg, locales=_key_list(body.get("locales")) or None).to_dict()


def _cmd_release_freeze(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    try:
        return op_release_freeze(
            cfg,
            name=str(body.get("name") or ""),
            namespaces=parse_csv_list(body.get("namespaces") or body.get("namespace")),
            keys=parse_csv_list(body.get("keys")),
        ).to_dict()
    except ValueError as exc:
        return {"ok": False, "error": str(exc), "exit_code": 1, "command": "release-freeze"}


def _cmd_release_diff(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    try:
        return op_release_diff(cfg, name=str(body.get("name") or "")).to_dict()
    except ValueError as exc:
        return {"ok": False, "error": str(exc), "exit_code": 1, "command": "release-diff"}


def _cmd_analytics(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    runs = body.get("compare")  # a list, or "id, id" from a form
    return op_analytics(cfg, AnalyticsRequest(
        since=body.get("since"),
        run_command=body.get("run_command"),
        locale=body.get("locale"),
        locales=body.get("locales"),
        model=body.get("model"),
        last=body.get("last"),
        fmt=body.get("format", body.get("fmt", "text")),
        compare=runs.replace(",", " ").split() if isinstance(runs, str) else runs,
        runs_only=bool(body.get("runs_only")),
    ), report=report).to_dict()


def _cmd_batches(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .batches import op_batches

    return op_batches(cfg).to_dict()


def _cmd_suggest(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    locale = body.get("locale") or ""
    return op_suggest(cfg, SuggestRequest(
        locale=locale, namespace=body.get("namespace") or "", key=body.get("key") or "",
        explain=bool(body.get("explain")),
        alternatives=bool(body.get("alternatives")),
        ambiguity=bool(body.get("ambiguity")),
    )).to_dict()


def _cmd_compare(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .compare import CompareRequest, op_compare

    return op_compare(cfg, CompareRequest(
        locale=body.get("locale") or "", models=body.get("models") or [], namespace=body.get("namespace") or "",
        keys=body.get("keys") or [], limit=_int_or(body, "limit", 8) or 8,
        dry_run=bool(body.get("dry_run")),
    )).to_dict()


def _cmd_draft(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_draft(cfg, DraftRequest(
        action=body.get("action") or "list",
        locale=body.get("locale") or "",
        namespace=body.get("namespace") or "", key=body.get("key") or "",
        keys=body.get("keys") or None, by=body.get("by") or body.get("actor") or "",
        mode=body.get("mode") or "", confirm=bool(body.get("confirm")),
    )).to_dict()


def _cmd_screenshot_link(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_screenshot_link(cfg, ScreenshotLinkRequest(
        action=body.get("action") or "list", file=body.get("file") or "",
        namespace=body.get("namespace") or "", key=body.get("key") or "",
        region=body.get("region"), note=body.get("note") or "",
        link=body.get("link") or "", by=body.get("by") or "",
    )).to_dict()


def _cmd_source_diff(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    locale = body.get("locale") or ""
    return op_source_diff(cfg, locale, body.get("namespace") or "", body.get("key") or "").to_dict()


def _cmd_task(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_task(cfg, TaskRequest(
        action=body.get("action") or "list", id=body.get("id") or "", name=body.get("name") or "",
        namespace=body.get("namespace") or None, keys=body.get("keys") or None, assign=body.get("assign") or None,
        due=body.get("due") or "", unverified=bool(body.get("unverified")),
        assignee=body.get("assignee") or "", by=body.get("by") or body.get("actor") or "",
    )).to_dict()


def _cmd_discuss(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_discuss(cfg, DiscussRequest(
        action=body.get("action") or "list", namespace=body.get("namespace") or "",
        key=body.get("key") or "", text=body.get("text") or "",
        mention=body.get("mention") or "", open_only=bool(body.get("open_only")),
        by=body.get("by") or body.get("actor") or "",
    )).to_dict()


def _cmd_flag_source(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_flag_source(cfg, FlagSourceRequest(
        namespace=body.get("namespace") or "", key=body.get("key") or "",
        note=body.get("note") or "",
    )).to_dict()


def _cmd_source_review_queue(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_source_review_queue(cfg, SourceReviewQueueRequest()).to_dict()


def _seen_texts(body: dict) -> dict[str, str] | None:
    """``expected`` of a preview that is now confirmed: ``namespace.key`` -> the text the person saw."""
    seen = body.get("expected")
    return {str(k): v for k, v in seen.items() if isinstance(v, str)} if isinstance(seen, dict) else None


def _cmd_apply_near(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_apply_near(cfg, ApplyNearRequest(
        locale=body.get("locale") or "",
        namespace=body.get("namespace") or "", key=body.get("key") or "",
        min_similarity=_float_or(body.get("min_similarity"), 0.85),
        keys=body.get("keys") or None, expected=_seen_texts(body),
        dry_run=bool(body.get("dry_run")), confirm=bool(body.get("confirm")),
    )).to_dict()


def _cmd_find_replace(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_find_replace(cfg, FindReplaceRequest(
        locale=body.get("locale") or "",
        find=body.get("find") or "", replace=body.get("replace") or "",
        namespace=body.get("namespace") or None, namespaces=body.get("namespaces") or None,
        case_sensitive=bool(body.get("case_sensitive")),
        keys=body.get("keys") or None, expected=_seen_texts(body),
        dry_run=bool(body.get("dry_run")), confirm=bool(body.get("confirm")),
    )).to_dict()


def _cmd_bulk_clear(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_bulk_clear(cfg, BulkClearRequest(
        locale=body.get("locale"), locales=body.get("locales") or None,
        namespace=body.get("namespace"), namespaces=body.get("namespaces") or None,
        stale_to_source=bool(body.get("stale_to_source")),
        purge_machine_older_than=body.get("purge_machine_older_than"),
        invalid=bool(body.get("invalid")), latin_leftover=bool(body.get("latin_leftover")),
        dry_run=bool(body.get("dry_run")), confirm=bool(body.get("confirm")),
    )).to_dict()


def _cmd_rename_placeholder(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_rename_placeholder(cfg, PlaceholderRenameRequest(
        old=str(body.get("old") or ""), new=str(body.get("new") or ""),
        namespace=body.get("namespace"), keys=_key_list(body.get("keys")),
        dry_run=bool(body.get("dry_run")), confirm=bool(body.get("confirm")),
    )).to_dict()


def _cmd_scan_decide(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_scan_decide(cfg, request_from_mapping(ScanDecideRequest, body)).to_dict()


def _cmd_org(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_org(cfg).to_dict()
