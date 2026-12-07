"""
The Model viewer: a full-size window to look a 3D model of the Library over (a catalogue model or one of My assets),
opened from the Library browser (ui/library/browser.py: double-click, Space, right-click › View in 3D…, the details'
button). One window per file (open_viewer raises the one already open); several can be open at once, and they are
not modal, so the Library and the picker stay usable.

    toolbar   Front Back Left Right Top Bottom Iso · Fit · Persp./Ortho · Display · Draft/Balanced/Full ·
              Upright/Stored · Save image… · ? · side panel · full screen
    viewport  the MeshView (ui/widgets/mesh_view.py, already guarded for OpenGL that cannot draw), with an axis
              triad bottom-left (click an axis to look from it) and the HUD bottom-right: what is shown of the
              model, at which level, and what is being worked out
    panel     Model (name, source, file), Geometry (counts, size, area, volume), Health (geom.repair's diagnosis:
              Show problems, Open in Repair Mesh), Display (level, faces shown, times); each section folds

Quality (geom/model_stats.py): a big model starts at a lighter level (Draft 150 000 triangles, Balanced 600 000,
Full everything) chosen from its size. The file is read in a thread: its numbers show first, then a rough copy at
once (vertex clustering), then the level itself (quadric decimation) is swapped in without moving the camera.
Levels are kept, so switching back is instant. The health check runs in the background too (by itself up to 2
million triangles, on request above).

Keys: arrows orbit 15°, Shift+arrows pan, + / - zoom, 1 / 3 / 7 front / right / top (Ctrl: the opposite side),
5 perspective or ortho, W the next display style, F fit, Home the starting view, F11 full screen, Esc leaves it,
Space closes the window (quick look). Mouse: drag orbits, right-, middle- or Shift-drag pans, wheel zooms,
double-click fits.
"""
from __future__ import annotations

import math
import os
import time
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu,
                               QPushButton, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget,
                               QWidgetAction)

from ...core.paths import display_path, reveal
from ...geom import model_stats as ms
from ...geom.mesh import MeshData
from ..catalogue import _esc
from ..theme import icon, mono, qcolor, sans
from ..widgets.common import Segmented, apply_icon, hint, icon_button, section_head
from ..widgets.mesh_view import DISPLAY, STYLES, MeshView, display_menu, open_text
from .jobs import Jobs

# (key, label, (azimuth, elevation) of the 3D view, keys) in Atlas's frame: Z up, the front toward -Y
VIEWS = [("front", "Front", (-90.0, 0.0), "1"), ("back", "Back", (90.0, 0.0), "Ctrl+1"),
         ("left", "Left", (180.0, 0.0), "Ctrl+3"), ("right", "Right", (0.0, 0.0), "3"),
         ("top", "Top", (-90.0, 90.0), "7"), ("bottom", "Bottom", (-90.0, -90.0), "Ctrl+7"),
         ("iso", "Iso", (-50.0, 28.0), "Home")]
VIEW = {k: angles for k, _t, angles, _keys in VIEWS}
ORBIT_STEP = 15.0
PAN_STEP = 40.0                 # pixels
ZOOM_STEP = 0.85
PANEL_W = 300
SECTIONS = ("model", "geometry", "health", "display")

_OPEN: dict = {}


@dataclass
class Source:
    """What a viewer shows: a file, its title, and where it comes from (an asset of mine, a catalogue model)."""
    path: str
    title: str = ""
    kind: str = "file"                 # asset | catalogue | file
    asset: object = None               # core.library.Asset
    model: object = None               # core.catalogue.Model
    category: str = ""                 # the catalogue category's name
    triangles: int = 0                 # known before reading (catalogue, the asset's stats): picks the start level

    @property
    def key(self) -> str:
        return os.path.normcase(os.path.abspath(self.path))


def open_viewer(ctx, source: Source, parent=None) -> "ModelViewer":
    """The viewer for this file: the one already open, raised, or a new one."""
    w = _OPEN.get(source.key)
    if w is not None:
        try:
            if w.isMinimized():
                w.showNormal()
            w.show()
            w.raise_()
            w.activateWindow()
            return w
        except RuntimeError:                # its window was deleted
            _OPEN.pop(source.key, None)
    w = ModelViewer(ctx, source, parent)
    _OPEN[source.key] = w
    w.show()
    w.raise_()
    w.activateWindow()
    return w


def viewer_for(path) -> "ModelViewer | None":
    w = _OPEN.get(os.path.normcase(os.path.abspath(str(path))))
    try:
        return w if w is not None and w.isVisible() else None
    except RuntimeError:
        return None


def open_viewers() -> list:
    return list(_OPEN.values())


def _placed(V, R) -> np.ndarray:
    return np.asarray(V, np.float32) if R is None else (np.asarray(V, np.float64) @ R.T).astype(np.float32)


def _bounds(V, R) -> tuple:
    P = np.asarray(V, np.float64) if R is None else np.asarray(V, np.float64) @ R.T
    if not len(P):
        return ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
    return tuple(map(float, P.min(0))), tuple(map(float, P.max(0)))


def load(path) -> dict:
    """Read a model for the viewer (in a thread): its full arrays, numbers, upright turn, open edges and the
    bounds in both frames."""
    from ...geom import orient
    from ...geom.mesh import OPEN_EDGES_MAX_FACES, load_mesh, open_edge_segments
    from ...geom.surface import polygon_data
    t0 = time.perf_counter()
    mesh = load_mesh(path)
    poly = polygon_data(mesh)
    V = np.asarray(mesh.vertices, np.float64)
    F = np.asarray(mesh.faces, np.int64)
    st = ms.stats(V, F, path, len(poly["faces"]) if poly else None)
    R, how = orient.start_rotation(path, np.ptp(V, axis=0) if len(V) else None)
    opened = open_edge_segments(V, F) if len(F) <= OPEN_EDGES_MAX_FACES else None
    return {"V": V, "F": F, "stats": st, "R": np.asarray(R, np.float64), "how": how, "open": opened,
            "bounds": {True: _bounds(V, R), False: st.bounds}, "seconds": time.perf_counter() - t0}


def check_health(V, F) -> tuple:
    """The diagnosis (geom/repair.py) and the segments where the problems are."""
    from ...geom import repair
    d = repair.diagnose_arrays(V, F)
    segs = repair.problem_segments(SimpleNamespace(vertices=V, faces=F))
    return d, segs


# ============================================================================ overlays
class Triad(QWidget):
    """The axes as the camera sees them, bottom-left: X, Y and Z in the theme's danger, success and accent colours.
    Clicking an axis looks from its side (again: from the other side)."""
    SIZE = 92

    def __init__(self, viewer):
        super().__init__(viewer.stage)
        self.viewer = viewer
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Click an axis to look from it; again for the other side")
        self.tips: dict = {}

    def axes(self) -> list:
        """[(name, screen x, screen y, depth)] of the unit axes, from the view's azimuth and elevation."""
        az, el = (math.radians(a) for a in self.viewer.view.camera())
        right = np.array([-math.sin(az), math.cos(az), 0.0])
        up = np.array([-math.sin(el) * math.cos(az), -math.sin(el) * math.sin(az), math.cos(el)])
        toward = np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)])
        out = []
        for i, name in enumerate("xyz"):
            a = np.eye(3)[i]
            out.append((name, float(a @ right), float(a @ up), float(a @ toward)))
        return out

    def paintEvent(self, _e):
        th = self.viewer.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        r = self.width() / 2 - 16
        bg = qcolor(th["bg-1"])
        bg.setAlphaF(0.55)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawEllipse(c, r + 13, r + 13)
        colours = {"x": th["danger"], "y": th["success"], "z": th["accent"]}
        font = QFont(mono(10))
        font.setWeight(QFont.DemiBold)
        p.setFont(font)
        self.tips = {}
        for name, sx, sy, depth in sorted(self.axes(), key=lambda t: t[3]):    # far ones first
            col = qcolor(colours[name])
            end = QPointF(c.x() + sx * r, c.y() - sy * r)
            neg = QPointF(c.x() - sx * r * 0.55, c.y() + sy * r * 0.55)
            faded = qcolor(colours[name])
            faded.setAlphaF(0.35)
            p.setPen(QPen(faded, 1.5, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(c, neg)
            p.setPen(QPen(col, 2.2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(c, end)
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(end, 8.5, 8.5)
            p.setPen(qcolor(th["on-accent"]))
            p.drawText(QRectF(end.x() - 8, end.y() - 8, 16, 16), Qt.AlignCenter, name.upper())
            self.tips[name] = end
        p.end()

    def mouseReleaseEvent(self, e):
        if not self.tips:
            return
        pos = e.position()
        name, at = min(self.tips.items(), key=lambda kv: (kv[1].x() - pos.x()) ** 2 + (kv[1].y() - pos.y()) ** 2)
        if (at.x() - pos.x()) ** 2 + (at.y() - pos.y()) ** 2 <= 16 ** 2:
            self.viewer.look_along(name)


class Hud(QWidget):
    """Bottom-right: '412 000 of 2 400 000 triangles · Balanced', and below it what is being worked out."""

    def __init__(self, viewer):
        super().__init__(viewer.stage)
        self.viewer = viewer
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.lines: list[str] = []

    def set_lines(self, lines: list) -> None:
        self.lines = [x for x in lines if x]
        self.setVisible(bool(self.lines))
        fm = self.fontMetrics()
        w = max((fm.horizontalAdvance(x) for x in self.lines), default=0) + 24
        self.resize(int(w), int(fm.height() * len(self.lines) + 14))
        self.viewer._place_overlays()
        self.update()

    def paintEvent(self, _e):
        th = self.viewer.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        bg = qcolor(th["bg-1"])
        bg.setAlphaF(0.78)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
        p.fillPath(path, bg)
        p.setPen(QPen(qcolor(th["line"]), 1))
        p.drawPath(path)
        fm = self.fontMetrics()
        y = 7 + fm.ascent()
        for i, line in enumerate(self.lines):
            p.setPen(qcolor(th["text"] if i == 0 else th["text-3"]))
            p.drawText(QPointF(12, y), line)
            y += fm.height()
        p.end()


class _Head(QWidget):
    """A section's heading, the design system's section head (a micro-label and a hairline) with a fold chevron:
    a click folds or unfolds it. Checked = unfolded."""
    toggled = Signal(bool)

    def __init__(self, title: str):
        super().__init__()
        self._on = True
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 4, 0, 2)
        h.setSpacing(6)
        self.chevron = QLabel()
        self.chevron.setFixedSize(14, 14)
        h.addWidget(self.chevron)
        h.addWidget(section_head(title), 1)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Fold or unfold")

    def isChecked(self) -> bool:
        return self._on

    def setChecked(self, on: bool) -> None:
        if bool(on) != self._on:
            self._on = bool(on)
            self.toggled.emit(self._on)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.setChecked(not self._on)


class _Section(QWidget):
    """A side-panel section: a heading that folds it, and its rows."""

    def __init__(self, key: str, title: str, viewer):
        super().__init__()
        self.key = key
        self.viewer = viewer
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        self.head = _Head(title)
        self.head.toggled.connect(self._fold)
        v.addWidget(self.head)
        self.body = QWidget()
        self.parts = QVBoxLayout(self.body)
        self.parts.setContentsMargins(4, 0, 0, 4)
        self.parts.setSpacing(6)
        grid = QWidget()
        self.rows = QGridLayout(grid)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setHorizontalSpacing(12)
        self.rows.setVerticalSpacing(4)
        self.rows.setColumnStretch(1, 1)
        self.rows.setColumnMinimumWidth(0, 76)              # the sections' values line up
        self.parts.addWidget(grid)
        v.addWidget(self.body)
        self.values: dict = {}
        self.retheme()

    def add(self, w: QWidget, top: bool = False) -> None:
        """A widget of the section's own, above or below its rows (folded with them)."""
        if top:
            self.parts.insertWidget(0, w)
        else:
            self.parts.addWidget(w)

    def retheme(self) -> None:
        name = "down" if self.head.isChecked() else "right"
        self.head.chevron.setPixmap(icon(name, self.viewer.theme["text-3"], 14).pixmap(14, 14))

    def _fold(self, on: bool) -> None:
        self.body.setVisible(on)
        self.retheme()
        self.viewer._save_panel()

    def set_rows(self, rows: list) -> None:
        """[(name, value)] as two columns; a value may be rich text."""
        while self.rows.count():
            w = self.rows.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        self.values = {}
        for i, (name, value) in enumerate(rows):
            k = QLabel(name)
            k.setProperty("class", "hint")
            val = QLabel(value)
            val.setFont(mono(11))
            val.setWordWrap(True)
            val.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)     # wraps to the panel, never widens it
            val.setTextFormat(Qt.RichText)
            val.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
            val.linkActivated.connect(self.viewer._link)
            self.rows.addWidget(k, i, 0, Qt.AlignTop)
            self.rows.addWidget(val, i, 1)
            self.values[name] = val


# ============================================================================ the window
class ModelViewer(QDialog):
    """See the module's docstring. `level` is the quality asked for, `shown` the level on screen ("preview" while
    the rough copy stands in)."""

    def __init__(self, ctx, source: Source, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.source = source
        self.theme = ctx.theme
        self.settings = ctx.settings
        self.setObjectName("catalogueDialog")
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowFlags(Qt.Window | Qt.WindowTitleHint | Qt.WindowSystemMenuHint | Qt.WindowMinMaxButtonsHint
                            | Qt.WindowCloseButtonHint)
        self.setModal(False)
        self.setWindowTitle(f"{source.title or Path(source.path).name} · Model viewer")
        self.setMinimumSize(760, 480)
        self.V = self.F = None                  # the full model, as stored
        self.stats: ms.ModelStats | None = None
        self.R = None                           # its upright turn
        self.how = ""
        self.bounds: dict = {}
        self.opened = None                      # (segments, count) of open edges, or None
        self.preview = None                     # the rough copy (clustering)
        self.levels: dict = {}                  # level -> (V, F) float32 / int32, as stored
        self.level = ms.auto_level(source.triangles, self._file_bytes(), source.path)
        self.shown = ""                         # the level on screen, "preview" or ""
        self.working: set = set()               # jobs running: load, preview, level:<name>, health
        self.health = None
        self.problems = None
        self.error = ""
        self.note = ""                          # the last thing said (saved, a warning), in the HUD
        self.edge_note = ""
        self._picked = False                    # the user chose a quality
        self.times: dict = {}
        self._t0: dict = {}
        self.upright = True
        self.warned_full = False
        self.closed = False
        self.jobs = Jobs(self)
        self.jobs.finished.connect(self._job_done)
        self.jobs.failed.connect(self._job_failed)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._toolbar())
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.stage = QFrame(objectName="catalogueStage")
        st = QVBoxLayout(self.stage)
        st.setContentsMargins(0, 0, 0, 0)
        self.view = MeshView(self.theme)
        self.view.set_pan_button(Qt.RightButton)
        self.view.display.update(self.display())
        self.view.setMinimumSize(360, 300)
        self.view.camera_changed.connect(lambda *_a: self.triad.update())
        st.addWidget(self.view)
        body.addWidget(self.stage, 1)
        body.addWidget(self._panel())
        lay.addLayout(body, 1)
        self.triad = Triad(self)
        self.hud = Hud(self)
        self.hud.setFont(mono(11))
        self.triad.setVisible(self.view.view is not None)
        self._camera = None
        self._watch = QTimer(self, interval=50)          # the triad follows the camera while it moves
        self._watch.timeout.connect(self._camera_moved)
        self._watch.start()
        if self.view.view is not None:
            self.view.view.installEventFilter(self)
            self.view.view.setFocusPolicy(Qt.StrongFocus)
        ctx.theme_changed.connect(self.retheme)
        for seg in (self.views, self.projection, self.quality, self.orientation):   # the keys stay the view's
            for b in seg.buttons.values():
                b.setFocusPolicy(Qt.NoFocus)
        for b in (self.b_fit, self.b_display, self.b_save, self.b_help, self.b_panel, self.b_full):
            b.setFocusPolicy(Qt.NoFocus)
        self._restore()
        self.quality.set_value(self.level)
        self._fill_model()
        self._hud()
        self._start("load", lambda p=source.path: load(p))

    # ------------------------------------------------------------------ building
    def _toolbar(self) -> QWidget:
        bar = QFrame(objectName="aboutHead")
        h = QHBoxLayout(bar)
        h.setContentsMargins(12, 8, 12, 8)
        h.setSpacing(6)
        th = self.theme
        self.views = Segmented([(k, t) for k, t, _a, _keys in VIEWS], exclusive=False, columns=len(VIEWS),
                               tips={k: f"Look from the {t.lower()}  ({keys})" if k != "iso"
                                     else f"Iso: from the front, the right and above  ({keys})"
                                     for k, t, _a, keys in VIEWS})
        self.views.picked.connect(self.look_from)
        self.views.setMinimumWidth(7 * 56)
        h.addWidget(self.views, 6)
        self.b_fit = icon_button("expand", "Fit the model in the view  (F or double-click)", th)
        self.b_fit.clicked.connect(self.fit)
        h.addWidget(self.b_fit)
        self.projection = Segmented([("persp", "Persp."), ("ortho", "Ortho")], columns=2,
                                    tips={"persp": "Perspective: as a camera sees it  (5)",
                                          "ortho": "Orthographic: no perspective, parallel lines stay parallel, "
                                                   "as a plotter's projection draws  (5)"})
        self.projection.picked.connect(lambda v: self.set_orthographic(v == "ortho"))
        self.projection.set_value("persp")
        self.projection.setMinimumWidth(124)
        h.addWidget(self.projection, 1)
        self.b_display = icon_button("display", "Display", th)
        self.b_display.setPopupMode(QToolButton.InstantPopup)
        self.display_menu = display_menu(self, self.display, self.set_display,
                                         lambda: None if self.opened is None else self.opened[1])
        self.b_display.setMenu(self.display_menu)
        h.addWidget(self.b_display)
        h.addSpacing(8)
        self.quality = Segmented([(k, ms.LEVEL_NAMES[k]) for k in ms.LEVELS], columns=3, tips={
            "draft": f"Draft: at most {ms.count(ms.LEVELS['draft'])} triangles, quick to turn on any machine",
            "balanced": f"Balanced: at most {ms.count(ms.LEVELS['balanced'])} triangles, the detail of most scans",
            "full": "Full: every triangle of the file (a big scan can be slow to turn)"})
        self.quality.picked.connect(self.set_level)
        self.quality.setMinimumWidth(3 * 72)
        h.addWidget(self.quality, 3)
        self.orientation = Segmented([("upright", "Upright"), ("stored", "Stored")], columns=2, tips={
            "upright": "Upright: turned as the tools see it (Z up, its front toward you in the Front view)",
            "stored": "As stored: the axes as they are in the file"})
        self.orientation.picked.connect(lambda v: self.set_upright(v == "upright"))
        self.orientation.set_value("upright")
        self.orientation.setMinimumWidth(132)
        h.addWidget(self.orientation, 1)
        h.addSpacing(8)
        self.b_save = icon_button("image", "Save image…: what the view shows, as a PNG", th)
        self.b_save.clicked.connect(lambda: self.save_image())
        h.addWidget(self.b_save)
        self.b_help = icon_button("info", "Mouse and keys", th)
        self.b_help.setPopupMode(QToolButton.InstantPopup)
        self.b_help.setMenu(self._help_menu())
        h.addWidget(self.b_help)
        self.b_panel = icon_button("sidebar", "Show or hide the side panel", th, checkable=True)
        self.b_panel.setChecked(True)
        self.b_panel.toggled.connect(self.set_panel)
        h.addWidget(self.b_panel)
        self.b_full = icon_button("topbar", "Full screen  (F11; Esc leaves it)", th, checkable=True)
        self.b_full.toggled.connect(self.set_full_screen)
        h.addWidget(self.b_full)
        return bar

    def _help_menu(self) -> QMenu:
        m = QMenu(self)
        rows = [("Drag", "orbit"), ("Right-, middle- or Shift-drag", "pan"), ("Wheel", "zoom"),
                ("Double-click · F", "fit"), ("Arrows", "orbit 15°"), ("Shift + arrows", "pan"), ("+ / −", "zoom"),
                ("1 · 3 · 7", "front · right · top"), ("Ctrl + 1 · 3 · 7", "back · left · bottom"),
                ("5", "perspective or ortho"), ("W", "next display style"), ("Home", "the starting view"),
                ("F11 · Esc", "full screen, and back"), ("Space", "close (quick look)")]
        text = "<table cellspacing='0' cellpadding='2'>" + "".join(
            f"<tr><td style='color:{self.theme['text']}'>{_esc(k)}</td><td>&nbsp;&nbsp;</td>"
            f"<td style='color:{self.theme['text-3']}'>{_esc(v)}</td></tr>" for k, v in rows) + "</table>"
        lab = QLabel(text)
        lab.setTextFormat(Qt.RichText)
        lab.setContentsMargins(14, 10, 14, 10)
        act = QWidgetAction(m)
        act.setDefaultWidget(lab)
        m.addAction(act)
        return m

    def _panel(self) -> QWidget:
        self.panel = QScrollArea(objectName="catalogueDetails")
        self.panel.setWidgetResizable(True)
        self.panel.setFixedWidth(PANEL_W)
        self.panel.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        box = QWidget(objectName="transparent")
        v = QVBoxLayout(box)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(12)
        self.title = QLabel(self.source.title or Path(self.source.path).name)
        self.title.setFont(sans(16, 600))
        self.title.setWordWrap(True)
        v.addWidget(self.title)
        self.sections = {}
        for key, name in zip(SECTIONS, ("Model", "Geometry", "Health", "Display")):
            s = _Section(key, name, self)
            self.sections[key] = s
            v.addWidget(s)
            if key == "health":
                self._health_controls(s)
        v.addStretch(1)
        self.panel.setWidget(box)
        return self.panel

    def _health_controls(self, s: _Section) -> None:
        self.health_text = hint("Waiting for the model…")
        self.health_text.setTextFormat(Qt.RichText)
        self.health_text.setWordWrap(True)
        s.add(self.health_text, top=True)
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 2, 0, 0)
        v.setSpacing(6)
        self.b_check = QPushButton("Check health")
        self.b_check.setIcon(icon("mesh-repair", self.theme["text-2"], 16))
        self.b_check.setToolTip("Look the whole model over for holes, non-manifold edges, flipped faces, loose "
                                "pieces and the like (a big model takes a while)")
        self.b_check.clicked.connect(self.check_health)
        v.addWidget(self.b_check, 0, Qt.AlignLeft)
        self.show_problems = QCheckBox("Show problems")
        self.show_problems.setToolTip("Mark open, non-manifold and wrongly wound edges in the view")
        self.show_problems.toggled.connect(lambda _on: self._present_current())
        v.addWidget(self.show_problems)
        self.b_repair = QPushButton("Open in Repair Mesh")
        self.b_repair.setIcon(icon("send", self.theme["text-2"], 16))
        self.b_repair.setToolTip("Open this file in Repair Mesh, which fixes what can be fixed and writes a copy")
        self.b_repair.clicked.connect(self.open_in_repair)
        v.addWidget(self.b_repair, 0, Qt.AlignLeft)
        for w in (self.b_check, self.show_problems, self.b_repair):
            w.hide()
        s.add(box)

    # ------------------------------------------------------------------ state
    def _file_bytes(self) -> int:
        try:
            return Path(self.source.path).stat().st_size
        except OSError:
            return 0

    def _restore(self) -> None:
        geo = self.settings.get("model_viewer_geometry")
        done = False
        if isinstance(geo, str) and geo:
            try:
                done = self.restoreGeometry(bytes.fromhex(geo))
            except ValueError:
                done = False
        if not done:
            self.resize(1280, 820)
        others = [w for w in _OPEN.values() if w is not self]
        if others:                                     # not exactly over the one opened before
            self.move(self.pos() + QPointF(28, 28).toPoint() * len(others))
        state = self.settings.get("model_viewer_panel")
        state = state if isinstance(state, dict) else {}
        self.b_panel.setChecked(bool(state.get("open", True)))
        self.panel.setVisible(self.b_panel.isChecked())
        folded = set(state.get("folded", []) or [])
        for key, s in self.sections.items():
            s.head.blockSignals(True)
            s.head.setChecked(key not in folded)
            s.head.blockSignals(False)
            s.body.setVisible(key not in folded)
            s.retheme()

    def _save_panel(self) -> None:
        if not hasattr(self, "sections"):
            return
        self.settings.set("model_viewer_panel", {
            "open": self.b_panel.isChecked(),
            "folded": [k for k, s in self.sections.items() if not s.head.isChecked()]})

    def display(self) -> dict:
        """The shared 3D display choice (the tool pages' too)."""
        saved = self.settings.get("mesh_display")
        d = dict(DISPLAY)
        if isinstance(saved, dict):
            d.update({k: v for k, v in saved.items() if k in DISPLAY})
        return d

    def set_display(self, **changes) -> None:
        d = {**self.display(), **changes}
        self.settings.set("mesh_display", d)
        self.view.display.update(d)
        self._present_current()

    # ------------------------------------------------------------------ jobs
    def _start(self, what: str, fn) -> None:
        self.working.add(what)
        self._t0[what] = time.perf_counter()
        self.jobs.run(what, fn)
        self._hud()

    def _job_done(self, what: str, out) -> None:
        if self.closed:
            return
        self.working.discard(what)
        self.times[what] = time.perf_counter() - self._t0.pop(what, time.perf_counter())
        if what == "load":
            self._loaded(out)
        elif what == "preview":
            self.preview = out
            if not self.shown:                  # nothing better on screen yet
                self._present("preview")
        elif what.startswith("level:"):
            name = what.split(":", 1)[1]
            self.levels[name] = out
            if name == self.level:
                self._present(name)
            elif name == "draft" and self.shown and self._too_many_edges(self._arrays(self.shown)):
                self._present_current()             # the edge styles' stand-in is ready
        elif what == "health":
            self.health, self.problems = out
            self._fill_health()
            if self.show_problems.isChecked():
                self._present_current()
        self._hud()
        self._fill_display()

    def _job_failed(self, what: str, message: str) -> None:
        if self.closed:
            return
        self.working.discard(what)
        self._t0.pop(what, None)
        if what == "load":
            self.error = message
            self.view.msg.setText(f"Atlas could not read this file: {message}")
            self.view.layout().setCurrentWidget(self.view.msg)
        elif what == "health":
            self.health_text.setText(f"<span style='color:{self.theme['warning']}'>The check stopped: "
                                     f"{_esc(message)}</span>")
        else:
            self.note = f"{ms.LEVEL_NAMES.get(what.split(':')[-1], 'The copy')} could not be made: {message}"
        self._hud()

    def _loaded(self, out: dict) -> None:
        self.V, self.F = out["V"], out["F"]
        self.stats = out["stats"]
        self.R, self.how = out["R"], out["how"]
        self.bounds = out["bounds"]
        self.opened = out["open"]
        self.times["read"] = out["seconds"]
        if not self.source.triangles and not self._picked:   # now the real count: the start level from it
            self.level = ms.auto_level(self.stats.triangles)
            self.quality.set_value(self.level)
        self._fill_model()
        self._fill_geometry()
        n = len(self.F)
        if n > ms.LEVELS["draft"]:              # a rough copy at once, and the edge styles' stand-in
            V, F = self.V, self.F
            self._start("preview", lambda: ms.fast_preview(V, F))
        self._make(self.level)
        if n <= ms.HEALTH_AUTO:
            self.check_health()
        else:
            self._fill_health()

    def _make(self, level: str) -> None:
        """Get a level ready: kept, worked out at once (the model fits it) or in a thread."""
        if level in self.levels or f"level:{level}" in self.working or self.F is None:
            if level in self.levels:
                self._present(level)
            return
        if ms.level_faces(level, len(self.F)) == len(self.F):
            self.levels[level] = (np.asarray(self.V, np.float32), np.asarray(self.F, np.int32))
            self._present(level)
            return
        V, F = self.V, self.F
        self._start(f"level:{level}", lambda: ms.level_copy(V, F, level))

    def check_health(self) -> None:
        if self.F is None or "health" in self.working:
            return
        V, F = self.V, self.F
        self.health_text.setText("Checking the model…")
        self.b_check.hide()
        self._start("health", lambda: check_health(V, F))

    # ------------------------------------------------------------------ showing
    def _too_many_edges(self, VF) -> bool:
        return (VF is not None and self.view.display["style"] in ("edges", "hidden", "wire")
                and len(VF[1]) > ms.EDGES_UP_TO)

    def _arrays(self, name: str):
        if name == "preview":
            return self.preview
        return self.levels.get(name)

    def _present_current(self) -> None:
        if self.shown:
            self._present(self.shown)

    def _present(self, name: str) -> None:
        """Show a level (or the rough copy) in the current frame, display and marks, keeping the camera."""
        VF = self._arrays(name)
        if VF is None or self.closed:
            return
        self.edge_note = ""
        V, F = VF
        if self._too_many_edges(VF):
            lighter = self.levels.get("draft") or self.preview
            if lighter is not None:
                V, F = lighter
                self.edge_note = "Edges drawn on the Draft level (so many would be unreadable)"
            elif "level:draft" not in self.working:
                V, F = self.V, self.F
                self._start("level:draft", lambda: ms.level_copy(V, F, "draft"))
                V, F = VF
        R = self.R if self.upright else None
        bounds = self.bounds.get(self.upright) or _bounds(self.V, R)
        md = MeshData(_placed(V, R), np.asarray(F, np.int32), int(len(self.F)), bounds)
        if self.opened is not None:
            segs = np.asarray(self.opened[0], np.float64).reshape(-1, 3)
            md.open_edges = _placed(segs, R).reshape(-1, 2, 3)
        if self.show_problems.isChecked() and self.problems is not None and len(self.problems):
            md.marks = _placed(np.asarray(self.problems, np.float64).reshape(-1, 3), R).reshape(-1, 2, 3)
        first = self.view.mesh is None
        self.view.show_mesh(md, keep_view=not first)
        if first:
            self.look_from("iso", fit=True)
        self.shown = name
        self._hud()
        self._fill_display()

    def shown_faces(self) -> int:
        m = self.view.mesh
        if m is not None:
            return int(len(m.faces))
        VF = self._arrays(self.shown) if self.shown else None
        return 0 if VF is None else int(len(VF[1]))

    def _hud(self) -> None:
        lines = []
        total = self.stats.triangles if self.stats is not None else 0
        if self.error:
            lines.append("Could not read the model")
        elif total:
            shown = self.shown_faces()
            what = "Quick preview" if self.shown == "preview" else ms.LEVEL_NAMES.get(self.shown, "")
            lines.append(f"{ms.count(shown)} of {ms.count(total)} triangles" + (f" · {what}" if what else ""))
        if "load" in self.working:
            lines.append("Reading the model…")
        busy = [w.split(":", 1)[1] for w in self.working if w.startswith("level:")]
        if self.level in busy:
            lines.append(f"Refining to {ms.LEVEL_NAMES[self.level]}…")
        if "health" in self.working:
            lines.append("Checking its health…")
        lines += [self.edge_note, self.note]
        if hasattr(self, "hud"):
            self.hud.set_lines(lines)

    def _place_overlays(self) -> None:
        if not hasattr(self, "triad"):
            return
        r = self.stage.rect()
        self.triad.move(12, r.height() - self.triad.height() - 12)
        self.hud.move(r.width() - self.hud.width() - 12, r.height() - self.hud.height() - 12)
        self.triad.raise_()
        self.hud.raise_()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place_overlays()

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self._place_overlays)
        if self.view.view is not None:
            self.view.view.setFocus()

    def _camera_moved(self) -> None:
        cam = self.view.camera() if self.view.view is not None else None
        if cam != self._camera:
            self._camera = cam
            self.triad.update()

    # ------------------------------------------------------------------ the side panel
    def _row_text(self, text: str, muted: bool = False) -> str:
        return f"<span style='color:{self.theme['text-3' if muted else 'text']}'>{_esc(text)}</span>"

    def _fill_model(self) -> None:
        s, rows = self.source, []
        link = self.theme["highlight"]
        if s.kind == "catalogue" and s.model is not None:
            m = s.model
            rows.append(("Source", self._row_text(f"Atlas catalogue · {s.category}" if s.category
                                                  else "Atlas catalogue")))
            if m.author:
                rows.append(("Author", self._row_text(m.author + (f", {m.made}" if m.made else ""))))
            if m.credit and not m.generator:
                rows.append(("Scan", self._row_text(m.credit)))
            if m.license:
                lic = (f"<a href='{_esc(m.license_url)}' style='color:{link}'>{_esc(m.license)}</a>"
                       if m.license_url else _esc(m.license))
                rows.append(("Licence", lic))
        elif s.kind == "asset":
            rows.append(("Source", self._row_text("My assets")))
        zw = "\N{ZERO WIDTH SPACE}"                       # a long path wraps after a separator
        shown = display_path(s.path).replace("\\", "\\" + zw).replace("/", "/" + zw)
        rows.append(("File", self._row_text(shown, muted=True)
                     + f"<br><a href='reveal' style='color:{link}'>Show in folder</a>"))
        rows.append(("Format", self._row_text(ms.file_format(s.path) or "—")))
        size = self.stats.file_bytes if self.stats is not None else self._file_bytes()
        rows.append(("File size", self._row_text(_size(size))))
        self.sections["model"].set_rows(rows)

    def _fill_geometry(self) -> None:
        st = self.stats
        if st is None:
            self.sections["geometry"].set_rows([("", self._row_text("Reading…", True))])
            return
        lo, hi = self.bounds.get(self.upright) or st.bounds
        ext = [b - a for a, b in zip(lo, hi)]
        centre = [(a + b) / 2 for a, b in zip(lo, hi)]
        rows = [("Triangles", ms.count(st.triangles)), ("Vertices", ms.count(st.vertices))]
        if st.polygons is not None:
            rows.append(("Polygons", ms.count(st.polygons)))
        rows += [("Size", " × ".join(ms.number(x) for x in ext)),
                 ("Diagonal", ms.number(st.diagonal)),
                 ("Centre", ", ".join(ms.number(x) for x in centre)),
                 ("Area", ms.number(st.area)),
                 ("Volume", ms.number(abs(st.volume)) + (" (inside out)" if st.volume < 0 else "")
                  if st.volume is not None else self._row_text("open: no volume", True))]
        rows.append(("", self._row_text("X × Y × Z in model units, " + ("upright" if self.upright else "as stored"),
                                        True)))
        self.sections["geometry"].set_rows([(k, v if v.startswith("<") else self._row_text(v)) for k, v in rows])

    def _fill_health(self) -> None:
        d = self.health
        if d is None:
            if self.stats is not None and self.stats.triangles > ms.HEALTH_AUTO and "health" not in self.working:
                self.health_text.setText(f"Not checked yet: {ms.count(self.stats.triangles)} triangles take a "
                                         "while.")
                self.b_check.show()
            return
        problems = d.problems()
        ok = self.theme["success"]
        warn = self.theme["warning"]
        if not problems:
            text = f"<span style='color:{ok}'>{'A clean closed solid' if d.solid else 'A clean surface'}</span>"
        else:
            head = "A closed solid, but:" if d.solid else "Not a clean closed solid:"
            text = (f"<span style='color:{warn}'>{_esc(head)}</span><br>"
                    + "<br>".join(f"· {_esc(p)}" for p in problems))
        self.health_text.setText(text)
        self.sections["health"].set_rows([
            ("Solid", self._row_text("yes" if d.solid else "no")),
            ("Pieces", self._row_text(ms.count(d.pieces) + (f" ({ms.count(d.crumbs)} crumbs)" if d.crumbs else ""))),
            ("Open edges", self._row_text(ms.count(d.boundary_edges) + (f" in {ms.count(d.holes)} hole"
                                          f"{'s' if d.holes != 1 else ''}" if d.holes else ""))),
            ("Non-manifold", self._row_text(ms.count(d.nonmanifold_edges) + " edges")),
        ])
        bad = bool(problems) or not d.solid
        has_marks = self.problems is not None and len(self.problems) > 0
        self.show_problems.setVisible(has_marks)
        self.b_repair.setVisible(bad and self._repair_tool() is not None)
        self.b_check.hide()

    def _fill_display(self) -> None:
        rows = [("Quality", self._row_text(ms.LEVEL_NAMES[self.level]
                                           + ("" if self.shown in ("", self.level) else
                                              f" (showing {'a quick preview' if self.shown == 'preview' else ms.LEVEL_NAMES[self.shown]})")))]
        if self.stats is not None:
            rows.append(("Shown", self._row_text(f"{ms.count(self.shown_faces())} triangles")))
        style = dict((k, t) for k, t, _tip in STYLES).get(self.view.display["style"], "")
        rows.append(("Style", self._row_text(style + (" · ortho" if self.view.orthographic() else ""))))
        if self.R is not None:
            from ...geom import orient
            rows.append(("Turned", self._row_text(f"{orient.describe_turn(self.R)} ({self.how})" if self.upright
                                                  else "as stored")))
        if "read" in self.times:
            rows.append(("Read in", self._row_text(f"{self.times['read']:.2f} s")))
        made = [(k.split(":")[1], t) for k, t in self.times.items() if k.startswith("level:")]
        for name, t in made:
            rows.append((ms.LEVEL_NAMES[name], self._row_text(f"made in {t:.2f} s")))
        if self.opened is not None and self.view.display.get("open_edges"):
            rows.append(("Open edges", self._row_text(open_text(self.opened[1]))))
        self.sections["display"].set_rows(rows)

    def _link(self, href: str) -> None:
        if href == "reveal":
            reveal(Path(self.source.path))
        else:
            from ...core.paths import open_url
            open_url(href)

    def _repair_tool(self):
        from ...geom.repair import REPAIR_TOOL
        reg = getattr(self.ctx, "registry", None)
        return REPAIR_TOOL if reg is not None and REPAIR_TOOL in reg.tools else None

    def open_in_repair(self) -> None:
        tid = self._repair_tool()
        if tid is not None:
            self.ctx.open_tool(tid, [self.source.path])

    # ------------------------------------------------------------------ actions
    def set_level(self, level: str) -> None:
        if level not in ms.LEVELS:
            return
        self.level = level
        self._picked = True
        self.quality.set_value(level)
        self.note = ""
        self._make(level)
        if (level == "full" and self.stats is not None and self.stats.triangles > ms.FULL_WARN
                and not self.warned_full):
            self.warned_full = True
            self.note = (f"Full: all {ms.count(self.stats.triangles)} triangles take memory and may turn "
                         "slowly")
        self._hud()
        self._fill_display()

    def set_upright(self, on: bool) -> None:
        self.upright = bool(on)
        self.orientation.set_value("upright" if on else "stored")
        if self.shown:
            self._present(self.shown)             # other bounds: the view fits it again, from the same side
        self._fill_geometry()

    def set_orthographic(self, on: bool) -> None:
        self.view.set_orthographic(on)
        self.projection.set_value("ortho" if on else "persp")
        self._fill_display()

    def look_from(self, key: str, fit: bool = False) -> None:
        self.views.set_value(None)
        az, el = VIEW.get(key, VIEW["iso"])
        self.view.set_camera(az, el)
        if fit:
            self.view.fit()
        self.triad.update()

    def look_along(self, axis: str) -> None:
        """From the axis's positive side; again, from the other."""
        plus = {"x": (0.0, 0.0), "y": (90.0, 0.0), "z": (-90.0, 90.0)}[axis]
        minus = {"x": (180.0, 0.0), "y": (-90.0, 0.0), "z": (-90.0, -90.0)}[axis]
        now = self.view.camera()
        same = abs(((now[0] - plus[0] + 180) % 360) - 180) < 1 and abs(now[1] - plus[1]) < 1
        self.view.set_camera(*(minus if same else plus))
        self.triad.update()

    def fit(self) -> None:
        self.view.fit()

    def home(self) -> None:
        self.look_from("iso", fit=True)

    def next_style(self) -> None:
        keys = [k for k, _t, _tip in STYLES]
        cur = self.view.display["style"]
        self.set_display(style=keys[(keys.index(cur) + 1) % len(keys)] if cur in keys else "shaded")

    def set_panel(self, on: bool) -> None:
        self.panel.setVisible(on)
        if self.b_panel.isChecked() != on:
            self.b_panel.setChecked(on)
        self._save_panel()
        QTimer.singleShot(0, self._place_overlays)

    def set_full_screen(self, on: bool) -> None:
        if on and not self.isFullScreen():
            self.showFullScreen()
        elif not on and self.isFullScreen():
            self.showNormal()
        if self.b_full.isChecked() != on:
            self.b_full.blockSignals(True)
            self.b_full.setChecked(on)
            self.b_full.blockSignals(False)

    def save_image(self, path: str | None = None) -> str | None:
        """What the view shows, as a PNG: to `path`, or where the user chooses."""
        img = self.view.grab_image()
        if img is None or img.isNull():
            self.note = "No picture to save: the 3D view does not draw on this machine"
            self._hud()
            return None
        if path is None:
            pics = QStandardPaths.writableLocation(QStandardPaths.PicturesLocation) or str(Path.home())
            name = f"{Path(self.source.path).stem}.png"
            path, _f = QFileDialog.getSaveFileName(self, "Save image", str(Path(pics) / name), "PNG image (*.png)")
            if not path:
                return None
        if not path.lower().endswith(".png"):
            path += ".png"
        ok = img.save(path, "PNG")
        self.note = f"Saved {Path(path).name}" if ok else f"Could not write {Path(path).name}"
        self._hud()
        return path if ok else None

    # ------------------------------------------------------------------ keys
    def handle_key(self, e) -> bool:
        """The viewer's keys (see the module's docstring); True when one was used."""
        k, mods = e.key(), e.modifiers()
        ctrl = bool(mods & Qt.ControlModifier)
        shift = bool(mods & Qt.ShiftModifier)
        v = self.view.view
        arrows = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, 1), Qt.Key_Down: (0, -1)}
        if k in arrows:
            if v is None:
                return True
            dx, dy = arrows[k]
            if shift:
                v.pan(-dx * PAN_STEP, dy * PAN_STEP, 0, relative="view")
            else:
                v.orbit(-dx * ORBIT_STEP, -dy * ORBIT_STEP)
            v.update()
            self.triad.update()
            return True
        if k in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus, Qt.Key_Underscore):
            if v is not None:
                v.opts["distance"] *= ZOOM_STEP if k in (Qt.Key_Plus, Qt.Key_Equal) else 1 / ZOOM_STEP
                v.update()
            return True
        presets = {Qt.Key_1: ("front", "back"), Qt.Key_3: ("right", "left"), Qt.Key_7: ("top", "bottom")}
        if k in presets:
            self.look_from(presets[k][1 if ctrl else 0])
            return True
        if mods & ~(Qt.KeypadModifier | Qt.ShiftModifier):
            return False                                  # other shortcuts are the window's
        if k == Qt.Key_5:
            self.set_orthographic(not self.view.orthographic())
        elif k == Qt.Key_W:
            self.next_style()
        elif k == Qt.Key_F:
            self.fit()
        elif k == Qt.Key_Home:
            self.home()
        elif k == Qt.Key_F11:
            self.set_full_screen(not self.isFullScreen())
        elif k == Qt.Key_Escape:
            if self.isFullScreen():
                self.set_full_screen(False)
        elif k == Qt.Key_Space:
            self.close()
        else:
            return False
        return True

    def eventFilter(self, obj, e):
        if e.type() == QEvent.KeyPress and self.handle_key(e):
            return True
        return super().eventFilter(obj, e)

    def keyPressEvent(self, e):
        if self.handle_key(e):
            return
        if e.key() == Qt.Key_Escape:              # a dialog's Esc would close it: here it only leaves full screen
            return
        super().keyPressEvent(e)

    # ------------------------------------------------------------------ appearance and closing
    def retheme(self, theme) -> None:
        if self.closed:
            return
        self.theme = theme
        self.view.set_theme(theme)
        for b in (self.b_fit, self.b_display, self.b_save, self.b_help, self.b_panel, self.b_full):
            apply_icon(b, theme)
        for s in self.sections.values():
            s.retheme()
        self.b_help.setMenu(self._help_menu())
        self._fill_model()
        self._fill_geometry()
        self._fill_health()
        self._fill_display()
        self.triad.update()
        self.hud.update()

    def closeEvent(self, e):
        self.closed = True
        self._watch.stop()
        if not self.isFullScreen():
            self.settings.set("model_viewer_geometry", bytes(self.saveGeometry()).hex())
        self._save_panel()
        if _OPEN.get(self.source.key) is self:
            _OPEN.pop(self.source.key, None)
        try:
            self.ctx.theme_changed.disconnect(self.retheme)
        except (RuntimeError, TypeError):
            pass
        self.view.show_mesh(None)
        self.V = self.F = None
        self.levels.clear()
        self.preview = None
        # Accepted here, not by QDialog.closeEvent: that calls reject(), which closes, and a close inside a close
        # does nothing, so Qt ignored the close. The window stayed, emptied, with its model, its 3D view and its
        # GL context (about 100 MB each); now it goes, and Qt deletes it.
        e.accept()

    def reject(self):                               # Esc in a dialog: handled in keyPressEvent
        self.close()

    def sizeHint(self) -> QSize:
        return QSize(1280, 820)


def _size(n: int) -> str:
    from ..catalogue import size_text
    return size_text(n) if n else "—"
