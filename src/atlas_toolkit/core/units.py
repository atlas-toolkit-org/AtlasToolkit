"""
Units for lengths on paper. No Qt: the CLI and the tests use it too.

Every length on paper is stored in millimetres: in settings, presets, projects, workflows, the CLI and the engines.
Units only change how the inspector shows and takes a value (a `Length` parameter, core/params.py), so a preset made
in inches opens the same in millimetres and nothing is rounded by being looked at.

The measurement system is an option (Setup › General › Units, `prefs` key "units"):

    metric     paper lengths in mm; a custom paper size can also be typed in cm
    imperial   paper lengths in inches

Pen widths, spacings and other drawing settings stay in mm in both systems: pens are sold by their width in mm.
"""
from __future__ import annotations

import math

MM_PER = {"mm": 1.0, "cm": 10.0, "in": 25.4}
SYSTEMS = {"metric": "Metric (mm, cm)", "imperial": "Imperial (inches)"}
# The units a value can be typed in, per system; the first is the system's own (margins and other lengths use it)
SYSTEM_UNITS = {"metric": ("mm", "cm"), "imperial": ("in",)}
UNIT_NAMES = {"mm": "mm", "cm": "cm", "in": "in"}
DEFAULT_SYSTEM = "metric"


def system_of(value) -> str:
    return value if value in SYSTEM_UNITS else DEFAULT_SYSTEM


def base_unit(system: str) -> str:
    """The system's own unit: mm or in."""
    return SYSTEM_UNITS[system_of(system)][0]


def units_for(system: str) -> tuple:
    return SYSTEM_UNITS[system_of(system)]


def pick_unit(system: str, wanted: str | None) -> str:
    """`wanted` when the system offers it, else the system's own unit (a remembered "cm" under imperial gives in)."""
    units = units_for(system)
    return wanted if wanted in units else units[0]


def to_mm(value: float, unit: str) -> float:
    return round(float(value) * MM_PER[unit], 6)       # 8.5 in is 215.9 mm, not 215.89999999999998


def from_mm(mm: float, unit: str) -> float:
    return float(mm) / MM_PER[unit]


def decimals(unit: str, mm_decimals: int) -> int:
    """Decimals that show a length in `unit` about as finely as `mm_decimals` shows it in mm (inches: at least 2)."""
    if unit == "cm":
        return min(mm_decimals + 1, 6)
    if unit == "in":
        return min(max(mm_decimals + 1, 2), 6)
    return mm_decimals


_NICE = (0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.125, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0)


def step(unit: str, mm_step: float) -> float:
    """A round step in `unit` near `mm_step` millimetres (1 mm: 0.1 cm, 0.05 in)."""
    if unit == "mm" or mm_step <= 0:
        return mm_step
    target = mm_step / MM_PER[unit]
    return min(_NICE, key=lambda n: abs(math.log(n / target)))


def fmt(mm: float, unit: str, places: int | None = None) -> str:
    """A length for a label: '297', '29.7', '11.69' (no unit), trailing zeros dropped."""
    v = from_mm(mm, unit)
    if places is None:
        places = {"mm": 0, "cm": 1, "in": 2}[unit]
    s = f"{v:.{places}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def fmt_size(w_mm: float, h_mm: float, unit: str) -> str:
    """'297 × 420 mm', '11.69 × 16.54 in'."""
    places = 1 if unit == "in" else None
    return f"{fmt(w_mm, unit, places)} × {fmt(h_mm, unit, places)} {UNIT_NAMES[unit]}"
