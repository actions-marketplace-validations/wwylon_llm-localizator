"""Undo and compare on the History page, "Why this status?", a previewed run, and waiting paid batches."""

from __future__ import annotations

from llm_localizator.catalog import catalog_for
from llm_localizator.ops import translate as translate_op
from llm_localizator.pipeline.translate import run_translation
from llm_localizator.providers import NullProvider
from llm_localizator.providers.batch_journal import FILE_NAME, BatchJournal

from ..conftest import tagged, write_json

NEW = {"greet": "Hello", "bye": "Bye", "one": "First text", "two": "Second text"}


def _translate(cfg, *keys) -> None:
    run_translation(cfg, catalog_for(cfg), NullProvider(handler=tagged), locales=["pl"],
                    only_keys={"pl": set(keys)}, ignore_min_keys=True, report=lambda _m: None)


def _texts(cfg) -> dict:
    return catalog_for(cfg).load("pl", "app")


def test_compare_and_undo_on_the_history_page(ui) -> None:
    page, src = ui.page, ui.src
    write_json(src.root / "messages" / "en" / "app.json", NEW)
    _translate(src, "app.one")
    _translate(src, "app.two")
    page.goto(f"{ui.base}/app/stats/history")
    page.wait_for_selector("#history-runs")
    ticks = page.locator("#history-runs input[type=checkbox]")
    assert ticks.count() == 2
    ticks.nth(0).check()
    assert page.locator("#history-runs button", has_text="Compare").is_disabled()
    ticks.nth(1).check()
    page.click("#history-runs button:text('Compare')")
    page.wait_for_selector("#history-runs [role=status] td:text('Texts written')")

    page.locator("#history-runs button:text('Undo')").first.click()
    page.wait_for_selector("#history-runs [role=status] :text('Second text')")
    assert _texts(src)["two"] == "[xx] Second text"  # only shown so far
    page.click("#history-runs button:text('Bring these texts back')")
    page.wait_for_selector("#history-runs :text('Texts brought back: 1.')")
    texts = _texts(src)
    assert texts.get("two") != "[xx] Second text" and texts["one"] == "[xx] First text"
    assert not ui.errors


def test_compare_stays_for_a_role_that_may_not_undo(ui) -> None:
    write_json(ui.src.root / "messages" / "en" / "app.json", NEW)
    _translate(ui.src, "app.one")
    ui.page.route("**/api/ops/undo", lambda route: route.fulfill(json={"ok": False, "error": "forbidden"}))
    ui.page.goto(f"{ui.base}/app/stats/history")
    ui.page.wait_for_selector("#history-runs input[type=checkbox]")
    assert ui.page.locator("#history-runs button:text('Undo')").count() == 0


def test_why_this_status_in_the_editor(ui) -> None:
    page = ui.page
    page.goto(f"{ui.base}/app/editor")
    page.get_by_role("button", name="Show All").click()
    page.locator("tr.editor-row[data-llm-key='greet'] td").nth(1).click()
    page.wait_for_selector("#editor-pane button:text('Why this status?')")
    page.click("#editor-pane button:text('Why this status?')")
    page.wait_for_selector("#editor-pane :text('The next run leaves it alone: the file already had a translation')")
    assert not ui.errors


def test_a_previewed_run_translates_exactly_the_preview(ui, monkeypatch) -> None:
    page, src = ui.page, ui.src
    monkeypatch.setattr(translate_op, "provider_for_locale", lambda *_a, **_k: NullProvider(handler=tagged))
    monkeypatch.setattr(translate_op, "check_ollama_model", lambda *_a, **_k: None)
    write_json(src.root / "messages" / "en" / "app.json", {k: NEW[k] for k in ("greet", "bye", "one")})
    page.goto(f"{ui.base}/app/operations?command=preview&locales=pl")
    page.wait_for_selector("#op-locale-chips input")
    page.click("button:text('▶ Run')")
    page.wait_for_selector("button:text('Translate exactly these')")
    write_json(src.root / "messages" / "en" / "app.json", NEW)  # arrives after the preview
    page.click("button:text('Translate exactly these')")
    page.wait_for_function("() => { const f = document.querySelector('[data-field=preview]'); return f && f.value.length === 12; }")
    page.check("#op-run-here")
    page.click("button:text('▶ Run')")
    for _ in range(200):
        if _texts(src).get("one") == "[xx] First text":
            break
        page.wait_for_timeout(100)
    texts = _texts(src)
    assert texts["one"] == "[xx] First text" and texts.get("two") != "[xx] Second text"
    assert not ui.errors


def test_waiting_batches_on_the_usage_page(ui) -> None:
    page, src = ui.page, ui.src
    page.goto(f"{ui.base}/app/stats/usage")
    page.wait_for_selector(".us-grid")
    assert page.locator(":text('Paid batches that wait')").count() == 0
    BatchJournal(src.budget_root() / FILE_NAME).add(service="anthropic", model="m1", locale="pl", requests=[], estimate_usd=0.02)
    page.reload()
    page.wait_for_selector(":text('Paid batches that wait')")
    assert "0.0200" in page.locator("main").inner_text()
    assert not ui.errors
