"""
The Library as a picker window: what a tool's Inputs, a file setting, a workflow's inputs or a fixed-input step opens
to choose files from the Library (ui/library/browser.py does the work).

    paths = pick_assets(parent, tool.inputs, multiple=True, ctx=ctx)   # [] when cancelled

`accept` is a tool's Inputs (its extensions and asset types), a tuple of extensions, or None for anything. A caller
that takes 3D models sees both sections; any other sees only My assets.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QVBoxLayout

from ..theme import icon
from .browser import LibraryBrowser


class LibraryDialog(QDialog):
    def __init__(self, ctx, parent=None, accept=None, multiple: bool = True, title: str = ""):
        super().__init__(parent)
        self.ctx = ctx
        self.paths: list[str] = []
        self.setObjectName("catalogueDialog")
        self.setWindowTitle(title or "Library")
        self.setWindowIcon(icon("catalogue", ctx.theme["highlight"], 32))
        self.setWindowFlags(Qt.Window | Qt.WindowTitleHint | Qt.WindowSystemMenuHint | Qt.WindowMinMaxButtonsHint
                            | Qt.WindowCloseButtonHint)
        self.setSizeGripEnabled(True)
        self.setMinimumSize(860, 560)
        self.browser = LibraryBrowser(ctx, "picker", accept=accept, multiple=multiple, parent=self)
        w, h = self.browser.view_state.get("window", (1180, 760))
        self.resize(int(w), int(h))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.browser)
        self.browser.used.connect(self._used)
        self.browser.cancelled.connect(self.reject)

    def _used(self, paths: list) -> None:
        self.paths = list(paths)
        self._remember()
        self.accept()

    def _remember(self) -> None:
        self.browser.view_state["window"] = [self.width(), self.height()]
        self.browser.save_state()

    def done(self, r: int) -> None:
        self.browser.stop()                      # closing while fetching: stop, then close
        if r != QDialog.Accepted:
            self._remember()
        super().done(r)


def pick_assets(parent=None, accept=None, multiple: bool = True, ctx=None, title: str = "") -> list[str]:
    """Open the Library to choose files; their paths once they are on this computer ([] when cancelled)."""
    if ctx is None:
        from .. import catalogue
        ctx = catalogue.APP_CONTEXT
    if ctx is None:
        return []
    dlg = LibraryDialog(ctx, parent, accept=accept, multiple=multiple, title=title)
    return dlg.paths if dlg.exec() == QDialog.Accepted else []
