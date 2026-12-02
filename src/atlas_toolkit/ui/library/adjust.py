"""
Two windows for a 3D model of My assets, opened from its details in the Library (ui/library/browser.py):

    PreviewDialog   Adjust preview: orbit the model until it reads well, see the card's picture made from that view,
                    optionally framed on its main piece (a scan's loose crumbs left out); Use this view keeps it
                    (Library.set_view) and the picture is remade.
    OrientDialog    Stand upright: say which way is up and which side is the front, turn it in steps or stand it on
                    its base, and Save upright copy writes it beside the original in Atlas's frame (Z up, front -Y,
                    centred, base on the floor; geom/orient.py). The original stays as it is, as the backup; the
                    asset, the open tools, workflows and project use the copy from then on (LibraryHub.adopt).

The models load, pictures render and copies are written in background threads, so the windows never freeze.
"""
from __future__ import annotations

import threading
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QToolButton, QVBoxLayout, QWidget)

from ...core.paths import display_path
from ...geom import orient
from ...geom.asset_preview import VIEW, light_copy, mesh_view
from ...geom.frame3d import rotation
from ...geom.mesh import MeshData
from ..catalogue import Picture, _esc, _readable
from ..theme import icon, sans
from ..widgets.common import Segmented, hint
from ..widgets.mesh_view import MeshView

AXES = [("+x", "+X"), ("-x", "−X"), ("+y", "+Y"), ("-y", "−Y"), ("+z", "+Z"), ("-z", "−Z")]
STEPS = [(90.0, "90°"), (15.0, "15°"), (5.0, "5°"), (1.0, "1°")]
TURNS = (("z", "Spin", "Turns it about the up axis, like a turntable"),
         ("x", "Tip", "Tips it forward or back, about the left-right axis"),
         ("y", "Roll", "Rolls it to the left or right, about the front-back axis"))
LOOKS = [("front", "Front"), ("side", "Side"), ("top", "Top"), ("three", "¾")]
LOOK = {"front": (-90.0, 4.0), "side": (0.0, 4.0), "top": (-90.0, 89.0), "three": (-60.0, 18.0)}


def to_view_azimuth(a: float) -> float:
    """The picture's azimuth (geom/thumbnail.py: 0 looks at the front, from -Y) as the 3D view's (pyqtgraph: 0
    looks from +X)."""
    return a - 90.0


def from_view_azimuth(p: float) -> float:
    return (p + 90.0 + 180.0) % 360.0 - 180.0


def mesh_data(V, F) -> MeshData:
    V = np.asarray(V, np.float32)
    lo, hi = V.min(0), V.max(0)
    return MeshData(V, np.asarray(F, np.int32), int(len(F)), (tuple(map(float, lo)), tuple(map(float, hi))))


def _emit(signal, *args) -> None:
    try:
        signal.emit(*args)
    except RuntimeError:                  # the window closed meanwhile
        pass


class _Jobs(QObject):
    """Work for a window in background threads, its results back on the UI thread."""
    loaded = Signal(object)                # (V, F) as stored, a lighter copy
    rendered = Signal(object, object)      # view, PIL image
    written = Signal(object)               # the copy's path
    failed = Signal(str, str)              # what, message

    def run(self, what: str, fn, done: Signal) -> None:
        def work():
            try:
                out = fn()
            except Exception as e:         # a file that cannot be read or written: say so
                _emit(self.failed, what, _readable(e))
                return
            _emit(done, *(out if isinstance(out, tuple) and done is self.rendered else (out,)))
        threading.Thread(target=work, daemon=True, name=f"library-{what}").start()


class _ModelWindow(QDialog):
    """What both windows share: the asset, its model loading in the background, a 3D view and a button row."""

    def __init__(self, ctx, hub, aid: str, title: str, parent=None):
        super().__init__(parent)
        self.ctx, self.hub, self.aid = ctx, hub, aid
        self.asset = hub.lib.get(aid)
        self.theme = ctx.theme
        self.V = self.F = None
        self.setObjectName("catalogueDialog")
        self.setWindowTitle(f"{title}: {self.asset.title}" if self.asset else title)
        self.setWindowFlags(Qt.Window | Qt.WindowTitleHint | Qt.WindowSystemMenuHint | Qt.WindowMaximizeButtonHint
                            | Qt.WindowCloseButtonHint)
        self.setSizeGripEnabled(True)
        self.resize(1080, 680)
        self.jobs = _Jobs(self)
        self.jobs.loaded.connect(self._loaded)
        self.jobs.failed.connect(self._failed)
        self.view = MeshView(self.theme)
        self.view.setMinimumSize(420, 360)
        self.side = QVBoxLayout()
        self.side.setSpacing(10)
        self.status = hint("Reading the model…")
        self.status.setWordWrap(True)
        self.buttons = QHBoxLayout()
        self.buttons.addStretch(1)
        self.b_cancel = QPushButton("Cancel")
        self.b_cancel.clicked.connect(self.reject)
        self.b_ok = QPushButton()
        self.b_ok.setProperty("variant", "primary")
        self.b_ok.setEnabled(False)
        self.b_ok.clicked.connect(self._ok)
        self.buttons.addWidget(self.b_cancel)
        self.buttons.addWidget(self.b_ok)
        body = QHBoxLayout()
        body.setSpacing(16)
        body.addWidget(self.view, 3)
        side = QWidget()
        side.setFixedWidth(320)
        side.setLayout(self.side)
        body.addWidget(side)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.addLayout(body, 1)
        lay.addWidget(self.status)
        lay.addLayout(self.buttons)
        if self.asset is not None:
            path = self.asset.path
            self.jobs.run("load", lambda: light_copy(path), self.jobs.loaded)

    def heading(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setFont(sans(12, 600))
        return label

    def _loaded(self, VF) -> None:
        self.V, self.F = VF
        self.ready()

    def ready(self) -> None:
        """The model is here."""

    def _failed(self, what: str, message: str) -> None:
        self.status.setText(f"<span style='color:{self.theme['warning']}'>{_esc(message)}</span>")
        self.status.setTextFormat(Qt.RichText)
        if what == "load":
            self.b_ok.setEnabled(False)

    def _ok(self) -> None:
        """The main button."""


# ============================================================================ the picture
class PreviewDialog(_ModelWindow):
    """Adjust preview: the card's picture from the view the user orbits to."""

    def __init__(self, ctx, hub, aid: str, parent=None):
        super().__init__(ctx, hub, aid, "Adjust preview", parent)
        a = self.asset
        self.start = mesh_view(a.view if a is not None else None)
        self.b_ok.setText("Use this view")
        self.b_ok.setToolTip("The card's picture is taken from this view from now on")
        self.side.addWidget(self.heading("Card picture"))
        self.picture = Picture()
        self.picture.setFixedSize(300, 300)
        self.side.addWidget(self.picture)
        self.side.addWidget(hint("Orbit the model on the left (drag; the wheel zooms, double-click fits) until it "
                                 "reads well. The picture follows."))
        self.main = QCheckBox("Frame the main piece")
        self.main.setToolTip("Leave loose crumbs and far-off specks out when fitting the picture, so a scan is not "
                             "drawn tiny")
        self.main.setChecked(self.start["main"])
        self.main.toggled.connect(lambda _on: self._changed())
        self.side.addWidget(self.main)
        row = QHBoxLayout()
        self.b_default = QPushButton("Default view")
        self.b_default.setIcon(icon("reset", self.theme["text-2"], 16))
        self.b_default.setToolTip("The view every model starts with: from the front, a little to the side and above")
        self.b_default.clicked.connect(self.reset)
        row.addWidget(self.b_default)
        row.addStretch(1)
        self.side.addLayout(row)
        self.side.addStretch(1)
        self.jobs.rendered.connect(self._rendered)
        self._pending = None
        self._rendering = False
        self._shown: dict | None = None
        self._debounce = QTimer(self, singleShot=True, interval=250)
        self._debounce.timeout.connect(self._render)
        self.view.camera_changed.connect(lambda *_a: self._changed())

    def ready(self) -> None:
        R, how = orient.start_rotation(self.asset.path, np.ptp(self.V, axis=0))
        self.V = self.V @ R.T
        self.view.show_mesh(mesh_data(self.V, self.F))
        self.set_view(self.start)
        n = f"{len(self.F):,}".replace(",", " ")
        self.status.setText(f"{n} triangles shown, upright as the tools see it ({orient.describe_turn(R)}, {how}).")
        self.b_ok.setEnabled(True)
        self._changed()

    def current(self) -> dict:
        p, e = self.view.camera() if self.view.view is not None else (to_view_azimuth(self.start["azimuth"]),
                                                                       self.start["elevation"])
        return mesh_view({"azimuth": from_view_azimuth(p), "elevation": e, "main": self.main.isChecked()})

    def set_view(self, v: dict) -> None:
        v = mesh_view(v)
        self.view.set_camera(to_view_azimuth(v["azimuth"]), v["elevation"])
        self.main.setChecked(v["main"])

    def reset(self) -> None:
        self.set_view(VIEW)
        self._changed()

    def _changed(self) -> None:
        if self.V is not None:
            self._debounce.start()

    def _render(self) -> None:
        v = self.current()
        if v == self._shown:
            return
        self._pending = v
        if not self._rendering:
            self._next()

    def _next(self) -> None:
        v, self._pending = self._pending, None
        if v is None:
            return
        self._rendering = True
        from ...geom.asset_preview import render_mesh
        V, F = self.V, self.F
        self.jobs.run("render", lambda: (v, render_mesh(V, F, 256, v)), self.jobs.rendered)

    def _rendered(self, v, img) -> None:
        self._rendering = False
        self._shown = v
        rgba = img.convert("RGBA")
        q = QImage(rgba.tobytes(), rgba.width, rgba.height, rgba.width * 4, QImage.Format_RGBA8888).copy()
        self.picture.set_pixmap(QPixmap.fromImage(q))
        self._next()

    def _failed(self, what: str, message: str) -> None:
        if what == "render":
            self._rendering = False
        super()._failed(what, message)

    def _ok(self) -> None:
        self.hub.set_view(self.aid, self.current())
        self.accept()


# ============================================================================ upright
class OrientDialog(_ModelWindow):
    """Stand upright: the model in Atlas's frame as the user turns it, then an upright copy written beside it."""

    def __init__(self, ctx, hub, aid: str, parent=None):
        super().__init__(ctx, hub, aid, "Stand upright", parent)
        self.R = self.R0 = np.eye(3)
        self.how = ""
        self.b_ok.setText("Save upright copy")
        self.b_ok.setIcon(icon("save", self.theme["text-2"], 16))
        self.jobs.written.connect(self._written)
        s = self.side
        s.addWidget(self.heading("Which way is up in the file?"))
        self.up = Segmented(AXES, columns=6)
        self.up.picked.connect(lambda v: self._axes(up=v))
        s.addWidget(self.up)
        s.addWidget(self.heading("Which side is its front?"))
        self.front = Segmented(AXES, columns=6)
        self.front.picked.connect(lambda v: self._axes(front=v))
        s.addWidget(self.front)
        s.addWidget(self.heading("Turn it"))
        self.step = Segmented(STEPS, columns=4)
        self.step.setToolTip("How far each turn goes")
        s.addWidget(self.step)
        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        for row, (axis, name, tip) in enumerate(TURNS):
            label = QLabel(name)
            label.setToolTip(tip)
            grid.addWidget(label, row, 0)
            for col, sign in ((1, -1.0), (2, 1.0)):
                b = QToolButton(text="−" if sign < 0 else "+")
                b.setToolTip(tip)
                b.setMinimumWidth(44)
                b.clicked.connect(lambda _c=False, ax=axis, sg=sign: self._turn(ax, sg))
                grid.addWidget(b, row, col)
                setattr(self, f"b_{axis}{'m' if sign < 0 else 'p'}", b)
        grid.setColumnStretch(3, 1)
        s.addLayout(grid)
        row = QHBoxLayout()
        self.b_base = QPushButton("Stand on its base")
        self.b_base.setToolTip("Finds the largest flat underside (a plinth, a base) and turns the model so it faces "
                               "straight down: for a scan stored at a slant")
        self.b_base.clicked.connect(self.stand_on_base)
        self.b_again = QPushButton("Start again")
        self.b_again.setIcon(icon("reset", self.theme["text-2"], 16))
        self.b_again.setToolTip("Back to how Atlas turned it at first")
        self.b_again.clicked.connect(self.start_again)
        row.addWidget(self.b_base)
        row.addWidget(self.b_again)
        row.addStretch(1)
        s.addLayout(row)
        s.addWidget(self.heading("Look from"))
        self.look = Segmented(LOOKS, columns=4)
        self.look.picked.connect(self.look_from)
        s.addWidget(self.look)
        self.where = hint("")
        self.where.setWordWrap(True)
        self.where.setTextFormat(Qt.RichText)
        s.addWidget(self.where)
        s.addStretch(1)
        for w in (self.up, self.front, self.step, self.b_base, self.b_again, self.look):
            w.setEnabled(False)
        for axis, _n, _t in TURNS:
            getattr(self, f"b_{axis}m").setEnabled(False)
            getattr(self, f"b_{axis}p").setEnabled(False)
        self.step.set_value(90.0)

    def ready(self) -> None:
        self.R0, self.how = orient.start_rotation(self.asset.path, np.ptp(self.V, axis=0))
        self.R = self.R0.copy()
        for w in (self.up, self.front, self.step, self.b_base, self.b_again, self.look):
            w.setEnabled(True)
        for axis, _n, _t in TURNS:
            getattr(self, f"b_{axis}m").setEnabled(True)
            getattr(self, f"b_{axis}p").setEnabled(True)
        self.b_ok.setEnabled(True)
        self._show(fit=True)
        self.look_from("three")

    # ------------------------------------------------------------------ turning
    def _axes(self, up: str | None = None, front: str | None = None) -> None:
        now = orient.axes_of(self.R) or ("+z", "-y")
        up = up or now[0]
        front = front or now[1]
        if up[1] == front[1]:                       # the front lies across the up axis: keep the old one if it can
            front = now[1] if now[1][1] != up[1] else ("-y" if up[1] != "y" else "+z")
        self.R = rotation(up, front)
        self._show()

    def _turn(self, axis: str, sign: float) -> None:
        self.R = orient.turn(self.R, axis, sign * float(self.step.value() or 90.0))
        self._show()

    def stand_on_base(self) -> None:
        B = orient.stand_on_base(self.V @ self.R.T, self.F)
        if np.allclose(B, np.eye(3)):
            self.status.setText("No flat underside found: it already stands on one, or has none to stand on.")
            return
        self.R = B @ self.R
        self._show()

    def start_again(self) -> None:
        self.R = self.R0.copy()
        self._show()

    def look_from(self, key: str) -> None:
        az, el = LOOK.get(key, LOOK["three"])
        self.view.set_camera(az, el)
        self.look.set_value(key)

    def _show(self, fit: bool = False) -> None:
        P = orient.placed(self.V, self.R)
        self.view.show_mesh(mesh_data(P, self.F), keep_view=not fit)
        ax = orient.axes_of(self.R)
        self.up.set_value(ax[0] if ax else None)
        self.front.set_value(ax[1] if ax else None)
        ext = np.ptp(P, axis=0)
        self.where.setText(
            f"Now: {_esc(orient.describe_turn(self.R))}; {ext[0]:.4g} wide, {ext[1]:.4g} deep, {ext[2]:.4g} tall "
            "(model units). The Front view looks at its front.")
        name = orient.placed_name(self.asset.path).name
        self.status.setText(f"Saves {name} beside the original. The original stays as it is, as the backup; My "
                            "assets, open tools and workflows use the upright copy from now on (its details can go "
                            "back to the original).")

    # ------------------------------------------------------------------ saving
    def _ok(self, folder: str | None = None) -> None:
        src = self.asset.path
        dst = orient.placed_name(src, folder)
        R = self.R.copy()
        self.b_ok.setEnabled(False)
        self.status.setText(f"Writing {dst.name}…")
        self.jobs.run("write", lambda: orient.write_placed(src, R, dst), self.jobs.written)

    def _failed(self, what: str, message: str) -> None:
        if what != "write":
            super()._failed(what, message)
            return
        self.b_ok.setEnabled(True)
        folder = Path(self.asset.path).parent
        r = QMessageBox.warning(self, "Stand upright", f"The upright copy could not be written in "
                                f"{display_path(str(folder))}:\n{message}\n\nSave it in another folder?",
                                QMessageBox.Save | QMessageBox.Cancel, QMessageBox.Save)
        if r == QMessageBox.Save:
            other = QFileDialog.getExistingDirectory(self, "Save the upright copy in", str(Path.home()))
            if other:
                self._ok(other)
                return
        self.status.setText(message)

    def _written(self, dst) -> None:
        self.hub.adopt(self.aid, dst)
        self.accept()
