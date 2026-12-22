"""Routes for localization mode on a running app and its live link with the web UI (ADR-172)."""

from __future__ import annotations

import json
import logging
import queue
import threading
from pathlib import Path

from ..catalog.action_log import log_action
from ..catalog.mutation_lock import project_mutation_lock
from ..catalog.state import translation_status
from ..core.icu import extract_placeholders
from .api_messages import err_payload
from .live import HUB, catalog_hash
from .request_guard import _origin_allowed, _same_origin
from .server_logic import _OVERLAY_DIR, _WRITE_LOCK, _validate_scope

_LOG = logging.getLogger(__name__)

#: Seconds between keep-alive comments on an idle event stream.
HEARTBEAT_S = 15.0


def _label(namespace: str, key: str) -> str:
    return f"{namespace}.{key}" if namespace else key


def flat_values(st, locale: str) -> dict[str, str]:
    """``namespace.key`` (or ``key`` in a flat catalogue) → text, as the repo holds it now."""
    out: dict[str, str] = {}
    for ns in st.namespaces():
        for key, value in st.catalog.load(locale, ns).items():
            if isinstance(value, str) and not st.cfg.is_skipped(ns, key):
                out[_label(ns, key)] = value
    return out


def key_statuses(st, locale: str) -> dict[str, str]:
    """``label`` → table status (missing, machine, human, stale, …) for every source string."""
    out: dict[str, str] = {}
    src_locale = st.cfg.source_locale
    for ns in st.namespaces():
        source = st.catalog.load(src_locale, ns)
        target = st.catalog.load(locale, ns) if locale != src_locale else source
        for key, src in source.items():
            if st.cfg.is_skipped(ns, key, src if isinstance(src, str) else None):
                continue
            entry = st.store.entry(locale, ns, key) if st.store else None
            if locale == src_locale:
                out[_label(ns, key)] = "source"
            else:
                out[_label(ns, key)] = translation_status(src, target.get(key), entry)
    return out


_UI_LOCALES_DIR = (Path(__file__).parent / "locales").resolve()


def ui_catalog_owner(st, ui_dir: Path | None = None) -> bool:
    """True when this project's source catalogue is the web UI's own ``web/locales/<source>.json``.

    ``ui_dir`` lets tests point at a copy, so they never write to the package's catalogue.
    """
    ui_dir = Path(ui_dir).resolve() if ui_dir else _UI_LOCALES_DIR
    try:
        src = st.catalog.path_for(st.cfg.source_locale).resolve()
    except (TypeError, ValueError, OSError):
        try:
            src = st.catalog.path_for(st.cfg.source_locale, "").resolve()
        except (TypeError, ValueError, OSError):
            return False
    return src.parent == ui_dir


def _who(actor) -> str:
    user = getattr(actor, "user", None)
    return str(getattr(user, "username", "") or "") if user is not None else ""


def save_source(st, namespace: str, key: str, value, *, user: str = "") -> dict:
    """Write one source-language text. Placeholders must stay the same: the app's code fills them in."""
    src_locale = st.cfg.source_locale
    try:
        _validate_scope(st, src_locale, namespace)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    if not isinstance(value, str) or not value.strip():
        return err_payload("api_err_text_cannot_be_empty")
    with _WRITE_LOCK, project_mutation_lock(st.cfg):
        source = st.catalog.load(src_locale, namespace)
        if key not in source:
            return err_payload("api_err_x_is_not_in_the_source_locale", name=key)
        old = source[key]
        if extract_placeholders(old) != extract_placeholders(value):
            want = ", ".join(sorted(extract_placeholders(old))) or "none"
            return err_payload("api_err_keep_placeholders_x", name=want)
        if value != old:
            st.catalog.save(src_locale, namespace, {**source, key: value})
            st.catalog.invalidate()
    if value != old:
        log_action(st.cfg, "live-save-source", source="web", user=user, locales=[src_locale],
                   summary=f"{_label(namespace, key)}: {old!r} -> {value!r}"[:300])
    return {"ok": True, "namespace": namespace, "key": key, "value": value, "previous": old,
            "changed": value != old}


class LiveRoutesMixin:
    """GET/POST handlers; the route tables in ``server.py`` point here."""

    # ------------------------------------------------------------------ GET

    def _get_locmode_js(self, url, q, one):
        body = (_OVERLAY_DIR / "locmode.js").read_bytes()
        return self._send(body, content_type="application/javascript; charset=utf-8", no_cache=True)

    def _get_overlay_pair(self, url, q, one):
        body = (_OVERLAY_DIR / "pair.html").read_bytes()
        return self._send(body, content_type="text/html; charset=utf-8", no_cache=True)

    def _get_live_ui_project(self, url, q, one):
        """Which registered project holds this web UI's own catalogue (localization mode on the UI itself)."""
        for name, st in (getattr(self, "states", None) or {}).items():
            if ui_catalog_owner(st, getattr(self, "ui_locales_dir", None)):
                return self._send({"ok": True, "project": name, "overlayEdit": bool(st.cfg.overlay_edit)})
        return self._send({"ok": True, "project": None})

    def _live_project(self, one):
        st = self._state(one("project", self.default_project))
        locale = one("locale", "") or st.cfg.source_locale
        if locale not in st.cfg.targets and locale != st.cfg.source_locale:
            self._send(err_payload("api_err_x_is_not_a_locale_of_x", name=locale, project=st.cfg.name), 400)
            return None, None
        if self._locale_guard([locale]):
            return None, None
        return st, locale

    def _get_live_pending(self, url, q, one):
        st, locale = self._live_project(one)
        if st is None:
            return None
        return self._send({
            "ok": True, "project": st.cfg.name, "locale": locale,
            "pending": HUB.pending(st.cfg.name, locale),
            "repoHash": catalog_hash(flat_values(st, locale)),
            "refreshCommand": st.cfg.web_refresh_command,
            "listeners": HUB.listeners(st.cfg.name),
        })

    def _get_live_catalog(self, url, q, one):
        st, locale = self._live_project(one)
        if st is None:
            return None
        values = flat_values(st, locale)
        return self._send({"ok": True, "locale": locale, "values": values, "hash": catalog_hash(values)})

    def _get_live_status(self, url, q, one):
        st, locale = self._live_project(one)
        if st is None:
            return None
        return self._send({"ok": True, "locale": locale, "statuses": key_statuses(st, locale)})

    def _get_live_events(self, url, q, one):
        """Server-sent events for one project: ``focus`` and ``saved``. Ends when the client goes away."""
        st = self._state(one("project", self.default_project))
        project = st.cfg.name
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.send_header("X-Accel-Buffering", "no")
        origin = self._cors_reflect()
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.end_headers()
        from .auth import locale_allowed

        actor = self._actor()
        inbox = HUB.subscribe(project)
        lock = threading.Lock()

        def write(chunk: str) -> bool:
            with lock:
                try:
                    self.wfile.write(chunk.encode("utf-8"))
                    self.wfile.flush()
                    return True
                except OSError:
                    return False

        try:
            if not write(f"data: {json.dumps({'type': 'hello', 'project': project})}\n\n"):
                return None
            while True:
                try:
                    event = inbox.get(timeout=HEARTBEAT_S)
                except queue.Empty:
                    if not write(": ping\n\n"):
                        return None
                    continue
                loc = str(event.get("locale") or "")
                if loc and loc != st.cfg.source_locale and not locale_allowed(actor, loc):
                    continue  # a translator limited to some locales sees only those
                if not write(f"data: {json.dumps(event, ensure_ascii=False)}\n\n"):
                    return None
        finally:
            HUB.unsubscribe(project, inbox)
            self.close_connection = True

    # ----------------------------------------------------------------- POST

    def _post_live_focus(self, url, body, st, actor, project):
        key = str(body.get("key") or "")
        if not key:
            return self._send(err_payload("api_err_key_is_required"), 400)
        event = {
            "type": "focus",
            "kind": "hover" if body.get("kind") == "hover" else "click",
            "locale": str(body.get("locale") or ""),
            "namespace": str(body.get("namespace") or ""),
            "key": key,
            "source": str(body.get("source") or "app"),
            "page": str(body.get("page") or "")[:300],
        }
        return self._send({"ok": True, "listeners": HUB.publish(st.cfg.name, event)})

    def _post_live_served(self, url, body, st, actor, project):
        served = body.get("served")
        if not isinstance(served, dict):
            return self._send(err_payload("api_err_served_must_be_an_object"), 400)
        values = {str(k): v for k, v in served.items() if isinstance(v, str)}
        cleared = HUB.clear_served(st.cfg.name, str(body.get("locale") or ""), values)
        return self._send({"ok": True, "cleared": cleared})

    def _post_live_save_source(self, url, body, st, actor, project):
        """Fix a source-language text in place. Its translations then show as outdated (stale) for review."""
        from .auth import locale_allowed

        src = st.cfg.source_locale
        if not locale_allowed(actor, src):
            # Owner decision 2026-12-22: the source text needs access to the source language (code health B10).
            return self._send({"ok": False, "error": f"locale {src} is not allowed for this user"}, 403)
        result = save_source(st, str(body.get("namespace") or ""), str(body.get("key") or ""),
                             body.get("value"), user=_who(actor))
        if not result.get("ok"):
            return self._send(result, 400)
        HUB.record_save(st.cfg.name, st.cfg.source_locale, result["namespace"], result["key"], result["value"],
                        by=_who(actor))
        return self._send(result)

    def _post_live_grant(self, url, body, st, actor, project):
        """Pairing: our own page (same origin) grants a page on another local port the right to edit."""
        if not _same_origin(self.headers.get("Origin"), self.headers.get("Host")):
            return self._send(err_payload("api_err_pairing_own_page_only"), 403)
        target = str(body.get("origin") or "")
        if not target or not _origin_allowed(target):
            return self._send(err_payload("api_err_pairing_localhost_only"), 400)
        if not getattr(st.cfg, "overlay_edit", False):
            return self._send(err_payload("api_err_set_overlay_edit_x", name=st.cfg.name), 400)
        grant = HUB.grant(target, st.cfg.name, actor)
        return self._send({"ok": True, "grant": grant, "project": st.cfg.name, "origin": target})


__all__ = ["LiveRoutesMixin", "flat_values", "key_statuses"]
