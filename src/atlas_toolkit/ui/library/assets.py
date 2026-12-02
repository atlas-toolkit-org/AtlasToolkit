"""
My assets in the Library browser: the list model, its filter and the cards (ui/library/browser.py lays them out).
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QAbstractListModel, QMimeData, QModelIndex, QRectF, QSize, QSortFilterProxyModel, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

from ...core import library as core
from ...core import sorting
from ...core.library import kind_label
from ...geom.asset_preview import short, summary
from ..theme import icon, label_font, mono, qcolor, sans
from .rail import ASSET_MIME, folder_of

ROLE_ASSET = Qt.UserRole + 2
ALL, FAV, RECENT, MISSING = "mine:all", "mine:fav", "mine:recent", "mine:missing"
KIND_ICON = {"mesh": "cube", "image": "image", "dem": "map", "svg": "vector"}
KIND_BADGE = {"mesh": "3D", "image": "IMAGE", "dem": "DEM", "svg": "SVG"}


class AssetList(QAbstractListModel):
    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        self.items = list(hub.lib.assets)

    def reset(self) -> None:
        self.beginResetModel()
        self.items = list(self.hub.lib.assets)
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.items)

    def data(self, index, role=Qt.DisplayRole):
        a = self.items[index.row()]
        if role == Qt.DisplayRole:
            return a.title
        if role == ROLE_ASSET:
            return a
        if role == Qt.ToolTipRole:
            st = self.hub.status_of(a)
            lines = [a.title, f"{kind_label(a.kind)} · {a.path}"]
            if a.stats:
                lines.append(summary(a.kind, a.stats))
            if st == "missing":
                lines.append("⚠ Missing: the file is not where it was. Right-click › Locate… to point to it.")
            elif st == "offline":
                lines.append("⚠ Offline: its drive is not connected. Connect it, or Locate… the file elsewhere.")
            return "\n".join(lines)
        return None

    def row_of(self, aid: str) -> int:
        return next((i for i, a in enumerate(self.items) if a.id == aid), -1)

    # cards drag onto a Library folder in the rail
    def flags(self, index):
        f = super().flags(index)
        return f | Qt.ItemIsDragEnabled if index.isValid() else f

    def mimeTypes(self):
        return [ASSET_MIME]

    def mimeData(self, indexes):
        ids = list(dict.fromkeys(self.items[i.row()].id for i in indexes if i.isValid()))
        md = QMimeData()
        md.setData(ASSET_MIME, "\n".join(ids).encode())
        return md

    def supportedDragActions(self):
        return Qt.CopyAction

    def refresh(self, aid: str) -> None:
        r = self.row_of(aid)
        if r >= 0:
            self.dataChanged.emit(self.index(r), self.index(r))


class AssetFilter(QSortFilterProxyModel):
    """The cards shown (the rail's view or folder, the type, the search) and their order: `sort_by` (a key of
    core/library.SORTS, None for Recently used's own order, newest first) in its direction or `descending`."""

    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        self.scope = ALL
        self.kind = "all"                 # all | mesh | image | dem | svg
        self.query = ""
        self.exts: tuple | None = None    # a picker's caller takes only these extensions
        self.inside: set | None = None    # a Library folder's scope: it and its subfolders
        self.sort_by: sorting.SortKey | None = core.SORTS[0]
        self.descending = False
        self.rank: dict = {}
        self.setSortCaseSensitivity(Qt.CaseInsensitive)

    def setSourceModel(self, model) -> None:
        super().setSourceModel(model)
        self.resort()

    def set(self, **kw) -> None:
        if hasattr(self, "beginFilterChange"):
            self.beginFilterChange()
            self.__dict__.update(kw)
            self._scope()
            self.endFilterChange()
        else:
            self.__dict__.update(kw)
            self._scope()
            self.invalidateFilter()
        if {"sort_by", "descending"} & set(kw):
            self.resort()

    def _scope(self) -> None:
        fid = folder_of(self.scope)
        self.inside = self.hub.lib.descendants(fid) if fid else None

    def ranked(self) -> list:
        """Every asset of the Library in the order asked (shown or not)."""
        items = list(self.sourceModel().items)
        if self.sort_by is None:                          # Recently used: newest first
            return sorting.order(items, core.SORTS_BY["used"], True, None, name=lambda a: a.title,
                                 tie=lambda a: a.path.lower())
        c = sorting.ctx(folder_path=self.hub.lib.folder_path)
        return sorting.order(items, self.sort_by, self.descending, c, name=lambda a: a.title,
                             tie=lambda a: a.path.lower())

    def resort(self) -> None:
        """Rank again (the key changed, or the assets or their numbers did) and put the cards in that order."""
        if self.sourceModel() is None:
            return
        self.rank = {a.id: i for i, a in enumerate(self.ranked())}
        self.invalidate()
        self.sort(0)

    def accepts(self, a, kind: bool = True, scope: bool = True) -> bool:
        if self.exts is not None and Path(a.path).suffix.lower() not in self.exts:
            return False
        if kind and self.kind != "all" and a.kind != self.kind:
            return False
        if scope:
            if self.scope == FAV and not a.favourite:
                return False
            if self.scope == RECENT and not a.used:
                return False
            if self.scope == MISSING and not self.hub.unavailable(a):
                return False
            if self.inside is not None and a.folder_id not in self.inside:
                return False
        return a.matches(self.query, self.hub.lib.folder_path(a.folder_id)) if self.query else True

    def filterAcceptsRow(self, row, parent):
        return self.accepts(self.sourceModel().items[row])

    def lessThan(self, l, r):
        items, end = self.sourceModel().items, len(self.rank)
        return self.rank.get(items[l.row()].id, end) < self.rank.get(items[r.row()].id, end)


class AssetCardDelegate(QStyledItemDelegate):
    """A card: the picture (or the type's glyph while it is made), the name, the type and one number; a star for a
    favourite, a warning badge for a file that is missing or offline."""

    def __init__(self, browser):
        super().__init__(browser)
        self.b = browser
        self.cache: dict = {}

    def sizeHint(self, option, index):
        s = self.b.card_size
        return QSize(s + 16, s + 62)

    def pixmap(self, a, px: int) -> QPixmap | None:
        p = self.b.hub.lib.thumb_path(a)
        if p is None:
            return None
        key = (a.thumb, px)
        if key not in self.cache:
            pm = QPixmap(str(p)) if p.is_file() else QPixmap()
            self.cache[key] = None if pm.isNull() else pm.scaled(px, px, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return self.cache[key]

    def paint(self, p: QPainter, option, index):
        th = self.b.theme
        a = index.data(ROLE_ASSET)
        st = self.b.hub.status_of(a)
        gone = st in ("missing", "offline")
        r = QRectF(option.rect).adjusted(4, 4, -4, -4)
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(r, 10, 10)
        p.fillPath(path, qcolor(th["bg-3"] if selected else th["bg-2"] if hover else th["bg-1"]))
        edge = th["accent"] if selected else th["warning"] if gone else th["line-3"] if hover else th["line"]
        p.setPen(QPen(qcolor(edge), 2 if selected else 1))
        p.drawPath(path)
        s = self.b.card_size
        tile = QRectF(r.left() + 4, r.top() + 4, r.width() - 8, s)
        dpr = p.device().devicePixelRatioF() if p.device() else 1.0
        pm = self.pixmap(a, int((s - 8) * dpr))
        if gone:
            p.setOpacity(0.45)
        if pm is not None:
            pm.setDevicePixelRatio(dpr)
            w, h = pm.width() / dpr, pm.height() / dpr
            p.drawPixmap(QRectF(tile.center().x() - w / 2, tile.center().y() - h / 2, w, h), pm, QRectF(pm.rect()))
        else:
            g = max(24, int(s * 0.3))
            icon(KIND_ICON.get(a.kind, "file"), th["text-4"], g).paint(
                p, int(tile.center().x() - g / 2), int(tile.center().y() - g / 2), g, g)
            if a.id in self.b.hub.errors:
                p.setFont(mono(10))
                p.setPen(qcolor(th["text-3"]))
                p.drawText(tile.adjusted(6, 0, -6, -8), Qt.AlignHCenter | Qt.AlignBottom, "no preview")
        p.setOpacity(1.0)
        if gone:                                            # the warning badge, top left
            b = QRectF(tile.left() + 6, tile.top() + 6, 24, 24)
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(th["warning"]))
            p.drawEllipse(b)
            icon("warn", th["bg"], 16).paint(p, int(b.left() + 4), int(b.top() + 3), 16, 16)
        if a.favourite:                                     # the star, top right
            icon("star", th["highlight"], 18).paint(p, int(tile.right() - 24), int(tile.top() + 6), 18, 18)
        # name
        p.setPen(qcolor(th["text"]))
        p.setFont(sans(12.5, 500))
        name_r = QRectF(r.left() + 10, tile.bottom() + 6, r.width() - 20, 18)
        p.drawText(name_r, Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(a.title, Qt.ElideRight, int(name_r.width())))
        # type badge · its number, or what is wrong
        meta_r = QRectF(r.left() + 10, name_r.bottom() + 2, r.width() - 20, 16)
        p.setFont(label_font(9))
        badge = KIND_BADGE.get(a.kind, "FILE")
        bw = p.fontMetrics().horizontalAdvance(badge) + 10
        br = QRectF(meta_r.left(), meta_r.top() + 1, bw, 14)
        p.setPen(QPen(qcolor(th["line-3"]), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(br, 4, 4)
        p.setPen(qcolor(th["text-2"]))
        p.drawText(br, Qt.AlignCenter, badge)
        p.setFont(mono(10.5))
        if gone:
            p.setPen(qcolor(th["warning"]))
            what = "offline" if st == "offline" else "missing"
        else:
            p.setPen(qcolor(th["text-3"]))
            key = self.b.a_proxy.sort_by
            what = (key.text(a) if key else "") or short(a.kind, a.stats) or \
                ("reading…" if a.id not in self.b.hub.errors else "unreadable")
        p.drawText(meta_r.adjusted(bw + 6, 0, 0, 0), Qt.AlignRight | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(what, Qt.ElideLeft, int(meta_r.width() - bw - 6)))
        p.restore()
