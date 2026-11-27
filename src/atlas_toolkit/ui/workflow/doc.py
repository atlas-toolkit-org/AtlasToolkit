"""
One workflow open on the Workflows page: the workflow itself and everything that belongs to it alone, so the page can
hold several (a project's workflows, one tab each) and switch between them while one of them runs.

    wf, path, dirty      the workflow, the library file it came from (or None), changes not saved there
    undo                 its own undo stack (the page's QUndoGroup makes the shown one active)
    issues, checked      the last Check
    selected             the selected step
    states               input file ("" without one) -> step id -> state (queued, done, error…, the preview result)
    rows                 its files to run on, in order: key -> (status text, tone, tip); the page's list shows them
    cells                key -> the last run's result (the list's extra columns)
    missing, wrong       files a project named that were not found; files its input cannot take
    unticked             files unticked in the list: runs leave them out (for the session, not saved)
    saved, reports       key -> files saved by the last run, and its report
    batch                the run in progress (None when idle); preview_job, auto_previewed: its preview
    raw                  a workflow this app could not read (a newer format): kept as it is, never shown or run
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QUndoStack

from ...core import workflow as W


class WorkflowDoc:
    def __init__(self, wf: W.Workflow | None = None, path: Path | None = None, dirty: bool = False, parent=None):
        self.wf = wf or W.Workflow()
        self.path = path
        self.dirty = dirty
        self.undo = QUndoStack(parent)
        self.issues: list = []
        self.checked = False
        self.selected: str | None = None
        self.states: dict[str, dict] = {}
        self.rows: dict[str, tuple] = {}
        self.cells: dict[str, object] = {}
        self.missing: set = set()
        self.wrong: set = set()
        self.unticked: set = set()          # files left out of runs (ticks last for the session)
        self.saved: dict[str, list] = {}
        self.reports: dict[str, str] = {}
        self.batch: dict | None = None
        self.preview_job: int | None = None
        self.auto_previewed: set = set()
        self.raw: dict | None = None

    @property
    def name(self) -> str:
        if self.raw is not None:
            return str(self.raw.get("name") or "Workflow")
        return self.wf.name

    def empty(self) -> bool:
        """Nothing to keep: no steps, no files (an empty workflow is not part of a project)."""
        return self.raw is None and not self.wf.nodes and not self.rows

    def reset_runs(self) -> None:
        self.issues, self.checked, self.selected = [], False, None
        self.states, self.auto_previewed = {}, set()
