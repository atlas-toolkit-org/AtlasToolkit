"""
Inputs and outputs, shared by every tool: expand dropped files and folders, and decide where each output goes.

Each output is named by the tool's template ("{stem}_contours.svg") unless the user gives a file name of their own,
a template of NAME_FIELDS and the tool's parameter keys ("plot_{stem}", "{name}_{date}", "series"). The extension is
always the tool's (or the chosen format's). When several inputs are written at once:

    a name that is the same for every file ("series")    every file gets its number in the list: series-1, series-2
    two inputs that would still meet on one file          (the same stem from two folders into one folder) each gets
                                                          its number, so neither overwrites the other
    an output that would land on an input of the batch    gets -1 (-2 …): originals are never overwritten

Numbers are padded when there are ten files or more (-01 … -12), so they sort. What happens to a file that already
exists on disk is Setup's rule (core/prefs.plan), applied after this.
"""
from __future__ import annotations

import re
import time
from collections import Counter
from pathlib import Path

# the fields a file name of the user's own can use, besides the tool's parameter keys
NAME_FIELDS = {
    "name": "the tool's own name for it",
    "stem": "the input's name",
    "index": "its number in the list",
    "date": "today's date",
}
PER_FILE = ("name", "stem", "index")      # fields that differ from one input to the next
DEFAULT_NAME = "{name}"
_FIELD = re.compile(r"\{(\w*)\}")
_BAD_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_WINDOWS_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def expand_inputs(tool, paths, recursive: bool = False) -> list[Path]:
    """Files the tool accepts, from files and folders. A folder adds its own inputs, not earlier outputs."""
    found: list[Path] = []
    out_tail = tool.output.template.split("}")[-1].lower()   # "--nooverlap.svg", "_vox.stl" ...
    for p in map(Path, paths):
        if p.is_dir():
            it = p.rglob("*") if recursive else p.glob("*")
            for f in sorted(it):
                if f.is_file() and tool.inputs.accepts(f) and not (out_tail and f.name.lower().endswith(out_tail)):
                    found.append(f)
        elif p.is_file() and tool.inputs.accepts(p):
            found.append(p)
    seen, out = set(), []
    for f in found:
        key = str(f.resolve()).lower()
        if key not in seen:
            seen.add(key)
            out.append(f.resolve())
    return out


# ---------------------------------------------------------------------- a file name of the user's own
def is_default_name(template: str | None) -> bool:
    """No name of the user's own: the tool's template names the output."""
    return (template or "").strip() in ("", DEFAULT_NAME)


def name_fields(template: str) -> list[str]:
    return _FIELD.findall(template or "")


def name_error(tool, template: str | None) -> str:
    """Why `template` cannot name this tool's outputs ("" when it can). An empty one is the tool's own name."""
    t = (template or "").strip()
    if is_default_name(t):
        return ""
    allowed = set(NAME_FIELDS) | {p.key for p in tool.param_list}
    bad = [f for f in name_fields(t) if f not in allowed]
    if bad:
        return (f"{{{bad[0]}}} is not a field here: use {', '.join('{' + f + '}' for f in NAME_FIELDS)} or a "
                "setting's key.")
    rest = _FIELD.sub("", t)
    if "{" in rest or "}" in rest:
        return "A { or } is not closed: fields are written {name}, {stem}, {index} or {date}."
    if _BAD_CHARS.search(rest):
        return 'A file name cannot hold \\ / : * ? " < > |; the folder is chosen apart.'
    if not _strip_ext(tool, t, "").strip(" ."):
        return "The file name is empty."
    return ""


def _strip_ext(tool, template: str, ext: str) -> str:
    """'plot.svg' -> 'plot': the extension is the tool's, so one typed into the name is dropped."""
    for e in {ext, tool.output.ext, *tool.output.formats} - {""}:
        if template.lower().endswith(e.lower()):
            return template[: -len(e)]
    return template


def _clean(text: str) -> str:
    """A field's value made safe for a file name (a setting can hold any text)."""
    return _BAD_CHARS.sub("_", text)


def custom_name(tool, src: Path, values: dict, template: str, index: int = 1, total: int = 1, fmt: str = "",
                today: str | None = None) -> str:
    """The file name `template` gives the input `src` (number `index` of `total`), with the tool's extension."""
    from .tool import _fmt_name_value
    ext = (fmt or tool.output.ext).lower()
    default = tool.output.name_for(src, values, fmt or None)
    t = _strip_ext(tool, template.strip(), ext)
    width = len(str(total)) if total >= 10 else 1
    number = str(index).zfill(width)
    fields = {k: _clean(_fmt_name_value(v)) for k, v in (values or {}).items()}
    fields.update(name=Path(default).name[: -len(ext)] if default.lower().endswith(ext) else Path(default).stem,
                  stem=src.stem, index=number, date=today or time.strftime("%Y-%m-%d"))
    stem = _FIELD.sub(lambda m: fields.get(m.group(1), m.group(0)), t).strip().rstrip(". ")
    if not stem:
        stem = fields["name"]
    if total > 1 and not set(name_fields(t)) & set(PER_FILE):
        stem = f"{stem}-{number}"                  # one name for several files: each gets its number
    if stem.split(".")[0].lower() in _WINDOWS_RESERVED:
        stem = f"{stem}_"
    return stem + ext


# ---------------------------------------------------------------------- where each output goes
def _same_key(p: Path) -> str:
    """Paths that are one file on this system's disks."""
    from .workflow import same_file_key
    try:
        text = str(Path(p).resolve())
    except OSError:
        text = str(Path(p).absolute())
    return same_file_key(text)


def plan_outputs(tool, items: list, out_mode: str = "next", out_dir: str = "", fmt: str = "",
                 name: str = "", today: str | None = None) -> list[Path]:
    """Where each input goes, in the list's order: `items` is [(input path, its values)], `name` a file name of the
    user's own (empty: the tool's). See the module's docstring for how several files are kept apart."""
    total = len(items)
    custom = not is_default_name(name)
    width = len(str(total)) if total >= 10 else 1
    dsts: list[Path] = []
    for i, (src, values) in enumerate(items, 1):
        src = Path(src)
        fname = (custom_name(tool, src, values or {}, name, i, total, fmt, today) if custom
                 else tool.output.name_for(src, values or {}, fmt or None))
        folder = Path(out_dir) if (out_mode == "folder" and out_dir) else src.parent
        dsts.append(folder / fname)
    keys = [_same_key(d) for d in dsts]
    shared = Counter(keys)
    for i, d in enumerate(dsts):                    # two inputs onto one file: each gets its number
        if shared[keys[i]] > 1:
            dsts[i] = d.with_name(f"{d.stem}-{str(i + 1).zfill(width)}{d.suffix}")
    inputs = {_same_key(Path(src)) for src, _ in items}
    taken: set = set()
    for i, d in enumerate(dsts):                    # never over an input, never two outputs on one file
        cand, n = d, 1
        while _same_key(cand) in inputs or _same_key(cand) in taken:
            cand = d.with_name(f"{d.stem}-{n}{d.suffix}")
            n += 1
        taken.add(_same_key(cand))
        dsts[i] = cand
    return dsts


def output_path(tool, src: Path, values: dict | None = None, out_mode: str = "next", out_dir: str = "",
                fmt: str = "", name: str = "") -> Path:
    """Where one input's output goes (a batch of one; see plan_outputs)."""
    return plan_outputs(tool, [(Path(src), values or {})], out_mode, out_dir, fmt, name)[0]
