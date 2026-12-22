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

    def refuse_one(route):
        if (route.request.post_data_json or {}).get("key") == "bye":
            route.fulfill(status=200, json={"ok": False, "error": "no right to approve"})
        else:
            route.fulfill(status=200, json={"ok": True})

    ui.page.route("**/api/verify**", refuse_one)
    _select(ui, "greet", "bye")
    ui.page.locator("#bulk-approve").click()
    ui.page.get_by_text("no right to approve").first.wait_for()
    ui.page.wait_for_function("document.querySelectorAll('#editor-tbody input[type=checkbox]:checked').length === 1")
    assert ui.page.locator("tr.editor-row[data-llm-key='bye'] input[type=checkbox]").is_checked()
    assert ui.page.get_by_text("no right to approve").first.is_visible()  # still there after the list is redrawn


def test_shortcuts_act_once_after_coming_back_to_the_page(ui) -> None:
    _open_list(ui)
    for path in ("/app/settings", EDITOR, "/app/settings", EDITOR):
        ui.page.evaluate("p => window.llmNavigate(p)", path)
        ui.page.wait_for_function("p => location.pathname.endsWith(p)", arg=path)
        ui.page.wait_for_timeout(400)
    _show_all(ui)
    calls: list[str] = []
    ui.page.route("**/api/verify**", lambda route: (calls.append(route.request.url),
                                                     route.fulfill(status=200, json={"ok": True})))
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
