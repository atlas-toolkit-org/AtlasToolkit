"""
Atlas projects in the app (the format: core/project.py).

ProjectSession  the project the window holds: what it captures from the pages (each tool page in the project, the
                Workflows page), whether it changed since it was saved (a debounced comparison of what a save would
                write), New / Open / Save / Save as, the autosave that recovers a session the app did not close
                properly, and the missing-files step when a project opens.
ProjectPage     the Project tab: the project's name and file, New, Open, Save, Save as, Back-ups; the recent
                projects (pinned first); what the project holds; its files with their state, Locate… and Find missing
                files…; the author and notes.

A project replaces the session when it opens: tool pages it does not name lose their files, the Workflows page
shows its workflow. A saved project with changes asks to be saved before another opens or the app quits; an untitled
session does not ask (the autosave covers a crash).

Which tools are in the project: those the opened project holds (they stay until Remove from project), and any other
tool once it holds files, or its settings or Output differ from what they were when it was first opened in this
project (its baseline). Opening a tool, restoring it or its remembered settings never count; a tool whose list is
emptied and whose settings are back to its baseline leaves by itself.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from ..core import project as PJ
from ..core.paths import documents_dir, reveal
from .project_files import MissingFilesDialog
from .theme import icon, mono, qcolor, sans
from .widgets.common import icon_button, label, section_head

AUTOSAVE_MS = 5000
CHECK_MS = 400
UNTITLED = "Untitled project"


class ProjectSession(QObject):
    changed = Signal()                  # the name, the file or the unsaved state changed
    recent_changed = Signal()

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.ctx = win.ctx
        self.reg = win.ctx.registry
        self.path: Path | None = None
        self.project = PJ.Project()         # as last opened or saved: keeps what the pages do not show
        self.fixed: list[str] = []          # tools the opened project holds: they stay until removed by hand
        self.baselines: dict = {}           # tool id -> its settings and Output when first seen (or since it left)
        self._was: set = set()              # the last members: a page lent to a workflow step keeps its place
        self.notes = ""
        self.author = ""
        self.saved_text = ""
        self.dirty = False
        self._relinked = False              # paths changed on opening: a save keeps them
        self.recovery: tuple | None = None  # (Project, path) an earlier run left unsaved
        self._loading = False
        self.check_timer = QTimer(self, singleShot=True, interval=CHECK_MS, timeout=self.check)
        self.autosave_timer = QTimer(self, singleShot=True, interval=AUTOSAVE_MS, timeout=self.autosave)
        self.ctx.session_changed.connect(self._poke)

    # ------------------------------------------------------------------ state
    @property
    def name(self) -> str:
        return self.path.stem if self.path else UNTITLED

    def title(self) -> str:
        return self.name + (" *" if self.dirty else "")

    # ------------------------------------------------------------------ which tools are in the project
    @staticmethod
    def _base(ts) -> str:
        """What a tool page's settings are, to compare with its baseline (its files aside; a remembered output folder
        counts only while Output is "In a folder")."""
        out = dict(ts.output)
        if out.get("mode") != "folder":
            out.pop("dir", None)
        return json.dumps({"values": ts.values, "output": out}, sort_keys=True, default=str)

    def page_opened(self, tool_id: str) -> None:
        """A tool page was made: what it shows now (its remembered settings) is its baseline, not a change."""
        tool = self.reg.tools.get(tool_id)
        page = self.win.pages.get(tool.id) if tool is not None else None
        if page is None or tool.id in self.baselines or tool.id in self.fixed or page.borrowed is not None:
            return
        self.baselines[tool.id] = self._base(page.session_state())

    def joined(self, tool_id: str) -> bool:
        """Is this tool in the project: one the project holds, or one with files or with settings changed since
        its baseline."""
        if tool_id in self.fixed:
            return True
        page = self.win.pages.get(tool_id)
        if page is None:
            return False
        if page.borrowed is not None:          # aiming a workflow step: its own state is set aside meanwhile
            return tool_id in self._was
        ts = page.session_state()
        base = self.baselines.setdefault(tool_id, self._base(ts))
        return bool(ts.inputs) or self._base(ts) != base

    @property
    def members(self) -> list[str]:
        """The tools in the project, in order: the project's own, then the others as their pages were opened."""
        out = list(self.fixed) + [tid for tid in self.win.pages if tid not in self.fixed and self.joined(tid)]
        self._was = set(out)
        return out

    def _reset_baselines(self) -> None:
        """Every page outside the project starts again from what it shows now."""
        self.baselines = {}
        for tid, page in self.win.pages.items():
            if tid not in self.fixed and page.borrowed is None:
                self.baselines[tid] = self._base(page.session_state())

    def remove_tool(self, tool_id: str) -> None:
        """Remove from project: its list empties (the files stay where they are) and it keeps its settings as the
        tool's last ones; it joins again on the next file or change."""
        page = self.win.pages.get(tool_id)
        if tool_id in self.fixed:
            self.fixed.remove(tool_id)
        if page is not None:
            page.clear_session()
            self.baselines[tool_id] = self._base(page.session_state())
        self._poke()
        self.changed.emit()

    def set_author(self, text: str) -> None:
        text = text.strip()
        if text != self.author:
            self.author = text
            self._poke()

    def set_notes(self, text: str) -> None:
        if text != self.notes:
            self.notes = text
            self._poke()

    def _poke(self) -> None:
        if not self._loading:
            self.check_timer.start()

    def busy(self) -> bool:
        return self.win.workflows.busy() or any(p.busy() for p in self.win.pages.values())

    def capture(self) -> PJ.Project:
        """The session as a project: the pages' state on top of what the project already held (its own fields,
        tools this app does not have)."""
        pr = PJ.Project(name=self.name if self.path else "", author=self.author, notes=self.notes,
                        files=dict(self.project.files),
                        created=self.project.created, saved=self.project.saved, saved_as=self.project.saved_as,
                        toolkit=self.project.toolkit, extra=dict(self.project.extra))
        for tid in self.members:
            page = self.win.pages.get(tid)
            if page is not None and page.borrowed is None:
                pr.tools.append(page.session_state())
            else:
                kept = self.project.tool(tid)
                if kept is not None:
                    pr.tools.append(kept)
        for ts in self.project.tools:          # a tool this app does not have stays as it was saved
            if self.reg.tools.get(ts.tool) is None:
                pr.tools.append(ts)
        wf = self.win.workflows
        pr.workflows = wf.session_states()          # every workflow with steps or files, in tab order
        pr.active_workflow = wf.active_index()
        pr.page = self._page_key()
        return pr

    def _page_key(self) -> str:
        cur = self.win.stack.currentWidget()
        if cur is self.win.workflows:
            return "workflows"
        if cur is getattr(self.win, "project_page", None):
            return "project"
        if cur is self.win.activity:
            return "activity"
        for tid, page in self.win.pages.items():
            if page is cur:
                return f"tool:{tid}"
        return "home"

    def _text(self) -> str:
        pr = self.capture()
        pr.page = ""                    # moving between pages is not a change to save
        return PJ.canonical(pr, self.reg)

    def check(self) -> None:
        """Compare the session with what was saved; start the autosave when they differ."""
        dirty = self._relinked or self._text() != self.saved_text
        if dirty:
            self.autosave_timer.start()
        if dirty != self.dirty:
            self.dirty = dirty
            self.changed.emit()

    def _mark_saved(self) -> None:
        self.check_timer.stop()
        self.saved_text = self._text()
        self._relinked = False
        self.autosave_timer.stop()
        PJ.clear_autosave()
        self.dirty = False
        self.changed.emit()

    def autosave(self) -> None:
        if not self.dirty:
            return
        try:
            PJ.write_autosave(self.capture(), str(self.path or ""), self.reg)
        except OSError:
            pass

    # ------------------------------------------------------------------ asking
    def has_content(self) -> bool:
        pr = self.capture()
        return bool(any(t.inputs for t in pr.tools) or pr.workflows or pr.notes or pr.author)

    def confirm_discard(self, action: str = "continue") -> bool:
        """True when the session may be replaced: saved, or the person said so."""
        self.check()
        if not self.dirty or not (self.path or self.has_content()):
            return True
        r = QMessageBox.question(self.win, "Project", f"Save the changes to “{self.name}” before you {action}?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.save()
        return r == QMessageBox.Discard

    def close_ok(self) -> bool:
        """Quitting: a saved project with changes asks; an untitled session does not (tools keep their settings)."""
        self.check()
        if self.path is not None and self.dirty and not getattr(self.win, "quiet_close", False):
            r = QMessageBox.question(self.win, "Project", f"Save the changes to “{self.name}” before quitting?",
                                     QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
            if r == QMessageBox.Cancel or (r == QMessageBox.Save and not self.save()):
                return False
        self.autosave_timer.stop()
        PJ.clear_autosave()
        return True

    def _refuse_busy(self) -> bool:
        if self.busy():
            self.ctx.toast("Wait for the runs to finish (or cancel them) first.", "warning")
            return True
        return False

    # ------------------------------------------------------------------ actions
    def new(self, ask: bool = True) -> bool:
        if self._refuse_busy() or (ask and not self.confirm_discard("start a new project")):
            return False
        self._loading = True
        try:
            for page in self.win.pages.values():
                page.clear_session()
            self.win.workflows.clear_session()
        finally:
            self._loading = False
        self.project, self.path, self.notes, self.author = PJ.Project(), None, "", ""
        self.fixed = []
        self._reset_baselines()
        self.ctx.settings.set("last_project", "")
        self._mark_saved()
        self.ctx.toast("A new project.", "success")
        return True

    def default_dir(self) -> Path:
        last = self.ctx.settings.get("project_dir")
        if last and Path(last).is_dir():
            return Path(last)
        return documents_dir() / "Atlas Toolkit"

    def open_dialog(self) -> bool:
        if self._refuse_busy() or not self.confirm_discard("open another project"):
            return False
        f, _ = QFileDialog.getOpenFileName(self.win, "Open project", str(self.default_dir()),
                                           f"Atlas projects (*{PJ.EXT});;All files (*.*)")
        return self.open(f, ask=False) if f else False

    def open(self, path, ask: bool = True) -> bool:
        """Open the project in `path`, after asking about unsaved changes (`ask`)."""
        path = Path(path).absolute()
        self.check()
        if self.path is not None and PJ.same_key(str(path)) == PJ.same_key(str(self.path)) and not self.dirty:
            self.win.show_project()
            return True
        if self._refuse_busy() or (ask and not self.confirm_discard("open another project")):
            return False
        try:
            pr = PJ.read(path)
        except PJ.ProjectError as e:
            if not path.exists() and any(PJ.same_key(r["path"]) == PJ.same_key(str(path))
                                         for r in PJ.recent(self.ctx.settings)):
                if QMessageBox.question(self.win, "Project", f"{e}\n\nRemove it from the recent projects?") \
                        == QMessageBox.Yes:
                    self.forget_recent(path)
            else:
                QMessageBox.warning(self.win, "Project", str(e))
            return False
        return self.load(pr, path, ask_missing=not getattr(self.win, "unattended", False))

    def load(self, pr: PJ.Project, path: Path | None, as_copy: bool = False, ask_missing: bool = True) -> bool:
        """Show `pr` (read from `path`): its files found again where they moved, the person asked about the rest."""
        statuses = PJ.locate(pr, path, self.reg)
        moved = PJ.found_map(statuses)
        PJ.remap(pr, moved, self.reg)
        gone = PJ.missing(statuses)
        missing = {s.path for s in gone}
        if gone and ask_missing:
            found = self.resolve_missing(gone, {k: e.size for k, e in pr.files.items()})
            if found is None:
                return False
            PJ.remap(pr, found, self.reg)
            moved.update(found)
            missing -= set(found)
        self.apply(pr, missing)
        self.project = pr
        self.notes = pr.notes
        self.author = pr.author
        self.path = None if as_copy else (Path(path) if path else None)
        if self.path is not None:
            self.ctx.settings.set("project_dir", str(self.path.parent))
            self.ctx.settings.set("last_project", str(self.path))
            self.add_recent(self.path)
        self._mark_saved()
        self._relinked = bool(moved) or as_copy
        self.check()
        words = list(pr.warnings)
        if missing:
            words.append(f"{len(missing)} file{'s are' if len(missing) != 1 else ' is'} missing: "
                         f"{'they are' if len(missing) != 1 else 'it is'} not run until located (Project page).")
        tone = "warning" if (missing or pr.warnings) else "success"
        self.ctx.toast(f"Opened {self.name}." + (" " + " ".join(words) if words else ""), tone,
                       "Project" if missing else "", self.win.show_project if missing else None,
                       ms=8000 if words else 3200)
        return True

    def resolve_missing(self, gone: list, sizes: dict) -> dict | None:
        """Ask where the missing files went: {path: found} (possibly empty), or None to cancel the opening."""
        dlg = MissingFilesDialog(self.win, gone, sizes, self.ctx.theme)
        if dlg.exec() != QDialog.Accepted:
            return None
        return dict(dlg.mapping)

    def apply(self, pr: PJ.Project, missing=()) -> None:
        """The pages show `pr`: its tools, its workflow, the page it was on. Tools it does not name lose their files."""
        self._loading = True
        problems = []
        try:
            wanted = []
            states = {}
            for ts in pr.tools:
                tool, values, issues = PJ.tool_values(ts, self.reg)
                if tool is None:
                    problems += issues
                    continue
                if tool.id in states:
                    continue
                states[tool.id] = (ts, values)
                wanted.append(tool.id)
                for issue in issues:
                    self.ctx.log("warning", issue, f"project · {tool.id}")
            self.fixed = list(wanted)
            for tid, page in self.win.pages.items():
                if tid not in states:
                    page.clear_session()
            for tid in wanted:
                ts, values = states[tid]
                self.win.page(tid).restore_session(ts, values, missing)
            problems += self.win.workflows.restore_sessions(pr.workflows, pr.active_workflow, missing)
            self._reset_baselines()
        finally:
            self._loading = False
        for p in problems:
            self.ctx.log("warning", p, "project")
        page = pr.page or "project"
        if page.startswith("tool:") and page[5:] in self.reg.tools:
            self.win.open_tool(page[5:])
        elif page == "workflows":
            self.win.open_workflow()
        elif page == "activity":
            self.win.show_activity()
        elif page == "home":
            self.win.show_home()
        else:
            self.win.show_project()

    def save(self) -> bool:
        if self.path is None:
            return self.save_as()
        return self._write(self.path)

    def save_as(self) -> bool:
        if self._refuse_busy():
            return False
        start = (self.path if self.path else self.default_dir() / f"project{PJ.EXT}")
        f, _ = QFileDialog.getSaveFileName(self.win, "Save project as", str(start),
                                           f"Atlas projects (*{PJ.EXT})")
        return self._write(Path(f)) if f else False

    def _write(self, path: Path) -> bool:
        pr = self.capture()
        try:
            path = PJ.write(pr, path, self.reg)
        except OSError as e:
            QMessageBox.warning(self.win, "Project", f"Could not save {Path(path).name}: {e.strerror or e}.")
            return False
        self.project, self.path = pr, path
        self.ctx.settings.set("project_dir", str(path.parent))
        self.ctx.settings.set("last_project", str(path))
        self.add_recent(path)
        self._mark_saved()
        self.ctx.toast(f"Saved {path.name}.", "success", "Show", lambda: reveal(path))
        return True

    def open_backup(self, backup: Path) -> bool:
        """An earlier version opens as an untitled copy (Save as… keeps it)."""
        if self._refuse_busy() or not self.confirm_discard("open an earlier version"):
            return False
        try:
            pr = PJ.read(backup)
        except PJ.ProjectError as e:
            QMessageBox.warning(self.win, "Project", str(e))
            return False
        base = Path(pr.saved_as) if pr.saved_as else None
        return self.load(pr, base, as_copy=True)

    # ------------------------------------------------------------------ recovery
    def find_recovery(self) -> bool:
        """An autosave an earlier run left (it did not close properly): offered on the Project page and in a toast."""
        got = PJ.read_autosave()
        self.recovery = got
        if got is None:
            return False
        self.changed.emit()
        self.ctx.toast("Atlas Toolkit did not close properly last time. Its unsaved project can be recovered.",
                       "warning", "Recover", self.recover, ms=12000)
        return True

    def recover(self) -> bool:
        if self.recovery is None or self._refuse_busy():
            return False
        pr, of = self.recovery
        self.recovery = None
        path = Path(of) if of else None
        ok = self.load(pr, path)
        if ok:
            self._relinked = True           # recovered work is unsaved work
            self.check()
        self.changed.emit()
        return ok

    def discard_recovery(self) -> None:
        self.recovery = None
        PJ.clear_autosave()
        self.changed.emit()

    # ------------------------------------------------------------------ recent
    def recent(self) -> list[dict]:
        return PJ.recent(self.ctx.settings)

    def add_recent(self, path) -> None:
        PJ.add_recent(self.ctx.settings, path)
        self._save_settings()
        self.recent_changed.emit()

    def forget_recent(self, path) -> None:
        PJ.forget_recent(self.ctx.settings, path)
        self._save_settings()
        self.recent_changed.emit()

    def pin_recent(self, path, on: bool) -> None:
        PJ.pin_recent(self.ctx.settings, path, on)
        self._save_settings()
        self.recent_changed.emit()

    def _save_settings(self) -> None:
        try:
            self.ctx.settings.save()
        except OSError:
            pass

    # ------------------------------------------------------------------ files
    def statuses(self) -> list:
        return PJ.locate(self.capture(), None, self.reg)

    def relink(self, mapping: dict) -> int:
        """Files found somewhere else ({old: new}): the pages use them from now on. How many places changed."""
        if not mapping:
            return 0
        mapping = PJ.PathMap(mapping)        # a file the pages spell another way is still found
        n = 0
        self._loading = True
        try:
            for page in self.win.pages.values():
                n += page.relocate(mapping)
                values = page.values()
                fix = {k: mapping.get(v) for k, v in values.items() if isinstance(v, str) and v in mapping}
                if fix:
                    page.set_values({**values, **fix})
                    n += len(fix)
            n += self.win.workflows.relocate(mapping)
        finally:
            self._loading = False
        self._poke()
        return n

    def find_missing(self) -> int:
        """The missing-files dialog for the files the session names that are not there now."""
        gone = PJ.missing(self.statuses())
        if not gone:
            self.ctx.toast("Every file is where the project expects it.", "success")
            return 0
        dlg = MissingFilesDialog(self.win, gone, {k: e.size for k, e in self.project.files.items()}, self.ctx.theme,
                                 title="Find the missing files", opening=False)
        if dlg.exec() != QDialog.Accepted or not dlg.mapping:
            return 0
        return self.relink(dlg.mapping)


# ============================================================================ the Project page
class ProjectPage(QWidget):
    def __init__(self, ctx, session: ProjectSession):
        super().__init__()
        self.ctx = ctx
        self.session = session
        self.setObjectName("page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 30, 40, 24)
        lay.setSpacing(10)
        lay.addWidget(label("project"))
        self.title = QLabel(UNTITLED)
        self.title.setFont(sans(30, 300))
        lay.addWidget(self.title)
        self.where = QLabel()
        self.where.setFont(mono(11))
        self.where.setProperty("class", "muted")
        self.where.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.where)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.btn_new = QPushButton("New")
        self.btn_new.setToolTip("Start an empty project: the tools' lists empty and the workflow closes.")
        self.btn_open = QPushButton("Open…")
        self.btn_open.setToolTip("Open an Atlas project (.atlasproject)  (Ctrl+Shift+O)")
        self.btn_save = QPushButton("Save")
        self.btn_save.setProperty("variant", "primary")
        self.btn_save.setToolTip("Save the project: the tools, their files and settings, the workflow  (Ctrl+S)")
        self.btn_save_as = QPushButton("Save as…")
        self.btn_save_as.setToolTip("Save the project under another name  (Ctrl+Shift+S)")
        self.btn_backups = QPushButton("Back-ups…")
        self.btn_backups.setToolTip(f"The last {PJ.BACKUPS_KEPT} saved versions of this project: open one as a copy.")
        self.btn_reveal = QPushButton("Show in folder")
        self.btn_reveal.setProperty("variant", "ghost")
        self.btn_new.clicked.connect(lambda: session.new())
        self.btn_open.clicked.connect(lambda: session.open_dialog())
        self.btn_save.clicked.connect(lambda: session.save())
        self.btn_save_as.clicked.connect(lambda: session.save_as())
        self.btn_backups.clicked.connect(self.show_backups)
        self.btn_reveal.clicked.connect(lambda: session.path and reveal(session.path))
        for b in (self.btn_new, self.btn_open, self.btn_save, self.btn_save_as, self.btn_backups):
            bar.addWidget(b)
        bar.addStretch(1)
        bar.addWidget(self.btn_reveal)
        lay.addLayout(bar)

        self.recover_box = QFrame(objectName="notice")
        rl = QHBoxLayout(self.recover_box)
        rl.setContentsMargins(14, 8, 10, 8)
        self.recover_text = QLabel("Atlas Toolkit did not close properly last time. Its unsaved project can be "
                                   "recovered.")
        self.recover_text.setWordWrap(True)
        rl.addWidget(self.recover_text, 1)
        b = QPushButton("Recover")
        b.setProperty("variant", "primary")
        b.clicked.connect(lambda: session.recover())
        rl.addWidget(b)
        b = QPushButton("Discard")
        b.setProperty("variant", "ghost")
        b.clicked.connect(session.discard_recovery)
        rl.addWidget(b)
        lay.addWidget(self.recover_box)

        cols = QHBoxLayout()
        cols.setSpacing(28)
        left = QVBoxLayout()
        left.setSpacing(8)
        left.addWidget(section_head("Recent projects"))
        self.recent = QTreeWidget()
        self.recent.setColumnCount(3)
        self.recent.setHeaderLabels(["PROJECT", "OPENED", "FOLDER"])
        self.recent.setRootIsDecorated(False)
        self.recent.setUniformRowHeights(True)
        self.recent.setSelectionMode(QAbstractItemView.SingleSelection)
        self.recent.setTextElideMode(Qt.ElideMiddle)
        self.recent.setContextMenuPolicy(Qt.CustomContextMenu)
        self.recent.customContextMenuRequested.connect(self._recent_menu)
        self.recent.itemActivated.connect(lambda it, _c: self._open_recent(it))
        h = self.recent.header()
        h.setStretchLastSection(True)
        h.setSectionResizeMode(0, QHeaderView.Interactive)
        self.recent.setColumnWidth(0, 220)
        self.recent.setColumnWidth(1, 130)
        left.addWidget(self.recent, 1)
        self.recent_hint = QLabel("Double-click to open; right-click to pin, show or remove.")
        self.recent_hint.setProperty("class", "hint")
        left.addWidget(self.recent_hint)
        cols.addLayout(left, 5)

        right = QVBoxLayout()
        right.setSpacing(8)
        ch = QHBoxLayout()
        ch.setSpacing(6)
        ch.addWidget(section_head("In this project"), 1)
        self.btn_remove_part = icon_button("trash", "Remove the chosen tool or workflow from the project (Del)",
                                           size=16)
        self.btn_remove_part.clicked.connect(self.remove_chosen)
        self.btn_remove_part.setEnabled(False)
        ch.addWidget(self.btn_remove_part)
        right.addLayout(ch)
        self.contents = QTreeWidget()
        self.contents.setColumnCount(2)
        self.contents.setHeaderLabels(["PART", "FILES"])
        self.contents.setRootIsDecorated(False)
        self.contents.setUniformRowHeights(True)
        self.contents.itemActivated.connect(lambda it, _c: self._open_part(it))
        self.contents.setContextMenuPolicy(Qt.CustomContextMenu)
        self.contents.customContextMenuRequested.connect(self._contents_menu)
        self.contents.itemSelectionChanged.connect(
            lambda: self.btn_remove_part.setEnabled(bool(self._chosen_part())))
        delete = QShortcut(QKeySequence.Delete, self.contents)
        delete.setContext(Qt.WidgetShortcut)
        delete.activated.connect(self.remove_chosen)
        self.contents.header().setStretchLastSection(False)
        self.contents.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.contents.setColumnWidth(1, 70)
        self.contents.setMaximumHeight(170)
        right.addWidget(self.contents)
        fh = QHBoxLayout()
        fh.addWidget(section_head("Files"), 1)
        self.btn_find = QPushButton("Find missing files…")
        self.btn_find.clicked.connect(lambda: session.find_missing())
        fh.addWidget(self.btn_find)
        right.addLayout(fh)
        self.files = QTreeWidget()
        self.files.setColumnCount(3)
        self.files.setHeaderLabels(["STATE", "FILE", "USED BY"])
        self.files.setRootIsDecorated(False)
        self.files.setUniformRowHeights(True)
        self.files.setTextElideMode(Qt.ElideMiddle)
        self.files.setContextMenuPolicy(Qt.CustomContextMenu)
        self.files.customContextMenuRequested.connect(self._files_menu)
        self.files.itemActivated.connect(lambda it, _c: self._locate(it))
        fhh = self.files.header()
        fhh.setStretchLastSection(True)
        fhh.setSectionResizeMode(1, QHeaderView.Interactive)
        self.files.setColumnWidth(0, 90)
        self.files.setColumnWidth(1, 220)
        right.addWidget(self.files, 2)
        right.addWidget(section_head("Author and notes"))
        ah = QHBoxLayout()
        ah.addWidget(label("Author"))
        self.author = QLineEdit()
        self.author.setPlaceholderText("Who made this project (kept in the project file)")
        self.author.setToolTip("Saved in the project file. Leave it empty to save no name.")
        self.author.textChanged.connect(lambda t: session.set_author(t))
        ah.addWidget(self.author, 1)
        right.addLayout(ah)
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Notes kept in the project file: what it is for, what is left to do…")
        self.notes.setMaximumHeight(110)
        self.notes.textChanged.connect(lambda: session.set_notes(self.notes.toPlainText()))
        right.addWidget(self.notes)
        cols.addLayout(right, 6)
        lay.addLayout(cols, 1)

        self.statuses: list = []
        self.refresh_timer = QTimer(self, singleShot=True, interval=600, timeout=self.refresh)
        session.changed.connect(self.refresh)
        session.recent_changed.connect(self.fill_recent)
        ctx.session_changed.connect(lambda: self.isVisible() and self.refresh_timer.start())
        self.refresh()

    # ------------------------------------------------------------------ filling
    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()

    def refresh(self) -> None:
        s = self.session
        self.title.setText(s.title())
        if s.path:
            saved = s.project.saved.replace("T", " ")[:16] if s.project.saved else ""
            self.where.setText(f"{s.path}" + (f"   ·   saved {saved}" if saved else ""))
        else:
            self.where.setText("Not saved yet: Save keeps the tools, their files and settings, and the workflow in "
                               "one file.")
        self.btn_reveal.setEnabled(s.path is not None)
        self.btn_backups.setEnabled(s.path is not None and bool(PJ.backups_for(s.path)))
        self.recover_box.setVisible(s.recovery is not None)
        if self.author.text().strip() != s.author:
            self.author.blockSignals(True)
            self.author.setText(s.author)
            self.author.blockSignals(False)
        if self.notes.toPlainText() != s.notes:
            self.notes.blockSignals(True)
            self.notes.setPlainText(s.notes)
            self.notes.blockSignals(False)
        self.fill_recent()
        if self.isVisible():
            self.fill_contents()

    def fill_recent(self) -> None:
        th = self.ctx.theme
        self.recent.clear()
        items = self.session.recent()
        for e in items:
            p = Path(e["path"])
            there = p.is_file()
            opened = time.strftime("%Y-%m-%d %H:%M", time.localtime(e["opened"])) if e["opened"] else ""
            it = QTreeWidgetItem([("★ " if e["pinned"] else "") + p.stem, opened if there else "not found",
                                  str(p.parent)])
            it.setData(0, Qt.UserRole, str(p))
            it.setToolTip(0, str(p))
            it.setToolTip(2, str(p.parent))
            it.setFont(1, mono(11))
            if not there:
                for c in range(3):
                    it.setForeground(c, qcolor(th["text-4"]))
            elif self.session.path and PJ.same_key(str(p)) == PJ.same_key(str(self.session.path)):
                it.setForeground(0, qcolor(th["accent-text"]))
            self.recent.addTopLevelItem(it)
        self.recent_hint.setText("No recent projects yet." if not items else
                                 "Double-click to open; right-click to pin, show or remove.")

    def fill_contents(self) -> None:
        th = self.ctx.theme
        pr = self.session.capture()
        self.contents.clear()
        for ts in pr.tools:
            tool = self.ctx.registry.tools.get(ts.tool)
            name = tool.name if tool is not None else f"{ts.tool} (not available)"
            it = QTreeWidgetItem([name, str(len(ts.inputs)) if ts.inputs else "—"])
            it.setData(0, Qt.UserRole, f"tool:{tool.id}" if tool is not None else "")
            it.setToolTip(1, f"{len(ts.inputs)} file{'s' if len(ts.inputs) != 1 else ''}" if ts.inputs
                          else "No files: its settings are kept.")
            if tool is not None:
                it.setIcon(0, icon(tool.icon, th["text-2"], 16))
                it.setToolTip(0, "Double-click to open it; right-click to remove it from the project.")
            else:
                it.setForeground(0, qcolor(th["text-4"]))
            self.contents.addTopLevelItem(it)
        for n, ws in enumerate(pr.workflows):
            it = QTreeWidgetItem([f"Workflow · {ws.workflow.get('name') or 'untitled'}",
                                  str(len(ws.batch)) if ws.batch else "—"])
            it.setData(0, Qt.UserRole, f"workflow:{n}")
            it.setIcon(0, icon("pipeline", th["text-2"], 16))
            it.setToolTip(0, "Double-click to open it; right-click or Del to remove it from the project.")
            self.contents.addTopLevelItem(it)
        self.btn_remove_part.setEnabled(bool(self._chosen_part()))
        if not pr.tools and not pr.workflows:
            it = QTreeWidgetItem(["Nothing yet: add files to a tool or change its settings.", ""])
            it.setForeground(0, qcolor(th["text-3"]))
            self.contents.addTopLevelItem(it)
        self.statuses = PJ.locate(pr, None, self.ctx.registry)
        self.files.clear()
        gone = 0
        inputs = [st for st in self.statuses if not st.folder]
        folders = [st for st in self.statuses if st.folder]   # only where Output is "In a folder", or a Save's
        for st in inputs:
            if st.missing:
                state, tone = "missing", "danger"
                gone += 1
            else:
                state, tone = "found", "success"
            self.files.addTopLevelItem(self._file_item(st, state, tone))
        if not inputs:
            it = QTreeWidgetItem(["", "No files yet.", ""])
            it.setForeground(1, qcolor(th["text-3"]))
            self.files.addTopLevelItem(it)
        if folders:
            head = QTreeWidgetItem(["", "OUTPUT FOLDERS", ""])
            head.setFont(1, mono(10))
            head.setForeground(1, qcolor(th["text-3"]))
            head.setFlags(Qt.ItemIsEnabled)
            self.files.addTopLevelItem(head)
            for st in folders:
                state, tone = ("will be made", "text-3") if st.missing else ("exists", "success")
                it = self._file_item(st, state, tone)
                it.setToolTip(0, "Made when a run writes there." if st.missing else "")
                self.files.addTopLevelItem(it)
        self.btn_find.setEnabled(bool(gone))
        self.btn_find.setText(f"Find missing files ({gone})…" if gone else "Find missing files…")

    def _file_item(self, st, state: str, tone: str) -> QTreeWidgetItem:
        it = QTreeWidgetItem([state, st.name, ", ".join(st.users)])
        it.setData(0, Qt.UserRole, st.path)
        it.setForeground(0, qcolor(self.ctx.theme[tone]))
        it.setToolTip(1, st.path)
        it.setToolTip(2, "\n".join(st.users))
        return it

    # ------------------------------------------------------------------ actions
    def _chosen_part(self) -> str:
        it = self.contents.currentItem() if self.contents.selectedItems() else None
        key = it.data(0, Qt.UserRole) if it is not None else ""
        return key if key and (key.startswith("tool:") or key.startswith("workflow:")) else ""

    def remove_chosen(self) -> None:
        key = self._chosen_part()
        if key.startswith("tool:"):
            self.remove_tool(key[5:])
        elif key.startswith("workflow:"):
            self.remove_workflow(int(key[9:]))

    def _contents_menu(self, pos) -> None:
        it = self.contents.itemAt(pos)
        key = it.data(0, Qt.UserRole) if it is not None else ""
        if not key or not (key.startswith("tool:") or key.startswith("workflow:")):
            return
        th = self.ctx.theme["text-2"]
        m = QMenu(self)
        if key.startswith("tool:"):
            tid = key[5:]
            m.addAction(icon("external", th, 16), "Open", lambda: self.ctx.open_tool(tid))
            m.addSeparator()
            m.addAction(icon("trash", th, 16), "Remove from project…", lambda: self.remove_tool(tid))
        else:
            n = int(key[9:])
            m.addAction(icon("external", th, 16), "Open", lambda: self.open_workflow(n))
            m.addSeparator()
            m.addAction(icon("trash", th, 16), "Remove from project…", lambda: self.remove_workflow(n))
        m.exec(self.contents.viewport().mapToGlobal(pos))

    def _workflow_doc(self, n: int) -> int:
        """The Workflows page's index of the project's n-th workflow (-1 when it is gone)."""
        page = self.session.win.workflows
        kept = page.project_docs()
        return page.docs.index(kept[n]) if 0 <= n < len(kept) else -1

    def open_workflow(self, n: int) -> None:
        i = self._workflow_doc(n)
        page = self.ctx.open_workflow()
        if i >= 0:
            page.show_doc(i)

    def remove_workflow(self, n: int, ask: bool = True) -> bool:
        """Take the project's n-th workflow out of it, after asking (always, from here)."""
        i = self._workflow_doc(n)
        if i < 0:
            return False
        page = self.session.win.workflows
        name = page.docs[i].name
        if not page.remove_doc(i, ask=ask, always_ask=True):
            return False
        self.fill_contents()
        self.ctx.toast(f"“{name}” is no longer in the project.", "success")
        return True

    def remove_tool(self, tid: str, ask: bool = True) -> None:
        page = self.session.win.pages.get(tid)
        name = self.ctx.registry.get(tid).name
        n = len(page.rows) if page is not None else 0
        if ask and n and QMessageBox.question(
                self, "Project", f"Remove {name} from the project? Its {n} file{'s' if n != 1 else ''} leave "
                f"{name}'s list (the files themselves stay where they are); its settings stay as the tool's last "
                f"ones.") != QMessageBox.Yes:
            return
        self.session.remove_tool(tid)
        self.fill_contents()
        self.ctx.toast(f"{name} is no longer in the project.", "success")

    def _open_recent(self, it) -> None:
        if it is not None and it.data(0, Qt.UserRole):
            self.session.open(it.data(0, Qt.UserRole))

    def _recent_menu(self, pos) -> None:
        it = self.recent.itemAt(pos)
        if it is None:
            return
        path = Path(it.data(0, Qt.UserRole))
        e = next((x for x in self.session.recent() if PJ.same_key(x["path"]) == PJ.same_key(str(path))), None)
        th = self.ctx.theme["text-2"]
        m = QMenu(self)
        m.addAction(icon("folder", th, 16), "Open", lambda: self.session.open(path)).setEnabled(path.is_file())
        pinned = bool(e and e["pinned"])
        m.addAction(icon("star", th, 16), "Unpin" if pinned else "Pin to the top",
                    lambda: self.session.pin_recent(path, not pinned))
        m.addAction(icon("folder", th, 16), "Show in folder", lambda: reveal(path)).setEnabled(path.is_file())
        m.addSeparator()
        m.addAction("Remove from the list", lambda: self.session.forget_recent(path))
        m.exec(self.recent.viewport().mapToGlobal(pos))

    def _open_part(self, it) -> None:
        key = it.data(0, Qt.UserRole) if it is not None else ""
        if key and key.startswith("tool:"):
            self.ctx.open_tool(key[5:])
        elif key and key.startswith("workflow:"):
            self.open_workflow(int(key[9:]))

    def _status(self, path: str):
        return next((s for s in self.statuses if s.path == path), None)

    def _locate(self, it) -> None:
        st = self._status(it.data(0, Qt.UserRole)) if it is not None else None
        if st is None or not st.missing or st.folder:
            return
        new, _ = QFileDialog.getOpenFileName(self, f"Locate {st.name}", "", "All files (*.*)")
        if not new:
            return
        others = [s.path for s in self.statuses if s.missing and not s.folder and s.path != st.path]
        mapping = {st.path: new}
        mapping.update(PJ.sibling_shift(st.path, new, others))
        self.session.relink(mapping)
        if len(mapping) > 1:
            self.ctx.toast(f"{len(mapping) - 1} more missing file{'s' if len(mapping) > 2 else ''} found beside it.",
                           "success")
        self.fill_contents()

    def _files_menu(self, pos) -> None:
        it = self.files.itemAt(pos)
        st = self._status(it.data(0, Qt.UserRole)) if it is not None else None
        if st is None:
            return
        th = self.ctx.theme["text-2"]
        m = QMenu(self)
        loc = m.addAction(icon("search", th, 16), "Locate…", lambda: self._locate(it))
        loc.setEnabled(st.missing and not st.folder)
        m.addAction(icon("folder", th, 16), "Show in folder", lambda: reveal(Path(st.found))).setEnabled(
            bool(st.found))
        m.exec(self.files.viewport().mapToGlobal(pos))

    def show_backups(self) -> None:
        if self.session.path is None:
            return
        backs = PJ.backups_for(self.session.path)
        if not backs:
            self.ctx.toast("No earlier versions yet: each save keeps the one before.", "")
            return
        dlg = BackupsDialog(self, backs)
        if dlg.exec() == QDialog.Accepted and dlg.chosen is not None:
            self.session.open_backup(dlg.chosen)

    def retheme(self, theme) -> None:
        self.refresh()


class BackupsDialog(QDialog):
    """The earlier versions of a project, newest first: one opens as an untitled copy."""

    def __init__(self, parent, backups: list):
        super().__init__(parent)
        self.chosen: Path | None = None
        self.backups = list(backups)
        self.setWindowTitle("Back-ups")
        self.resize(560, 360)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 16)
        lay.addWidget(label("project"))
        t = QLabel("Earlier versions")
        t.setFont(sans(20, 300))
        lay.addWidget(t)
        hint = QLabel("Each save keeps the version before it. One opens as an untitled copy: Save as… keeps it, "
                      "and the project file itself is not changed.")
        hint.setWordWrap(True)
        hint.setProperty("class", "muted")
        lay.addWidget(hint)
        self.table = QTreeWidget()
        self.table.setColumnCount(2)
        self.table.setHeaderLabels(["SAVED", "SIZE"])
        self.table.setRootIsDecorated(False)
        for b in self.backups:
            st = b.stat()
            it = QTreeWidgetItem([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime)),
                                  f"{max(1, st.st_size // 1024)} KB"])
            it.setFont(0, mono(11.5))
            self.table.addTopLevelItem(it)
        self.table.setColumnWidth(0, 220)
        self.table.itemActivated.connect(lambda *_: self._open())
        if self.backups:
            self.table.setCurrentItem(self.table.topLevelItem(0))
        lay.addWidget(self.table, 1)
        foot = QHBoxLayout()
        foot.addStretch(1)
        c = QPushButton("Close")
        c.setProperty("variant", "ghost")
        c.clicked.connect(self.reject)
        o = QPushButton("Open as a copy")
        o.setProperty("variant", "primary")
        o.clicked.connect(self._open)
        foot.addWidget(c)
        foot.addWidget(o)
        lay.addLayout(foot)

    def _open(self) -> None:
        it = self.table.currentItem()
        if it is not None:
            self.chosen = self.backups[self.table.indexOfTopLevelItem(it)]
            self.accept()
