"""
The strip a portable copy shows under the top bar when something needs saying (core/portable.py decides what): it cannot
save, its files are mixed, or a move broke something. An installed copy never shows it.

The checks run on a worker thread after the window is up, so a slow USB drive never delays the start; the answer comes
back through a signal. Closing the strip hides it until the next start; what a move broke is said once per move.
"""
from __future__ import annotations

import html
import threading

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton
from shiboken6 import isValid

from ..core import portable
from ..core.paths import portable_root
from .widgets.common import apply_icon, icon_button

START_DELAY_MS = 1200


class PortableBar(QFrame):
    checked = Signal(object)                 # the notices, from the worker thread

    def __init__(self, ctx, open_components):
        super().__init__(objectName="portablebar")
        self.ctx = ctx
        self.kinds: list[str] = []
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 8, 12, 8)
        lay.setSpacing(8)
        self.text = QLabel(objectName="portabletext")
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.RichText)
        lay.addWidget(self.text, 1)
        self.btn_components = QPushButton("Setup › Components")
        self.btn_components.setCursor(Qt.PointingHandCursor)
        self.btn_components.clicked.connect(lambda: open_components())
        lay.addWidget(self.btn_components)
        self.btn_close = icon_button("close", "Hide until the next start", ctx.theme, size=14)
        self.btn_close.clicked.connect(self.hide)
        lay.addWidget(self.btn_close)
        self.checked.connect(self.show_notices)
        self.hide()

    def retheme(self, theme) -> None:
        apply_icon(self.btn_close, theme)

    def start(self, delay_ms: int = START_DELAY_MS) -> None:
        if portable_root() is not None:
            QTimer.singleShot(delay_ms, lambda: isValid(self) and self.check())

    def check(self) -> None:
        def work():
            found = portable.notices(self.ctx.settings)
            if isValid(self):
                self.checked.emit(found)

        threading.Thread(target=work, daemon=True, name="atlas-portable-check").start()

    def show_notices(self, found) -> None:
        self.kinds = [n.kind for n in found]
        said = [n.text.partition(". ") for n in found]
        self.text.setText("<br>".join(f"<b>{html.escape(first + dot)}</b>{html.escape(rest)}" for first, dot, rest in said))
        self.btn_components.setVisible(any(n.kind == "moved" and "Setup › Components" in n.text for n in found))
        self.setVisible(bool(found))
        if "moved" in self.kinds:
            self.ctx.refresh_runtimes()      # a repaired environment, or a program that is no longer there
