"""Reports, usage, analysis, status and activity GET routes."""
from __future__ import annotations

import json
import threading
import time
from collections import OrderedDict
from pathlib import Path

from ..projects.paths import is_under_root
from .api_messages import err_payload

_ANALYSIS_TTL_S = 300.0
_ANALYSIS_CACHE: dict[tuple, tuple[float, dict]] = {}
# One computation per cache key at a time; a refresh within this window of the
# last one is served from cache (Re-analyze double-clicks, polling tabs).
_ANALYSIS_LOCKS: OrderedDict = OrderedDict()
_ANALYSIS_LOCKS_GUARD = threading.Lock()
_ANALYSIS_REFRESH_MIN_S = 10.0
_CACHE_CAP = 16
# Shared TTL helper (Wave 2) — generation bumps clear analysis siblings.
from .cache_ttl import TtlCache as _TtlCache  # noqa: E402

_HELPER_TTL = _TtlCache(ttl_s=30.0, cap=32)


def _cache_put(cache: dict, key, value) -> None:
    """Insert and evict the oldest entries so a long-lived server stays bounded."""
    from collections import OrderedDict as _OD

    if isinstance(cache, _OD):
        cache.pop(key, None)
        cache[key] = value
        while len(cache) > _CACHE_CAP:
            cache.popitem(last=False)
        return
    cache.pop(key, None)
    cache[key] = value
    while len(cache) > _CACHE_CAP:
        cache.pop(next(iter(cache)))


def _analysis_lock(cache_key: tuple) -> threading.Lock:
    from .cache_bounds import LOCK_MAP_CAP, bounded_lock

    return bounded_lock(
        _ANALYSIS_LOCKS, cache_key, guard=_ANALYSIS_LOCKS_GUARD, cap=LOCK_MAP_CAP,
    )


class ReportRoutesMixin:
    def _report_dir(self, st, raw: str, kind: str = "hardcoded"):
        """A report directory under the project root or the engine data root, else None.

        Without ``dir`` it is where the op writes by default: ``<data root>/reports/<kind>`` (ADR-112).
        """
        data_root = Path(st.cfg.data_root())
        sub = "backlog" if kind in ("backlog", "agent-backlog") else "hardcoded"
        path = Path(raw) if raw else data_root / "reports" / sub
        if not path.is_absolute():
            path = st.cfg.root / path
        inside = is_under_root(path, st.cfg.root) or is_under_root(path, data_root)
        return path if inside and path.is_dir() else None

    def _get_report_parts(self, url, q, one):
        st = self._state(one("project", self.default_project))
        folder = self._report_dir(st, one("dir", ""), one("kind", "hardcoded"))
        if folder is None:
            return self._send(err_payload("api_err_report_directory_not_found"), 404)
        parts = []
        for index in ("index.json", "backlog-index.json"):
            try:
                data = json.loads((folder / index).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for part in data.get("parts", []):
                name = part.get("file") or part.get("name")
                if not isinstance(name, str) or not name or "/" in name or "\\" in name:
                    continue
                candidate = (folder / name).resolve()
                if not is_under_root(candidate, folder) or not candidate.is_file():
                    continue
                parts.append({"name": name, "size": candidate.stat().st_size})
        return self._send({"dir": str(folder), "parts": parts})

    def _get_report_part(self, url, q, one):
        import re

        st = self._state(one("project", self.default_project))
        folder = self._report_dir(st, one("dir", ""), one("kind", "hardcoded"))
        name = one("name", "")
        if folder is None or not re.fullmatch(r"[\w.-]+\.(md|json)", name) or not (folder / name).is_file():
            return self._send(err_payload("api_err_report_part_not_found"), 404)
        path = folder / name
        try:
            if path.stat().st_size > 4 * 1024 * 1024:
                return self._send(err_payload("api_err_report_part_too_large"), 413)
        except OSError:
            return self._send(err_payload("api_err_report_part_not_found"), 404)
        return self._send(
            path.read_bytes(),
            content_type="text/plain; charset=utf-8",
            filename=name,
        )

    def _get_usage(self, url, q, one):
        from ..ops.console import usage_payload
        from .server_logic import cached_status_rows
        from .timing import span

        st = self._state(one("project", self.default_project))
        if self._locale_guard([]):
            return
        if one("runs_only", "") in ("1", "true"):
            with span("usage_runs"):
                return self._send(usage_payload(st.cfg, runs_only=True))
        period = self._usage_period(one)
        with st.cache_lock:
            hit = (st._usage_cache or {}).get(period)
        if hit is not None:
            return self._send(self._filter_locale_payload(hit, st.cfg.targets))
        with span("usage"):
            payload = usage_payload(
                st.cfg, period, catalog=st.catalog, status_rows=cached_status_rows(st),
            )
        with st.cache_lock:
            st._usage_cache[period] = payload
        return self._send(self._filter_locale_payload(payload, st.cfg.targets))

    def _usage_period(self, one) -> str:
        from ..ops.console import USAGE_PERIODS

        period = one("period", "month")
        return period if period in USAGE_PERIODS else "month"

    def _get_usage_export(self, url, q, one):
        from ..ops.console import usage_export_csv

        st = self._state(one("project", self.default_project))
        period = self._usage_period(one)
        name = str(one("project", self.default_project) or "project")
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in name)
        return self._send(
            usage_export_csv(st.cfg, period).encode("utf-8"),
            content_type="text/csv; charset=utf-8",
            filename=f"usage-{safe}-{period}.csv",
        )

    def _get_progress(self, url, q, one):
        from ..ops.console import progress_payload
        from .server_logic import cached_status_rows
        from .timing import span

        st = self._state(one("project", self.default_project))
        if self._locale_guard([]):
            return
        with st.cache_lock:
            hit = st._progress_cache
        if hit is not None:
            return self._send(self._filter_locale_payload(hit, st.cfg.targets))
        with span("progress"):
            payload = progress_payload(
                st.cfg, catalog=st.catalog, status_rows=cached_status_rows(st),
            )
        with st.cache_lock:
            st._progress_cache = payload
        return self._send(self._filter_locale_payload(payload, st.cfg.targets))

    def _get_status(self, url, q, one):
        from ..ops.status import leverage_line, op_status
        from ..ops.types import StatusRequest
        from .server_logic import cached_screen_status, cached_status_rows

        st = self._state(one("project", self.default_project))
        if one("group_by", "") == "screen":
            payload = cached_screen_status(st)
            return self._send(payload, 200 if payload.get("ok", True) else 400)
        if one("missing", "") in ("1", "true"):
            result = op_status(
                st.cfg, StatusRequest(missing=True), catalog=st.catalog,
            )
            return self._send(result.to_dict(), 200 if result.ok else 400)
        # Plain coverage: reuse the shared collect() snapshot (Wave 1).
        from dataclasses import asdict

        if self._locale_guard([]):
            return
        allowed = set(self._allowed_locales(st.cfg.targets))
        rows = [r for r in cached_status_rows(st) if r.locale in allowed]
        lines = []
        for r in rows:
            line = (
                f"{r.locale}{' (frozen)' if r.frozen else ''}: "
                f"{r.coverage:.1%} ({r.translated} done, {r.stale} stale, {r.missing} missing)"
            )
            if r.providers:
                prov = ", ".join(f"{k}={v}" for k, v in r.providers.items())
                line += f"  [{prov}]"
            lines.append(line)
            if r.models:
                models = ", ".join(f"{k}={v}" for k, v in r.models.items())
                lines.append(f"  models: {models}")
            lines.append(leverage_line(r))
        return self._send({
            "ok": True,
            "exit_code": 0,
            "command": "status",
            "summary": f"{len(rows)} locale(s)",
            "lines": lines,
            "data": {
                "project": st.cfg.name,
                "locales": [
                    {
                        **{
                            k: v for k, v in asdict(r).items()
                            if k not in ("stage_days", "source_days")
                        },
                        "coverage": r.coverage,
                    }
                    for r in rows
                ],
            },
        })

    def _get_metrics(self, url, q, one):
        from ..ops.metrics import op_metrics
        from ..ops.types import MetricsRequest
        from .server_logic import cached_metrics
        from .timing import span

        st = self._state(one("project", self.default_project))
        if self._actor(st.cfg).kind == "anonymous":
            return self._send(err_payload("api_err_sign_in_required"), 403)
        by = one("by", "") or None
        if by:
            from ..ops.permissions import ROLE_ADMIN, ROLE_SUPERVISOR

            actor = self._actor(st.cfg)
            if not actor.is_admin and actor.role not in {ROLE_ADMIN, ROLE_SUPERVISOR}:
                return self._send(err_payload("api_err_not_allowed"), 403)
        since = one("since", "") or None
        locale = one("locale", "") or None
        if locale and self._locale_guard([locale]):
            return
        why_low = one("why_low", "") in ("1", "true")
        models = one("models", "") in ("1", "true")
        # Default dashboard metrics (no by/since/locale/why_low/models) share a cache.
        if not by and not since and not locale and not why_low and not models:
            with span("metrics"):
                return self._send(self._filter_locale_payload(cached_metrics(st), st.cfg.targets))
        result = op_metrics(
            st.cfg,
            MetricsRequest(by=by, since=since, locale=locale, why_low=why_low, models=models),
            catalog=st.catalog,
        )
        if by and result.ok and one("format", "") == "csv":
            safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(one("project", self.default_project) or "project"))
            return self._send(
                result.data["csv"].encode("utf-8"),
                content_type="text/csv; charset=utf-8",
                filename=f"activity-{safe}-{by.replace('+', '-')}.csv",
            )
        return self._send(result.to_dict(), 200 if result.ok else 400)

    def _get_actions(self, url, q, one):
        from ..catalog.action_log import read_actions
        from ..ops.permissions import ROLE_ADMIN, ROLE_SUPERVISOR

        st = self._state(one("project", self.default_project))
        actor = self._actor(st.cfg)
        if actor.kind == "anonymous":
            return self._send(err_payload("api_err_sign_in_required"), 403)
        if not actor.is_admin and actor.role not in {ROLE_ADMIN, ROLE_SUPERVISOR}:
            return self._send(err_payload("api_err_not_allowed"), 403)
        rows = read_actions(st.cfg, limit=2000)
        command = one("command", "")
        return self._send({
            "ok": True,
            "commands": sorted({str(r.get("command")) for r in rows}),
            "actions": [r for r in rows if not command or r.get("command") == command][:200],
        })

    def _get_translator_activity(self, url, q, one):
        from ..catalog.translator_activity import summarize_activity
        from ..ops.permissions import ROLE_ADMIN, ROLE_SUPERVISOR

        st = self._state(one("project", self.default_project))
        actor = self._actor(st.cfg)
        if actor.kind == "anonymous" or (
            not actor.is_admin
            and actor.role not in {ROLE_ADMIN, ROLE_SUPERVISOR}
        ):
            return self._send(
                err_payload("api_err_admin_or_supervisor_required"), 403,
            )
        try:
            limit = int(one("limit", "100") or "100")
        except ValueError:
            limit = 100
        limit = max(1, min(limit, 1000))
        user_id = one("user_id", "") or None
        payload = summarize_activity(
            st.cfg.state_root(),
            user_id=user_id,
            limit=limit,
        )
        return self._send(payload)

    def _get_analysis(self, url, q, one):
        from ..ops.console import analysis_payload

        st = self._state(one("project", self.default_project))
        locale = one("locale", "")
        if not locale and st.cfg.targets:
            locale = st.cfg.targets[0]
        if self._locale_guard([locale]):
            return
        payload = analysis_payload(st.cfg, locale)
        return self._send(payload, 200 if payload.get("ok") else 400)

    def _get_analysis_report(self, url, q, one):
        from ..ops.console import analysis_report
        from .server_logic import cached_analysis_due
        from .timing import span

        st = self._state(one("project", self.default_project))
        if self._locale_guard([]):
            return
        namespace = one("namespace", "") or None
        locales = self._allowed_locales(st.cfg.targets)
        # Phase-1 (bands=0): gaps/counts/estimates without TM.
        # Phase-2 / default: exact TM hits (near/fuzzy is opt-in via fuzzy=1 —
        # full near over large due sets routinely exceeds 10s).
        want_bands = one("bands", "1") not in ("0", "false", "no")
        want_fuzzy = one("fuzzy", "") in ("1", "true", "yes")
        cache_key = (
            str(st.cfg.root), namespace, tuple(locales), want_bands, want_fuzzy,
        )
        refresh = bool(one("refresh", ""))
        lock = _analysis_lock(cache_key)
        with lock:
            hit = _ANALYSIS_CACHE.get(cache_key)
            age = time.monotonic() - hit[0] if hit else None
            fresh = age is not None and age < _ANALYSIS_TTL_S
            if fresh and (not refresh or age < _ANALYSIS_REFRESH_MIN_S):
                payload = hit[1]
            else:
                if refresh:
                    with st.cache_lock:
                        st._analysis_due_cache = None
                span_name = (
                    "analysis_fuzzy" if want_fuzzy
                    else ("analysis_bands" if want_bands else "analysis_gaps")
                )
                with span(span_name):
                    due = cached_analysis_due(
                        st, namespace=namespace, locales=locales,
                    )
                    payload = analysis_report(
                        st.cfg,
                        namespace=namespace,
                        locales=locales,
                        catalog=st.catalog,
                        bands=want_bands,
                        fuzzy=want_fuzzy,
                        due=due,
                        state=st.store,
                    )
                if payload.get("ok"):
                    _cache_put(_ANALYSIS_CACHE, cache_key, (time.monotonic(), payload))
        return self._send(payload, 200 if payload.get("ok") else 400)
