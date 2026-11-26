"""
The Library browser: one widget for the Library page (ui/library/page.py) and the picker window that tools, file
settings, workflows and Home open (ui/library/dialog.py).

Two sections, kept apart:
    Atlas catalogue   the ready-made models (core/catalogue.py): bundled, or downloaded on first use
    My assets         the user's own 3D models, images, DEMs and SVGs (core/library.py), referenced where they are

    header   title · search · a filter that suits the section (catalogue: where models come from; My assets: type)
    rail     ATLAS CATALOGUE: All models, the categories, Recently used
             MY ASSETS: All assets, Favourites, Recently used, Missing (only when some are)
    centre   the cards; "Also 3 in My assets ›" when the search finds things in the other section
    right    the chosen one, large: the catalogue's credit and licence, or the asset's name, type, tags, notes, stats
    footer   status · Show folder · the host's buttons (Cancel and Use in a picker; Open in… on the page)

`used(paths)` is emitted once the chosen files are on this computer (catalogue models are fetched first).
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, QModelIndex, QPoint, QSize, QStringListModel, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QCompleter, QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QListView, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit,
                               QPushButton, QSizePolicy, QSlider, QSplitter, QStackedWidget, QToolButton, QVBoxLayout,
                               QWidget)

from ...core import catalogue as core
from ...core.library import KINDS, ORDER, kind_label
from ...core.paths import display_path, open_url, reveal
from ...geom.asset_preview import summary
from ..catalogue import (ALL, RECENT, RECENT_MAX, ROLE_MODEL, CardDelegate, ModelFilter, ModelList, Picture, _emit,
                         _esc, _News, _readable, size_text)
from ..theme import icon, label_font, mono, sans
from ..widgets.common import Segmented, hint
from . import assets as A
from .hub import hub as library_hub

CATALOGUE, MINE = "catalogue", "mine"
HEAD = "__head__"


@dataclass
class Accept:
    """What a picker's caller takes: file extensions, and the asset types to show first."""
    exts: tuple | None = None            # None: anything
    assets: tuple = ()

    @property
    def catalogue(self) -> bool:
        """The catalogue's models are PLY files."""
        return self.exts is None or ".ply" in self.exts

    @classmethod
    def of(cls, what) -> "Accept":
        if what is None or isinstance(what, Accept):
            return what or cls()
        if hasattr(what, "exts") and hasattr(what, "assets"):          # a tool's Inputs
            return cls(tuple(x.lower() for x in what.exts), tuple(what.assets))
        exts = tuple(x.lower() for x in what)
        kinds = tuple(k for k in ORDER if set(KINDS[k][2]) & set(exts) and not (k == "dem" and ".tif" not in exts
                                                                               and ".tiff" not in exts))
        return cls(exts, kinds)


class LibraryBrowser(QWidget):
    used = Signal(list)                  # the chosen files, on this computer
    cancelled = Signal()                 # Cancel pressed with nothing running (a picker closes)

    def __init__(self, ctx, mode: str = "page", accept=None, multiple: bool = True, parent=None,
                 state_key: str = "catalogue_view"):
        super().__init__(parent)
        self.ctx = ctx
        self.theme = ctx.theme
        self.mode = mode
        self.accept = Accept.of(accept)
        self.multiple = multiple
        self.state_key = state_key
        self.paths: list[str] = []
        self.cat = core.Catalogue.load(settings=ctx.settings)
        self.hub = library_hub(ctx)
        self.view_state = dict(ctx.settings.get(state_key, {}) or {})
        self.card_size = int(min(240, max(112, self.view_state.get("size", 160))))
        self.section = CATALOGUE
        self.news = _News()
        self.news.progressed.connect(self._progressed)
        self.news.fetched.connect(self._fetched)
        self.news.failed.connect(self._failed)
        self.news.done.connect(self._done)
        self._cancel = threading.Event()
        self._worker: threading.Thread | None = None
        self._fetched_paths: dict = {}
        self._errors: list = []
        self._then_use = False
        self._loading_details = False
        self.setAcceptDrops(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._header())
        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        split.setHandleWidth(1)
        split.addWidget(self._rail())
        split.addWidget(self._centre())
        split.addWidget(self._details())
        split.setStretchFactor(1, 1)
        split.setSizes([236, 620, 330])
        lay.addWidget(split, 1)
        lay.addWidget(self._footer())
        self._ticker = QTimer(self, interval=60)
        self._ticker.timeout.connect(lambda: self.grid.viewport().update())
        self.hub.changed.connect(self._assets_changed)
        self.hub.asset_changed.connect(self._asset_changed)
        self.hub.note.connect(lambda text, tone: self._say(text, tone))
        sc = QShortcut(QKeySequence.Delete, self.a_grid)
        sc.setContext(Qt.WidgetWithChildrenShortcut)
        sc.activated.connect(self.remove_assets)
        self._restore()

    # ================================================================== frame
    def _header(self) -> QWidget:
        bar = QFrame(objectName="aboutHead")
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(24, 16, 20, 14)
        hl.setSpacing(14)
        glyph = QLabel()
        glyph.setPixmap(icon("catalogue", self.theme["highlight"], 30).pixmap(30, 30))
        hl.addWidget(glyph)
        col = QVBoxLayout()
        col.setSpacing(2)
        name = QLabel("LIBRARY")
        name.setFont(label_font(15))
        col.addWidget(name)
        self.sub = hint("", wrap=False)
        if self.multiple:
            self.sub.setToolTip("Ctrl or Shift picks several.")
        col.addWidget(self.sub)
        hl.addLayout(col, 1)
        self.search = QLineEdit(placeholderText="Search names, artists, tags…")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icon("search", self.theme["text-3"], 16), QLineEdit.LeadingPosition)
        self.search.setMinimumWidth(260)
        self.search.textChanged.connect(self._search_changed)
        hl.addWidget(self.search)
        self.show_seg = Segmented([("all", "All"), ("app", "In the app"), ("download", "To download"),
                                   ("local", "Local")], columns=4,
                                  tips={"all": "Every model", "app": "The models that come with the app: ready at once",
                                        "download": "The models that download on first use",
                                        "local": "Already in your catalogue folder on this computer"})
        self.show_seg.set_value("all")
        self.show_seg.setFixedWidth(480)
        self.show_seg.picked.connect(lambda v: self._filter(show=v))
        hl.addWidget(self.show_seg)
        short = {"mesh": "3D models", "image": "Images", "dem": "DEMs", "svg": "SVGs"}
        kinds = [("all", "All")] + [(k, short[k]) for k in ORDER]
        self.type_seg = Segmented(kinds, columns=len(kinds),
                                  tips={"all": "Every type", "mesh": "3D models: STL, OBJ, PLY, glTF, OFF",
                                        "image": "Pictures: PNG, JPEG, TIFF, BMP, WebP",
                                        "dem": "Elevation rasters with a coordinate system (GeoTIFF)",
                                        "svg": "Drawings: SVG"})
        self.type_seg.set_value("all")
        self.type_seg.setFixedWidth(440)
        self.type_seg.picked.connect(self._type_picked)
        hl.addWidget(self.type_seg)
        return bar

    def _rail(self) -> QWidget:
        self.rail = QListWidget(objectName="catalogueRail")
        self.rail.setIconSize(QSize(20, 20))
        self.rail.setMinimumWidth(228)
        self.rail.setFrameShape(QFrame.NoFrame)
        self.rail.setFont(sans(13))
        self.rail_items: dict = {}

        def head(text):
            it = QListWidgetItem(text)
            it.setFlags(Qt.NoItemFlags)
            it.setFont(label_font(10))
            it.setForeground(self.theme.q("text-3"))
            it.setData(Qt.UserRole, HEAD)
            it.setSizeHint(QSize(180, 34))
            self.rail.addItem(it)
            return it

        def row(key, text, ic, tip=""):
            it = QListWidgetItem(icon(ic, self.theme["text-2"], 20, active=self.theme["accent-text"]), text)
            it.setData(Qt.UserRole, key)
            it.setSizeHint(QSize(180, 40))
            if tip:
                it.setToolTip(tip)
            self.rail.addItem(it)
            self.rail_items[key] = it
            return it

        self.cat_head = head("ATLAS CATALOGUE")
        row(ALL, f"All models   {len(self.cat.models())}", "grid")
        for c in self.cat.categories:
            row(c.id, f"{c.name}   {len(self.cat.models(c.id))}", c.icon, c.blurb)
        row(RECENT, "Recently used", "clock")
        self.mine_head = head("MY ASSETS")
        row(A.ALL, "All assets", "folder", "Your own files: 3D models, images, DEMs and drawings")
        row(A.FAV, "Favourites", "star", "The assets you starred")
        row(A.RECENT, "Recently used", "clock", "The assets you used last, newest first")
        row(A.MISSING, "Missing", "warn", "Files that are no longer where they were: Locate… them")
        if not self.accept.catalogue:            # a caller that takes no 3D model: the catalogue has nothing for it
            for i in range(self.rail.count()):
                it = self.rail.item(i)
                if it is self.mine_head:
                    break
                it.setHidden(True)
        self._rail_counts()
        self.rail.currentItemChanged.connect(self._rail_changed)
        return self.rail

    def _centre(self) -> QWidget:
        box = QWidget(objectName="catalogueCentre")
        v = QVBoxLayout(box)
        v.setContentsMargins(16, 12, 12, 8)
        v.setSpacing(8)
        top = QHBoxLayout()
        self.cat_title = QLabel()
        self.cat_title.setFont(sans(17, 600))
        top.addWidget(self.cat_title)
        top.addStretch(1)
        self.mine_bar = QWidget()
        mb = QHBoxLayout(self.mine_bar)
        mb.setContentsMargins(0, 0, 8, 0)
        mb.setSpacing(6)
        self.b_add = QPushButton("Add files…")
        self.b_add.setIcon(icon("plus", self.theme["text-2"], 16))
        self.b_add.setToolTip("Add 3D models, images, DEMs or SVG drawings. They stay where they are: the Library "
                              "keeps a link to them. You can also drop files or folders here.")
        self.b_add.clicked.connect(self.add_files)
        self.b_add_dir = QPushButton("Add folder…")
        self.b_add_dir.setIcon(icon("folder", self.theme["text-2"], 16))
        self.b_add_dir.setToolTip("Add every 3D model, image, DEM and SVG in a folder and its subfolders")
        self.b_add_dir.clicked.connect(self.add_folder)
        self.b_find = QPushButton("Find missing…")
        self.b_find.setIcon(icon("search", self.theme["text-2"], 16))
        self.b_find.setToolTip("Point to the files that moved: one at a time, or search a folder for all of them")
        self.b_find.clicked.connect(self.find_missing)
        for b in (self.b_add, self.b_add_dir, self.b_find):
            mb.addWidget(b)
        top.addWidget(self.mine_bar)
        small = QLabel()
        small.setPixmap(icon("zoomout", self.theme["text-3"], 14).pixmap(14, 14))
        top.addWidget(small)
        self.size_slider = QSlider(Qt.Horizontal)
        self.size_slider.setRange(112, 240)
        self.size_slider.setValue(self.card_size)
        self.size_slider.setFixedWidth(110)
        self.size_slider.setToolTip("Card size")
        self.size_slider.valueChanged.connect(self._resize_cards)
        top.addWidget(self.size_slider)
        big = QLabel()
        big.setPixmap(icon("zoomin", self.theme["text-3"], 14).pixmap(14, 14))
        top.addWidget(big)
        v.addLayout(top)
        blurbs = QHBoxLayout()
        self.cat_blurb = hint("")
        blurbs.addWidget(self.cat_blurb, 1)
        self.also = QLabel(textFormat=Qt.RichText)
        self.also.setProperty("class", "hint")
        self.also.linkActivated.connect(self._go_other)
        self.also.hide()
        blurbs.addWidget(self.also, 0, Qt.AlignRight | Qt.AlignTop)
        v.addLayout(blurbs)
        self.grids = QStackedWidget()
        # the catalogue
        cbox = QWidget()
        cv = QVBoxLayout(cbox)
        cv.setContentsMargins(0, 0, 0, 0)
        self.list_model = ModelList(self.cat)
        self.proxy = ModelFilter()
        self.proxy.setSourceModel(self.list_model)
        self.proxy.recent = list(self.ctx.settings.get("catalogue_recent", []) or [])
        self.grid = self._grid_view()
        self.delegate = CardDelegate(self)
        self.grid.setItemDelegate(self.delegate)
        self.grid.setModel(self.proxy)
        self.grid.selectionModel().selectionChanged.connect(self._selection_changed)
        self.grid.doubleClicked.connect(lambda _i: self.use())
        cv.addWidget(self.grid, 1)
        self.empty = hint("No model matches. Clear the search, or show all models instead of those on this computer.")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.hide()
        cv.addWidget(self.empty)
        self.grids.addWidget(cbox)
        # my assets
        mbox = QWidget()
        mv = QVBoxLayout(mbox)
        mv.setContentsMargins(0, 0, 0, 0)
        self.a_model = A.AssetList(self.hub)
        self.a_proxy = A.AssetFilter(self.hub)
        self.a_proxy.exts = self.accept.exts
        self.a_proxy.setSourceModel(self.a_model)
        self.a_proxy.sort(0)
        self.a_grid = self._grid_view()
        self.a_delegate = A.AssetCardDelegate(self)
        self.a_grid.setItemDelegate(self.a_delegate)
        self.a_grid.setModel(self.a_proxy)
        self.a_grid.selectionModel().selectionChanged.connect(self._selection_changed)
        self.a_grid.doubleClicked.connect(lambda _i: self.use())
        self.a_grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.a_grid.customContextMenuRequested.connect(self._asset_menu)
        mv.addWidget(self.a_grid, 1)
        self.a_empty = hint("")
        self.a_empty.setAlignment(Qt.AlignCenter)
        self.a_empty.setWordWrap(True)
        self.a_empty.hide()
        mv.addWidget(self.a_empty)
        self.grids.addWidget(mbox)
        v.addWidget(self.grids, 1)
        return box

    def _grid_view(self) -> QListView:
        g = QListView(objectName="catalogueGrid")
        g.setViewMode(QListView.IconMode)
        g.setResizeMode(QListView.Adjust)
        g.setMovement(QListView.Static)
        g.setUniformItemSizes(True)
        g.setSpacing(4)
        g.setMouseTracking(True)
        g.setFrameShape(QFrame.NoFrame)
        g.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        g.verticalScrollBar().setSingleStep(24)
        g.setSelectionMode(QAbstractItemView.ExtendedSelection if self.multiple
                           else QAbstractItemView.SingleSelection)
        return g

    def _details(self) -> QWidget:
        self.details = QStackedWidget(objectName="catalogueDetails")
        self.details.setMinimumWidth(300)
        # the catalogue's model
        box = QFrame(objectName="catalogueDetails")
        v = QVBoxLayout(box)
        v.setContentsMargins(16, 14, 18, 14)
        v.setSpacing(8)
        self.big = Picture()
        self.big.setMinimumHeight(260)
        v.addWidget(self.big, 3)
        self.stage_note = hint("")
        self.stage_note.setAlignment(Qt.AlignCenter)
        v.addWidget(self.stage_note)
        self.d_name = QLabel()
        self.d_name.setFont(sans(17, 600))
        self.d_name.setWordWrap(True)
        v.addWidget(self.d_name)
        self.d_desc = QLabel(wordWrap=True)
        self.d_desc.setProperty("class", "summary")
        v.addWidget(self.d_desc)
        self.d_facts = QLabel(wordWrap=True, textFormat=Qt.RichText, openExternalLinks=False)
        self.d_facts.linkActivated.connect(open_url)
        self.d_facts.setFont(sans(12))
        v.addWidget(self.d_facts)
        row = QHBoxLayout()
        self.b_get = QPushButton("Download")
        self.b_get.setIcon(icon("download", self.theme["text-2"], 16))
        self.b_get.clicked.connect(self._get_selected)
        self.b_remove = QPushButton("Remove from this computer")
        self.b_remove.setProperty("variant", "ghost")
        self.b_remove.clicked.connect(self._remove_selected)
        row.addWidget(self.b_get)
        row.addWidget(self.b_remove)
        row.addStretch(1)
        v.addLayout(row)
        v.addStretch(1)
        self.details.addWidget(box)
        # an asset of mine
        box = QFrame(objectName="catalogueDetails")
        v = QVBoxLayout(box)
        v.setContentsMargins(16, 14, 18, 14)
        v.setSpacing(8)
        self.a_big = Picture()
        self.a_big.setMinimumHeight(220)
        v.addWidget(self.a_big, 3)
        self.a_state = QLabel(wordWrap=True, textFormat=Qt.RichText)
        self.a_state.setAlignment(Qt.AlignCenter)
        v.addWidget(self.a_state)
        name_row = QHBoxLayout()
        self.a_name = QLineEdit(objectName="assetName")
        self.a_name.setFont(sans(16, 600))
        self.a_name.setPlaceholderText("Name")
        self.a_name.setToolTip("The name shown in the Library (the file keeps its own name)")
        self.a_name.editingFinished.connect(self._name_edited)
        name_row.addWidget(self.a_name, 1)
        self.a_star = QToolButton(checkable=True)
        self.a_star.setAutoRaise(True)
        self.a_star.setToolTip("Favourite")
        self.a_star.toggled.connect(self._star_toggled)
        name_row.addWidget(self.a_star)
        v.addLayout(name_row)
        type_row = QHBoxLayout()
        type_row.addWidget(QLabel("Type"))
        self.a_kind = QComboBox()
        self.a_kind.setToolTip("What this file is. A TIFF with a coordinate system is read as a DEM; change it if "
                               "Atlas guessed wrong.")
        self.a_kind.activated.connect(self._kind_picked)
        type_row.addWidget(self.a_kind, 1)
        v.addLayout(type_row)
        self.a_tags = QLineEdit(placeholderText="Tags, separated by commas")
        self.a_tags.setToolTip("Tags the search finds (tag:alps finds only tags)")
        self.a_tags.editingFinished.connect(self._tags_edited)
        self.tag_model = QStringListModel()
        comp = QCompleter(self.tag_model, self.a_tags)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        self.a_tags.setCompleter(comp)
        v.addWidget(self.a_tags)
        self.a_notes = QPlainTextEdit(placeholderText="Notes")
        self.a_notes.setMaximumHeight(78)
        self.a_notes.setFont(sans(12))
        self._notes_timer = QTimer(self, singleShot=True, interval=600)
        self._notes_timer.timeout.connect(self._notes_edited)
        self.a_notes.textChanged.connect(lambda: None if self._loading_details else self._notes_timer.start())
        v.addWidget(self.a_notes)
        self.a_facts = QLabel(wordWrap=True, textFormat=Qt.RichText)
        self.a_facts.setFont(sans(12))
        self.a_facts.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.a_facts)
        row = QHBoxLayout()
        self.b_locate = QPushButton("Locate…")
        self.b_locate.setIcon(icon("search", self.theme["text-2"], 16))
        self.b_locate.setToolTip("Point to where the file is now; others that moved the same way are found too")
        self.b_locate.clicked.connect(self.locate_selected)
        self.b_reveal = QPushButton("Show in folder")
        self.b_reveal.setIcon(icon("folder", self.theme["text-2"], 16))
        self.b_reveal.clicked.connect(self._reveal_selected)
        self.b_forget = QPushButton("Remove from Library")
        self.b_forget.setProperty("variant", "ghost")
        self.b_forget.setToolTip("Take it out of the Library. The file itself stays where it is.  (Del)")
        self.b_forget.clicked.connect(self.remove_assets)
        for b in (self.b_locate, self.b_reveal):
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(self.b_forget)
        row.addStretch(1)
        v.addLayout(row)
        v.addStretch(1)
        self.details.addWidget(box)
        return self.details

    def _footer(self) -> QWidget:
        bar = QFrame(objectName="aboutFoot")
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(24, 10, 20, 12)
        hl.setSpacing(8)
        self.status = QLabel()
        self.status.setFont(mono(11))
        self.status.setProperty("class", "hint")
        self.status.setWordWrap(True)
        self.status.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        hl.addWidget(self.status, 1)
        self.b_folder = QPushButton("Show folder")
        self.b_folder.setIcon(icon("folder", self.theme["text-2"], 16))
        self.b_folder.setToolTip(f"Models go to {display_path(self.cat.folder)} (Setup › Storage changes it); tools "
                                 "write their outputs beside them.")
        self.b_folder.clicked.connect(self._show_folder)
        hl.addWidget(self.b_folder)
        self.b_cancel = QPushButton("Cancel")
        self.b_cancel.clicked.connect(self._cancel_or_close)
        hl.addWidget(self.b_cancel)
        self.b_use = QPushButton("Use" if self.mode == "picker" else "Open in…")
        self.b_use.setProperty("variant", "primary")
        if self.mode == "picker":
            self.b_use.setDefault(True)
        else:
            self.b_use.setIcon(icon("send", self.theme["on-accent"], 16))
            self.b_use.setToolTip("Open the chosen files in a tool that takes them, or add them to the workflow")
            self.b_cancel.hide()
        self.b_use.clicked.connect(self.use)
        hl.addWidget(self.b_use)
        return bar

    # ================================================================== state
    def _restore(self) -> None:
        want = self.view_state.get("category", ALL)
        if not self.accept.catalogue and not str(want).startswith("mine:"):
            want = A.ALL
        if self.mode == "picker" and self.accept.catalogue is False:
            want = A.ALL
        kind = self.view_state.get("kind", "all")
        if self.mode == "picker" and self.accept.assets and kind not in self.accept.assets:
            kind = self.accept.assets[0] if len(self.accept.assets) == 1 else "all"
        self.type_seg.set_value(kind)
        self.a_proxy.set(kind=kind)
        it = self.rail_items.get(want) or self.rail_items.get(ALL if self.accept.catalogue else A.ALL)
        self.rail.setCurrentItem(it)
        last = self.view_state.get("model")
        if self.section == CATALOGUE and last:
            r = self.list_model.row_of(last)
            idx = self.proxy.mapFromSource(self.list_model.index(r)) if r >= 0 else QModelIndex()
            if idx.isValid():
                self.grid.setCurrentIndex(idx)
                self.grid.scrollTo(idx)
        if self.section == MINE and self.view_state.get("asset"):
            self.select_asset(self.view_state["asset"])
        g, px = self.current_grid()
        if not g.selectionModel().hasSelection() and px.rowCount():
            g.setCurrentIndex(px.index(0, 0))
        self._selection_changed()
        QTimer.singleShot(0, self.check_assets)

    def save_state(self) -> None:
        sel = self.selected_models()
        asel = self.selected_assets()
        cur = self.rail.currentItem()
        self.view_state.update({"category": cur.data(Qt.UserRole) if cur else ALL, "size": self.card_size,
                                "kind": self.a_proxy.kind,
                                "model": sel[0].id if sel else self.view_state.get("model"),
                                "asset": asel[0].id if asel else self.view_state.get("asset")})
        self.ctx.settings.set(self.state_key, self.view_state)
        try:
            self.ctx.settings.save()
        except OSError:
            pass

    def current_grid(self):
        return (self.grid, self.proxy) if self.section == CATALOGUE else (self.a_grid, self.a_proxy)

    def _set_section(self, section: str) -> None:
        self.section = section
        cat = section == CATALOGUE
        self.grids.setCurrentIndex(0 if cat else 1)
        self.details.setCurrentIndex(0 if cat else 1)
        self.show_seg.setVisible(cat)
        self.type_seg.setVisible(not cat)
        self.mine_bar.setVisible(not cat)
        self.b_folder.setVisible(cat)
        self.search.setPlaceholderText("Search names, artists, tags…" if cat else
                                       "Search names, files, folders, tags, notes…  type:dem  tag:…")
        n = len(self.cat.models())
        if cat:
            self.sub.setText(f"Atlas catalogue: {n} models to try the tools with. Pick a category, then a model.")
        else:
            self.sub.setText("My assets: your own files, kept where they are. Drop files or folders here to add them.")

    def _say(self, text: str, tone: str = "") -> None:
        self.status.setText(text)
        self.status.setProperty("class", "warning" if tone in ("warning", "danger") else "hint")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def _filter(self, **kw) -> None:
        self.proxy.set(**kw)
        self.empty.setVisible(self.proxy.rowCount() == 0)
        if self.proxy.rowCount() and not self.grid.selectionModel().hasSelection():
            self.grid.setCurrentIndex(self.proxy.index(0, 0))
        self._also()

    def _afilter(self, **kw) -> None:
        self.a_proxy.set(**kw)
        self._empty_assets()
        if self.a_proxy.rowCount() and not self.a_grid.selectionModel().hasSelection():
            self.a_grid.setCurrentIndex(self.a_proxy.index(0, 0))
        self._selection_changed()
        self._also()

    def _empty_assets(self) -> None:
        n = self.a_proxy.rowCount()
        if n:
            self.a_empty.hide()
            return
        if not self.hub.lib.assets:
            text = ("Nothing here yet. Drop 3D models, images, DEMs or SVG drawings here, or use Add files… "
                    "They stay where they are: the Library only keeps a link to them.")
        elif self.a_proxy.scope == A.MISSING:
            text = "Every file is where the Library expects it."
        elif self.a_proxy.scope == A.FAV:
            text = "No favourites yet: star an asset in its details to find it here."
        else:
            text = "Nothing matches. Clear the search, or show every type."
        self.a_empty.setText(text)
        self.a_empty.show()

    def _search_changed(self, text: str) -> None:
        self.proxy.set(query=text)
        self.empty.setVisible(self.proxy.rowCount() == 0)
        self.a_proxy.set(query=text)
        self._empty_assets()
        g, px = self.current_grid()
        if px.rowCount() and not g.selectionModel().hasSelection():
            g.setCurrentIndex(px.index(0, 0))
        self._selection_changed()
        self._also()

    def _also(self) -> None:
        """When the search finds things in the other section too: a link there."""
        q = self.search.text().strip()
        if not q:
            self.also.hide()
            return
        if self.section == CATALOGUE:
            n = sum(1 for a in self.hub.lib.assets if self.a_proxy.accepts(a, kind=False, scope=False))
            where, target = "My assets", A.ALL
        else:
            n = len(self.cat.models(query=q)) if self.accept.catalogue else 0
            where, target = "the catalogue", ALL
        if not n:
            self.also.hide()
            return
        self.also.setText(f"<a href='{target}' style='color:{self.theme['accent-text']}; text-decoration:none'>"
                          f"Also {n} in {where} ›</a>")
        self.also.show()

    def _go_other(self, target: str) -> None:
        if target == A.ALL:
            self.type_seg.set_value("all")
            self.a_proxy.set(kind="all")
        it = self.rail_items.get(target)
        if it is not None:
            self.rail.setCurrentItem(it)

    def _type_picked(self, kind) -> None:
        self._afilter(kind=kind)

    def _rail_counts(self) -> None:
        counts = len(self.hub.lib.assets)
        missing = len(self.hub.missing()) if self.hub.statuses else 0
        favs = sum(1 for a in self.hub.lib.assets if a.favourite)
        self.rail_items[A.ALL].setText(f"All assets   {counts}")
        self.rail_items[A.FAV].setText(f"Favourites   {favs}" if favs else "Favourites")
        it = self.rail_items[A.MISSING]
        it.setText(f"Missing   {missing}")
        it.setIcon(icon("warn", self.theme["warning"], 20, active=self.theme["accent-text"]))
        it.setHidden(missing == 0 and self.rail.currentItem() is not it)

    def _rail_changed(self, cur, _prev=None) -> None:
        if cur is None:
            return
        key = cur.data(Qt.UserRole)
        if key == HEAD:
            return
        if str(key).startswith("mine:"):
            self._set_section(MINE)
            titles = {A.ALL: ("My assets", "Your own files. They stay where they are: the Library keeps a link to "
                                           "each, with its picture and numbers."),
                      A.FAV: ("Favourites", "The assets you starred."),
                      A.RECENT: ("Recently used", "The assets you used last, newest first."),
                      A.MISSING: ("Missing", "Files that are no longer where they were. Locate… one, and those "
                                             "that moved with it are found too; or Find missing… in a folder.")}
            t, b = titles[key]
            self.cat_title.setText(t)
            self.cat_blurb.setText(b)
            self.a_grid.clearSelection()
            self._afilter(scope=key)
            self.a_grid.scrollToTop()
            return
        self._set_section(CATALOGUE)
        if key == ALL:
            self.cat_title.setText("All models")
            self.cat_blurb.setText("Every model in the Atlas catalogue. Those marked “in the app” are ready at once; "
                                   "the others download once, then stay.")
        elif key == RECENT:
            self.cat_title.setText("Recently used")
            self.cat_blurb.setText("The models you used last, newest first.")
        else:
            c = self.cat.category(key)
            self.cat_title.setText(c.name)
            self.cat_blurb.setText(c.blurb)
        self.grid.clearSelection()
        self._filter(category=key)
        self.grid.scrollToTop()
        self._selection_changed()

    def _resize_cards(self, v: int) -> None:
        self.card_size = v
        self.delegate.cache.clear()
        self.a_delegate.cache.clear()
        self.grid.doItemsLayout()
        self.a_grid.doItemsLayout()

    # ================================================================== selection and details
    def selected_models(self) -> list:
        rows = sorted(self.grid.selectionModel().selectedIndexes(), key=lambda i: i.row())
        return [i.data(ROLE_MODEL) for i in rows]

    def selected_assets(self) -> list:
        rows = sorted(self.a_grid.selectionModel().selectedIndexes(), key=lambda i: i.row())
        return [i.data(A.ROLE_ASSET) for i in rows]

    def selected(self) -> list:
        return self.selected_models() if self.section == CATALOGUE else self.selected_assets()

    def select_asset(self, aid: str) -> bool:
        r = self.a_model.row_of(aid)
        idx = self.a_proxy.mapFromSource(self.a_model.index(r)) if r >= 0 else QModelIndex()
        if idx.isValid():
            self.a_grid.setCurrentIndex(idx)
            self.a_grid.scrollTo(idx)
            return True
        return False

    def _selection_changed(self, *_a) -> None:
        sel = self.selected()
        n = len(sel)
        idle = self._worker is None
        self.b_use.setEnabled(n > 0 and idle)
        if self.mode == "picker":
            what = "model" if self.section == CATALOGUE else "file"
            self.b_use.setText(f"Use {what}" if n <= 1 else f"Use {n} {what}s")
        if self.section == CATALOGUE:
            need = [m for m in sel if self.list_model.state.get(m.id) == "remote"]
            total = sum(m.bytes for m in need)
            if idle:
                self._say(f"{len(need)} to download, {size_text(total)}." if need else ("" if n else "Pick a model."))
            if n != 1:
                self._show_many(sel)
            else:
                self._show(sel[0])
        else:
            if idle:
                gone = [a for a in sel if self.hub.unavailable(a)]
                self._say(f"{len(gone)} of these files cannot be found: Locate… them first." if gone else
                          ("" if n else ("Pick a file." if self.a_proxy.rowCount() else "")))
            self._show_asset(sel)

    def _show_many(self, sel) -> None:
        self.big.set_pixmap(None)
        self.stage_note.setText("")
        self.d_name.setText(f"{len(sel)} models" if sel else "")
        self.d_desc.setText(", ".join(m.name for m in sel[:8]) + ("…" if len(sel) > 8 else ""))
        self.d_facts.setText("")
        self.b_get.setVisible(any(self.list_model.state.get(m.id) == "remote" for m in sel))
        self.b_remove.setVisible(False)

    def _show(self, m) -> None:
        state = self.list_model.state.get(m.id)
        self.d_name.setText(m.name)
        self.d_desc.setText(m.description)
        accent = self.theme["accent-text"]
        facts = []
        if m.author:
            facts.append(f"<b>{_esc(m.author)}</b>" + (f", {_esc(m.made)}" if m.made else ""))
        elif m.made:
            facts.append(_esc(m.made))
        if m.generator:
            facts.append("Made by Atlas Toolkit from its equations (CC0, free for anything).")
        elif m.credit:
            facts.append("Scan or model: " + _esc(m.credit))
        lic = m.license
        if m.license_url:
            lic = f'<a href="{m.license_url}" style="color:{accent}">{_esc(m.license)}</a>'
        if not m.generator:
            src = f' · <a href="{m.source_url}" style="color:{accent}">source</a>' if m.source_url else ""
            facts.append(f"Licence: {lic}{src}")
        size = size_text(m.bytes) + " to download" if state == "remote" else ""
        facts.append(f"<span style='font-family:\"Geist Mono\"'>{m.triangles:,} triangles".replace(",", " ")
                     + (f" · {size}" if size else "") + "</span>")
        if m.changes:
            facts.append(f"<span style='color:{self.theme['text-3']}'>Changed: {_esc(m.changes)}</span>")
        self.d_facts.setText("<br>".join(facts))
        self.b_get.setVisible(state == "remote")
        self.b_get.setEnabled(self._worker is None)
        self.b_remove.setVisible(state == "local" and m.kind == "remote")
        self.big.set_pixmap(QPixmap(str(self.cat.thumbnail(m))))
        self.stage_note.setText({"remote": "Downloads when you use it, then stays on this computer.",
                                 "bundled": "Comes with the app: ready at once.",
                                 "local": "On this computer: ready at once."}.get(state, ""))

    def _show_asset(self, sel) -> None:
        self._loading_details = True
        try:
            one = sel[0] if len(sel) == 1 else None
            for w in (self.a_name, self.a_star, self.a_kind, self.a_tags, self.a_notes):
                w.setEnabled(one is not None)
            self.b_locate.setVisible(bool(sel) and any(self.hub.unavailable(a) for a in sel))
            self.b_reveal.setEnabled(bool(sel) and not all(self.hub.unavailable(a) for a in sel))
            self.b_forget.setEnabled(bool(sel))
            self.b_forget.setText("Remove from Library" if len(sel) <= 1 else f"Remove {len(sel)} from Library")
            if one is None:
                self.a_big.set_pixmap(None)
                self.a_name.setText(f"{len(sel)} files" if sel else "")
                self.a_star.setChecked(False)
                self.a_kind.clear()
                self.a_tags.setText("")
                self.a_notes.setPlainText("")
                self.a_state.setText("")
                self.a_facts.setText(", ".join(a.title for a in sel[:8]) + ("…" if len(sel) > 8 else ""))
                self._star_icon()
                return
            a = one
            tp = self.hub.lib.thumb_path(a)
            self.a_big.set_pixmap(QPixmap(str(tp)) if tp and tp.is_file() else None)
            self.a_name.setText(a.title)
            self.a_star.setChecked(a.favourite)
            self._star_icon()
            self.a_kind.clear()
            ext = Path(a.path).suffix.lower()
            for k in ORDER:
                if ext in KINDS[k][2]:
                    self.a_kind.addItem(kind_label(k), k)
            self.a_kind.setCurrentIndex(max(0, self.a_kind.findData(a.kind)))
            self.a_kind.setEnabled(self.a_kind.count() > 1)
            self.tag_model.setStringList(self.hub.lib.tags())
            self.a_tags.setText(", ".join(a.tags))
            self.a_notes.setPlainText(a.notes)
            st = self.hub.status_of(a)
            warn = self.theme["warning"]
            self.a_state.setText({
                "missing": f"<span style='color:{warn}'>Missing: the file is not where it was. Locate… it, or "
                           "remove it from the Library.</span>",
                "offline": f"<span style='color:{warn}'>Offline: the drive it is on is not connected. Connect "
                           "it, or Locate… the file elsewhere.</span>",
            }.get(st, "Reading the file…" if not a.stats and a.id not in self.hub.errors else ""))
            if a.id in self.hub.errors and st not in ("missing", "offline"):
                self.a_state.setText(f"<span style='color:{warn}'>Atlas could not read this file: "
                                     f"{_esc(self.hub.errors[a.id])}</span>")
            mono_style = "font-family:\"Geist Mono\""
            facts = []
            if a.stats:
                facts.append(f"<span style='{mono_style}'>{_esc(summary(a.kind, a.stats))}</span>")
            facts.append(f"<span style='color:{self.theme['text-3']}'>{_esc(display_path(a.path))}</span>")
            if a.made_with:
                t = self.ctx.registry.tools.get(a.made_with)
                facts.append(f"Made with {_esc(t.name if t else a.made_with)}")
            facts.append(f"<span style='color:{self.theme['text-3']}'>Added {_esc(a.added[:10])}"
                         + (f" · used {_esc(a.used[:10])}" if a.used else "") + "</span>")
            self.a_facts.setText("<br>".join(facts))
        finally:
            self._loading_details = False

    def _star_icon(self) -> None:
        on = self.a_star.isChecked()
        self.a_star.setIcon(icon("star", self.theme["highlight" if on else "text-3"], 18))

    # ------------------------------------------------------------------ editing an asset
    def _one(self):
        sel = self.selected_assets()
        return sel[0] if len(sel) == 1 else None

    def _name_edited(self) -> None:
        a = self._one()
        if a is None or self._loading_details:
            return
        text = self.a_name.text().strip()
        name = "" if text in ("", Path(a.path).stem) else text
        if name != a.name:
            self.hub.update(a.id, name=name)

    def _star_toggled(self, on: bool) -> None:
        self._star_icon()
        a = self._one()
        if a is None or self._loading_details or on == a.favourite:
            return
        self.hub.update(a.id, favourite=on)
        self._rail_counts()

    def _kind_picked(self, _i) -> None:
        a = self._one()
        k = self.a_kind.currentData()
        if a is None or not k or k == a.kind:
            return
        self.hub.update(a.id, kind=k)
        self._show_asset([a])

    def _tags_edited(self) -> None:
        a = self._one()
        if a is None or self._loading_details:
            return
        from ...core.library import _tags
        tags = _tags(self.a_tags.text())
        if tags != a.tags:
            self.hub.update(a.id, tags=tags)

    def _notes_edited(self) -> None:
        a = self._one()
        if a is None:
            return
        text = self.a_notes.toPlainText()
        if text != a.notes:
            self.hub.update(a.id, notes=text)

    # ------------------------------------------------------------------ my assets: adding, checking, fixing
    def _assets_changed(self) -> None:
        keep = [a.id for a in self.selected_assets()]
        self.a_model.reset()
        self.a_proxy.sort(0)
        for aid in keep:
            self.select_asset(aid)
        self._rail_counts()
        self._empty_assets()
        self._selection_changed()
        self._also()

    def _asset_changed(self, aid: str) -> None:
        self.a_model.refresh(aid)
        self.a_grid.viewport().update()
        if any(a.id == aid for a in self.selected_assets()) and not self.a_notes.hasFocus() \
                and not self.a_name.hasFocus() and not self.a_tags.hasFocus():
            self._show_asset(self.selected_assets())
        self._rail_counts()

    def check_assets(self) -> None:
        """Look again at every file (moved, changed, back online) and queue the pictures still to make."""
        self.hub.check()
        self._rail_counts()
        self.a_grid.viewport().update()
        if self.section == MINE:
            self._show_asset(self.selected_assets())

    def add_paths(self, paths: list, source: str = "") -> object:
        res = self.hub.add(paths, source=source)
        it = self.rail_items.get(A.ALL)
        if self.section != MINE and it is not None:
            self.rail.setCurrentItem(it)
        if res.added and self.type_seg.value() not in ("all", res.added[0].kind):
            self.type_seg.set_value("all")
            self._afilter(kind="all")
        if res.added or res.already:
            self.a_grid.clearSelection()
            for a in (res.added or res.already):
                r = self.a_model.row_of(a.id)
                idx = self.a_proxy.mapFromSource(self.a_model.index(r)) if r >= 0 else QModelIndex()
                if idx.isValid():
                    self.a_grid.selectionModel().select(idx, QItemSelectionModel.Select)
                    self.a_grid.scrollTo(idx)
        self._say(res.text(), "warning" if res.unsupported and not res.added else "")
        return res

    def add_files(self) -> None:
        exts = sorted({x for v in KINDS.values() for x in v[2]})
        flt = "3D models, images, DEMs, SVG (" + " ".join(f"*{x}" for x in exts) + ");;All files (*.*)"
        files, _ = QFileDialog.getOpenFileNames(self, "Add to My assets", self.ctx.settings.get("library_dir", ""),
                                                flt)
        if files:
            self.ctx.settings.set("library_dir", str(Path(files[0]).parent))
            self.add_paths(files)

    def add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Add every asset in a folder",
                                                  self.ctx.settings.get("library_dir", ""))
        if folder:
            self.ctx.settings.set("library_dir", folder)
            self.add_paths([folder])

    def locate_selected(self) -> None:
        gone = [a for a in self.selected_assets() if self.hub.unavailable(a)]
        if not gone:
            return
        a = gone[0]
        ext = Path(a.path).suffix
        start = self.ctx.settings.get("library_dir", "")
        path, _ = QFileDialog.getOpenFileName(self, f"Where is {a.file_name} now?", start,
                                              f"{a.file_name} (*{ext});;All files (*.*)")
        if not path:
            return
        mapping = self.hub.relink(a, path)
        n = len(mapping)
        self._say(f"Found {a.file_name}" + (f", and {n - 1} more that moved with it." if n > 1 else "."), "")
        self.select_asset(a.id)

    def find_missing(self) -> None:
        from ...core.project import FileStatus
        from ..project_files import MissingFilesDialog
        self.hub.check()
        gone = self.hub.missing()
        if not gone:
            self._say("Every file is where the Library expects it.")
            self._rail_counts()
            return
        items = [FileStatus(a.path, how="missing", users=["My assets"]) for a in gone]
        dlg = MissingFilesDialog(self.window(), items, {a.path: a.size for a in gone}, self.theme,
                                 title="Missing assets", opening=False)
        if dlg.exec() and dlg.mapping:
            self.hub.apply(dict(dlg.mapping))
            self._say(f"Found {len(dlg.mapping)} of {len(gone)} missing files.")

    def remove_assets(self) -> None:
        sel = self.selected_assets()
        if not sel or self.section != MINE:
            return
        what = f"“{sel[0].title}”" if len(sel) == 1 else f"{len(sel)} assets"
        box = QMessageBox(QMessageBox.Question, "Remove from Library",
                          f"Remove {what} from the Library?",
                          QMessageBox.Cancel, self.window())
        box.setInformativeText("Only the Library's link, picture and notes go. The files stay where they are.")
        ok = box.addButton("Remove", QMessageBox.AcceptRole)
        box.setDefaultButton(ok)
        box.exec()
        if box.clickedButton() is not ok:
            return
        n = self.hub.remove([a.id for a in sel])
        self._say(f"Removed {n} from the Library. The files are where they were.")

    def _reveal_selected(self) -> None:
        sel = [a for a in self.selected_assets() if not self.hub.unavailable(a)]
        if sel:
            reveal(Path(sel[0].path))

    def _asset_menu(self, pos) -> None:
        idx = self.a_grid.indexAt(pos)
        if not idx.isValid():
            m = QMenu(self)
            m.addAction(icon("plus", self.theme["text-2"], 16), "Add files…", self.add_files)
            m.addAction(icon("folder", self.theme["text-2"], 16), "Add folder…", self.add_folder)
            m.exec(self.a_grid.viewport().mapToGlobal(pos))
            return
        if not self.a_grid.selectionModel().isSelected(idx):
            self.a_grid.setCurrentIndex(idx)
        sel = self.selected_assets()
        th = self.theme["text-2"]
        m = QMenu(self)
        ok = [a for a in sel if not self.hub.unavailable(a)]
        if self.mode == "picker":
            m.addAction(icon("check", th, 16), self.b_use.text(), self.use).setEnabled(bool(ok))
        else:
            self.fill_open_menu(m.addMenu(icon("send", th, 16), "Open in"), [a.path for a in ok], sel)
        if any(self.hub.unavailable(a) for a in sel):
            m.addAction(icon("search", th, 16), "Locate…", self.locate_selected)
        m.addAction(icon("folder", th, 16), "Show in folder", self._reveal_selected).setEnabled(bool(ok))
        if len(sel) == 1:
            a = sel[0]
            m.addAction(icon("star", th, 16), "Remove the star" if a.favourite else "Favourite",
                        lambda: self.a_star.setChecked(not a.favourite))
        m.addSeparator()
        m.addAction(icon("trash", th, 16), "Remove from Library…", self.remove_assets)
        m.exec(self.a_grid.viewport().mapToGlobal(pos))

    def fill_open_menu(self, menu: QMenu, paths: list, assets=()) -> None:
        """Tools that take these files, those made for their type first; then the workflow."""
        from ..home import tools_for
        kinds = {a.kind for a in assets}
        tools = tools_for(self.ctx.registry, paths, kinds)
        th = self.theme["text-2"]
        if not paths:
            menu.setEnabled(False)
            return
        for t in tools:
            menu.addAction(icon(t.icon, th, 16), f"{t.name}   ·  {t.io_badge}",
                           lambda tid=t.id: self._open_in(tid, paths, assets))
        if not tools:
            menu.addAction("No tool takes these files").setEnabled(False)
        open_workflow = getattr(self.ctx, "open_workflow", None)
        if open_workflow is not None:
            menu.addSeparator()
            menu.addAction(icon("pipeline", th, 16), "Add to the workflow's files",
                           lambda: self._to_workflow(paths, assets))

    def _open_in(self, tool_id: str, paths: list, assets=()) -> None:
        self.hub.used([a.id for a in assets])
        self.ctx.open_tool(tool_id, list(paths))

    def _to_workflow(self, paths: list, assets=()) -> None:
        self.hub.used([a.id for a in assets])
        self.ctx.open_workflow(paths=list(paths))

    # ================================================================== using
    def use(self) -> None:
        sel = self.selected()
        if not sel or self._worker is not None:
            return
        if not self.multiple:
            sel = sel[:1]
        if self.section == CATALOGUE:
            self._fetch(sel, then_use=True)
            return
        self.hub.check(sel)
        gone = [a for a in sel if self.hub.unavailable(a)]
        if gone:
            self._say(f"{gone[0].file_name} cannot be found" + (f" (and {len(gone) - 1} more)" if len(gone) > 1
                                                                else "") + ": Locate… it first.", "warning")
            self.a_grid.viewport().update()
            self._show_asset(self.selected_assets())
            return
        self.paths = [a.path for a in sel]
        if self.mode == "picker":
            self.hub.used([a.id for a in sel])
            self.used.emit(list(self.paths))
            return
        self._open_menu(list(self.paths), sel)

    def _open_menu(self, paths: list, assets=()) -> QMenu:
        """Open in…: above the footer's button (it sits at the window's bottom edge)."""
        m = QMenu(self)
        self.fill_open_menu(m, paths, assets)
        self.open_menu = m
        m.exec(self.b_use.mapToGlobal(QPoint(0, -m.sizeHint().height())))
        return m

    def _get_selected(self) -> None:
        sel = [m for m in self.selected_models() if self.list_model.state.get(m.id) == "remote"]
        if sel:
            self._fetch(sel, then_use=False)

    def _fetch(self, models: list, then_use: bool) -> None:
        self._cancel.clear()
        self._errors = []
        self._fetched_paths = {}
        self._then_use = then_use
        self._order = [m.id for m in models]
        for m in models:
            if self.list_model.state.get(m.id) != "local":
                self.list_model.busy[m.id] = ("waiting", 0.0)
        self._ticker.start()
        self.b_use.setEnabled(False)
        self.b_get.setEnabled(False)
        self.b_cancel.setText("Stop")
        self.b_cancel.show()

        def work():
            ok = True
            for m in models:
                if self._cancel.is_set():
                    ok = False
                    break
                try:
                    path = self.cat.ensure(
                        m, progress=lambda stage, frac, mid=m.id: _emit(self.news.progressed, mid, stage, frac),
                        cancelled=self._cancel.is_set)
                    _emit(self.news.fetched, m.id, str(path))
                except Exception as e:
                    ok = False
                    _emit(self.news.failed, m.id, _readable(e))
                    if getattr(e, "kind", "") == "cancelled":
                        break
            _emit(self.news.done, ok and not self._cancel.is_set())
        self._worker = threading.Thread(target=work, daemon=True)
        self._worker.start()
        self._say("Getting the models ready…")

    def _progressed(self, mid: str, stage: str, frac) -> None:
        self.list_model.busy[mid] = (stage, frac)
        m = self.cat.get(mid)
        pct = f" {frac * 100:.0f}%" if frac is not None else ""
        self._say(f"{stage.capitalize()} {m.name}…{pct}")

    def _fetched(self, mid: str, path: str) -> None:
        self.list_model.busy.pop(mid, None)
        self._fetched_paths[mid] = path
        self.list_model.refresh(mid)

    def _failed(self, mid: str, message: str) -> None:
        self.list_model.busy.pop(mid, None)
        self._errors.append((mid, message))
        self.list_model.refresh(mid)

    def _done(self, ok: bool) -> None:
        self._worker = None
        self._ticker.stop()
        self.list_model.busy.clear()
        self.grid.viewport().update()
        self.b_cancel.setText("Cancel")
        self.b_cancel.setVisible(self.mode == "picker")
        if self._errors:
            mid, msg = self._errors[0]
            self._say(f"{self.cat.get(mid).name}: {msg}", "warning")
        elif not ok:
            self._say("Stopped. What was already fetched stays on this computer.")
        self._selection_changed()
        if ok and not self._errors and self._then_use:
            self.paths = [self._fetched_paths[i] for i in self._order if i in self._fetched_paths]
            recent = list(self._order) + [i for i in self.proxy.recent if i not in self._order]
            self.proxy.recent = recent[:RECENT_MAX]
            self.ctx.settings.set("catalogue_recent", recent[:RECENT_MAX])
            self.save_state()
            if self.mode == "picker":
                self.used.emit(list(self.paths))
            else:
                self._open_menu(list(self.paths))

    def busy(self) -> bool:
        return self._worker is not None

    def stop(self, wait: float = 5.0) -> None:
        if self._worker is not None:
            self._cancel.set()
            self._worker.join(wait)
            self._worker = None

    def _cancel_or_close(self) -> None:
        if self._worker is not None:
            self._cancel.set()
            self._say("Stopping…")
            return
        self.cancelled.emit()

    def _remove_selected(self) -> None:
        for m in self.selected_models():
            if self.list_model.state.get(m.id) == "local" and m.kind == "remote":
                self.cat.remove(m)
                self.list_model.refresh(m.id)
        self._selection_changed()

    def _show_folder(self) -> None:
        self.cat.folder.mkdir(parents=True, exist_ok=True)
        reveal(self.cat.folder)

    # ================================================================== drops
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            e.acceptProposedAction()
            self.add_paths(paths)

    def retheme(self, theme) -> None:
        self.theme = theme
        self.delegate.cache.clear()
        self.a_delegate.cache.clear()
        self.grid.viewport().update()
        self.a_grid.viewport().update()
        self._star_icon()
        self._rail_counts()
