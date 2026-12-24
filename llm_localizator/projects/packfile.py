"""Move projects between computers: ``*.llmpack`` pack and unpack (ADR-174).

A pack is a zip with ``pack.json`` (every file with size and sha256) and
``projects/<name>/{repo,data}/...``. ``repo`` is the part that lives in the app's folder
(config, message files, glossary, context); ``data`` is the engine's own record under the
data root (state, history, scores, memory, screenshots). Secrets, locks and caches are
never packed. Packs may come from other people, so nothing is extracted with
``extractall``: every path is checked, every hash verified, before anything is written.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
import tomllib
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import Any

from .. import __version__
from .collections import configured_collections
from .config import CONFIG_FILENAME, ConfigError, ProjectConfig
from .config_load import load_config
from .registry import load_registry, register_project, registry_home

__all__ = ["PACK_SUFFIX", "PackError", "pack_projects", "read_pack", "plan_unpack", "unpack"]

PACK_SUFFIX = ".llmpack"
SCHEMA = 1
_MANIFEST = "pack.json"
MAX_FILES = 50_000
MAX_TOTAL_BYTES = 2 * 1024**3
_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,99}")

#: Never packed, wherever they sit: accounts and tokens, locks, caches, per-machine job files and logs.
_NEVER = ("users.json", "sessions.json", "web.token", "*.token", "*.lock", ".env", ".env.*", "scan_cache.json",
          "one_off_jobs.jsonl", "webhook_log.jsonl", "*.log", "STOP", "waiting.json")
_NEVER_DIRS = frozenset({"one_off", "__pycache__", ".git", "node_modules"})
#: Parts of the data root worth keeping when the project folder (and so the config) is gone.
_DATA_ONLY = (".llm-state", ".llm-history", ".llm-scores", ".llm-tm", ".llm-review", ".llm-budget",
              ".llm-flags.jsonl", "screens", "layout_budgets", "documents-state", "glossary")
#: Config keys whose value can start a program or send data out.
_RISKY_KEYS = frozenset({"start", "run", "command", "refresh_command", "webhook", "webhook_url", "url_hook"})


class PackError(ValueError):
    """A pack cannot be written or read as asked."""


#: Names Windows treats as devices, and 8.3 short forms that can alias a forbidden folder (``GIT~1``).
_WINDOWS_ALIAS = re.compile(r"(?i)^(?:(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?|[^.]{1,6}~\d(?:\..*)?)$")


def _allowed(rel: PurePosixPath) -> bool:
    # Case is ignored: Windows and macOS open ``Users.json`` as ``users.json``.
    if any(part.casefold() in _NEVER_DIRS for part in rel.parts[:-1]):
        return False
    name = rel.name.casefold()
    return not any(fnmatchcase(name, pattern.casefold()) for pattern in _NEVER)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _walk(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    if not path.is_dir():
        return []
    return sorted(p for p in path.rglob("*") if p.is_file() and not p.is_symlink())


def _under(path: Path, base: Path) -> PurePosixPath | None:
    try:
        return PurePosixPath(path.resolve().relative_to(base.resolve()).as_posix())
    except ValueError:
        return None


def _catalog_files(cfg: ProjectConfig) -> list[Path]:
    pattern = str(cfg.catalog_path)
    glob = re.sub(r"\{[a-z_]+\}", "*", pattern)
    if Path(glob).is_absolute():
        base, glob = Path(Path(glob).anchor), str(Path(glob).relative_to(Path(glob).anchor))
    else:
        base = cfg.root
    if "*" not in glob:
        return _walk(base / glob)
    return sorted(p for p in base.glob(glob) if p.is_file())


def _project_files(cfg: ProjectConfig) -> tuple[dict[str, Path], list[str]]:
    """``{"repo/…" | "data/…": file}`` for one loaded project, and what had to be left out."""
    files: dict[str, Path] = {}
    skipped: list[str] = []
    data_root = cfg.data_root()
    in_project = cfg.data_home == "project"

    def add(path: Path) -> None:
        rel = None if in_project else _under(path, data_root)
        section = "data"
        if rel is None:
            rel, section = _under(path, cfg.root), "repo"
        if rel is None:
            skipped.append(f"{path} (outside the project and data folders)")
        elif _allowed(rel):
            files[f"{section}/{rel}"] = path

    add(cfg.config_path or cfg.root / CONFIG_FILENAME)
    for path in _catalog_files(cfg):
        add(path)
    sources: list[Path | None] = [cfg.glossary_path, cfg.context_dir, cfg.examples_file, cfg.documents_dir,
                                  cfg.visual_findings_path or cfg.findings_path()]
    sources += [c.root for c in configured_collections(cfg)]
    sources += [cfg.state_root(), cfg.history_root(), cfg.scores_root(), cfg.tm_root(), cfg.review_root(),
                cfg.budget_root(), cfg.flags_path, cfg.documents_state_root() if cfg.documents_dir else None,
                data_root / "screens", data_root / "layout_budgets", data_root / "glossary"]
    for source in sources:
        if source is None:
            continue
        source = Path(source)
        if source.resolve() == cfg.root.resolve():
            skipped.append(f"{source} (a whole project folder is never packed)")
            continue
        for path in _walk(source):
            add(path)
    # Screenshot run folders are per-machine job state; the images and current.json are the result.
    return {k: v for k, v in files.items() if not k.startswith("data/screens/runs/")}, skipped


def pack_projects(names: list[str], out: Path, *, data_only: bool = False,
                  configs: dict[str, Path] | None = None) -> dict[str, Any]:
    """Write ``out`` with the named registered projects. ``configs`` overrides the registry (tests, demo build)."""
    registry = load_registry()
    configs = configs or {}
    if not names:
        raise PackError("name at least one project (or use --all)")
    entries: list[dict[str, Any]] = []
    report: dict[str, Any] = {"out": str(out), "projects": [], "skipped": []}
    payload: list[tuple[str, bytes]] = []
    for name in names:
        if not _NAME_RE.fullmatch(name):
            raise PackError(f"cannot pack a project named {name!r}")
        config_path = configs.get(name) or (registry[name].config_path if name in registry else None)
        if config_path is None:
            raise PackError(f"project {name!r} is not registered")
        cfg: ProjectConfig | None = None
        if config_path.is_file():
            cfg = load_config(config_path)
            files, skipped = _project_files(cfg)
            data_name, data_home = cfg.name, cfg.data_home
        elif data_only:
            base = registry_home() / "data" / name
            files = {f"data/{_under(p, base)}": p for top in _DATA_ONLY for p in _walk(base / top)
                     if _allowed(_under(p, base))}
            skipped, data_name, data_home = [], name, "engine"
        else:
            raise PackError(f"{name}: {config_path} does not exist; --data-only saves what the data folder holds")
        records = []
        for key, path in sorted(files.items()):
            data = path.read_bytes()
            records.append({"path": key, "size": len(data), "sha256": _sha(data)})
            payload.append((f"projects/{name}/{key}", data))
        config_name = config_path.name if cfg is not None else ""
        entries.append({"name": name, "data_name": data_name, "data_home": data_home,
                        "config": config_name, "files": records})
        report["projects"].append({"name": name, "files": len(records), "bytes": sum(r["size"] for r in records)})
        report["skipped"] += [f"{name}: {s}" for s in skipped]
    manifest = {"schema": SCHEMA, "tool_version": __version__,
                "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "projects": entries}
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_name(out.name + ".part")
    # bzip2: catalogue and state JSON pack about 20% smaller than deflate (the demo pack stays under 2 MB);
    # every Python zipfile reads it, so older versions still import these packs.
    with zipfile.ZipFile(partial, "w", zipfile.ZIP_BZIP2, compresslevel=9) as zf:
        zf.writestr(_MANIFEST, json.dumps(manifest, indent=1, ensure_ascii=False))
        for arcname, data in payload:
            zf.writestr(arcname, data)
    partial.replace(out)
    return report


def _safe_rel(value: str) -> PurePosixPath:
    rel = PurePosixPath(value)
    bad = (not value or "\\" in value or ":" in value or rel.is_absolute()
           or any(p in ("", ".", "..") or p.rstrip(". ") != p or _WINDOWS_ALIAS.match(p)
                  for p in value.split("/")))
    if bad or not _allowed(rel) or rel.parts[0] not in ("repo", "data") or len(rel.parts) < 2:
        raise PackError(f"unsafe or forbidden path in pack: {value!r}")
    return rel


def read_pack(path: Path) -> dict[str, Any]:
    """The validated manifest. Raises :class:`PackError` for anything unexpected."""
    try:
        with zipfile.ZipFile(path) as zf:
            infos = {i.filename: i for i in zf.infolist()}
            if len(infos) > MAX_FILES or sum(i.file_size for i in infos.values()) > MAX_TOTAL_BYTES:
                raise PackError("pack is too large")
            manifest = json.loads(zf.read(_MANIFEST).decode("utf-8"))
    except (OSError, KeyError, zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PackError(f"{path} is not a readable {PACK_SUFFIX} file: {exc}") from exc
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA or not manifest.get("projects"):
        raise PackError(f"{path}: unsupported pack format")
    seen: set[str] = set()
    for project in manifest["projects"]:
        for key in ("name", "data_name"):
            value = str(project.get(key) or "")
            if not _NAME_RE.fullmatch(value) or value.rstrip(". ") != value:
                raise PackError(f"{path}: bad project name {value!r}")
        if project["name"] in seen:
            raise PackError(f"{path}: project {project['name']!r} appears twice")
        seen.add(project["name"])
        config = project.get("config") or ""
        if config and (PurePosixPath(config).name != config or not config.endswith(".toml")):
            raise PackError(f"{path}: bad config name {config!r}")
        for record in project.get("files") or []:
            _safe_rel(str(record.get("path") or ""))
            if f"projects/{project['name']}/{record['path']}" not in infos:
                raise PackError(f"{path}: missing {record['path']}")
    return manifest


def _risky_settings(text: str) -> list[str]:
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return []
    found: list[str] = []

    def walk(node: Any, trail: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                where = f"{trail}.{key}" if trail else str(key)
                if key in _RISKY_KEYS and value:
                    found.append(f"{where} = {value!r}"[:200])
                else:
                    walk(value, where)
        elif isinstance(node, list):
            for item in node:
                walk(item, trail)
        elif isinstance(node, str) and (Path(node).is_absolute() or node.startswith(("~", "../"))):
            found.append(f"{trail} points outside the project: {node}"[:200])

    walk(raw, "")
    return found


@dataclass
class ProjectPlan:
    source: str  # name inside the pack
    name: str  # name it will be registered under
    data_name: str
    dest: Path
    data_dir: Path
    config: str
    files: list[dict[str, Any]]
    clashes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def target(self, key: str) -> Path:
        section, _, rel = key.partition("/")
        return (self.dest if section == "repo" else self.data_dir) / rel

    def to_dict(self) -> dict[str, Any]:
        return {"source": self.source, "name": self.name, "dest": str(self.dest), "data_dir": str(self.data_dir),
                "files": len(self.files), "clashes": self.clashes, "warnings": self.warnings}


def _differs(path: Path, sha: str) -> bool:
    return path.is_file() and _sha(path.read_bytes()) != sha


def _data_dir_of(entry: Any) -> Path | None:
    """The data folder a registered project uses (the default one when its config cannot be read)."""
    try:
        return load_config(entry.config_path).data_root().resolve()
    except (ConfigError, OSError, ValueError):
        return (registry_home() / "data" / entry.name).resolve()


def plan_unpack(path: Path, *, project: str | None = None, dest: Path | None = None,
                as_name: str | None = None, replace: bool = False) -> list[ProjectPlan]:
    """What unpacking would do and what is in the way. Writes nothing."""
    manifest = read_pack(path)
    chosen = [p for p in manifest["projects"] if project in (None, p["name"])]
    if not chosen:
        raise PackError(f"no project {project!r} in the pack")
    if (dest or as_name) and len(chosen) > 1:
        raise PackError("--dest and --as work on one project: add --project NAME")
    if as_name and replace:
        raise PackError("use --as (a second copy) or --replace, not both")
    if as_name and not _NAME_RE.fullmatch(as_name):
        raise PackError(f"bad project name {as_name!r}")
    registry = load_registry()
    plans: list[ProjectPlan] = []
    with zipfile.ZipFile(path) as zf:
        for entry in chosen:
            name = as_name or entry["name"]
            data_name = as_name or entry["data_name"]
            known = registry.get(name)
            if dest is not None:
                target = Path(dest).expanduser().resolve()
            elif replace and known is not None:
                target = known.root
            else:
                target = registry_home() / "projects" / name
            data_dir = target if entry["data_home"] == "project" else registry_home() / "data" / data_name
            plan = ProjectPlan(entry["name"], name, data_name, target, data_dir, entry["config"], entry["files"])
            if not plan.config:
                plan.warnings.append("data only: no config file, so the project is restored but not registered")
            if known is not None and plan.config:
                plan.clashes.append(f"a project named {name!r} is already registered at {known.root}")
            for other, item in registry.items():
                if other != name and plan.config and item.root.resolve() == target.resolve():
                    raise PackError(f"{target} is already registered as {other!r}")
            for other, item in registry.items():
                if other != name and data_dir != target and _data_dir_of(item) == data_dir.resolve():
                    raise PackError(f"{data_dir} belongs to the project {other!r}; nothing was written")
            if data_dir != target and data_dir.is_dir() and any(data_dir.iterdir()):
                plan.clashes.append(f"the data folder {data_dir} already holds data")
            changed = [r["path"] for r in plan.files if _differs(plan.target(r["path"]), r["sha256"])]
            if changed:
                plan.clashes.append(f"{len(changed)} existing file(s) differ, e.g. {', '.join(changed[:3])}")
            if plan.config:
                key = f"repo/{plan.config}"
                if not any(r["path"] == key for r in plan.files):
                    raise PackError(f"{entry['name']}: the pack has no {plan.config}")
                text = zf.read(f"projects/{entry['name']}/{key}").decode("utf-8", "replace")
                plan.warnings += [f"check this setting before running: {s}" for s in _risky_settings(text)]
            plans.append(plan)
    return plans


def _rename_in_config(text: str, new: str) -> str:
    section = re.search(r"(?ms)^\[project\][^\n]*\n(.*?)(?=^\[|\Z)", text)
    if section:
        body, count = re.subn(r'(?m)^(\s*name\s*=\s*)("[^"\n]*"|\'[^\'\n]*\')', lambda m: f'{m[1]}"{new}"',
                              section[1], count=1)
        if count:
            return text[: section.start(1)] + body + text[section.end(1):]
    raise PackError("could not rename the project in its config; edit [project] name by hand")


def _backup(plan: ProjectPlan) -> Path | None:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out = registry_home() / "backups" / f"{plan.name}-{stamp}{PACK_SUFFIX}"
    known = load_registry().get(plan.name)
    if known is not None and known.config_path.is_file():
        pack_projects([plan.name], out)
    elif plan.data_dir.is_dir() and plan.data_dir != plan.dest:
        pack_projects([plan.data_name], out, data_only=True, configs={plan.data_name: plan.dest / CONFIG_FILENAME})
    else:
        return None
    return out


def _backup_files(plan: ProjectPlan, pack: Path | None) -> Path | None:
    """A zip of the files that would be replaced and are not in *pack*: a folder given with ``--dest`` belongs to no
    registered project, so the project backup does not hold it (code health A16)."""
    held: set[str] = set()
    if pack is not None:
        with zipfile.ZipFile(pack) as zf:
            manifest = json.loads(zf.read(_MANIFEST).decode("utf-8"))
        held = {r["sha256"] for p in manifest["projects"] for r in p["files"]}
    loose = []
    for record in plan.files:
        target = plan.target(record["path"])
        if _differs(target, record["sha256"]) and _sha(target.read_bytes()) not in held:
            loose.append((record["path"], target))
    if not loose:
        return None
    out = registry_home() / "backups" / f"{plan.name}-{datetime.now():%Y%m%d-%H%M%S-%f}-files.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, target in loose:
            zf.write(target, name)
    return out


def _roll_back(done: list[tuple[Path, Path | None]]) -> None:
    for target, previous in reversed(done):
        try:
            if previous is None:
                target.unlink(missing_ok=True)
            else:
                shutil.copy2(previous, target)
        except OSError:
            continue  # the backup pack still holds it


def unpack(path: Path, *, project: str | None = None, dest: Path | None = None,
           as_name: str | None = None, replace: bool = False) -> dict[str, Any]:
    """Unpack and register. Any clash without ``replace`` raises and writes nothing."""
    plans = plan_unpack(path, project=project, dest=dest, as_name=as_name, replace=replace)
    clashes = [f"{p.name}: {c}" for p in plans for c in p.clashes]
    if clashes and not replace:
        raise PackError("nothing was written:\n  " + "\n  ".join(clashes)
                        + "\nUse --as NEW_NAME for a second copy, or --replace (the current state is backed up first).")
    results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="llmpack-") as tmp, zipfile.ZipFile(path) as zf:
        staged: list[list[tuple[Path, Path]]] = []
        for index, plan in enumerate(plans):  # verify everything before the first real write
            moves = []
            for number, record in enumerate(plan.files):
                data = zf.read(f"projects/{plan.source}/{record['path']}")
                if len(data) != record["size"] or _sha(data) != record["sha256"]:
                    raise PackError(f"{record['path']} is damaged (hash mismatch); nothing was written")
                if as_name and record["path"] == f"repo/{plan.config}":
                    data = _rename_in_config(data.decode("utf-8"), as_name).encode("utf-8")
                target = plan.target(record["path"])
                base = plan.dest if record["path"].startswith("repo/") else plan.data_dir
                if _under(target, base) is None:  # a link inside the destination pointing away
                    raise PackError(f"{record['path']} would be written outside {base}")
                held = Path(tmp) / f"{index}-{number}"
                held.write_bytes(data)
                moves.append((held, target))
            staged.append(moves)
        done: list[tuple[Path, Path | None]] = []  # (target, its previous content) for the rollback
        backups = [_backup(plan) if replace and plan.clashes else None for plan in plans]
        extra = [_backup_files(plan, pack) if replace else None for plan, pack in zip(plans, backups)]
        try:
            for plan, moves, backup, files in zip(plans, staged, backups, extra):
                for held, target in moves:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    previous = None
                    if target.is_file():
                        previous = Path(tmp) / f"undo-{len(done)}"
                        shutil.copy2(target, previous)
                    done.append((target, previous))
                    shutil.move(str(held), str(target))
                results.append({**plan.to_dict(), "backup": str(backup) if backup else None,
                                "backup_files": str(files) if files else None})
        except OSError as exc:
            _roll_back(done)
            raise PackError(f"restore failed ({exc}); the previous files were restored") from exc
        for plan in plans:
            if plan.config:
                register_project(plan.name, plan.dest, plan.config, force=replace)
    return {"projects": results}
