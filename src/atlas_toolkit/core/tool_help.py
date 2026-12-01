"""
A tool's settings as a reference table: the About window's Tools tab shows it under a tool when asked (Settings), built
from the spec alone, so every tool, plug-ins included, gets one and it never falls out of step with the app.

Settings that many tools share word for word (the model's Up and Front, Seed, the paper, Save pens as …) are listed
once by name under the table, so the table keeps to what is particular to the tool. Nothing here imports Qt.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .params import AUTO, Section

SHARED_FROM = 5              # tools that must have a setting, word for word, before it counts as shared
CHOICES_SHOWN = 8
NO_LIMIT = 1e9               # a bound this far out is a safety net, not a range worth showing


@dataclass
class Row:
    label: str
    what: str                # its help
    values: str              # its range or choices
    default: str
    advanced: bool = False
    when: str = ""           # shown only for some values of another setting: "Shape: Prism"


@dataclass
class Group:
    title: str
    rows: list = field(default_factory=list)


def _signature(p) -> tuple:
    return (p.key, p.label, p.help, p.kind)


def shared_settings(tools) -> frozenset:
    """The settings found word for word (key, label, help) in SHARED_FROM tools or more."""
    count = Counter(sig for t in tools for sig in {_signature(p) for p in t.param_list})
    return frozenset(sig for sig, n in count.items() if n >= SHARED_FROM)


def _num(v, decimals: int = 3) -> str:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, int) or float(v).is_integer():
        return f"{int(v):,}".replace(",", " ")
    return f"{v:.{decimals}f}".rstrip("0").rstrip(".")


def values_text(p) -> str:
    """What a setting takes, in a few words."""
    kind = p.kind
    unit = f" {p.unit}" if p.unit else ""
    if kind == "seed":
        return "any whole number; the dice draws one"
    if kind == "bool":
        return "on or off"
    if kind == "choice":
        if p.options_from is not None:
            return "read from the input"
        labels = [label for _v, label in p.pairs()]
        more = len(labels) - CHOICES_SHOWN
        text = ", ".join(labels[:CHOICES_SHOWN]) + (f" and {more} more" if more > 0 else "")
        return text
    if kind == "text":
        return "text"
    if kind == "file":
        exts = ", ".join(e.lstrip(".") for e in getattr(p, "exts", ())[:6])
        return f"a file ({exts})" if exts else "a file"
    if kind in ("float", "int", "vec3"):
        lo, hi = getattr(p, "min", -math.inf), getattr(p, "max", math.inf)
        lo = lo if abs(lo) < NO_LIMIT else -math.inf
        hi = hi if abs(hi) < NO_LIMIT else math.inf
        decimals = getattr(p, "decimals", 3)
        if math.isfinite(lo) and math.isfinite(hi):
            text = f"{_num(lo, decimals)} to {_num(hi, decimals)}{unit}"
        elif math.isfinite(lo):
            text = f"{_num(lo, decimals)}{unit} or more"
        elif math.isfinite(hi):
            text = f"up to {_num(hi, decimals)}{unit}"
        else:
            text = f"any number{unit}"
        if kind == "vec3":
            text = f"{', '.join(getattr(p, 'axes', ('X', 'Y', 'Z')))}: {text}"
        if getattr(p, "suggest", None) is not None:
            text += ", or auto"
        return text
    return unit.strip()


def default_text(p) -> str:
    d = p.default
    if d is None or d == "":
        return "none"
    if d == AUTO:
        return "auto"
    if p.kind == "bool":
        return "on" if d else "off"
    if p.kind == "choice":
        labels = dict(p.pairs()) if p.options_from is None else {}
        return str(labels.get(d, d))
    if p.kind == "vec3" and isinstance(d, (list, tuple)):
        return ", ".join(_num(v, getattr(p, "decimals", 3)) for v in d)
    if p.kind == "file":
        return "none" if not d else Path(str(d)).name
    if isinstance(d, (int, float)):
        return f"{_num(d, getattr(p, 'decimals', 3))}{(' ' + p.unit) if p.unit else ''}"
    return str(d)


def when_text(tool, p) -> str:
    """When a setting is shown, if only for some values of other settings: "Shape: Prism or Pyramid"."""
    cond = p.visible_if
    if not isinstance(cond, dict):
        return "only with some other settings" if callable(cond) else ""
    parts = []
    for key, want in cond.items():
        try:
            other = tool.param(key)
        except StopIteration:
            continue
        wanted = want if isinstance(want, (tuple, list, set)) else (want,)
        if other.kind == "bool":
            words = ["on" if w else "off" for w in wanted]
        else:
            labels = dict(other.pairs()) if other.kind == "choice" and other.options_from is None else {}
            words = [str(labels.get(w, w)) for w in wanted]
        parts.append(f"{other.label}: {' or '.join(words)}")
    return "; ".join(parts)


def settings(tool, shared: frozenset = frozenset()) -> tuple[list[Group], list[str]]:
    """(the tool's own settings in its sections, the labels of the shared settings it has)."""
    groups: list[Group] = []
    common: list[str] = []
    loose = Group("Settings")

    def add(group: Group, p) -> None:
        if _signature(p) in shared:
            if p.label not in common:
                common.append(p.label)
            return
        group.rows.append(Row(p.label, p.help.strip(), values_text(p), default_text(p), p.advanced,
                              when_text(tool, p)))

    for item in tool.params:
        if isinstance(item, Section):
            g = Group(item.title)
            for p in item.params:
                add(g, p)
            if g.rows:
                groups.append(g)
        else:
            add(loose, item)
    if loose.rows:
        groups.insert(0, loose)
    return groups, common


def facts(tool) -> list[tuple[str, str]]:
    """A few lines about the tool beside its table: what it takes and writes, what it needs."""
    out = [("Takes", ", ".join(e.lstrip(".").upper() for e in tool.inputs.exts)),
           ("Writes", tool.output.template.replace("{stem}", "<name>")
            + (f" (also {', '.join(f.lstrip('.').upper() for f in tool.output.formats if f != tool.output.ext)})"
               if len(tool.output.formats) > 1 else "")),
           ("Listed under", tool.place)]
    words = {"solid": "a closed solid", "manifold": "a manifold mesh"}
    if tool.needs:
        out.append(("Needs", words.get(tool.needs, tool.needs)))
    else:
        for need in dict.fromkeys(n for n, _rule in tool.needs_if):
            out.append(("Needs", f"{words.get(need, need)} with {tool.need_options(need)}"))
    return out
