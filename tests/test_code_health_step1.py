"""Step 1 of the 2026-12-22 code health plan: lost data, paid cloud, people's work, access, quiet failures.

Each group failed on 0.6.11 (a few boundary cases passed there too). The letter and number name the finding in
``plan/code-health-review-2026-12-22.md``.
"""

from __future__ import annotations

import json
import subprocess
import threading
import tomllib
from dataclasses import fields
from pathlib import Path
from types import SimpleNamespace

import pytest

from llm_localizator.catalog import StateStore, make_entry
from llm_localizator.catalog.budget import BudgetStore
from llm_localizator.catalog.state import needs_translation
from llm_localizator.cli.main import build_parser, main
from llm_localizator.ops.dispatch import dispatch_op
from llm_localizator.projects.config import ConfigError, ProviderConfig, load_config
from llm_localizator.providers import NullProvider, project_provider, score_provider_for
from llm_localizator.providers.base import CompletionRequest, ProviderError
from llm_localizator.web.post_policy import POST_POLICY

from .conftest import setup_project
from .test_w08 import _request, auth_server  # noqa: F401  (fixture re-export)
from .test_web_authz import _owner, _session


def _toml(root: Path, extra: str = "", *, name: str = "demo", provider: str = 'kind = "ollama"',
          targets: str = '["pl"]') -> Path:
    path = root / ".llm-localize.toml"
    path.write_text(
        f'[project]\nname = "{name}"\nsource_locale = "en"\n\n'
        '[catalog]\nformat = "json-nested"\npath = "messages/{locale}/{namespace}.json"\n\n'
        f"[locales]\ntargets = {targets}\n\n[provider]\n{provider}\n\n{extra}\n", encoding="utf-8")
    return path


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd,
                          check=True, capture_output=True, text=True).stdout


def _record(cfg, locale: str, key: str, source: str, status: str = "machine", **extra) -> None:
    store = StateStore(cfg.state_dir)
    store.record(locale, "app", key, {**make_entry(source, "m", status, provider="ollama"), **extra})
    store.save(locale)


# --- deletes or loses data ------------------------------------------------


@pytest.mark.parametrize("name", [".", "/outside", "feature/", "a//b", ".hidden", "a/./b"])
def test_a1_branch_name_must_be_a_folder_below_branches(tmp_path, make_config, name) -> None:
    from llm_localizator.projects import branches

    setup_project(tmp_path, {"a": "A"})
    _git(tmp_path, "init", "-q")
    out = branches.track_branch(make_config(tmp_path), name)
    assert not out.get("ok") and "name" in str(out.get("error")).lower(), out


def test_a1_deleting_an_old_bad_name_removes_no_folder(tmp_path, make_config) -> None:
    from llm_localizator.projects import branches

    setup_project(tmp_path, {"a": "A"})
    cfg = make_config(tmp_path)
    reg = branches.BranchRegistry(cfg.state_root())
    keep = reg.branch_dir("good") / "work.json"
    keep.parent.mkdir(parents=True)
    keep.write_text("{}", encoding="utf-8")
    reg.save({"active": None, "branches": {".": {"base": "main"}, "good": {"base": "main"}}})
    branches.delete_branch(cfg, ".", confirm=True)
    assert keep.is_file()


def test_a15_parallel_registrations_are_all_kept(tmp_path, monkeypatch) -> None:
    from llm_localizator.projects import registry

    monkeypatch.setenv("LLM_LOCALIZE_HOME", str(tmp_path / "home"))
    roots = []
    for i in range(12):
        root = tmp_path / f"p{i}"
        root.mkdir()
        _toml(root, name=f"p{i}")
        roots.append(root)
    gate = threading.Barrier(12)
    errors: list[Exception] = []

    def add(i: int) -> None:
        gate.wait()
        try:
            registry.register_project(f"p{i}", roots[i])
        except Exception as exc:  # noqa: BLE001 - reported below
            errors.append(exc)

    threads = [threading.Thread(target=add, args=(i,)) for i in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors
    assert set(registry.load_registry()) == {f"p{i}" for i in range(12)}


def test_b12_project_name_cannot_leave_the_data_folder(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LLM_LOCALIZE_HOME", str(tmp_path / "home"))
    with pytest.raises(ConfigError, match="folder name"):
        load_config(_toml(tmp_path, name="../../outside"))


def test_o7_letters_that_change_length_do_not_shift_the_replacement(project_root, make_config) -> None:
    setup_project(project_root, {"a": "x"}, existing={"a": "İİİ konto otwarte"})
    out = dispatch_op(make_config(project_root), "find-replace",
                      {"locale": "pl", "find": "konto", "replace": "profil"}, actor_role="Admin")
    assert [r["after"] for r in out["data"]["rows"]] == ["İİİ profil otwarte"]


@pytest.mark.parametrize("code,state", [(0, "done"), (1, "failed"), (3, "failed"), (2, "pending"), (64, "pending"),
                                        (-1073741510, "pending")])
def test_c15_only_a_clear_answer_settles_a_job(code, state, monkeypatch) -> None:
    from llm_localizator.projects import taskqueue

    monkeypatch.setattr(taskqueue, "_tq_command", lambda: ["tq"])  # also where tq is not installed
    got = taskqueue.task_state(["t1"], runner=lambda cmd, **_k: SimpleNamespace(returncode=code, stdout="", stderr=""))
    assert got == state


def test_c15_the_reservation_follows_a_one_run_model() -> None:
    from llm_localizator.projects.taskqueue import MODEL_VRAM_GIB, VRAM_HEADROOM_GIB, generate_blueprint

    from .projects.test_blueprint_golden import _local

    big = max(MODEL_VRAM_GIB, key=MODEL_VRAM_GIB.get)
    text = generate_blueprint(_local(), "review", task_id="one_off", extra_args={"--model": big})
    assert f"gpu_vram_gib: {round(MODEL_VRAM_GIB[big] + VRAM_HEADROOM_GIB, 1)}" in text
    # A model nobody measured still queues, sized like the project's own model.
    assert "gpu_vram_gib" in generate_blueprint(_local(), "review", task_id="x", extra_args={"--model": "new:1b"})


def test_o4_push_strings_keeps_a_key_saved_at_the_same_moment(tmp_path, monkeypatch) -> None:
    from contextlib import contextmanager

    from llm_localizator.ops import push_strings as mod

    setup_project(tmp_path, {"a": "A"})
    cfg = load_config(_toml(tmp_path))
    en = tmp_path / "messages" / "en" / "app.json"

    @contextmanager
    def late_lock(_cfg):
        # Another person's save finishes while this one waits for the lock.
        en.write_text(json.dumps({"a": "A", "theirs": "T"}), encoding="utf-8")
        yield

    monkeypatch.setattr(mod, "project_mutation_lock", late_lock)
    assert mod.op_push_strings(cfg, mod.PushStringsRequest(namespace="app", strings={"mine": "M"})).ok
    assert json.loads(en.read_text(encoding="utf-8")) == {"a": "A", "theirs": "T", "mine": "M"}


# --- paid cloud and privacy -----------------------------------------------


@pytest.mark.parametrize("extra", [
    '[privacy]\nallow_cloud = "false"', '[privacy]\nlocal_only = "no"', '[tasks]\ncontribute_in_tasks_only = "off"',
    "[budget]\nmonthly_usd = nan", "[budget]\nmonthly_usd = true", '[git_host]\nenabled = "false"',
    '[translate]\nenabled = "false"', "[translate]\nbatch_size = 2.5", '[web]\naccounts = "false"',
])
def test_b3_wrong_setting_types_are_errors(tmp_path, extra) -> None:
    with pytest.raises(ConfigError):
        load_config(_toml(tmp_path, extra))


def test_b1_cloud_project_without_a_budget_is_refused(tmp_path) -> None:
    cfg = load_config(_toml(tmp_path, "[privacy]\nallow_cloud = true", provider='kind = "openai"'))
    with pytest.raises(ProviderError, match="monthly_usd"):
        project_provider(cfg)


def test_b1_cloud_kind_on_this_computer_needs_no_budget(tmp_path) -> None:
    cfg = load_config(_toml(tmp_path, "[privacy]\nallow_cloud = true",
                            provider='kind = "openai"\nurl = "http://localhost:1234/v1"'))
    assert project_provider(cfg) is not None


def test_b1_used_up_budget_refuses_when_nothing_local_is_left(tmp_path, make_config) -> None:
    from llm_localizator.catalog.cloud_cost import cloud_run_decision

    setup_project(tmp_path, {"hello": "Hello"})
    cfg = make_config(tmp_path, allow_cloud=True, budget_monthly_usd=1.0, budget_mode="dynamic",
                      provider=ProviderConfig(kind="anthropic"))
    BudgetStore(cfg.budget_root()).record(2.0, locale="pl", model="claude-haiku-5-5")
    out = cloud_run_decision(cfg, ["pl"], {"pl": ["Hello"]}, named_keys=None, batch_size=1, enforce_keys=False,
                             take_hold=False)
    assert out.refuse


def test_b2_a_running_translation_stops_at_the_next_batch(tmp_path, make_config, make_catalog) -> None:
    from llm_localizator.pipeline.translate import run_translation

    setup_project(tmp_path, {"one": "First text", "two": "Second text"})
    cfg = make_config(tmp_path, allow_cloud=True, budget_monthly_usd=5.0, budget_mode="dynamic",
                      provider=ProviderConfig(kind="anthropic"),
                      translate_batch_size=1, translate_cloud_batch_size=1)
    calls: list = []

    def answer(request):
        calls.append(request)
        BudgetStore(cfg.budget_root()).record(9.0, locale="pl", model="claude-haiku-5-5")
        return "Tekst"

    provider = NullProvider(handler=answer)
    provider.kind = "anthropic"
    run_translation(cfg, make_catalog(cfg), provider, locales=["pl"], ignore_min_keys=True, batch_size=1)
    assert len(calls) == 1
    saved = json.loads((tmp_path / "messages" / "pl" / "app.json").read_text(encoding="utf-8"))
    assert list(saved.values()).count("Tekst") == 1  # what was paid for is kept; the rest waits


def test_b4_an_address_belongs_to_its_own_kind(tmp_path) -> None:
    cfg = load_config(_toml(
        tmp_path, '[locales.providers]\npl = "deepseek"\n\n[privacy]\nallow_cloud = true\n\n'
        '[budget]\nmonthly_usd = 5\n\n[quality]\nscore_provider = "deepseek"',
        provider='kind = "openai"\nurl = "https://openai.example/v1"'))
    assert "openai.example" not in (cfg.provider_config_for("pl").url or "")
    assert "openai.example" not in str(getattr(score_provider_for(cfg), "url", ""))


def test_b5_a_custom_address_never_uses_openais_batch_service(monkeypatch) -> None:
    from llm_localizator.providers import openai_compat as mod

    seen: list[str] = []

    def fake(req, _timeout, _kind):
        seen.append(req.full_url)
        return {"choices": [{"message": {"content": "ok"}}], "usage": {}}

    monkeypatch.setattr(mod, "urlopen_json", fake)
    provider = mod.OpenAICompatibleProvider(kind="openai", url="https://eu.example/v1", api_key="k",
                                              env_var="X_KEY", default_model="gpt-4o-mini")
    ask = [CompletionRequest(prompt=p, system="s", model="gpt-4o-mini", custom_id=p) for p in ("a", "b")]
    assert provider.complete_many(ask) == ["ok", "ok"]
    assert seen and all(url.startswith("https://eu.example/") for url in seen)


def test_b6_a_run_sees_its_own_reservation_as_free(tmp_path, make_config, monkeypatch) -> None:
    from llm_localizator.ops import cloud_gate

    cfg = make_config(tmp_path, budget_monthly_usd=5.0)
    store = BudgetStore(cfg.budget_root())
    hold = store.reserve(3.0, cap_usd=5.0)
    monkeypatch.setattr(cloud_gate, "cloud_gate", lambda *_a, **_k: (None, hold))
    with cloud_gate.cloud_session(cfg, "improve", locales=["pl"]):
        assert store.remaining(5.0) == pytest.approx(5.0)


# --- overwrites people's work ---------------------------------------------


def test_a5_an_icu_retry_is_checked_before_it_is_saved(tmp_path, make_config, make_catalog, monkeypatch) -> None:
    from llm_localizator.pipeline import translate_items, translate_process
    from llm_localizator.pipeline.translate import run_translation

    source = "{count, plural, one {# file} other {# files}} in {folder}"
    setup_project(tmp_path, {"files": source})
    cfg = make_config(tmp_path)
    broken = "pliki bez zmiennych"
    monkeypatch.setattr(translate_process, "uses_icu", lambda *_a: True)
    monkeypatch.setattr(translate_process, "needs_icu_decomposition", lambda *_a: True)
    monkeypatch.setattr(translate_items, "_translate_icu_message", lambda *_a, **_k: broken)
    run_translation(cfg, make_catalog(cfg), NullProvider(handler=lambda _r: broken), locales=["pl"],
                    ignore_min_keys=True)
    path = tmp_path / "messages" / "pl" / "app.json"
    assert not path.exists() or broken not in path.read_text(encoding="utf-8")


def test_a8_a_text_locked_during_the_run_is_not_written() -> None:
    from llm_localizator.pipeline.checkpoint import accept_allowed

    entry = {**make_entry("Old", "m"), "locked": True}
    assert not accept_allowed("New", entry)
    assert not accept_allowed("New", entry, force=True)


@pytest.mark.parametrize("held", [{"locked": True}, {"status": "human"}, {"verified_by": "ann", "verified_at": "2026-01-01"}])
def test_o5_an_agent_cannot_replace_a_persons_text(tmp_path, make_config, held) -> None:
    from llm_localizator.ops.set_translation import op_set

    setup_project(tmp_path, {"a": "Account"}, existing={"a": "Konto"})
    cfg = make_config(tmp_path)
    _record(cfg, "pl", "a", "Account", **{"status": "machine", **held})
    res = op_set(cfg, locale="pl", key="app.a", text="Rachunek")
    assert not res.ok and res.data["reason"] == "protected"
    assert op_set(cfg, locale="pl", key="app.a", text="Rachunek", force=True).ok


# --- does more than asked -------------------------------------------------

#: Request fields that are not options of the job itself: how to run it, or already turned into others.
_NOT_FORWARDED = {"submit", "inline", "dry_run", "tags", "namespaces"}
_VALUES = {
    "locales": ["pl"], "namespace": "app", "namespaces": ["app"], "model": "llama3.2", "keys": ["app.a"],
    "batch_size": 3, "limit": 7, "include_rejected": True, "instruction": "shorter", "stale_only": True,
    "below_score": 0.4, "doc": "intro", "force": True, "multi_sample": 2, "only_missing": True, "sync": True,
    "pre_translate": True, "icu_only": True, "plain_only": True, "engine": "local-4gb",
}
#: Not in this table on purpose: need a file or a flag store (own tests), or run only in this process.
_OWN_TESTS = {"collection", "manifest", "preview", "flagged", "sample", "doc_dir", "bypass_min_keys"}


@pytest.mark.parametrize("job", ["translate", "improve", "review", "rescore", "documents"])
def test_o1_every_request_option_reaches_the_queued_job(tmp_path, make_config, monkeypatch, job) -> None:
    from llm_localizator.ops import documents, enqueue, types
    from llm_localizator.projects import taskqueue

    setup_project(tmp_path, {"a": "A"}, existing={"a": "B"})
    (tmp_path / "docs" / "en").mkdir(parents=True)
    for doc in ("intro", "other"):
        (tmp_path / "docs" / "en" / f"{doc}.md").write_text("# T\n", encoding="utf-8")
    cfg = make_config(tmp_path, documents_dir=tmp_path / "docs")
    sent: list[dict] = []

    def submit(_cfg, _job, overrides=None, **_k):
        sent.append(dict(overrides or {}))
        return taskqueue.SubmitOutcome(exit_code=0, message="queued")

    monkeypatch.setattr(documents, "submit", submit)
    monkeypatch.setattr(enqueue, "submit", submit)
    monkeypatch.setattr(enqueue, "submit_locales", lambda c, locs, j, ov: submit(c, j, {**(ov or {}), "--locales": ",".join(locs)}))
    for mod in ("translate", "improve", "review", "rescore", "documents"):
        monkeypatch.setattr(f"llm_localizator.ops.{mod}.tq_available", lambda: True)
    cls = getattr(types, f"{job.capitalize()}Request")
    op = getattr(__import__(f"llm_localizator.ops.{job}", fromlist=["x"]), f"op_{job}")
    names = {f.name for f in fields(cls)}
    unknown = names - set(_VALUES) - _NOT_FORWARDED - _OWN_TESTS
    assert not unknown, f"new option(s) of {job}: forward them to the queue and add them here: {unknown}"
    parser = build_parser()
    for name in sorted(names - _NOT_FORWARDED - _OWN_TESTS):
        sent.clear()
        res = op(cfg, cls(**{"submit": True, name: _VALUES[name]}))
        assert res.ok, (name, res.summary)
        flag = f"--{name.replace('_', '-')}"
        assert sent and all(flag in ov for ov in sent), f"{job}: {name} is lost: {sent}"
        argv = [f"run-{job}"]
        for key, value in sent[0].items():
            argv += [key] if value == "true" else [f"{key}={value}"]
        parser.parse_args(argv)  # the worker understands what it is given


def test_o1_review_of_two_sections_queues_only_these(tmp_path, make_config, monkeypatch) -> None:
    from llm_localizator.ops import enqueue, review
    from llm_localizator.ops.types import ReviewRequest
    from llm_localizator.projects.taskqueue import SubmitOutcome

    setup_project(tmp_path, {"a": "A"})
    sent: list = []
    monkeypatch.setattr(review, "tq_available", lambda: True)
    monkeypatch.setattr(enqueue, "submit", lambda c, j, ov: sent.append(ov) or SubmitOutcome(exit_code=0, message=""))
    review.op_review(make_config(tmp_path), ReviewRequest(namespaces=["app", "admin"], submit=True))
    assert "app" in str(sent) and "admin" in str(sent)


def test_o12_sync_dry_run_starts_no_job(tmp_path, monkeypatch) -> None:
    from llm_localizator.cli import cmd_sync

    setup_project(tmp_path, {"a": "A"})
    path = _toml(tmp_path)
    monkeypatch.setattr(cmd_sync, "submit", lambda *_a, **_k: pytest.fail("a dry run queued a job"))
    assert main(["sync", "--config", str(path), "--dry-run"]) == 0


def test_o12_apply_reports_a_failed_submit(tmp_path, make_config, monkeypatch) -> None:
    from llm_localizator.ops.apply import enqueue_translate_task
    from llm_localizator.projects import taskqueue

    monkeypatch.setattr(taskqueue, "tq_available", lambda: True)
    monkeypatch.setattr(taskqueue, "submit", lambda *_a, **_k: taskqueue.SubmitOutcome(exit_code=1, message="no"))
    assert enqueue_translate_task(make_config(tmp_path)) is False


def test_b9_a_person_without_languages_starts_nothing(auth_server) -> None:
    port, cfg = auth_server
    _owner(port)
    sess = _session(cfg, "tr", "Translator", [])
    status, payload, _ = _request(port, "/api/ops/validate", method="POST", body={}, session=sess)
    assert status == 403, payload


def test_b9_a_limited_person_gets_only_their_languages(auth_server, monkeypatch) -> None:
    from llm_localizator.web import handlers_ops

    port, cfg = auth_server
    _owner(port)
    sess = _session(cfg, "sup", "Supervisor", ["pl"])
    seen: list = []
    monkeypatch.setattr(handlers_ops, "dispatch_op",
                        lambda _c, _cmd, body, **_k: seen.append(body.get("locales")) or {"ok": True}, raising=False)
    monkeypatch.setattr("llm_localizator.ops.dispatch_op",
                        lambda _c, _cmd, body, **_k: seen.append(body.get("locales")) or {"ok": True})
    status, payload, _ = _request(port, "/api/ops/capture-screens", method="POST", body={}, session=sess)
    assert status == 403 or seen == [["pl"]], (status, payload, seen)


def test_d5_the_section_filter_limits_clear_and_replace(auth_server) -> None:
    port, cfg = auth_server
    for ns in ("admin", "admin/users"):
        for loc, text in (("en", "Hello"), ("pl", "Cześć")):
            path = cfg.root / "messages" / loc / f"{ns}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"k": text}), encoding="utf-8")
    body = {"locale": "pl", "find": "Cześć", "replace": "Hej", "namespace": "", "nsPrefix": "admin"}
    status, out, _ = _request(port, "/api/ops/find-replace", method="POST", body=body)
    assert status == 200, out
    assert {r["namespace"] for r in out["data"]["rows"]} == {"admin", "admin/users"}
    status, out, _ = _request(port, "/api/ops/find-replace", method="POST", body={**body, "nsPrefix": "nothing"})
    assert status == 400, out


def test_d5_bulk_clear_takes_several_sections(tmp_path, make_config) -> None:
    from llm_localizator.ops.bulk_clear import op_bulk_clear
    from llm_localizator.ops.types import BulkClearRequest

    for ns in ("app", "admin"):
        for loc, text in (("en", "New"), ("pl", "Stary")):
            path = tmp_path / "messages" / loc / f"{ns}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"k": text}), encoding="utf-8")
    cfg = make_config(tmp_path)
    store = StateStore(cfg.state_dir)
    for ns in ("app", "admin"):
        store.record("pl", ns, "k", make_entry("Old", "m", provider="ollama"))
    store.save("pl")
    res = op_bulk_clear(cfg, BulkClearRequest(locale="pl", namespaces=["admin"], stale_to_source=True))
    assert res.data["count"] == 1 and "admin.k" in res.lines[0]


# --- access and settings --------------------------------------------------


def test_b10_source_text_needs_the_source_language(auth_server) -> None:
    port, cfg = auth_server
    _owner(port)
    body = {"namespace": "app", "key": "greet", "value": "Hi"}
    limited = _session(cfg, "tr", "Translator", ["pl"])
    status, payload, _ = _request(port, "/api/live/save-source", method="POST", body=body, session=limited)
    assert status == 403, payload
    allowed = _session(cfg, "ed", "Translator", ["pl", "en"])
    status, payload, _ = _request(port, "/api/live/save-source", method="POST", body=body, session=allowed)
    assert status == 200, payload


def test_b11_the_translate_switch_changes_its_own_setting(tmp_path) -> None:
    from llm_localizator.web import build_state
    from llm_localizator.web.key_edits import set_translate_enabled

    setup_project(tmp_path, {"a": "A"})
    path = _toml(tmp_path, '[git_host]\nenabled = true  # keep me\nkind = "github"\n\n[translate]\nmin_keys = 5')
    set_translate_enabled(build_state(load_config(path)), False)
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    assert data["git_host"]["enabled"] is True and data["translate"] == {"min_keys": 5, "enabled": False}
    assert "# keep me" in path.read_text(encoding="utf-8")


def test_b13_the_last_admin_stays_admin(tmp_path) -> None:
    from llm_localizator.projects.accounts import AccountStore

    store = AccountStore(tmp_path)
    store.register("owner", "password1")
    owner = store.list_users()[0]
    assert not store.set_role(owner.id, role="Translator", locales=["pl"])["ok"]
    assert not store.deny(owner.id)["ok"]
    assert store.list_users()[0].role == "Admin"
    store.register("second", "password1")
    second = next(u for u in store.list_users() if u.username == "second")
    assert store.set_role(second.id, role="Admin", locales=[])["ok"]
    assert store.set_role(owner.id, role="Translator", locales=["pl"])["ok"]


#: Routes a Translator limited to "pl" may use without naming a language, and why that is safe.
_NO_LANGUAGE_NEEDED = {
    "/api/live/focus": "shows a text on another screen", "/api/live/served": "clears a pending mark",
    "/api/live/grant": "pairs the person's own page with their own rights",
    "/api/export": "limited to the person's languages", "/api/preview": "renders posted text",
    "/api/resolve": "reads", "/api/verify": "each item is checked", "/api/lock": "each item is checked",
    "/api/retranslate": "limited to the person's languages", "/api/agent-batches/reject": "acts on named texts only",
}


def _writable_files(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*")
            if p.is_file() and ("messages" in p.parts and ".state" not in p.parts or p.suffix == ".toml")}


@pytest.mark.parametrize("role,locales", [("Translator", ["pl"]), ("Translator", []), ("Supervisor", ["pl"])])
def test_every_post_route_keeps_a_limited_person_out(auth_server, role, locales) -> None:
    """Route x role x language: other languages, the source text and the settings stay unchanged."""
    port, cfg = auth_server
    _owner(port)
    sess = _session(cfg, "limited", role, locales)
    before = _writable_files(cfg.root)
    routes = [p for p, policy in POST_POLICY.items() if policy in ("admin", "edit", "read")]
    base = {"namespace": "app", "key": "greet", "value": "Changed", "text": "Changed", "format": "json"}
    for path in routes:
        for named in ({"locale": "de"}, {"locale": "en"}, {"locales": ["de"]}, {}):
            status, payload, _ = _request(port, path, method="POST", body={**base, **named}, session=sess)
            where = (path, named, status, str(payload)[:200])
            if POST_POLICY[path] == "admin":
                assert status == 403, where
            elif named.get("locale") == "de" or named.get("locales"):
                assert status == 403, where
            elif not named and status == 200 and payload.get("ok") is not False:
                assert path in _NO_LANGUAGE_NEEDED or role == "Supervisor", f"no rule for {where}"
    after = _writable_files(cfg.root)
    changed = {p for p in before.keys() | after.keys() if before.get(p) != after.get(p)}
    assert not {p for p in changed if "pl" not in Path(p).parts}, changed


# --- quiet failures -------------------------------------------------------


def test_o2_a_workflow_without_a_common_language_is_refused(tmp_path) -> None:
    setup_project(tmp_path, {"a": "A"}, existing={"a": "B"})
    cfg = load_config(_toml(tmp_path, '[workflows.default]\nlocales = ["de"]\nscript = [{type = "validate"}]',
                            targets='["pl", "de"]'))
    from llm_localizator.ops.workflow import WorkflowRequest, op_workflow_run

    res = op_workflow_run(cfg, WorkflowRequest(name="default", locales=["pl"], dry_run=True))
    assert not res.ok and res.exit_code == 64


def test_o11_findings_survive_until_a_resumed_run(tmp_path, make_config) -> None:
    from llm_localizator.ops.workflow_run import _Run

    setup_project(tmp_path, {"a": "Hi {name}"}, existing={"a": "Cześć"})
    cfg = make_config(tmp_path)
    spec = SimpleNamespace(active_script=lambda: [], max_improve_loops=1)
    rec = {"scope": {"locales": ["pl"], "namespace": "app"}}
    first = _Run(cfg, spec, rec)
    first._exec_validate(["0"], [["pl", "app", "a"]], ["1"])
    assert ("pl", "app", "a") in first._finding_keys
    resumed = _Run(cfg, spec, json.loads(json.dumps(rec)))
    assert resumed._finding_keys == first._finding_keys


def test_o8_check_refuses_an_unknown_language(tmp_path, capsys) -> None:
    setup_project(tmp_path, {"a": "A"})
    assert main(["check", "--config", str(_toml(tmp_path)), "--locales", "pll"]) == 64
    assert "pll" in capsys.readouterr().err


@pytest.mark.slow
def test_o9_changed_files_from_a_subfolder_and_a_wrong_start_point(tmp_path) -> None:
    from llm_localizator.ops.git_scope import git_changed_paths

    app = tmp_path / "app"
    (app / "src").mkdir(parents=True)
    page = app / "src" / "żółw page.tsx"
    page.write_text("a", encoding="utf-8")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "one")
    page.write_text("b", encoding="utf-8")
    assert git_changed_paths(app) == ["src/żółw page.tsx"]
    with pytest.raises(ValueError, match="no-such-tag"):
        git_changed_paths(app, since="no-such-tag")


def test_o9_validate_stops_on_a_wrong_start_point(tmp_path, capsys) -> None:
    setup_project(tmp_path, {"a": "A"}, existing={"a": "B"})
    path = _toml(tmp_path)
    _git(tmp_path, "init", "-q")
    assert main(["validate", "--config", str(path), "--since", "no-such-tag"]) not in (0, None)
    assert "no-such-tag" in "".join(capsys.readouterr())


@pytest.mark.slow
def test_c17_open_pr_names_files_from_the_project_folder(tmp_path) -> None:
    from llm_localizator.projects.git_host import changed_catalog_files, default_runner

    app = tmp_path / "app"
    app.mkdir()
    setup_project(app, {"a": "A"}, existing={"a": "B"})
    cfg = load_config(_toml(app))
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "one")
    (app / "messages" / "pl" / "app.json").write_text('{"a": "C"}', encoding="utf-8")
    assert changed_catalog_files(cfg, default_runner) == ["messages/pl/app.json"]


def test_a_stale_text_still_counts_as_work() -> None:
    assert needs_translation("New", make_entry("Old", "m"))  # guards the helper used above
