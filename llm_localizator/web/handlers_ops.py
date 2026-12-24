"""Op runs from the web: streamed ops, /api/ops posts, after-op refresh, review-ticket posts (split from server.py, code health phase 4)."""

from __future__ import annotations

import json
import threading
from ..ops.permissions import ROLE_TRANSLATOR
from ..ops import dispatch_op, is_streamable
from .server_logic import (
    _SAFE_COMPONENT,
    _session_author,
    build_state,
    refresh_sidecars_from_disk,
    _OPS_REFRESH_SIDECARS,
    _OPS_BUST_CATALOG,
)


def default_op_targets(cmd: str, cfg) -> list[str]:
    """Locales an op runs on when the request names none.

    An LLM op (translate, improve, review, …) uses the default sweep, which leaves frozen locales out, as the CLI
    does; read-only ops (validate, status) still cover every target. A frozen locale named explicitly still runs.
    """
    from ..ops.command_descriptor import by_name

    if cmd == "reconcile":
        return cfg.active_targets()
    if cmd in ("capture-screens", "capture_screens"):
        return []  # the capture's own default: English first (layout baseline), then active targets
    desc = by_name().get(cmd.replace("_", "-"))
    return cfg.active_targets() if desc is not None and desc.llm else list(cfg.targets)


class OpsRoutesMixin:
    def _stream_op(
        self, cfg, cmd: str, body: dict, *, actor_role: str | None = None,
        catalog=None, status_rows=None, st=None, actor_name: str | None = None,
    ) -> None:
        """SSE progress for long-running ops (rescore, review, translate, …)."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        try:
            self.wfile.flush()
        except OSError:
            return

        emit_lock = threading.Lock()
        stop_heartbeat = threading.Event()

        def emit(event: dict) -> bool:
            """Write one SSE event. Return False if the client is gone."""
            payload = f"data: {json.dumps(event, ensure_ascii=False)}\n\n".encode("utf-8")
            with emit_lock:
                try:
                    self.wfile.write(payload)
                    self.wfile.flush()
                    return True
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                    return False

        def report(line: str) -> None:
            if not emit({"type": "log", "line": line}):
                raise BrokenPipeError("ops stream client disconnected")

        def _heartbeat() -> None:
            # Comment frames keep proxies from idle-dropping long translates.
            while not stop_heartbeat.wait(15.0):
                with emit_lock:
                    try:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                    except OSError:
                        stop_heartbeat.set()
                        return

        beat = threading.Thread(target=_heartbeat, name=f"sse-hb-{cmd}", daemon=True)
        beat.start()
        try:
            if not emit({"type": "log", "line": f"starting {cmd}…"}):
                return
            result = dispatch_op(
                cfg, cmd, body, report=report, actor_role=actor_role, actor_name=actor_name,
                catalog=catalog, status_rows=status_rows,
            )
            if st is not None:
                # Same cache refresh as a plain request: a streamed translate or improve changes the catalogue too.
                self._after_op(st, cmd, body, result)
            emit({"type": "result", **result})
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        except Exception as exc:  # noqa: BLE001
            emit({
                "type": "result",
                "ok": False,
                "exit_code": 1,
                "command": cmd,
                "summary": f"{type(exc).__name__}: {exc}",
                "lines": [],
                "data": {},
                "error": str(exc),
            })
        finally:
            stop_heartbeat.set()

    def _post_ticket_comment(self, match, body, st, actor):
        from .review import comment_on_ticket

        result = comment_on_ticket(
            st.cfg,
            locale=str(body.get("locale") or ""),
            ticket_id=match.group(1),
            author=_session_author(actor, body.get("author")),
            body=str(body.get("body") or ""),
            resolve=bool(body.get("resolve")),
            scores=st.scores_store(),
        )
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_ticket_status(self, match, body, st, actor):
        from .review import set_ticket_status

        locale = str(body.get("locale") or "")
        if not _SAFE_COMPONENT.fullmatch(locale):
            return self._send({"ok": False, "error": "invalid locale"}, 400)
        path = st.cfg.review_root() / f"{locale}.jsonl"
        before = path.read_bytes() if path.exists() else b""
        result = set_ticket_status(
            st.cfg,
            locale=locale,
            ticket_id=match.group(1),
            status=str(body.get("status") or ""),
            assignee=body.get("assignee"),
            actor=_session_author(actor, body.get("author")) or None,
            scores=st.scores_store(),
        )
        if not result.get("ok"):
            after = path.read_bytes() if path.exists() else b""
            if after != before:
                return self._send({"ok": False, "error": "file changed on reject"}, 500)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_ops(self, url, body, st, actor):
        cmd = url.path.split("/api/ops/", 1)[1].strip("/")
        if not cmd or "/" in cmd:
            return self._send({"ok": False, "error": "invalid operation"}, 400)
        from .auth import require_op

        denied = require_op(actor, cmd, cfg=st.cfg)
        if denied is not None:
            return self._send(denied, 403)
        if (cmd == "task" and str(body.get("action") or "list") != "list"
                and actor.role == ROLE_TRANSLATOR and not actor.is_admin):
            # A task grants write access (contribute_in_tasks_only), so a Translator cannot make their own.
            return self._send({"ok": False, "error": "a Translator may only list tasks"}, 403)
        from .auth import locale_allowed, resolve_locales

        from ..ops.request_reader import FieldError, read_body

        try:
            body = read_body(cmd, body)
        except FieldError as exc:
            return self._send({"ok": False, "error": str(exc)}, 400)
        raw_locales = body.get("locales")
        if raw_locales is None and body.get("locale"):
            raw_locales = [body["locale"]]
        defaults = default_op_targets(cmd, st.cfg)
        limited = any(not locale_allowed(actor, loc) for loc in st.cfg.targets)
        if limited and not defaults:
            defaults = list(st.cfg.targets)
        resolved, loc_err = resolve_locales(actor, list(raw_locales) if raw_locales else None, defaults)
        if loc_err:
            return self._send({"ok": False, "error": loc_err}, 403)
        if limited and not resolved:
            # An empty list means "every language" to the op (code health B9).
            return self._send({"ok": False, "error": "none of this user's languages is available for this operation"}, 403)
        body["locales"] = resolved or None
        prefix = str(body.pop("nsPrefix", None) or "").strip()
        if prefix and not body.get("namespace"):
            # The editor's section filter ("admin" covers admin and admin/...). Clear, purge and replace ignored it
            # and covered the whole project (code health D5).
            inside = [ns for ns in st.namespaces() if ns == prefix or ns.startswith(prefix + "/")]
            if not inside:
                return self._send({"ok": False, "error": f"no section starts with {prefix}"}, 400)
            body["namespaces"] = inside
        if cmd in ("scan-decide", "scan_decide"):
            who = getattr(actor.user, "username", None) or actor.kind
            body["by"] = who
        cmd_key = cmd.replace("-", "_")
        if cmd_key == "init":
            # ADR-167: from the web, init only re-runs on the open project's folder; adding
            # another folder goes through POST /api/projects/add (preview, then confirm).
            body["directory"] = str(st.cfg.root)
        if cmd_key == "validate":
            body.setdefault("detail", "summary")
            body.setdefault("findings_limit", 200)
        from .server_logic import cached_metrics, cached_places, cached_status_rows

        status_rows = None
        if cmd_key in ("guide", "status", "validate", "metrics"):
            try:
                status_rows = cached_status_rows(st)
            except Exception:  # noqa: BLE001
                status_rows = None
        # Default list paths: reuse AppState caches (Settings Places, Ops metrics).
        if cmd_key == "places" and str(body.get("action") or "list") == "list":
            return self._send(cached_places(st))
        if (
            cmd_key == "metrics"
            and not body.get("by")
            and not body.get("since")
            and not body.get("locale")
            and not body.get("locales")
            and not body.get("why_low")
            and not body.get("models")
        ):
            return self._send(cached_metrics(st))
        if bool(body.get("stream")) and is_streamable(cmd):
            return self._stream_op(
                st.cfg, cmd, body, actor_role=actor.role, catalog=st.catalog,
                status_rows=status_rows, st=st, actor_name=getattr(actor.user, "username", None),
            )
        result = dispatch_op(
            st.cfg, cmd, body, actor_role=actor.role,
            actor_name=getattr(actor.user, "username", None),
            catalog=st.catalog,
            status_rows=status_rows,
        )
        status = self._after_op(st, cmd, body, result)
        return self._send(result, status)

    def _after_op(self, st, cmd: str, body: dict, result: dict) -> int:
        """Refresh cached state after an op (both plain and streamed requests); return the HTTP status."""
        status = 200 if result.get("ok", True) and "error" not in result else 400
        if result.get("exit_code", 0) not in (0, 2):
            status = 400
        wrote = int((result.get("data") or {}).get("accepted") or 0)
        refresh_cmd = cmd.replace("-", "_") in {
            c.replace("-", "_") for c in _OPS_REFRESH_SIDECARS
        }
        # Sync is asked for after outside edits, so even its preview drops cached numbers.
        if cmd == "reconcile" and body.get("dry_run"):
            refresh_sidecars_from_disk(st, bust_catalog=True)
        # Sidecar-writing ops use their own StateStore; refresh AppState.
        # Import refreshes even when ok is false, as long as rows were written.
        if (
            not body.get("dry_run")
            and refresh_cmd
            and (
                (status == 200 and result.get("ok", True))
                or (cmd.replace("-", "_") == "import" and wrote > 0)
            )
        ):
            refresh_sidecars_from_disk(
                st,
                bust_catalog=cmd.replace("-", "_") in _OPS_BUST_CATALOG,
            )
        name = cmd.replace("-", "_")
        if result.get("ok") and not body.get("dry_run"):
            if name == "glossary_import":
                from ..projects.context import load_glossary
                st.glossary = load_glossary(st.cfg.glossary_path)
            if name == "pseudo":
                st.catalog.invalidate()
            if name == "places" and str(body.get("action") or "") in ("set", "unset"):
                with st.cache_lock:
                    st._places_cache = None
            if (name == "approach" and (body.get("set_to") or body.get("set"))) or (
                name == "engine" and str(body.get("action") or "") == "apply"
            ):
                # These ops rewrite .llm-localize.toml (W6): reload so the guide and pages see the new config.
                self._reload_config(st)
        return status

    def _reload_config(self, st) -> None:
        from ..projects.config import load_config
        from .server_logic import store_state

        path = getattr(st.cfg, "config_path", None)
        if not path:
            return
        for key, value in list(self.states.items()):
            if value is st:
                try:
                    store_state(self.states, key, build_state(load_config(path)), self.default_project)
                except Exception:  # noqa: BLE001 -- the write succeeded; a bad reload must not fail the op
                    pass
                return

    # -------------------------------------------------------------------
    # POST handlers — one per route in _POST_ROUTES
    # Signature: (self, url, body, st, actor, project)
    # -------------------------------------------------------------------
