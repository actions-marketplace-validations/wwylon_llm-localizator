import threading
from pathlib import Path

import pytest

from llm_localizator.catalog.budget import BudgetStore, estimate_anthropic_usd


def test_budget_records_monthly_total(tmp_path: Path) -> None:
    store = BudgetStore(tmp_path)
    assert store.month_total() == 0.0
    store.record(0.5, locale="ar", model="claude-haiku-4-5")
    assert store.month_total() == 0.5
    assert store.remaining(2.0) == 1.5


def test_estimate_anthropic_usd() -> None:
    assert estimate_anthropic_usd("claude-haiku-4-5", 1000, 500) > 0


def test_exhausted_monthly_budget_refuses_cloud(tmp_path, make_config) -> None:
    from llm_localizator.projects.config import ProviderConfig
    from llm_localizator.providers import NullProvider, provider_for_locale

    cfg = make_config(
        tmp_path,
        budget_monthly_usd=1.0,
        allow_cloud=True,
        locale_providers={"pl": "anthropic"},
        provider=ProviderConfig(kind="null"),
    )
    BudgetStore(cfg.budget_root()).record(1.0, locale="pl", model="claude")
    lines: list[str] = []
    provider = provider_for_locale(cfg, "pl", report=lines.append)
    assert isinstance(provider, NullProvider)
    assert any("exhausted" in line for line in lines)


def test_reserve_blocks_concurrent_overspend(tmp_path: Path) -> None:
    store = BudgetStore(tmp_path)
    cap = 1.0
    first = store.reserve(0.8, cap_usd=cap)
    assert first is not None
    assert store.remaining(cap) == pytest.approx(0.2)
    assert store.reserve(0.5, cap_usd=cap) is None
    store.release(first)
    assert store.remaining(cap) == pytest.approx(1.0)
    second = store.reserve(0.5, cap_usd=cap)
    assert second is not None
    store.record(0.4, locale="pl", model="m")
    store.release(second)
    assert store.month_total() == pytest.approx(0.4)
    assert store.remaining(cap) == pytest.approx(0.6)


def test_record_past_cap_still_meters_but_remaining_is_zero(tmp_path: Path) -> None:
    store = BudgetStore(tmp_path)
    store.record(0.9, locale="pl", model="m")
    store.record(0.5, locale="pl", model="m")
    assert store.month_total() == pytest.approx(1.4)
    assert store.remaining(1.0) == 0.0
    assert store.reserve(0.1, cap_usd=1.0) is None


def test_release_corrupt_ledger_does_not_raise_or_wipe(tmp_path: Path) -> None:
    store = BudgetStore(tmp_path)
    hold = store.reserve(0.5, cap_usd=1.0)
    assert hold is not None
    store.path.write_text("{not-json", encoding="utf-8")
    store.release(hold)  # must not raise
    assert store.path.read_text(encoding="utf-8") == "{not-json"


def test_concurrent_reserve_under_two_threads(tmp_path: Path) -> None:
    store_a = BudgetStore(tmp_path)
    store_b = BudgetStore(tmp_path)
    results: list[str | None] = [None, None]

    def take(idx: int, store: BudgetStore) -> None:
        results[idx] = store.reserve(0.7, cap_usd=1.0)

    t1 = threading.Thread(target=take, args=(0, store_a))
    t2 = threading.Thread(target=take, args=(1, store_b))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    won = [h for h in results if h is not None]
    assert len(won) == 1
    BudgetStore(tmp_path).release(won[0])


def test_cache_tokens_reach_the_ledger(tmp_path, make_config) -> None:
    from llm_localizator.providers import record_provider_spend

    class _Cloud:
        kind = "anthropic"

        def usage(self):
            return {"input_tokens": 100, "output_tokens": 10,
                    "cache_read_input_tokens": 600, "cache_creation_input_tokens": 700}

    cfg = make_config(tmp_path, budget_monthly_usd=1.0, allow_cloud=True)
    record_provider_spend(cfg, _Cloud(), "pl", model="claude-haiku-5-5")
    store = BudgetStore(cfg.budget_root())
    event = store.events(store.months()[-1])[-1]
    assert (event["cache_read_tokens"], event["cache_write_tokens"]) == (600, 700)


def test_batch_usage_is_half_price_with_one_hour_cache_writes() -> None:
    from llm_localizator.catalog.pricing import actual_usd

    plain = {"input_tokens": 1_000_000, "output_tokens": 1_000_000}
    full = actual_usd("anthropic", "claude-haiku-5-5", plain)
    assert actual_usd("anthropic", "claude-haiku-5-5", {**plain, "batch": True}) == pytest.approx(full / 2)
    cached = {"input_tokens": 0, "output_tokens": 1, "cache_creation_input_tokens": 1_000_000}
    # 5-minute write 0.125 direct; 1-hour write 0.20, halved, in a batch.
    assert actual_usd("anthropic", "claude-haiku-5-5", cached) == pytest.approx(0.125, abs=1e-5)
    assert actual_usd("anthropic", "claude-haiku-5-5", {**cached, "batch": True}) == pytest.approx(0.10, abs=1e-5)


def test_own_hold_is_not_counted_twice(tmp_path: Path, monkeypatch) -> None:
    """A run's reservation must not shrink the money its own per-batch check sees (code health P0)."""
    from types import SimpleNamespace

    from llm_localizator.catalog import cloud_cost

    store = BudgetStore(tmp_path)
    hold = store.reserve(3.0, cap_usd=5.0)  # ceiling over half the cap
    assert hold is not None
    assert store.remaining(5.0) == pytest.approx(2.0)
    assert store.remaining(5.0, exclude_hold=hold) == pytest.approx(5.0)

    cfg = SimpleNamespace(budget_mode="dynamic", budget_monthly_usd=5.0, budget_root=lambda: tmp_path,
                          provider=SimpleNamespace(kind="ollama", url=""))
    monkeypatch.setattr(cloud_cost, "paying_cloud_kind", lambda c, loc: "anthropic")
    monkeypatch.setattr(
        cloud_cost, "quote_locale",
        lambda c, loc, src, batch_size: (SimpleNamespace(max_usd=2.5, batch_usd=1.0), "anthropic", "m"),
    )
    kw = dict(named_keys=None, batch_size=1, enforce_keys=False, take_hold=False)
    assert cloud_run_decision_refuses(cloud_cost, cfg, kw)  # without own_hold: 2.5 > 2.0, refused
    assert not cloud_run_decision_refuses(cloud_cost, cfg, {**kw, "own_hold": hold})

    other = store.reserve(2.0, cap_usd=5.0)  # a second run still cannot overspend
    assert other is not None
    assert store.reserve(0.5, cap_usd=5.0) is None
    # Own batch: 5 cap - 2 (other run's hold) = 3 >= 2.5, so it still fits; the other hold is counted.
    assert not cloud_run_decision_refuses(cloud_cost, cfg, {**kw, "own_hold": hold})
    store.record(1.0, locale="pl", model="m")  # real spend now leaves 5 - 1 - 2 = 2 < 2.5
    assert cloud_run_decision_refuses(cloud_cost, cfg, {**kw, "own_hold": hold})
    store.release(hold)
    store.release(other)
    assert store.remaining(5.0) == pytest.approx(4.0)  # holds gone, the $1 spent stays


def cloud_run_decision_refuses(cloud_cost, cfg, kw) -> bool:
    return cloud_cost.cloud_run_decision(cfg, ["pl"], {"pl": ["Hello"]}, **kw).refuse


def test_failed_paid_call_without_usage_is_logged_as_unknown(tmp_path, make_config) -> None:
    """Code health P0: a cloud call that times out after sending may be billed with no usage returned.
    It is logged as an unknown-cost call; the total is not invented, and a success logs no unknown row."""
    import io as _io
    import urllib.error
    import urllib.request

    from llm_localizator.providers import metered_complete
    from llm_localizator.providers.base import CompletionRequest, ProviderError
    from llm_localizator.providers.http_retry import urlopen_json

    class _Cloud:
        kind = "anthropic"

        def __init__(self, fail):
            self.fail = fail

        def complete(self, request):
            def opener(req, timeout):
                raise self.fail()

            urlopen_json(urllib.request.Request("https://api.invalid"), 1, "anthropic",
                         max_attempts=2, sleep=lambda s: None, urlopen=opener)

        def usage(self):
            return None

    cfg = make_config(tmp_path, budget_monthly_usd=1.0, allow_cloud=True)
    store = BudgetStore(cfg.budget_root())
    req = CompletionRequest(model="claude-haiku-5-5", prompt="x")

    def http_401():
        return urllib.error.HTTPError("https://api.invalid", 401, "no key", {}, _io.BytesIO(b"bad key"))

    for not_billed in (http_401, lambda: urllib.error.URLError("connection refused")):
        with pytest.raises(ProviderError):
            metered_complete(cfg, _Cloud(not_billed), "pl", req)
    assert store.unknown_calls() == 0  # never processed: nothing to log

    with pytest.raises(ProviderError):
        metered_complete(cfg, _Cloud(lambda: TimeoutError("read timed out")), "pl", req)
    assert store.unknown_calls() == 2  # both attempts were sent and may be billed
    assert store.month_total() == 0.0
    assert store.events()[-1]["unknown"] is True


def test_active_hold_is_left_out_of_checks_and_used_up_by_spend(tmp_path: Path) -> None:
    """Inside a run, provider routing (``remaining``) must not see the run's own hold as spent, and the
    run's spend shrinks its hold, so other runs never see spend + full hold."""
    from llm_localizator.catalog.budget import active_hold

    store = BudgetStore(tmp_path)
    hold = store.reserve(5.0, cap_usd=5.0)  # the run reserves everything that is left
    assert store.remaining(5.0) == 0.0  # other runs: nothing left
    with active_hold(hold):
        assert store.remaining(5.0) == pytest.approx(5.0)  # this run: it may still use its hold
        store.record(2.0, locale="pl", model="m")
    assert store.remaining(5.0) == pytest.approx(0.0)  # 5 - 2 spent - 3 still held, not 5 - 2 - 5
    store.release(hold)
    assert store.remaining(5.0) == pytest.approx(3.0)


def test_active_hold_reaches_a_worker_given_a_context_copy(tmp_path: Path) -> None:
    """Scoring runs cloud calls in a thread pool; each job gets a context copy, so its spend uses the hold."""
    import contextvars
    from concurrent.futures import ThreadPoolExecutor

    from llm_localizator.catalog.budget import active_hold

    store = BudgetStore(tmp_path)
    hold = store.reserve(5.0, cap_usd=5.0)
    with active_hold(hold), ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(contextvars.copy_context().run, store.record, 1.0, locale="pl", model="m")
                for _ in range(2)]
        for job in jobs:
            job.result()
    assert store.remaining(5.0) == pytest.approx(0.0)  # 5 - 2 spent - 3 still held
    store.release(hold)
    assert store.remaining(5.0) == pytest.approx(3.0)


def test_hold_of_a_killed_run_expires(tmp_path: Path) -> None:
    import json as _json
    from datetime import datetime, timedelta, timezone

    store = BudgetStore(tmp_path)
    hold = store.reserve(4.0, cap_usd=5.0)
    data = _json.loads(store.path.read_text(encoding="utf-8"))
    month = next(iter(data))
    old = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    data[month]["hold_ts"][hold] = old  # the run was killed two days ago and never released it
    store.path.write_text(_json.dumps(data), encoding="utf-8")
    assert store.remaining(5.0) == pytest.approx(5.0)
    assert store.reserve(5.0, cap_usd=5.0) is not None
