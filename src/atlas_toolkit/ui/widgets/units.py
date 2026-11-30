"""
The units the inspector shows lengths on paper in (core/units.py), shared by every form in the app.

`unit_state()` is one object for the app. The context (ui/context.py) gives it the measurement system (Setup ›
General › Units) and the unit last picked for a custom paper size (app.json "paper_unit"), and is told when a
picker changes it. Every `Length` field and every paper menu listens to `changed`, so a width and its height, and
the forms of every open page and workflow step, always read in the same unit. Values themselves stay in mm.
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, Signal

from ...core import units


class UnitState(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.system = units.DEFAULT_SYSTEM
        self.picked: str | None = None           # the unit picked for custom sizes; None: the system's own
        self._remember: Callable[[str], None] | None = None

    def configure(self, system: str, picked: str | None = None, remember: Callable[[str], None] | None = None) -> None:
        self.system = units.system_of(system)
        self.picked = picked if picked in units.MM_PER else None
        self._remember = remember
        self.changed.emit()

    def set_system(self, system: str) -> None:
        system = units.system_of(system)
        if system != self.system:
            self.system = system
            self.changed.emit()

    def set_picked(self, unit: str) -> None:
        if unit in units.MM_PER and unit != self.picked_unit():
            self.picked = unit
            if self._remember is not None:
                self._remember(unit)
            self.changed.emit()

    def base(self) -> str:
        """The system's own unit (mm or in): margins and other lengths without a picker."""
        return units.base_unit(self.system)

    def picked_unit(self) -> str:
        """The unit a field with a picker shows: the one picked, when the system offers it."""
        return units.pick_unit(self.system, self.picked)

    def choices(self) -> tuple:
        return units.units_for(self.system)


_STATE: UnitState | None = None


def unit_state() -> UnitState:
    global _STATE
    if _STATE is None:
        _STATE = UnitState()
    return _STATE
