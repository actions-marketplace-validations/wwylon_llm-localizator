"""The web editor and the Workflow page keep what a person typed (code health D2-D6, D10)."""

from __future__ import annotations

import json
import re

import pytest

PlaywrightTimeout = pytest.importorskip("playwright.sync_api").TimeoutError

EDITOR = "/app/editor"
PL = "messages/pl/app.json"


def _open(ui, path: str = EDITOR) -> None:
    ui.page.goto(ui.base + path)
    ui.page.evaluate("localStorage.setItem('llm_project', 'src')")
    ui.page.goto(ui.base + path)


def _open_list(ui) -> None:
    _open(ui)
    _show_all(ui)


def _show_all(ui) -> None:
    ui.page.get_by_role("button", name="Show All").click()  # the first view lists only texts waiting for review
    ui.page.wait_for_selector("#editor-tbody tr.editor-row textarea")


def _slow(ui, part: str, ms: int = 2500) -> None:
    """Deliver the answers of matching requests late."""
    ui.page.evaluate(
        """([part, ms]) => {
            const real = window.fetch;
            window.fetch = async (input, init) => {
              const answer = await real(input, init);
              if (String(input && input.url || input).includes(part)) await new Promise(r => setTimeout(r, ms));
              return answer;
            };
        }""", [part, ms])


def _saved(ui) -> dict:
    return json.loads((ui.src.root / PL).read_text(encoding="utf-8"))


def _select(ui, *keys: str) -> None:
    for key in keys:
        ui.page.locator(f"tr.editor-row[data-llm-key='{key}'] input[type=checkbox]").check()
    ui.page.wait_for_selector(".bulk-bar")


def test_text_typed_while_saving_in_the_list_is_saved_too(ui) -> None:
    _open_list(ui)
    held: list = []
    released: list = []
    ui.page.route("**/api/save", lambda route: route.continue_() if released else held.append(route))
    cell = ui.page.locator("tr.editor-row[data-llm-key='greet'] textarea")
    cell.fill("first")
    cell.press("Control+s")
    cell.press_sequentially(" second")
    cell.press("Control+s")
    ui.page.wait_for_timeout(500)
    released.append(True)
    for route in list(held):  # the first save reaches the server only now
        route.continue_()
        ui.page.wait_for_timeout(1000)
    ui.page.wait_for_timeout(2000)
    assert _saved(ui)["greet"] == "first second"
    assert cell.input_value() == "first second"
    assert not ui.errors, ui.errors


def test_text_typed_while_saving_in_the_pane_stays(ui) -> None:
    _open_list(ui)
    ui.page.locator("tr.editor-row[data-llm-key='greet'] td.c-key").click()
    field = ui.page.locator("#translation-field")
    field.wait_for()
    _slow(ui, "/api/save")
    field.fill("first")
    ui.page.locator("#editor-pane .actions button", has_text=re.compile("^Save")).first.click()
    field.press_sequentially(" second")
    ui.page.wait_for_timeout(4000)
    assert ui.page.locator("#translation-field").input_value() == "first second"


def test_changing_the_language_clears_the_selection(ui) -> None:
    _open_list(ui)
    _select(ui, "greet")
    ui.page.get_by_label("Language", exact=True).select_option("ar")
    ui.page.wait_for_function("document.querySelector('#editor-tbody textarea')?.lang === 'ar'")
    assert ui.page.locator(".bulk-bar").count() == 0


def test_a_failed_approval_is_shown_and_stays_selected(ui) -> None:
    _open_list(ui)

    sent: list[int] = []

    def refuse_one(route):
        items = (route.request.post_data_json or {}).get("items") or []
        sent.append(len(items))
        results = [{"ok": False, "error": "no right to approve"} if i["key"] == "bye" else {"ok": True} for i in items]
        route.fulfill(status=200, json={"ok": False, "results": results})

    ui.page.route("**/api/verify**", refuse_one)
    _select(ui, "greet", "bye")
    ui.page.locator("#bulk-approve").click()
    ui.page.get_by_text("no right to approve").first.wait_for()
    ui.page.wait_for_function("document.querySelectorAll('#editor-tbody input[type=checkbox]:checked').length === 1")
    assert sent == [2]  # both texts in one request
    assert ui.page.locator("tr.editor-row[data-llm-key='bye'] input[type=checkbox]").is_checked()
    assert ui.page.get_by_text("no right to approve").first.is_visible()  # still there after the list is redrawn


def test_lock_and_the_inbox_send_the_texts_together(ui) -> None:
    _open_list(ui)
    _select(ui, "greet", "bye")
    ui.page.locator(".bulk-bar").get_by_text("More", exact=False).first.click()
    with ui.page.expect_response("**/api/lock") as answer:
        ui.page.get_by_role("button", name="Lock", exact=True).click()
    assert answer.value.json()["done"] == 2

    saved = _saved(ui)
    keys = [{"namespace": "app", "key": k, "value": saved[k]} for k in ("greet", "bye")]
    batch = {"locale": "pl", "total": 2, "risk": {"high": 0}, "keys": keys, "ts": "2026-12-23T10:00:00Z"}
    ui.page.route("**/api/agent-batches?*", lambda route: route.fulfill(
        status=200, json={"ok": True, "batches": [batch], "notes": [], "pendingBatches": 1}))
    ui.page.on("dialog", lambda dialog: dialog.accept())
    _open(ui, "/app")
    with ui.page.expect_response("**/api/verify") as answer:
        ui.page.get_by_role("button", name="Approve all").click()
    assert answer.value.json()["done"] == 2
    assert not ui.errors, ui.errors


def test_shortcuts_act_once_after_coming_back_to_the_page(ui) -> None:
    _open_list(ui)
    for path in ("/app/settings", EDITOR, "/app/settings", EDITOR):
        ui.page.evaluate("p => window.llmNavigate(p)", path)
        ui.page.wait_for_function("p => location.pathname.endsWith(p)", arg=path)
        ui.page.wait_for_timeout(400)
    _show_all(ui)
    calls: list[str] = []
    ui.page.route("**/api/verify**", lambda route: (calls.append(route.request.url),
                                                     route.fulfill(status=200, json={"ok": True, "results": [{"ok": True}]})))
    _select(ui, "greet")
    ui.page.locator("body").evaluate("() => document.activeElement && document.activeElement.blur()")
    ui.page.keyboard.press("a")
    ui.page.wait_for_timeout(600)
    assert len(calls) == 1
    ui.page.keyboard.press("Control+k")
    assert ui.page.locator(".palette-input").first.is_visible()


def test_a_late_project_list_does_not_drop_a_workflow_edit(ui) -> None:
    ui.page.goto(ui.base + "/app/workflow")
    ui.page.evaluate("localStorage.setItem('llm_project', 'src')")
    held: list = []
    ui.page.route("**/api/projects*", lambda route: held.append(route))
    ui.page.goto(ui.base + "/app/workflow")
    try:
        ui.page.wait_for_selector(".wf-tab", timeout=5000)
        early = True
    except PlaywrightTimeout:
        early = False
    if early:  # 0.6.11 loaded before it knew the project: an edit made now was lost
        ui.page.locator(".wf-pal", has_text="Send webhook").click()
    held[0].continue_()
    ui.page.wait_for_selector("#project-select option[value='src']", state="attached")
    ui.page.wait_for_selector(".wf-tab")
    ui.page.wait_for_timeout(3000)  # long enough for a second load, if there is one
    if not early:
        ui.page.locator(".wf-pal", has_text="Send webhook").click()
    assert ui.page.get_by_text("Webhook URL").count() > 0


def _open_pane(ui, key: str = "greet"):
    ui.page.locator(f"tr.editor-row[data-llm-key='{key}'] td.c-key").click()
    field = ui.page.locator("#translation-field")
    field.wait_for()
    return field


def _write_outside(ui, **texts: str) -> None:
    (ui.src.root / PL).write_text(json.dumps({"greet": "x", "bye": "y", **texts}), encoding="utf-8")


def test_unsaved_text_survives_tabs_languages_and_pages(ui) -> None:
    _open_list(ui)
    _open_pane(ui).fill("half done")
    ui.page.locator("#editor-pane .tab-btn").nth(2).click()
    ui.page.locator("#editor-pane .tab-btn").nth(0).click()
    assert ui.page.locator("#translation-field").input_value() == "half done"
    language = ui.page.get_by_label("Language", exact=True)
    language.select_option("ar")
    ui.page.wait_for_function("document.querySelector('#editor-tbody textarea')?.lang === 'ar'")
    assert "half done" not in ui.page.locator("#editor-tbody textarea").evaluate_all("a => a.map(x => x.value)")
    language.select_option("pl")
    ui.page.wait_for_function("document.querySelector('#editor-tbody textarea')?.lang === 'pl'")
    assert _open_pane(ui).input_value() == "half done"
    for path in ("/app/settings", EDITOR):
        ui.page.evaluate("p => window.llmNavigate(p)", path)
        ui.page.wait_for_function("p => location.pathname.endsWith(p)", arg=path)
    _show_all(ui)
    assert _open_pane(ui).input_value() == "half done"
    assert _saved(ui)["greet"] == "x"


def test_saving_keeps_the_pane_open_and_forgets_the_draft(ui) -> None:
    _open_list(ui)
    _open_pane(ui).fill("done")
    with ui.page.expect_response("**/api/messages?**"):
        ui.page.locator("#editor-pane .actions button", has_text=re.compile("^Save")).first.click()
    ui.page.wait_for_timeout(500)
    assert ui.page.locator("#translation-field").input_value() == "done"
    assert ui.page.evaluate("sessionStorage.getItem('llm_drafts') || '{}'") == "{}"
    assert _saved(ui)["greet"] == "done"
    assert not ui.errors, ui.errors


def test_a_conflict_shows_the_other_text_and_the_next_save_works(ui) -> None:
    _open_list(ui)
    _open_pane(ui).fill("mine")
    _write_outside(ui, greet="from a colleague")
    save = ui.page.locator("#editor-pane .actions button", has_text=re.compile("^Save")).first
    save.click()
    ui.page.get_by_text("from a colleague").first.wait_for()
    assert _saved(ui)["greet"] == "from a colleague"
    assert ui.page.locator("#translation-field").input_value() == "mine"
    with ui.page.expect_response("**/api/save"):
        save.click()
    assert _saved(ui)["greet"] == "mine"


def test_approve_refuses_a_text_that_was_not_on_the_screen(ui) -> None:
    _open_list(ui)
    _select(ui, "greet")
    _write_outside(ui, greet="nobody saw this")
    with ui.page.expect_response("**/api/verify") as answer:
        ui.page.locator("#bulk-approve").click()
    result, = answer.value.json()["results"]
    assert result["ok"] is False and result["conflict"]
    ui.page.get_by_text("1/1").first.wait_for()  # and the person is told


@pytest.mark.parametrize("page_path, api, ready", [
    ("/app/workflow", "/api/workflow?", ".wf-tab"),
    ("/app/glossary", "/api/glossary?", "#page-body *"),
    ("/app/settings", "/api/settings?", "#page-body [data-panel]"),
])
def test_a_late_answer_of_the_first_project_is_dropped(ui, page_path, api, ready) -> None:
    """Project A answers after the person moved to B: A's data must not be shown, or saved, as B's (D7)."""
    _open(ui, page_path)
    ui.page.wait_for_selector(ready)
    held: list = []
    ui.page.route(lambda url: api in url and "project=src" in url, lambda route: held.append(route))
    ui.page.select_option("#project-select", "dst")
    ui.page.wait_for_timeout(700)
    ui.page.select_option("#project-select", "src")
    ui.page.wait_for_timeout(300)
    with ui.page.expect_response(lambda r: api in r.url and "project=dst" in r.url):
        ui.page.select_option("#project-select", "dst")
    ui.page.wait_for_timeout(300)
    ui.page.locator(ready).first.evaluate("node => { node.dataset.painted = 'dst'; }")  # a repaint removes it
    assert held
    for route in held:
        route.fulfill(status=200, json={"ok": True, "workflows": [{"name": "late-answer", "script": []}],
                                        "domains": {"late-answer": {"terms": {"late-answer": {}}}},
                                        "project": {"name": "late-answer"}, "name": "late-answer"})
    ui.page.wait_for_timeout(500)
    assert ui.page.locator("[data-painted='dst']").count() == 1
    assert "late-answer" not in ui.page.locator("#page-body").inner_text()


def test_a_workflow_save_goes_to_the_project_on_the_screen(ui) -> None:
    _open(ui, "/app/workflow")
    ui.page.wait_for_selector(".wf-tab")
    ui.page.locator(".wf-pal", has_text="Send webhook").click()
    held: list = []
    ui.page.route(lambda url: "/api/workflow?" in url and "project=dst" in url, lambda route: held.append(route))
    ui.page.select_option("#project-select", "dst")
    ui.page.wait_for_timeout(300)
    sent: list = []
    ui.page.route("**/api/workflow", lambda route: (sent.append(route.request.post_data_json),
                                                      route.fulfill(status=200, json={"ok": True})))
    ui.page.locator("#page-body button", has_text=re.compile("^Save")).first.click()
    ui.page.wait_for_timeout(300)
    assert [body["project"] for body in sent] == ["src"]
