"""POST route handlers for the local review server (one per _POST_ROUTES entry)."""
from __future__ import annotations

from contextlib import nullcontext

import base64
import hashlib

from ..catalog import (
    make_entry,
)
from ..catalog.export_formats import format_export_report, render_export
from ..catalog.import_formats import import_documents
from ..catalog.io import atomic_write_text
from ..catalog.mutation_lock import project_mutation_lock
from ..projects.collections import (
    safe_collection_path,
)
from ..projects import load_config
from ..projects.paths import is_under_root
from ..ops import dispatch_op
from .api_messages import err_payload
from .config_write import write_config_atomically
from .handlers_post_workflow import PostWorkflowRoutesMixin
from .index_cache import web_write
from .server_logic import (
    _SAFE_COMPONENT,
    _SAFE_NAMESPACE,
    ScopeError,
    _validate_scope,
    _session_author,
    rotate_web_token,
    _SCREEN_ID,
    _PNG_MAGIC,
    _JPEG_MAGIC,
    build_state,
    store_state,
    invalidate_caches,
    refresh_sidecars_from_disk,
    _coverage_bucket,
    patch_caches_after_save,
    save,
    revert_key,
    validate_key,
    set_locked,
    verify_key,
    mark_example,
    save_context,
    set_translate_enabled,
    add_locale,
    _export_keys,
    posted_translation,
)


def _seen(body: dict) -> str | None:
    """``expectedValue``: the text the person had on the screen; None when the page did not send it."""
    value = body.get("expectedValue")
    return value if isinstance(value, str) else None


def _task_scope(st, actor, body) -> str:
    """Tasks-only contributing (C-029): a Translator writes only keys a task assigns."""
    from ..ops.permissions import task_scope_denied

    return task_scope_denied(
        st.cfg, actor.role, getattr(actor.user, "username", None),
        str(body.get("locale") or ""), [f"{body.get('namespace')}.{body.get('key')}"],
    )


class PostRoutesMixin(PostWorkflowRoutesMixin):
    def _post_setup(self, url, body, st, actor, project):
        from ..projects.config import load_config
        import tomlkit

        path = st.cfg.config_path
        if path is None:
            return self._send(err_payload("api_err_config_path_is_not_set"), 400)
        project_name = (project or "").strip() or self.default_project
        with project_mutation_lock(st.cfg):
            doc = tomlkit.parse(path.read_text(encoding="utf-8"))
            if body.get("source_locale"):
                project_tbl = doc.get("project")
                if not isinstance(project_tbl, dict):
                    project_tbl = tomlkit.table()
                    doc["project"] = project_tbl
                project_tbl["source_locale"] = str(body["source_locale"])
            if "targets" in body:
                locales = doc.get("locales")
                if not isinstance(locales, dict):
                    locales = tomlkit.table()
                    doc["locales"] = locales
                arr = tomlkit.array()
                for item in body.get("targets") or []:
                    arr.append(str(item))
                locales["targets"] = arr
            if body.get("model"):
                locales = doc.get("locales")
                if not isinstance(locales, dict):
                    locales = tomlkit.table()
                    doc["locales"] = locales
                models = locales.get("models")
                if not isinstance(models, dict):
                    models = tomlkit.table()
                    locales["models"] = models
                models["default"] = str(body["model"])
            if body.get("domain"):
                prompt_tbl = doc.get("prompt")
                if not isinstance(prompt_tbl, dict):
                    prompt_tbl = tomlkit.table()
                    doc["prompt"] = prompt_tbl
                prompt_tbl["domain"] = str(body["domain"])
            if body.get("approach"):
                from ..projects.config import APPROACH_IDS

                approach = str(body["approach"]).strip()
                if approach not in APPROACH_IDS:
                    return self._send(err_payload("api_err_unknown_approach_x", name=approach), 400)
                translate_tbl = doc.get("translate")
                if not isinstance(translate_tbl, dict):
                    translate_tbl = tomlkit.table()
                    doc["translate"] = translate_tbl
                translate_tbl["approach"] = approach
            if body.get("catalog_format") or body.get("catalog_path"):
                catalog = doc.get("catalog")
                if not isinstance(catalog, dict):
                    catalog = tomlkit.table()
                    doc["catalog"] = catalog
                if body.get("catalog_format"):
                    catalog["format"] = str(body["catalog_format"])
                if body.get("catalog_path"):
                    catalog["path"] = str(body["catalog_path"])
            new_text = tomlkit.dumps(doc)
            err = write_config_atomically(path, new_text)
            if err:
                return self._send({"ok": False, "error": err}, 400)
            try:
                store_state(self.states, project_name, build_state(load_config(path)), self.default_project)
            except Exception as exc:  # noqa: BLE001
                return self._send({"ok": False, "error": str(exc)}, 400)
            return self._send({"ok": True})

    def _post_push_strings(self, url, body, st, actor, project):
        from .auth import require_op
        from ..ops.push_strings import PushStringsRequest, op_push_strings

        denied = require_op(actor, "push-strings", cfg=st.cfg)
        if denied is not None:
            return self._send(denied, 403)
        strings = body.get("strings")
        if not isinstance(strings, dict):
            return self._send(
                err_payload("api_err_strings_must_be_an_object"), 400,
            )
        result = op_push_strings(st.cfg, PushStringsRequest(
            namespace=str(body.get("namespace") or ""),
            strings={
                str(k): ("" if v is None else str(v))
                for k, v in strings.items()
            },
            dry_run=bool(body.get("dry_run")),
        ))
        if result.ok and result.data.get("written"):
            st.catalog.invalidate()
            invalidate_caches(st)
        payload = {
            "ok": result.ok,
            "added": result.data.get("added", 0),
            "updated": result.data.get("updated", 0),
            "skipped": result.data.get("skipped", 0),
            "stale_marked": result.data.get("stale_marked", 0),
            "summary": result.summary,
        }
        if not result.ok:
            payload["error"] = result.summary
        return self._send(payload, 200 if result.ok else 400)

    def _post_export(self, url, body, st, actor, project):
        collection = body.get("collection") or "messages"
        if collection != "messages":
            from ..ops.export_import import op_export
            from ..ops.types import ExportRequest
            import io
            import zipfile

            result = op_export(st.cfg, ExportRequest(
                locales=self._allowed_locales(list(body.get("locales") or st.cfg.targets)),
                collection=collection,
            ))
            if not result.ok:
                return self._send({
                    "ok": False, "error": result.summary,
                }, 400)
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                for item in result.data.get("files", []):
                    zf.writestr(
                        f"{item['locale']}/{item['path']}",
                        item.get("text") or "",
                    )
            payload = buf.getvalue()
            filename = f"{st.cfg.name}-{collection}.zip"
            return self._send({
                "ok": True,
                "filename": filename,
                "content_type": "application/zip",
                "file_base64": base64.b64encode(payload).decode("ascii"),
                "lines": result.lines,
                "summary": result.summary,
            })
        fmt = str(body.get("format") or "csv").lower()
        screenshots = bool(body.get("screenshots"))
        # Requested locales are narrowed to what this actor may see (a locale-scoped
        # translator must not export other locales by naming them in the body).
        requested = body.get("locales") or list(st.cfg.targets)
        if not isinstance(requested, list):
            requested = [x.strip() for x in str(requested).split(",") if x.strip()]
        locs = self._allowed_locales([str(x) for x in requested])
        if not locs:
            return self._send(err_payload("api_err_no_locales_allowed"), 403)
        namespaces = body.get("namespaces")
        if not namespaces and body.get("namespace"):
            namespaces = [body["namespace"]]
        try:
            payload, ctype, filename, report = render_export(
                st.cfg, st.catalog,
                locales=list(locs),
                namespaces=list(namespaces) if namespaces else None,
                fmt=fmt,
                layout=str(body.get("layout") or "single"),
                only=str(body.get("only") or "all"),
                screenshots=screenshots,
                file_count=body.get("file_count", 1),
                approved_only=bool(body.get("approved_only")),
                xliff_version=str(body.get("xliff_version") or "1.2"),
                bom=bool(body.get("bom")),
                keys=_export_keys(body.get("keys")),
            )
        except ValueError as exc:
            return self._send({"ok": False, "error": str(exc)}, 400)
        lines = format_export_report(report)
        return self._send({
            "ok": True,
            "filename": filename,
            "content_type": ctype,
            "file_base64": base64.b64encode(payload).decode("ascii"),
            "report": report,
            "lines": lines,
            "summary": lines[0] if lines else "exported",
        })

    def _post_save(self, url, body, st, actor, project):
        from .auth import editor_identity

        _validate_scope(st, body["locale"], body["namespace"], write=True)
        denied = _task_scope(st, actor, body)
        if denied:
            return self._send({"ok": False, "error": denied}, 403)
        value = posted_translation(st, body["namespace"], body["key"], body)
        edited_by, edited_by_name = editor_identity(actor)
        result = save(st, body["locale"], body["namespace"],
                      body["key"], value,
                      full_value=body.get("fullValue"),
                      full_key=body.get("fullKey"),
                      provider=body.get("provider"),
                      model=body.get("model"),
                      verified_by=body.get("verified_by") or body.get("verifiedBy"),
                      edited_by=edited_by,
                      edited_by_name=edited_by_name,
                      expected=_seen(body))
        if result.get("conflict"):
            return self._send(result, 409)
        if result.get("ok") and isinstance(value, str):
            from .live import HUB

            # Localization mode (ADR-172): tell open pages, and remember it until the app serves it.
            HUB.record_save(st.cfg.name, body["locale"], body["namespace"], body["key"],
                            result.get("value", value) if isinstance(result.get("value"), str) else value,
                            by=edited_by_name or edited_by or "")
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_preview(self, url, body, st, actor, project):
        from ..render import preview_payload

        text = body.get("text") or ""
        fmt = body.get("format") or "icu"
        locale = body.get("locale") or st.cfg.source_locale
        values = body.get("values") if isinstance(body.get("values"), dict) else None
        mode = body.get("mode")
        try:
            if fmt == "html" and getattr(self, "paranoid_preview", False):
                from ..render.html_preview import preview_html

                html = preview_html(text, locale)
                payload = {
                    "ok": True, "html": html, "source": text,
                    "placeholders": [], "format": fmt,
                }
            else:
                payload = preview_payload(
                    text, locale, fmt, values=values, mode=mode,
                )
                payload["ok"] = True
        except ValueError as exc:
            return self._send({"ok": False, "error": str(exc)}, 400)
        return self._send(payload)

    def _post_collection_file(self, url, body, st, actor, project):
        from .auth import editor_identity, locale_allowed
        from .document_editor import save_collection_section

        name = body.get("collection") or ""
        locale = body.get("locale") or st.cfg.source_locale
        rel = body.get("path") or ""
        if not locale_allowed(actor, str(locale)):  # the default (source) locale is checked too
            return self._send({"ok": False, "error": f"locale {locale} is not allowed for this user"}, 403)
        text = body.get("text")
        if text is None:
            return self._send(err_payload("api_err_text_is_required"), 400)
        section = body.get("section")
        if section is not None:
            try:
                index = int(section)
            except (TypeError, ValueError):
                return self._send(err_payload("api_err_section_must_be_an_integer"), 400)
            edited_by, edited_by_name = editor_identity(actor)
            result = save_collection_section(
                st, name, locale, rel, index, text,
                provider=body.get("provider"),
                edited_by=edited_by,
                edited_by_name=edited_by_name,
                expected=_seen(body),
            )
            return self._send(result, 409 if result.get("conflict") else 200 if result.get("ok") else 400)
        try:
            path = safe_collection_path(st.cfg, name, locale, rel)
            path.parent.mkdir(parents=True, exist_ok=True)
            with project_mutation_lock(st.cfg):
                atomic_write_text(
                    path, text if text.endswith("\n") else text + "\n",
                )
        except ValueError as exc:
            return self._send({"ok": False, "error": str(exc)}, 400)
        return self._send({"ok": True, "path": rel})

    def _post_mark_example(self, url, body, st, actor, project):
        _validate_scope(st, body["locale"], body["namespace"], write=True)
        result = mark_example(
            st, body["locale"], body["namespace"], body["key"],
        )
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_validate_key(self, url, body, st, actor, project):
        _validate_scope(st, body["locale"], body["namespace"], write=True)
        value = posted_translation(st, body["namespace"], body["key"], body)
        result = validate_key(
            st, body["locale"], body["namespace"], body["key"], value,
            full_value=body.get("fullValue"),
        )
        return self._send(result)

    def _post_context(self, url, body, st, actor, project):
        ns = body.get("namespace", "")
        if ns == "__all__":
            return self._send(
                err_payload("api_err_select_a_single_namespace_not_all_namespaces"),
                400,
            )
        if ns and not _SAFE_NAMESPACE.fullmatch(ns):
            return self._send(err_payload("api_err_invalid_namespace"), 400)
        result = save_context(
            st, ns, body["key"],
            note=body.get("note"),
            llm_note=body.get("llmNote"),
            max_chars=body.get("maxChars"),
            screen=body.get("screen"),
            image=body.get("image"),
            tags=body.get("tags"),
        )
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_screenshot_upload(self, url, body, st, actor, project):
        ns = body.get("namespace", "")
        if ns == "__all__":
            return self._send(
                err_payload("api_err_select_a_single_namespace"), 400,
            )
        if ns and not _SAFE_NAMESPACE.fullmatch(ns):
            return self._send(err_payload("api_err_invalid_namespace"), 400)
        key = body.get("key", "")
        screen_id = (body.get("screen") or "").strip() or (
            st.notes.screen(ns, key) if key else ""
        )
        if not screen_id or not _SCREEN_ID.fullmatch(screen_id) or ".." in screen_id:
            return self._send(
                err_payload("api_err_screen_id_must_match_a_za_z0_9_x"),
                400,
            )
        if not st.cfg.context_dir:
            return self._send(err_payload("api_err_no_context_directory_configured"), 400)
        raw_b64 = body.get("data", "")
        try:
            raw = base64.b64decode(raw_b64, validate=True)
        except (ValueError, TypeError):
            return self._send(err_payload("api_err_invalid_image_data"), 400)
        if not raw or len(raw) > 5_000_000:
            return self._send(err_payload("api_err_image_too_large"), 400)
        if not (raw.startswith(_PNG_MAGIC) or raw.startswith(_JPEG_MAGIC)):
            return self._send(err_payload("api_err_image_must_be_png_or_jpeg"), 400)
        ext = ".jpg" if raw.startswith(_JPEG_MAGIC) else ".png"
        # A content hash in the name: a second upload never overwrites an image other keys link to.
        rel = f"screenshots/{screen_id}-{hashlib.sha256(raw).hexdigest()[:8]}{ext}"
        dest = (st.cfg.context_dir / rel).resolve()
        if not is_under_root(dest, st.cfg.context_dir):
            return self._send(err_payload("api_err_forbidden"), 403)
        link = None
        with project_mutation_lock(st.cfg):
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
            if key:
                if not st.notes.image(ns, key):  # vision translation keeps its first image
                    ctx = save_context(st, ns, key, image=rel)
                    if not ctx.get("ok"):
                        return self._send(ctx, 400)
                # A flat catalogue has namespace "": the key alone names the string.
                from ..ops.screenshot_link import attach_screenshot

                who = getattr(getattr(actor, "user", None), "username", None) or actor.kind
                link = attach_screenshot(st.cfg, rel, ns, key, by=str(who))
        return self._send({"ok": True, "image": rel, "screenshot": rel, "link": link})

    def _post_translate_enabled(self, url, body, st, actor, project):
        with project_mutation_lock(st.cfg):
            result = set_translate_enabled(st, bool(body.get("enabled", True)))
            if result.get("ok"):
                new_cfg = load_config(st.cfg.config_path)
                store_state(self.states, project, build_state(new_cfg), self.default_project)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_lock(self, url, body, st, actor, project):
        items = body.get("items")
        if isinstance(items, list) and items:
            return self._post_batch_keys(url, body, st, actor, project, action="lock")
        result = set_locked(
            st, body.get("locale", ""), body.get("namespace", ""), body.get("key", ""),
            locked=bool(body.get("locked")),
        )
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_glossary(self, url, body, st, actor, project):
        from ..projects.context import load_glossary
        from ..projects.glossary_edit import mutate_glossary

        try:
            with project_mutation_lock(st.cfg):
                result = mutate_glossary(
                    st.cfg.glossary_path,
                    domain=str(body.get("domain") or "global"),
                    action=str(body.get("action") or ""),
                    term=str(body.get("term") or ""),
                    kind=str(body.get("kind") or "term"),
                    translations=body.get("translations") if isinstance(body.get("translations"), dict) else None,
                    forbidden=body.get("forbidden") if isinstance(body.get("forbidden"), dict) else None,
                    notes=body.get("notes") if isinstance(body.get("notes"), dict) else None,
                    note=None if "note" not in body else body.get("note"),
                )
        except ValueError as exc:
            return self._send({"ok": False, "error": str(exc)}, 400)
        st.glossary = load_glossary(st.cfg.glossary_path)
        return self._send(result)

    def _post_verify(self, url, body, st, actor, project):
        from .auth import editor_identity

        items = body.get("items")
        if isinstance(items, list) and items:
            return self._post_batch_keys(url, body, st, actor, project, action="verify")
        _validate_scope(st, body["locale"], body["namespace"], write=True)
        denied = _task_scope(st, actor, body)
        if denied:
            return self._send({"ok": False, "error": denied}, 403)
        edited_by, edited_by_name = editor_identity(actor)
        result = verify_key(
            st, body["locale"], body["namespace"], body["key"],
            verify=bool(body.get("verify", True)),
            verified_by=body.get("verified_by") or body.get("verifiedBy"),
            edited_by=edited_by,
            edited_by_name=edited_by_name,
            expected=_seen(body),
        )
        return self._send(result, 409 if result.get("conflict") else 200 if result.get("ok") else 400)

    def _post_batch_keys(self, url, body, st, actor, project, *, action: str):
        """Batch verify/lock for the editor (Wave C)."""
        from .auth import editor_identity, locale_allowed

        items = body.get("items")
        if not isinstance(items, list) or not items:
            return self._send(err_payload("api_err_items_required"), 400)
        if len(items) > 200:
            return self._send(err_payload("api_err_at_most_200_items"), 400)
        edited_by, edited_by_name = editor_identity(actor)
        results = []
        ok_n = 0
        for raw in items:
            if not isinstance(raw, dict):
                results.append(err_payload("api_err_bad_item"))
                continue
            locale = str(raw.get("locale") or body.get("locale") or "")
            namespace = str(raw.get("namespace") or "")
            key = str(raw.get("key") or "")
            if not locale_allowed(actor, locale):
                results.append({"ok": False, "error": f"locale {locale} is not allowed for this user",
                                "namespace": namespace, "key": key})
                continue
            try:
                _validate_scope(st, locale, namespace, write=True)
            except ScopeError as exc:
                results.append({"ok": False, "error": str(exc), "namespace": namespace, "key": key})
                continue
            denied = _task_scope(st, actor, {"locale": locale, "namespace": namespace, "key": key})
            if denied:
                results.append({"ok": False, "error": denied, "namespace": namespace, "key": key})
                continue
            if action == "verify":
                result = verify_key(
                    st, locale, namespace, key,
                    verify=bool(body.get("verify", True)),
                    verified_by=body.get("verified_by") or body.get("verifiedBy"),
                    edited_by=edited_by,
                    edited_by_name=edited_by_name,
                    expected=_seen(raw),
                )
            else:
                result = set_locked(
                    st, locale, namespace, key,
                    locked=bool(body.get("locked", True)),
                )
            if result.get("ok"):
                ok_n += 1
            results.append({**result, "namespace": namespace, "key": key, "locale": locale})
        return self._send({"ok": ok_n == len(results), "done": ok_n, "total": len(results), "results": results})

    def _post_revert(self, url, body, st, actor, project):
        from .auth import editor_identity

        _validate_scope(st, body["locale"], body["namespace"], write=True)
        denied = _task_scope(st, actor, body)
        if denied:
            return self._send({"ok": False, "error": denied}, 403)
        edited_by, edited_by_name = editor_identity(actor)
        result = revert_key(
            st, body["locale"], body["namespace"], body["key"],
            to_text=body.get("value") or body.get("prev") or "",
            edited_by=edited_by,
            edited_by_name=edited_by_name,
        )
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_projects_add(self, url, body, st, actor, project):
        """Add a project folder from the sidebar (ADR-167, Admin)."""
        from .projects_add import add_project

        result = add_project(body)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_projects_pack(self, url, body, st, actor, project):
        """Download one project or all of them as a .llmpack (ADR-174, Admin)."""
        from .projects_pack import pack_download

        result = pack_download(body)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_projects_restore(self, url, body, st, actor, project):
        """Restore a .llmpack from a path on this machine: preview, then confirm (Admin)."""
        from .projects_pack import restore_pack

        result = restore_pack(body)
        if result.get("ok") and not result.get("preview"):
            self._forget_states([p["name"] for p in result["projects"]])
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_projects_relocate(self, url, body, st, actor, project):
        from .projects_pack import relocate

        result = relocate(body)
        if result.get("ok"):
            self._forget_states([str(result["name"])])
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_agent_reject(self, url, body, st, actor, project):
        """Reject a batch of agent edits from the Home inbox (ADR-164)."""
        from .auth import editor_identity
        from .supervise import reject_agent_edits

        locale = str(body.get("locale") or "")
        keys = [k for k in (body.get("keys") or []) if isinstance(k, dict)]
        for item in keys:
            _validate_scope(st, locale, str(item.get("namespace", "")), write=True)
            denied = _task_scope(st, actor, {"locale": locale, **item})
            if denied:
                return self._send({"ok": False, "error": denied}, 403)
        edited_by, edited_by_name = editor_identity(actor)
        return self._send(reject_agent_edits(
            st, locale, keys, edited_by=edited_by, edited_by_name=edited_by_name,
        ))

    def _post_import(self, url, body, st, actor, project):
        fmt = (body.get("format") or "csv").lower()
        locs = body.get("locales")
        if not locs and not actor.is_admin:
            locs = self._allowed_locales(list(st.cfg.targets))
        dry = bool(body.get("dry_run"))
        text = body.get("csv") or body.get("xliff") or body.get("json") or body.get("data") or ""
        suffix = {"xliff": ".xliff", "json": ".json"}.get(fmt, ".csv")
        docs = [(f"upload{suffix}", text)] if text else []
        if body.get("xlsx_base64"):
            import base64

            from ..catalog.import_formats import explode_import_file

            try:
                raw = base64.b64decode(body["xlsx_base64"], validate=True)
            except (ValueError, TypeError):
                return self._send(err_payload("api_err_could_not_read_the_xlsx_bytes"), 400)
            if len(raw) > 8 * 1024 * 1024:
                return self._send(err_payload("api_err_file_exceeds_8_mib"), 400)
            docs, error = explode_import_file(str(body.get("filename") or "upload.xlsx"), raw=raw)
            if error:
                return self._send({"ok": False, "structural": error, "error": error}, 400)
        # The same lock as the CLI: an import must not interleave with a run or a save.
        with nullcontext() if dry else project_mutation_lock(st.cfg):
            result = import_documents(
                st.cfg, st.catalog, docs,
                locales=locs, dry_run=dry,
                model=str(body.get("model") or "import"),
                fmt=fmt if fmt in {"csv", "xliff", "json"} else None,
            )
        if not dry and result.get("accepted"):
            refresh_sidecars_from_disk(st, bust_catalog=True)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_settings(self, url, body, st, actor, project):
        from ..projects.config import load_config

        from .settings import save_settings

        frozen = body.get("frozen") if "frozen" in body else None
        asap = body.get("asap") if "asap" in body else None
        overlay = body.get("overlay_edit") if "overlay_edit" in body else None
        matrix = body.get("permission_matrix") if "permission_matrix" in body else None
        fallbacks = body.get("fallbacks") if "fallbacks" in body else None
        quality = body.get("quality") if "quality" in body else None
        providers = body.get("providers") if "providers" in body else None
        assignments = (
            body.get("locale_assignments")
            if "locale_assignments" in body else None
        )
        # Pages also send ``project`` as the selected project's *name* (a string, like every other POST); only a
        # table is a [project] settings patch. The name made every Settings save fail with "project must be an object".
        project_patch = body.get("project") if isinstance(body.get("project"), dict) else None
        with project_mutation_lock(st.cfg):
            result = save_settings(
                st.cfg,
                frozen=frozen,
                asap=asap,
                overlay_edit=overlay,
                permission_matrix=matrix,
                reset_permissions=bool(body.get("reset_permissions")),
                fallbacks=fallbacks,
                quality=quality,
                providers=providers,
                locale_assignments=assignments,
                project=project_patch,
                allow_model_writes=bool(body.get("allow_model_writes")),
            )
        if result.get("ok") and st.cfg.config_path is not None:
            try:
                written = st.cfg.config_path.resolve()
                new_cfg = load_config(st.cfg.config_path)
                for name, state in list(self.states.items()):
                    cfg_path = getattr(state.cfg, "config_path", None)
                    if name != project and cfg_path is not None and cfg_path.resolve() == written:
                        store_state(self.states, name, build_state(load_config(cfg_path)), self.default_project)
                store_state(self.states, project, build_state(new_cfg), self.default_project)
            except Exception as exc:  # noqa: BLE001
                return self._send({"ok": False, "error": str(exc)}, 400)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_project_config(self, url, body, st, actor, project):

        from .project_config import save_project_config

        with project_mutation_lock(st.cfg):
            result = save_project_config(
                st.cfg,
                family=body.get("family") if "family" in body else None,
                locale_families=(
                    body.get("locale_families")
                    if "locale_families" in body else None
                ),
                glossary=body.get("glossary") if "glossary" in body else None,
                glossary_domains=(
                    body.get("glossary_domains")
                    if "glossary_domains" in body else None
                ),
                glossary_shared=(
                    body.get("glossary_shared")
                    if "glossary_shared" in body else None
                ),
                tm_shared=body.get("tm_shared") if "tm_shared" in body else None,
                tm_write=body.get("tm_write") if "tm_write" in body else None,
                **{
                    key: body[key] for key in (
                        "display_name", "description", "audience", "tone", "domain",
                        "localize", "glossary_conflict", "locale_notes",
                        "models", "bridge", "pivots", "source_locale", "scan",
                    ) if key in body
                },
            )
        return self._reload_after_save(st, project, result)

    def _reload_after_save(self, st, project, result):
        """After a config save: reload the project's state from disk, then answer with the save result.

        A reload failure (a stale server missing newly allowed fields, a TOML the loader rejects) is reported as 400.
        """
        from ..projects.config import load_config

        if result.get("ok") and st.cfg.config_path is not None:
            try:
                store_state(self.states, project, build_state(load_config(st.cfg.config_path)), self.default_project)
            except Exception as exc:  # noqa: BLE001
                return self._send({"ok": False, "error": str(exc)}, 400)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_web_token(self, url, body, st, actor, project):
        token = rotate_web_token(type(self), st.cfg)
        return self._send({"token": token})

    def _post_review_tickets(self, url, body, st, actor, project):
        from .review import create_review_ticket

        result = create_review_ticket(
            st.cfg,
            locale=str(body.get("locale") or ""),
            namespace=str(body.get("namespace") or ""),
            key=str(body.get("key") or ""),
            reason=str(body.get("reason") or ""),
            assignee=body.get("assignee"),
            description=body.get("description"),
            author=_session_author(actor, body.get("author")),
            title=body.get("title"),
            scores=st.scores_store(),
        )
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_add_locale(self, url, body, st, actor, project):
        if not isinstance(body.get("locale"), str) or not _SAFE_COMPONENT.fullmatch(body["locale"]):
            return self._send(err_payload("api_err_invalid_locale"), 400)
        result = add_locale(st, body["locale"], body.get("model"))
        if result.get("ok"):
            try:
                new_cfg = load_config(st.cfg.config_path)
                store_state(self.states, project, build_state(new_cfg), self.default_project)
            except Exception as exc:  # noqa: BLE001
                # TOML was already patched; surface parse/reload failures
                # (e.g. stale web process missing newly allowed fields).
                return self._send(
                    err_payload(
                        "api_err_x_x_locale_may_already_be_in_the_toml_restart_ll",
                        name=f"{type(exc).__name__}: {exc}",
                    ),
                    500,
                )
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_remove_locale(self, url, body, st, actor, project):
        from ..ops.remove_locale import remove_locale as drop_locale
        from ..projects.config import load_config as _load_cfg

        if not isinstance(body.get("locale"), str) or not _SAFE_COMPONENT.fullmatch(body["locale"]):
            return self._send(err_payload("api_err_invalid_locale"), 400)
        result = drop_locale(st.cfg, body["locale"])
        if result.get("ok") and st.cfg.config_path is not None:
            try:
                new_cfg = _load_cfg(st.cfg.config_path)
                store_state(self.states, project, build_state(new_cfg), self.default_project)
            except Exception as exc:  # noqa: BLE001
                return self._send({"ok": False, "error": str(exc)}, 500)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_tm_import(self, url, body, st, actor, project):
        import base64

        from ..ops.tm import op_tm_import
        from ..ops.types import TmImportRequest

        raw = body.get("tmx_base64") or body.get("tmx") or ""
        xml = raw
        if body.get("tmx_base64"):
            try:
                xml = base64.b64decode(raw).decode("utf-8")
            except (ValueError, UnicodeDecodeError) as exc:
                return self._send(err_payload("api_err_invalid_tmx_x", name=exc), 400)
        req = TmImportRequest(
            locale=str(body.get("locale") or ""),
            tmx=xml or None,
            conflict=str(body.get("conflict") or "skip"),
            dry_run=bool(body.get("dry_run")),
        )
        if req.dry_run:
            result = op_tm_import(st.cfg, req)
        else:
            with project_mutation_lock(st.cfg):
                result = op_tm_import(st.cfg, req)
        return self._send(result.to_dict(), 200 if result.ok else 400)

    def _post_retranslate(self, url, body, st, actor, project):
        project_name = body.get("project", self.default_project)
        st = self._state(project_name)
        from ..ops.request_reader import FieldError, read_body

        try:
            body = read_body("translate", body)
        except FieldError as exc:
            return self._send({"ok": False, "error": str(exc)}, 400)
        locales = body.get("locales")
        if not locales and body.get("locale"):
            locales = [body["locale"]]
        if not locales and not actor.is_admin:
            # No locale means "all": for a restricted user that is all of theirs.
            locales = self._allowed_locales(list(st.cfg.targets))
            if not locales:
                return self._send({"ok": False, "error": "no locale is allowed for this user"}, 403)
        if locales:
            for locale in locales:
                _validate_scope(st, locale, "", write=True, allow_empty_namespace=True)
        result = dispatch_op(st.cfg, "translate", {
            "locales": locales,
            "force": bool(body.get("force")),
            "dry_run": bool(body.get("dry_run")),
            "submit": bool(body.get("submit")),
            "confirm": True,
        }, actor_role=actor.role)
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_mark_intentional(self, url, body, st, actor, project):
        locale = body["locale"]
        namespace = body["namespace"]
        key = body["key"]
        _validate_scope(st, locale, namespace, write=True)
        unmark = bool(body.get("unmark", False))
        source = st.catalog.load(st.cfg.source_locale, namespace)
        if key not in source:
            return self._send(err_payload("api_err_x_not_in_source", name=key), 400)
        # Write only this key (the source value when the target lacks it);
        # merge_for_write would fill every other missing key with source text.
        with web_write(st):
            old_bucket = _coverage_bucket(st, locale, namespace, key)
            existing = st.catalog.load(locale, namespace)
            if key not in existing:
                merged = dict(existing)
                merged[key] = source[key]
                st.catalog.save(locale, namespace, merged)
            if st.store is not None:
                new_status = "untranslated" if unmark else "intentional"
                prev = st.store.entry(locale, namespace, key)
                if prev:
                    entry = dict(prev)
                    entry["status"] = new_status
                else:
                    entry = make_entry(source[key], "", status=new_status)
                st.store.record(locale, namespace, key, entry)
                st.store.save(locale)
            patch_caches_after_save(st, locale, namespace, key, old_bucket=old_bucket)
        return self._send({"ok": True})

    def _post_reload(self, url, body, st, actor, project):
        reloaded = []
        errors = []
        for name, app_st in list(self.states.items()):
            try:
                new_cfg = load_config(app_st.cfg.config_path)
                store_state(self.states, name, build_state(new_cfg), self.default_project)
                reloaded.append(name)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{name}: {exc}")
        return self._send({
            "ok": not errors,
            "reloaded": reloaded,
            "errors": errors,
        })

    def _post_save_ui_locale(self, url, body, st, actor, project):
        from .translator import save_web_ui_string

        result = save_web_ui_string(
            body.get("locale", ""),
            body.get("key", ""),
            body.get("value", ""),
            state_root=st.cfg.state_root(),
        )
        return self._send(result, 200 if result.get("ok") else 400)

    def _post_resolve(self, url, body, st, actor, project):
        from .translator import resolve_text

        bundle_mode = body.get("mode", "project")
        locale = body.get("locale", "en")
        st = None if bundle_mode == "web-ui" else self._state(project)
        return self._send(resolve_text(
            st, locale, body.get("text", ""),
            hint_ns=body.get("namespace", ""),
            hint_key=body.get("key", ""),
        ))

    def _post_flag(self, url, body, st, actor, project):
        from .translator import flag_key

        _validate_scope(st, body["locale"], body["namespace"], write=True)
        result = flag_key(
            st, body["locale"], body["namespace"], body["key"],
            reason=body.get("reason", "flagged from translator overlay"),
        )
        return self._send(result, 200 if result.get("ok") else 400)
