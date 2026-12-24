"""Settings, project config, workflow and branch GET routes."""
from __future__ import annotations

from .api_messages import err_payload
from .server_logic import (
    DEFAULT_PORT,
    overview_stats,
)


class ConfigRoutesMixin:
    def _get_settings(self, url, q, one):
        from .settings import settings_view

        st = self._state(one("project", self.default_project))
        port = int(getattr(self, "bind_port", DEFAULT_PORT))
        coverage: dict[str, float] = {}
        try:
            stats = overview_stats(st)
            for row in stats.get("locales") or []:
                loc = row.get("locale")
                if loc is not None:
                    coverage[str(loc)] = float(row.get("coverage") or 0)
        except Exception:  # noqa: BLE001
            coverage = {}
        payload = settings_view(st.cfg, port=port, coverage=coverage)
        from ..ops.permissions import OPERATIONS, ROLES, role_allowed

        matrix = {}
        for op in OPERATIONS:
            matrix[op] = [
                role_allowed(role, op, cfg=st.cfg) for role in ROLES
            ]
        payload["permissions"] = {
            "roles": list(ROLES),
            "operations": list(OPERATIONS),
            "matrix": matrix,
        }
        return self._send(payload)

    def _get_provider_status(self, url, q, one):
        from .settings import provider_status_payload

        st = self._state(one("project", self.default_project))
        return self._send(provider_status_payload(st.cfg))

    def _get_project_config(self, url, q, one):
        from .project_config import project_config_view

        st = self._state(one("project", self.default_project))
        return self._send(project_config_view(st.cfg))

    def _get_model_eval(self, url, q, one):
        from .model_eval import model_eval_view, report_text

        report = one("report", "")
        if report:
            result = report_text(report)
            return self._send(result, 200 if result.get("ok") else 400)
        st = self._state(one("project", self.default_project))
        return self._send(model_eval_view(st.cfg))

    def _get_workflow(self, url, q, one):
        from .workflow_config import get_named_workflow, workflow_view

        st = self._state(one("project", self.default_project))
        name = one("name", "")
        if name:
            return self._send(get_named_workflow(st.cfg, name))
        return self._send(workflow_view(st.cfg))

    def _get_workflow_summary(self, url, q, one):
        from .workflow_config import workflow_summary

        st = self._state(one("project", self.default_project))
        return self._send(workflow_summary(st.cfg))

    def _get_workflow_run(self, url, q, one):
        # Read-only: advancing a run is a side effect and lives behind POST
        # /api/workflow/resume so a cross-site GET cannot start work.
        from ..ops.workflow_run import describe_run, load_run

        st = self._state(one("project", self.default_project))
        rec = load_run(st.cfg, one("id", ""))
        if rec is None:
            return self._send(err_payload("api_err_unknown_workflow_run"), 404)
        return self._send({"ok": True, "run": describe_run(rec), "summary": ""})

    def _get_branches(self, url, q, one):
        from .server_logic import cached_branches
        from .timing import span

        st = self._state(one("project", self.default_project))
        with span("branches"):
            return self._send(cached_branches(st))

    def _get_branches_sync(self, url, q, one):
        from ..projects.branches import sync_from_git

        st = self._state(one("project", self.default_project))
        return self._send(sync_from_git(st.cfg))

    def _get_branches_merge_preview(self, url, q, one):
        from ..projects.branches import merge_preview

        st = self._state(one("project", self.default_project))
        return self._send(merge_preview(st.cfg, one("branch", "")))

    def _get_branches_diff(self, url, q, one):
        from ..projects.branches import diff_payload

        st = self._state(one("project", self.default_project))
        return self._send(diff_payload(st.cfg, one("branch", "")))
