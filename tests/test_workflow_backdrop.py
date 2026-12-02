"""
The workflow canvas's background (ui/workflow/backdrop.py): tones with contrast built in, per-theme choices kept in
app settings, the right-click submenu, a live colour picker whose Cancel restores, and the canvas painting it.
"""
import _isolate  # first: settings and caches stay in a temporary folder
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication, QColorDialog, QMenu

from atlas_toolkit.ui.theme import Theme, qcolor
from atlas_toolkit.ui.workflow import backdrop as B
from atlas_toolkit.ui.workflow.canvas import WorkflowView


class FakeSettings(dict):
    saved = 0

    def set(self, k, v):
        self[k] = v

    def save(self):
        self.saved += 1


class FakeCtx:
    def __init__(self):
        self.settings = FakeSettings()
        self.toasts = []

    def toast(self, text, tone="", *a, **k):
        self.toasts.append((text, tone))


class ColourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_every_tone_keeps_cards_arrows_and_text_readable(self):
        for fam, tones in B.PRESETS.items():
            th = Theme(fam)
            card = qcolor(th["bg-1"])
            own = B.contrast(qcolor(th["bg"]), card)
            self.assertEqual(tones[0][0], "")                  # first: the theme's own background
            for value, name in tones[1:]:
                c = QColor(value)
                with self.subTest(theme=fam, tone=name):
                    self.assertGreater(B.contrast(c, card), max(own, 1.1))     # cards stand out more than before
                    self.assertGreaterEqual(B.contrast(B.hint_color(c), c), 4.5)
                    self.assertGreaterEqual(B.contrast(qcolor(th["text"]), c), 7.0)
                    for kind in ("highlight", "accent", "secondary"):      # arrows and ports
                        self.assertGreaterEqual(B.contrast(qcolor(th[kind]), c), 2.8)

    def test_ink_follows_any_colour(self):
        for value in ("#000000", "#FFFFFF", "#FF0000", "#808080", "#00FF00", "#123456"):
            c = QColor(value)
            with self.subTest(colour=value):
                self.assertGreaterEqual(B.contrast(B.hint_color(c), c), 4.5)
                self.assertGreater(B.contrast(B.grid_color(c), c), 1.25)

    def test_settings_per_theme_and_bad_values(self):
        s = FakeSettings()
        dark, light = Theme("dark"), Theme("light")
        self.assertEqual(B.read(s, dark), ("", "dots"))
        B.write(s, dark, color="#18222e", grid="lines")
        self.assertEqual(B.read(s, dark), ("#18222E", "lines"))
        self.assertEqual(B.read(s, light), ("", "dots"))          # the light theme keeps its own
        B.write(s, dark, grid="none")
        self.assertEqual(B.read(s, dark), ("#18222E", "none"))   # one part changes, the other stays
        for junk in ({"dark": {"color": "red", "grid": "zigzag"}}, {"dark": "x"}, "x", None):
            s[B.KEY] = junk
            self.assertEqual(B.read(s, dark), ("", "dots"))
        for c in ("#111111", "#222222", "#111111", "nope"):
            if B.valid(c):
                B.remember(s, c)
        self.assertEqual(B.recents(s), ["#111111", "#222222"])


class CanvasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def render(self, view) -> QImage:
        view.resize(240, 160)
        img = QImage(240, 160, QImage.Format_ARGB32)
        p = QPainter(img)
        view.render(p)
        p.end()
        return img

    def test_the_canvas_paints_the_choice_and_follows_the_theme(self):
        ctx = FakeCtx()
        view = WorkflowView(Theme("dark"))
        ctl = B.BackdropController(view, ctx)
        self.assertEqual(self.render(view).pixelColor(3, 3).name().upper(), Theme("dark")["bg"].upper())
        ctl.set_color("#18222E")
        ctl.set_grid("none")
        self.assertEqual(self.render(view).pixelColor(3, 3).name().upper(), "#18222E")
        self.assertGreater(ctx.settings.saved, 0)
        ctl.set_grid("lines")
        self.render(view)                                     # draws without trouble
        view.set_theme(Theme("light"))
        ctl.apply()
        self.assertIsNone(view.backdrop[0])                   # light has nothing chosen: the theme's background
        view.set_theme(Theme("dark"))
        ctl.apply()
        self.assertEqual(view.backdrop[0].name().upper(), "#18222E")
        ctl.reset()
        self.assertEqual(B.read(ctx.settings, view.theme), ("", "dots"))

    def test_the_menu_lists_tones_recent_colours_and_grids(self):
        ctx = FakeCtx()
        view = WorkflowView(Theme("dark"))
        ctl = B.BackdropController(view, ctx)
        B.remember(ctx.settings, "#123456")
        ctl.set_color("#123456")
        menu = QMenu()
        sub = ctl.add_menu(menu)
        texts = [a.text() for a in sub.actions() if a.text()]
        for name in ("Theme default", "Slate", "Recent", "#123456", "Custom colour…", "Dots", "Lines", "No grid",
                     "Reset to the theme's default"):
            self.assertIn(name, texts)
        checked = [a.text() for a in sub.actions() if a.isChecked()]
        self.assertEqual(checked, ["#123456", "Dots"])
        next(a for a in sub.actions() if a.text() == "Slate").trigger()
        self.assertEqual(B.read(ctx.settings, view.theme)[0], "#18222E")

    def test_cancel_in_the_picker_puts_the_colour_back(self):
        ctx = FakeCtx()
        view = WorkflowView(Theme("dark"))
        ctl = B.BackdropController(view, ctx)
        ctl.set_color("#18222E")
        seen = []

        def drive(accept: bool, colour: str):
            dlg = next(w for w in QApplication.topLevelWidgets() if isinstance(w, QColorDialog) and w.isVisible())
            dlg.setCurrentColor(QColor(colour))
            seen.append(view.backdrop[0].name().upper())          # previewed live
            dlg.accept() if accept else dlg.reject()

        QTimer.singleShot(50, lambda: drive(False, "#FF0000"))
        ctl.pick()
        self.assertEqual(seen, ["#FF0000"])
        self.assertEqual(view.backdrop[0].name().upper(), "#18222E")
        self.assertEqual(B.read(ctx.settings, view.theme)[0], "#18222E")

        QTimer.singleShot(50, lambda: drive(True, "#0A0F1D"))     # almost the cards' own colour: allowed, with a note
        ctl.pick()
        self.assertEqual(B.read(ctx.settings, view.theme)[0], "#0A0F1D")
        self.assertEqual(B.recents(ctx.settings)[0], "#0A0F1D")
        self.assertEqual(ctx.toasts[-1][1], "warning")


if __name__ == "__main__":
    unittest.main()
