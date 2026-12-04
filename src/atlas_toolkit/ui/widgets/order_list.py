"""
A short list whose order the person sets: one row per entry (a drag handle, its name and a quiet hint such as how many
tools it holds), dragged into place or moved with the buttons beside it (Move up, Move down, To the top) or with
Alt+Up / Alt+Down on the selected row. The selection stays on the moved row; every change emits reordered(ids).

Used by Setup › General › Tool groups; it knows nothing of tools, so any later ordering option can use it. Colours come
from the theme's tokens (retheme), and the drop indicator is drawn in the accent.
"""
from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QHBoxLayout, QListWidget, QListWidgetItem, QPushButton, QStyle,
                               QStyledItemDelegate, QStyleOptionViewItem, QVBoxLayout, QWidget)

from ..theme import icon, mono, qcolor, sans
from .common import apply_icon, icon_button

ROW_H = 38
ID = Qt.UserRole
HINT = Qt.UserRole + 1


class _RowDelegate(QStyledItemDelegate):
    """Handle, name and hint; the background (hover, selection) is the style's."""

    def __init__(self, owner: "OrderList"):
        super().__init__(owner)
        self.owner = owner

    def sizeHint(self, opt, idx):
        return QSize(super().sizeHint(opt, idx).width(), ROW_H)

    def paint(self, p: QPainter, opt, idx):
        th = self.owner.theme
        base = QStyleOptionViewItem(opt)
        self.initStyleOption(base, idx)
        base.text = ""
        widget = opt.widget
        (widget.style() if widget else QApplication.style()).drawControl(QStyle.CE_ItemViewItem, base, p, widget)
        on = bool(opt.state & QStyle.State_Enabled)
        r = opt.rect.adjusted(12, 0, -14, 0)
        p.save()
        icon("menu", th["text-3" if on else "text-4"], 16).paint(p, QRect(r.left(), r.center().y() - 8, 16, 16))
        hint = idx.data(HINT) or ""
        p.setFont(mono(10.5))
        hw = p.fontMetrics().horizontalAdvance(hint)
        p.setPen(qcolor(th["text-3" if on else "text-4"]))
        p.drawText(QRect(r.right() - hw, r.top(), hw, r.height()), Qt.AlignVCenter, hint)
        p.setFont(sans(13, 500))
        p.setPen(qcolor(th["text" if on else "text-4"]))
        text = QRect(r.left() + 28, r.top(), r.width() - hw - 40, r.height())
        p.drawText(text, Qt.AlignVCenter, p.fontMetrics().elidedText(idx.data(Qt.DisplayRole) or "",
                                                                     Qt.ElideRight, text.width()))
        p.restore()


class OrderList(QListWidget):
    reordered = Signal(list)          # the ids, in their new order

    def __init__(self, theme, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("orderList")
        self.theme = theme
        self.setItemDelegate(_RowDelegate(self))
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDropIndicatorShown(False)                     # ours, in the accent (paintEvent)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setCursor(Qt.OpenHandCursor)
        self._drop_y: int | None = None
        self._buttons: dict[str, QWidget] = {}
        self.currentRowChanged.connect(lambda _r: self._sync_buttons())

    # ------------------------------------------------------------------ content
    def set_items(self, items: list[tuple[str, str, str]]) -> None:
        """(id, name, hint) rows, in order. The selection stays on the same id when it is still there."""
        keep = self.current_id()
        self.blockSignals(True)
        self.clear()
        for key, name, hint in items:
            it = QListWidgetItem(name)
            it.setData(ID, key)
            it.setData(HINT, hint)
            it.setToolTip(f"{name}: drag it, or select it and use the arrows beside the list (Alt+Up, Alt+Down)")
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled)
            self.addItem(it)
        self.blockSignals(False)
        ids = self.ids()
        self.setCurrentRow(ids.index(keep) if keep in ids else -1)
        self.setFixedHeight(ROW_H * max(1, self.count()) + 2 * self.frameWidth() + 6)
        self._sync_buttons()

    def ids(self) -> list[str]:
        return [self.item(i).data(ID) for i in range(self.count())]

    def current_id(self) -> str | None:
        it = self.currentItem()
        return it.data(ID) if it is not None else None

    # ------------------------------------------------------------------ moving
    def move_row(self, src: int, dst: int) -> bool:
        """Move row `src` to row `dst` (counted after taking it out), keep it selected, emit reordered."""
        dst = max(0, min(dst, self.count() - 1))
        if not 0 <= src < self.count() or src == dst:
            return False
        it = self.takeItem(src)
        self.insertItem(dst, it)
        self.setCurrentRow(dst)
        self.reordered.emit(self.ids())
        self._sync_buttons()
        return True

    def move_current(self, step: int) -> bool:
        row = self.currentRow()
        return row >= 0 and self.move_row(row, row + step)

    def move_to_top(self) -> bool:
        row = self.currentRow()
        return row > 0 and self.move_row(row, 0)

    def keyPressEvent(self, e):
        if e.modifiers() & Qt.AltModifier and e.key() in (Qt.Key_Up, Qt.Key_Down):
            self.move_current(-1 if e.key() == Qt.Key_Up else 1)
            e.accept()
            return
        super().keyPressEvent(e)

    # ------------------------------------------------------------------ drag and drop
    def _drop_row(self, pos) -> tuple[int, int]:
        """(row the dragged entry lands at, y of the line that shows it) for a point in the viewport."""
        idx = self.indexAt(pos)
        if idx.isValid():
            r = self.visualRect(idx)
            below = pos.y() >= r.center().y()
            return idx.row() + below, (r.bottom() + 1 if below else r.top())
        if self.count() and pos.y() < self.visualRect(self.model().index(0, 0)).top():
            return 0, self.visualRect(self.model().index(0, 0)).top()
        last = self.visualRect(self.model().index(max(0, self.count() - 1), 0))
        return self.count(), last.bottom() + 1

    def dragMoveEvent(self, e):
        super().dragMoveEvent(e)
        if e.source() is self:
            e.setDropAction(Qt.MoveAction)
            e.accept()
            self._drop_y = self._drop_row(e.position().toPoint())[1]
            self.viewport().update()

    def dragLeaveEvent(self, e):
        super().dragLeaveEvent(e)
        self._drop_y = None
        self.viewport().update()

    def dropEvent(self, e):
        """The move is ours (move_row), so the view never removes or duplicates a row on its own."""
        self._drop_y = None
        self.viewport().update()
        src = self.currentRow()
        if e.source() is not self or src < 0:
            e.ignore()
            return
        row, _y = self._drop_row(e.position().toPoint())
        self.move_row(src, row - 1 if row > src else row)
        e.setDropAction(Qt.IgnoreAction)
        e.accept()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self._drop_y is not None:
            p = QPainter(self.viewport())
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(qcolor(self.theme["accent"]), 2, Qt.SolidLine, Qt.RoundCap))
            y = max(1, min(self._drop_y, self.viewport().height() - 1))
            p.drawLine(8, y, self.viewport().width() - 8, y)
            p.end()

    # ------------------------------------------------------------------ the buttons beside it
    def controls(self) -> QWidget:
        """Move up, Move down and To the top, in a column, enabled as the selection allows."""
        box = QWidget(objectName="transparent")
        col = QVBoxLayout(box)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        up = icon_button("up", "Move up  (Alt+Up)", size=16)
        down = icon_button("down", "Move down  (Alt+Down)", size=16)
        top = QPushButton("To the top")
        top.setProperty("variant", "ghost")
        top.setToolTip("Put the selected group first")
        up.clicked.connect(lambda: self.move_current(-1))
        down.clicked.connect(lambda: self.move_current(1))
        top.clicked.connect(self.move_to_top)
        arrows = QHBoxLayout()
        arrows.setSpacing(2)
        arrows.addWidget(up)
        arrows.addWidget(down)
        arrows.addStretch(1)
        col.addLayout(arrows)
        col.addWidget(top)
        col.addStretch(1)
        self._buttons = {"up": up, "down": down, "top": top}
        self.retheme(self.theme)
        return box

    def _sync_buttons(self) -> None:
        if not self._buttons:
            return
        row, on = self.currentRow(), self.isEnabled()
        self._buttons["up"].setEnabled(on and row > 0)
        self._buttons["top"].setEnabled(on and row > 0)
        self._buttons["down"].setEnabled(on and 0 <= row < self.count() - 1)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == e.Type.EnabledChange:
            self._sync_buttons()

    def retheme(self, theme) -> None:
        self.theme = theme
        for b in self._buttons.values():
            apply_icon(b, theme)
        self.viewport().update()
