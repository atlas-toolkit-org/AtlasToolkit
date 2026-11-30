"""
The workflow canvas's background: a colour and a grid (dots, lines or none), chosen from the canvas's right-click
menu (Canvas background ›), as node editors do.

- **Per theme.** Dark and light keep their own choice, so a canvas picked for the dark theme never ends up behind
  the light theme's cards. Empty colour: the theme's own background, exactly as before.
- **Swatches with contrast built in.** Each theme offers a few tones that keep the cards, the arrows and the grid
  readable (tests/test_workflow_backdrop.py measures them). Custom colour… opens a colour picker that previews live
  on the canvas, Cancel puts the old one back, and the last colours picked come back as swatches in the menu.
- **Ink follows the colour.** On a custom colour the grid and the empty-canvas hint are drawn in a light or dark ink
  chosen from the colour's luminance, so they read on any background; a colour the cards barely stand out on is
  still allowed, with a note.

A view preference: kept in app.json (`canvas_backdrop`, `canvas_colours`), never in a workflow or project, and exported
with the app's settings.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QColorDialog, QMenu

from ..theme import qcolor

KEY = "canvas_backdrop"            # app.json: {"dark": {"color": "#rrggbb" | "", "grid": "dots"}, "light": {...}}
RECENT_KEY = "canvas_colours"      # app.json: the last custom colours, newest first
RECENT_MAX = 6
GRIDS = {"dots": "Dots", "lines": "Lines", "none": "No grid"}
DEFAULT_GRID = "dots"
# Tones per theme: (colour, name). Each keeps the theme's cards apart (contrast with the card fill) and its text and
# port colours readable; "" is the theme's own background.
PRESETS = {
    "dark": [("", "Theme default"), ("#1C1F24", "Graphite"), ("#18222E", "Slate"), ("#121B38", "Midnight"),
             ("#102A2C", "Deep teal"), ("#15261C", "Forest"), ("#261D31", "Aubergine"), ("#2A2119", "Umber")],
    "light": [("", "Theme default"), ("#EFEDE6", "Paper"), ("#E6E4DE", "Warm grey"), ("#E2E7EE", "Cool grey"),
              ("#DDE8F5", "Sky"), ("#DDEDE3", "Mint"), ("#F0E0E0", "Blush"), ("#EDE3CC", "Sand")],
}
LOW_CONTRAST = 1.04                # below this the cards barely stand out from the canvas


# ---------------------------------------------------------------------- colour arithmetic (no widgets)
def _lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(c: QColor) -> float:
    """WCAG relative luminance, 0 (black) to 1 (white)."""
    return 0.2126 * _lin(c.redF()) + 0.7152 * _lin(c.greenF()) + 0.0722 * _lin(c.blueF())


def contrast(a: QColor, b: QColor) -> float:
    """WCAG contrast ratio, 1 (the same) to 21 (black on white)."""
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def is_dark(c: QColor) -> bool:
    return luminance(c) < 0.18


def mix(a: QColor, b: QColor, t: float) -> QColor:
    """a moved a fraction t towards b."""
    return QColor.fromRgbF(a.redF() + (b.redF() - a.redF()) * t, a.greenF() + (b.greenF() - a.greenF()) * t,
                           a.blueF() + (b.blueF() - a.blueF()) * t)


def ink(bg: QColor) -> QColor:
    """The colour drawing on `bg` leans to: white on a dark background, near-black on a light one."""
    return QColor("#FFFFFF") if is_dark(bg) else QColor("#0B1426")


def grid_color(bg: QColor) -> QColor:
    return mix(bg, ink(bg), 0.20 if is_dark(bg) else 0.17)


def hint_color(bg: QColor) -> QColor:
    """The empty canvas's hint: quiet, but at least 4.5:1 against the background."""
    out, t = mix(bg, ink(bg), 0.55), 0.55
    while contrast(out, bg) < 4.5 and t < 1.0:
        t = min(1.0, t + 0.05)
        out = mix(bg, ink(bg), t)
    return out


def valid(color) -> bool:
    return isinstance(color, str) and color.startswith("#") and len(color) == 7 and QColor(color).isValid()


def family(theme) -> str:
    return "dark" if getattr(theme, "dark", True) else "light"


def read(settings, theme) -> tuple[str, str]:
    """(colour or "", grid) saved for this theme; anything unreadable is the default."""
    entry = (settings.get(KEY, {}) or {}).get(family(theme), {}) if isinstance(settings.get(KEY, {}), dict) else {}
    entry = entry if isinstance(entry, dict) else {}
    color = entry.get("color", "")
    grid = entry.get("grid", DEFAULT_GRID)
    return (color.upper() if valid(color) else ""), (grid if grid in GRIDS else DEFAULT_GRID)


def write(settings, theme, color: str | None = None, grid: str | None = None) -> None:
    data = settings.get(KEY, {})
    data = dict(data) if isinstance(data, dict) else {}
    cur_color, cur_grid = read(settings, theme)
    data[family(theme)] = {"color": cur_color if color is None else (color.upper() if valid(color) else ""),
                           "grid": cur_grid if grid not in GRIDS else grid}
    settings.set(KEY, data)


def recents(settings) -> list[str]:
    v = settings.get(RECENT_KEY, [])
    return [c.upper() for c in v if valid(c)][:RECENT_MAX] if isinstance(v, list) else []


def remember(settings, color: str) -> None:
    keep = [c for c in recents(settings) if c != color.upper()]
    settings.set(RECENT_KEY, [color.upper()] + keep[:RECENT_MAX - 1])


# ---------------------------------------------------------------------- the menu and the picker
def swatch(color: QColor, border: QColor, size: int = 16, checked: bool = False, ring: QColor | None = None) -> QIcon:
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(ring if (checked and ring is not None) else border, 1.6 if checked else 1.0))
    p.setBrush(color)
    p.drawRoundedRect(QRectF(1.5, 1.5, size - 3, size - 3), 4, 4)
    p.end()
    return QIcon(pm)


class BackdropController:
    """Keeps a WorkflowView's background in step with the saved choice and the theme, and offers the menu."""

    def __init__(self, view, ctx, parent=None):
        self.view, self.ctx, self.parent = view, ctx, parent
        self.apply()

    @property
    def settings(self):
        return self.ctx.settings

    def current(self) -> tuple[str, str]:
        return read(self.settings, self.view.theme)

    def apply(self) -> None:
        """Show the choice saved for the view's theme (after a change of theme too)."""
        color, grid = self.current()
        self.view.set_backdrop(QColor(color) if color else None, grid)

    def _save(self) -> None:
        try:
            self.settings.save()
        except OSError:
            pass

    def set_color(self, color: str) -> None:
        write(self.settings, self.view.theme, color=color)
        self._save()
        self.apply()

    def set_grid(self, grid: str) -> None:
        write(self.settings, self.view.theme, grid=grid)
        self._save()
        self.apply()

    def reset(self) -> None:
        write(self.settings, self.view.theme, color="", grid=DEFAULT_GRID)
        self._save()
        self.apply()

    # ------------------------------------------------------------------ the menu
    def add_menu(self, menu: QMenu) -> QMenu:
        """A "Canvas background" submenu: the theme's tones, recent colours, Custom colour…, the grid, Reset."""
        th = self.view.theme
        color, grid = self.current()
        border, ring = qcolor(th["line-3"]), qcolor(th["highlight"])
        theme_bg = qcolor(th["bg"])
        sub = menu.addMenu(swatch(QColor(color) if color else theme_bg, border), "Canvas background")
        tones = QActionGroup(sub)
        tones.setExclusive(True)

        def tone(value: str, name: str, tip: str = "") -> None:
            c = QColor(value) if value else theme_bg
            act = QAction(swatch(c, border, checked=value == color, ring=ring), name, sub)
            act.setCheckable(True)
            act.setChecked(value == color)
            if tip:
                act.setToolTip(tip)
            act.triggered.connect(lambda _on=False, v=value: self.set_color(v))
            tones.addAction(act)
            sub.addAction(act)

        presets = PRESETS[family(th)]
        for value, name in presets:
            tone(value, name)
        known = {v for v, _n in presets}
        extra = [c for c in recents(self.settings) if c not in known]
        if color and color not in known and color not in extra:
            extra.insert(0, color)
        if extra:
            sub.addSection("Recent")
            for c in extra:
                tone(c, c)
        sub.addSeparator()
        sub.addAction("Custom colour…", self.pick)
        sub.addSection("Grid")
        grids = QActionGroup(sub)
        grids.setExclusive(True)
        for value, name in GRIDS.items():
            act = QAction(name, sub)
            act.setCheckable(True)
            act.setChecked(value == grid)
            act.triggered.connect(lambda _on=False, v=value: self.set_grid(v))
            grids.addAction(act)
            sub.addAction(act)
        sub.addSeparator()
        reset = sub.addAction("Reset to the theme's default", self.reset)
        reset.setEnabled(bool(color) or grid != DEFAULT_GRID)
        return sub

    # ------------------------------------------------------------------ the picker
    def pick(self) -> None:
        """A colour picker that previews on the canvas as you choose; Cancel restores the colour before."""
        color, grid = self.current()
        start = QColor(color) if color else qcolor(self.view.theme["bg"])
        dlg = QColorDialog(start, self.parent or self.view)
        dlg.setWindowTitle("Canvas background")
        dlg.setOption(QColorDialog.DontUseNativeDialog, True)        # the native one gives no live preview
        dlg.setOption(QColorDialog.ShowAlphaChannel, False)
        for i, c in enumerate((recents(self.settings) + [v for v, _n in PRESETS[family(self.view.theme)] if v])[:16]):
            QColorDialog.setCustomColor(i, QColor(c))
        dlg.currentColorChanged.connect(lambda c: self.view.set_backdrop(QColor(c), grid) if c.isValid() else None)
        if dlg.exec() != QColorDialog.Accepted or not dlg.selectedColor().isValid():
            self.apply()                                  # Cancel: back to what was there
            return
        chosen = dlg.selectedColor().name().upper()
        remember(self.settings, chosen)
        self.set_color(chosen)
        card = qcolor(self.view.theme["bg-1"])
        if contrast(QColor(chosen), card) < LOW_CONTRAST:
            toast = getattr(self.ctx, "toast", None)
            if toast is not None:
                toast("The cards barely stand out on this colour: a lighter or darker one reads better.", "warning")
