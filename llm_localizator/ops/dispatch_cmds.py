"""Per-command dispatch handlers and the ops registry (B3 split).

Imported by ``dispatch.py``; keep request-building here so ``dispatch_op``
stays permission / logging / confirm only.
"""

from __future__ import annotations

from collections.abc import Callable

from ..projects import ProjectConfig
from .acknowledge import op_acknowledge_flush
from .documents import op_documents
from .export_import import op_export, op_import
from .improve import op_improve
from .ingest_visual import op_ingest_visual
from .hard_keys import op_hard_keys
from .explain_scan import ExplainScanRequest, op_explain_scan
from .adopt import op_adopt
from .reconcile import op_reconcile
from .agent_backlog import op_agent_backlog
from .agent_hardcoded import op_agent_hardcoded
from .patch import op_patch
from .apply import op_apply
from .discover import op_discover
from .places import op_places
from .verify_run import op_verify_run
from .migrate import op_migrate
from .bakeoff import DEFAULT_LIMIT as DEFAULT_BAKEOFF_LIMIT, op_bakeoff
from .rescore import op_rescore
from .review import op_review
from .scan import op_scan
from .status import op_status
from .sync import op_sync
from .tm import op_concordance, op_tm_export, op_tm_import
from .glossary import op_glossary_export, op_glossary_import
from .source_ops import op_glossary_propose, op_impact, op_pseudo
from .translate import op_translate
from .terminology import op_term_report
from .release import op_release_diff, op_release_freeze
from .estimate_cost import op_estimate_cost
from .analytics import op_analytics
from .metrics import op_metrics
from .open_pr import op_open_pr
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
    AdoptRequest,
    AgentBacklogRequest,
    AgentHardcodedRequest,
    ApplyRequest,
    BakeoffRequest,
    PatchRequest,
    AnalyticsRequest,
    MetricsRequest,
    DocumentsRequest,
    ExportRequest,
    HardKeysRequest,
    ImportRequest,
    ImproveRequest,
    IngestVisualRequest,
    MigrateRequest,
    OpResult,
    RescoreRequest,
    ReviewRequest,
    ScanRequest,
    StatusRequest,
    VerifyRequest,
    ApplyNearRequest,
    DraftRequest,
    OpenPrRequest,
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
    SyncRequest,
    TmExportRequest,
    TmImportRequest,
    GlossaryExportRequest,
    GlossaryImportRequest,
    PseudoRequest,
    ConcordanceRequest,
    TranslateRequest,
    EstimateCostRequest,
    ValidateRequest,
    parse_csv_list,
    resolve_namespaces,
)
from .validate import op_validate
from .dispatch_util import (
    Reporter,
    _float_or,
    _git_scope_from_body,
    _int_or,
    _key_list,
    _ns_pair,
    _num_or,
    _op_catalog,
    _path_list,
    _truthy,
)

from .command_descriptor import streamable_ops
from .dispatch_cmds_tools import (  # noqa: F401 - moved, kept importable here
    _cmd_concordance,
    _cmd_tm_export,
    _cmd_tm_import,
    _cmd_glossary_export,
    _cmd_glossary_import,
    _cmd_glossary_propose,
    _cmd_impact,
    _cmd_pseudo,
    _cmd_hardcoded_hunt,
    _cmd_term_report,
    _cmd_release_freeze,
    _cmd_release_diff,
    _cmd_analytics,
    _cmd_suggest,
    _cmd_compare,
    _cmd_draft,
    _cmd_screenshot_link,
    _cmd_source_diff,
    _cmd_task,
    _cmd_discuss,
    _cmd_flag_source,
    _cmd_source_review_queue,
    _cmd_apply_near,
    _cmd_find_replace,
    _cmd_bulk_clear,
    _cmd_rename_placeholder,
    _cmd_scan_decide,
    _cmd_org,
)

STREAMABLE = streamable_ops()


# ---------------------------------------------------------------------------
# Per-command handler functions
# ---------------------------------------------------------------------------

def _cmd_acknowledge_flush(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_acknowledge_flush(cfg).to_dict()


def _cmd_validate(cfg: ProjectConfig, body: dict, report: Reporter | None, *, catalog=None) -> dict:
    from pathlib import Path

    namespace, namespaces = _ns_pair(body)
    semantic = bool(body.get("semantic"))
    check_length = bool(body.get("check_length"))
    detail = body.get("detail")
    if detail is None:
        detail = "full"
    findings_limit = body.get("findings_limit")
    if findings_limit is not None:
        try:
            findings_limit = int(findings_limit)
        except (TypeError, ValueError):
            findings_limit = None
    diff_scope = _path_list(body.get("diff_scope")) or None
    if _truthy(body.get("changed_only")) or body.get("since") not in (None, ""):
        try:
            scoped = _git_scope_from_body(cfg, body)
        except ValueError as exc:
            return {
                "ok": False, "exit_code": 2, "command": "validate",
                "summary": str(exc), "lines": [], "data": {},
            }
        merged = list(diff_scope or [])
        if scoped:
            merged.extend(str((cfg.root / rel).resolve()) for rel in scoped)
        diff_scope = merged or None
    elif diff_scope:
        diff_scope = [str(Path(p) if Path(p).is_absolute() else (cfg.root / p).resolve())
                      for p in diff_scope]
    req = ValidateRequest(
        locales=body.get("locales"),
        namespace=namespace,
        namespaces=namespaces,
        strict=bool(body.get("strict")),
        check_expansion=bool(body.get("check_expansion")) or check_length,
        check_length=check_length,
        check_script=bool(body.get("check_script")) or semantic,
        check_digraphs=bool(body.get("check_digraphs")) or semantic,
        check_layout=bool(body.get("check_layout")),
        check_numbers=bool(body.get("check_numbers")),
        diff_only=bool(body.get("diff_only")),
        semantic=semantic,
        write_flags=bool(body.get("write_flags")),
        flag_checks=body.get("flag_checks", "V13"),
        diff_scope=diff_scope,
        unused=bool(body.get("unused")),
        detail=str(detail),
        findings_limit=findings_limit,
    )
    return op_validate(cfg, req, catalog=catalog if catalog is not None else _op_catalog.get()).to_dict()


def _cmd_ingest_visual(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_ingest_visual(cfg, IngestVisualRequest(
        path=body.get("path"),
        dry_run=bool(body.get("dry_run")),
    )).to_dict()


def _cmd_status(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_status(
        cfg,
        StatusRequest(
            missing=bool(body.get("missing")),
            collection=body.get("collection") or None,
            by_screen=bool(body.get("by_screen")),
        ),
        catalog=_op_catalog.get(),
    ).to_dict()


def _cmd_open_pr(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_open_pr(cfg, OpenPrRequest(
        # The form sends argparse dests (``pr_branch``, ``yes``); API callers may still send branch/confirm.
        action=body.get("action") or "plan", branch=body.get("pr_branch") or body.get("branch") or "",
        confirm=bool(body.get("confirm") or body.get("yes")),
    )).to_dict()


def _cmd_metrics(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_metrics(
        cfg,
        MetricsRequest(
            since=body.get("since"),
            locale=body.get("locale"),
            locales=body.get("locales"),
            by=body.get("by") or None,
            fmt=body.get("format", body.get("fmt", "text")),
            why_low=bool(body.get("why_low")),
            threshold=_num_or(body, "threshold", None),
            models=bool(body.get("models")),
        ),
        catalog=_op_catalog.get(),
    ).to_dict()


def _cmd_sync(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    req = SyncRequest(
        locales=body.get("locales"),
        dry_run=bool(body.get("dry_run")),
        no_translate=bool(body.get("no_translate")),
        submit_translate=bool(body.get("submit_translate")),
        strict_branch=bool(body.get("strict_branch")),
        diff=bool(body.get("diff")),
        exit_nonzero=bool(body.get("exit_nonzero")),
    )
    return op_sync(cfg, req).to_dict()


def _cmd_translate(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .translate_request import translate_request_from

    # The web never names a manifest file (that is a CLI path on the operator's disk).
    req = translate_request_from(
        {k: v for k, v in body.items() if k != "manifest"}, batch_size=cfg.translate_batch_size or 10,
    )
    # Explicit inline (web "Run locally") needs confirm. Queued runs and the
    # no-tq default (CLI parity: run in this process) do not.
    from ..projects.taskqueue import tq_available

    gate = _spend_gate(
        "translate",
        {
            "dry_run": req.dry_run,
            "confirm": body.get("confirm"),
            "submit": req.submit,
            "inline": req.inline,
        },
        tq=tq_available(),
    )
    if gate:
        return gate
    return op_translate(cfg, req, report=report).to_dict()


def _cmd_estimate_cost(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    namespaces = resolve_namespaces(body.get("namespace"), body.get("namespaces"))
    return op_estimate_cost(cfg, EstimateCostRequest(
        locales=body.get("locales"),
        namespace=body.get("namespace"),
        namespaces=namespaces,
        keys=_key_list(body.get("keys")),
        batch_size=_int_or(body, "batch_size", cfg.translate_batch_size or 10) or 10,
        collection=body.get("collection") or None,
        purpose=str(body.get("purpose") or "translate"),
    )).to_dict()


def _cmd_improve(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    namespace, namespaces = _ns_pair(body)
    req = ImproveRequest(
        locales=body.get("locales"),
        namespace=namespace,
        namespaces=namespaces,
        model=body.get("model"),
        limit=body.get("limit"),
        dry_run=bool(body.get("dry_run")),
        submit=bool(body.get("submit")),
        include_rejected=bool(body.get("include_rejected")),
        keys=_key_list(body.get("keys")),
        tags=_key_list(body.get("tags")),
        inline=bool(body.get("inline")),
        instruction=str(body.get("instruction") or ""),
    )
    from ..projects.taskqueue import tq_available

    gate = _spend_gate(
        "improve",
        {
            "dry_run": req.dry_run,
            "confirm": body.get("confirm"),
            "submit": req.submit,
            "inline": req.inline,
        },
        tq=tq_available(),
    )
    if gate:
        return gate
    return op_improve(cfg, req, report=report).to_dict()


def _spend_gate(
    command: str,
    body: dict,
    *,
    queueable: bool = True,
    tq: bool | None = None,
) -> dict | None:
    """Explicit inline LLM runs need ``confirm`` (M0, audit ops #14).

    Dry runs and queued runs do not (the worker is the gate). Without ``tq``,
    the default operator path runs locally — same as the CLI — so confirm is
    not required unless the caller set ``inline=true`` (web "Run locally").
    The web Ops drawer still sends ``confirm`` for every inline run.
    """
    if body.get("dry_run") or body.get("confirm"):
        return None
    if queueable:
        from .queue_policy import should_enqueue
        from ..projects.taskqueue import tq_available

        available = tq_available() if tq is None else tq
        if should_enqueue(
            submit=bool(body.get("submit")),
            inline=bool(body.get("inline")),
            tq=available,
        ):
            return None
        if not body.get("inline"):
            return None
    return {"ok": False, "exit_code": 64, "error": f"set confirm=true to run {command}",
            "summary": f"set confirm=true to run {command}"}

def _cmd_review(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    gate = _spend_gate("review", body)
    if gate:
        return gate
    namespace, namespaces = _ns_pair(body)
    req = ReviewRequest(
        locales=body.get("locales"),
        namespace=namespace,
        namespaces=namespaces,
        model=body.get("model"),
        batch_size=_int_or(body, "batch_size", 5),
        dry_run=bool(body.get("dry_run")),
        submit=bool(body.get("submit")),
        keys=_key_list(body.get("keys")),
        inline=bool(body.get("inline")),
    )
    return op_review(cfg, req, report=report).to_dict()


def _cmd_hard_keys(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    namespace, namespaces = _ns_pair(body)
    return op_hard_keys(cfg, HardKeysRequest(
        locales=body.get("locales"),
        namespace=namespace,
        namespaces=namespaces,
        threshold=_num_or(body, "threshold", 0.7),
        min_locales=_int_or(body, "min_locales", 4),
        dry_run=bool(body.get("dry_run")),
    ), report=report).to_dict()


def _cmd_engine(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .engines import op_engine

    vram = body.get("vram")
    return op_engine(
        cfg, str(body.get("action") or "list"), (str(body.get("engine_id") or "") or None),
        accept_unbenchmarked=bool(body.get("accept_unbenchmarked")),
        vram=_float_or(vram, None) if vram not in (None, "") else None,
        gpu_busy=bool(body.get("gpu_busy")),
        url=(str(body.get("url") or "") or None), write=bool(body.get("write")),
        accept_unverified=bool(body.get("accept_unverified")),
    ).to_dict()


def _cmd_approach(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .approaches import op_approach

    set_to = str(body.get("set_to") or body.get("set") or "").strip() or None
    return op_approach(cfg, set_to=set_to).to_dict()


def _cmd_queue_engine(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .queue import op_queue_engine

    return op_queue_engine(cfg, str(body.get("engine_id") or ""), dry_run=bool(body.get("dry_run"))).to_dict()


def _cmd_explain_scan(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    target = str(body.get("target") or "").strip()
    if not target and body.get("file"):
        line = str(body.get("line") or "").strip()
        target = f"{body['file']}:{line}" if line else str(body["file"])
    return op_explain_scan(cfg, ExplainScanRequest(
        target=target, adapter=body.get("adapter") or None,
        text=str(body.get("text") or ""), confidence=str(body.get("confidence") or ""),
    )).to_dict()


def _first_locale(cfg: ProjectConfig, loc, locs) -> str:
    """``locale``, else the first of ``locales``, else the first active target."""
    if not loc and locs:
        loc = locs[0] if isinstance(locs, list) else str(locs).split(",")[0]
    return str(loc or (cfg.active_targets() or cfg.targets or [""])[0]).strip()


def _cmd_review_risk(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .review_risk import op_review_risk

    return op_review_risk(
        cfg, locale=_first_locale(cfg, body.get("locale"), body.get("locales")), limit=int(body.get("limit") or 50), fmt="text",
    ).to_dict()


def _cmd_glossary_learn(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .glossary_learn import op_glossary_learn

    # Writing the glossary needs an explicit write=true; the default only proposes.
    return op_glossary_learn(
        cfg, locale=_first_locale(cfg, body.get("locale"), body.get("locales")), write=body.get("write") is True,
    ).to_dict()


def _csv_list(value) -> list[str] | None:
    """A body field given as "a,b" or ["a", "b"]; None when empty."""
    if isinstance(value, str):
        return [x.strip() for x in value.split(",") if x.strip()] or None
    return list(value) if value else None


def _cmd_normalize(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .normalize_existing import op_normalize

    namespace, namespaces = _ns_pair(body)
    # Writes only with an explicit write=true; the default is a report.
    return op_normalize(
        cfg, locales=_csv_list(body.get("locales")),
        namespaces=namespaces or ([namespace] if namespace else None),
        write=body.get("write") is True, steps=_csv_list(body.get("steps")),
    ).to_dict()


def _cmd_report(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .report import op_report

    # The web never writes a server-side file: the page shows or downloads data.text.
    return op_report(
        cfg, fmt=str(body.get("format") or "md"), locales=_csv_list(body.get("locales")),
        review_limit=int(body.get("review_limit") or 5),
    ).to_dict()


def _cmd_cycle(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .cycle import op_cycle

    locales = _csv_list(body.get("locales"))
    # Never follow from HTTP: following blocks the request for up to an hour.
    return op_cycle(
        cfg, locales=locales or None,
        translate=body.get("translate") is True, repair=body.get("repair") is True,
        review_limit=int(body.get("review_limit") or 15), follow=False,
    ).to_dict()


def _cmd_adopt(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    namespace, namespaces = _ns_pair(body)
    return op_adopt(cfg, AdoptRequest(
        locales=body.get("locales"),
        namespace=namespace,
        namespaces=namespaces,
        dry_run=bool(body.get("dry_run")),
        limit=body.get("limit"),
        model=body.get("model") or "cursor-agent",
        provider=body.get("provider") or "agent",
        verified_by=body.get("verified_by") or body.get("verifiedBy") or "cursor-agent",
    )).to_dict()


def _cmd_capture_screens(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .capture_screens import op_capture_screens
    from .types import CaptureScreensRequest

    def items(name: str) -> list[str] | None:
        raw = body.get(name)
        if isinstance(raw, str):
            raw = [p.strip() for p in raw.split(",") if p.strip()]
        return [str(x) for x in raw] if raw else None

    try:
        k, quality, step = int(body.get("k") or 2), int(body.get("quality") or 0), int(body.get("step") or 0)
    except (TypeError, ValueError):
        k, quality, step = 2, 0, 0
    return op_capture_screens(cfg, CaptureScreensRequest(
        action=str(body.get("action") or "status"), mode=str(body.get("mode") or "all"),
        pages=items("pages"), locales=items("locales"), keys=items("keys"), k=k, quality=quality,
        serve=bool(body.get("serve")), wait=bool(body.get("wait")), dry_run=bool(body.get("dry_run")),
        queue=bool(body.get("queue")), page=str(body.get("page") or ""), step=step,
        title=str(body.get("title") or ""), description=str(body.get("description") or ""),
        request=str(body.get("request") or ""), by=str(body.get("by") or "web"),
    )).to_dict()


def _cmd_reconcile(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_reconcile(cfg, AdoptRequest(
        locales=body.get("locales"),
        dry_run=bool(body.get("dry_run")),
    )).to_dict()


def _cmd_agent_backlog(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    namespace, namespaces = _ns_pair(body)
    reasons = body.get("reasons")
    if isinstance(reasons, str):
        reasons = [r.strip() for r in reasons.split(",") if r.strip()]
    return op_agent_backlog(cfg, AgentBacklogRequest(
        locales=body.get("locales"),
        namespace=namespace,
        namespaces=namespaces,
        reasons=reasons,
        limit=body.get("limit"),
        fmt=body.get("format", body.get("fmt", "prompt")),
        include_existing=bool(
            body.get("include_existing") or body.get("includeExisting")
        ),
        split=body.get("split") or None,
        out_dir=body.get("out_dir") or None,
        budget_tokens=_int_or(body, "budget_tokens", 15000) or 15000,
    )).to_dict()


def _cmd_agent_hardcoded(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    if body.get("llm"):
        gate = _spend_gate("agent-hardcoded --llm", body, queueable=False)
        if gate:
            return gate
    limit = body.get("limit")
    if limit in ("", None):
        limit_n = None
    else:
        try:
            limit_n = int(limit)
        except (TypeError, ValueError):
            limit_n = None
    if body.get("status"):
        from .agent_hardcoded import scan_cache_status

        data = scan_cache_status(cfg)
        return {"ok": True, "exit_code": 0, "command": "agent-hardcoded", "data": data,
                "summary": "scan cache and QA marker readiness", "lines": []}
    try:
        paths = _git_scope_from_body(cfg, body)
    except ValueError as exc:
        return {
            "ok": False, "exit_code": 2, "command": "agent-hardcoded",
            "summary": str(exc), "lines": [], "data": {},
        }
    return op_agent_hardcoded(cfg, AgentHardcodedRequest(
        adapter=body.get("adapter") or None,
        limit=limit_n,
        fmt=body.get("format", body.get("fmt", "prompt")),
        llm=bool(body.get("llm")),
        dry_run=bool(body.get("dry_run")),
        submit=bool(body.get("submit")),
        catalogue_audit=body.get("catalogue_audit", True) is not False,
        refresh=bool(body.get("refresh")),
        show_ignored=bool(body.get("show_ignored")),
        show_low=bool(body.get("show_low")),
        split=body.get("split") or None,
        budget_tokens=_int_or(body, "budget_tokens", 15000) or 15000,
        max_hits=_int_or(body, "max_hits", 150) or 150,
        out_dir=body.get("out_dir") or None,
        paths=paths,
    )).to_dict()


def _cmd_patch(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    limit = body.get("limit")
    try:
        limit_n = int(limit) if limit not in (None, "") else None
    except (TypeError, ValueError):
        limit_n = None
    return op_patch(cfg, PatchRequest(
        adapter=body.get("adapter") or None,
        limit=limit_n,
        out_dir=body.get("out_dir") or body.get("outDir") or None,
        fmt=body.get("format", body.get("fmt", "json")),
    )).to_dict()


def _cmd_apply(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    limit = body.get("limit")
    try:
        limit_n = int(limit) if limit not in (None, "") else None
    except (TypeError, ValueError):
        limit_n = None
    return op_apply(cfg, ApplyRequest(
        adapter=body.get("adapter") or None,
        limit=limit_n,
        dry_run=bool(body.get("dry_run")),
        confirm=bool(body.get("confirm")),
        enqueue_translate=body.get("enqueue_translate", True) is not False,
    )).to_dict()


def _cmd_discover(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_discover(cfg).to_dict()


def _cmd_verify(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    path = str(body.get("path") or "").strip()
    if not path:
        return OpResult(
            ok=False, exit_code=64, command="verify",
            summary="path is required", lines=["verify needs an explicit project path"],
        ).to_dict()
    return op_verify_run(VerifyRequest(
        path=path,
        profile=body.get("profile") or "quick",
        locales=body.get("locales") or None,
        out=body.get("out") or None,
        resume=body.get("resume") or None,
        only=body.get("only"),
        skip=body.get("skip"),
    )).to_dict()


def _cmd_projects(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from ..projects import ConfigError
    from ..projects.registry import list_projects, prune_projects, rename_project, unregister_project

    action = str(body.get("action") or "list")
    names = [str(n) for n in (body.get("names") or [])]
    try:
        if action == "remove" and len(names) == 1:
            unregister_project(names[0])
            summary = f"unregistered {names[0]} (project files untouched)"
        elif action == "rename" and len(names) == 2:
            rename_project(*names)
            summary = f"renamed {names[0]} -> {names[1]}"
        elif action == "prune":
            gone = prune_projects()
            summary = f"pruned {len(gone)} missing project(s)"
        elif action == "list":
            rows = list_projects()
            return OpResult(ok=True, exit_code=0, command="projects",
                            summary=f"{len(rows)} project(s)", data={"projects": rows}).to_dict()
        else:
            raise ConfigError("usage: projects list | remove NAME | rename OLD NEW | prune")
    except ConfigError as exc:
        return OpResult(ok=False, exit_code=1, command="projects", summary=str(exc)).to_dict()
    return OpResult(ok=True, exit_code=0, command="projects", summary=summary).to_dict()


def _cmd_places(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_places(
        cfg,
        str(body.get("action") or "list"),
        str(body.get("place") or ""),
        str(body.get("policy") or ""),
        catalog=_op_catalog.get(),
    ).to_dict()


def _cmd_export(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    namespace, namespaces = _ns_pair(body)
    return op_export(cfg, ExportRequest(
        locales=body.get("locales"),
        collection=body.get("collection") or None,
        namespace=namespace,
        namespaces=namespaces,
        fmt=body.get("format", body.get("fmt", "csv")),
        only=body.get("only") or "all",
        layout=body.get("layout") or "single",
        screenshots=bool(body.get("screenshots")),
        file_count=1 if body.get("file_count") is None else body.get("file_count"),
        approved_only=bool(body.get("approved_only")),
        xliff_version=str(body.get("xliff_version") or "1.2"),
        bom=bool(body.get("bom")),
    )).to_dict()


def _cmd_import(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    text = body.get("csv") or body.get("xliff") or body.get("data") or body.get("text") or ""
    files = body.get("files")
    return op_import(cfg, ImportRequest(
        text=text,
        files=files if isinstance(files, list) else None,
        locales=body.get("locales"),
        fmt=body.get("format", body.get("fmt", "csv")),
        dry_run=bool(body.get("dry_run")),
        model=str(body.get("model") or body.get("localized_by") or "import"),
    )).to_dict()


def _cmd_bakeoff(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    gate = _spend_gate("bakeoff", body)
    if gate:
        return gate
    return op_bakeoff(cfg, BakeoffRequest(
        locales=_key_list(body.get("locales")),
        models=_key_list(body.get("models")),
        limit=_int_or(body, "limit", DEFAULT_BAKEOFF_LIMIT) or DEFAULT_BAKEOFF_LIMIT,
        corpus=body.get("corpus") or None,
        slice=body.get("slice") or None,
        out=body.get("out") or None,
        family=body.get("family") or None,
        matrix=bool(body.get("matrix")),
        force_cells=bool(body.get("force_cells")),
        dry_run=bool(body.get("dry_run")),
        submit=bool(body.get("submit")),
        inline=bool(body.get("inline")),
        propose_config=bool(body.get("propose_config")),
    ), report=report).to_dict()


def _cmd_rescore(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    gate = _spend_gate("rescore", body)
    if gate:
        return gate
    namespace, namespaces = _ns_pair(body)
    return op_rescore(cfg, RescoreRequest(
        locales=body.get("locales"),
        namespace=namespace,
        namespaces=namespaces,
        model=body.get("model"),
        dry_run=bool(body.get("dry_run")),
        submit=bool(body.get("submit")),
        stale_only=bool(body.get("stale_only")),
        below_score=body.get("below_score"),
        keys=_key_list(body.get("keys")),
        inline=bool(body.get("inline")),
    ), report=report).to_dict()


def _cmd_scan(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    try:
        paths = _git_scope_from_body(cfg, body)
    except ValueError as exc:
        return {
            "ok": False, "exit_code": 2, "command": "scan",
            "summary": str(exc), "lines": [], "data": {},
        }
    return op_scan(cfg, ScanRequest(
        adapter=body.get("adapter"),
        out_dir=body.get("out_dir"),
        no_write=bool(body.get("no_write")),
        strict=bool(body.get("strict")),
        lint_directives=bool(body.get("lint_directives")),
        surface=body.get("surface") or None,
        paths=paths,
    )).to_dict()


def _cmd_migrate_state(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    return op_migrate(cfg, MigrateRequest(
        locales=body.get("locales"),
        dry_run=bool(body.get("dry_run")),
        stamp_provider=bool(body.get("stamp_provider") or body.get("stampProvider")),
    )).to_dict()


def _cmd_documents(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    gate = _spend_gate("documents", body)
    if gate:
        return gate
    return op_documents(cfg, DocumentsRequest(
        locales=body.get("locales"),
        doc=body.get("doc"),
        doc_dir=body.get("doc_dir"),
        model=body.get("model"),
        dry_run=bool(body.get("dry_run")),
        submit=bool(body.get("submit")),
        inline=bool(body.get("inline")),
    ), report=report).to_dict()


def _cmd_explain_skip(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .explain_skip import ExplainSkipRequest, op_explain_skip

    return op_explain_skip(cfg, ExplainSkipRequest(
        namespace=body.get("namespace") or None,
        key=body.get("key") or None,
        locale=body.get("locale") or None,
        limit=_int_or(body, "limit", 50) or 50,
    )).to_dict()


def _cmd_compile(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .compile import CompileRequest, op_compile

    locales = body.get("locales")
    if isinstance(locales, str):
        locales = [p.strip() for p in locales.split(",") if p.strip()]
    wordpress = str(body.get("wordpress") or "auto")
    return op_compile(cfg, CompileRequest(
        locales=[str(x) for x in locales] if locales else None,
        wordpress=wordpress if wordpress in ("auto", "yes", "no") else "auto",
        include_source=bool(body.get("include_source")),
    )).to_dict()


def _cmd_push_strings(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .push_strings import PushStringsRequest, op_push_strings

    strings = body.get("strings")
    if not isinstance(strings, dict):
        strings = {}
    return op_push_strings(cfg, PushStringsRequest(
        namespace=str(body.get("namespace") or ""),
        strings={str(k): str(v) if v is not None else "" for k, v in strings.items()},
        dry_run=bool(body.get("dry_run")),
    )).to_dict()


def _cmd_workflow(cfg: ProjectConfig, body: dict, report: Reporter | None) -> dict:
    from .workflow import WorkflowRequest, op_workflow_run

    return op_workflow_run(cfg, WorkflowRequest(
        name=str(body.get("name") or body.get("workflow") or "default"),
        locales=body.get("locales"),
        namespace=body.get("namespace"),
        namespaces=body.get("namespaces"),
        dry_run=bool(body.get("dry_run")),
        route_only=bool(body.get("route_only") or body.get("routeOnly")),
        submit=bool(body.get("submit")),
        inline=bool(body.get("inline")),
        resume=str(body["resume"]) if body.get("resume") else None,
    )).to_dict()


# Registry maps normalized command name (underscores) → handler function.
# Keys use underscores; dispatch_op normalises hyphens before lookup.
_REGISTRY: dict[str, Callable[[ProjectConfig, dict, Reporter | None], dict]] = {
    "acknowledge_flush": _cmd_acknowledge_flush,
    "validate": _cmd_validate,
    "ingest_visual": _cmd_ingest_visual,
    "status": _cmd_status,
    "concordance": _cmd_concordance,
    "tm_export": _cmd_tm_export,
    "tm_import": _cmd_tm_import,
    "glossary_export": _cmd_glossary_export,
    "glossary_import": _cmd_glossary_import,
    "glossary_propose": _cmd_glossary_propose,
    "impact": _cmd_impact,
    "pseudo": _cmd_pseudo,
    "hardcoded_hunt": _cmd_hardcoded_hunt,
    "term_report": _cmd_term_report,
    "release_freeze": _cmd_release_freeze,
    "release_diff": _cmd_release_diff,
    "analytics": _cmd_analytics,
    "metrics": _cmd_metrics,
    "org": _cmd_org,
    "suggest": _cmd_suggest,
    "compare": _cmd_compare,
    "draft": _cmd_draft,
    "source_diff": _cmd_source_diff,
    "open_pr": _cmd_open_pr,
    "screenshot_link": _cmd_screenshot_link,
    "task": _cmd_task,
    "discuss": _cmd_discuss,
    "flag_source": _cmd_flag_source,
    "source_review_queue": _cmd_source_review_queue,
    "bulk_clear": _cmd_bulk_clear,
    "apply_near": _cmd_apply_near,
    "find_replace": _cmd_find_replace,
    "rename_placeholder": _cmd_rename_placeholder,
    "scan_decide": _cmd_scan_decide,
    "sync": _cmd_sync,
    "translate": _cmd_translate,
    "estimate_cost": _cmd_estimate_cost,
    "improve": _cmd_improve,
    "review": _cmd_review,
    "hard_keys": _cmd_hard_keys,
    "explain_scan": _cmd_explain_scan,
    "engine": _cmd_engine,
    "queue_engine": _cmd_queue_engine,
    "approach": _cmd_approach,
    "adopt": _cmd_adopt,
    "reconcile": _cmd_reconcile,
    "capture_screens": _cmd_capture_screens,
    "review_risk": _cmd_review_risk,
    "glossary_learn": _cmd_glossary_learn,
    "cycle": _cmd_cycle,
    "normalize": _cmd_normalize,
    "report": _cmd_report,
    "agent_backlog": _cmd_agent_backlog,
    "agent_hardcoded": _cmd_agent_hardcoded,
    "patch": _cmd_patch,
    "apply": _cmd_apply,
    "discover": _cmd_discover,
    "verify": _cmd_verify,
    "projects": _cmd_projects,
    "places": _cmd_places,
    "export": _cmd_export,
    "import": _cmd_import,
    "rescore": _cmd_rescore,
    "bakeoff": _cmd_bakeoff,
    "scan": _cmd_scan,
    "migrate_state": _cmd_migrate_state,
    "documents": _cmd_documents,
    "push_strings": _cmd_push_strings,
    "compile": _cmd_compile,
    "workflow": _cmd_workflow,
    "explain_skip": _cmd_explain_skip,
}
