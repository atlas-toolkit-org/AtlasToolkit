"""
Atlas projects: a whole working session in one file (.atlasproject), to save, back up and open again: the tools in
use with their input files, settings, each file's own view and the output settings, and the open workflow with the
files of its batch. Input files are referenced, never copied. docs/PROJECTS.md has the full specification.

The file is JSON (UTF-8), the family of .atlasflow and .atlaspreset:

    {"format": "atlas-toolkit.project", "format_version": 1, "readable_by": 1, "toolkit": "2.6.0",
     "name", "author", "notes", "created", "saved", "saved_as", "page",
     "files":     {"<absolute path>": {"rel": "inputs/head.stl", "size": 123, "mtime": 1.7e9}},
     "tools":     [{"tool", "tool_version", "values", "inputs": [{"path", "values"}], "selected", "output"}],
     "workflows": [{"workflow": <the .atlasflow document>, "source": "<its file or ''>", "batch": ["<path>"]}],
     "active_workflow": 0}

Growth:
    - readers ignore keys they do not know and write them back unchanged (`extra` at every level);
    - `format_version` changes only for a change older readers would get wrong, and MIGRATIONS brings older files
      up to date on reading; `readable_by` is the oldest format that can still use a file, so a newer file that only
      adds things opens in an older app (with a note), and one that does not is refused in words;
    - a tool's values load through Tool.load_values (its `migrate` hook, `former` names, checked values), so a tool
      that changed since never breaks the project; a tool this app does not have is kept as it was saved.

Paths: each one is kept absolute, and in the `files` table relative to the project's folder, with its size and
modification time. `locate` finds them again (absolute first; relative first when the project file has moved), and
what is still missing can be found by `search_folder` and `sibling_shift`, then rewritten everywhere by `remap`.

Back-ups of earlier saves, the autosave that recovers an unsaved session and the recent-projects list live here too.
No Qt: the CLI (`atlas-toolkit project check`) and the tests use it.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath
from typing import Callable, Iterator

from .params import AUTO, FileRef
from .paths import data_dir
from .settings import _write

FORMAT = "atlas-toolkit.project"
FORMAT_VERSION = 1
READABLE_BY = 1                 # the oldest format version that can use what this one writes
EXT = ".atlasproject"
BACKUPS_KEPT = 10
RECENT_KEPT = 10                # recent projects listed; pinned ones come on top of these
SEARCH_LIMIT = 200_000          # files looked at by one folder search
RECENT_KEY = "recent_projects"

# n -> fn(document at format n) -> document at format n + 1. Empty while there is one format.
MIGRATIONS: dict[int, Callable[[dict], dict]] = {}


class ProjectError(ValueError):
    """A project file that cannot be read, said in words for the person opening it."""


def _toolkit_version() -> str:
    from ..version import __version__
    return __version__


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def _split(d: dict, known: tuple) -> tuple[dict, dict]:
    d = d if isinstance(d, dict) else {}
    return {k: d[k] for k in known if k in d}, {k: v for k, v in d.items() if k not in known}


# ============================================================================ the model
@dataclass
class InputState:
    path: str
    values: dict = field(default_factory=dict)      # this file's own (per-input) values, JSON form; empty: inherited
    extra: dict = field(default_factory=dict)

    KNOWN = ("path", "values")

    def to_dict(self) -> dict:
        d = {"path": self.path}
        if self.values:
            d["values"] = dict(self.values)
        return {**self.extra, **d}

    @classmethod
    def from_dict(cls, d) -> "InputState":
        if isinstance(d, str):
            d = {"path": d}
        known, extra = _split(d, cls.KNOWN)
        return cls(str(known.get("path") or ""), dict(known.get("values") or {}), extra)


@dataclass
class ToolState:
    tool: str
    tool_version: str = ""
    values: dict = field(default_factory=dict)      # the shared values, JSON form (Param.to_json, or "auto")
    inputs: list = field(default_factory=list)      # [InputState], in the page's order
    selected: str = ""                              # the input shown
    output: dict = field(default_factory=dict)      # {"mode": next|folder, "dir", "name", "format"}
    extra: dict = field(default_factory=dict)

    KNOWN = ("tool", "tool_version", "values", "inputs", "selected", "output")

    def to_dict(self) -> dict:
        d = {"tool": self.tool, "tool_version": self.tool_version, "values": dict(self.values),
             "inputs": [i.to_dict() for i in self.inputs], "selected": self.selected, "output": dict(self.output)}
        return {**self.extra, **d}

    @classmethod
    def from_dict(cls, d) -> "ToolState":
        known, extra = _split(d, cls.KNOWN)
        return cls(str(known.get("tool") or ""), str(known.get("tool_version") or ""),
                   dict(known.get("values") or {}),
                   [InputState.from_dict(i) for i in known.get("inputs") or [] if isinstance(i, (dict, str))],
                   str(known.get("selected") or ""), dict(known.get("output") or {}), extra)


@dataclass
class WorkflowState:
    workflow: dict = field(default_factory=dict)    # the .atlasflow document, as Workflow.to_dict() writes it
    source: str = ""                                # the .atlasflow it was opened from ("" : never saved alone)
    batch: list = field(default_factory=list)       # the files of a run, in order
    extra: dict = field(default_factory=dict)

    KNOWN = ("workflow", "source", "batch")

    def to_dict(self) -> dict:
        d = {"workflow": self.workflow, "source": self.source, "batch": list(self.batch)}
        return {**self.extra, **d}

    @classmethod
    def from_dict(cls, d) -> "WorkflowState":
        known, extra = _split(d, cls.KNOWN)
        return cls(dict(known.get("workflow") or {}), str(known.get("source") or ""),
                   [str(p) for p in known.get("batch") or [] if p], extra)


@dataclass
class FileEntry:
    rel: str = ""                   # relative to the project's folder, with "/" ("" : another drive)
    size: int | None = None
    mtime: float | None = None
    extra: dict = field(default_factory=dict)

    KNOWN = ("rel", "size", "mtime")

    def to_dict(self) -> dict:
        d = {"rel": self.rel}
        if self.size is not None:
            d["size"] = self.size
        if self.mtime is not None:
            d["mtime"] = round(self.mtime, 3)
        return {**self.extra, **d}

    @classmethod
    def from_dict(cls, d) -> "FileEntry":
        known, extra = _split(d, cls.KNOWN)
        size, mtime = known.get("size"), known.get("mtime")
        return cls(str(known.get("rel") or ""), int(size) if isinstance(size, (int, float)) else None,
                   float(mtime) if isinstance(mtime, (int, float)) else None, extra)


@dataclass
class Project:
    name: str = ""
    author: str = ""                # who made it: optional, free text (added in 2.6.0)
    notes: str = ""
    page: str = ""                  # "home" | "workflows" | "activity" | "tool:<id>" | "project"
    tools: list = field(default_factory=list)       # [ToolState]
    workflows: list = field(default_factory=list)   # [WorkflowState], in the order of the Workflows page's tabs
    active_workflow: int = 0                        # the one shown (an index into workflows; added in 2.6.0)
    files: dict = field(default_factory=dict)       # {absolute path: FileEntry}
    created: str = ""
    saved: str = ""
    saved_as: str = ""
    toolkit: str = ""
    extra: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)    # said when it was read (never saved)

    KNOWN = ("format", "format_version", "readable_by", "toolkit", "name", "author", "notes", "page", "tools", "workflows",
             "active_workflow", "files", "created", "saved", "saved_as")

    def tool(self, tool_id: str) -> ToolState | None:
        return next((t for t in self.tools if t.tool == tool_id), None)

    # ------------------------------------------------------------------ JSON
    def to_dict(self, base: Path | None = None, reg=None) -> dict:
        """The document. `base` is the project's folder: the files table gets each path relative to it."""
        files = {}
        for path in referenced(self, reg):
            if path in files:
                continue
            old = self.files.get(path) or FileEntry()
            entry = FileEntry(old.rel, old.size, old.mtime, dict(old.extra))
            p = native(path)
            if p is not None:
                try:
                    st = p.stat()
                    entry.size, entry.mtime = (st.st_size if p.is_file() else None), st.st_mtime
                except OSError:
                    pass                      # missing: keep what was known
                if base is not None:
                    entry.rel = relative(p, base) or entry.rel
            files[path] = entry
        d = {"format": FORMAT, "format_version": FORMAT_VERSION, "readable_by": READABLE_BY,
             "toolkit": self.toolkit or _toolkit_version(), "name": self.name, "author": self.author,
             "notes": self.notes,
             "created": self.created, "saved": self.saved, "saved_as": self.saved_as, "page": self.page,
             "files": {k: v.to_dict() for k, v in files.items()},
             "tools": [t.to_dict() for t in self.tools],
             "workflows": [w.to_dict() for w in self.workflows],
             "active_workflow": self.active_workflow}
        return {**self.extra, **d}

    @classmethod
    def from_dict(cls, data, where: str = "") -> "Project":
        data, warnings = upgrade(data, where)
        known, extra = _split(data, cls.KNOWN)
        for k in ("format", "format_version", "readable_by"):
            known.pop(k, None)
        files = known.get("files") if isinstance(known.get("files"), dict) else {}
        flows = [WorkflowState.from_dict(w) for w in known.get("workflows") or [] if isinstance(w, dict)]
        active = known.get("active_workflow")
        active = min(max(active, 0), max(len(flows) - 1, 0)) if isinstance(active, int) and             not isinstance(active, bool) else 0
        return cls(name=str(known.get("name") or ""), author=str(known.get("author") or ""),
                   notes=str(known.get("notes") or ""),
                   page=str(known.get("page") or ""),
                   tools=[ToolState.from_dict(t) for t in known.get("tools") or [] if isinstance(t, dict)],
                   workflows=flows, active_workflow=active,
                   files={str(k): FileEntry.from_dict(v) for k, v in files.items()},
                   created=str(known.get("created") or ""), saved=str(known.get("saved") or ""),
                   saved_as=str(known.get("saved_as") or ""), toolkit=str(known.get("toolkit") or ""),
                   extra=extra, warnings=warnings)


def upgrade(data, where: str = "") -> tuple[dict, list[str]]:
    """The document brought to this format, and what to tell the person (a file from a newer version)."""
    what = f"{where} is" if where else "This is"
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ProjectError(f"{what} not an Atlas project.")
    try:
        version = int(data.get("format_version", 1))
        readable_by = int(data.get("readable_by", version))
    except (TypeError, ValueError):
        raise ProjectError(f"{what} an Atlas project with an unreadable format version.") from None
    made_by = data.get("toolkit") or "a newer version"
    if version > FORMAT_VERSION:
        if readable_by > FORMAT_VERSION:
            raise ProjectError(f"{what} an Atlas project saved by Atlas Toolkit {made_by}, in a form this version "
                               f"cannot read. Update Atlas Toolkit to open it.")
        return dict(data), [f"Saved by Atlas Toolkit {made_by}: what this version does not know is kept as it is "
                            f"but not used."]
    data = dict(data)
    while version < FORMAT_VERSION:
        step = MIGRATIONS.get(version)
        if step is None:
            raise ProjectError(f"{what} an Atlas project in format {version}, which this version cannot bring up "
                               f"to date.")
        data = step(data)
        version += 1
        data["format_version"] = version
    return data, []


# ============================================================================ files
def read(path) -> Project:
    """The project in `path`. ProjectError, in words, when it cannot be read."""
    path = Path(path)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        raise ProjectError(f"{path.name} was not found.") from None
    except OSError as e:
        raise ProjectError(f"{path.name} could not be read: {e.strerror or e}.") from None
    if raw[:2] == b"PK":
        raise ProjectError(f"{path.name} is a packed project (the project and its files in one archive), made by a "
                           f"newer Atlas Toolkit. Update Atlas Toolkit to open it.")
    if not raw.strip():
        raise ProjectError(f"{path.name} is empty.")
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        raise ProjectError(f"{path.name} is not an Atlas project (it is not text).") from None
    except ValueError as e:
        raise ProjectError(f"{path.name} is damaged or incomplete (line {getattr(e, 'lineno', '?')}): it could not "
                           f"be read. An earlier version may be among its back-ups.") from None
    return Project.from_dict(data, path.name)


def with_ext(path) -> Path:
    path = Path(path)
    return path if path.suffix.lower() == EXT else path.with_name(path.name + EXT)


def write(project: Project, path, reg=None, backup: bool = True) -> Path:
    """Save `project` to `path` (the extension added when missing), keeping the file that was there as a back-up.
    Atomic: a crash never leaves half a project."""
    path = with_ext(path).absolute()
    if backup and path.is_file():
        try:
            make_backup(path)
        except OSError:
            pass                       # a back-up that cannot be made never stops a save
    now = _now()
    project.created = project.created or now
    project.saved = now
    project.saved_as = str(path)
    project.toolkit = _toolkit_version()
    project.name = path.stem
    data = project.to_dict(path.parent, reg)
    project.files = {k: FileEntry.from_dict(v) for k, v in data["files"].items()}
    _write(path, data)
    return path


def canonical(project: Project, reg=None) -> str:
    """The project's content, for telling whether it changed: what a save writes, less the save's own marks."""
    d = project.to_dict(None, reg)
    for k in ("saved", "saved_as", "created", "toolkit", "files", "name", "active_workflow"):
        d.pop(k, None)
    return json.dumps(d, sort_keys=True, default=str)


# ------------------------------------------------------------------ back-ups
def backup_dir(path) -> Path:
    path = Path(path).absolute()
    digest = hashlib.sha1(same_key(str(path)).encode("utf-8")).hexdigest()[:8]
    return data_dir() / "projects" / "backups" / f"{path.stem}-{digest}"


def make_backup(path) -> Path:
    """Copy the saved `path` among its back-ups (the newest BACKUPS_KEPT are kept). The name carries the time of
    the copy to the nanosecond, so names sort in the order the back-ups were made; the copy keeps the file's own
    modification time (when that version was saved)."""
    from .prefs import stamp
    path = Path(path)
    folder = backup_dir(path)
    folder.mkdir(parents=True, exist_ok=True)
    t = time.time_ns()
    out = folder / f"{path.stem}-{stamp(t / 1e9)}-{t % 1_000_000_000:09d}{EXT}"
    while out.exists():
        t += 1
        out = folder / f"{path.stem}-{stamp(t / 1e9)}-{t % 1_000_000_000:09d}{EXT}"
    shutil.copy2(path, out)
    for old in backups_for(path)[BACKUPS_KEPT:]:
        old.unlink(missing_ok=True)
    return out


def backups_for(path) -> list[Path]:
    """The back-ups of `path`, newest first."""
    folder = backup_dir(path)
    try:
        found = [p for p in folder.iterdir() if p.suffix.lower() == EXT]
    except OSError:
        return []
    return sorted(found, key=lambda p: p.name, reverse=True)


def backups_root() -> Path:
    return data_dir() / "projects" / "backups"


# ------------------------------------------------------------------ autosave (recovery)
def autosave_path() -> Path:
    return data_dir() / "projects" / f"autosave{EXT}"


def write_autosave(project: Project, of: str = "", reg=None) -> None:
    """Keep the unsaved session where the next start finds it if the app does not close properly."""
    base = Path(of).parent if of else None
    data = project.to_dict(base, reg)
    data["autosave_of"] = of
    data["autosaved"] = _now()
    _write(autosave_path(), data)


def read_autosave() -> tuple[Project, str] | None:
    """The session an earlier run left unsaved, and the project file it belonged to ("" : never saved); None when
    there is none (or it cannot be read)."""
    p = autosave_path()
    if not p.is_file():
        return None
    try:
        project = read(p)
    except ProjectError:
        return None
    of = str(project.extra.pop("autosave_of", "") or "")
    project.extra.pop("autosaved", None)
    return project, of


def clear_autosave() -> None:
    try:
        autosave_path().unlink(missing_ok=True)
    except OSError:
        pass


# ------------------------------------------------------------------ recent projects (in app.json)
def recent(settings) -> list[dict]:
    """[{"path", "pinned", "opened"}]: pinned first, then the most recently opened."""
    out, seen = [], set()
    for e in settings.get(RECENT_KEY) or []:
        if not isinstance(e, dict) or not e.get("path"):
            continue
        k = same_key(str(e["path"]))
        if k in seen:
            continue
        seen.add(k)
        out.append({"path": str(e["path"]), "pinned": bool(e.get("pinned")), "opened": float(e.get("opened") or 0)})
    out.sort(key=lambda e: (not e["pinned"], -e["opened"]))
    pinned = [e for e in out if e["pinned"]]
    return pinned + [e for e in out if not e["pinned"]][:RECENT_KEPT]


def add_recent(settings, path) -> None:
    path = str(Path(path).absolute())
    items = recent(settings)
    old = next((e for e in items if same_key(e["path"]) == same_key(path)), None)
    items = [e for e in items if e is not old]
    items.append({"path": path, "pinned": bool(old and old["pinned"]), "opened": time.time()})
    settings.set(RECENT_KEY, items)
    settings.set(RECENT_KEY, recent(settings))


def forget_recent(settings, path) -> None:
    settings.set(RECENT_KEY, [e for e in recent(settings) if same_key(e["path"]) != same_key(str(path))])


def pin_recent(settings, path, on: bool = True) -> None:
    items = recent(settings)
    for e in items:
        if same_key(e["path"]) == same_key(str(path)):
            e["pinned"] = bool(on)
    settings.set(RECENT_KEY, items)


# ============================================================================ paths
def same_key(text: str) -> str:
    """Names that are one file on this system's disks: case makes a difference only on Linux."""
    text = os.path.normpath(text) if text else text
    return text if sys.platform.startswith("linux") else text.lower()


def real_key(text: str) -> str:
    """One spelling for a file however it was written, to compare paths from different places: links and Windows'
    short 8.3 names (PROGRA~1) resolved as far as the path exists, then same_key. Tool pages key their
    files by Path.resolve(), the Library and workflows as they were given: this is where they meet."""
    if not text:
        return text
    try:
        return same_key(os.path.realpath(text))
    except (OSError, ValueError):
        return same_key(text)


class PathMap(dict):
    """{old path: new path} (files found somewhere else) that also finds an old path written another way: a short
    8.3 name, through a link, or in other case where the disk ignores it. get() and `in` look it up both ways."""

    def __init__(self, mapping=()):
        super().__init__(mapping)
        self._canon = {real_key(k): v for k, v in self.items() if isinstance(k, str)}

    def get(self, path, default=None):
        if not isinstance(path, str) or not path:
            return default
        if dict.__contains__(self, path):
            return self[path]
        return self._canon.get(real_key(path), default)

    def __contains__(self, path) -> bool:
        return self.get(path) is not None


def foreign(path: str) -> bool:
    """A Windows path read on Linux or macOS (or a POSIX one on Windows): it cannot be opened as it is."""
    if not path:
        return False
    if sys.platform == "win32":
        return path.startswith("/")
    return "\\" in path or (len(path) > 1 and path[1] == ":")


def native(path: str) -> Path | None:
    """`path` as this system can open it, or None for a path from another system."""
    return None if not path or foreign(path) else Path(path)


def base_name(path: str) -> str:
    return (PureWindowsPath(path) if "\\" in path or (len(path) > 1 and path[1] == ":") else Path(path)).name


def relative(path: Path, base: Path) -> str:
    """`path` relative to `base` with "/", or "" when there is no such path (another drive)."""
    try:
        return Path(os.path.relpath(Path(path).absolute(), Path(base).absolute())).as_posix()
    except ValueError:
        return ""


@dataclass
class Slot:
    """One place in a project that holds a path."""
    path: str
    kind: str                     # input | setting | folder | workflow-input | workflow-setting | workflow-folder | batch
    user: str                     # who uses it, in words: "Contour Lines", "Workflow · Shape Cutter"
    set: Callable[[str], None]

    @property
    def is_folder(self) -> bool:
        return self.kind in ("folder", "workflow-folder")


def _tool_name(reg, tool_id: str) -> str:
    t = reg.tools.get(tool_id) if reg is not None else None
    return t.name if t is not None else tool_id


def _fileref_keys(reg, tool_id: str) -> dict:
    t = reg.tools.get(tool_id) if reg is not None else None
    return {p.key: p.label for p in t.param_list if isinstance(p, FileRef)} if t is not None else {}


def slots(project: Project, reg=None) -> Iterator[Slot]:
    """Every place in `project` that holds a path, found by schema: inputs, file settings (FileRef, with `reg`),
    output folders, and in workflows the fixed inputs, file settings, save folders and the batch."""
    for ts in project.tools:
        name = _tool_name(reg, ts.tool)
        for inp in ts.inputs:
            def set_input(v, inp=inp, ts=ts):
                if ts.selected == inp.path:
                    ts.selected = v
                inp.path = v
            if inp.path:
                yield Slot(inp.path, "input", name, set_input)
        for key, label in _fileref_keys(reg, ts.tool).items():
            v = ts.values.get(key)
            if isinstance(v, str) and v and v != AUTO:
                yield Slot(v, "setting", f"{name} · {label}", lambda x, ts=ts, key=key: ts.values.__setitem__(key, x))
        d = ts.output.get("dir")
        if isinstance(d, str) and d and ts.output.get("mode") == "folder":   # a remembered folder not in use: none
            yield Slot(d, "folder", f"{name} · output folder", lambda x, ts=ts: ts.output.__setitem__("dir", x))
    names = [ws.workflow.get("name") or "Workflow" for ws in project.workflows]
    for i, ws in enumerate(project.workflows):
        wname = names[i]
        if names.count(wname) > 1:            # two workflows of one name: tell them apart
            wname = f"{wname} ({names[:i + 1].count(wname)})"
        for node in ws.workflow.get("nodes") or []:
            if not isinstance(node, dict):
                continue
            label = node.get("label") or (_tool_name(reg, node.get("tool", "")) if node.get("type") == "tool"
                                          else node.get("type", ""))
            where = f"{wname} · {label}"
            if node.get("type") == "input" and node.get("mode") == "fixed" and node.get("path"):
                yield Slot(node["path"], "workflow-input", where, lambda x, n=node: n.__setitem__("path", x))
            elif node.get("type") == "save" and node.get("where") == "folder" and node.get("folder"):
                yield Slot(node["folder"], "workflow-folder", where, lambda x, n=node: n.__setitem__("folder", x))
            elif node.get("type") == "tool":
                values = node.get("values") or {}
                for key, plabel in _fileref_keys(reg, node.get("tool", "")).items():
                    v = values.get(key)
                    if isinstance(v, str) and v and v != AUTO:
                        yield Slot(v, "workflow-setting", f"{where} · {plabel}",
                                   lambda x, values=values, key=key: values.__setitem__(key, x))
        for i, p in enumerate(ws.batch):
            yield Slot(p, "batch", f"{wname} · files to run", lambda x, ws=ws, i=i: ws.batch.__setitem__(i, x))
        own = ws.workflow.get("per_file")          # each batch file's own settings, keyed by the file
        if isinstance(own, dict):
            nodes = {n.get("id"): n for n in ws.workflow.get("nodes") or [] if isinstance(n, dict)}
            for f in list(own):
                steps = own.get(f)
                if not isinstance(steps, dict):
                    continue

                def rename(x, own=own, f=f):
                    moved = own.pop(f, {})
                    for nid, vals in moved.items():          # the same file under two names: merge
                        own.setdefault(x, {}).setdefault(nid, {}).update(vals)
                yield Slot(f, "batch", f"{wname} · files to run", rename)
                for nid, vals in steps.items():
                    node = nodes.get(nid) or {}
                    if not isinstance(vals, dict) or node.get("type") != "tool":
                        continue
                    label = node.get("label") or _tool_name(reg, node.get("tool", ""))
                    for key, plabel in _fileref_keys(reg, node.get("tool", "")).items():
                        v = vals.get(key)
                        if isinstance(v, str) and v and v != AUTO:
                            yield Slot(v, "workflow-setting", f"{wname} · {label} · {plabel} ({base_name(f)})",
                                       lambda x, vals=vals, key=key: vals.__setitem__(key, x))


def referenced(project: Project, reg=None) -> list[str]:
    """Every path the project names, once each, in order."""
    out, seen = [], set()
    for s in slots(project, reg):
        if s.path not in seen:
            seen.add(s.path)
            out.append(s.path)
    return out


@dataclass
class FileStatus:
    path: str                     # as the project names it
    found: str = ""               # where it is now ("" : missing)
    how: str = ""                 # here | relative | located | missing
    folder: bool = False
    changed: bool = False         # found, but not the size it had when saved
    users: list = field(default_factory=list)

    @property
    def missing(self) -> bool:
        return not self.found

    @property
    def name(self) -> str:
        return base_name(self.path)


def _exists(p: Path | None, folder: bool) -> bool:
    try:
        return p is not None and (p.is_dir() if folder else p.is_file())
    except OSError:
        return False


def locate(project: Project, project_path=None, reg=None) -> list[FileStatus]:
    """Where each path of `project` is now. Absolute first, then relative to the project's folder; relative first
    when the project file is no longer where it was saved (its files have probably travelled with it)."""
    here = Path(project_path).absolute() if project_path else None
    moved = bool(here and project.saved_as and real_key(project.saved_as) != real_key(str(here)))
    out: dict[str, FileStatus] = {}          # one per file, however each place spells it
    for s in slots(project, reg):
        key = real_key(s.path)
        st = out.get(key)
        if st is None:
            st = out[key] = FileStatus(s.path, folder=s.is_folder)
            entry = project.files.get(s.path)
            absolute = native(s.path)
            rel = (here.parent / entry.rel) if (here and entry and entry.rel) else None
            tries = [(rel, "relative"), (absolute, "here")] if moved else [(absolute, "here"), (rel, "relative")]
            for cand, how in tries:
                if _exists(cand, st.folder):
                    st.found, st.how = (s.path if how == "here" else os.path.normpath(cand)), how
                    break
            else:
                st.how = "missing"
            if st.found and not st.folder and entry and entry.size is not None:
                try:
                    st.changed = Path(st.found).stat().st_size != entry.size
                except OSError:
                    pass
        if s.user not in st.users:
            st.users.append(s.user)
    return list(out.values())


def missing(statuses: list[FileStatus]) -> list[FileStatus]:
    """The files (not folders: an output folder is made when a run needs it) that were not found."""
    return [s for s in statuses if s.missing and not s.folder]


def found_map(statuses: list[FileStatus]) -> dict[str, str]:
    """{path as saved: where it is now} for every path found somewhere else."""
    return {s.path: s.found for s in statuses if s.found and s.found != s.path}


def search_folder(wanted: dict[str, int | None], folder, limit: int = SEARCH_LIMIT,
                  cancelled: Callable[[], bool] | None = None) -> dict[str, str]:
    """Look in `folder` and below for files by name: {path as saved: size or None} -> {path as saved: found}. A file
    of the same size wins over one that only has the name."""
    by_name: dict[str, list[str]] = {}
    for p in wanted:
        by_name.setdefault(same_key(base_name(p)), []).append(p)
    out: dict[str, str] = {}
    exact: set = set()
    seen = 0
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        for f in sorted(files):
            seen += 1
            for p in by_name.get(same_key(f), ()):
                if p in exact:
                    continue
                full = os.path.join(root, f)
                size = wanted[p]
                try:
                    same_size = size is not None and os.path.getsize(full) == size
                except OSError:
                    continue
                if same_size:
                    out[p] = full
                    exact.add(p)
                elif p not in out:
                    out[p] = full
            if seen >= limit or len(exact) == len(wanted) or (cancelled and seen % 500 == 0 and cancelled()):
                return out
    return out


def sibling_shift(old: str, new: str, others: list[str]) -> dict[str, str]:
    """One file `old` was found at `new`: the others that moved the same way. Each is looked for where the folder
    shift puts it (old folder -> new folder, keeping the subfolders), then by name beside `new`."""
    out = {}
    old_dir = PureWindowsPath(old).parent if "\\" in old else Path(old).parent
    new_dir = Path(new).parent
    for p in others:
        if p == old:
            continue
        pp = PureWindowsPath(p) if "\\" in p else Path(p)
        cands = []
        try:
            cands.append(new_dir / pp.relative_to(old_dir).as_posix())
        except ValueError:
            pass
        cands.append(new_dir / pp.name)
        for c in cands:
            if c.is_file():
                out[p] = str(c)
                break
    return out


def remap(project: Project, mapping: dict[str, str], reg=None) -> int:
    """Rewrite every path of `project` that `mapping` names; the files table follows. How many places changed."""
    if not mapping:
        return 0
    mapping = mapping if isinstance(mapping, PathMap) else PathMap(mapping)
    n = 0
    for s in list(slots(project, reg)):
        new = mapping.get(s.path)
        if new and new != s.path:
            s.set(new)
            n += 1
    for old in list(project.files):
        new = mapping.get(old)
        if new and new != old:
            entry = project.files.pop(old)
            if new not in project.files:
                project.files[new] = FileEntry(size=entry.size, mtime=entry.mtime, extra=entry.extra)
    return n


# ============================================================================ values
def json_values(tool, values: dict, keys=None) -> dict:
    """`values` in the form a project keeps (Param.to_json; "auto" as it is), the keys of `keys` only when given."""
    out = {}
    for p in tool.param_list:
        if p.key not in values or (keys is not None and p.key not in keys):
            continue
        v = values[p.key]
        out[p.key] = v if (isinstance(v, str) and v == AUTO) else p.to_json(v)
    return out


def tool_values(ts: ToolState, reg) -> tuple[object, dict, list[str]]:
    """(tool or None, values, problems) for a tool's saved state: None when this app has no such tool (its state
    stays in the project as it was saved)."""
    tool = reg.tools.get(ts.tool) if reg is not None else None
    if tool is None:
        return None, {}, [f"{ts.tool} is not available in this version of Atlas Toolkit: its settings are kept in "
                          f"the project, unused."]
    values, problems = tool.load_values(ts.values, ts.tool_version)
    if ts.tool_version and ts.tool_version != tool.version:
        problems = [f"set up with {tool.name} {ts.tool_version}; this is {tool.version}"] + problems
    return tool, values, problems


def input_values(tool, inp: InputState, from_version: str = "") -> dict:
    """A file's own (per-input) values, checked; {} when it has none or they no longer fit."""
    if not inp.values:
        return {}
    values, _problems = tool.load_values(inp.values, from_version)
    return {k: values[k] for k in tool.input_keys
            if k in inp.values or any(o in inp.values for o in tool.param(k).former)}


def summary(path, reg=None) -> dict:
    """What a recent-projects list says about `path`: name, saved, tools, files, missing; {"error"} when unreadable."""
    path = Path(path)
    try:
        project = read(path)
    except ProjectError as e:
        return {"name": path.stem, "error": str(e)}
    statuses = locate(project, path, reg)
    return {"name": project.name or path.stem, "saved": project.saved, "tools": len(project.tools),
            "workflows": len(project.workflows), "files": len([s for s in statuses if not s.folder]),
            "missing": len(missing(statuses)), "author": project.author, "notes": project.notes}


# ============================================================================ command line
def add_parser(sub) -> None:
    p = sub.add_parser("project", help="Atlas projects (.atlasproject): what a project holds and which of its files "
                                       "are missing")
    ps = p.add_subparsers(dest="action", required=True)
    c = ps.add_parser("check", help="list a project's tools and files and whether each file is found (exit 1 when "
                                    "one is missing, 2 when the project cannot be read)")
    c.add_argument("file")


def command(args, reg=None) -> int:
    if reg is None:
        from .registry import registry
        reg = registry()
    path = Path(args.file)
    try:
        project = read(path)
    except ProjectError as e:
        print(str(e), file=sys.stderr)
        return 2
    for w in project.warnings:
        print(f"note: {w}")
    print(f"{project.name or path.stem}  (saved {project.saved or 'never'} by Atlas Toolkit "
          f"{project.toolkit or '?'})")
    if project.author:
        print(f"  author: {project.author}")
    for ts in project.tools:
        t = reg.tools.get(ts.tool)
        name = f"{t.name} {ts.tool_version}" if t is not None else f"{ts.tool} (not available)"
        print(f"  {name}: {len(ts.inputs)} file{'s' if len(ts.inputs) != 1 else ''}")
    for ws in project.workflows:
        print(f"  workflow {ws.workflow.get('name') or ''}: {len(ws.batch)} file{'s' if len(ws.batch) != 1 else ''}")
    statuses = locate(project, path, reg)
    for s in statuses:
        if s.missing:
            state = "folder not found (made when a run needs it)" if s.folder else "MISSING"
        else:
            state = {"here": "found", "relative": f"found beside the project: {s.found}"}.get(s.how, s.how)
            if s.changed:
                state += " (changed since saved)"
        print(f"  {state:<10} {s.path}   [{', '.join(s.users)}]")
    gone = missing(statuses)
    if gone:
        print(f"{len(gone)} file{'s are' if len(gone) != 1 else ' is'} missing: the tools that use "
              f"{'them' if len(gone) != 1 else 'it'} will not run until located (open the project in the app).")
        return 1
    print("Every file is found.")
    return 0
