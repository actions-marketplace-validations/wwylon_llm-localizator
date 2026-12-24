"""Shared verify helper — stamps verified_by without rewriting provider (ADR-19)."""

from __future__ import annotations

from ..catalog.verify_stamp import verify_translation

__all__ = ["verify_translation"]
