"""
The tool contract. A tool is a sub-package of atlas_toolkit.tools (or a plug-in folder) whose __init__.py defines

    TOOL = Tool(id=..., name=..., params=[...], engine=".my_tool:run", ...)

and an engine module with a pure function

    def run(ctx: JobContext, src: Path, dst: Path | None, p: Params) -> Result

`dst` is None for a dry run (analyse / draft preview): compute, report, write nothing but the preview cache.
__init__.py must stay light (no numpy, trimesh, Qt): the app reads every spec at start-up, and engines are only
imported in the worker that runs them. See docs/ADDING_A_TOOL.md.
"""
from __future__ import annotations

import importlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .params import Param, Params, flatten, resolve


def rule_matches(rule: dict, values) -> bool:
    """A `requires_if` / `needs_if` rule: every parameter has the value (or one of the tuple of values) it names."""
    return all(values.get(k) in expected if isinstance(expected, (tuple, list)) else values.get(k) == expected
               for k, expected in rule.items())

CATEGORIES = {   # id: (sidebar heading, order): the standard order, which Setup › General › Tool groups can change
    "mesh": ("Mesh → Mesh", 10),
    "mesh2svg": ("Mesh → SVG", 20),
    "image": ("Image → SVG", 30),
    "image2mesh": ("Image → Mesh", 35),
    "svg": ("SVG · post-process", 40),
    "other": ("Other", 90),
}

GROUPS = {   # category: its subgroups in order, (key, heading). A category without any lists its tools directly.
    "svg": (("clean", "Clean up"), ("cut", "Cut and outline")),
    "mesh2svg": (("lines", "Lines and contours"), ("tone", "Hatching and tone")),
    "mesh": (("prepare", "Prepare and cut"), ("deform", "Deform"), ("surface", "Surface and relief"),
             ("carve", "Carve and fill"), ("fragment", "Fragment and separate"),
             ("combine", "Multiply and combine")),
}
UNGROUPED = "More tools"     # the heading of a category's tools with no group (plug-ins), after its subgroups

KINDS = {   # input/output kinds: extensions and badge text
    "svg": ((".svg",), "SVG"),
    "mesh": ((".stl", ".obj", ".ply", ".glb", ".gltf", ".off"), "MESH"),
    "image": ((".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"), "IMAGE"),
}
ASSET_KINDS = {"mesh": ("mesh",), "image": ("image", "dem"), "svg": ("svg",)}   # input kind: Library asset types


@dataclass
class Inputs:
    kind: str = "svg"
    exts: tuple = ()
    multiple: bool = True
    exclude: tuple = ()          # name patterns to skip when a folder is added (earlier outputs)
    assets: tuple = ()           # the Library's asset types it takes (mesh, image, dem, svg); default from `kind`

    def __post_init__(self):
        if not self.exts:
            self.exts = KINDS[self.kind][0]
        if not self.assets:
            self.assets = ASSET_KINDS.get(self.kind, ())

    def accepts(self, path: Path) -> bool:
        return path.suffix.lower() in self.exts and not any(re.search(x, path.name) for x in self.exclude)


@dataclass
class Output:
    template: str                # "{stem}--nooverlap.svg"; may use parameter keys: "{stem}_grid{n}.stl"
    kind: str = "svg"
    formats: tuple = ()          # alternative extensions offered in the inspector (meshes: .stl .obj .ply)
    format_notes: dict = field(default_factory=dict)  # format-specific user guidance, shared by UI and workflows

    @property
    def ext(self) -> str:
        return Path(self.template).suffix.lower()

    def name_for(self, src: Path, p: dict | None = None, ext: str | None = None) -> str:
        values = {k: (_fmt_name_value(v)) for k, v in (p or {}).items()}
        values["stem"] = src.stem
        name = self.template.format_map(_Missing(values))
        if ext and ext != self.ext:
            name = name[: -len(self.ext)] + ext
        return name


class _Missing(dict):
    def __missing__(self, k):
        return "{" + k + "}"


def _same(a, b) -> bool:
    """Equal settings: floats to 4 decimals (spin boxes round), sequences item by item."""
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, float) or isinstance(b, float):
        try:
            return round(float(a), 4) == round(float(b), 4)
        except (TypeError, ValueError):
            return False
    return a == b


def _fmt_name_value(v) -> str:
    if isinstance(v, (tuple, list)):
        return "x".join(_fmt_name_value(x) for x in v)
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


@dataclass
class Stat:
    """One number for the stat tiles and the queue columns. `before` makes it a "before → after" stat."""
    key: str
    label: str
    value: Any
    unit: str = ""
    before: Any = None
    tone: str = ""               # "", "warning", "danger", "success", "accent"
    fmt: str = "{:,.0f}"

    def text(self, v=None) -> str:
        v = self.value if v is None else v
        try:
            s = self.fmt.format(v).replace(",", " ")
        except (ValueError, TypeError):
            s = str(v)
        return f"{s} {self.unit}".strip()

    def display(self) -> str:
        return f"{self.text(self.before)} → {self.text()}" if self.before is not None else self.text()


@dataclass
class Result:
    outputs: list = field(default_factory=list)      # written files (str)
    stats: list = field(default_factory=list)        # [Stat]
    report: str = ""                                 # monospace text for the Report tab
    preview: dict | None = None                      # {"kind": "svg" | "mesh", ...} see ui/preview
    changed: bool = True                             # False: nothing to do for this input (not written)
    status: str = ""                                 # short status for the queue ("Ready", "Nothing to cut")
    data: Any = None                                 # tool-specific payload (picklable)
    notes: list = field(default_factory=list)        # warnings shown above the report, e.g. "tidied the input: …"

    def stat(self, key: str):
        return next((s for s in self.stats if s.key == key), None)


@dataclass
class InputInfo:
    """What a tool's inspect() learned about an input; shown under the queue and fed to parameter suggestions."""
    path: str
    kind: str
    summary: str = ""                                # one line: "12 840 faces · 210 × 180 × 95 units · watertight"
    values: dict = field(default_factory=dict)       # e.g. {"max_dim": 210.0, "layers": [...]}
    preview: dict | None = None

    def __getattr__(self, k):
        try:
            return self.__dict__["values"][k]
        except KeyError:
            raise AttributeError(k) from None


@dataclass
class Tool:
    id: str                                      # kebab-case, also the SVG <desc> signature for SVG tools
    name: str
    version: str
    category: str                                # key of CATEGORIES
    summary: str                                 # one sentence, shown on cards and under the title
    inputs: Inputs
    output: Output
    engine: str                                  # ".module:function", relative to the tool's package
    group: str = ""                              # its subgroup: a key of GROUPS[category]
    slow: str = ""                               # a sentence when its runs can take minutes: shown as a warning by
                                                 # its name ("It often takes several minutes, ...")
    draft_note: str = ""                         # how its Preview differs from a run, when the design itself changes
                                                 # and not only the detail; added to the note beside Preview
    params: list = field(default_factory=list)   # Params and Sections (presets are data, never part of a spec:
                                                 # core/presets.py, docs/PRESETS.md)
    signature: str = ""                          # SVG: a desc element holding the id; mesh: "atlas-toolkit:" + id
    inspect: str | None = None                   # ".module:inspect" -> InputInfo
    input_dependencies: str | None = None        # callable(src, values) -> additional input Paths for cache keys
    runs_in: str = "thread"                      # "thread" (light) or "process" (heavy, cancellable by kill)
    preview: str = "svg"                         # "svg" | "mesh" | "none"
    live: bool = False                           # analyse every input as settings change (dry runs)
    columns: tuple = ()                          # Stat keys shown as queue columns
    icon: str = "process"
    action: str = "Run"                          # verb on the primary button: "Clean all", "Run · 3 files"
    description: str = ""                        # longer help (plain text, shown in the help popover)
    tagline: str = ""                            # short header line
    panel: str | None = None                     # ".module:Class", an extra QWidget for the inspector
    panel_after: str = ""                        # title of the section the panel goes under ("" = after the form)
    viewer: str | None = None                    # ".module:Class", an interactive QWidget shown as the first
                                                 # preview tab (e.g. a live camera); see ui/widgets/preview.py
    preset_skip: tuple = ()                      # keys presets neither set nor compare (view state, e.g. a camera)
    preset_inputs: tuple = ()                    # built-in UI presets keep input settings unless explicitly overridden
    migrate: str | None = None                   # ".module:fn" fn(values, from_version) -> values: brings preset
                                                 # values written by an older version up to date (see docs/PRESETS.md)
    legacy: tuple = ()                           # older scripts/exes this tool replaces (for docs and Atlas)
    aliases: tuple = ()                          # former ids of a renamed tool: the CLI, workflows and history still
                                                 # accept them, and the settings saved under them carry over
    sample: str | None = None                    # ".module:make_sample" fn(folder) -> Path, for tests/self-test
    test_values: dict = field(default_factory=dict)   # overrides that keep the self-test quick
    test_variants: tuple = ()                    # more overrides (dicts on top of test_values) a strict self-test and
                                                 # the contract tests also run: a path test_values avoids, such as a helper
    requires: tuple = ()                         # external runtimes (keys of core/runtimes.RUNTIMES), e.g. ("blender",)
    requires_if: tuple = ()                      # (runtime, {parameter: value or tuple of values}), AND within a rule
    optional: tuple = ()                         # runtimes it can use but runs without: (key, what it adds) pairs,
                                                 # e.g. (("blender", "Settle in Blender: a cloth simulation"),)
    needs: str | None = None                     # what a mesh input must be: "solid" (closed, outward) or "manifold"
                                                 # (clean, openings allowed). Inspecting warns early when it is not,
                                                 # and the engine calls geom.repair.prepare (docs/ADDING_A_TOOL.md)
    needs_if: tuple = ()                         # (need, {parameter: value or tuple of values}): a need that holds
                                                 # only for some settings (the requires_if pattern), e.g. Shape Crop's
                                                 # union needs a solid while its crop takes any surface
    official_presets: bool = True                # False: the official packs carry no presets for this tool (its
                                                 # settings belong to each model); users still save their own
    per_input_label: str = ""                    # what the per-file values are called in the file list's menu
                                                 # ("shape"); empty: worded from the keys (Aim, plane ...)
    package: str = ""                            # filled by the registry

    # ------------------------------------------------------------------ schema
    @property
    def param_list(self) -> list[Param]:
        return flatten(self.params)

    def param(self, key: str) -> Param:
        return next(p for p in self.param_list if p.key == key)

    @property
    def input_keys(self) -> tuple:
        """Keys whose values belong to each input file (Param.per_input): its view, frame, plane or painted area."""
        return tuple(p.key for p in self.param_list if p.per_input)

    def needs_for(self, values=None) -> str | None:
        """What the mesh input must be with these values: `needs`, else the first `needs_if` rule that matches."""
        if self.needs:
            return self.needs
        values = self.defaults() if values is None else values
        for need, rule in self.needs_if:
            if rule_matches(rule, values):
                return need
        return None

    @property
    def strongest_need(self) -> str | None:
        """The most a mesh input may have to be, whatever the settings ("solid" beats "manifold")."""
        needs = {self.needs, *(n for n, _ in self.needs_if)} - {None}
        return "solid" if "solid" in needs else next(iter(needs), None)

    def need_options(self, need: str) -> str:
        """The settings under which `need` holds, in words: "Operation: union or symmetric difference"."""
        parts = []
        for n, rule in self.needs_if:
            if n != need:
                continue
            for key, expected in rule.items():
                param = self.param(key)
                wanted = expected if isinstance(expected, (tuple, list)) else (expected,)
                labels = dict(param.pairs()) if hasattr(param, "pairs") else {}
                words = [str(labels.get(v, v)).split(" · ")[-1] for v in wanted]
                parts.append(f"{param.label}: " + (" or ".join(words)))
        return "; ".join(parts)

    def defaults(self) -> Params:
        return resolve(self.param_list, {})

    def values(self, overrides: dict | None = None) -> Params:
        """The defaults with `overrides` on top (None values ignored), validated. Presets: core/presets.apply."""
        v = dict(self.defaults())
        v.update({k: x for k, x in (overrides or {}).items() if x is not None})
        return resolve(self.param_list, v)

    def load_values(self, raw: dict | None, from_version: str = "") -> tuple[Params, list[str]]:
        """Values saved in a file (a preset, a project), perhaps by another version of this tool, on top of the
        defaults: the `migrate` hook first, then `former` names and `former_values`, then each value checked. A value
        that no longer fits gets the default; it and keys no parameter knows are reported, in words, never raised."""
        from .params import resolve_lenient
        raw = dict(raw or {})
        if self.migrate:
            raw = self.resolve(self.migrate)(dict(raw), from_version) or raw
        base = self.defaults()
        merged = dict(base)
        for p in self.param_list:      # a key saved under a former name: leave it to `lookup` to convert
            if p.key not in raw and any(raw.get(old) is not None for old in p.former):
                merged.pop(p.key, None)
        merged.update(raw)
        values, problems = resolve_lenient(self.param_list, merged)
        unknown = [k for k in raw if k not in base and not any(k in p.former for p in self.param_list)]
        problems = [p for p in problems if not p.startswith("no longer used")]
        if unknown:
            problems.append(f"no longer used: {', '.join(sorted(unknown))}")
        return values, problems

    # ------------------------------------------------------------------ code
    def resolve(self, ref: str) -> Callable:
        mod, _, attr = ref.partition(":")
        module = importlib.import_module(mod, self.package) if mod.startswith(".") else importlib.import_module(mod)
        return getattr(module, attr)

    def engine_fn(self) -> Callable:
        return self.resolve(self.engine)

    def inspect_fn(self) -> Callable | None:
        return self.resolve(self.inspect) if self.inspect else None

    @property
    def category_title(self) -> str:
        return CATEGORIES.get(self.category, CATEGORIES["other"])[0]

    @property
    def group_index(self) -> int:
        """Its subgroup's place in the category; tools with no group come last."""
        keys = [k for k, _title in GROUPS.get(self.category, ())]
        return keys.index(self.group) if self.group in keys else len(keys)

    @property
    def group_title(self) -> str:
        """Its subgroup's heading, or "" in a category that has none."""
        groups = GROUPS.get(self.category, ())
        return dict(groups).get(self.group, UNGROUPED) if groups else ""

    @property
    def place(self) -> str:
        """Where it is listed: "Mesh → Mesh › Deform"."""
        return f"{self.category_title} › {self.group_title}" if self.group_title else self.category_title

    @property
    def slow_text(self) -> str:
        return f"Can be slow. {self.slow}" if self.slow else ""

    @property
    def io_badge(self) -> str:
        return f"{KINDS[self.inputs.kind][1]} → {KINDS[self.output.kind][1]}"
