"""
The Library page: the top bar's Library tab (after Workflows), the browser at full size. Files dropped anywhere on
it go to My assets; "Open in…" hands the chosen files to a tool or the workflow.
"""
from __future__ import annotations

from PySide6.QtWidgets import QVBoxLayout, QWidget

from .browser import LibraryBrowser


class LibraryPage(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("libraryPage")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.browser = LibraryBrowser(ctx, "page", accept=None, multiple=True, parent=self,
                                      state_key="library_view")
        lay.addWidget(self.browser)
        self.browser.hub.changed.connect(self._status)
        self.browser.hub.asset_changed.connect(lambda _aid: self._status())

    def _status(self) -> None:
        if self.isVisible() and callable(getattr(self.ctx, "status", None)):
            self.ctx.status(self.status_text())

    # what the shell asks of a page
    def add_paths(self, paths: list) -> None:
        self.browser.add_paths(paths)

    def pick_files(self) -> None:                      # Ctrl+O
        self.browser.add_files()

    def status_text(self) -> str:
        n = len(self.browser.hub.lib.assets)
        gone = len(self.browser.hub.missing())
        text = f"Library: {n} asset{'s' if n != 1 else ''} of yours"
        return text + (f", {gone} missing." if gone else ".")

    def shown(self) -> None:
        """The tab was opened: look at the files again (they may have moved meanwhile)."""
        self.browser.check_assets()

    def retheme(self, theme) -> None:
        self.browser.retheme(theme)

    def leaving(self) -> None:
        self.browser.save_state()

    def hideEvent(self, e):                              # another tab: remember where the Library was
        self.leaving()
        super().hideEvent(e)
