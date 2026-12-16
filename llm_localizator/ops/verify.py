"""Shared verify helper — stamps verified_by without rewriting provider (ADR-19)."""

from __future__ import annotations

from ..catalog.verify_stamp import verify_translation
from ..projects import ProjectConfig
from .types import OpResult

__all__ = ["verify_translation", "op_verify"]


def op_verify(
    cfg: ProjectConfig,
    *,
    locale: str,
    namespace: str,
    key: str,
    verified_by: str = "web",
    verify: bool = True,
    dry_run: bool = False,
) -> OpResult:
    result = verify_translation(
        cfg,
        locale=locale,
        namespace=namespace,
        key=key,
        verified_by=verified_by,
        verify=verify,
        dry_run=dry_run,
    )
    return OpResult(
        ok=bool(result.get("ok")),
        exit_code=0 if result.get("ok") else 1,
        command="verify",
        summary=result.get("error") or ("verified" if verify else "unverified"),
        data=result,
    )
