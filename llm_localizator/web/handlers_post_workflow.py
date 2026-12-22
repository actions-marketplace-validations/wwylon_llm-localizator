"""POST routes for workflows, branches and model evaluation (split from handlers_post, code health phase 4)."""
from __future__ import annotations

from ..catalog.mutation_lock import project_mutation_lock
from ..projects import load_config
from .api_messages import err_payload
from .server_logic import (
    build_state,
    store_state,
    invalidate_caches,
)


class PostWorkflowRoutesMixin:
    def _post_workflow(self, url, body, st, actor, project):
        from .workflow_config import save_workflows

        workflows = body.get("workflows")
        if not isinstance(workflows, dict):
            return self._send(err_payload("api_err_workflows_object_required"), 400)
        with project_mutation_lock(st.cfg):
            result = save_workflows(
                st.cfg, workflows=workflows,
                notify_webhook=str(body.get("notifyWebhook") or ""),
            )
        return self._reload_after_save(st, project, result)

    def _post_workflow_copy(self, url, body, st, actor, project):
        from ..ops.workflow import get_workflow
        from .server_logic import ProjectAccessError
        from .workflow_config import _spec_json, add_workflow

        name = str(body.get("name") or "").strip()
        target = str(body.get("toProject") or "").strip()
        spec = get_workflow(st.cfg, name)
        if spec is None:
            return self._send(err_payload("api_err_unknown_workflow_x", name=name), 404)
        if not target:
            return self._send(err_payload("api_err_toproject_required"), 400)
        try:
            dst = self._state(target)
        except ProjectAccessError as exc:
            return self._send({"ok": False, "error": str(exc)}, 403)
        except Exception:  # noqa: BLE001 - unknown project
            return self._send(err_payload("api_err_unknown_project_x", name=target), 404)
        full = _spec_json(spec)
        row = {k: full[k] for k in ("script", "maxImproveLoops", "notify", "locales")}
        with project_mutation_lock(dst.cfg):
            result = add_workflow(
                dst.cfg, name=str(body.get("newName") or name), row=row,
                overwrite=bool(body.get("overwrite")),
            )
        if result.get("ok") and dst.cfg.config_path is not None:
            store_state(self.states, target, build_state(load_config(dst.cfg.config_path)), self.default_project)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_workflow_resume(self, url, body, st, actor, project):
        from ..ops.workflow import WorkflowSpec, get_workflow
        from ..ops.workflow_run import describe_run, load_run, resume_run

        rec = load_run(st.cfg, str(body.get("id") or ""))
        if rec is None:
            return self._send(err_payload("api_err_unknown_workflow_run"), 404)
        spec = get_workflow(st.cfg, str(rec.get("workflow"))) or WorkflowSpec(
            name=str(rec.get("workflow")),
        )
        got = resume_run(st.cfg, spec, rec["id"])
        rec = load_run(st.cfg, rec["id"]) or rec
        return self._send({"ok": True, "run": describe_run(rec), "summary": got.summary if got else ""})

    def _post_workflow_cancel(self, url, body, st, actor, project):
        from ..ops.workflow_run import cancel_run

        run = cancel_run(st.cfg, str(body.get("id") or ""))
        if run is None:
            return self._send(err_payload("api_err_unknown_workflow_run"), 404)
        return self._send({"ok": True, "run": run})

    def _bust_branches_cache(self, st) -> None:
        with st.cache_lock:
            st._branches_cache = None

    def _post_branches_track(self, url, body, st, actor, project):
        from ..projects.branches import track_branch

        with project_mutation_lock(st.cfg):
            result = track_branch(
                st.cfg,
                str(body.get("name") or ""),
                base=str(body.get("base") or "") or None,
                auto_translate=bool(body.get("auto_translate", True)),
            )
        if result.get("ok"):
            self._bust_branches_cache(st)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_branches_active(self, url, body, st, actor, project):
        from ..projects.branches import set_active_branch

        name = body.get("name")
        with project_mutation_lock(st.cfg):
            result = set_active_branch(
                st.cfg, None if name in (None, "", "main") else str(name),
            )
        if result.get("ok"):
            self._bust_branches_cache(st)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_branches_merge(self, url, body, st, actor, project):
        from ..projects.branches import merge_resolve

        choices = body.get("choices") or []
        if not isinstance(choices, list):
            return self._send(err_payload("api_err_choices_must_be_a_list"), 400)
        with project_mutation_lock(st.cfg):
            result = merge_resolve(st.cfg, str(body.get("branch") or ""), choices=choices)
        if result.get("ok"):
            self._bust_branches_cache(st)
            invalidate_caches(st)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_branches_archive(self, url, body, st, actor, project):
        from ..projects.branches import archive_branch

        with project_mutation_lock(st.cfg):
            result = archive_branch(st.cfg, str(body.get("name") or ""), True)
        if result.get("ok"):
            self._bust_branches_cache(st)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_branches_unarchive(self, url, body, st, actor, project):
        from ..projects.branches import archive_branch

        with project_mutation_lock(st.cfg):
            result = archive_branch(st.cfg, str(body.get("name") or ""), False)
        if result.get("ok"):
            self._bust_branches_cache(st)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_branches_delete(self, url, body, st, actor, project):
        from ..projects.branches import delete_branch

        with project_mutation_lock(st.cfg):
            result = delete_branch(
                st.cfg, str(body.get("name") or ""), confirm=body.get("confirm") is True,
            )
        if result.get("ok"):
            self._bust_branches_cache(st)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_branches_fetch(self, url, body, st, actor, project):
        from ..projects.branches import fetch_remote

        result = fetch_remote(st.cfg)
        if result.get("ok"):
            self._bust_branches_cache(st)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_model_eval_run(self, url, body, st, actor, project):
        from .model_eval import run_bakeoff, run_eval

        locale = str(body.get("locale") or "").strip()
        if not locale:
            targets = list(getattr(st.cfg, "targets", None) or [])
            if not targets:
                return self._send(
                    err_payload("api_err_locale_required_no_active_targets"),
                    400,
                )
            locale = targets[0]
        model = str(body.get("model") or "").strip()
        if model or body.get("dry_run"):
            result = run_eval(
                st.cfg, locale=locale, model=model, limit=body.get("limit"),
                corpus=str(body.get("corpus") or ""), dry_run=bool(body.get("dry_run")),
            )
        else:
            result = run_bakeoff(locale=locale)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_model_eval_apply(self, url, body, st, actor, project):
        from .model_eval import apply_recommendation

        result = apply_recommendation(
            st.cfg, report=str(body.get("report") or ""),
        )
        return self._send(result, 200 if result.get("ok") else 400)
