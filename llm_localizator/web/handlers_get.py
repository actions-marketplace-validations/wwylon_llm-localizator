"""GET route handlers for the local review server (one per _GET_ROUTES entry)."""
from __future__ import annotations

from pathlib import Path

from .. import __version__
from ..catalog import canonical_formats
from ..catalog.export_formats import render_export
from ..doctor import package_info, ui_digest
from ..projects.collections import list_collection_files
from ..projects.paths import is_under_root
from .api_messages import err_payload
from .assets import WEB_FEATURES, ui_source
from .handlers_get_config import ConfigRoutesMixin
from .handlers_get_reports import ReportRoutesMixin
from .handlers_get_tm import TmRoutesMixin
from .projects_pack import project_rows
from .request_guard import _same_origin
from .server_logic import (
    _OVERLAY_DIR,
    _commands_manifest,
    _origin_allowed,
    _parse_finding_keys,
    findings,
    history_for_key,
    message_row,
    messages,
    overview,
    overview_lite,
    overview_stats,
)


class GetRoutesMixin(ReportRoutesMixin, TmRoutesMixin, ConfigRoutesMixin):
    def _get_projects(self, url, q, one):
        from .auth import project_allowed

        actor = self._actor()
        return self._send({
            "projects": project_rows(
                n for n in self._project_names() if project_allowed(actor, n, self.default_project)),
            "default": self.default_project,
        })

    def _get_ui_locales(self, url, q, one):
        locales_dir = Path(__file__).parent / "locales"
        available = sorted(
            f.stem for f in locales_dir.glob("*.json") if f.stem != "en"
        )
        return self._send({"locales": ["en"] + available})

    def _get_dashboard(self, url, q, one):
        """One-shot dashboard aggregate (Wave 3) — lite + stats + review badge."""
        from .review import review_counts

        st = self._state(one("project", self.default_project))
        if self._locale_guard([]):
            return
        allowed = self._allowed_locales(st.cfg.targets)
        lite = self._filter_locale_payload(overview_lite(st), st.cfg.targets)
        stats = self._filter_locale_payload(overview_stats(st), st.cfg.targets)
        counts = review_counts(st.cfg, allowed)
        return self._send({
            "ok": True,
            "lite": lite,
            "stats": stats,
            "review": counts,
        })

    def _get_overview(self, url, q, one):
        st = self._state(one("project", self.default_project))
        if self._locale_guard([]):
            return
        return self._send(self._filter_locale_payload(overview(st), st.cfg.targets))

    def _get_overview_lite(self, url, q, one):
        st = self._state(one("project", self.default_project))
        if self._locale_guard([]):
            return
        return self._send(self._filter_locale_payload(overview_lite(st), st.cfg.targets))

    def _get_overview_stats(self, url, q, one):
        st = self._state(one("project", self.default_project))
        if self._locale_guard([]):
            return
        return self._send(self._filter_locale_payload(overview_stats(st), st.cfg.targets))

    def _get_collections(self, url, q, one):
        from .server_logic import cached_visible_collections

        st = self._state(one("project", self.default_project))
        return self._send({
            "collections": [
                {"name": c.name, "kind": c.kind, "format": c.format}
                for c in cached_visible_collections(st)
            ],
        })

    def _get_collection_files(self, url, q, one):
        from .timing import span

        st = self._state(one("project", self.default_project))
        name = one("collection", "messages")
        try:
            with span("collection_files"):
                files = list_collection_files(
                    st.cfg, name, [one("locale", st.cfg.source_locale)],
                )
        except ValueError as exc:
            return self._send({"error": str(exc)}, 400)
        return self._send({"collection": name, "files": files})

    def _get_collection_file(self, url, q, one):
        from .document_editor import pack_collection_file

        st = self._state(one("project", self.default_project))
        name = one("collection", "")
        locale = one("locale", st.cfg.source_locale)
        rel = one("path", "")
        # Everyone approved may read the source; other languages follow the user's locales.
        if locale != st.cfg.source_locale and self._locale_guard([locale]):
            return None
        try:
            payload = pack_collection_file(st.cfg, name, locale, rel)
        except ValueError as exc:
            return self._send({"error": str(exc)}, 400)
        return self._send(payload)

    def _get_models(self, url, q, one):
        from .settings import fetch_ollama_tags

        st = self._state(one("project", self.default_project))
        try:
            default_model = st.cfg.model_for("default")
        except Exception:  # noqa: BLE001
            default_model = getattr(st.cfg, "model", "llama3.2") or "llama3.2"
        base = (st.cfg.provider.url or "http://127.0.0.1:11434").rstrip("/")
        # Shared soft cache with provider-status (same Ollama /api/tags).
        models, err = fetch_ollama_tags(base)
        payload = {"models": models}
        if err is not None:
            payload["error"] = "Ollama not running"
        return self._send({**payload, "default": default_model})

    def _get_locales(self, url, q, one):
        from ..core.locales import all_profiles

        return self._send({"locales": [
            {"code": p.code, "name": p.name, "script": p.script, "direction": p.direction}
            for p in all_profiles() if p.selectable
        ]})

    def _get_setup_state(self, url, q, one):
        cfg = self._state(one("project", self.default_project)).cfg
        try:
            model = cfg.model_for((cfg.targets or [""])[0])
        except ValueError:
            model = ""
        from ..catalog.provenance import PROVIDER_CLOUD
        from ..ops.approaches import APPROACHES

        return self._send({
            "sourceLocale": cfg.source_locale,
            "targets": list(cfg.targets),
            "model": model,
            "domain": cfg.domain,
            "catalogFormat": cfg.catalog_format,
            "catalogPath": cfg.catalog_path,
            "catalogFormats": canonical_formats(),
            "providerKind": cfg.provider.kind,
            "cloud": cfg.provider.kind in PROVIDER_CLOUD,
            "approach": getattr(cfg, "translate_approach", None) or "",
            "approaches": [
                {"id": a.id, "title": a.title, "words": a.words, "when": a.when}
                for a in APPROACHES
            ],
        })

    def _get_messages(self, url, q, one):
        project = one("project", self.default_project)
        st = self._state(project)
        from .auth import resolve_locales

        actor = self._actor(st.cfg)
        if actor.kind == "anonymous":
            return self._send(err_payload("api_err_authentication_required"), 401)
        raw = one("locales", "")
        requested = [l.strip() for l in raw.split(",") if l.strip()] if raw else []
        locales, err = resolve_locales(actor, requested, list(st.cfg.targets))
        if err:
            return self._send({"ok": False, "error": err}, 403)
        offset_raw = one("offset", "0")
        limit_raw = one("limit", "")
        try:
            offset = max(0, int(offset_raw or 0))
        except ValueError:
            offset = 0
        limit: int | None
        if limit_raw == "" or limit_raw is None:
            limit = 100
        else:
            try:
                limit = int(limit_raw)
            except ValueError:
                limit = 100
        include = one("include", "")
        include_findings = "findings" in {
            p.strip() for p in include.split(",") if p.strip()
        }
        sort_col = one("sort", "")
        sort_direction = one("dir", "asc")
        if sort_direction not in ("asc", "desc"):
            sort_direction = "asc"
        row_detail = one("detail", "minimal") or "minimal"
        search_mode = one("mode", "exact") or "exact"
        if search_mode not in ("exact", "contains", "fuzzy", "regexp"):
            search_mode = "exact"
        if search_mode == "contains":
            search_mode = "exact"  # substring match is the default exact path
        return self._send(messages(
            st, locales, one("namespace"),
            one("q"), one("only", "all"),
            offset=offset, limit=limit,
            include_findings=include_findings,
            sort=sort_col,
            sort_dir=sort_direction,
            detail=row_detail,
            ns_prefix=one("nsPrefix", "") or one("ns_prefix", ""),
            mode=search_mode,
        ))

    def _get_messages_row(self, url, q, one):
        project = one("project", self.default_project)
        st = self._state(project)
        from .auth import resolve_locales

        actor = self._actor(st.cfg)
        if actor.kind == "anonymous":
            return self._send(err_payload("api_err_authentication_required"), 401)
        raw = one("locales", "")
        requested = [l.strip() for l in raw.split(",") if l.strip()] if raw else []
        locales, err = resolve_locales(actor, requested, list(st.cfg.targets))
        if err:
            return self._send({"ok": False, "error": err}, 403)
        return self._send(message_row(
            st, locales, one("namespace"), one("key"),
        ))

    def _get_findings(self, url, q, one):
        project = one("project", self.default_project)
        st = self._state(project)
        if self._locale_guard([one("locale")]):
            return
        keys_raw = one("keys", "")
        parsed_keys = _parse_finding_keys(keys_raw)
        full_scan = one("full", "") in ("1", "true", "yes")
        return self._send(findings(
            st, one("locale"), one("namespace", "__all__"),
            keys=parsed_keys,
            full=full_scan,
        ))

    def _get_export(self, url, q, one):
        st = self._state(one("project", self.default_project))
        from .auth import resolve_locales

        actor = self._actor(st.cfg)
        if actor.kind == "anonymous":
            return self._send(err_payload("api_err_authentication_required"), 401)
        raw = one("locales", "")
        requested = (
            [l.strip() for l in raw.split(",") if l.strip()]
            if raw else list(st.cfg.targets)
        )
        locs, err = resolve_locales(actor, requested, list(st.cfg.targets))
        if err:
            return self._send({"ok": False, "error": err}, 403)
        if not locs:
            return self._send(err_payload("api_err_no_locales_allowed"), 403)
        ns_multi = [n.strip() for n in one("namespaces", "").split(",") if n.strip()]
        ns = one("namespace", "").strip() or None
        namespaces = ns_multi or ([ns] if ns else None)
        fmt = one("format", "csv").lower()
        flag = lambda name: one(name, "") in ("1", "true", "yes")  # noqa: E731
        try:
            # Same options as `llm-localizator export` (CLI/web parity).
            body, ctype, filename, _report = render_export(
                st.cfg, st.catalog, locales=locs, namespaces=namespaces,
                fmt=fmt, layout=one("layout", "single") or "single",
                only=one("only", "all") or "all", screenshots=flag("screenshots"),
                file_count=one("files", "1") or "1",
                xliff_version=one("xliff_version", "1.2") or "1.2",
                bom=flag("bom"), approved_only=flag("approved_only"),
            )
        except ValueError as exc:
            return self._send({"error": str(exc)}, 400)
        return self._send(body, content_type=ctype, filename=filename)

    def _get_screens(self, url, q, one):
        """Captured screenshots of one key: English and the chosen locale (ADR-170)."""
        from ..catalog.screens import ScreenStore, stale_reasons

        st = self._state(one("project", self.default_project))
        ns, key, locale = one("namespace", ""), one("key", ""), one("locale", "")
        if one("view") == "tiles":
            if self._locale_guard([locale] if locale else []):
                return None
            return self._send(self._screen_tiles(st, locale or st.cfg.source_locale))
        if not key:
            return self._send(err_payload("api_err_not_found"), 404)
        source = st.cfg.source_locale
        wanted = [source] + ([locale] if locale and locale != source else [])
        if self._locale_guard(wanted[1:]):
            return None
        rows = ScreenStore(st.cfg.data_root()).for_key(ns, key, wanted)
        if rows:
            values = {}
            for loc in wanted:
                value = st.catalog.load(loc, ns).get(key)
                values[loc] = value if isinstance(value, str) else None
            for row in rows:
                row["stale"] = stale_reasons(row, source_text=values[source],
                                             target_text=values.get(row["locale"]))
        return self._send({"ok": True, "source": source, "screens": rows})

    def _screen_tiles(self, st, locale: str) -> dict:
        """Gallery: each captured screenshot of *locale* with the texts on it (ADR-170)."""
        from ..catalog.screens import ScreenStore, stale_reasons

        if locale != st.cfg.source_locale and locale not in st.cfg.targets:
            return err_payload("api_err_unknown_locale_x", name=locale) | {"tiles": []}
        source = st.cfg.source_locale
        tiles = ScreenStore(st.cfg.data_root()).tiles(locale)
        loaded: dict[tuple[str, str], dict] = {}

        def text(loc: str, ns: str, key: str) -> str | None:
            if (loc, ns) not in loaded:
                try:
                    loaded[(loc, ns)] = st.catalog.load(loc, ns)
                except Exception:  # noqa: BLE001 - a namespace gone since capture
                    loaded[(loc, ns)] = {}
            value = loaded[(loc, ns)].get(key)
            return value if isinstance(value, str) else None

        for tile in tiles:
            for item in tile["texts"]:
                src = text(source, item["namespace"], item["key"])
                tgt = text(locale, item["namespace"], item["key"]) if locale != source else src
                item["source"], item["target"] = src, tgt
                item["stale"] = stale_reasons(item, source_text=src, target_text=tgt)
                item.pop("src_sha", None)
                item.pop("tgt_sha", None)
        return {"ok": True, "source": source, "locale": locale, "tiles": tiles}

    def _get_screenshot(self, url, q, one):
        st = self._state(one("project", self.default_project))
        captured = one("capture")
        if captured:  # a tile from the per-string capture, under the engine data home (ADR-170)
            from ..catalog.screens import ScreenStore

            path = ScreenStore(st.cfg.data_root()).image_path(captured)
            if path is None:
                return self._send(err_payload("api_err_not_found"), 404)
            return self._send(path.read_bytes(), content_type="image/webp",
                              extra_headers={"X-Content-Type-Options": "nosniff"})
        rel = one("file") or one("screen")
        if not st.cfg.context_dir or not rel:
            return self._send(err_payload("api_err_not_found"), 404)
        path = (st.cfg.context_dir / rel).resolve()
        if not is_under_root(path, st.cfg.context_dir):
            return self._send(err_payload("api_err_forbidden"), 403)
        if not path.is_file():
            return self._send(err_payload("api_err_not_found"), 404)
        try:
            size = path.stat().st_size
        except OSError:
            return self._send(err_payload("api_err_not_found"), 404)
        # Cap in-memory screenshot responses (consumer-controlled files).
        if size > 8 * 1024 * 1024:
            return self._send(err_payload("api_err_screenshot_too_large"), 413)
        data = path.read_bytes()
        ext = path.suffix.lower()
        ctype = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
        }.get(ext, "application/octet-stream")
        return self._send(
            data,
            content_type=ctype,
            extra_headers={"X-Content-Type-Options": "nosniff"},
        )

    def _get_commands(self, url, q, one):
        return self._send(_commands_manifest())

    def _get_version(self, url, q, one):
        pinfo = package_info()
        return self._send({
            "version": __version__,
            "uiDigest": ui_digest(ui_source()),
            "packagePath": pinfo["packagePath"],
            "features": list(WEB_FEATURES),
        })

    def _get_history(self, url, q, one):
        st = self._state(one("project", self.default_project))
        locale, namespace, key = one("locale"), one("namespace"), one("key")
        if self._locale_guard([locale]):
            return
        if namespace == "__all__":
            return self._send(
                err_payload("api_err_select_a_single_namespace_not_all_namespaces"), 400,
            )
        try:
            return self._send(history_for_key(st, locale, namespace, key))
        except ValueError as exc:
            return self._send({"error": str(exc)}, 400)

    def _get_overlay_js(self, url, q, one):
        body = (_OVERLAY_DIR / "overlay.js").read_bytes()
        return self._send(body, content_type="application/javascript; charset=utf-8")

    def _get_overlay_css(self, url, q, one):
        body = (_OVERLAY_DIR / "overlay.css").read_bytes()
        return self._send(body, content_type="text/css; charset=utf-8")

    def _get_bundle(self, url, q, one):
        from .bundle import bundle_payload, etag_matches

        origin = self.headers.get("Origin")
        if origin and not _origin_allowed(origin):
            return self._send(err_payload("api_err_origin_not_allowed"), 403)
        st = self._state(one("project", self.default_project))
        if self._locale_guard([one("locale", "")], allow_anonymous=True):
            return
        payload = bundle_payload(
            st.cfg,
            locale=one("locale", ""),
            namespace=one("namespace", "") or None,
        )
        if not payload.get("ok"):
            return self._send(payload, 400)
        etag = str(payload.get("etag") or "")
        inm = self.headers.get("If-None-Match")
        if etag_matches(inm, etag):
            return self._send(
                None, 304,
                extra_headers={"ETag": f'"{etag}"'},
            )
        return self._send(
            payload, 200,
            extra_headers={"ETag": f'"{etag}"'},
        )

    def _get_bootstrap_token(self, url, q, one):
        """Return the startup token for same-origin loopback shell boot only.

        The HTML shell no longer inlines ``window.__LLM_TOKEN`` (View Source /
        scraper hardening). Curl keeps using the printed token / ``web.token``.
        """
        host = (self.client_address[0] if self.client_address else "") or ""
        if host not in ("127.0.0.1", "::1", "localhost"):
            return self._send(err_payload("api_err_loopback_only"), 403)
        origin = (self.headers.get("Origin") or "").strip()
        # Exact loopback origin on this server's own port: another local app must not read the token.
        if origin and not (_origin_allowed(origin) and _same_origin(origin, self.headers.get("Host"))):
            return self._send(err_payload("api_err_loopback_only"), 403)
        # The shell token, not the printed startup token: it proves same-origin and grants no role while accounts
        # exist (web/auth.actor_from_request). Servers built without one (tests) fall back to the startup token.
        token = getattr(self, "shell_token", "") or getattr(self, "session_token", "") or ""
        return self._send({"ok": True, "token": token})

    def _get_auth_me(self, url, q, one):
        from .auth import public_me

        return self._send(public_me(self._actor()))

    def _get_scan_status(self, url, q, one):
        from ..ops.agent_hardcoded import scan_cache_status
        from ..ops.permissions import role_allowed

        st = self._state(one("project", self.default_project))
        actor = self._actor(st.cfg)
        if actor.kind == "anonymous" or (
            actor.kind != "token_admin" and not role_allowed(actor.role, "agent-hardcoded", cfg=st.cfg)
        ):
            return self._send(err_payload("api_err_not_allowed"), 403)
        return self._send({"ok": True, **scan_cache_status(st.cfg, max_age=3.0)})   # dashboard poll (M4)

    def _get_scan_hits(self, url, q, one):
        """Hits of the stored hardcoded-string scan with decision ids (W5). Never scans."""
        from ..ops.agent_hardcoded import cached_hit_rows, scan_cache_status
        from ..ops.permissions import role_allowed

        st = self._state(one("project", self.default_project))
        actor = self._actor(st.cfg)
        if actor.kind == "anonymous" or (
            actor.kind != "token_admin" and not role_allowed(actor.role, "agent-hardcoded", cfg=st.cfg)
        ):
            return self._send(err_payload("api_err_not_allowed"), 403)
        status = scan_cache_status(st.cfg, max_age=3.0)
        try:
            offset = int(one("offset", "0") or 0)
        except ValueError:
            offset = 0
        conf = one("confidence", "") or None
        lim_raw = one("limit", "")
        kwargs = {"offset": offset, "confidence": conf, "undecided_only": one("decided", "") == "hide"}
        if lim_raw == "all":
            kwargs["limit"] = None
        elif lim_raw:
            try:
                kwargs["limit"] = int(lim_raw)
            except ValueError:
                pass  # keep default page size
        if one("prompt", "") == "1":
            # One agent prompt for the findings this filter shows (the first BATCH_MAX of them).
            from ..ops.explain_scan import BATCH_MAX, batch_prompt
            from ..scan import scanner_from_config

            rows = cached_hit_rows(st.cfg, offset=0, limit=None, confidence=conf,
                                   undecided_only=kwargs["undecided_only"])
            try:
                note = scanner_from_config(st.cfg).routing_note
            except ValueError:
                note = st.cfg.scan_routing_note
            hits = rows["hits"]
            return self._send({"ok": True, "prompt": batch_prompt(st.cfg, hits, note, total=len(hits)),
                               "count": min(len(hits), BATCH_MAX), "total": len(hits)})
        rows = cached_hit_rows(st.cfg, **kwargs)
        return self._send({"ok": True, **rows, "stale": status.get("stale", True),
                           "counts": status.get("counts", {})})

    def _get_queue(self, url, q, one):
        """Blueprint tasks and their tqdaemon status (W3). Read-only: the DB opens with mode=ro."""
        from ..ops.permissions import ROLE_ADMIN, ROLE_DEVELOPER
        from ..ops.queue import queue_payload

        st = self._state(one("project", self.default_project))
        actor = self._actor(st.cfg)
        if actor.kind == "anonymous":
            return self._send(err_payload("api_err_not_allowed"), 403)
        if actor.kind != "token_admin" and actor.role not in (ROLE_ADMIN, ROLE_DEVELOPER):
            return self._send(err_payload("api_err_not_allowed"), 403)
        from ..projects.taskqueue import tq_available

        return self._send({**queue_payload(st.cfg), "tqAvailable": tq_available()})

    def _get_review_tickets(self, url, q, one):
        from .review import list_review_tickets
        from .timing import span

        st = self._state(one("project", self.default_project))
        locale = one("locale", "")
        if not locale:
            return self._send(err_payload("api_err_locale_is_required"), 400)
        if self._locale_guard([locale]):
            return
        status = one("status", "") or None
        ns = one("namespace", "")
        key = one("key", "")
        with span("review_tickets"):
            payload = list_review_tickets(
                st.cfg,
                locale=locale,
                status=status,
                namespace=ns or None,
                key=key or None,
                scores=st.scores_store(),
            )
        return self._send(payload, 200 if payload.get("ok") else 400)

    def _get_review_counts(self, url, q, one):
        from .auth import locale_allowed
        from .review import review_counts

        if self._locale_guard([]):
            return
        st = self._state(one("project", self.default_project))
        actor = self._actor()
        locales = [
            loc for loc in (st.cfg.targets or [])
            if locale_allowed(actor, str(loc))
        ]
        return self._send(review_counts(st.cfg, locales))

    def _get_agent_batches(self, url, q, one):
        """Home inbox: the agent's unapproved edits, grouped, plus open notes to the agent."""
        from .auth import locale_allowed
        from .supervise import agent_batches, open_agent_notes

        if self._locale_guard([]):
            return
        st = self._state(one("project", self.default_project))
        actor = self._actor()
        wanted = [loc for loc in one("locales", "").split(",") if loc]
        locales = [
            loc for loc in (wanted or st.cfg.targets or [])
            if loc in (st.cfg.targets or []) and locale_allowed(actor, str(loc))
        ]
        try:
            gap = float(one("gap", "30") or 30)
        except ValueError:
            gap = 30.0
        payload = agent_batches(st, locales, gap_minutes=max(1.0, min(gap, 24 * 60)))
        payload["notes"] = open_agent_notes(st.cfg, locales)
        return self._send(payload)

    def _get_help_guide(self, url, q, one):
        """``llm-localizator help human|agent`` text for the web Help panel (one source)."""
        from ..help import guide_text

        name = one("guide", "human")
        if name not in ("human", "agent"):
            return self._send(err_payload("api_err_guide_must_be_human_or_agent"), 400)
        lang = one("lang", "") or None
        return self._send({"ok": True, "guide": name, "text": guide_text(name, lang)})

    def _get_translator_lookup(self, url, q, one):
        from .translator import translator_lookup

        st = self._state(one("project", self.default_project))
        if self._locale_guard([one("locale")], allow_anonymous=True):
            return
        try:
            return self._send(translator_lookup(
                st, one("locale"), one("namespace"), one("key"),
            ))
        except ValueError as exc:
            return self._send({"ok": False, "error": str(exc)}, 400)

    def _get_translator_bundle(self, url, q, one):
        from .translator import translator_bundle, translator_bundle_web_ui

        bundle_mode = one("mode", "project")
        locale = one("locale", "en")
        if self._locale_guard([locale], allow_anonymous=True):
            return
        st = self._state(one("project", self.default_project))
        try:
            if bundle_mode == "web-ui":
                payload = translator_bundle_web_ui(locale, state_root=st.cfg.state_root())
            else:
                payload = translator_bundle(st, locale)
        except ValueError as exc:
            return self._send({"ok": False, "error": str(exc)}, 400)
        return self._send(payload)

    def _get_translator_config(self, url, q, one):
        from .translator import translator_config, translator_config_web_ui

        if one("mode", "project") == "web-ui":
            st = self._state(one("project", self.default_project))
            return self._send(
                translator_config_web_ui(state_root=st.cfg.state_root())
            )
        st = self._state(one("project", self.default_project))
        return self._send(translator_config(st))
