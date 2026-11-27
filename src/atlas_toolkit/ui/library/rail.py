"""
The Library browser's left rail: two sections that fold (ATLAS CATALOGUE, MY ASSETS) and, under All assets, the
tree of Library folders.

    ATLAS CATALOGUE              (click the heading to fold it)
        All models · categories · Recently used
    MY ASSETS
        All assets               the top level; Library folders below it, nested
            Terrain
                Alps
        Favourites · Recently used · Missing
        New folder…

Cards dragged from the grid (ASSET_MIME), folders dragged inside the rail (FOLDER_MIME) and files dragged from the
system land on a folder or on All assets (the top level); the browser is told by signals and does the work, then
the rail is rebuilt (`set_folders`). The drag itself never moves rail rows.
"""
from __future__ import annotations

from PySide6.QtCore import QMimeData, QSize, Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QFrame, QTreeWidget, QTreeWidgetItem

from ..theme import icon, label_font, sans

ASSET_MIME = "application/x-atlas-library-assets"     # asset ids, one per line
FOLDER_MIME = "application/x-atlas-library-folder"    # a folder id
HEAD = "__head__"
CAT_HEAD, MINE_HEAD = "head:catalogue", "head:mine"
FOLDER = "mine:folder:"
NEW_FOLDER = "mine:new-folder"
ROLE_KEY = Qt.UserRole


def folder_key(fid: str) -> str:
    return FOLDER + fid if fid else "mine:all"


def folder_of(key) -> str | None:
    """The folder id a rail key stands for: "" for All assets (the top level), None when it is no folder."""
    key = str(key or "")
    if key == "mine:all":
        return ""
    if key.startswith(FOLDER):
        return key[len(FOLDER):]
    return None


class Rail(QTreeWidget):
    assets_dropped = Signal(list, str)       # asset ids, folder id ("" : the top level)
    folder_dropped = Signal(str, str)        # folder id, its new parent
    files_dropped = Signal(list, str)        # paths from the system, folder id

    def __init__(self, theme):
        super().__init__(objectName="catalogueRail")
        self.theme = theme
        self.items: dict = {}
        self.setHeaderHidden(True)
        self.setColumnCount(1)
        self.setRootIsDecorated(False)
        self.setIndentation(14)
        self.setIconSize(QSize(20, 20))
        self.setMinimumWidth(228)
        self.setFrameShape(QFrame.NoFrame)
        self.setFont(sans(13))
        self.setUniformRowHeights(False)
        self.setExpandsOnDoubleClick(False)
        self.setEditTriggers(QAbstractItemView.EditKeyPressed)        # F2 renames a folder
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.CopyAction)
        self.itemClicked.connect(self._clicked)
        self.itemExpanded.connect(lambda it: self._arrow(it))
        self.itemCollapsed.connect(lambda it: self._arrow(it))

    # ------------------------------------------------------------------ building
    def head(self, key: str, text: str) -> QTreeWidgetItem:
        it = QTreeWidgetItem([text])
        it.setFlags(Qt.ItemIsEnabled)                              # not selectable: a click folds it
        it.setFont(0, label_font(10))
        it.setForeground(0, self.theme.q("text-3"))
        it.setData(0, ROLE_KEY, key)
        it.setSizeHint(0, QSize(180, 34))
        it.setToolTip(0, "Click to fold or unfold")
        self.addTopLevelItem(it)
        it.setExpanded(True)
        self.items[key] = it
        self._arrow(it)
        return it

    def row(self, parent: QTreeWidgetItem, key: str, text: str, ic: str, tip: str = "",
            drop: bool = False, drag: bool = False, edit: bool = False) -> QTreeWidgetItem:
        it = QTreeWidgetItem([text])
        it.setIcon(0, icon(ic, self.theme["text-2"], 20, active=self.theme["accent-text"]))
        flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if drop:
            flags |= Qt.ItemIsDropEnabled
        if drag:
            flags |= Qt.ItemIsDragEnabled
        if edit:
            flags |= Qt.ItemIsEditable
        it.setFlags(flags)
        it.setData(0, ROLE_KEY, key)
        it.setSizeHint(0, QSize(180, 38))
        if tip:
            it.setToolTip(0, tip)
        parent.addChild(it)
        self.items[key] = it
        return it

    def set_folders(self, lib, counts: dict | None = None) -> None:
        """The Library folders as a tree under All assets, keeping what was folded and the current row."""
        root = self.items.get("mine:all")
        if root is None:
            return
        folded = {k for k, it in self.items.items() if k.startswith(FOLDER) and not it.isExpanded()}
        root_open = root.isExpanded() or not root.childCount()          # a first folder shows at once
        cur = self.currentItem()
        cur_key = cur.data(0, ROLE_KEY) if cur is not None else None
        self.blockSignals(True)
        try:
            for k in [k for k in self.items if k.startswith(FOLDER)]:
                del self.items[k]
            root.takeChildren()

            def grow(parent_item, fid):
                for f in lib.children(fid):
                    n = (counts or {}).get(f.id, 0)                      # in the tooltip: the label is renamed
                    it = self.row(parent_item, folder_key(f.id), f.name, "folder",
                                  f"{lib.folder_path(f.id)} · {n} asset{'s' if n != 1 else ''}\nDrop cards or files "
                                  "here · F2 renames · right-click for more", drop=True, drag=True, edit=True)
                    it.setData(0, Qt.UserRole + 1, f.name)               # the name, to tell a rename
                    grow(it, f.id)
                    it.setExpanded(folder_key(f.id) not in folded)
            grow(root, "")
            root.setExpanded(root_open)
            if cur_key in self.items:
                self.setCurrentItem(self.items[cur_key])
        finally:
            self.blockSignals(False)
        return not cur_key or cur_key in self.items          # False: the folder shown is gone

    # ------------------------------------------------------------------ folding
    def _clicked(self, it, _col) -> None:
        if it.data(0, ROLE_KEY) in (CAT_HEAD, MINE_HEAD):
            it.setExpanded(not it.isExpanded())

    def _arrow(self, it) -> None:
        if it.data(0, ROLE_KEY) in (CAT_HEAD, MINE_HEAD):
            it.setIcon(0, icon("down" if it.isExpanded() else "right", self.theme["text-3"], 14))

    def folded(self) -> list:
        """The rows folded now (the two sections, All assets and folders), for the browser's saved state."""
        return [k for k, it in self.items.items() if it.childCount() and not it.isExpanded()]

    def fold(self, keys) -> None:
        for k in keys or ():
            it = self.items.get(k)
            if it is not None:
                it.setExpanded(False)

    def retheme(self, theme) -> None:
        self.theme = theme
        for k in (CAT_HEAD, MINE_HEAD):
            it = self.items.get(k)
            if it is not None:
                it.setForeground(0, theme.q("text-3"))
                self._arrow(it)

    # ------------------------------------------------------------------ dragging
    def mimeTypes(self):
        return [ASSET_MIME, FOLDER_MIME, "text/uri-list"]

    def mimeData(self, items):
        keys = [it.data(0, ROLE_KEY) for it in items]
        fid = next((folder_of(k) for k in keys if folder_of(k)), None)
        if not fid:
            return None
        md = QMimeData()
        md.setData(FOLDER_MIME, fid.encode())
        return md

    def supportedDropActions(self):
        return Qt.CopyAction                 # never MoveAction: Qt would then take the dragged rows away itself

    def target_folder(self, item) -> str | None:
        return folder_of(item.data(0, ROLE_KEY)) if item is not None else None

    def dragMoveEvent(self, e):
        super().dragMoveEvent(e)
        it = self.itemAt(e.position().toPoint())
        target = self.target_folder(it)
        md = e.mimeData()
        ok = target is not None and (md.hasFormat(ASSET_MIME) or md.hasFormat(FOLDER_MIME) or md.hasUrls())
        if ok and md.hasFormat(FOLDER_MIME) and target == bytes(md.data(FOLDER_MIME)).decode():
            ok = False
        if ok:
            e.setDropAction(Qt.CopyAction)
            e.accept()
        else:
            e.ignore()

    def dropEvent(self, e):
        it = self.itemAt(e.position().toPoint())
        target = self.target_folder(it)
        if target is None:
            e.ignore()
            return
        self.drop(e.mimeData(), target)
        e.setDropAction(Qt.CopyAction)
        e.accept()

    def drop(self, md, target: str) -> bool:
        """What lands on the folder `target` ("" : the top level), as signals for the browser."""
        if md.hasFormat(ASSET_MIME):
            ids = [x for x in bytes(md.data(ASSET_MIME)).decode().split("\n") if x]
            self.assets_dropped.emit(ids, target)
            return True
        if md.hasFormat(FOLDER_MIME):
            self.folder_dropped.emit(bytes(md.data(FOLDER_MIME)).decode(), target)
            return True
        if md.hasUrls():
            paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
            if paths:
                self.files_dropped.emit(paths, target)
                return True
        return False
