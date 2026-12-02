"""The input queue: one row per file with its status and the tool's key numbers, and a drop zone when empty.

Each row has a tick box: only ticked files run (a new file comes ticked). The header's box ticks all or none and shows
a part ticked; right-click (the page's menu, through tick_actions) ticks the selected rows; Space toggles them. The
ticks last for the session (they are not saved in projects)."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QAbstractItemView, QCheckBox, QHeaderView, QLabel, QTreeWidget, QTreeWidgetItem

from ..theme import mono, qcolor
from .common import repolish

STATUS_TONES = {"accent": "accent-text", "muted": "text-2", "busy": "highlight", "success": "success",
                "warning": "warning", "danger": "danger", "dim": "text-3"}


def run_label(verb: str, n: int, total: int) -> str:
    """The Run button's words: "Run · 5 files", or "Run · 2 / 5 files" when only some of them are ticked."""
    if not total:
        return verb
    if n == total:
        return f"{verb}  ·  {n} file{'s' if n != 1 else ''}"
    return f"{verb}  ·  {n} / {total} files"


HEAD_PAD = "      "                          # room for the header's tick box before FILE
TICK = Qt.UserRole + 1                       # the tick a row had last (to tell a tick from other changes)


class FileQueue(QTreeWidget):
    ticks_changed = Signal()                 # a row was ticked or unticked (by hand, the header, the menu or Space)

    def __init__(self, theme, columns: list[tuple[str, str]], drop_text: str):
        super().__init__()
        self.theme = theme
        self.columns = columns                      # [(stat key, header)]
        heads = ["File", "Status"] + [h for _, h in columns]
        self.setColumnCount(len(heads))
        self.setHeaderLabels([HEAD_PAD + heads[0].upper()] + [h.upper() for h in heads[1:]])
        self.setRootIsDecorated(False)
        self.setUniformRowHeights(True)
        self.setTextElideMode(Qt.ElideMiddle)     # keep the -v2 / A3 endings of long names visible
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.setAllColumnsShowFocus(True)
        h = self.header()
        h.setStretchLastSection(False)
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        h.setMinimumSectionSize(60)
        h.setSectionResizeMode(1, QHeaderView.Interactive)
        self.setColumnWidth(1, 88)
        for i in range(2, len(heads)):
            h.setSectionResizeMode(i, QHeaderView.Interactive)
            self.setColumnWidth(i, 84)
        self.drop = QLabel(drop_text, self.viewport())
        self.drop.setObjectName("drop")
        self.drop.setAlignment(Qt.AlignCenter)
        self.drop.setWordWrap(True)
        if "<a " in drop_text:                     # a link in the empty queue (the model catalogue): clickable
            self.drop.setTextFormat(Qt.RichText)
            self.drop.setTextInteractionFlags(Qt.LinksAccessibleByMouse)
        self.tick_all = QCheckBox(self.header())
        self.tick_all.setObjectName("tickAll")
        self.tick_all.setTristate(True)
        self.tick_all.setToolTip("Tick every file, or none: only ticked files run.")
        self.tick_all.setCursor(Qt.PointingHandCursor)
        self.tick_all.clicked.connect(self._header_clicked)
        self.tick_all.hide()
        self._quiet = False
        self.itemChanged.connect(self._item_changed)
        self.header().sectionResized.connect(lambda *_: self._place_tick_all())
        self.model().rowsRemoved.connect(lambda *_: self._sync_tick_all())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.drop.setGeometry(self.viewport().rect().adjusted(14, 14, -14, -14))
        self._place_tick_all()

    # ------------------------------------------------------------------ ticks
    def _place_tick_all(self) -> None:
        h = self.header()
        sz = self.tick_all.sizeHint()
        self.tick_all.setGeometry(h.sectionViewportPosition(0) + 6, max(0, (h.height() - sz.height()) // 2),
                                  sz.width(), sz.height())

    def _rows(self) -> list:
        return [self.topLevelItem(i) for i in range(self.topLevelItemCount())]

    def _item_changed(self, it, column: int) -> None:
        if column != 0 or self._quiet:
            return
        now = it.checkState(0) == Qt.Checked
        if it.data(0, TICK) != now:
            it.setData(0, TICK, now)
            self._sync_tick_all()
            self.ticks_changed.emit()

    def _sync_tick_all(self) -> None:
        rows = self._rows()
        on = sum(1 for it in rows if it.checkState(0) == Qt.Checked)
        self.tick_all.setVisible(bool(rows))
        self.tick_all.blockSignals(True)
        self.tick_all.setCheckState(Qt.Checked if rows and on == len(rows) else
                                    Qt.PartiallyChecked if on else Qt.Unchecked)
        self.tick_all.blockSignals(False)
        self._place_tick_all()

    def _header_clicked(self) -> None:
        rows = self._rows()
        every = all(it.checkState(0) == Qt.Checked for it in rows)
        self.set_ticked([it.data(0, Qt.UserRole) for it in rows], not every)

    def is_ticked(self, key: str) -> bool:
        it = self._item(key)
        return it is None or it.checkState(0) == Qt.Checked

    def ticked_keys(self) -> list[str]:
        return [it.data(0, Qt.UserRole) for it in self._rows() if it.checkState(0) == Qt.Checked]

    def unticked_keys(self) -> set:
        return {it.data(0, Qt.UserRole) for it in self._rows() if it.checkState(0) != Qt.Checked}

    def set_ticked(self, keys, on: bool, only: bool = False) -> None:
        """Tick (or untick) the rows of `keys`; with `only`, the others get the opposite."""
        keys = set(keys)
        changed = False
        self._quiet = True
        try:
            for it in self._rows():
                k = it.data(0, Qt.UserRole)
                if k in keys:
                    want = on
                elif only:
                    want = not on
                else:
                    continue
                if (it.checkState(0) == Qt.Checked) != want:
                    it.setCheckState(0, Qt.Checked if want else Qt.Unchecked)
                    it.setData(0, TICK, want)
                    changed = True
        finally:
            self._quiet = False
        self._sync_tick_all()
        if changed:
            self.ticks_changed.emit()

    def tick_actions(self, menu, theme=None) -> None:
        """The selected rows' tick actions, for a page's right-click menu."""
        sel = self.selected_keys()
        if not sel:
            return
        n = len(sel)
        what = "this file" if n == 1 else f"the {n} selected files"
        menu.addAction(f"Tick only {what}", lambda: self.set_ticked(sel, True, only=True))
        menu.addAction(f"Tick {what}", lambda: self.set_ticked(sel, True)).setEnabled(
            any(not self.is_ticked(k) for k in sel))
        menu.addAction(f"Untick {what}", lambda: self.set_ticked(sel, False)).setEnabled(
            any(self.is_ticked(k) for k in sel))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Space and self.selectedItems() and not e.modifiers():
            sel = self.selected_keys()               # all selected rows: tick them, or untick when all are ticked
            self.set_ticked(sel, not all(self.is_ticked(k) for k in sel))
            return
        super().keyPressEvent(e)

    def _item(self, key: str):
        return next((it for it in self._rows() if it.data(0, Qt.UserRole) == key), None)


    def set_drop_active(self, on: bool) -> None:
        self.drop.setProperty("active", "true" if on else "false")
        repolish(self.drop)

    def set_header_labels(self, labels: dict) -> None:
        heads = ["File", "Status"] + [labels.get(k, h) for k, h in self.columns]
        self.setHeaderLabels([HEAD_PAD + heads[0].upper()] + [x.upper() for x in heads[1:]])

    def add_row(self, key: str, name: str, ticked: bool = True) -> QTreeWidgetItem:
        it = QTreeWidgetItem([name, ""] + [""] * len(self.columns))
        it.setData(0, Qt.UserRole, key)
        it.setToolTip(0, key + "\nTicked files run; untick it to leave it out of the next run.")
        it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
        it.setCheckState(0, Qt.Checked if ticked else Qt.Unchecked)
        it.setData(0, TICK, ticked)
        f = mono(11.5)
        for c in range(2, 2 + len(self.columns)):
            it.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
            it.setFont(c, f)
        it.setFont(1, mono(11))
        self._quiet = True
        try:
            self.addTopLevelItem(it)
        finally:
            self._quiet = False
        self._sync_tick_all()
        return it

    def set_status(self, it: QTreeWidgetItem, text: str, tone: str = "muted", tip: str = "") -> None:
        it.setText(1, text)
        it.setForeground(1, qcolor(self.theme[STATUS_TONES.get(tone, "text-2")]))
        it.setToolTip(1, tip)

    def set_cells(self, it: QTreeWidgetItem, result) -> None:
        for i, (key, _h) in enumerate(self.columns):
            st = result.stat(key) if result is not None else None
            c = 2 + i
            if st is None:
                it.setText(c, "")
                continue
            it.setText(c, st.display())
            it.setForeground(c, qcolor(self.theme[{"warning": "warning", "danger": "danger",
                                                   "success": "success"}.get(st.tone, "text")]))

    def clear_cells(self, it: QTreeWidgetItem) -> None:
        for c in range(2, 2 + len(self.columns)):
            it.setText(c, "")

    def keys(self) -> list[str]:
        return [self.topLevelItem(i).data(0, Qt.UserRole) for i in range(self.topLevelItemCount())]

    def selected_keys(self) -> list[str]:
        return [it.data(0, Qt.UserRole) for it in self.selectedItems()]

    def retheme(self, theme) -> None:
        self.theme = theme

    @staticmethod
    def color(theme, tone: str) -> QColor:
        return qcolor(theme[STATUS_TONES.get(tone, "text-2")])
