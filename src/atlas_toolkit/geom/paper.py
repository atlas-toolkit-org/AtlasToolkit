"""
The paper sizes every tool offers (mm, portrait), and fitting a drawing onto a sheet.

One list for the whole app, so every tool that lays a drawing out on paper offers the same sheets, plus Custom
(core/params.paper_params). A sheet's key is what settings, presets and projects store: never rename one (add the old
key to paper_params' `former_values` if it must change). Sheets are grouped by family; the inspector lists the user's
measurement system's families first and shows each size in its units (core/units.py).
"""
from __future__ import annotations

import math

from atlas_toolkit.core import units

IN = 25.4
CUSTOM = "Custom"
CUSTOM_DEFAULT = (200.0, 200.0)

# key -> (width, height) mm, portrait
PAPERS = {
    "A5": (148.0, 210.0),
    "A4": (210.0, 297.0),
    "A3": (297.0, 420.0),
    "A2": (420.0, 594.0),
    "A1": (594.0, 841.0),
    "30×40": (300.0, 400.0),
    "50×70": (500.0, 700.0),
    "Letter": (8.5 * IN, 11.0 * IN),
    "Tabloid": (11.0 * IN, 17.0 * IN),
    "9×12 in": (9.0 * IN, 12.0 * IN),
    "11×14 in": (11.0 * IN, 14.0 * IN),
    "18×24 in": (18.0 * IN, 24.0 * IN),
}
# family -> sheets, in the order the inspector lists them
FAMILIES = {
    "iso": ("A5", "A4", "A3", "A2", "A1"),
    "art_cm": ("30×40", "50×70"),
    "us": ("Letter", "Tabloid"),
    "art_in": ("9×12 in", "11×14 in", "18×24 in"),
}
ORDER = {"metric": ("iso", "art_cm", "us", "art_in"), "imperial": ("us", "art_in", "iso", "art_cm")}
# sheets whose name already says their size, and in which unit
NAMED_SIZE = {"30×40": "cm", "50×70": "cm", "9×12 in": "in", "11×14 in": "in", "18×24 in": "in"}
TITLES = {"30×40": "30 × 40 cm", "50×70": "50 × 70 cm", "9×12 in": "9 × 12 in", "11×14 in": "11 × 14 in",
          "18×24 in": "18 × 24 in"}


def label(key: str, system: str = "metric") -> str:
    """'A3 · 297 × 420 mm' (metric), 'A3 · 11.7 × 16.5 in' (imperial); a sheet named by its size in the system's
    own units is just its name ('30 × 40 cm', '9 × 12 in')."""
    if key == CUSTOM:
        return "Custom size"
    title = TITLES.get(key, key)
    unit = units.base_unit(system)
    named = NAMED_SIZE.get(key)
    if named and (named == "in") == (unit == "in"):
        return title
    w, h = PAPERS[key]
    return f"{title} · {units.fmt_size(w, h, unit)}"


def pairs(system: str = "metric", custom: bool = True) -> list:
    """(key, label) for the inspector, the system's families first; None between families (a separator)."""
    out: list = []
    for fam in ORDER[units.system_of(system)]:
        if out:
            out.append(None)
        out += [(k, label(k, system)) for k in FAMILIES[fam]]
    if custom:
        out += [None, (CUSTOM, label(CUSTOM, system))]
    return out


def custom_of(p) -> tuple[float, float]:
    """The custom width and height (mm) in a tool's values; the defaults when it has none."""
    get = p.get if hasattr(p, "get") else (lambda k, d=None: d)
    return (float(get("paper_width", CUSTOM_DEFAULT[0]) or CUSTOM_DEFAULT[0]),
            float(get("paper_height", CUSTOM_DEFAULT[1]) or CUSTOM_DEFAULT[1]))


def sheet(paper: str, orientation: str = "portrait", custom: tuple | None = None) -> tuple[float, float]:
    """(W, H) mm of a sheet as it lies: a custom sheet is (width, height) in portrait; landscape swaps them."""
    if paper == CUSTOM:
        if custom is None or len(custom) != 2 or not all(math.isfinite(float(v)) and float(v) > 0 for v in custom):
            raise ValueError("Custom paper needs positive finite width and height in mm.")
        w, h = map(float, custom)
    else:
        if paper not in PAPERS:
            raise ValueError(f"Unknown paper size {paper!r}: one of {', '.join(PAPERS)} or {CUSTOM}.")
        w, h = PAPERS[paper]
    return (h, w) if orientation == "landscape" else (w, h)


def sheet_of(p) -> tuple[float, float]:
    """(W, H) mm of the sheet a tool's values describe (paper, orientation, and the custom size when Custom)."""
    return sheet(p["paper"], p.get("orientation", "portrait"), custom_of(p))


def describe(p) -> str:
    """'A3 landscape', 'Custom 200 × 300 mm portrait' for logs and summaries (always mm, like the output)."""
    if p["paper"] == CUSTOM:
        w, h = custom_of(p)
        return f"Custom {units.fmt(w, 'mm', 1)} × {units.fmt(h, 'mm', 1)} mm {p.get('orientation', 'portrait')}"
    return f"{p['paper']} {p.get('orientation', 'portrait')}"


def fit(bounds: tuple, paper: str, orientation: str = "portrait", margin: float = 15.0,
        custom: tuple | None = None) -> tuple[float, float, float]:
    """Scale and offset that fit `bounds` (x0, y0, x1, y1) centred inside the sheet minus the margin:
    x_mm = s * x + tx, y_mm = s * y + ty."""
    W, H = sheet(paper, orientation, custom)
    x0, y0, x1, y1 = bounds
    bw, bh = max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)
    aw, ah = max(W - 2 * margin, 1.0), max(H - 2 * margin, 1.0)
    s = min(aw / bw, ah / bh)
    tx = (W - s * bw) / 2 - s * x0
    ty = (H - s * bh) / 2 - s * y0
    return s, tx, ty


def name_for(width_mm: float, height_mm: float, tol: float = 1.5) -> str:
    """'A3 portrait' for a known sheet, else '297 × 420 mm'."""
    for name, (w, h) in PAPERS.items():
        if abs(width_mm - w) <= tol and abs(height_mm - h) <= tol:
            return f"{TITLES.get(name, name)} portrait"
        if abs(width_mm - h) <= tol and abs(height_mm - w) <= tol:
            return f"{TITLES.get(name, name)} landscape"
    return f"{width_mm:.0f} × {height_mm:.0f} mm"
