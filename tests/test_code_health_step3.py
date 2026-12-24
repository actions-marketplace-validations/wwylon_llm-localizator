"""Two writers at the same time (code health step 3): no edit is lost, no unseen text is approved.

The overlap is forced, never timed: another writer edits the file at the moment a command asks for the project lock,
or while the model is answering.
"""

from __future__ import annotations

import json
import zipfile

import pytest

from llm_localizator.catalog import StateStore, make_entry, mutation_lock
from llm_localizator.catalog.verify_stamp import verify_translation
from llm_localizator.ops.adopt import op_adopt
from llm_localizator.ops.dispatch import dispatch_op
from llm_localizator.ops.documents import documents_state_path, execute_documents
from llm_localizator.ops.normalize_existing import op_normalize
from llm_localizator.ops.remove_locale import remove_locale
from llm_localizator.ops.types import AdoptRequest
from llm_localizator.pipeline.documents import translate_document
from llm_localizator.pipeline.review import run_review
from llm_localizator.providers import NullProvider
from llm_localizator.web import build_state
from llm_localizator.web import server as srv

from .conftest import setup_project, write_json

PL = "messages/pl/app.json"


@pytest.fixture
def while_waiting(monkeypatch):
    """Run *edit* once, just before the next command gets the project lock."""

    def use(edit) -> list:
        real, ran = mutation_lock.mutation_lock, []

        def lock(*args, **kwargs):
            if not ran:
                ran.append(True)
                edit()
            return real(*args, **kwargs)

        monkeypatch.setattr(mutation_lock, "mutation_lock", lock)
        return ran

    return use


def _project(root, make_config, source: dict, existing: dict, *, status: str = "machine", **cfg_args):
    setup_project(root, source, existing=existing)
    cfg = make_config(root, **cfg_args)
    state = StateStore(cfg.state_root())
    for key in existing:
        state.record("pl", "app", key, make_entry(source[key], "m", status))
    state.save("pl")
    return cfg


def _texts(root) -> dict:
    return json.loads((root / PL).read_text(encoding="utf-8"))


def _entry(cfg, key: str) -> dict:
    return StateStore(cfg.state_root()).entry("pl", "app", key) or {}


# --- O3: the six commands -----------------------------------------------------------------------------------------

def _run(cfg, command: str, **body) -> dict:
    return dispatch_op(cfg, command, {"locale": "pl", **body}, actor_role="Admin")


def test_find_replace_works_on_the_text_that_is_there(project_root, make_config, while_waiting) -> None:
    cfg = _project(project_root, make_config, {"a": "Account"}, {"a": "Konto"})
    ran = while_waiting(lambda: write_json(project_root / PL, {"a": "Konto klienta"}))
    _run(cfg, "find-replace", find="Konto", replace="Profil", keys=["app.a"], confirm=True)
    assert ran and _texts(project_root)["a"] == "Profil klienta"


@pytest.mark.parametrize("command, body", [
    ("find-replace", {"find": "Konto", "replace": "Profil", "keys": ["app.b"]}),
    ("apply-near", {"namespace": "app", "key": "a", "min_similarity": 0.5, "keys": ["app.b"]}),
])
def test_a_text_changed_after_the_preview_is_not_overwritten(project_root, make_config, command, body) -> None:
    cfg = _project(project_root, make_config, {"a": "Save the file", "b": "Save the files"},
                   {"a": "Zapisz plik", "b": "Konto stare"})
    write_json(project_root / PL, {"a": "Zapisz plik", "b": "Konto nowe"})
    seen = {"app.a": "Zapisz plik", "app.b": "Konto stare"}
    out = _run(cfg, command, **body, expected=seen, confirm=True)
    assert _texts(project_root)["b"] == "Konto nowe", out
    assert _entry(cfg, "b")["status"] == "machine"
    rows = out["data"].get("rows") or out["data"].get("candidates")
    assert [r["skip"] for r in rows if r["key"] == "b"] == ["changed since the preview"]


def test_apply_near_does_not_copy_an_unseen_text(project_root, make_config, while_waiting) -> None:
    cfg = _project(project_root, make_config, {"a": "Save the file", "b": "Save the files"},
                   {"a": "Zapisz plik", "b": "Zapisz pliki"})
    while_waiting(lambda: write_json(project_root / PL, {"a": "Inny tekst", "b": "Zapisz pliki"}))
    _run(cfg, "apply-near", namespace="app", key="a", min_similarity=0.5, keys=["app.b"],
         expected={"app.a": "Zapisz plik", "app.b": "Zapisz pliki"}, confirm=True)
    assert _texts(project_root)["b"] == "Zapisz pliki"


def test_rename_placeholder_keeps_a_newer_text(project_root, make_config, while_waiting) -> None:
    cfg = _project(project_root, make_config, {"a": "Hi {user}"}, {"a": "Witaj {name}"})
    while_waiting(lambda: write_json(project_root / PL, {"a": "Dzień dobry {name}"}))
    _run(cfg, "rename-placeholder", old="name", new="user", confirm=True)
    assert _texts(project_root)["a"].startswith("Dzień dobry")


def test_bulk_clear_keeps_a_text_fixed_meanwhile(project_root, make_config, while_waiting) -> None:
    cfg = _project(project_root, make_config, {"a": "Hi {user}"}, {"a": "Witaj"})  # placeholder lost: invalid
    while_waiting(lambda: write_json(project_root / PL, {"a": "Witaj {user}"}))
    _run(cfg, "bulk-clear", invalid=True, confirm=True)
    assert _texts(project_root)["a"] == "Witaj {user}"


def test_normalize_keeps_a_newer_text(project_root, make_config, while_waiting) -> None:
    cfg = _project(project_root, make_config, {"a": "Wait..."}, {"a": "Czekaj  "})
    while_waiting(lambda: write_json(project_root / PL, {"a": "Poczekaj"}))
    op_normalize(cfg, locales=["pl"], write=True)
    assert _texts(project_root)["a"] == "Poczekaj"


def test_verify_refuses_a_text_the_person_did_not_see(project_root, make_config, while_waiting) -> None:
    cfg = _project(project_root, make_config, {"a": "Hello"}, {"a": "Witaj"})
    while_waiting(lambda: write_json(project_root / PL, {"a": "Żegnaj"}))
    out = verify_translation(cfg, locale="pl", namespace="app", key="a", verified_by="ann", expected="Witaj")
    assert out["conflict"] and out["current"] == "Żegnaj"
    assert not _entry(cfg, "a").get("verified_at")


def test_verify_keeps_a_record_written_meanwhile(project_root, make_config, while_waiting) -> None:
    cfg = _project(project_root, make_config, {"a": "Hello"}, {"a": "Witaj"})

    def other_writer() -> None:
        state = StateStore(cfg.state_root())
        state.record("pl", "app", "a", make_entry("Hello", "newer-model"))
        state.save("pl")

    while_waiting(other_writer)
    assert verify_translation(cfg, locale="pl", namespace="app", key="a", verified_by="ann")["ok"]
    assert _entry(cfg, "a")["model"] == "newer-model"


# --- A7: review ----------------------------------------------------------------------------------------------------

def test_review_keeps_edits_made_while_the_model_answers(project_root, make_config, make_catalog, silent) -> None:
    cfg = _project(project_root, make_config, {"a": "Hello", "b": "Goodbye", "c": "Yes"},
                   {"a": "Witaj", "b": "Zegnaj", "c": "Tak"})

    def answer(_request) -> str:
        with mutation_lock.project_mutation_lock(cfg, timeout_s=0.1):  # the lock is free while the model works
            write_json(project_root / PL, {"a": "Cześć", "b": "Pa", "c": "Tak"})
        return json.dumps([{"index": 0, "verdict": "ok"}, {"index": 1, "verdict": "fixed", "text": "Żegnaj"},
                           {"index": 2, "verdict": "fixed", "text": "No tak"}])

    result = run_review(cfg, make_catalog(cfg), NullProvider(handler=answer), locale="pl", report=silent)
    assert _texts(project_root) == {"a": "Cześć", "b": "Pa", "c": "No tak"}
    assert _entry(cfg, "a")["status"] == "machine", "a text nobody reviewed was approved"
    assert (result.approved, result.corrected, result.changed) == (0, 1, 2)


def test_review_leaves_a_text_a_person_took_over(project_root, make_config, make_catalog, silent) -> None:
    cfg = _project(project_root, make_config, {"a": "Hello"}, {"a": "Witaj"})

    def answer(_request) -> str:
        state = StateStore(cfg.state_root())
        state.record("pl", "app", "a", make_entry("Hello", "human", "human", provider="human"))
        state.save("pl")
        return json.dumps([{"index": 0, "verdict": "fixed", "text": "Hej"}])

    run_review(cfg, make_catalog(cfg), NullProvider(handler=answer), locale="pl", report=silent)
    assert _texts(project_root)["a"] == "Witaj"
    assert _entry(cfg, "a")["status"] == "human"


# --- O6: adopt -----------------------------------------------------------------------------------------------------

def test_adopt_skips_copies_of_the_source_and_frozen_languages(project_root, make_config) -> None:
    setup_project(project_root, {"a": "Hello", "b": "Yes"}, existing={"a": "Hello", "b": "Tak"})
    write_json(project_root / "messages/de/app.json", {"b": "Ja"})
    cfg = make_config(project_root, targets=["pl", "de"], frozen=["de"])
    out = op_adopt(cfg, AdoptRequest())
    assert (out.data["adopted"], out.data["sameAsSource"]) == (1, 1)
    assert not _entry(cfg, "a") and _entry(cfg, "b")
    assert StateStore(cfg.state_root()).entry("de", "app", "b") is None
    assert op_adopt(cfg, AdoptRequest(locales=["de"])).data["adopted"] == 1  # named: the person asked for it


def test_adopt_limit_is_not_used_up_by_skipped_texts(project_root, make_config) -> None:
    setup_project(project_root, {"a": "Hello", "b": "Yes"}, existing={"a": "Hello", "b": "Tak"})
    assert op_adopt(make_config(project_root), AdoptRequest(limit=1)).data["adopted"] == 1


def test_missing_list_counts_a_copy_as_missing(project_root, make_config) -> None:
    from llm_localizator.ops.status import op_status
    from llm_localizator.ops.types import StatusRequest

    setup_project(project_root, {"a": "Hello"}, existing={"a": "Hello"})
    cfg = make_config(project_root)
    row = next(r for r in op_status(cfg, StatusRequest()).data["locales"] if r["locale"] == "pl")
    assert row["missing"] == 1


# --- A14: documents ------------------------------------------------------------------------------------------------

DOC = "---\ntitle: x\n---\n\n## One\n\nFirst.\n\n## Two\n\nSecond.\n"


def _translate(source, target, state, handler) -> tuple[int, object]:
    asked: list = []

    def answer(request):
        asked.append(request)
        return handler(request)

    result = translate_document(source, target, "pl", NullProvider(handler=answer), model="m", state=state,
                                report=lambda _m: None)
    return len(asked), result


def _echo(request) -> str:
    """The section itself: the last heading of the prompt and what follows it."""
    text = request.prompt
    return text[text.rindex("## "):].strip() + "\n"


def test_a_blank_section_is_copied_and_never_sent(tmp_path) -> None:
    source, target, state = tmp_path / "en.md", tmp_path / "pl.md", {}
    source.write_text(DOC, encoding="utf-8")
    asked, result = _translate(source, target, state, _echo)
    assert (asked, result.ok) == (2, True)
    assert target.read_text(encoding="utf-8").startswith("---\ntitle: x\n---\n\n## One")


def test_inserting_a_section_translates_only_that_one(tmp_path) -> None:
    source, target, state = tmp_path / "en.md", tmp_path / "pl.md", {}
    source.write_text(DOC, encoding="utf-8")
    _translate(source, target, state, _echo)
    source.write_text(DOC.replace("## One", "## New\n\nExtra.\n\n## One"), encoding="utf-8")
    assert _translate(source, target, state, _echo)[0] == 1
    assert _translate(source, target, state, _echo)[0] == 0, "unchanged sections were paid for again"


def test_a_document_edited_during_the_run_is_kept(tmp_path) -> None:
    source, target, state = tmp_path / "en.md", tmp_path / "pl.md", {}
    source.write_text(DOC, encoding="utf-8")
    target.write_text("old\n", encoding="utf-8")

    def edit_then_answer(request) -> str:
        target.write_text("by a person\n", encoding="utf-8")
        return _echo(request)

    _asked, result = _translate(source, target, state, edit_then_answer)
    assert target.read_text(encoding="utf-8") == "by a person\n"
    assert result.changed and not result.ok
    assert _translate(source, target, state, _echo)[0] == 0, "finished sections were lost"


def test_a_section_record_saved_during_a_run_survives(project_root, make_config, monkeypatch) -> None:
    from llm_localizator.ops import documents as ops_documents

    root = project_root / "content" / "legal"
    (root / "en").mkdir(parents=True)
    (root / "en" / "terms.md").write_text("## One\n\nFirst.\n", encoding="utf-8")
    cfg = make_config(project_root, documents_dir=root)
    path = documents_state_path(cfg, root, "pl")

    def answer(request) -> str:
        write_json(path, {"other": {"0": {"src_sha": "s", "text": "edited"}}})
        return _echo(request)

    monkeypatch.setattr(ops_documents, "project_provider", lambda *_a, **_k: NullProvider(handler=answer))
    execute_documents(cfg, doc_dir=root, docs=["terms"], locales=["pl"], report=lambda _m: None)
    state = json.loads(path.read_text(encoding="utf-8"))
    assert state["other"]["0"]["text"] == "edited" and state["terms"]


# --- A16: backup, O14: remove-locale -------------------------------------------------------------------------------

def test_replace_backs_up_a_folder_that_is_no_project(tmp_path, monkeypatch) -> None:
    from llm_localizator.projects.packfile import unpack

    from .projects.test_packfile import _packed

    monkeypatch.setenv("LLM_LOCALIZE_HOME", str(tmp_path / "home-a"))
    pack = _packed(tmp_path)
    monkeypatch.setenv("LLM_LOCALIZE_HOME", str(tmp_path / "home-b"))
    other = tmp_path / "other"
    write_json(other / "locales" / "pl.json", {"hello": "my own text"})
    row = unpack(pack, dest=other, replace=True)["projects"][0]
    with zipfile.ZipFile(row["backup_files"]) as zf:
        held = {name: zf.read(name).decode("utf-8") for name in zf.namelist()}
    assert any("my own text" in text for text in held.values()), held


def test_remove_locale_keeps_a_setting_written_meanwhile(tmp_path, while_waiting) -> None:
    from llm_localizator.projects import load_config

    path = tmp_path / ".llm-localize.toml"
    text = ('[project]\nname = "p"\n\n[catalog]\npath = "messages/{locale}/{namespace}.json"\n\n'
            '[locales]\ntargets = ["pl", "de"]\n')
    path.write_text(text, encoding="utf-8")
    write_json(tmp_path / "messages/en/app.json", {"a": "A"})
    cfg = load_config(path)
    ran = while_waiting(lambda: path.write_text(text.replace('"de"]', '"de", "fr"]'), encoding="utf-8"))
    remove_locale(cfg, "de")
    assert ran, "the settings file was changed without the project lock"
    assert load_config(path).targets == ["pl", "fr"]


# --- D1, D9: the editor's list -------------------------------------------------------------------------------------

@pytest.fixture
def web(project_root, make_config):
    return build_state(_project(project_root, make_config, {"a": "Hello", "b": "Bye"}, {"a": "Witaj", "b": "Pa"}))


def _shown(st, key: str = "a") -> str:
    rows = srv.messages(st, ["pl"], "app", "", "all")["rows"]
    return next(r["values"]["pl"] for r in rows if r["key"] == key)


def test_the_list_follows_an_outside_edit_and_the_save_works(web, project_root) -> None:
    assert _shown(web) == "Witaj"
    write_json(project_root / PL, {"a": "Cześć wszystkim", "b": "Pa"})
    assert _shown(web) == "Cześć wszystkim"
    assert srv.save(web, "pl", "app", "a", "Hej", expected="Cześć wszystkim")["ok"]
    assert _shown(web) == "Hej"


def test_our_own_save_does_not_hide_an_outside_edit(web, project_root) -> None:
    assert _shown(web, "b") == "Pa"
    write_json(project_root / PL, {"a": "Witaj", "b": "Do widzenia"})
    assert srv.save(web, "pl", "app", "a", "Hej", expected="Witaj")["ok"]
    assert _shown(web, "b") == "Do widzenia"


def test_our_own_save_keeps_the_built_list(web) -> None:
    _shown(web)
    built = srv._message_index(web, ["pl"], "app")
    assert srv.save(web, "pl", "app", "a", "Hej")["ok"]
    assert srv._message_index(web, ["pl"], "app") is built


def test_two_saves_at_once_the_second_is_told(web, project_root, while_waiting) -> None:
    while_waiting(lambda: write_json(project_root / PL, {"a": "saved by another", "b": "Pa"}))
    out = srv.save(web, "pl", "app", "a", "Hej", expected="Witaj")
    assert out["conflict"] and out["current"] == "saved by another"
    assert _texts(project_root)["a"] == "saved by another"


def test_a_list_built_during_a_save_is_not_kept(web, monkeypatch) -> None:
    from llm_localizator.web.index import MessageIndex

    real = MessageIndex.build.__func__

    def build_then_save(cls, *args):
        index = real(cls, *args)
        monkeypatch.setattr(MessageIndex, "build", classmethod(real))
        assert srv.save(web, "pl", "app", "a", "Hej")["ok"]
        return index

    monkeypatch.setattr(MessageIndex, "build", classmethod(build_then_save))
    _shown(web)
    assert _shown(web) == "Hej"


def test_a_document_section_changed_meanwhile_is_a_conflict(project_root, make_config, monkeypatch) -> None:
    from llm_localizator.web import document_editor

    monkeypatch.setattr(document_editor, "read_collection_file", lambda *_a: "## One\n\nFirst.\n")
    monkeypatch.setattr(document_editor, "safe_collection_path", lambda *_a: project_root / "pl.md")
    (project_root / "pl.md").write_text("## Jeden\n\nNowy.\n", encoding="utf-8")
    setup_project(project_root, {"a": "A"})
    st = build_state(make_config(project_root))
    out = document_editor.save_collection_section(st, "legal", "pl", "t.md", 0, "moje", expected="## Jeden\n\nStary.\n")
    assert out["conflict"] and "Nowy" in (project_root / "pl.md").read_text(encoding="utf-8")
