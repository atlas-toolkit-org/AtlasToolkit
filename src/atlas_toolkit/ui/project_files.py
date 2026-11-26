"""
The files a project names that were not found (core/project.py): find them before the project opens, or open it
without them. Locate… points one file at its new place and finds the others that moved the same way; Search a
folder… looks for every one by name below a folder (a file of the same size wins). What is still missing opens as
Missing rows that do not run, and the Project page can locate them later.
"""
from __future__ import annotations

from pathlib import Path, PureWindowsPath

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
                               QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from ..core import project as PJ
from .theme import qcolor, sans
from .widgets.common import label


class MissingFilesDialog(QDialog):
    COLS = ["File", "Last seen in", "Used by", "Now"]

    def __init__(self, parent, items: list, sizes: dict | None = None, theme=None, title: str = "",
                 opening: bool = True):
        """`items`: the missing files (core/project.FileStatus); `sizes`: {path: size when saved}."""
        super().__init__(parent)
        self.items = list(items)
        self.sizes = dict(sizes or {})
        self.theme = theme
        self.mapping: dict[str, str] = {}
        self.setWindowTitle("Missing files")
        self.setModal(True)
        self.resize(860, 440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(10)
        lay.addWidget(label("project"))
        head = QLabel(title or "Some files were not found")
        head.setFont(sans(20, 300))
        lay.addWidget(head)
        intro = QLabel("These files are not where the project last saw them. Point to one and the files that moved "
                       "with it are found too, or search a folder for all of them. Tools and workflows do not run "
                       "files that are still missing.")
        intro.setWordWrap(True)
        intro.setProperty("class", "muted")
        lay.addWidget(intro)
        self.table = QTreeWidget()
        self.table.setColumnCount(len(self.COLS))
        self.table.setHeaderLabels([c.upper() for c in self.COLS])
        self.table.setRootIsDecorated(False)
        self.table.setUniformRowHeights(True)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setTextElideMode(Qt.ElideMiddle)
        self.table.itemDoubleClicked.connect(lambda *_: self.locate_selected())
        self.table.itemSelectionChanged.connect(self._sync)
        h = self.table.header()
        h.setStretchLastSection(True)
        for i, w in enumerate((180, 260, 200)):
            h.setSectionResizeMode(i, QHeaderView.Interactive)
            self.table.setColumnWidth(i, w)
        lay.addWidget(self.table, 1)
        tools = QHBoxLayout()
        self.btn_locate = QPushButton("Locate…")
        self.btn_locate.setToolTip("Point to where this file is now; the others that moved the same way are found too.")
        self.btn_locate.clicked.connect(self.locate_selected)
        self.btn_search = QPushButton("Search a folder…")
        self.btn_search.setToolTip("Look for every missing file by name in a folder and the folders inside it.")
        self.btn_search.clicked.connect(self.search_dialog)
        tools.addWidget(self.btn_locate)
        tools.addWidget(self.btn_search)
        tools.addStretch(1)
        lay.addLayout(tools)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        foot = QHBoxLayout()
        foot.addStretch(1)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setProperty("variant", "ghost")
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_ok = QPushButton("Open")
        self.btn_ok.setProperty("variant", "primary")
        self.btn_ok.clicked.connect(self.accept)
        self.opening = opening
        foot.addWidget(self.btn_cancel)
        foot.addWidget(self.btn_ok)
        lay.addLayout(foot)
        self._fill()
        if self.table.topLevelItemCount():
            self.table.setCurrentItem(self.table.topLevelItem(0))

    # ------------------------------------------------------------------ state
    def remaining(self) -> list[str]:
        """The files still missing (as the project names them)."""
        return [s.path for s in self.items if s.path not in self.mapping]

    def _fill(self) -> None:
        cur = self.table.currentItem()
        cur_key = cur.data(0, Qt.UserRole) if cur is not None else None
        self.table.clear()
        for s in self.items:
            found = self.mapping.get(s.path)
            folder = str((PureWindowsPath(s.path) if "\\" in s.path else Path(s.path)).parent)
            it = QTreeWidgetItem([s.name, folder, ", ".join(s.users), found or "missing"])
            it.setData(0, Qt.UserRole, s.path)
            it.setToolTip(0, s.path)
            it.setToolTip(2, "\n".join(s.users))
            it.setToolTip(3, found or "Not found yet.")
            if self.theme is not None:
                it.setForeground(3, qcolor(self.theme["success" if found else "danger"]))
            self.table.addTopLevelItem(it)
            if s.path == cur_key:
                self.table.setCurrentItem(it)
        left = self.remaining()
        n = len(self.items)
        if not left:
            self.summary.setText(f"All {n} file{'s' if n != 1 else ''} found.")
        else:
            users = sorted({u for s in self.items if s.path in left for u in s.users})
            self.summary.setText(f"{len(left)} of {n} still missing. "
                                 + ("Opening without them leaves them in the lists as Missing; " if self.opening
                                    else "They stay Missing; ")
                                 + f"these do not run them: {', '.join(users)}.")
        verb = "Open" if self.opening else "Done"
        self.btn_ok.setText(verb if not left else (f"{verb} without them" if self.opening else "Done"))
        self._sync()

    def _sync(self) -> None:
        it = self.table.currentItem()
        self.btn_locate.setEnabled(it is not None)
        self.btn_search.setEnabled(bool(self.remaining()))

    # ------------------------------------------------------------------ finding
    def apply(self, found: dict) -> int:
        """Take {path: where it is now}; how many files were newly found."""
        n = 0
        for old, new in found.items():
            if old in {s.path for s in self.items} and old not in self.mapping and new:
                self.mapping[old] = str(new)
                n += 1
        self._fill()
        return n

    def locate(self, old: str, new: str) -> int:
        """`old` is at `new`: the others that moved the same way are found too. How many were found in all."""
        found = {old: new}
        found.update(PJ.sibling_shift(old, new, [p for p in self.remaining() if p != old]))
        return self.apply(found)

    def locate_selected(self) -> None:
        it = self.table.currentItem()
        if it is None:
            return
        old = it.data(0, Qt.UserRole)
        ext = Path(PJ.base_name(old)).suffix
        start = self.mapping.get(old) or ""
        new, _ = QFileDialog.getOpenFileName(self, f"Locate {PJ.base_name(old)}", start,
                                             (f"{ext} files (*{ext});;" if ext else "") + "All files (*.*)")
        if not new:
            return
        n = self.locate(old, new)
        if n > 1:
            self.summary.setText(f"{n - 1} more found beside it. " + self.summary.text())

    def search(self, folder) -> int:
        wanted = {p: self.sizes.get(p) for p in self.remaining()}
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            found = PJ.search_folder(wanted, folder)
        finally:
            QGuiApplication.restoreOverrideCursor()
        return self.apply(found)

    def search_dialog(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Search for the missing files in")
        if not folder:
            return
        n = self.search(folder)
        if not n:
            self.summary.setText(f"None of them was found in {folder}. " + self.summary.text())
