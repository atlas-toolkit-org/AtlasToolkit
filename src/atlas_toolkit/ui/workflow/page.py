"""
The Workflows page: build a pipeline of tools on a canvas, check it, run it on any number of files.

    head      WORKFLOW eyebrow, name, status (not checked / ready / problems), New Open Save Save as Undo Redo …
    library   inputs, Save and every tool, searchable; the saved workflows
    canvas    the graph (canvas.py)                      inspector   the selected step, or the workflow's panel
    bottom    Inputs · Problems · Log · Report | preview             Workflow controls: Check · Run · Cancel · Open folder

Two arrangements of canvas, tabs and preview (remembered): stacked (the canvas on top, left to right; tabs | preview
below) and side by side (the canvas on the left, top to bottom, with the tabs under it; the preview at full height on
the right). The tabs fold away to a rail of one button per tab, and a picker beside the preview then selects the file.

Run is enabled only after a Check without errors; any edit asks for a new Check. Each input file is one job in the
worker process (core/workflow.py), and steps whose tool, settings and inputs did not change come from the cache.
Edits are undoable (snapshots of the workflow), and the open workflows are kept as a draft across restarts.

The workflow controls fold to one line or move to a small window of their own (controls.py), so the step settings
get the inspector's height.

Several workflows can be open at once (a project's, doc.py): a slim strip of tabs above the title switches between
them, + adds one, × removes it from the project; with two or more, arrows step through them and a list (Ctrl+Shift+W)
shows them all. Each keeps its own steps, files, undo, checks and results; one runs
at a time, and its run goes on (its events update its own WorkflowDoc) while another is shown.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import threading
import time
from pathlib import Path

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPixmap, QShortcut, QUndoCommand, QUndoGroup
from PySide6.QtWidgets import (QBoxLayout, QComboBox, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel,
                               QListWidget, QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton,
                               QScrollArea, QSizePolicy, QSplitter, QTabBar, QTabWidget, QVBoxLayout, QWidget)

from ...core import workflow as W
from ..keys import shown
from ...core.history import RunRecord
from ...core.params import ParamError
from ...core import prefs
from ...core import presets as preset_lib
from ...core.paths import cache_dir, config_dir, reveal
from ...core.settings import _write
from ...core.tool import KINDS
from ...version import __version__
from ..theme import icon, mono, sans
from ..widgets.common import (ElidedLabel, Segmented, apply_icon, badge, hint, icon_button, label, set_badge,
                              set_variant)
from ..widgets.file_queue import FileQueue, run_label
from ..widgets.preview import PreviewStage
from .backdrop import BackdropController
from .canvas import HEAD_H, NODE_W, Card, WorkflowView
from .controls import COLLAPSED as CONTROLS_COLLAPSED, DETACHED as CONTROLS_DETACHED
from .controls import GEOMETRY as CONTROLS_GEOMETRY, ControlsWindow, RunControls
from .doc import WorkflowDoc
from .inspector import NodeInspector, WorkflowPanel
from .library import KIND_ICONS, Library, QuickAdd

INSPECTOR_W = 340
DRAFT = ".draft" + W.EXT                  # 2.5: the one workflow (still read when the set below is missing)
DRAFT_SET = ".draft-set.json"            # every open workflow and the one shown


def QIcon_null():
    from PySide6.QtGui import QIcon
    return QIcon()


def _tab_label(name: str, most: int = 24) -> str:
    """A workflow's name on its tab: long ones shortened, so a crowded strip scrolls instead of squeezing every tab
    to a few letters (the whole name is in the tab's tip and the list)."""
    return name if len(name) <= most else name[:most - 1].rstrip() + "…"


def _same(a, b) -> bool:
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return str(a) == str(b)


def _content(wf: W.Workflow) -> dict:
    """A workflow's own content as the library keeps it (no version, no file's own settings): equal ones need no
    saving there."""
    d = wf.to_dict(per_file=False)
    d.pop("toolkit", None)
    return d


class Snapshot(QUndoCommand):
    """One edit: the workflow before and after. Edits with the same merge key (one field typed into) merge."""

    def __init__(self, page, before: dict, after: dict, text: str, merge: str = ""):
        super().__init__(text)
        self.page, self.before, self.after, self.merge = page, before, after, merge
        self.first = True

    def id(self) -> int:
        return (int(hashlib.md5(self.merge.encode()).hexdigest()[:7], 16)) if self.merge else -1

    def mergeWith(self, other) -> bool:
        if not self.merge or other.merge != self.merge:
            return False
        self.after = other.after
        return True

    def redo(self):
        if self.first:                  # the edit is already done when the command is pushed
            self.first = False
            return
        self.page._restore_snapshot(self.after)

    def undo(self):
        self.page._restore_snapshot(self.before)


def _doc_attr(name: str, doc_name: str | None = None):
    """A page attribute that is the acting workflow's own (WorkflowDoc)."""
    key = doc_name or name
    return property(lambda self: getattr(self.doc, key), lambda self, v: setattr(self.doc, key, v))


class WorkflowPage(QWidget):
    saved_changed = Signal()            # the library of saved workflows changed (the shell rebuilds its palette)
    info_ready = Signal(str, object)    # a file inspected in the background: path, InputInfo

    # the shown workflow's own state (or, while one of its runs reports back, that workflow's: see _acting)
    wf = _doc_attr("wf")
    path = _doc_attr("path")
    dirty = _doc_attr("dirty")
    issues = _doc_attr("issues")
    checked = _doc_attr("checked")
    selected = _doc_attr("selected")
    states = _doc_attr("states")
    saved = _doc_attr("saved")
    reports = _doc_attr("reports")
    batch = _doc_attr("batch")
    preview_job = _doc_attr("preview_job")
    auto_previewed = _doc_attr("auto_previewed")
    _missing = _doc_attr("_missing", "missing")
    _wrong = _doc_attr("_wrong", "wrong")

    @property
    def undo(self):
        return self.doc.undo

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.reg = ctx.registry
        self.theme = ctx.theme
        self.undo_group = QUndoGroup(self)
        self.doc = self.shown = WorkflowDoc(parent=self)   # `doc`: the one acted on; `shown`: the one on screen
        self.docs: list[WorkflowDoc] = [self.doc]
        self.undo_group.addStack(self.doc.undo)
        self.undo_group.setActiveStack(self.doc.undo)
        self.files: dict[str, object] = {}      # the shown workflow's files -> their row in the list
        self.jobs: dict[int, dict] = {}         # job id -> {"file", "action", "target", "doc"}
        self.infos: dict = {}                   # path -> InputInfo, for the step forms
        self._inspecting: set = set()
        self._wrong: set = set()                # listed files the workflow's input cannot take
        self.info_ready.connect(self._info_ready)
        self.autosave = QTimer(self, singleShot=True, interval=800, timeout=self._save_draft)
        self.inspector_widget = None
        self._fit_pending = True
        self.setAcceptDrops(True)
        self._build()
        self._shortcuts()
        self._restore()

    # ================================================================== layout
    def _build(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.outer = QSplitter(Qt.Horizontal)
        self.outer.setChildrenCollapsible(False)
        self.outer.setHandleWidth(5)
        root.addWidget(self.outer)

        self.library = Library(self.ctx)          # its own width: a range in full, fixed as a rail
        self.library.setVisible(bool(self.ctx.settings.get("library_on", True)))
        self.library.add.connect(lambda e: self.add_entry(e))
        self.library.open_workflow.connect(self.open_path)
        self.library.remove_workflow.connect(self.remove_saved)
        self.outer.addWidget(self.library)

        main = QWidget()
        ml = QVBoxLayout(main)
        ml.setContentsMargins(22, 16, 16, 12)
        ml.setSpacing(10)
        ml.addLayout(self._build_head())
        # three parts that never change, arranged by _arrange: the canvas, the tabs (or their rail), the preview
        frame = QFrame(objectName="stage")
        self.canvas_frame = frame
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(1, 1, 1, 1)
        self.view = WorkflowView(self.theme)
        self.view.can_connect = lambda s, d, p: W.can_feed(self.wf, s, d, p, self.reg)
        self.view.selected.connect(self._on_selected)
        self.view.connect_requested.connect(self.connect_nodes)
        self.view.rewire_requested.connect(self._rewire)
        self.view.unplug_requested.connect(lambda d, p: self.edit("Unplug", lambda: self.wf.disconnect(d, p)))
        self.view.delete_requested.connect(self.delete)
        self.view.moved.connect(self._moved)
        self.view.entry_dropped.connect(lambda e, pos: self.add_entry(e, pos))
        self.view.quick_add.connect(self._quick_add)
        self.view.activated.connect(self.preview_node)
        self.view.context.connect(self._context_menu)
        self.view.toggled.connect(self.toggle_nodes)
        self.view.action.connect(self._view_action)
        self.view.files_dropped.connect(self.add_paths)
        fl.addWidget(self.view)
        self.backdrop = BackdropController(self.view, self.ctx, self)   # the canvas's colour and grid, per theme

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.btn_fold = icon_button("left", "", size=16)
        self.btn_fold.clicked.connect(lambda: self.set_tabs_folded(not self.tabs_folded))
        self.tabs.setCornerWidget(self.btn_fold, Qt.TopLeftCorner)
        self.inputs_tab = self._build_inputs()
        self.tabs.addTab(self.inputs_tab, "Inputs")
        self.problems = QListWidget()
        self.problems.itemClicked.connect(lambda it: self.select(it.data(Qt.UserRole)) if it.data(Qt.UserRole)
                                          else None)
        self.tabs.addTab(self.problems, "Problems")
        self.logview = QPlainTextEdit(readOnly=True)
        self.logview.setMaximumBlockCount(5000)
        self.logview.setPlaceholderText("Messages from this workflow's runs appear here.")
        self.tabs.addTab(self.logview, "Log")
        self.report = QPlainTextEdit(readOnly=True)
        self.report.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.report.setPlaceholderText("The selected step's report, or the selected file's run.")
        self.tabs.addTab(self.report, "Report")
        self.tabs_box = QWidget()
        tl = QVBoxLayout(self.tabs_box)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(self.tabs)
        self._build_rail()

        st = QWidget()
        self.preview_box = st
        sl = QVBoxLayout(st)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.info_line = QLabel("")
        self.info_line.setFont(mono(11.5))
        self.info_line.setProperty("class", "mono")
        row.addWidget(self.info_line, 1)
        row.addWidget(self._build_picker())
        sl.addLayout(row)
        self.stage = PreviewStage(self.theme, self.ctx.settings)
        self.stage.set_art(self.ctx.art)
        sl.addWidget(self.stage, 1)

        self.body = QWidget()
        self.body_lay = QVBoxLayout(self.body)
        self.body_lay.setContentsMargins(0, 0, 0, 0)
        self.split_root = self.split_inner = None
        self.tabs_folded = bool(self.ctx.settings.get("workflow_tabs_folded", False))
        self._sizes_timer = QTimer(self, singleShot=True, interval=400, timeout=self._save_sizes)
        ml.addWidget(self.body, 1)
        self._arrange(self.ctx.settings.get("workflow_layout", "stacked"))
        self.outer.addWidget(main)
        self.outer.addWidget(self._build_inspector())
        self.outer.setStretchFactor(0, 0)
        self.outer.setStretchFactor(1, 1)
        self.outer.setStretchFactor(2, 0)
        self.outer.setSizes([250, 900, INSPECTOR_W])
        self.quick = QuickAdd(self, self.ctx)
        self.quick.chosen.connect(self._quick_chosen)
        self._quick_ctx = (None, None)

    def _build_head(self):
        head = QVBoxLayout()
        head.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(4)
        self.file_label = QLabel("")             # the library file: in each tab's tooltip now, kept for the head
        self.doc_tabs = QTabBar()
        self.doc_tabs.setObjectName("docTabs")
        self.doc_tabs.setDocumentMode(True)
        self.doc_tabs.setDrawBase(False)
        self.doc_tabs.setExpanding(False)
        self.doc_tabs.setMovable(True)
        self.doc_tabs.setUsesScrollButtons(True)
        self.doc_tabs.setElideMode(Qt.ElideNone)      # names are shortened by _tab_label: tabs keep a width
        self.doc_tabs.setFont(sans(11.5))
        self.doc_tabs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.doc_tabs.currentChanged.connect(self._tab_chosen)
        self.doc_tabs.tabMoved.connect(self._tab_moved)
        self.doc_tabs.customContextMenuRequested.connect(self._tab_menu)
        # many workflows: the strip elides and scrolls; arrows step through them, the list shows them all
        self.btn_prev_doc = icon_button("left", "", self.theme, size=15)
        self.btn_prev_doc.clicked.connect(lambda: self.step_doc(-1))
        self.btn_next_doc = icon_button("right", "", self.theme, size=15)
        self.btn_next_doc.clicked.connect(lambda: self.step_doc(1))
        self.btn_docs = icon_button("down", "Every workflow of the project (Ctrl+Shift+W)", self.theme, size=14)
        self.btn_docs.setObjectName("docsList")
        self.btn_docs.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn_docs.setLayoutDirection(Qt.RightToLeft)      # the count, then the arrow
        self.btn_docs.clicked.connect(self.show_doc_menu)
        for b in (self.btn_prev_doc, self.btn_next_doc, self.btn_docs):
            b.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)     # the strip is what gives way
            top.addWidget(b, 0, Qt.AlignVCenter)
        # its natural width while there is room; crowded, it shrinks (names elide, the shown tab is scrolled to)
        top.addWidget(self.doc_tabs, 0, Qt.AlignBottom)
        self.btn_add_doc = icon_button("plus", "Add a workflow to the project (Ctrl+N)", self.theme, size=16)
        self.btn_add_doc.clicked.connect(self.new_workflow)
        top.addWidget(self.btn_add_doc, 0, Qt.AlignVCenter)
        top.addStretch(1)
        top.addSpacing(12)
        self.state_badge = badge("not checked")
        top.addWidget(self.state_badge)
        head.addLayout(top)
        tl = QHBoxLayout()
        tl.setSpacing(6)
        self.title = ElidedLabel("")
        self.title.setProperty("class", "title")
        self.title.setFont(sans(26, 300))
        tl.addWidget(self.title, 1)
        self.toolbar = {}
        for key, text, tip, fn in (
                ("new", "New", "Add an empty workflow to the project (Ctrl+N)", self.new_workflow),
                ("open", "Open…", "Add a saved workflow to the project", self.open_dialog),
                ("save", "Save", "Save the workflow in the library (Ctrl+Alt+S; Ctrl+S saves the project)",
                 self.save),
                ("saveas", "Save as…", "Save under another name (Ctrl+Alt+Shift+S)", self.save_as),
                ("undo", "Undo", "Undo (Ctrl+Z)", self.undo_group.undo),
                ("redo", "Redo", "Redo (Ctrl+Y)", self.undo_group.redo),
                ("layout", "Lay out", "Arrange the steps left to right (L)", self.layout_graph),
                ("fit", "Fit", "Fit the graph in view (F)", self.view_fit)):
            b = QPushButton(text)
            b.setProperty("variant", "ghost")
            b.setToolTip(shown(tip))
            b.clicked.connect(fn)
            if key == "layout":                 # the page's arrangement, then the canvas's own Lay out and Fit
                tl.addSpacing(6)
                tl.addWidget(self._build_layout_switch())
            tl.addWidget(b)
            self.toolbar[key] = b
        self.undo_group.canUndoChanged.connect(self.toolbar["undo"].setEnabled)
        self.undo_group.canRedoChanged.connect(self.toolbar["redo"].setEnabled)
        self.toolbar["undo"].setEnabled(False)
        self.toolbar["redo"].setEnabled(False)
        head.addLayout(tl)
        return head

    def _build_layout_switch(self) -> QWidget:
        self.layout_seg = Segmented([("stacked", "Stacked"), ("side", "Side by side")], columns=2, tips={
            "stacked": "The pipeline across the top, left to right; the tabs and the preview below it.",
            "side": "The pipeline on the left, top to bottom, with the tabs under it; the preview on the right, "
                    "at full height."})
        self.layout_seg.setMinimumWidth(196)
        self.layout_seg.picked.connect(self.set_layout)
        return self.layout_seg

    def _build_rail(self) -> None:
        """What stays of the folded tabs: a button to unfold them, and one per tab that unfolds to it."""
        self.rail = QFrame(objectName="foldRail")
        self.rail_lay = QBoxLayout(QBoxLayout.TopToBottom, self.rail)
        self.rail_lay.setContentsMargins(3, 6, 3, 6)
        self.rail_lay.setSpacing(4)
        self.btn_unfold = icon_button("right", "Show Inputs, Problems, Log and Report", size=16)
        self.btn_unfold.clicked.connect(lambda: self.set_tabs_folded(False))
        self.rail_lay.addWidget(self.btn_unfold)
        self.rail_tabs = {}
        for name, glyph, widget in (("Inputs", "file", self.inputs_tab), ("Problems", "warn", self.problems),
                                    ("Log", "log", self.logview), ("Report", "doc", self.report)):
            b = icon_button(glyph, name, size=16)
            b.clicked.connect(lambda _=False, w=widget: self.show_tab(w))
            self.rail_lay.addWidget(b)
            self.rail_tabs[name] = b
        self.rail_lay.addStretch(1)

    def _build_picker(self) -> QWidget:
        """While the tabs are folded: the file the preview uses, as the hidden list would select it."""
        self.btn_prev = icon_button("up", "Previous file", size=14)
        self.btn_prev.clicked.connect(lambda: self._step_input(-1))
        self.picker = QComboBox()
        self.picker.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.picker.setMinimumContentsLength(16)
        self.picker.setMaximumWidth(300)
        self.picker.setToolTip("The file the preview runs on")
        self.picker.activated.connect(self._picked)
        self.btn_next = icon_button("down", "Next file", size=14)
        self.btn_next.clicked.connect(lambda: self._step_input(1))
        self.picker_status = QLabel("")
        self.picker_status.setFont(mono(11.5))
        self.picker_box = QWidget()
        pl = QHBoxLayout(self.picker_box)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(2)
        for w in (self.btn_prev, self.picker, self.btn_next):
            pl.addWidget(w)
        pl.addSpacing(6)
        pl.addWidget(self.picker_status)
        self.picker_box.hide()
        return self.picker_box

    # ================================================================== arrangement
    def _arrange(self, mode: str) -> None:
        """Put the canvas, the tabs and the preview in the stacked or side-by-side arrangement. The three parts move
        into new splitters; the workflow is not touched (side by side only draws it top to bottom)."""
        mode = "side" if mode == "side" else "stacked"
        first = self.split_root is None
        if not first:
            self._save_sizes()
        old = self.split_root
        if mode == "side":                     # H[ V[canvas, tabs] + rail, preview ]
            left = QWidget()
            ll = QVBoxLayout(left)
            ll.setContentsMargins(0, 0, 0, 0)
            ll.setSpacing(6)
            inner = QSplitter(Qt.Vertical)
            inner.addWidget(self.canvas_frame)
            inner.addWidget(self.tabs_box)
            ll.addWidget(inner, 1)
            ll.addWidget(self.rail)
            self.rail_lay.setDirection(QBoxLayout.LeftToRight)
            self.rail_lay.setContentsMargins(6, 3, 6, 3)
            root = QSplitter(Qt.Horizontal)
            root.addWidget(left)
            root.addWidget(self.preview_box)
            root.setStretchFactor(1, 1)
            defaults = {"root": [420, 580], "inner": [600, 260]}
        else:                                  # V[ canvas, rail + H[tabs, preview] ]
            bottom = QWidget()
            bl = QHBoxLayout(bottom)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.setSpacing(6)
            inner = QSplitter(Qt.Horizontal)
            inner.addWidget(self.tabs_box)
            inner.addWidget(self.preview_box)
            bl.addWidget(self.rail)
            bl.addWidget(inner, 1)
            self.rail_lay.setDirection(QBoxLayout.TopToBottom)
            self.rail_lay.setContentsMargins(3, 6, 3, 6)
            root = QSplitter(Qt.Vertical)
            root.addWidget(self.canvas_frame)
            root.addWidget(bottom)
            defaults = {"root": [520, 330], "inner": [520, 520]}
        for sp in (root, inner):
            sp.setChildrenCollapsible(False)
            sp.setHandleWidth(8)
            sp.splitterMoved.connect(lambda *_: self._sizes_timer.start())
        self.layout_mode = mode
        self.split_root, self.split_inner = root, inner
        self.body_lay.addWidget(root)
        if old is not None:                    # its parts have moved out: only the empty splitters go
            self.body_lay.removeWidget(old)
            old.deleteLater()
        saved = self.ctx.settings.get(f"workflow_sizes_{mode}") or {}
        sizes = {k: saved.get(k) if isinstance(saved.get(k), list) and len(saved.get(k)) == 2 else v
                 for k, v in defaults.items()}
        root.setSizes(sizes["root"])
        inner.setSizes(sizes["inner"])
        self._tabs_size = sizes["inner"][self._tabs_index()]
        for w in (self.canvas_frame, self.preview_box):
            w.setVisible(True)
        self._apply_fold()
        self.layout_seg.set_value(mode)
        self.view.set_vertical(mode == "side")
        self.toolbar["layout"].setToolTip(shown("Arrange the steps top to bottom (L)" if mode == "side" else
                                                "Arrange the steps left to right (L)"))
        if not first:
            self._rebuild()
            QTimer.singleShot(0, self.view_fit)

    def _tabs_index(self) -> int:
        return 1 if self.layout_mode == "side" else 0

    def set_layout(self, mode: str) -> None:
        """Stacked or side by side (remembered); a view choice, so the workflow stays as it is."""
        if mode == getattr(self, "layout_mode", None):
            return
        self._arrange(mode)
        self.ctx.settings.set("workflow_layout", self.layout_mode)

    def _save_sizes(self) -> None:
        if self.split_root is None:
            return
        key = f"workflow_sizes_{self.layout_mode}"
        saved = dict(self.ctx.settings.get(key) or {})
        saved["root"] = self.split_root.sizes()
        if not self.tabs_folded:               # folded, the tabs have no size: keep the one they will come back to
            saved["inner"] = self.split_inner.sizes()
        if saved != self.ctx.settings.get(key):
            self.ctx.settings.set(key, saved)

    # ================================================================== folding the tabs
    def set_tabs_folded(self, folded: bool, save: bool = True) -> None:
        """Fold Inputs · Problems · Log · Report away (to the left when stacked, down when side by side) so the
        preview or the pipeline takes their room, or bring them back at the size they had. While folded, a rail
        keeps a button per tab and a picker beside the preview selects the file."""
        if folded == self.tabs_folded:
            return
        i = self._tabs_index()
        if folded:
            self._tabs_size = self.split_inner.sizes()[i]
        self.tabs_folded = folded
        self._apply_fold()
        if not folded and self._tabs_size > 0:
            total = sum(self.split_inner.sizes())
            if total > self._tabs_size:
                rest = total - self._tabs_size
                self.split_inner.setSizes([self._tabs_size, rest] if i == 0 else [rest, self._tabs_size])
        if save:
            self.ctx.settings.set("workflow_tabs_folded", folded)
            self._save_sizes()

    def _apply_fold(self) -> None:
        folded = self.tabs_folded
        self.tabs_box.setVisible(not folded)
        self.rail.setVisible(folded)
        side = self.layout_mode == "side"
        apply_icon(self.btn_fold, self.theme, "down" if side else "left")
        self.btn_fold.setToolTip("Fold Inputs, Problems, Log and Report away, for a "
                                 + ("taller pipeline" if side else "wider preview"))
        apply_icon(self.btn_unfold, self.theme, "up" if side else "right")
        self._tint_rail()
        self._sync_picker()

    def _tint_rail(self) -> None:
        errs = W.errors(self.issues)
        warns = [i for i in self.issues if i.level == "warning"]
        tone = "danger" if errs else ("warning" if warns else "text-2")
        for name, b in self.rail_tabs.items():
            apply_icon(b, self.theme, tone=tone if name == "Problems" else "text-2")
        n = len(self.issues)
        self.rail_tabs["Problems"].setToolTip(f"Problems · {len(errs)} error(s), {len(warns)} warning(s)" if n
                                              else "Problems")
        n_files = len(self.files)
        self.rail_tabs["Inputs"].setToolTip(f"Inputs · {n_files} file(s)" if n_files else "Inputs")
        for b in (self.btn_prev, self.btn_next):
            apply_icon(b, self.theme)

    def show_tab(self, widget: QWidget) -> None:
        """Bring the tabs back if they are folded, and open this one."""
        self.set_tabs_folded(False)
        self.tabs.setCurrentWidget(widget)

    def _sync_picker(self) -> None:
        """Fill the compact picker from the file list (same order, same selection); shown only while folded."""
        keys = self.queue.keys()
        self.picker_box.setVisible(self.tabs_folded and bool(keys))
        if not self.tabs_folded:
            return
        cur = self.current_file()
        if [self.picker.itemData(i) for i in range(self.picker.count())] != keys:
            self.picker.blockSignals(True)
            self.picker.clear()
            for k in keys:
                self.picker.addItem(Path(k).name, k)
                self.picker.setItemData(self.picker.count() - 1, k, Qt.ToolTipRole)
            self.picker.blockSignals(False)
        self.picker.blockSignals(True)
        self.picker.setCurrentIndex(keys.index(cur) if cur in keys else -1)
        self.picker.blockSignals(False)
        i = self.picker.currentIndex()
        self.btn_prev.setEnabled(len(keys) > 1 and i != 0)
        self.btn_next.setEnabled(len(keys) > 1 and i != len(keys) - 1)
        it = self.files.get(cur)
        self.picker_status.setText(it.text(1) if it is not None else "")
        if it is not None:
            self.picker_status.setStyleSheet(f"color: {it.foreground(1).color().name()};")
        self.picker_status.setToolTip(it.toolTip(1) if it is not None else "")

    def _picked(self, i: int) -> None:
        key = self.picker.itemData(i)
        if key in self.files:
            self.queue.setCurrentItem(self.files[key])

    def _step_input(self, step: int) -> None:
        n = self.picker.count()
        if n:
            i = self.picker.currentIndex()
            self._picked(max(0, min(n - 1, (i + step) if i >= 0 else 0)))

    def _build_inputs(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.setSpacing(6)
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.files_label = label("files to run on")
        bar.addWidget(self.files_label)
        bar.addStretch(1)
        self.btn_add = QPushButton("Add files…")
        self.btn_add.clicked.connect(self.pick_files)
        self.btn_add_dir = QPushButton("Add folder…")
        self.btn_add_dir.clicked.connect(self.pick_folder)
        from ..catalogue import catalogue_button
        self.btn_catalogue = catalogue_button(self.theme, tip="Run the workflow on files from the Library: your own, "
                                                              "or ready-made models (busts, statues, animals, shapes "
                                                              "and more).")
        self.btn_catalogue.clicked.connect(self.pick_catalogue)
        self.btn_remove = QPushButton("Remove")
        self.btn_remove.clicked.connect(self.remove_selected)
        for b in (self.btn_add, self.btn_add_dir, self.btn_catalogue, self.btn_remove):
            bar.addWidget(b)
        lay.addLayout(bar)
        self.queue = FileQueue(self.theme, [("saved", "Saved")],
                               "Drop the files to run the workflow on here\n\nor use  Add files…\n\n"
                               "(for 3D models, the  Catalogue… has ready-made ones)")
        self.queue.itemSelectionChanged.connect(self._file_selected)
        self.queue.itemSelectionChanged.connect(self._sync_picker)
        self.queue.itemDoubleClicked.connect(lambda it, _c: self._reveal_saved(it.data(0, Qt.UserRole)))
        self.queue.ticks_changed.connect(self._ticks_changed)
        self.queue.customContextMenuRequested.connect(self._queue_menu)
        lay.addWidget(self.queue, 1)
        return w

    def _build_inspector(self) -> QWidget:
        side = QWidget()
        side.setObjectName("inspector")
        side.setMinimumWidth(300)
        side.setMaximumWidth(640)
        outer = QVBoxLayout(side)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        outer.addWidget(self.scroll, 1)
        # the whole workflow's controls, set apart from the step settings above: a tinted panel with its own title,
        # where the next thing to do (Check, then Run) is always the bright button. It folds to one line, or moves
        # to a small window of its own (controls.py), so the step settings get the room.
        act = RunControls(self)
        self.run_panel = act
        self.run_icon, self.run_badge, self.run_note = act.run_icon, act.run_badge, act.run_note
        self.btn_check, self.btn_run, self.btn_vary = act.btn_check, act.btn_run, act.btn_vary
        self.btn_cancel, self.btn_open = act.btn_cancel, act.btn_open
        self.btn_check.clicked.connect(self.check)
        self.btn_run.clicked.connect(lambda: self.run_all())
        self.btn_vary.clicked.connect(self.run_variation)
        self.btn_cancel.clicked.connect(self.cancel)
        self.btn_open.clicked.connect(self.open_output_folder)
        act.fold_toggled.connect(lambda: self.set_controls_collapsed(not act.collapsed))
        act.detach_toggled.connect(lambda: self.set_controls_detached(not act.detached))
        act.set_collapsed(bool(self.ctx.settings.get(CONTROLS_COLLAPSED, False)))
        self._inspector_lay = outer
        self.controls_window = None
        outer.addWidget(act)
        return side

    def _shortcuts(self) -> None:
        def sc(seq, fn):
            s = QShortcut(QKeySequence(seq), self)
            s.setContext(Qt.WidgetWithChildrenShortcut)
            s.activated.connect(fn)
        sc("Ctrl+Alt+S", self.save)                 # Ctrl+S and Ctrl+Shift+S save the project (ui/shell.py)
        sc("Ctrl+Alt+Shift+S", self.save_as)
        sc("Ctrl+N", self.new_workflow)
        sc("Ctrl+Z", self.undo_group.undo)
        sc("Ctrl+Y", self.undo_group.redo)
        sc("Ctrl+Shift+Z", self.undo_group.redo)
        sc("Ctrl+PgDown", lambda: self.step_doc(1))
        sc("Ctrl+PgUp", lambda: self.step_doc(-1))
        sc("Ctrl+Shift+W", self.show_doc_menu)
        sc("Ctrl+Shift+D", lambda: self.set_controls_detached(not self.run_panel.detached))

    # ================================================================== the workflow controls: folded, detached
    def set_controls_collapsed(self, on: bool) -> None:
        self.run_panel.set_collapsed(on)
        self.ctx.settings.set(CONTROLS_COLLAPSED, bool(on))
        if self.controls_window is not None and self.run_panel.detached:
            self.controls_window.fit_height()

    def set_controls_detached(self, on: bool, save: bool = True) -> None:
        """Move the controls to their own small window (on) or back under the step settings (off)."""
        panel = self.run_panel
        if save:
            self.ctx.settings.set(CONTROLS_DETACHED, bool(on))
        if bool(on) == panel.detached:
            return
        if on:
            if self.controls_window is None:
                self.controls_window = ControlsWindow(self.window())
                self.controls_window.closed.connect(lambda: self.set_controls_detached(False))
                self.controls_window.moved.connect(self._save_controls_place)
            self._inspector_lay.removeWidget(panel)
            panel.set_detached(True)
            self.controls_window.hold(panel)
            self.controls_window.place(self.ctx.settings.get(CONTROLS_GEOMETRY, ""), self.window())
            if self.isVisible():
                self.controls_window.show()
        else:
            w = self.controls_window
            if w is not None:
                self._save_controls_place()
                w.hide()
            panel.set_detached(False)
            self._inspector_lay.addWidget(panel)
            panel.show()

    def _save_controls_place(self) -> None:
        w = self.controls_window
        if w is not None and w.isVisible():
            self.ctx.settings.set(CONTROLS_GEOMETRY, bytes(w.saveGeometry()).hex())

    def hideEvent(self, e):
        super().hideEvent(e)
        if self.controls_window is not None and not e.spontaneous():   # another page: the controls go with it
            self.controls_window.hide()

    # ================================================================== files
    def workflow_dir(self) -> Path:
        d = Path(self.ctx.settings.get("workflow_dir") or (config_dir() / "workflows"))
        d.mkdir(parents=True, exist_ok=True)
        return d

    def saved_workflows(self) -> list[Path]:
        try:
            files = [p for p in self.workflow_dir().glob(f"*{W.EXT}") if not p.name.startswith(".")]
        except OSError:
            return []
        return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)

    def _restore(self) -> None:
        if self._restore_set():
            self.library.set_saved(self.saved_workflows())
            return
        draft = self.workflow_dir() / DRAFT
        loaded = False
        if draft.exists():
            try:
                data = json.loads(draft.read_text(encoding="utf-8"))
                self._set_workflow(W.Workflow.from_dict(data), Path(data["draft_of"]) if data.get("draft_of") else
                                   None, dirty=bool(data.get("dirty")))
                loaded = True
            except (OSError, ValueError, KeyError, W.WorkflowError):
                loaded = False
        if not loaded:
            last = self.ctx.settings.get("last_workflow")
            if last and Path(last).exists():
                try:
                    self._set_workflow(W.load(last), Path(last))
                    loaded = True
                except W.WorkflowError:
                    pass
        if not loaded:
            self._set_workflow(W.Workflow(), None)
        self.library.set_saved(self.saved_workflows())

    def _restore_set(self) -> bool:
        """The workflows open when the app last closed, and the one shown. False when there is no such draft."""
        f = self.workflow_dir() / DRAFT_SET
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            entries = [e for e in data.get("workflows") or [] if isinstance(e, dict)]
        except (OSError, ValueError, AttributeError):
            return False
        docs = []
        for e in entries:
            try:
                wf = W.Workflow.from_dict(e)
            except (W.WorkflowError, ValueError, TypeError, KeyError):
                continue
            docs.append(self._new_doc(wf, Path(e["draft_of"]) if e.get("draft_of") else None, bool(e.get("dirty"))))
        if not docs:
            return False
        active = data.get("active") if isinstance(data.get("active"), int) else 0
        self._replace_docs(docs, active)
        return True

    def _set_workflow(self, wf: W.Workflow, path: Path | None, dirty: bool = False) -> None:
        """Put `wf` in the shown workflow's place (its files stay)."""
        self.ctx.session_changed.emit()
        self.wf, self.path, self.dirty = wf, path, dirty
        self.doc.raw = None
        self.doc.reset_runs()
        self.undo.clear()
        self._show_current()

    def _show_current(self) -> None:
        """Redraw everything for the shown workflow."""
        self.view.setEnabled(self.doc.raw is None)
        self._rebuild()
        self._fill_problems()
        self.report.clear()
        self._show_inspector()
        self._show_preview()
        self.library.set_kind(self._out_kind(self.selected))
        self._update_controls()
        self._fit_pending = not self.isVisible()
        QTimer.singleShot(0, self.view_fit)

    # ================================================================== several workflows (doc.py)
    def _new_doc(self, wf: W.Workflow | None = None, path: Path | None = None, dirty: bool = False) -> WorkflowDoc:
        doc = WorkflowDoc(wf, path, dirty, parent=self)
        self.undo_group.addStack(doc.undo)
        return doc

    def _unique_name(self, name: str) -> str:
        names = {d.name for d in self.docs}
        if name not in names:
            return name
        base = name
        for i in range(2, 1000):
            if f"{base} {i}" not in names:
                return f"{base} {i}"
        return name

    def add_doc(self, wf: W.Workflow | None = None, path: Path | None = None, dirty: bool = False,
                show: bool = True) -> WorkflowDoc:
        doc = self._new_doc(wf, path, dirty)
        self.docs.append(doc)
        self._sync_tabs()
        if show:
            self.show_doc(len(self.docs) - 1)
        self.ctx.session_changed.emit()
        return doc

    def _replace_docs(self, docs: list, active: int = 0) -> None:
        """Every open workflow replaced by `docs` (none: one empty), `active` shown. Runs are over (callers check)."""
        for jid, job in list(self.jobs.items()):
            self.ctx.bridge.cancel(jid)
            self.jobs.pop(jid, None)
        old = self.docs
        self.docs = docs or [self._new_doc()]
        for d in old:
            if d not in self.docs:
                self.undo_group.removeStack(d.undo)
        self.shown = None
        self._sync_tabs()
        self.show_doc(min(max(active, 0), len(self.docs) - 1), force=True)

    def doc_index(self, doc=None) -> int:
        doc = doc or self.shown
        return self.docs.index(doc) if doc in self.docs else -1

    def show_doc(self, i: int, force: bool = False) -> None:
        """Show the i-th workflow: its steps, files, checks and results. A run of another one goes on."""
        if not 0 <= i < len(self.docs):
            return
        doc = self.docs[i]
        if doc is self.shown and not force:
            return
        old = self.shown
        if old is not None and old in self.docs:          # its preview and Aim preparation stop; a run goes on
            for jid, job in list(self.jobs.items()):
                if job["doc"] is old and job["action"] != "run":
                    self.ctx.bridge.cancel(jid)
            old.preview_job = None
        self.doc = self.shown = doc
        self.undo_group.setActiveStack(doc.undo)
        self._fill_queue()
        self._show_current()
        self._sync_tabs()
        if self.isVisible():                   # at start the window is still being built: no status line yet
            self.ctx.status(self.status_text())

    def step_doc(self, step: int) -> None:
        if len(self.docs) > 1:
            self.show_doc((self.doc_index() + step) % len(self.docs))

    def _tab_chosen(self, i: int) -> None:
        if i >= 0:
            self.show_doc(i)

    def _tab_moved(self, a: int, b: int) -> None:
        self.docs.insert(b, self.docs.pop(a))
        self._sync_tabs()
        self.ctx.session_changed.emit()
        self.autosave.start()

    def _dot(self, color: str) -> object:
        pm = QPixmap(10, 10)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(2, 2, 6, 6)
        p.end()
        from PySide6.QtGui import QIcon
        return QIcon(pm)

    def _sync_tabs(self) -> None:
        """One tab per workflow: its name (• when its library file is behind), a dot while it runs."""
        bar = self.doc_tabs
        bar.blockSignals(True)
        while bar.count() > len(self.docs):
            bar.removeTab(bar.count() - 1)
        while bar.count() < len(self.docs):
            bar.addTab("")
        for i, d in enumerate(self.docs):
            if bar.tabText(i) != _tab_label(d.name):
                bar.setTabText(i, _tab_label(d.name))
            close = bar.tabButton(i, QTabBar.RightSide)
            if close is None:              # a small ×, on the shown tab only: the strip stays quiet
                close = icon_button("close", "Remove from the project", self.theme, size=12)
                close.clicked.connect(lambda _=False, b=close: self._close_tab(b))
                bar.setTabButton(i, QTabBar.RightSide, close)
            close._doc = d
            close.setVisible(d is self.shown)
            if d.raw is not None:
                tip = f"{d.name}\nMade by a newer Atlas Toolkit: kept in the project as it is, but not shown or run here."
            elif d.batch is not None:
                tip = f"{d.name}\nRunning: {d.batch['done']} of {d.batch['total']} done."
            else:
                tip = f"{d.name}\n" + (f"In the library: {d.path.name}" if d.path else "Not in the workflow library")
            bar.setTabToolTip(i, tip)
            bar.setTabIcon(i, self._dot(self.theme["accent"]) if d.batch is not None else QIcon_null())
            bar.setTabTextColor(i, QColor(self.theme["text-4"]) if d.raw is not None else QColor())
        i = self.doc_index()
        if i >= 0:
            bar.setCurrentIndex(i)
        bar.blockSignals(False)
        self._sync_doc_nav()

    def _sync_doc_nav(self) -> None:
        """The arrows and the list button: shown with two workflows or more, their tips naming where they go."""
        n = len(self.docs)
        many = n > 1
        for b in (self.btn_prev_doc, self.btn_next_doc, self.btn_docs):
            b.setVisible(many)
        if not many:
            return
        i = max(self.doc_index(), 0)
        self.btn_prev_doc.setToolTip(f"Previous workflow: {self.docs[(i - 1) % n].name} (Ctrl+PgUp)")
        self.btn_next_doc.setToolTip(f"Next workflow: {self.docs[(i + 1) % n].name} (Ctrl+PgDn)")
        if self.btn_docs.text() != str(n):
            self.btn_docs.setText(str(n))
            # QToolButton keeps the size it worked out while hidden; changing the style makes it measure again
            self.btn_docs.setToolButtonStyle(Qt.ToolButtonIconOnly)
            self.btn_docs.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn_docs.setMinimumWidth(self.btn_docs.sizeHint().width())   # the style's min-width would win
        self.btn_docs.setToolTip(f"All {n} workflows of the project: choose one to show it (Ctrl+Shift+W)")

    def doc_menu(self) -> QMenu:
        """Every workflow of the project, the shown one ticked, a running one dotted; a filter above eight."""
        from PySide6.QtWidgets import QLineEdit, QWidgetAction
        m = QMenu(self)
        m.setToolTipsVisible(True)
        acts = []
        if len(self.docs) > 8:
            field = QLineEdit()
            field.setPlaceholderText("Find a workflow…")
            field.setClearButtonEnabled(True)
            wa = QWidgetAction(m)
            box = QWidget()
            bl = QHBoxLayout(box)
            bl.setContentsMargins(8, 6, 8, 6)
            bl.addWidget(field)
            wa.setDefaultWidget(box)
            m.addAction(wa)
            m.addSeparator()

            def filt(text):
                t = text.strip().lower()
                for a in acts:
                    a.setVisible(not t or t in a.text().lower())
            field.textChanged.connect(filt)

            def first():                       # Enter shows the first match
                hit = next((a for a in acts if a.isVisible()), None)
                if hit is not None:
                    hit.trigger()
                    m.close()
            field.returnPressed.connect(first)
            m.aboutToShow.connect(field.setFocus)
            m.field = field
        for i, d in enumerate(self.docs):
            a = m.addAction(d.name)
            a.setCheckable(True)
            a.setChecked(d is self.shown)
            if d.batch is not None:
                a.setIcon(self._dot(self.theme["accent"]))
                a.setToolTip(f"Running: {d.batch['done']} of {d.batch['total']} done.")
            elif d.raw is not None:
                a.setToolTip("Made by a newer Atlas Toolkit: kept in the project as it is.")
            else:
                a.setToolTip(f"In the library: {d.path.name}" if d.path else "Not in the workflow library")
            a.triggered.connect(lambda _=False, doc=d: self.show_doc(self.doc_index(doc)))
            acts.append(a)
        m.acts = acts
        m.addSeparator()
        m.addAction(icon("plus", self.theme["text-2"], 16), "New workflow", self.new_workflow)
        return m

    def show_doc_menu(self) -> None:
        if not self.isVisible():
            return
        m = self.doc_menu()
        b = self.btn_docs if self.btn_docs.isVisible() else self.doc_tabs
        m.exec(b.mapToGlobal(b.rect().bottomLeft()))

    def _close_tab(self, button) -> None:
        doc = getattr(button, "_doc", None)
        if doc in self.docs:
            self.remove_doc(self.docs.index(doc))

    def _tab_menu(self, pos) -> None:
        i = self.doc_tabs.tabAt(pos)
        if i < 0:
            return
        doc = self.docs[i]
        th = self.theme["text-2"]
        m = QMenu(self)
        m.addAction(icon("pen", th, 16), "Rename…", lambda: self.rename_doc(i)).setEnabled(doc.raw is None)
        m.addAction(icon("copy", th, 16), "Duplicate", lambda: self.duplicate_doc(i)).setEnabled(doc.raw is None)
        m.addAction(icon("save", th, 16), "Save in the library…",
                    lambda: (self.show_doc(i), self.save())).setEnabled(doc.raw is None)
        m.addSeparator()
        m.addAction(icon("trash", th, 16), "Remove from project…", lambda: self.remove_doc(i))
        m.exec(self.doc_tabs.mapToGlobal(pos))

    def rename_doc(self, i: int) -> None:
        self.show_doc(i)
        name, ok = QInputDialog.getText(self, "Rename workflow", "Name:", text=self.wf.name)
        if ok and name.strip():
            self.set_workflow_attrs(name=name.strip())

    def duplicate_doc(self, i: int) -> None:
        src = self.docs[i]
        wf = W.Workflow.from_dict(src.wf.to_dict())
        wf.name = self._unique_name(f"{src.wf.name} copy")
        doc = self.add_doc(wf, None, True, show=False)
        doc.rows = {k: ("Ready", "accent", "") for k in src.rows if k not in src.missing}
        doc.unticked = set(src.unticked) & set(doc.rows)
        self.show_doc(self.docs.index(doc))
        self.autosave.start()

    def remove_question(self, doc) -> str:
        n_steps, n_files = len(doc.wf.nodes), len(doc.rows)
        what = " and ".join(x for x in (f"{n_steps} step{'s' if n_steps != 1 else ''}" if n_steps else "",
                                        f"{n_files} file{'s' if n_files != 1 else ''}" if n_files else "") if x)
        return (f"Remove “{doc.name}” from the project?\n\n" + (f"Its {what} leave the project " if what else
                "It leaves the project ") + "(the files stay where they are"
                + ("; its library file is kept" if doc.path else "") + ").")

    def remove_doc(self, i: int, ask: bool = True, always_ask: bool = False) -> bool:
        """Take the i-th workflow out of the page (and so out of the project). Asks first when it holds steps or
        files (always with `always_ask`); refused while it runs."""
        if not 0 <= i < len(self.docs):
            return False
        doc = self.docs[i]
        if doc.batch is not None:
            self.ctx.toast(f"“{doc.name}” is running: cancel its run first.", "warning")
            return False
        if ask and (always_ask or not doc.empty()) and QMessageBox.question(
                self, "Remove workflow", self.remove_question(doc)) != QMessageBox.Yes:
            return False
        for jid, job in list(self.jobs.items()):
            if job["doc"] is doc:
                self.ctx.bridge.cancel(jid)
                self.jobs.pop(jid, None)
        was_shown = doc is self.shown
        self.docs.pop(i)
        self.undo_group.removeStack(doc.undo)
        if not self.docs:
            self.docs.append(self._new_doc())
        if was_shown:
            self.shown = None
            self._sync_tabs()
            self.show_doc(min(i, len(self.docs) - 1), force=True)
        else:
            self._sync_tabs()
        self.ctx.session_changed.emit()
        self._save_draft()
        return True

    @contextlib.contextmanager
    def _acting(self, doc):
        """Act on `doc` (a run of a workflow not shown reports back): page attributes are its own meanwhile, and
        only the shown workflow's widgets change."""
        prev, self.doc = self.doc, doc
        try:
            yield
        finally:
            self.doc = prev

    def _showing(self) -> bool:
        return self.doc is self.shown

    def _row(self, key: str, text: str, tone: str, tip: str = "") -> None:
        """A file's status in its workflow's list (kept with the workflow; drawn when it is the one shown)."""
        self.doc.rows[key] = (text, tone, tip)
        if self._showing() and key in self.files:
            self.queue.set_status(self.files[key], text, tone, tip)

    def _fill_queue(self) -> None:
        """The list of files shows the shown workflow's."""
        for it in self.files.values():
            self.queue.takeTopLevelItem(self.queue.indexOfTopLevelItem(it))
        self.files = {}
        for key, (text, tone, tip) in self.doc.rows.items():
            it = self.files[key] = self.queue.add_row(key, W.saved_path(key).name, key not in self.doc.unticked)
            self.queue.set_status(it, text, tone, tip)
            if key in self.doc.cells:
                self.queue.set_cells(it, self.doc.cells[key])
        if self.files:
            self.queue.setCurrentItem(self.queue.topLevelItem(0))

    def confirm_discard(self) -> bool:
        if not self.dirty or not self.wf.nodes:
            return True
        r = QMessageBox.question(self, "Workflow", f"Save the changes to “{self.wf.name}” first?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.save()
        return r == QMessageBox.Discard

    def new_workflow(self) -> None:
        """An empty workflow beside the others (Ctrl+N, +)."""
        self.add_doc(W.Workflow(name=self._unique_name("Workflow")))
        self._save_draft()

    def open_dialog(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Open workflow", str(self.workflow_dir()),
                                           f"Workflows (*{W.EXT});;All files (*.*)")
        if f:
            self.open_path(f)

    def open_path(self, path) -> bool:
        """Add a saved workflow to the open ones (or show it, when it is open already); it takes the place of an
        empty, untitled workflow that is shown."""
        for i, d in enumerate(self.docs):
            if d.path is not None and _same(d.path, path):
                self.show_doc(i)
                return True
        try:
            wf = W.load(path)
        except W.WorkflowError as e:
            self.ctx.toast(str(e), "danger")
            return False
        if self.shown.empty() and self.shown.path is None and self.shown.batch is None:
            self._set_workflow(wf, Path(path))
            self._sync_tabs()
        else:
            self.add_doc(wf, Path(path))
        self.ctx.settings.set("last_workflow", str(path))
        self._save_draft()
        self.ctx.toast(f"Opened “{wf.name}”.", "success")
        return True

    def remove_saved(self, path) -> None:
        path = Path(path)
        if QMessageBox.question(self, "Remove workflow", f"Delete {path.name} from the workflow library? Files it "
                                                         "made are not touched.") != QMessageBox.Yes:
            return
        try:
            path.unlink()
        except OSError as e:
            self.ctx.toast(f"Could not remove it: {e}", "danger")
            return
        for d in self.docs:
            if d.path is not None and _same(d.path, path):
                d.path, d.dirty = None, True       # the open workflow stays, as unsaved work
        self._update_head()
        self._save_draft()
        self.library.set_saved(self.saved_workflows())
        self.saved_changed.emit()

    def save(self) -> bool:
        if self.path is None:
            return self.save_as()
        return self._write(self.path)

    def save_as(self) -> bool:
        start = self.workflow_dir() / (W.slug(self.wf.name) + W.EXT)
        f, _ = QFileDialog.getSaveFileName(self, "Save workflow", str(start), f"Workflows (*{W.EXT})")
        return self._write(Path(f)) if f else False

    def _write(self, path: Path) -> bool:
        try:
            path = W.save(self.wf, path)
        except OSError as e:
            self.ctx.toast(f"Could not save: {e}", "danger")
            return False
        self.path, self.dirty = path, False
        self.undo.setClean()
        self.ctx.settings.set("last_workflow", str(path))
        self._save_draft()
        self.library.set_saved(self.saved_workflows())
        self.saved_changed.emit()
        self._update_head()
        self.ctx.session_changed.emit()
        self.ctx.toast(f"Saved {path.name}.", "success", "Show", lambda: reveal(path))
        return True

    def _save_draft(self) -> None:
        """Every open workflow (that this app can read), for the next start."""
        out = []
        for doc in self.docs:
            if doc.raw is not None:
                continue
            d = doc.wf.to_dict()
            d["draft_of"] = str(doc.path) if doc.path else ""
            d["dirty"] = doc.dirty
            out.append(d)
        shown = [d for d in self.docs if d.raw is None]
        active = shown.index(self.shown) if self.shown in shown else 0
        try:
            _write(self.workflow_dir() / DRAFT_SET, {"active": active, "workflows": out})
        except OSError:
            pass

    # ================================================================== editing
    def edit(self, text: str, fn, merge: str = "", structural: bool = True, inspector: bool = False) -> bool:
        """Apply fn() to the workflow as one undoable step."""
        if self.doc.raw is not None:
            self.ctx.toast("This workflow was made by a newer Atlas Toolkit: it is kept as it is, not changed.",
                           "warning")
            return False
        before = self.wf.to_dict()
        try:
            fn()
        except W.WorkflowError as e:
            self.wf = W.Workflow.from_dict(before)
            self.ctx.toast(str(e), "warning")
            self._rebuild()
            return False
        after = self.wf.to_dict()
        if after == before:
            return False
        self.undo.push(Snapshot(self, before, after, text, merge))
        self._changed(structural, inspector)
        return True

    def _restore_snapshot(self, d: dict) -> None:
        self.wf = W.Workflow.from_dict(d)
        if self.selected not in self.wf.nodes:
            self.selected = None
        self._changed(True, True)

    def _changed(self, structural: bool, inspector: bool) -> None:
        self.dirty = True
        self.checked = False
        self.issues = []
        self.problems.clear()
        self.ctx.session_changed.emit()
        self._sync_tabs()
        if structural:
            self._rebuild()
        else:
            self._refresh_cards()
        if inspector:
            self._show_inspector()
        elif isinstance(self.inspector_widget, NodeInspector):
            self.inspector_widget.refresh_example()
        self.library.set_kind(self._out_kind(self.selected))
        self._update_controls()
        self.autosave.start()

    def add_entry(self, entry: str, pos: QPointF | None = None, from_node: str | None = None) -> str | None:
        """Add a step from the library (entry "tool:<id>", "input:<kind>", "save"), connected when it fits."""
        if entry.startswith("tool:"):
            tool = self.reg.tools.get(entry[5:])
            if tool is None:
                return None
            node = W.tool_node(tool)
        elif entry.startswith("input:"):
            node = W.input_node(entry[6:])
        elif entry == "save":
            node = W.save_node()
        else:
            return None
        anchor = from_node or (self.selected if pos is None else None)
        if pos is not None:
            node.pos = self.view.to_model(QPointF(pos.x() - NODE_W / 2, pos.y() - HEAD_H / 2))
        elif anchor in self.wf.nodes:
            ax, ay = self.wf.nodes[anchor].pos
            x, y = ax + NODE_W + 70, ay
            taken = {(round(n.pos[0]), round(n.pos[1])) for n in self.wf.nodes.values()}
            while (round(x), round(y)) in taken:
                y += 120
            node.pos = (x, y)
        else:
            c = self.view.center_pos()
            node.pos = self.view.to_model(QPointF(c.x() - NODE_W / 2, c.y() - HEAD_H / 2))
        holder = {}

        def fn():
            n = self.wf.add(node)
            holder["id"] = n.id
            src = from_node or anchor
            if src in self.wf.nodes and node.type != W.INPUT and W.can_feed(self.wf, src, n.id, W.MAIN, self.reg):
                self.wf.connect(src, n.id, W.MAIN)

        if self.edit(f"Add {W.label_of(node, self.reg)}", fn):
            self.select(holder["id"])
            return holder["id"]
        return None

    def connect_nodes(self, src: str, dst: str, port: str = W.MAIN) -> None:
        self.edit("Connect", lambda: self.wf.connect(src, dst, port))

    def _rewire(self, src, old_dst, old_port, dst, port) -> None:
        def fn():
            self.wf.disconnect(old_dst, old_port)
            self.wf.connect(src, dst, port)
        self.edit("Move arrow", fn)

    def delete(self, nodes: list, edges: list = ()) -> None:
        def fn():
            for d, p in edges:
                self.wf.disconnect(d, p)
            for n in nodes:
                self.wf.remove(n)
        if nodes and self.selected in nodes:
            self.selected = None
        self.edit("Delete", fn, inspector=bool(nodes))

    def _moved(self, positions: dict) -> None:
        def fn():
            for nid, (x, y) in positions.items():
                if nid in self.wf.nodes:
                    self.wf.nodes[nid].pos = (x, y)
        before = self.wf.to_dict()
        fn()
        after = self.wf.to_dict()
        if after != before:
            self.undo.push(Snapshot(self, before, after, "Move"))
            self.dirty = True
            self._update_head()
            self.autosave.start()

    def duplicate(self, nid: str | None = None) -> None:
        nid = nid or self.selected
        if nid not in self.wf.nodes:
            return
        src = self.wf.nodes[nid]
        copy = W.Node.from_dict(json.loads(json.dumps(src.to_dict())))
        copy.id = ""
        copy.pos = (src.pos[0] + 30, src.pos[1] + 130)
        holder = {}

        def fn():
            n = self.wf.add(copy)
            holder["id"] = n.id
            e = self.wf.edge_into(nid)
            if e is not None:
                self.wf.connect(e.src, n.id, e.port)
        if self.edit("Duplicate", fn):
            self.select(holder["id"])

    def save_step(self, nid: str) -> None:
        node = self.wf.nodes.get(nid)
        if node is None:
            return
        out = W.save_node(pos=(node.pos[0] + NODE_W + 70, node.pos[1] + 110))
        holder = {}

        def fn():
            n = self.wf.add(out)
            holder["id"] = n.id
            self.wf.connect(nid, n.id)
        if self.edit("Save this step", fn):
            self.select(holder["id"])

    def layout_graph(self) -> None:
        self.edit("Lay out", lambda: W.auto_layout(self.wf))
        QTimer.singleShot(0, self.view_fit)

    def view_fit(self) -> None:
        self.view.fit()

    # ------------------------------------------------------------------ each file's own settings
    def own_file(self, nid: str | None) -> str | None:
        """The batch file whose own settings the step `nid` shows and takes: the selected file, when the step works
        on the files of a run; None otherwise (a step fed by fixed inputs has the same settings for every file)."""
        f = self.current_file()
        if not nid or not f or f not in self.doc.rows or not self.fits(f) or nid not in self.wf.batch_steps():
            return None
        return f

    def step_values(self, nid: str, file: str | None = None) -> dict:
        """A step's checked values as `file` runs it: the step's with that file's own on top (raises ParamError)."""
        node = self.wf.nodes[nid]
        tool = self.reg.get(node.tool)
        own = self.wf.own(file, nid) if file else {}
        return tool.values({**node.values, **own})

    def own_keys(self, nid: str, file: str | None) -> set:
        """The settings `file` has of its own for the step (its view settings once set, and the ones made its own)."""
        return set(self.wf.own(file, nid)) if file else set()

    def set_node_values(self, nid: str, values: dict, partial: bool = False, file=...) -> None:
        """A step's settings changed (`values`, the form's). With a batch file selected (or `file`, when given), the
        settings that belong to each file (the tool's per-input ones: Aim, Up / Front, plane, painted area) and the
        ones that file made its own go to that file alone; the others to the step, for every file."""
        node = self.wf.nodes.get(nid)
        tool = self.reg.tools.get(node.tool) if node is not None else None
        if tool is None:
            return
        f = self.own_file(nid) if file is ... else (file if file and nid in self.wf.batch_steps() else None)
        try:
            current = dict(self.step_values(nid, f))
        except ParamError:
            current = dict(tool.defaults())
        base = dict(current) if (partial or f) else {}
        base.update(values)
        try:
            new = W.jsonable(tool, tool.values(base))
        except ParamError as e:
            self.ctx.toast(str(e), "warning")
            return
        own_new, shared_new = {}, new
        if f:
            mine = set(tool.input_keys) | self.own_keys(nid, f)
            was = W.jsonable(tool, current)
            changed = {k: v for k, v in new.items() if v != was.get(k)}
            own_new = {k: v for k, v in changed.items() if k in mine}
            shared_new = {**node.values, **{k: v for k, v in changed.items() if k not in mine}}
            if not changed:
                return

        def fn():
            node.values = shared_new
            if own_new:
                self.wf.set_own(f, nid, own_new)
            node.tool_version = tool.version
        self.edit(f"Change {W.label_of(node, self.reg)}" + (f" for {Path(f).name}" if own_new else ""), fn,
                  merge=f"values:{nid}:{f or ''}", structural=False, inspector=partial and self.selected == nid)

    def make_own(self, nid: str, keys, file: str | None = None) -> None:
        """These settings of the step become the selected file's own (at their current value)."""
        f = file or self.own_file(nid)
        node = self.wf.nodes.get(nid)
        tool = self.reg.tools.get(node.tool) if node is not None else None
        if f is None or tool is None:
            return
        try:
            vals = W.jsonable(tool, self.step_values(nid, f))
        except ParamError:
            return
        own = {k: vals[k] for k in keys if k in vals}
        self.edit(f"{Path(f).name}: its own {', '.join(own)}", lambda: self.wf.set_own(f, nid, own),
                  structural=False, inspector=self.selected == nid)

    def drop_own(self, nid: str, keys, file: str | None = None) -> None:
        """The selected file's own settings go back to the step's."""
        f = file or self.own_file(nid)
        if f is None:
            return
        self.edit(f"{Path(f).name}: back to the step's settings", lambda: self.wf.drop_own(f, nid, list(keys)),
                  structural=False, inspector=self.selected == nid)

    def own_for_every_file(self, nid: str, keys, file: str | None = None) -> None:
        """The selected file's value of these settings becomes the step's, for every file (their own ones go)."""
        f = file or self.own_file(nid)
        node = self.wf.nodes.get(nid)
        tool = self.reg.tools.get(node.tool) if node is not None else None
        if f is None or tool is None:
            return
        try:
            vals = W.jsonable(tool, self.step_values(nid, f))
        except ParamError:
            return
        keys = [k for k in keys if k in vals]

        def fn():
            node.values = {**node.values, **{k: vals[k] for k in keys}}
            self.wf.drop_own(None, nid, keys)
        self.edit(f"Every file: {', '.join(keys)} of {Path(f).name}", fn, structural=False,
                  inspector=self.selected == nid)

    def set_node_attrs(self, nid: str, merge: str, **attrs) -> None:
        node = self.wf.nodes.get(nid)
        if node is None:
            return

        def fn():
            for k, v in attrs.items():
                setattr(node, k, v)
        structural = bool({"kind", "mode", "format", "path"} & set(attrs))
        inspector = bool({"kind", "mode", "folder", "where"} & set(attrs))
        self.edit(f"Change {W.label_of(node, self.reg)}", fn, merge=f"{merge}:{nid}", structural=structural,
                  inspector=inspector)

    # ------------------------------------------------------------------ on, off and bypass
    def set_states(self, nids, state: str) -> None:
        """Turn steps on or off, or bypass them (tool steps only), as one undoable edit. The run, Check and the file
        names follow (core/workflow.py: activity, Workflow.active)."""
        nodes = [self.wf.nodes[n] for n in nids if n in self.wf.nodes]
        nodes = [n for n in nodes if n.state != state and (state != W.BYPASS or n.type == W.TOOL)]
        if not nodes:
            return

        def fn():
            for n in nodes:
                n.state = state
        what = W.label_of(nodes[0], self.reg) if len(nodes) == 1 else f"{len(nodes)} steps"
        verb = {W.ON: "Turn on", W.OFF: "Turn off", W.BYPASS: "Bypass"}[state]
        self.edit(f"{verb} {what}", fn, inspector=self.selected in {n.id for n in nodes})

    def toggle_nodes(self, nid=None) -> None:
        """A card's tick box (that step) or M (the selected steps): when any of them is on, they all turn off,
        otherwise they all turn on (a bypassed step too)."""
        nids = [nid] if isinstance(nid, str) and nid else self.view.selected_ids()
        nids = [n for n in nids if n in self.wf.nodes]
        if nids:
            self.set_states(nids, W.OFF if any(self.wf.nodes[n].state == W.ON for n in nids) else W.ON)

    def toggle_bypass(self, nid=None) -> None:
        """B or the menu: bypass the selected tool steps, or stop bypassing them when they all are."""
        nids = [nid] if isinstance(nid, str) and nid else self.view.selected_ids()
        tools = [n for n in nids if n in self.wf.nodes and self.wf.nodes[n].type == W.TOOL]
        if not tools:
            if nids:
                self.ctx.toast("Only a tool step can be bypassed: turn an input or a Save off instead.", "warning")
            return
        if all(self.wf.nodes[n].state == W.BYPASS for n in tools):
            self.set_states(tools, W.ON)
            return
        if len(tools) == 1 and (problem := W.bypass_problem(self.wf, tools[0], self.reg)):
            self.ctx.toast(problem, "warning")
            return
        self.set_states(tools, W.BYPASS)

    def only_saves_after(self, nid: str) -> None:
        """Run one branch: the Saves this step leads to on, every other Save off, and the step and the steps before
        it that were off turned on."""
        reach = {s.id for s in self.wf.saves() if self.wf.reaches(nid, s.id)}
        if not reach:
            self.ctx.toast("No Save comes after this step: right-click › Save this step's file adds one.", "warning")
            return
        upstream = self.wf.ancestors([nid]) | {nid}

        def fn():
            for n in self.wf.nodes.values():
                if n.type == W.SAVE:
                    n.state = W.ON if n.id in reach else W.OFF
                elif n.id in upstream and n.state == W.OFF:
                    n.state = W.ON
        self.edit("Only the Saves after this step", fn, inspector=True)

    def all_on(self) -> None:
        def fn():
            for n in self.wf.nodes.values():
                n.state = W.ON
        self.edit("Turn everything on", fn, inspector=True)

    def off_cause(self, nid: str) -> str | None:
        """The step whose being off keeps this one from running (None: it runs when it is on itself)."""
        off, _through = W.activity(self.wf, keep=nid)
        return off.get(nid)

    def set_workflow_attrs(self, name: str | None = None, description: str | None = None, merge: str = "") -> None:
        def fn():
            if name is not None:
                self.wf.name = name
            if description is not None:
                self.wf.description = description
        self.edit("Rename workflow" if name is not None else "Describe workflow", fn, merge=merge or "name",
                  structural=False)
        self._update_head()

    def toggle_exposed(self, nid: str, key: str) -> None:
        def fn():
            if (nid, key) in self.wf.exposed:
                self.wf.exposed.remove((nid, key))
            else:
                self.wf.exposed.append((nid, key))
        self.edit("Workflow parameters", fn, structural=False)
        if isinstance(self.inspector_widget, NodeInspector):
            self.inspector_widget.mark_exposed()
        else:
            self._show_inspector()

    def example_save_name(self, nid: str) -> str:
        f = self.current_file()
        return W.planned_names(W.for_file(self.wf, f), self.reg, Path(f).name if f else "input").get(nid, "")

    # ================================================================== canvas
    def _out_kind(self, nid: str | None) -> str | None:
        node = self.wf.nodes.get(nid) if nid else None
        return W.output_kind(node, self.reg) if node is not None else None

    def _sig(self, nid: str, file: str | None = None) -> str:
        """What a node's result depends on for a file (the selected one by default): itself and everything upstream
        with that file's own settings (positions and names aside)."""
        f = self.current_file() if file is None else file
        wf = W.for_file(self.wf, f) if f else self.wf
        ids = sorted(wf.ancestors([nid]) | {nid})
        parts = []
        for i in ids:
            d = wf.nodes[i].to_dict()
            d.pop("pos", None)
            d.pop("label", None)
            parts.append(d)
        edges = sorted((e.src, e.dst, e.port) for e in self.wf.edges if e.dst in ids)
        return hashlib.md5(json.dumps([parts, edges], sort_keys=True, default=str).encode()).hexdigest()

    def _state(self, nid: str, file: str | None = None) -> dict | None:
        f = self.current_file() if file is None else file
        st = self.states.get(f or "", {}).get(nid)
        if st is None or st.get("sig") != self._sig(nid, f or ""):
            return None
        return st

    def _card(self, node: W.Node) -> Card:
        """The card with its on/off state: dimmed when it does not run, its chip saying why (a run's own chip wins)."""
        card = self._card_base(node)
        off, _through = W.activity(self.wf)
        card.own = node.state
        cause = off.get(node.id)
        if node.state == W.OFF:
            card.state, chip = "off", "off"
            card.note = ("Turned off: it does not run, and neither do the steps after it. "
                         "Click its tick box (or press M) to turn it on.")
        elif node.state == W.BYPASS and cause is None:
            card.state, chip = "bypass", "bypass"
            problem = W.bypass_problem(self.wf, node.id, self.reg)
            card.note = ("Bypassed: it does not run, and the steps after it get its input (B stops bypassing)."
                         + (f"\n{problem}" if problem else ""))
        elif cause is not None:
            card.state, chip = "upstream", "skipped"
            card.note = (f"Skipped: {W.label_of(self.wf.nodes[cause], self.reg)} is off"
                         + (", and nothing comes into it to pass on." if cause == node.id else
                            ", and it comes before this step."))
        else:
            return card
        if self._state(node.id) is None:
            card.chip, card.chip_tone = chip, ("warning" if card.state == "bypass" else "")
        return card

    def _card_base(self, node: W.Node) -> Card:
        reg = self.reg
        level = ""
        for i in self.issues:
            if i.node == node.id:
                level = "error" if i.level == "error" or level == "error" else "warning"
        st = self._state(node.id)
        chip, tone, progress = "", "", -1.0
        if st is not None:
            s = st["state"]
            if s == "queued":
                chip, tone = "queued", ""
            elif s in ("started", "progress"):
                frac = st.get("frac", 0.0)
                chip, tone, progress = f"{frac * 100:.0f}%", "live", frac
            elif s == "cached":
                chip, tone = "cached", "accent"
            elif s == "done":
                chip, tone = (f"{st['seconds']:.1f} s" if st.get("seconds") else "done"), "success"
                if st.get("draft"):
                    chip, tone = "preview", "accent"
            elif s == "error":
                chip, tone = "error", "danger"
        if node.type == W.TOOL:
            tool = reg.tools.get(node.tool)
            if tool is None:
                return Card(node.id, W.label_of(node, reg), "not installed", "warn", "text-3",
                            [(W.MAIN, "Input", None, False)], None, True, chip, tone, level or "error", True)
            try:
                vals = self.step_values(node.id, self.own_file(node.id))
                offered = self.ctx.presets.presets(tool)
                found = preset_lib.match(tool, vals, offered)
                preset = found.name if found else None
            except ParamError:
                preset, offered = None, []
            n_exp = sum(1 for nid, _k in self.wf.exposed if nid == node.id)
            sub = tool.io_badge + (f" · {preset}" if preset else (" · custom" if offered else ""))
            sub += f" · ★{n_exp}" if n_exp else ""
            needs = self.ctx.needs_short(tool)
            if needs:                          # amber at once, before any Check; Check reports it as an error
                level = level or "warning"
                if not chip:
                    chip, tone = needs, "warning"
            ports = [(p.key, p.label, p.kind, p.side) for p in W.ports(node, reg)]
            return Card(node.id, W.label_of(node, reg), sub, tool.icon, "highlight", ports, tool.output.kind, True,
                        chip, tone, level, False, progress)
        if node.type == W.INPUT:
            sub = (f"{KINDS.get(node.kind, ('', node.kind))[1]} · each file" if node.mode == "batch"
                   else f"fixed · {Path(node.path).name or 'choose a file'}")
            return Card(node.id, W.label_of(node, reg), sub, KIND_ICONS.get(node.kind, "file"), "highlight", [],
                        node.kind, True, chip, tone, level)
        e = self.wf.edge_into(node.id)
        kind = self._out_kind(e.src) if e is not None else None
        name = self.example_save_name(node.id)
        where = "beside the input" if node.where == "next" else Path(node.folder).name or "a folder"
        sub = f"→ {name or node.name} · {where}"
        return Card(node.id, W.label_of(node, reg), sub, "save", "accent", [(W.MAIN, "File", kind, False)], None,
                    False, chip, tone, level)

    def _rebuild(self) -> None:
        cards = [self._card(n) for n in self.wf.nodes.values()]
        positions = {n.id: n.pos for n in self.wf.nodes.values()}
        edges = [(e.src, e.dst, e.port) for e in self.wf.edges]
        self.view.rebuild(cards, positions, edges, self.selected)
        self._update_head()

    def _refresh_cards(self) -> None:
        for n in self.wf.nodes.values():
            self.view.update_card(self._card(n))
        self._update_head()

    def select(self, nid: str | None) -> None:
        self.view.select(nid)                  # emits selected -> _on_selected

    def _on_selected(self, nid) -> None:
        if nid == self.selected and self.inspector_widget is not None:
            return
        self.selected = nid
        self.library.set_kind(self._out_kind(nid))
        self._show_inspector()
        self._show_preview()

    def refresh_availability(self) -> None:
        """A required program was found or lost: the step list, the cards and the open step say so."""
        self.library.refresh()
        self._refresh_cards()
        self._show_inspector()

    def _show_inspector(self) -> None:
        node = self.wf.nodes.get(self.selected) if self.selected else None
        body = QWidget()
        body.setObjectName("transparent")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(20, 18, 20, 12)
        self.inspector_widget = NodeInspector(self, node) if node is not None else WorkflowPanel(self)
        lay.addWidget(self.inspector_widget)
        old = self.scroll.takeWidget()
        if old is not None:
            old.deleteLater()
        self.scroll.setWidget(body)
        self._feed_info()

    def _feed_info(self) -> None:
        """Give the step's form what it knows of its input (AUTO suggestions, choices from the file)."""
        if not isinstance(self.inspector_widget, NodeInspector) or self.selected not in self.wf.nodes:
            return
        e = self.wf.edge_into(self.selected)
        if e is None:
            return
        st = self._state(e.src)
        src = self.wf.nodes[e.src]
        path = (st or {}).get("output") or (self.current_file() if src.type == W.INPUT and src.mode == "batch"
                                            else src.path if src.type == W.INPUT else None)
        if not path or not Path(path).exists():
            return
        if path in self.infos:
            self.inspector_widget.set_info(self.infos[path])
        elif path not in self._inspecting:      # read it off the UI thread (a big mesh takes seconds)
            self._inspecting.add(path)
            kind = W.output_kind(src, self.reg)

            def work(p=path, k=kind):
                try:
                    info = W.inspect_file(Path(p), k)
                except Exception:              # an unreadable file: the form just gets no suggestions
                    info = None
                self.info_ready.emit(p, info)
            threading.Thread(target=work, name="atlas-wf-inspect", daemon=True).start()

    def _info_ready(self, path: str, info) -> None:
        self._inspecting.discard(path)
        self.infos[path] = info
        if info is not None:
            self._feed_info()

    def _quick_add(self, pos: QPointF, from_node) -> None:
        kind = self._out_kind(from_node) if from_node else None
        self._quick_ctx = (pos, from_node)
        host = self.view.mapTo(self, self.view.mapFromScene(pos))
        self.quick.open_at(host, kind)

    def _quick_chosen(self, entry: str) -> None:
        pos, src = self._quick_ctx
        self.add_entry(entry, pos, src)

    def _view_action(self, name: str) -> None:
        if name == "layout":
            self.layout_graph()
        elif name == "duplicate":
            self.duplicate()
        elif name == "preview" and self.selected:
            self.preview_node(self.selected)
        elif name == "mute":
            self.toggle_nodes()
        elif name == "bypass":
            self.toggle_bypass()

    def _context_menu(self, nid, gpos, spos) -> None:
        th = self.theme["text-2"]
        m = QMenu(self)
        if nid is not None:
            node = self.wf.nodes[nid]
            m.addAction(icon("eye", th, 16), "Preview up to here\tP", lambda: self.preview_node(nid))
            if node.type == W.TOOL and node.tool in self.reg.tools:
                t = self.reg.get(node.tool)
                m.addAction(icon("external", th, 16), "Aim in tool…" if (t.viewer or t.panel) else "Open in tool…",
                            lambda: self.aim(nid))
            if node.type != W.SAVE:
                m.addAction(icon("save", th, 16), "Save this step's file", lambda: self.save_step(nid))
            m.addSeparator()
            self._state_actions(m, node, th)
            m.addSeparator()
            m.addAction(icon("copy", th, 16), "Duplicate\tCtrl+D", lambda: self.duplicate(nid))
            m.addAction(icon("trash", th, 16), "Delete\tDel", lambda: self.delete([nid]))
        else:
            m.addAction(icon("plus", th, 16), "Add a step…\tTab", lambda: self._quick_add(spos, None))
            m.addAction(icon("pipeline", th, 16), "Lay out\tL", self.layout_graph)
            m.addAction(icon("expand", th, 16), "Fit\tF", self.view_fit)
            if any(n.state != W.ON for n in self.wf.nodes.values()):
                m.addAction(icon("check", th, 16), "Turn everything on", self.all_on)
            m.addSeparator()
            other = "stacked" if self.layout_mode == "side" else "side"
            m.addAction(icon("sidebar", th, 16), "Stacked layout" if other == "stacked" else "Side-by-side layout",
                        lambda: self.set_layout(other))
            m.addAction(icon("right" if self.tabs_folded else "left", th, 16),
                        "Show the tabs" if self.tabs_folded else "Fold the tabs away",
                        lambda: self.set_tabs_folded(not self.tabs_folded))
            m.addSeparator()
            self.backdrop.add_menu(m)              # Canvas background ›: tones, Custom colour…, grid (backdrop.py)
        m.exec(gpos)

    def _state_actions(self, m: QMenu, node: W.Node, th) -> None:
        """Turn off / on, Bypass, Only the Saves after this step, Turn everything on: for the step, or the selection."""
        nid = node.id
        sel = [n for n in self.view.selected_ids() if n in self.wf.nodes]
        many = len(sel) > 1 and nid in sel
        ids = sel if many else [nid]
        m.setToolTipsVisible(True)
        those = " the selected steps" if many else ""
        if any(self.wf.nodes[n].state == W.ON for n in ids):
            m.addAction(icon("close", th, 16), f"Turn off{those}\tM", lambda: self.set_states(ids, W.OFF))
        else:
            m.addAction(icon("check", th, 16), f"Turn on{those}\tM", lambda: self.set_states(ids, W.ON))
        tools = [n for n in ids if self.wf.nodes[n].type == W.TOOL]
        if tools:
            if all(self.wf.nodes[n].state == W.BYPASS for n in tools):
                m.addAction(icon("arrow", th, 16), "Stop bypassing\tB", lambda: self.set_states(tools, W.ON))
            else:
                problem = None if many else W.bypass_problem(self.wf, nid, self.reg)
                a = m.addAction(icon("arrow", th, 16), f"Bypass{those}\tB", lambda: self.set_states(tools, W.BYPASS))
                a.setEnabled(problem is None)
                a.setToolTip(problem or "It does not run; the steps after it get its input.")
        if node.type != W.SAVE and not many:
            m.addAction(icon("filter", th, 16), "Only the Saves after this step", lambda: self.only_saves_after(nid))
        if any(n.state != W.ON for n in self.wf.nodes.values()):
            m.addAction(icon("check", th, 16), "Turn everything on", self.all_on)

    # ================================================================== input files
    def batch_kind(self) -> str | None:
        b = self.wf.batch_inputs()
        return b[0].kind if b else None

    def add_paths(self, paths: list) -> int:
        flows = [p for p in paths if str(p).lower().endswith(W.EXT)]
        if flows:
            self.open_path(flows[0])
            return 0
        if self.doc.raw is not None:
            self.ctx.toast("This workflow was made by a newer Atlas Toolkit: it is kept as it is, not changed.",
                           "warning")
            return 0
        if self.busy_here():
            self.ctx.toast("Wait for the run to finish (or cancel it) before adding files.", "warning")
            return 0
        kind = self.batch_kind()
        files = []
        for p in map(Path, paths):
            cands = sorted(f for f in p.iterdir() if f.is_file()) if p.is_dir() else [p]
            files += [f for f in cands if f.suffix.lower() in {e for exts, _b in KINDS.values() for e in exts}]
        if kind is None and files and not self.wf.nodes:   # an empty workflow: start it with an input of their kind
            k = next((k for k, (exts, _b) in KINDS.items() if files[0].suffix.lower() in exts), None)
            if k:
                self.add_entry(f"input:{k}")
                kind = k
        if kind is None:
            self.ctx.toast("Add an input step (from the list) to take the files of a run first.", "warning")
            return 0
        exts = KINDS[kind][0]
        n = 0
        for f in files:
            if f.suffix.lower() not in exts:
                continue
            key = str(f.resolve())
            if key in self.files:
                continue
            self.files[key] = self.queue.add_row(key, f.name)
            self._row(key, "Ready", "accent")
            self.ctx.settings.add_recent(key)
            n += 1
        if not n and paths:
            self.ctx.toast(f"This workflow takes {' '.join(exts)} files.", "warning")
        if n and not self.queue.selectedItems():
            self.queue.setCurrentItem(self.queue.topLevelItem(0))
        self._update_controls()
        if n:
            self.ctx.session_changed.emit()
        return n

    def pick_files(self) -> None:
        kind = self.batch_kind() or "mesh"
        exts = " ".join(f"*{x}" for x in KINDS[kind][0])
        files, _ = QFileDialog.getOpenFileNames(self, "Files to run the workflow on",
                                                self.ctx.settings.get("workflow_last_dir", ""),
                                                f"{KINDS[kind][1]} files ({exts});;All files (*.*)")
        if files:
            self.ctx.settings.set("workflow_last_dir", str(Path(files[0]).parent))
            self.add_paths(files)

    def pick_catalogue(self) -> None:
        """Files from the Library (ui/library/): the user's own, or catalogue models for a 3D workflow."""
        from ..library import pick_assets
        kind = self.batch_kind()
        paths = pick_assets(self, KINDS[kind][0] if kind in KINDS else None, multiple=True, ctx=self.ctx,
                            title="Library · workflow inputs")
        if paths:
            self.add_paths(paths)

    def pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Run on every file in a folder",
                                                  self.ctx.settings.get("workflow_last_dir", ""))
        if folder:
            self.add_paths([folder])

    def remove_selected(self) -> None:
        if self.busy_here():
            return
        for key in self.queue.selected_keys():
            it = self.files.pop(key, None)
            self.doc.rows.pop(key, None)
            self.doc.cells.pop(key, None)
            self.doc.unticked.discard(key)
            self._wrong.discard(key)
            self._missing.discard(key)
            if self.wf.per_file and self.wf.own_file_key(key) is not None:
                self.wf.forget_file(key)            # its own settings go with it (added again: the steps')
                self.autosave.start()
            if it is not None:
                self.queue.takeTopLevelItem(self.queue.indexOfTopLevelItem(it))
        self._update_controls()
        self._file_selected()
        self.ctx.session_changed.emit()

    # ================================================================== projects (core/project.py)
    def doc_state(self, doc=None):
        """What a project keeps of a workflow: as it is now, the library file it came from, and the files of its
        batch in order (one this app could not read: as it was read)."""
        from ...core.project import WorkflowState
        doc = doc or self.shown
        return WorkflowState(dict(doc.raw) if doc.raw is not None else doc.wf.to_dict(), str(doc.path or ""),
                             list(doc.rows))

    def session_state(self):
        """The shown workflow's state (see session_states for all of them)."""
        return self.doc_state(self.shown)

    def project_docs(self) -> list:
        """The workflows a project holds, in tab order: those with steps or files (an empty one is not kept)."""
        return [d for d in self.docs if not d.empty()]

    def session_states(self) -> list:
        return [self.doc_state(d) for d in self.project_docs()]

    def active_index(self) -> int:
        """The shown workflow's place among project_docs() (the nearest one before it when it is empty)."""
        kept = self.project_docs()
        i = self.doc_index()
        before = [d for d in self.docs[:i + 1] if d in kept]
        return kept.index(before[-1]) if before else 0

    def _load_doc(self, doc, ws, missing=()) -> list[str]:
        """Fill `doc` from a project's WorkflowState. What could not be shown, in words."""
        problems = []
        doc.raw = None
        try:
            wf = W.Workflow.from_dict(ws.workflow) if ws.workflow else W.Workflow()
        except (W.WorkflowError, ValueError, TypeError, KeyError) as e:
            name = ws.workflow.get("name") if isinstance(ws.workflow, dict) else ""
            problems.append(f"the workflow “{name or 'untitled'}” could not be read ({e}): it is kept in the "
                            "project as it is")
            doc.raw = dict(ws.workflow) if isinstance(ws.workflow, dict) else {}
            wf = W.Workflow(name=str(name or "Workflow"))
        path = Path(ws.source) if ws.source else None
        dirty = bool(wf.nodes)
        if path is not None and doc.raw is None:
            try:
                dirty = _content(W.load(path)) != _content(wf)
            except (W.WorkflowError, OSError):
                path = None                  # its file is gone: the project's copy is the workflow
        doc.wf, doc.path, doc.dirty = wf, path, dirty
        doc.reset_runs()
        doc.undo.clear()
        doc.rows, doc.cells, doc.missing, doc.wrong, doc.saved, doc.reports = {}, {}, set(), set(), {}, {}
        doc.unticked = set()
        missing = set(missing)
        for key in ws.batch:
            if not key or key in doc.rows:
                continue
            if key in missing or not Path(key).is_file():
                doc.missing.add(key)
                doc.rows[key] = ("Missing", "danger", f"{key}\nThis file was not found: runs skip it. "
                                 "Locate it on the Project page, or remove it from the list.")
            else:
                doc.rows[key] = ("Ready", "accent", "")
        return problems

    def restore_sessions(self, states: list, active: int = 0, missing=()) -> list[str]:
        """Show a project's workflows (no question about unsaved changes: the project decided), `active` in front;
        files in `missing` as Missing rows. What could not be shown, in words."""
        problems, docs = [], []
        for ws in states:
            doc = self._new_doc()
            problems += self._load_doc(doc, ws, missing)
            docs.append(doc)
        self._replace_docs(docs, active)
        self.ctx.session_changed.emit()
        self._save_draft()
        return problems

    def restore_session(self, ws, missing=()) -> list[str]:
        """Put a project's workflow in the shown one's place, with its batch (Missing rows for `missing`)."""
        problems = self._load_doc(self.shown, ws, missing)
        self.doc = self.shown
        self._fill_queue()
        self._show_current()
        self._sync_tabs()
        self.ctx.session_changed.emit()
        self._save_draft()
        return problems

    def relocate(self, mapping: dict) -> int:
        """Files that moved (old path -> new), in every workflow: its steps, its own settings and its files. How
        many places changed; a workflow that changed is marked unsaved."""
        from ...core import project as PJ
        mapping = mapping if isinstance(mapping, PJ.PathMap) else PJ.PathMap(mapping)
        n = 0
        for doc in list(self.docs):
            if doc.empty() or doc.batch is not None:
                continue
            pr = PJ.Project(workflows=[self.doc_state(doc)])
            k = PJ.remap(pr, mapping, self.reg)
            if not k:
                continue
            n += k
            path, saved, reports, unticked = doc.path, doc.saved, doc.reports, doc.unticked
            self._load_doc(doc, pr.workflows[0])
            doc.unticked = {mapping.get(f, f) for f in unticked}
            if doc.raw is None:
                doc.path, doc.dirty = path, True
            doc.saved = {mapping.get(f, f): v for f, v in saved.items()}
            doc.reports = {mapping.get(f, f): v for f, v in reports.items()}
            if doc is self.shown:
                self.doc = doc
                self._fill_queue()
                self._show_current()
        if n:
            self._sync_tabs()
            self._save_draft()
        return n

    def clear_session(self) -> None:
        """A new project: one empty workflow and no files."""
        self._replace_docs([], 0)
        self._save_draft()

    def current_file(self) -> str:
        if self._showing():
            it = self.queue.currentItem()
            if it is not None:
                return it.data(0, Qt.UserRole)
        return next(iter(self.doc.rows), "")

    def _file_selected(self) -> None:
        if isinstance(self.inspector_widget, NodeInspector) and self.inspector_widget.file != self.own_file(
                self.selected):
            self._show_inspector()               # the step's settings as this file has them
        self._refresh_cards()
        self._show_preview()
        self._feed_info()
        f = self.current_file()
        if f in self.reports and not self.selected:
            self.report.setPlainText(self.reports[f])

    def _reveal_saved(self, key: str) -> None:
        if self.saved.get(key):
            reveal(Path(self.saved[key][0]))

    # ================================================================== check and run
    def check(self) -> bool:
        if self.doc.raw is not None:
            return False
        self.issues = W.check(self.wf, self.reg)
        errs = W.errors(self.issues)
        self.checked = not errs
        self._fill_problems()
        if errs:
            self.show_tab(self.problems)
        elif self.issues and not self.tabs_folded:
            self.tabs.setCurrentWidget(self.problems)
        self._refresh_cards()
        self._update_controls()
        return self.checked

    def _fill_problems(self) -> None:
        """The Problems tab: the last Check of the shown workflow (empty before one)."""
        self.problems.clear()
        th = self.theme
        if not self.issues and not self.checked:
            return
        for i in self.issues:
            node = self.wf.nodes.get(i.node)
            where = f"{W.label_of(node, self.reg)}: " if node is not None else ""
            it = QListWidgetItem(icon("warn" if i.level == "error" else "info",
                                      th["danger"] if i.level == "error" else th["warning"], 16), f"{where}{i.message}")
            it.setData(Qt.UserRole, i.node or None)
            self.problems.addItem(it)
        if not self.issues:
            it = QListWidgetItem(icon("check", th["success"], 16), "No problems found.")
            self.problems.addItem(it)

    def _cache(self) -> W.WorkflowCache:
        return W.WorkflowCache(cache_dir() / "workflows", float(self.ctx.settings.get("workflow_cache_gb", 5.0)))

    def _job(self, file: str | None, action: str = "run", target: str | None = None, stamp: str = "", wf=None):
        cache = self._cache()
        return W.workflow_job(wf or self.wf, file or None, action, target, cache.root, cache.limit / 1024 ** 3,
                              str(cache_dir()), stamp)

    def fits(self, key: str) -> bool:
        """Can the workflow's input take this file? The list outlives a workflow, so it may hold other kinds."""
        kind = self.batch_kind()
        return kind is None or Path(key).suffix.lower() in KINDS[kind][0]

    def run_files(self, ticked: bool = True) -> list[str]:
        """The files a run goes through: those the input takes and that are ticked (others stay listed, marked, and
        are skipped). `ticked=False`: every file it could run on."""
        if not self.wf.batch_inputs():
            return [""]
        return [f for f in self.doc.rows if self.fits(f) and f not in self._missing
                and not (ticked and f in self.doc.unticked)]

    def _ticks_changed(self) -> None:
        """Files ticked or unticked in the list: the shown workflow's (they last for the session)."""
        self.shown.unticked = self.queue.unticked_keys()
        self._update_controls()

    def _queue_menu(self, pos) -> None:
        it = self.queue.itemAt(pos)
        if it is None:
            return
        m = QMenu(self)
        self.queue.tick_actions(m)
        m.addSeparator()
        m.addAction("Remove from list", self.remove_selected).setEnabled(not self.busy_here())
        m.exec(self.queue.viewport().mapToGlobal(pos))

    def _wrong_kind(self, file: str) -> bool:
        """Say so when the selected file is not one this workflow takes (preview and aim use it)."""
        if not file or self.fits(file):
            return False
        kind = self.batch_kind()
        self.ctx.toast(f"{Path(file).name} is not a {KINDS[kind][1]} file: this workflow takes "
                       f"{' '.join(KINDS[kind][0])}.", "warning")
        return True

    def _mark_fits(self) -> None:
        """Mark the listed files this workflow cannot take, and clear the mark when it can again."""
        kind = self.batch_kind()
        for key in list(self.doc.rows):
            if key in self._missing:
                continue
            wrong = not self.fits(key)
            if wrong and key not in self._wrong:
                self._wrong.add(key)
                self._row(key, "Not used", "dim", f"This workflow takes {' '.join(KINDS[kind][0])} "
                          "files, so its runs skip this one.")
            elif not wrong and key in self._wrong:
                self._wrong.discard(key)
                self._row(key, "Ready", "accent")

    def run_variation(self) -> None:
        """Run again with a new random seed in every step that has one, every other setting as it is. The steps
        keep their own seeds (nothing changes on the canvas); the files get the run's date and time, so a
        variation never overwrites a design, and the log lists the seeds to repeat it."""
        if not self.checked or not W.seeds(self.wf, self.reg):
            return
        wf, drawn = W.reseeded(self.wf, self.reg)
        seeds = ", ".join(f"{W.label_of(wf.nodes[nid], self.reg)} {k} {v}" for nid, vals in drawn.items()
                          for k, v in vals.items())
        self._log("info", f"New variation: {seeds}", "")
        self.run_all(variant=(wf, drawn))

    def run_all(self, variant: tuple | None = None) -> None:
        """Run every file. `variant` (a reseeded workflow, its seeds) is run_variation's: always stamped. One
        workflow runs at a time."""
        running = self.running_doc()
        if running is not None:
            if running is not self.doc:
                self.ctx.toast(f"“{running.name}” is running: one workflow runs at a time.", "warning")
            return
        if self.doc.raw is not None:
            return
        if not self.checked:
            if not self.check():
                self.ctx.toast("Fix the problems Check found first (see Problems).", "warning")
                return
            self.ctx.toast("Checked: the workflow is ready to run.", "success")
            return
        files = self.run_files()
        if not files:
            self.ctx.toast("Tick the files to run (Inputs tab)." if self.run_files(ticked=False) else
                           "None of the listed files suits this workflow's input (Inputs tab)." if self.files
                           else "Add the files to run the workflow on (Inputs tab).", "warning")
            self.show_tab(self.inputs_tab)
            return
        exists, stamps = [], {}
        policy, mark = self.ctx.pref("on_existing"), prefs.stamp()   # Setup › Outputs: one stamp per run
        for f in files:
            names = W.planned_names(W.for_file(self.wf, f), self.reg, Path(f).name if f else "input")
            for nid, name in names.items():
                node = self.wf.nodes[nid]
                folder = Path(node.folder) if node.where == "folder" else (Path(f).parent if f else None)
                if folder is not None and (folder / name).exists():
                    exists.append(folder / name)
                    if policy == "suffix":            # keep both: every Save of this file gets the stamp
                        stamps[f] = mark
        if variant is not None:                       # a new design: every file gets the stamp, nothing to ask
            exists, stamps = [], {f: mark for f in files}
        if exists and policy == "ask":
            names = "\n".join(p.name for p in exists[:8]) + ("\n…" if len(exists) > 8 else "")
            if QMessageBox.question(self, self.wf.name, f"{len(exists)} output file(s) already exist:\n\n{names}"
                                                        "\n\nOverwrite them?") != QMessageBox.Yes:
                return
        self.batch = {"total": len(files), "done": 0, "saved": 0, "failed": 0, "t0": time.monotonic(),
                      "outputs": [], "seeds": variant[1] if variant else None}
        needed = self.wf.active().needed()              # steps that are off, or after one, are not queued
        for f in files:
            for nid in needed:
                if self.wf.nodes[nid].type != W.INPUT:
                    self._set_state(f, nid, "queued")
            if f in self.doc.rows:
                self._row(f, "Queued", "dim")
            self._submit(f, "run", stamp=stamps.get(f, ""), wf=variant[0] if variant else None)
        self._refresh_cards()
        self._update_controls()
        self._sync_tabs()

    def _submit(self, file: str, action: str, target: str | None = None, stamp: str = "", wf=None) -> int:
        job = self._job(file, action, target, stamp, wf)
        holder = {}
        jid = self.ctx.bridge.submit(job, "process",
                                     lambda kind, payload: self._on_event(holder["jid"], kind, payload))
        holder["jid"] = jid
        self.jobs[jid] = {"file": file, "action": action, "target": target, "doc": self.doc}
        return jid

    def preview_node(self, nid: str, quiet: bool = False) -> None:
        node = self.wf.nodes.get(nid)
        if node is None:
            return
        cause = self.off_cause(nid)
        if cause is not None:
            if not quiet:
                self.ctx.toast(f"Turn on {W.label_of(self.wf.nodes[cause], self.reg)} first: it comes before this "
                               "step.", "warning")
            return
        _off, through = W.activity(self.wf, keep=nid)
        needed = self.wf.active(keep=nid).needed("preview", nid)    # the step itself previews as if it were on
        needs_file = any(self.wf.nodes[n].type == W.INPUT and self.wf.nodes[n].mode == "batch" for n in needed)
        file = self.current_file() if needs_file else ""
        if needs_file and not file:
            if not quiet:
                self.ctx.toast("Add a file to preview with (Inputs tab).", "warning")
                self.show_tab(self.inputs_tab)
            return
        if file and not self.fits(file):
            if not quiet:
                self._wrong_kind(file)
            return
        relevant = needed | {b for b in through if self.wf.reaches(b, nid)}
        errs = [i for i in W.errors(W.check(self.wf, self.reg, keep=nid)) if i.node in relevant]
        if errs:
            if not quiet:
                self.ctx.toast(errs[0].message, "warning")
                self.check()
            return
        if self.selected != nid:
            self.auto_previewed.add((nid, self._sig(nid), self.current_file()))
            self.select(nid)
        if self.preview_job is not None:
            self.ctx.bridge.cancel(self.preview_job)
        self.stage.clear("Preparing the preview…", busy=W.label_of(self.wf.nodes[nid], self.reg))
        self.preview_job = self._submit(file, "preview", nid)
        self._update_controls()

    def preview_selected(self) -> None:
        """Preview the selected step, or the last step before a Save."""
        nid = self.selected
        if nid is None:
            try:
                order = self.wf.order()
            except W.WorkflowError:
                order = list(self.wf.nodes)
            nid = next((n for n in reversed(order) if self.wf.nodes[n].type == W.TOOL), None)
        if nid is not None:
            self.preview_node(nid)

    def aim(self, nid: str) -> None:
        node = self.wf.nodes.get(nid)
        if node is None or node.tool not in self.reg.tools:
            return
        if self.wf.edge_into(nid) is None:
            self.ctx.toast("Connect an input to this step first.", "warning")
            return
        cause = self.off_cause(nid)
        if cause is not None:
            self.ctx.toast(f"Turn on {W.label_of(self.wf.nodes[cause], self.reg)} first: it comes before this step.",
                           "warning")
            return
        needed = self.wf.active(keep=nid).needed("prepare", nid)
        needs_file = any(self.wf.nodes[n].type == W.INPUT and self.wf.nodes[n].mode == "batch" for n in needed)
        file = self.current_file() if needs_file else ""
        if needs_file and not file:
            self.ctx.toast("Add a file to aim with (Inputs tab).", "warning")
            self.show_tab(self.inputs_tab)
            return
        if self._wrong_kind(file):
            return
        self.ctx.status(f"Preparing the input of {W.label_of(node, self.reg)}…")
        self.stage.clear("Preparing the step's input…",
                         busy=f"{W.label_of(node, self.reg)}, for its tool" + (f" · {Path(file).name}" if file else ""))
        self._submit(file, "prepare", nid)          # the job keeps the file: Back to workflow returns to it
        self._update_controls()

    def _aim_ready(self, nid: str, res, file: str = "") -> None:
        node = self.wf.nodes.get(nid)
        path = (res.data or {}).get("inputs", {}).get(W.MAIN) if res is not None else None
        if node is None or not path:
            self.ctx.toast("Could not prepare the step's input.", "danger")
            return
        tool = self.reg.get(node.tool)
        own = file if (file and nid in self.wf.batch_steps()) else None
        try:
            values = dict(self.step_values(nid, own))      # as this file runs it
        except ParamError:
            values = dict(tool.defaults())
        page = self.ctx.open_tool(tool.id)     # lent to the step: it joins no project by being aimed with
        if page is not None:
            title = W.label_of(node, self.reg) + (f" · {Path(own).name}" if own else "")
            page.borrow(path, values, title, lambda v, n=nid, f=own, d=self.doc: self._aim_back(n, v, f, d))

    def _aim_back(self, nid: str, values: dict | None, file: str | None = None, doc=None) -> None:
        self.ctx.open_workflow()
        if doc is not None:
            if doc not in self.docs:               # its workflow left meanwhile
                return
            self.show_doc(self.docs.index(doc))
        if values is None:                     # discarded: the step stays as it was
            self.select(nid)
            return
        if nid in self.wf.nodes:
            if file and file in self.files:
                self.queue.setCurrentItem(self.files[file])  # back on the file that was aimed
            self.set_node_values(nid, values, file=file)    # its view goes to that file alone
            self.select(nid)
            self._show_inspector()
            self.ctx.toast("The step took the settings from the tool page.", "success")

    def cancel(self) -> None:
        """Stop the shown workflow's jobs (its run, its preview)."""
        for jid, job in list(self.jobs.items()):
            if job["doc"] is self.shown:
                self.ctx.bridge.cancel(jid)

    # ================================================================== events
    def _set_state(self, file: str, nid: str, state: str, **info) -> dict:
        st = {"state": state, "sig": self._sig(nid, file or ""), **info}
        self.states.setdefault(file or "", {})[nid] = st
        return st

    def _on_event(self, jid: int, kind: str, payload) -> None:
        job = self.jobs.get(jid)
        if job is None:
            return
        if job["doc"] not in self.docs:            # its workflow was removed
            if kind in ("done", "error", "cancelled"):
                self.jobs.pop(jid, None)
            return
        with self._acting(job["doc"]):
            self._handle_event(jid, job, kind, payload)
        if job["doc"] is not self.shown:
            self._update_controls()            # the shown one may run now, and the tab's dot follows

    def _handle_event(self, jid: int, job: dict, kind: str, payload) -> None:
        file = job["file"]
        showing = self._showing()
        current = showing and (file or "") == (self.current_file() or "")
        if kind == "node":
            nid, state, info = payload
            if nid not in self.wf.nodes:
                return
            prev = self.states.get(file or "", {}).get(nid) or {}
            if state == "cached" and prev.get("sig") == self._sig(nid, file or "") and prev.get("state") == "done" \
                    and not prev.get("draft") and "result" not in info:
                return                             # the output this session just made: keep "done" and its time
            st = self._set_state(file, nid, state, **info)
            if state == "cached" and "result" not in info and prev.get("sig") == st["sig"] and prev.get("result"):
                st["result"] = prev["result"]      # the same output: keep the preview already made
            if state == "error":
                self._log("error", f"{W.label_of(self.wf.nodes[nid], self.reg)}: {info.get('error', '')}", file)
            if current:
                self.view.update_card(self._card(self.wf.nodes[nid]))
                if nid == self.selected and state in ("done", "cached", "error"):
                    self._show_preview()
                    self._feed_info()
            return
        if kind == "progress":
            frac, msg = payload
            if file in self.doc.rows and job["action"] == "run":
                self._row(file, f"{frac * 100:.0f}%", "busy", msg)
            return
        if kind == "log":
            self._log(payload[0], payload[1], file)
            return
        if kind == "started":
            if file in self.doc.rows and job["action"] == "run":
                self._row(file, "Running…", "busy")
            return
        if kind not in ("done", "error", "cancelled"):
            return
        self.jobs.pop(jid, None)
        action = job["action"]
        if action == "preview":
            latest = jid == self.preview_job
            if latest:
                self.preview_job = None
            if kind == "cancelled" and latest and showing:     # stopped: not left turning
                self._show_preview()
            if kind == "done" and job["target"] in self.wf.nodes:
                res = payload[0]
                st = self._state(job["target"], file) or self._set_state(file, job["target"], "done")
                st["result"] = res
                if job["target"] == self.selected and current:
                    self._show_preview()
            elif kind == "error":
                if showing:
                    self.stage.clear("The preview failed: see the Log.")
                self._log("error", payload[0], file)
        elif action == "prepare":
            if showing:
                self._show_preview()                        # the busy card was only for the wait
            if kind == "done" and showing:
                self._aim_ready(job["target"], payload[0], file)
            elif kind == "error":
                self.ctx.toast(payload[0], "danger")
        else:
            self._on_run_end(file, kind, payload)
            for st in self.states.get(file or "", {}).values():   # steps that never started are not queued now
                if st.get("state") == "queued":
                    st["state"] = "cancelled"
        if showing:
            self._refresh_cards()
            self._update_controls()

    def _on_run_end(self, file: str, kind: str, payload) -> None:
        b = self.batch
        it = file in self.doc.rows or None
        rec = None
        meta = {"name": self.wf.name, "path": str(self.path or "")}
        if b is not None and b.get("seeds"):              # a new variation: its seeds, to repeat it
            meta["seeds"] = b["seeds"]
        if kind == "done":
            res = payload[0]
            self.saved[file] = list(res.outputs)
            self.reports[file] = res.report
            if b is not None:
                b["saved"] += bool(res.outputs)
                b["outputs"] += list(res.outputs)
            if it is not None:
                self._row(file, "Saved" if res.outputs else (res.status or "Nothing saved"),
                          "success" if res.outputs else "muted",
                          "Saved as\n" + "\n".join(res.outputs) + "\nDouble-click to show it.")
                self.doc.cells[file] = res
                if self._showing() and file in self.files:
                    self.queue.set_cells(self.files[file], res)
            secs = (res.data or {}).get("seconds", 0.0) if isinstance(res.data, dict) else 0.0
            rec = RunRecord("workflow", str(W.FORMAT_VERSION), "done", file, list(res.outputs), {}, secs,
                            toolkit_version=__version__, workflow=meta,
                            stats={s.key: s.value for s in res.stats if isinstance(s.value, (int, float, str))})
            if self._showing() and not self.selected and (file or "") == (self.current_file() or ""):
                self.report.setPlainText(res.report)
        elif kind == "error":
            if b is not None:
                b["failed"] += 1
            if it is not None:
                self._row(file, "Error", "danger", payload[0])
            self._log("error", payload[0] + (f"\n{payload[1]}" if len(payload) > 1 and payload[1] else ""), file)
            rec = RunRecord("workflow", str(W.FORMAT_VERSION), "error", file, [], {}, message=payload[0],
                            toolkit_version=__version__, workflow=meta)
        elif it is not None:
            self._row(file, "Cancelled", "warning")
        if rec is not None:
            try:
                self.ctx.history.append(rec)
                self.ctx.history_changed.emit()
            except OSError:
                pass
        if b is not None:
            b["done"] += 1
            if b["done"] >= b["total"]:
                self._finish_batch()

    def _finish_batch(self) -> None:
        b, self.batch = self.batch, None
        secs = time.monotonic() - b["t0"]
        note = (f"{self.wf.name}: saved {len(b['outputs'])} file(s) from {b['total']} run(s) in {secs:.1f} s."
                + (f"  {b['failed']} failed." if b["failed"] else ""))
        tone = "danger" if b["failed"] and not b["saved"] else ("warning" if b["failed"] else "success")
        first = b["outputs"][0] if b["outputs"] else None
        self.ctx.toast(note, tone, "Show" if first else "", (lambda: reveal(Path(first))) if first else None)
        self.ctx.status(note)
        self._log("info", note, "")
        self.ctx.run_finished(b["outputs"])

    def _log(self, level: str, msg: str, file: str) -> None:
        src = (f"{self.wf.name} · {Path(file).name}" if len(self.docs) > 1 else Path(file).name) if file \
            else self.wf.name
        self.logview.appendPlainText(f"{time.strftime('%H:%M:%S')}  {level:<7} {src}: {msg}")
        self.ctx.log(level, msg, f"workflow · {src}")

    # ================================================================== preview
    def _show_preview(self) -> None:
        nid = self.selected
        if nid is None or nid not in self.wf.nodes:
            self.info_line.setText("")
            self.stage.clear("Select a step to see its result.")
            return
        node = self.wf.nodes[nid]
        label_ = W.label_of(node, self.reg)
        st = self._state(nid)
        res = (st or {}).get("result")
        if res is not None and res.preview:
            self.stage.show_views(res.preview.get("views", []), res.preview.get("prefer"))
            self.info_line.setText(f"{label_}  ·  {Path(self.current_file()).name or 'fixed inputs'}"
                                   + ("  ·  draft" if (st or {}).get("draft") else ""))
            self.report.setPlainText(res.report or "")
            return
        self.info_line.setText(label_)
        if st is not None and st["state"] == "error":
            self.stage.clear("This step failed: see the Log.")
            self.report.setPlainText(st.get("error", ""))
            return
        if st is not None and st["state"] in ("done", "cached"):
            key = (nid, st["sig"], self.current_file())
            if key not in self.auto_previewed and self.preview_job is None:
                self.auto_previewed.add(key)
                self.preview_node(nid, quiet=True)
                return
        self.stage.clear("Not run yet. Preview (P or double-click) runs the workflow up to this step.")
        self.report.setPlainText(st.get("report", "") if st else "")

    # ================================================================== state
    def busy(self) -> bool:
        """A workflow is running (any of them)."""
        return self.running_doc() is not None

    def busy_here(self) -> bool:
        """The workflow acted on is running."""
        return self.doc.batch is not None

    def running_doc(self):
        return next((d for d in self.docs if d.batch is not None), None)

    def idle(self) -> bool:
        return not self.jobs

    def _update_head(self) -> None:
        self._sync_tabs()
        self.title.set_full_text(self.doc.name + ("  •" if self.dirty and self.doc.raw is None else ""))
        self.file_label.setText(self.path.name if self.path else "not saved")
        self.file_label.setToolTip(str(self.path or ""))

    def _update_controls(self) -> None:
        busy = self.busy_here()
        running = self.running_doc()
        other = running if running is not None and running is not self.doc else None
        errs = W.errors(self.issues)
        warns = [i for i in self.issues if i.level == "warning"]
        if not self.wf.nodes:
            state = ("empty", "")
        elif errs:
            state = (f"{len(errs)} problem{'s' if len(errs) != 1 else ''}", "danger")
        elif self.checked:
            state = ("ready" + (f" · {len(warns)} warning{'s' if len(warns) != 1 else ''}" if warns else ""),
                     "warning" if warns else "success")
        else:
            state = ("not checked", "")
        set_badge(self.state_badge, *state)
        set_badge(self.run_badge, *state)        # beside the buttons it explains
        set_variant(self.btn_check, "" if self.checked else "primary")   # the next step is the bright one
        set_variant(self.btn_run, "primary" if self.checked else "")
        self._mark_fits()
        files = self.run_files()
        n = len([f for f in files if f])
        total = len([f for f in self.run_files(ticked=False) if f])
        self.files_label.setText(f"FILES TO RUN ON  ·  {total}" if total else "FILES TO RUN ON")
        self.queue.drop.setVisible(not self.files)
        self.btn_run.setText(run_label("Run", n, total))
        self.btn_run.setEnabled(self.checked and running is None and bool(files))
        self.btn_run.setToolTip(f"“{other.name}” is running: one workflow runs at a time." if other else
                                "" if self.checked else "Check the workflow first: Run is available once it passes.")
        self.btn_check.setEnabled(not busy and bool(self.wf.nodes) and self.doc.raw is None)
        n_seeds = len(W.seeds(self.wf, self.reg)) if self.checked else 0
        self.btn_vary.setVisible(bool(n_seeds))
        self.btn_vary.setEnabled(running is None and bool(files))
        self.btn_vary.setToolTip(f"Run again with new random seeds ({n_seeds}) and the same settings. The files "
                                 "get the date and time, so every variation is kept." if n_seeds else "")
        self.btn_cancel.setVisible(any(j["doc"] is self.doc for j in self.jobs.values()))
        for w in (self.btn_add, self.btn_add_dir, self.btn_remove):
            w.setEnabled(not busy)
        self.btn_open.setEnabled(bool(self.saved) or any(n.where == "folder" and n.folder for n in self.wf.saves()))
        if self.doc.raw is not None:
            self.run_note.setText("Made by a newer Atlas Toolkit: kept in the project as it is, but it cannot be "
                                  "shown or run here.")
        elif busy:
            b = self.batch
            self.run_note.setText(f"Running: {b['done']} of {b['total']} done…")
        elif other is not None:
            self.run_note.setText(f"“{other.name}” is running; this one can run when it is done.")
        elif not self.wf.nodes:
            self.run_note.setText("Add an input, the tools and a Save from the list, then Check.")
        elif not self.checked:
            self.run_note.setText("Check the workflow; Run is available once it passes.")
        elif not files and total:
            self.run_note.setText("No file is ticked: tick the files to run in the Inputs tab.")
        elif not files:
            self.run_note.setText("Add the files to run on in the Inputs tab.")
        else:
            self.run_note.setText("Ready. Unchanged steps come from the cache.")
        self.run_panel.sync()
        if self.controls_window is not None and self.run_panel.detached:
            self.controls_window.fit_height()
        self._tint_rail()
        self._sync_picker()
        self._update_head()

    def status_text(self) -> str:
        return f"Workflow {self.wf.name}: {len(self.wf.nodes)} steps, {len(self.doc.rows)} file(s)."

    def open_output_folder(self) -> None:
        f = self.current_file()
        if self.saved.get(f):
            reveal(Path(self.saved[f][0]))
            return
        for n in self.wf.saves():
            if n.where == "folder" and n.folder:
                reveal(Path(n.folder))
                return
        if f:
            reveal(Path(f).parent)

    def clear_cache(self) -> None:
        if self.busy():
            return
        c = self._cache()
        size = c.size()
        c.clear()
        for d in self.docs:
            d.states = {}
        self._refresh_cards()
        self.ctx.toast(f"Workflow cache cleared ({size / 1024 ** 2:.0f} MB).", "success")

    def toggle_library(self) -> None:
        self.library.setVisible(self.library.isHidden())
        self.ctx.settings.set("library_on", not self.library.isHidden())

    def toggle_library_rail(self) -> None:
        """Icons only or names, showing the step list if it was hidden."""
        self.library.set_mode("full" if self.library.rail else "icons")
        if self.library.isHidden():
            self.toggle_library()

    def retheme(self, theme) -> None:
        self.theme = theme
        self.view.set_theme(theme)
        self.backdrop.apply()                      # each theme keeps its own canvas colour
        self.stage.set_theme(theme)
        self.queue.retheme(theme)
        self.library.retheme(theme)
        apply_icon(self.btn_add_doc, theme)
        for i in range(self.doc_tabs.count()):
            b = self.doc_tabs.tabButton(i, QTabBar.RightSide)
            if b is not None:
                apply_icon(b, theme)
        self.run_panel.retheme(theme)
        for b in (self.btn_prev_doc, self.btn_next_doc, self.btn_docs):
            apply_icon(b, theme)
        self._apply_fold()
        self._refresh_cards()
        self._show_inspector()
        self._sync_tabs()

    def set_art(self, art: str) -> None:
        self.stage.set_art(art)

    def showEvent(self, e):
        super().showEvent(e)
        if self._fit_pending:                  # fit once the canvas has its real size
            self._fit_pending = False
            QTimer.singleShot(0, self.view_fit)
            want = int(self.ctx.settings.get("workflow_inspector_w", INSPECTOR_W))
            sizes = self.outer.sizes()
            if len(sizes) == 3 and sizes[2] != want and sizes[1] + sizes[2] > want + 300:
                self.outer.setSizes([sizes[0], sizes[1] + sizes[2] - want, want])
            self.outer.splitterMoved.connect(self._inspector_moved)
            if self.ctx.settings.get(CONTROLS_DETACHED, False):
                self.set_controls_detached(True, save=False)
        if self.run_panel.detached and self.controls_window is not None:
            self.controls_window.show()

    def _inspector_moved(self, *_):
        w = self.outer.sizes()[2]
        if w > 0:
            self.ctx.settings.set("workflow_inspector_w", int(w))

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.add_paths([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
