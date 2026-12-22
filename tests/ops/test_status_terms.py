"""Code health P1: the two status views use one meaning per word.

``collect`` counts a translation that is in the file but has no record as ``no_record``; ``collect_missing``
must call it ``unrecorded`` (needs ``adopt``), never ``missing`` (needs ``translate``).
"""

from __future__ import annotations

from llm_localizator.ops.status import collect, collect_missing

from tests.conftest import setup_project


def test_present_without_record_is_unrecorded_in_both_views(project_root, make_config, make_catalog) -> None:
    setup_project(project_root, {"hello": "Hello", "bye": "Bye"}, existing={"hello": "Cześć"})
    cfg = make_config(project_root)
    catalog = make_catalog(cfg)
    row = next(r for r in collect(cfg, catalog) if r.locale == "pl")
    assert (row.missing, row.no_record) == (1, 1)
    reasons = {key: reason for _ns, key, reason in collect_missing(cfg, catalog)["pl"]}
    assert reasons == {"bye": "missing", "hello": "unrecorded"}
