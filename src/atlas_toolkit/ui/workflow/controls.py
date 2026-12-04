"""
The Workflows page's controls (Check, Run, New variation, Cancel, Open folder), apart from the step settings.

    RunControls     the tinted panel under the inspector: a title row (badge, fold, detach) over the buttons.
                    Folded, it is one line that keeps the next thing to do (Check, Run or Cancel) at hand.
    ControlsWindow  a small window of its own the panel moves into, so the step settings get the inspector's whole
                    height; it stays above Atlas, shows only with the Workflows page, and docks back when closed.

The buttons are the page's own (`page.btn_run` and the rest): the page's _update_controls sets them wherever the panel
is, and sync() then mirrors the bright one onto the folded line. Remembered: workflow_controls_collapsed,
workflow_controls_detached and workflow_controls_geometry (the window's place).
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..theme import icon
from ..widgets.common import apply_icon, badge, hint, icon_button, label, set_variant

COLLAPSED = "workflow_controls_collapsed"
DETACHED = "workflow_controls_detached"
GEOMETRY = "workflow_controls_geometry"


class RunControls(QFrame):
    """The panel. Its widgets are made here and handed to the page under their old names."""
    fold_toggled = Signal()
    detach_toggled = Signal()

    def __init__(self, page):
        super().__init__(objectName="runPanel")
        self.page = page
        theme = page.theme
        self.collapsed = False
        self.detached = False
        al = QVBoxLayout(self)
        self._lay = al
        al.setSpacing(8)
        tr = QHBoxLayout()
        tr.setSpacing(7)
        self.run_icon = QLabel()
        self.run_icon.setPixmap(icon("pipeline", theme["accent-text"], 15).pixmap(15, 15))
        tr.addWidget(self.run_icon)
        self.title = label("workflow controls")
        self.title.setObjectName("runTitle")
        tr.addWidget(self.title)
        tr.addStretch(1)
        self.run_badge = badge("not checked")
        tr.addWidget(self.run_badge)
        # folded: the next thing to do, on the title row
        self.btn_quick = QPushButton("Check")
        self.btn_quick.setObjectName("runQuick")
        self.btn_quick.setCursor(Qt.PointingHandCursor)
        self.btn_quick.clicked.connect(self._quick)
        self.btn_quick.hide()
        tr.addWidget(self.btn_quick)
        self.btn_fold = icon_button("down", "", theme, size=15)
        self.btn_fold.clicked.connect(self.fold_toggled)
        tr.addWidget(self.btn_fold)
        self.btn_detach = icon_button("external", "", theme, size=15)
        self.btn_detach.clicked.connect(self.detach_toggled)
        tr.addWidget(self.btn_detach)
        al.addLayout(tr)

        self.body = QWidget()
        self.body.setObjectName("transparent")
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(8)
        self.run_note = hint("")
        self.run_note.setWordWrap(True)
        bl.addWidget(self.run_note)
        r1 = QHBoxLayout()
        r1.setSpacing(6)
        self.btn_check = QPushButton("Check")
        self.btn_check.setToolTip("Look for anything that would stop the workflow, before running it.")
        self.btn_check.setCursor(Qt.PointingHandCursor)
        r1.addWidget(self.btn_check, 1)
        self.btn_run = QPushButton("Run")
        self.btn_run.setCursor(Qt.PointingHandCursor)
        r1.addWidget(self.btn_run, 2)
        bl.addLayout(r1)
        self.btn_vary = QPushButton("New variation")
        self.btn_vary.setIcon(icon("dice", theme["text-2"], 16))
        self.btn_vary.setCursor(Qt.PointingHandCursor)
        bl.addWidget(self.btn_vary)
        r2 = QHBoxLayout()
        r2.setSpacing(6)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setProperty("variant", "danger")
        self.btn_open = QPushButton("Open folder")
        r2.addWidget(self.btn_cancel, 1)
        r2.addWidget(self.btn_open, 1)
        bl.addLayout(r2)
        al.addWidget(self.body)
        self._apply()

    # ------------------------------------------------------------------ state
    def set_collapsed(self, on: bool) -> None:
        self.collapsed = bool(on)
        self._apply()

    def set_detached(self, on: bool) -> None:
        self.detached = bool(on)
        self._apply()

    def _apply(self) -> None:
        self.body.setVisible(not self.collapsed)
        self.btn_quick.setVisible(self.collapsed)
        # folded, one line: the icon, the state and the next thing to do; in its window, the title bar names it
        self.title.setVisible(not (self.collapsed or self.detached))
        self.setToolTip("Workflow controls" if self.collapsed else "")
        self.setProperty("collapsed", "true" if self.collapsed else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self._lay.setContentsMargins(*((14, 8, 10, 8) if self.collapsed else (20, 12, 20, 18)))
        apply_icon(self.btn_fold, self.page.theme, "up" if self.collapsed else "down")
        self.btn_fold.setToolTip("Show the workflow controls in full" if self.collapsed else
                                 "Fold the workflow controls to one line, for more room for the step settings")
        apply_icon(self.btn_detach, self.page.theme, "dock" if self.detached else "external")
        self.btn_detach.setToolTip("Put the controls back under the step settings (Ctrl+Shift+D)" if self.detached
                                   else "Move the controls to a small window of their own, so the step settings get "
                                        "the whole height (Ctrl+Shift+D)")
        self.sync()

    def target(self) -> QPushButton:
        """The button the folded line stands for: Cancel while this workflow runs, else the bright one."""
        if not self.btn_cancel.isHidden():
            return self.btn_cancel
        if self.btn_run.property("variant") == "primary":
            return self.btn_run
        return self.btn_check

    def sync(self) -> None:
        """Mirror the bright button onto the folded line (text, look, enabled, tip)."""
        b = self.target()
        self.btn_quick.setText(b.text())
        self.btn_quick.setEnabled(b.isEnabled())
        self.btn_quick.setToolTip(b.toolTip())
        set_variant(self.btn_quick, b.property("variant") or "")

    def _quick(self) -> None:
        b = self.target()
        if b.isEnabled():
            b.click()

    def retheme(self, theme) -> None:
        self.run_icon.setPixmap(icon("pipeline", theme["accent-text"], 15).pixmap(15, 15))
        self.btn_vary.setIcon(icon("dice", theme["text-2"], 16))
        self._apply()


class ControlsWindow(QWidget):
    """The controls' own small window. Closing it docks them back."""
    closed = Signal()
    moved = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent, Qt.Tool | Qt.CustomizeWindowHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)
        self.setObjectName("runWindow")
        self.setAttribute(Qt.WA_StyledBackground, True)   # the inspector's colour under the panel's tint
        self.setWindowTitle("Workflow controls")
        self.setMinimumWidth(280)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self._lay = lay
        self._timer = QTimer(self, singleShot=True, interval=300, timeout=self.moved.emit)

    def hold(self, panel: QWidget) -> None:
        self._lay.addWidget(panel)
        panel.show()
        self.fit_height()

    def fit_height(self) -> None:
        """As tall as the panel needs (it folds to one line); the width is the user's."""
        lay = self.layout()
        lay.activate()
        h = lay.totalHeightForWidth(self.width()) if lay.hasHeightForWidth() else lay.sizeHint().height()
        if h > 0 and h != self.height():
            self.setFixedHeight(h)

    def place(self, saved: str, beside: QWidget) -> None:
        """Where it was, if that is still on a screen; else at the bottom right of the main window."""
        ok = False
        if saved:
            try:
                ok = self.restoreGeometry(bytes.fromhex(saved))
            except ValueError:
                ok = False
        self.fit_height()
        if ok and on_screen(self.frameGeometry()):
            return
        self.resize(max(self.width(), 320), self.height())
        g = beside.frameGeometry() if beside is not None else QRect(0, 0, 1280, 800)
        x, y = g.right() - self.width() - 40, g.bottom() - self.height() - 70
        screen = QGuiApplication.screenAt(g.center()) or QGuiApplication.primaryScreen()
        if screen is not None:                 # a main window larger than its screen: keep this one on it
            a = screen.availableGeometry()
            x = max(a.left(), min(x, a.right() - self.width()))
            y = max(a.top() + 30, min(y, a.bottom() - self.height()))
        self.move(QPoint(x, y))

    def closeEvent(self, e):
        super().closeEvent(e)
        if e.spontaneous():                    # the user closed it: dock the controls back
            self.closed.emit()

    def moveEvent(self, e):
        super().moveEvent(e)
        self._timer.start()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._timer.start()
        if e.size().width() != e.oldSize().width():     # the note wraps anew
            QTimer.singleShot(0, self.fit_height)


def on_screen(r: QRect) -> bool:
    """At least the title bar's middle is on some screen, so the window can be grabbed."""
    p = QPoint(r.center().x(), r.top() + 12)
    return QGuiApplication.screenAt(p) is not None
