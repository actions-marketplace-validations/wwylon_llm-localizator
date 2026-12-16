"""stdio MCP server for agents. Optional extra: ``pip install llm_localizator[mcp]``.

Works with the ``mcp`` SDK 2.x (``MCPServer``) and 1.x (``FastMCP``). Every tool carries a
purpose-first description, a description on each parameter and the four annotation hints
(``tests/test_mcp_server_tools.py`` checks them).
"""

from __future__ import annotations

import json
from typing import Annotated, Any

from pydantic import Field

# One wording per shared parameter, reused by every tool.
Project = Annotated[str, Field(description=(
    "Registered project name or path to a folder with .llm-localize.toml "
    "(see `llm-localizator projects`)."
))]
Locales = Annotated[str, Field(description=(
    "Comma-separated target locales, e.g. 'de,fr'. Empty = every target locale in the config."
))]
Namespaces = Annotated[str, Field(description=(
    "Comma-separated catalogue namespaces (text places), e.g. 'common,checkout'. Empty = all."
))]
Keys = Annotated[str, Field(description=(
    "Comma-separated message keys, e.g. 'nav.home,nav.cart'. Empty = no key filter."
))]

def _annotations(*, read_only: bool, destructive: bool = False, idempotent: bool = True,
                 open_world: bool = False) -> Any:
    from mcp.types import ToolAnnotations

    return ToolAnnotations.model_validate({
        "readOnlyHint": read_only,
        "destructiveHint": destructive,
        "idempotentHint": idempotent,
        "openWorldHint": open_world,
    })


READ_ONLY = {"read_only": True}


def build_server():
    """Create the server with all tools and resources registered. Raises ImportError without ``mcp``."""
    try:
        from mcp.server.mcpserver import MCPServer as Server
    except ImportError:
        from mcp.server.fastmcp import FastMCP as Server

    from ..projects import resolve
    from ..projects.config import ConfigError
    from ..ops.agent_mcp import dispatch_mcp_tool

    mcp = Server("llm-localizator")

    def tool(**hints):
        return mcp.tool(annotations=_annotations(**hints))

    def _run(name: str, project: str, **arguments) -> str:
        try:
            cfg = resolve(project)
        except ConfigError as exc:
            return json.dumps({"ok": False, "error": str(exc)})
        payload = dispatch_mcp_tool(cfg, name, arguments)
        return json.dumps(payload, ensure_ascii=False)

    @tool(**READ_ONLY)
    def estimate_localization_cost(
        project: Project, locales: Locales = "", namespaces: Namespaces = "", keys: Keys = "",
    ) -> str:
        """Quote the maximum USD cost of localizing the strings that are due, before any spending.

        Use this before request_localization or localize_due to see the price and whether the
        budget allows it. Read-only: never calls a model and never spends. A local model costs 0.
        Returns JSON with data.max_usd, data.local, data.allowed and data.keys (string count).
        """
        return _run("estimate_localization_cost", project,
                    locales=locales, namespaces=namespaces, keys=keys)

    @tool(read_only=False, idempotent=False, open_world=True)
    def request_localization(
        project: Project,
        keys: Annotated[str, Field(description=(
            "Required. Comma-separated message keys to localize, e.g. 'nav.home,nav.cart'."
        ))],
        locales: Locales = "",
    ) -> str:
        """Queue a translation job for an explicit list of keys.

        Use this when [budget] mode is "on_request"; use localize_due instead in "dynamic" mode,
        and estimate_localization_cost first to see the price. The job runs in the background
        task queue and writes translations into the catalogue files; this call returns at once.
        It may call a cloud model if the project is configured for one (refused when over budget).
        Returns JSON with the cost quote and the queue result, or ok=false with the reason.
        """
        return _run("request_localization", project, keys=keys, locales=locales)

    @tool(read_only=False, idempotent=False, open_world=True)
    def localize_due(project: Project, locales: Locales = "") -> str:
        """Queue a translation job for every string that is due (missing or stale).

        Use this when [budget] mode is "dynamic"; use request_localization instead for chosen
        keys in "on_request" mode. The job runs in the background task queue and writes
        translations into the catalogue files; this call returns at once. It may call a cloud
        model if configured (refused when over budget). Returns JSON with the cost quote and the
        queue result, or ok=false with the reason.
        """
        return _run("localize_due", project, locales=locales)

    @tool(**READ_ONLY)
    def localization_status(
        project: Project,
        missing: Annotated[bool, Field(description=(
            "True = also list every missing key per locale. Default false (counts only)."
        ))] = False,
    ) -> str:
        """Show translation coverage per locale: done, missing, stale and flagged strings.

        Use this first to see where a project stands; use agent_backlog instead for a worklist of
        keys to translate yourself, and validate_catalogue for quality problems. Read-only, no model.
        Returns JSON: ok, summary, lines and data with the counts per locale.
        """
        return _run("localization_status", project, missing=missing)

    @tool(**READ_ONLY)
    def validate_catalogue(
        project: Project,
        locales: Locales = "",
        namespaces: Namespaces = "",
        severity: Annotated[str, Field(description=(
            "'error' or 'warning' to keep one severity. Empty = both."
        ))] = "",
        checks: Annotated[str, Field(description=(
            "Comma-separated check ids, e.g. 'V02,V47'. Empty = all checks."
        ))] = "",
        limit: Annotated[int, Field(description="Findings per page, 1-500. Default 100.")] = 100,
        cursor: Annotated[str, Field(description=(
            "nextCursor from the previous reply to get the next page. Empty = first page."
        ))] = "",
    ) -> str:
        """Check translations for errors: broken placeholders, ICU plurals, markup, length, glossary.

        Use this to find quality problems; use localization_status instead for coverage counts.
        Read-only: findings are returned, not written as flags. Findings come in pages.
        Returns JSON with findings (each with a repair hint when one applies) and nextCursor
        when more pages exist.
        """
        return _run("validate_catalogue", project, locales=locales, namespaces=namespaces,
                    severity=severity, checks=checks, limit=limit, cursor=cursor)

    @tool(**READ_ONLY)
    def await_human_approval(
        project: Project,
        locales: Locales = "",
        keys: Keys = "",
        timeout_seconds: Annotated[float, Field(description=(
            "How long to wait in this call, in seconds, at most 120. Default 30."
        ))] = 30,
    ) -> str:
        """Wait until a person has approved the agent's strings in the review UI.

        Use this after writing strings in a project whose places need review (see list_places).
        Read-only; blocks for up to timeout_seconds, then returns. Call again while pending.
        Returns JSON with status approved, pending or not_gated.
        """
        return _run("await_human_approval", project,
                    locales=locales, keys=keys, timeout_seconds=timeout_seconds)

    @tool(**READ_ONLY)
    def source_impact(project: Project) -> str:
        """List keys whose source text changed since they were translated (stored src_sha differs).

        Use this after editing source strings to see which translations are now stale; use
        localization_status instead for overall counts. Read-only, no model.
        Returns JSON: ok, summary, lines and data with the affected keys.
        """
        return _run("source_impact", project)

    @tool(read_only=False, idempotent=True)
    def agent_backlog(
        project: Project,
        locales: Locales = "",
        namespaces: Namespaces = "",
        split: Annotated[str, Field(description=(
            "'locale' or 'namespace' to write part files split that way. Empty = return one list, write nothing."
        ))] = "",
        out_dir: Annotated[str, Field(description=(
            "Folder for part files, relative to the project root and inside it. Used only with split."
        ))] = "",
        budget_tokens: Annotated[int, Field(description=(
            "Approximate size limit per part file in tokens. 0 = default 15000."
        ))] = 0,
    ) -> str:
        """Build a worklist of missing, stale and empty keys for an agent to translate itself.

        Use this when you (the agent) will write translations; use request_localization or
        localize_due instead to let the engine translate. Without split it writes nothing; with
        split it writes (and replaces) size-bounded part files under out_dir in the project.
        Returns JSON: ok, summary, lines and data with the backlog items or the part file index.
        """
        return _run("agent_backlog", project, locales=locales, namespaces=namespaces,
                    split=split, out_dir=out_dir, budget_tokens=budget_tokens)

    @tool(**READ_ONLY)
    def list_places(project: Project) -> str:
        """List text places (catalogue namespaces) and their policy: auto, request, review or never.

        Use this before translating to know which places need human review (then
        await_human_approval) and which must never be machine-translated. Read-only.
        Returns JSON: ok, summary, lines and data with each place and its policy.
        """
        return _run("list_places", project)

    @tool(**READ_ONLY)
    def check_keys(
        project: Project,
        strict: Annotated[bool, Field(description=(
            "True = treat unused keys and stale en-XX as failures (ok=false). Default false."
        ))] = False,
    ) -> str:
        """Compare keys used in the source code with the source catalogue.

        Use this to find keys the code calls but the catalogue lacks, and unused keys; use
        hardcoded_status instead for text not yet moved into keys. Read-only, no model.
        Returns JSON: ok, summary, lines and data with missing, unused and stale en-XX keys.
        """
        return _run("check_keys", project, strict=strict)

    @tool(**READ_ONLY)
    def hardcoded_status(project: Project) -> str:
        """Report the hardcoded-text scan: cache freshness, en-XX pseudo readiness and next steps.

        Use this to see whether user-visible text is still written directly in the code; use
        check_keys instead for keys that already exist. Read-only (reads the scan cache only).
        Returns JSON with data (cache state, counts and the suggested next commands).
        """
        return _run("hardcoded_status", project)

    @tool(**READ_ONLY)
    def list_approaches(project: Project) -> str:
        """List the ways this project can be localized (local, cloud, agent, human, hybrid) with a recommendation.

        Call it before the first translation, or when the user asks how translation will be done.
        Show every option with the recommendation and its reason, then let the user choose (agent guide
        rule 2); never pick for them. The recommendation comes from quick local checks: a configured cloud
        provider wins, then a running Ollama, otherwise "agent". It pings the local Ollama URL once and calls
        no model. Recording the choice is a separate step the user approves: `llm-localizator approach --set <id>`.
        Returns JSON with every option, the recommended id and its reason, the probes and the current choice.
        """
        return _run("list_approaches", project)

    from ..help import guide_text

    @mcp.resource("llm-localizator://help/agent")
    def help_agent() -> str:
        """Rules and recipes for AI agents working with llm-localizator. Read first."""
        return guide_text("agent")

    @mcp.resource("llm-localizator://help/human")
    def help_human() -> str:
        """The operator's guide: decisions, workflow, reading results."""
        return guide_text("human")

    return mcp


def main() -> int:
    try:
        server = build_server()
    except ImportError:
        print(
            "error: MCP extra is not installed. "
            "Install with: pip install 'llm_localizator[mcp]'",
        )
        return 1
    server.run()
    return 0
