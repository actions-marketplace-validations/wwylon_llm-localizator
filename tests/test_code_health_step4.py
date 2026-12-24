"""Step 4 of the 2026-12-22 code health plan: cloud calls are always counted and never paid twice.

Everything runs against ``FakeCloud``, which replaces ``urllib.request.urlopen``: no network, no real key, no sleeps.
The letter and number name the finding in ``plan/code-health-review-2026-12-22.md``.
"""

from __future__ import annotations

import http.client
import io
import json
import re
import time
import urllib.error
from types import SimpleNamespace

import pytest

from llm_localizator.catalog.budget import BudgetStore
from llm_localizator.pipeline.translate import run_translation
from llm_localizator.projects.config import ProviderConfig
from llm_localizator.providers import batch, http_retry
from llm_localizator.providers.base import CompletionRequest, ProviderError

from .conftest import setup_project

ANTHROPIC = "https://api.anthropic.com/v1/messages"
OPENAI = "https://api.openai.com/v1"
MODEL = {"anthropic": "claude-haiku-5-5", "openai": "gpt-5.6-luna"}
SOURCES = {f"k{i}": f"Please open the blue folder number {i} now" for i in range(4)}
USAGE_IN, USAGE_OUT = 1000, 100


class _Resp:
    def __init__(self, body, cut: bool = False) -> None:
        self.body, self.cut = body if isinstance(body, bytes) else json.dumps(body).encode(), cut

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False

    def read(self):
        if self.cut:
            raise http.client.IncompleteRead(self.body[:5], 100)
        return self.body


def _answer(prompt: str) -> str:
    """The numbered sources of a batch prompt as a JSON array, or one plain text."""
    found = re.findall(r"folder number (\d+) now", prompt)
    numbered = re.findall(r"^\d+\. .*folder number (\d+) now", prompt, re.M)
    if numbered:
        return json.dumps([f"Otwórz teraz niebieski folder numer {n}" for n in numbered])
    return f"Otwórz teraz niebieski folder numer {found[-1] if found else 0}"


class FakeCloud:
    """Anthropic Messages + Message Batches and OpenAI chat + files + batches."""

    def __init__(self) -> None:
        self.batches: dict[str, dict] = {}
        self.files: dict[str, bytes] = {}
        self.sync: list[str] = []          # prompts paid one by one
        self.back = 0                      # back-translations for the score: free here, they are not the subject
        self.polls_before_end = 0          # how many status checks say "still working"
        self.never_ends = False
        self.fail: dict[str, list] = {}    # "create" | "status" | "results" | "sync" -> exceptions to raise, in order
        self.create_then_fail = False      # the vendor makes the batch, the answer is lost
        self.end_state = "completed"       # OpenAI end state
        self.unfinished: set[int] = set()  # positions that did not finish before the batch expired

    # what the vendor charged for
    @property
    def paid(self) -> list[str]:
        return self.sync + [p for b in self.batches.values() for p in b["prompts"]]

    def _maybe_fail(self, step: str) -> None:
        if self.fail.get(step):
            raise self.fail[step].pop(0)

    def __call__(self, req, timeout=0):
        url, method = req.full_url, req.get_method()
        body = json.loads(req.data) if req.data and req.data[:1] == b"{" else None
        if url == ANTHROPIC or url.endswith("/chat/completions"):
            prompt = body["messages"][-1]["content"]
            if "back to English" in prompt:
                self.back += 1
                answer = self._message("anthropic" if url == ANTHROPIC else "openai", prompt)
                return _Resp({**answer, "usage": {}})
            self._maybe_fail("sync")
            self.sync.append(prompt)
            return _Resp(self._message("anthropic" if url == ANTHROPIC else "openai", prompt))
        if url == f"{OPENAI}/files":
            name = f"file-{len(self.files)}"
            self.files[name] = next(p for p in req.data.split(b"\r\n") if p.startswith(b'{"custom_id"'))
            return _Resp({"id": name})
        if method == "POST" and url in (f"{ANTHROPIC}/batches", f"{OPENAI}/batches"):
            return self._create(url, body)
        if method == "GET" and url.split("?")[0] in (f"{ANTHROPIC}/batches", f"{OPENAI}/batches"):
            return _Resp({"data": [self._status(b) for b in reversed(self.batches.values())], "has_more": False})
        if url.endswith("/cancel"):
            self.batches[url.split("/")[-2]]["canceled"] = True
            return _Resp({})
        if url.endswith("/results") or url.endswith("/content"):
            self._maybe_fail("results")
            key = url.split("/")[-2]
            batch = self.batches.get(key) or self.batches[key.split("-", 1)[1]]
            return _Resp("".join(json.dumps(r) + "\n" for r in self._rows(batch, key)).encode())
        self._maybe_fail("status")
        batch = self.batches.get(url.split("/")[-1])
        if batch is None:
            raise urllib.error.HTTPError(url, 404, "not found", {}, io.BytesIO(b"no such batch"))
        batch["polls"] += 1
        return _Resp(self._status(batch))

    def _create(self, url: str, body: dict):
        self._maybe_fail("create")
        vendor = "anthropic" if url.startswith(ANTHROPIC) else "openai"
        if vendor == "anthropic":
            reqs = [(r["custom_id"], r["params"]) for r in body["requests"]]
        else:
            lines = self.files[body["input_file_id"]].decode().strip().splitlines()
            reqs = [(r["custom_id"], r["body"]) for r in map(json.loads, lines)]
        assert len({cid for cid, _ in reqs}) == len(reqs)
        assert all(re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", cid) for cid, _ in reqs)
        bid = f"b{len(self.batches)}"
        self.batches[bid] = {
            "id": bid, "vendor": vendor, "polls": 0, "cids": [c for c, _ in reqs], "metadata": body.get("metadata"),
            "prompts": [p["messages"][-1]["content"] for _, p in reqs], "created": time.time(),
        }
        if self.create_then_fail:
            self.create_then_fail = False
            raise TimeoutError("read timed out")
        return _Resp(self._status(self.batches[bid]))

    def _status(self, batch: dict) -> dict:
        ended = not self.never_ends and batch["polls"] > self.polls_before_end
        n = len(batch["cids"])
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(batch["created"]))
        if batch["vendor"] == "anthropic":
            return {"id": batch["id"], "processing_status": "ended" if ended else "in_progress", "created_at": stamp,
                    "request_counts": {"processing": 0 if ended else n, "succeeded": n if ended else 0}}
        out = {"id": batch["id"], "status": self.end_state if ended else "in_progress",
               "created_at": int(batch["created"]), "metadata": batch["metadata"]}
        if ended:
            out["output_file_id"] = f"out-{batch['id']}"
            out["error_file_id"] = f"err-{batch['id']}" if self.unfinished else None
        return out

    def _message(self, vendor: str, prompt: str) -> dict:
        if vendor == "anthropic":
            return {"content": [{"type": "text", "text": _answer(prompt)}], "stop_reason": "end_turn",
                    "usage": {"input_tokens": USAGE_IN, "output_tokens": USAGE_OUT}}
        return {"choices": [{"finish_reason": "stop", "message": {"content": _answer(prompt)}}],
                "usage": {"prompt_tokens": USAGE_IN, "completion_tokens": USAGE_OUT}}

    def _rows(self, batch: dict, key: str) -> list[dict]:
        rows = []
        for i, (cid, prompt) in enumerate(zip(batch["cids"], batch["prompts"])):
            lost = i in self.unfinished
            if batch["vendor"] == "anthropic":
                rows.append({"custom_id": cid, "result": {"type": "expired"} if lost else
                             {"type": "succeeded", "message": self._message("anthropic", prompt)}})
            elif key.startswith("err-") == lost:
                rows.append({"custom_id": cid, "response": None, "error": {"code": "batch_expired"}} if lost else
                            {"custom_id": cid, "response": {"body": self._message("openai", prompt)}, "error": None})
        return rows


@pytest.fixture
def cloud(monkeypatch) -> FakeCloud:
    fake = FakeCloud()
    clock = SimpleNamespace(now=1000.0)
    monkeypatch.setattr("urllib.request.urlopen", fake)
    def sleep(seconds) -> None:
        clock.now += max(float(seconds), 5.0)

    monkeypatch.setattr("time.sleep", sleep)
    for helper in (http_retry.urlopen_json, batch.fetch_jsonl):  # they keep the real one as a default argument
        monkeypatch.setitem(helper.__kwdefaults__, "sleep", sleep)
    monkeypatch.setattr("time.monotonic", lambda: clock.now)
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.setenv(name, "test-key")
    return fake


@pytest.fixture
def project(tmp_path, make_config, make_catalog):
    setup_project(tmp_path, dict(SOURCES))

    def run(vendor: str = "anthropic", *, report=None, locales=("pl",), **over):
        cfg = make_config(
            tmp_path, budget_monthly_usd=50.0, budget_mode="dynamic", allow_cloud=True, targets=["pl", "de"],
            locale_providers=dict.fromkeys(("pl", "de"), vendor), models=dict.fromkeys(("pl", "de"), MODEL[vendor]),
            provider=ProviderConfig(kind="null"), translate_cloud_batch_size=2, **over)
        lines: list[str] = []
        result = run_translation(
            cfg=cfg, catalog=make_catalog(cfg), locales=list(locales), batch_size=2, ignore_min_keys=True,
            report=report or lines.append)
        return SimpleNamespace(result=result, log="\n".join(lines), cfg=cfg, store=BudgetStore(cfg.budget_root()),
                               saved=_saved(tmp_path))

    return run


def _saved(root) -> dict:
    path = root / "messages" / "pl" / "app.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _tokens(store: BudgetStore) -> int:
    return sum(int(e.get("input_tokens") or 0) for e in store.events())


VENDORS = pytest.mark.parametrize("vendor", ["anthropic", "openai"])


# --- B7: every paid call is counted ----------------------------------------


def _budgeted(tmp_path):
    return SimpleNamespace(budget_monthly_usd=10, allow_cloud=True, budget_rates=None, budget_root=lambda: tmp_path)


def test_b7_a_reply_cut_off_half_way_is_a_provider_error_and_is_logged(tmp_path, cloud, monkeypatch) -> None:
    from llm_localizator.providers import metered_complete
    from llm_localizator.providers.anthropic import AnthropicProvider

    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=0: _Resp({"content": []}, cut=True))
    with pytest.raises(ProviderError):
        metered_complete(_budgeted(tmp_path), AnthropicProvider(api_key="k"), "pl",
                         CompletionRequest(prompt="x", model=MODEL["anthropic"]))
    assert BudgetStore(tmp_path).unknown_calls() == 1


def test_b7_a_cut_off_result_file_is_downloaded_again(cloud, monkeypatch) -> None:
    from llm_localizator.providers.batch import fetch_jsonl

    answers = [_Resp(b'{"a": 1}\n', cut=True), _Resp(b'{"a": 1}\n')]
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=0: answers.pop(0))
    assert fetch_jsonl(object(), "T") == [{"a": 1}]  # type: ignore[arg-type]


@VENDORS
def test_b7_translate_counts_answers_that_hit_the_token_limit(project, cloud, monkeypatch, vendor) -> None:
    """The answer is refused, the vendor still charges for it."""
    whole = cloud._message

    def cut(kind, prompt):
        body = whole(kind, prompt)
        if kind == "anthropic":
            body["stop_reason"] = "max_tokens"
        else:
            body["choices"][0]["finish_reason"] = "length"
        return body

    monkeypatch.setattr(cloud, "_message", cut)
    run = project(vendor, budget_cloud_batch=False)
    assert run.saved == {} or not any(run.saved.values())
    assert cloud.sync and _tokens(run.store) == USAGE_IN * len(cloud.sync)


def test_b7_a_custom_address_without_batches_counts_every_call() -> None:
    from llm_localizator.pipeline.translate_items import cloud_async_batch_enabled
    from llm_localizator.providers.openai_compat import OPENAI_URL, OpenAICompatibleProvider

    cfg = SimpleNamespace(budget_cloud_batch=True)

    def at(url):
        return OpenAICompatibleProvider(kind="openai", url=url, api_key="k", env_var="X", default_model="m")

    # Without a batch service the jobs take the ordinary path, where each call is metered on its own.
    assert cloud_async_batch_enabled(cfg, at("https://eu.example/v1/chat/completions")) is False
    assert cloud_async_batch_enabled(cfg, at(OPENAI_URL)) is True


def test_b7_content_counts_a_rejected_answer(tmp_path, monkeypatch) -> None:
    from llm_localizator.content import translate as content

    class Cloud:
        kind = "anthropic"

        def complete(self, request):
            self.last = {"input_tokens": USAGE_IN, "output_tokens": USAGE_OUT}
            return "bez zmiennej"

        def usage(self):
            return self.last

    unit = SimpleNamespace(id="u", source_text="Hello {name}, welcome", source_locale="en", kind="text", context=None)
    monkeypatch.setattr(content, "content_prompt", lambda *a, **k: "p")
    with pytest.raises(ProviderError):
        content.complete_unit(Cloud(), unit, "pl", model=MODEL["anthropic"], domain="d", project=_budgeted(tmp_path))
    assert _tokens(BudgetStore(tmp_path)) == USAGE_IN


def test_b7_deepl_counts_an_incomplete_answer(tmp_path, monkeypatch) -> None:
    from llm_localizator.providers import metered_complete
    from llm_localizator.providers.deepl import DeepLProvider

    monkeypatch.setattr(DeepLProvider, "_post", lambda *a: [{"text": "a", "billed_characters": 3000}])
    with pytest.raises(ProviderError):
        metered_complete(_budgeted(tmp_path), DeepLProvider(auth_key="k"), "pl", CompletionRequest(
            prompt="x", model="deepl", source_texts=["one", "two"], target_locale="pl", schema={"type": "array"}))
    assert BudgetStore(tmp_path).month_total() > 0


def test_b7_the_guide_test_translation_is_counted(tmp_path, make_config, cloud) -> None:
    from llm_localizator.ops.guide import run_smoke_test

    cfg = make_config(tmp_path, budget_monthly_usd=5.0, allow_cloud=True, locale_providers={"pl": "anthropic"},
                      models={"pl": MODEL["anthropic"]})
    ok, _ = run_smoke_test(cfg)
    assert ok and _tokens(BudgetStore(cfg.budget_root())) == USAGE_IN


# --- B8: a batch is never paid twice ---------------------------------------


@VENDORS
def test_b8_a_normal_batch_is_counted_once_and_leaves_nothing_behind(project, cloud, vendor) -> None:
    run = project(vendor)
    assert len(run.saved) == 4 and len(cloud.batches) == 1 and not cloud.sync
    assert _tokens(run.store) == USAGE_IN * 2
    assert all(e["note"] for e in run.store.events())
    path = run.cfg.budget_root() / "batches.json"
    assert json.loads(path.read_text(encoding="utf-8"))["batches"] == []


@VENDORS
def test_b8_failed_status_checks_do_not_give_up_the_batch(project, cloud, vendor) -> None:
    cloud.fail["status"] = [ConnectionResetError("reset") for _ in range(9)]
    run = project(vendor)
    assert len(run.saved) == 4 and len(cloud.batches) == 1 and not cloud.sync
    assert run.store.unknown_calls() == 0  # a status check costs nothing


@VENDORS
def test_b8_a_batch_that_takes_too_long_is_picked_up_by_the_next_run(project, cloud, vendor) -> None:
    cloud.never_ends = True
    first = project(vendor)
    assert not any(first.saved.values()) and not cloud.sync  # not sent again one by one at the full price
    assert not any(b.get("canceled") for b in cloud.batches.values())
    assert "next run" in first.log and len(first.result.skipped) == 4
    cloud.never_ends = False
    second = project(vendor)
    assert len(second.saved) == 4 and len(cloud.batches) == 1 and not cloud.sync
    assert _tokens(second.store) == USAGE_IN * 2


class _Killed(BaseException):
    pass


@VENDORS
def test_b8_a_run_killed_while_waiting_continues(project, cloud, vendor) -> None:
    cloud.fail["status"] = [_Killed()]
    with pytest.raises(_Killed):
        project(vendor)
    run = project(vendor)
    assert len(run.saved) == 4 and len(cloud.batches) == 1 and not cloud.sync
    assert _tokens(run.store) == USAGE_IN * 2


@VENDORS
def test_b8_a_run_killed_after_the_download_reuses_the_answers_and_counts_once(
        project, cloud, monkeypatch, vendor) -> None:
    from llm_localizator.pipeline import translate

    real = translate._apply_results
    monkeypatch.setattr(translate, "_apply_results", lambda *a: (_ for _ in ()).throw(_Killed()))
    with pytest.raises(_Killed):
        project(vendor)
    monkeypatch.setattr(translate, "_apply_results", real)
    run = project(vendor)
    assert len(run.saved) == 4 and len(cloud.batches) == 1 and not cloud.sync
    assert _tokens(run.store) == USAGE_IN * 2


@VENDORS
def test_b8_only_new_work_is_sent_when_the_texts_changed_meanwhile(project, cloud, tmp_path, vendor) -> None:
    cloud.never_ends = True
    project(vendor)
    cloud.never_ends = False
    path = tmp_path / "messages" / "en" / "app.json"
    texts = json.loads(path.read_text(encoding="utf-8"))
    texts["k9"], texts["k8"] = "Please open the blue folder number 9 now", "Please open the blue folder number 8 now"
    path.write_text(json.dumps(texts), encoding="utf-8")
    run = project(vendor)
    assert len(run.saved) == 6
    assert len(cloud.paid) == len(set(cloud.paid)) == 3
    assert _tokens(run.store) == USAGE_IN * 3


@VENDORS
def test_b8_a_new_text_that_sorts_first_does_not_send_the_waiting_ones_again(project, cloud, tmp_path, vendor) -> None:
    """The requests are grouped by length: one new text moves every other text to another group."""
    cloud.never_ends = True
    project(vendor)
    cloud.never_ends = False
    path = tmp_path / "messages" / "en" / "app.json"
    texts = json.loads(path.read_text(encoding="utf-8"))
    texts["a0"] = "Please open the big and very old blue folder number 7 now"
    path.write_text(json.dumps(texts), encoding="utf-8")
    run = project(vendor)
    assert len(run.saved) == 5 and run.saved["k3"].endswith("3") and run.saved["a0"].endswith("7")
    asked = [n for p in cloud.paid for n in re.findall(r"^(?:\d+\. )?.*folder number (\d+) now", p, re.M)]
    assert sorted(set(asked)) == ["0", "1", "2", "3", "7"]
    assert len(cloud.paid) == 3 and len(cloud.batches) == 1  # the waiting batch of two requests, and the new text


@VENDORS
def test_b8_a_text_a_person_translated_meanwhile_does_not_send_the_others_again(project, cloud, tmp_path, vendor) -> None:
    """A finished neighbour is shown to the model as an example, so the prompt of the others is a different one."""
    cloud.never_ends = True
    project(vendor)
    cloud.never_ends = False
    target = tmp_path / "messages" / "pl" / "app.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"k0": "Proszę otworzyć niebieski folder numer 0"}), encoding="utf-8")
    run = project(vendor)
    assert len(run.saved) == 4 and len(cloud.batches) == 1 and not cloud.sync


def test_b8_a_run_for_one_key_leaves_the_other_answers_for_later(project, cloud, tmp_path) -> None:
    cloud.never_ends = True
    project()
    cloud.never_ends = False
    path = tmp_path / "messages" / "en" / "app.json"
    everything = path.read_text(encoding="utf-8")
    path.write_text(json.dumps({"k1": SOURCES["k1"]}), encoding="utf-8")
    project()
    path.write_text(everything, encoding="utf-8")
    run = project()
    assert len(run.saved) == 4 and len(cloud.paid) == 2 and _tokens(run.store) == USAGE_IN * 2


def test_b8_a_changed_glossary_asks_again(project, cloud, tmp_path) -> None:
    cloud.never_ends = True
    project()
    cloud.never_ends = False
    project(domain="a completely different product")
    assert len(cloud.batches) == 2


@VENDORS
def test_b8_a_waiting_batch_nobody_needs_any_more_is_still_counted(project, cloud, tmp_path, vendor) -> None:
    cloud.never_ends = True
    project(vendor)
    cloud.never_ends = False
    path = tmp_path / "messages" / "en" / "app.json"
    path.write_text(json.dumps({f"n{i}": f"Please open the blue folder number {i}{i} now" for i in range(4)}),
                    encoding="utf-8")
    run = project(vendor)
    assert len(cloud.batches) == 2 and _tokens(run.store) == USAGE_IN * 4


@VENDORS
def test_b8_a_sync_run_still_counts_the_waiting_batch(project, cloud, vendor) -> None:
    cloud.never_ends = True
    project(vendor)
    cloud.never_ends = False
    run = project(vendor, budget_cloud_batch=False)
    assert len(run.saved) == 4 and _tokens(run.store) == USAGE_IN * (2 + len(cloud.sync))


@VENDORS
def test_b8_an_expired_batch_keeps_what_was_finished(project, cloud, vendor) -> None:
    cloud.end_state, cloud.unfinished = "expired", {1}
    run = project(vendor)
    assert len(run.saved) == 4
    assert len(cloud.batches) == 1 and len(cloud.sync) == 2  # only the two texts of the unfinished request
    assert _tokens(run.store) == USAGE_IN * (1 + 2)


@VENDORS
def test_b8_creation_is_not_repeated_when_the_answer_is_lost(project, cloud, vendor) -> None:
    cloud.create_then_fail = True
    run = project(vendor)
    assert len(run.saved) == 4 and len(cloud.batches) == 1 and not cloud.sync
    assert _tokens(run.store) == USAGE_IN * 2


@VENDORS
def test_b8_creation_that_never_arrived_is_sent_by_the_next_run(project, cloud, vendor) -> None:
    cloud.fail["create"] = [TimeoutError("read timed out")]
    first = project(vendor)
    assert not any(first.saved.values()) and not cloud.batches and not cloud.sync
    second = project(vendor)
    assert len(second.saved) == 4 and len(cloud.batches) == 1
    assert second.store.unknown_calls() == 1


@VENDORS
def test_b8_another_programs_batch_is_never_taken_for_ours(project, cloud, vendor) -> None:
    cloud.fail["create"] = [TimeoutError("read timed out")]
    cloud.batches["foreign"] = {"id": "foreign", "vendor": vendor, "polls": 0, "cids": ["x", "y"], "metadata": None,
                                "prompts": ["folder number 7 now", "folder number 7 now"], "created": time.time()}
    project(vendor)
    run = project(vendor)
    assert len(run.saved) == 4 and "7" not in "".join(run.saved.values())
    assert _tokens(run.store) == USAGE_IN * 2


@VENDORS
def test_b8_a_failed_result_download_is_repeated_by_the_next_run(project, cloud, vendor) -> None:
    cloud.fail["results"] = [ConnectionResetError("reset") for _ in range(4)]
    first = project(vendor)
    assert not any(first.saved.values()) and not cloud.sync
    second = project(vendor)
    assert len(second.saved) == 4 and len(cloud.batches) == 1 and _tokens(second.store) == USAGE_IN * 2


@VENDORS
def test_b8_a_batch_the_vendor_no_longer_knows_is_sent_again(project, cloud, vendor) -> None:
    cloud.never_ends = True
    project(vendor)
    cloud.never_ends = False
    cloud.batches.clear()
    run = project(vendor)
    assert len(run.saved) == 4 and len(cloud.batches) == 1
    assert run.store.unknown_calls() == 1


def test_b8_a_run_for_one_language_keeps_the_waiting_batch_of_another(project, cloud, tmp_path) -> None:
    cloud.never_ends = True
    project(locales=["de"])
    cloud.never_ends = False
    run = project(locales=["pl"])
    assert len(run.saved) == 4 and _tokens(run.store) == USAGE_IN * 4  # counted as soon as it ended...
    run = project(locales=["de"])
    assert len(json.loads((tmp_path / "messages" / "de" / "app.json").read_text(encoding="utf-8"))) == 4
    assert len(cloud.batches) == 2 and not cloud.sync and _tokens(run.store) == USAGE_IN * 4  # ...and still usable


def test_b8_answers_that_stop_the_run_twice_are_dropped(tmp_path) -> None:
    from llm_localizator.providers.batch_journal import BatchJournal

    path = tmp_path / "batches.json"
    BatchJournal(path).add(service="s", model="m", locale="pl", requests=[{"id": "i", "items": ["h"]}])
    for expected_left, counted_before in ((1, False), (0, True)):
        journal = BatchJournal(path)
        record = journal.open("s")[0]
        journal.used[record["key"]] = {"h"}
        if counted_before:
            journal.seen_before.add(record["key"])
        journal.finish(aborted=True)
        assert len(BatchJournal(path).open("s")) == expected_left


def test_b8_a_damaged_file_is_put_aside_and_an_old_record_is_dropped(tmp_path) -> None:
    from llm_localizator.providers.batch_journal import KEEP_S, BatchJournal

    path = tmp_path / "batches.json"
    path.write_text("{broken", encoding="utf-8")
    journal = BatchJournal(path)
    assert journal.open("s") == [] and (tmp_path / "batches.json.broken").exists()
    record = journal.add(service="s", model="m", locale="pl", requests=[])
    journal.update(record, started=time.time() - KEEP_S - 60)
    assert journal.open("s") == [] and [r["key"] for r in journal.lost] == [record["key"]]


def test_b8_the_saved_file_holds_no_text_and_no_key(project, cloud) -> None:
    cloud.never_ends = True
    run = project()
    raw = (run.cfg.budget_root() / "batches.json").read_text(encoding="utf-8")
    assert '"b0"' in raw and "folder" not in raw and "test-key" not in raw


# --- C16: a local answer that was cut off ------------------------------------


class _Stream:
    fp = None

    def __init__(self, *chunks) -> None:
        self.lines = [json.dumps(c).encode() + b"\n" for c in chunks]

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False

    def readline(self):
        return self.lines.pop(0) if self.lines else b""


def test_c16_an_ollama_answer_cut_by_the_length_limit_is_refused(monkeypatch) -> None:
    from llm_localizator.providers.ollama import OllamaProvider

    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: _Stream(
        {"response": "Otwórz teraz nie"}, {"response": "", "done": True, "done_reason": "length"}))
    with pytest.raises(ProviderError, match="limit"):
        OllamaProvider().complete(CompletionRequest(prompt="x", model="m"))


def test_c16_an_ollama_answer_whose_connection_broke_is_refused(monkeypatch) -> None:
    from llm_localizator.providers.ollama import OllamaProvider

    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: _Stream({"response": "Otwórz teraz nie"}))
    with pytest.raises(ProviderError):
        OllamaProvider().complete(CompletionRequest(prompt="x", model="m"))


def test_c16_the_warm_up_may_be_cut(monkeypatch) -> None:
    from llm_localizator.providers.ollama import OllamaProvider

    monkeypatch.setattr(OllamaProvider, "_load_tags", lambda self: ["m"])
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: _Stream(
        {"response": "OK OK"}, {"response": "", "done": True, "done_reason": "length"}))
    OllamaProvider().ensure_ready("m")


def test_c16_a_batch_that_was_cut_is_translated_text_by_text(tmp_path, make_config, make_catalog) -> None:
    from llm_localizator.providers import NullProvider
    from llm_localizator.providers.base import OutputLimitError

    class Small(NullProvider):
        def complete(self, request):
            if request.schema is not None:
                raise OutputLimitError("cut")
            return _answer(request.prompt)

    setup_project(tmp_path, dict(SOURCES))
    cfg = make_config(tmp_path)
    run_translation(cfg=cfg, catalog=make_catalog(cfg), locales=["pl"], provider=Small(), ignore_min_keys=True,
                    batch_size=2, report=lambda _m: None)
    assert len(_saved(tmp_path)) == 4


def test_waiting_batches_are_listed_with_an_estimate(cloud, project) -> None:
    """``batches`` shows what is paid for and not collected; reading it changes nothing (ADR-203)."""
    from llm_localizator.ops.dispatch import dispatch_op

    cloud.never_ends = True
    run = project()
    path = run.cfg.budget_root() / "batches.json"
    before = path.read_bytes()
    result = dispatch_op(run.cfg, "batches", {}, actor_role="Admin")
    (row,) = result["data"]["batches"]
    assert (row["batch"], row["service"], row["locale"], row["texts"]) == ("b0", "anthropic", "pl", 4)
    assert 0 < row["estimate_usd"] < 0.05 and result["data"]["total"]["estimate_usd"] == row["estimate_usd"]
    assert path.read_bytes() == before
    rows = json.loads(before)
    del rows["batches"][0]["estimate_usd"]  # a record of an older version
    path.write_text(json.dumps(rows), encoding="utf-8")
    assert "1 without an estimate" in dispatch_op(run.cfg, "batches", {}, actor_role="Admin")["summary"]
    cloud.never_ends = False
    project()
    assert dispatch_op(run.cfg, "batches", {}, actor_role="Admin")["data"]["batches"] == []


def test_a_damaged_batch_file_is_reported_and_left_alone(project_root, make_config) -> None:
    from llm_localizator.ops.batches import op_batches

    cfg = make_config(project_root)
    path = cfg.budget_root() / "batches.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{", encoding="utf-8")
    result = op_batches(cfg)
    assert not result.ok and "cannot read" in result.summary and path.read_text(encoding="utf-8") == "{"
