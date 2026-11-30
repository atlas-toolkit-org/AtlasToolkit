"""
The Atlas catalogue's section of the Library (ui/library/): its cards, filter and the worker news of its downloads
(core/catalogue.py has the data). The Library browser (ui/library/browser.py) lays them out beside My assets.

    paths = pick_models(parent, multiple=True)      # the Library picker for 3D models; [] when cancelled

Every place where a file is chosen opens the Library the same way (ui/library/dialog.py pick_assets): a tool's
Inputs, a file setting, a workflow's inputs and its fixed-input steps. pick_models is that picker for 3D models.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QAbstractListModel, QModelIndex, QObject, QRectF, QSize, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QPushButton, QSizePolicy, QStyle, QStyledItemDelegate, QWidget

from ..core import catalogue as core
from ..core import sorting
from .theme import icon, label_font, mono, qcolor, sans

APP_CONTEXT = None            # the shell's AppContext (set_context); entry points without one pass theirs
ALL, RECENT = "__all__", "__recent__"
ROLE_MODEL = Qt.UserRole + 1
RECENT_MAX = 12
MESH_EXTS = (".stl", ".obj", ".ply", ".glb", ".gltf", ".off")


def set_context(ctx) -> None:
    global APP_CONTEXT
    APP_CONTEXT = ctx


def pick_models(parent=None, multiple: bool = True, ctx=None, title: str = "", accept=None) -> list[str]:
    """The Library picker for 3D models: catalogue models (fetched first) or the user's own ([] when cancelled)."""
    from .library.dialog import pick_assets
    return pick_assets(parent, accept or MESH_EXTS, multiple=multiple, ctx=ctx or APP_CONTEXT, title=title)


size_text = sorting.size_text


def tri_text(n: int) -> str:
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{round(n / 1e3)}k"


# ----------------------------------------------------------------------------- worker news (thread → UI)
def _emit(signal, *args) -> None:
    """From a worker thread: the window may have closed meanwhile, and then nobody needs the news."""
    try:
        signal.emit(*args)
    except RuntimeError:
        pass


class _News(QObject):
    progressed = Signal(str, str, object)        # model id, stage, fraction or None
    fetched = Signal(str, str)                   # model id, path
    failed = Signal(str, str)                    # model id, message
    done = Signal(bool)                          # all fetched (not cancelled, no failure)


# ----------------------------------------------------------------------------- the cards
class ModelList(QAbstractListModel):
    def __init__(self, cat: core.Catalogue):
        super().__init__()
        self.cat = cat
        self.items = cat.models()
        self.state = {m.id: cat.status(m) for m in self.items}      # local | bundled | remote
        self.busy: dict = {}                                        # id → (stage, fraction)

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.items)

    def data(self, index, role=Qt.DisplayRole):
        m = self.items[index.row()]
        if role == Qt.DisplayRole:
            return m.name
        if role == ROLE_MODEL:
            return m
        if role == Qt.ToolTipRole:
            return f"{m.name}\n{m.description}" if m.description else m.name
        return None

    def row_of(self, mid: str) -> int:
        return next((i for i, m in enumerate(self.items) if m.id == mid), -1)

    def refresh(self, mid: str | None = None) -> None:
        if mid is None:
            self.state = {m.id: self.cat.status(m) for m in self.items}
            self.dataChanged.emit(self.index(0), self.index(len(self.items) - 1))
            return
        r = self.row_of(mid)
        if r >= 0:
            self.state[mid] = self.cat.status(self.items[r])
            self.dataChanged.emit(self.index(r), self.index(r))


class ModelFilter(QSortFilterProxyModel):
    """The cards shown (category, where they come from, the search) and their order: `sort_by` (a key of
    core/catalogue.SORTS, None for Recently used's own order, newest first) in its direction or `descending`."""

    def __init__(self):
        super().__init__()
        self.category = ALL
        self.query = ""
        self.show = "all"                         # all | app | download | local
        self.recent: list = []
        self.sort_by: sorting.SortKey | None = core.SORTS[0]
        self.descending = False
        self.rank: dict = {}

    def setSourceModel(self, model) -> None:
        super().setSourceModel(model)
        self.resort()

    def set(self, **kw) -> None:
        if hasattr(self, "beginFilterChange"):           # Qt 6.9+: invalidateFilter() is deprecated
            self.beginFilterChange()
            self.__dict__.update(kw)
            self.endFilterChange()
        else:
            self.__dict__.update(kw)
            self.invalidateFilter()
        if {"sort_by", "descending", "recent"} & set(kw):
            self.resort()

    def ranked(self) -> list:
        """Every model of the catalogue in the order asked (shown or not)."""
        src = self.sourceModel()
        items = list(src.items)
        if self.sort_by is None:                          # Recently used: newest first, then the rest
            pos = {mid: i for i, mid in enumerate(self.recent)}
            return sorted(items, key=lambda m: (pos.get(m.id, len(pos)), src.row_of(m.id)))
        c = sorting.ctx(index={m.id: i for i, m in enumerate(items)}, status=lambda m: src.state.get(m.id),
                        categories=[x.id for x in src.cat.categories])
        return sorting.order(items, self.sort_by, self.descending, c, name=lambda m: m.name, tie=lambda m: m.id)

    def resort(self) -> None:
        """Rank again (the key, its direction or the models' state changed) and put the cards in that order."""
        if self.sourceModel() is None:
            return
        self.rank = {m.id: i for i, m in enumerate(self.ranked())}
        self.invalidate()
        self.sort(0)

    def filterAcceptsRow(self, row, parent):
        src = self.sourceModel()
        m = src.items[row]
        if self.category == RECENT:
            if m.id not in self.recent:
                return False
        elif self.category != ALL and m.category != self.category:
            return False
        if self.show == "app" and m.kind != "bundled":           # comes with the app, unpacked or not
            return False
        if self.show == "download" and m.kind != "remote":       # from the catalogue's release
            return False
        if self.show == "local" and src.state.get(m.id) != "local":
            return False
        return m.matches(self.query)

    def lessThan(self, a, b):
        items, end = self.sourceModel().items, len(self.rank)
        return self.rank.get(items[a.row()].id, end) < self.rank.get(items[b.row()].id, end)


class CardDelegate(QStyledItemDelegate):
    """A card: the picture on a soft tile, the name, triangles and what using it takes."""

    def __init__(self, dialog):
        super().__init__(dialog)
        self.d = dialog
        self.cache: dict = {}

    def sizeHint(self, option, index):
        s = self.d.card_size
        return QSize(s + 16, s + 62)

    def pixmap(self, m, px: int) -> QPixmap | None:
        key = (m.id, px)
        if key not in self.cache:
            pm = QPixmap(str(self.d.cat.thumbnail(m)))
            self.cache[key] = None if pm.isNull() else pm.scaled(px, px, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return self.cache[key]

    def paint(self, p: QPainter, option, index):
        th = self.d.theme
        m = index.data(ROLE_MODEL)
        src = self.d.list_model
        state = src.state.get(m.id, "remote")
        busy = src.busy.get(m.id)
        r = QRectF(option.rect).adjusted(4, 4, -4, -4)
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(r, 10, 10)
        p.fillPath(path, qcolor(th["bg-3"] if selected else th["bg-2"] if hover else th["bg-1"]))
        p.setPen(QPen(qcolor(th["accent"] if selected else th["line-3"] if hover else th["line"]), 2 if selected else 1))
        p.drawPath(path)
        s = self.d.card_size
        tile = QRectF(r.left() + 4, r.top() + 4, r.width() - 8, s)
        dpr = p.device().devicePixelRatioF() if p.device() else 1.0
        pm = self.pixmap(m, int(s * dpr))
        if pm is not None:
            pm.setDevicePixelRatio(dpr)
            w, h = pm.width() / dpr, pm.height() / dpr
            p.drawPixmap(QRectF(tile.center().x() - w / 2, tile.center().y() - h / 2, w, h), pm, QRectF(pm.rect()))
        # name
        p.setPen(qcolor(th["text"]))
        p.setFont(sans(12.5, 500))
        name_r = QRectF(r.left() + 10, tile.bottom() + 6, r.width() - 20, 18)
        p.drawText(name_r, Qt.AlignLeft | Qt.AlignVCenter, p.fontMetrics().elidedText(m.name, Qt.ElideRight,
                                                                                         int(name_r.width())))
        # meta: triangles · what it takes
        meta_r = QRectF(r.left() + 10, name_r.bottom() + 2, r.width() - 20, 16)
        p.setFont(mono(10.5))
        p.setPen(qcolor(th["text-3"]))
        key = self.d.proxy.sort_by
        left = key.text(m) if key else ""                     # the value sorted by, when it is not the usual one
        what = {"local": "on this computer", "bundled": "in the app",
                "remote": "to download" if key is not None and key.id == "size" else size_text(m.bytes)}[state]
        p.drawText(meta_r, Qt.AlignLeft | Qt.AlignVCenter, left or f"{tri_text(m.triangles)} △")
        p.setPen(qcolor(th["success"] if state == "local" else th["text-3"]))
        ic_name = {"local": "check", "remote": "download", "bundled": "archive"}[state]
        ic = icon(ic_name, th["success"] if state == "local" else th["text-3"], 12)
        tw = p.fontMetrics().horizontalAdvance(what)
        p.drawText(meta_r, Qt.AlignRight | Qt.AlignVCenter, what)
        ic.paint(p, int(meta_r.right() - tw - 16), int(meta_r.center().y() - 6), 12, 12)
        # progress
        if busy:
            stage, frac = busy
            bar = QRectF(tile.left() + 8, tile.bottom() - 12, tile.width() - 16, 4)
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(th["bg-4"]))
            p.drawRoundedRect(bar, 2, 2)
            p.setBrush(qcolor(th["highlight"]))
            if frac is None:                                  # unknown length: a moving segment
                t = (time.monotonic() * 0.8) % 1.0
                p.drawRoundedRect(QRectF(bar.left() + t * bar.width() * 0.75, bar.top(), bar.width() * 0.25, 4), 2, 2)
            else:
                p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * max(0.02, frac), 4), 2, 2)
            p.setFont(label_font(9))
            p.setPen(qcolor(th["highlight"]))
            p.drawText(QRectF(bar.left(), bar.top() - 16, bar.width(), 14), Qt.AlignLeft, stage.upper())
        p.restore()


class Picture(QWidget):
    """A pixmap drawn to fit its box, whatever the box's size (the card's picture, large)."""

    def __init__(self):
        super().__init__()
        self.pm: QPixmap | None = None
        self.setObjectName("catalogueStage")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_pixmap(self, pm: QPixmap | None) -> None:
        self.pm = None if pm is None or pm.isNull() else pm
        self.update()

    def paintEvent(self, _e):
        if self.pm is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        k = min(self.width() / max(1, self.pm.width()), self.height() / max(1, self.pm.height()))   # keep its shape
        w, h = self.pm.width() * k, self.pm.height() * k
        r = QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)
        p.drawPixmap(r, self.pm, QRectF(self.pm.rect()))


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _readable(e: Exception) -> str:
    text = str(e) or type(e).__name__
    return text if text.endswith(".") else text + "."


# ----------------------------------------------------------------------------- a button for the entry points
def catalogue_button(theme, text: str = "Library…", tip: str = "") -> QPushButton:
    b = QPushButton(text)
    b.setIcon(icon("catalogue", theme["text-2"], 16))
    b.setToolTip(tip or "Pick from the Library: your own files in My assets, or ready-made models from the Atlas "
                 "catalogue (busts, statues, animals, shapes and more).")
    return b


__all__ = ["CardDelegate", "ModelFilter", "ModelList", "Picture", "catalogue_button", "pick_models", "set_context"]
