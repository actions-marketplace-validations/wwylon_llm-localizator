"""``compile``: turn gettext ``.po`` catalogues into the files runtimes load (ADR-179). CLI and web parity."""

from __future__ import annotations

from dataclasses import dataclass

from ..catalog import catalog_for
from ..catalog.gettext_compile import compile_po_file
from ..projects import ProjectConfig
from .types import OpResult

__all__ = ["CompileRequest", "op_compile"]


@dataclass
class CompileRequest:
    locales: list[str] | None = None
    #: "auto" (WordPress files when the catalogue path starts with languages/), "yes" or "no".
    wordpress: str = "auto"
    include_source: bool = False


def op_compile(cfg: ProjectConfig, req: CompileRequest) -> OpResult:
    if cfg.catalog_format not in ("po", "gettext"):
        return OpResult.fail(
            "compile", f"compile works on gettext catalogues; this project uses {cfg.catalog_format}",
            exit_code=64,
        )
    wordpress = {"yes": True, "no": False}.get(req.wordpress,
                                               cfg.catalog_path.replace("\\", "/").startswith("languages/"))
    catalog = catalog_for(cfg)
    locales = req.locales or [loc for loc in catalog.locales_present()
                              if req.include_source or loc != cfg.source_locale]
    namespaces = catalog.namespaces() or [None]
    lines: list[str] = []
    files: list[dict] = []
    for loc in locales:
        for ns in namespaces:
            po = catalog.path_for(loc, ns)
            if not po.is_file() or po.suffix != ".po":
                continue
            res = compile_po_file(po, wordpress=wordpress, domain=ns or None, locale=loc)
            skipped = f", {res.skipped} left out (fuzzy or untranslated)" if res.skipped else ""
            lines.append(f"{po}: {res.entries} message(s){skipped}")
            lines += [f"  wrote {path}" for path in res.written]
            files.append({"po": str(po), "locale": loc, "entries": res.entries, "skipped": res.skipped,
                          "written": [str(p) for p in res.written]})
    if not files:
        return OpResult.fail("compile", "no .po files to compile")
    written = sum(len(f["written"]) for f in files)
    return OpResult(ok=True, exit_code=0, command="compile",
                    summary=f"compiled {len(files)} .po file(s), wrote {written} file(s)",
                    lines=lines, data={"files": files, "wordpress": wordpress})
