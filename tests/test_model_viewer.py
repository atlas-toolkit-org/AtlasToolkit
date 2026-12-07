"""
The Library's Model viewer (ui/library/viewer.py) offscreen: opened from a My assets mesh and a bundled catalogue
model, by double-click, Space, right-click and the details' button; a picker's double-click still chooses, and an
image's still opens Open in…; one window per file; the quality levels (the camera stays), the view presets and keys,
upright or as stored, the health check and Open in Repair Mesh, the side panel's state, Save image. Where this
machine draws no OpenGL offscreen, the parts that need a camera skip (run once with QT_QPA_PLATFORM=windows for
real GL). Everything happens in temporary folders.
"""
import _isolate  # first: settings and caches stay in a temporary folder
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from atlas_toolkit.ui.catalogue import ALL  # noqa: E402


def sphere_stl(path: Path, subdivisions: int = 5, hole: bool = False) -> Path:
    """An icosphere (20 480 faces at 5), optionally with a few faces taken out (a hole)."""
    import trimesh
    m = trimesh.creation.icosphere(subdivisions=subdivisions, radius=10.0)
    if hole:
        m = trimesh.Trimesh(m.vertices, m.faces[6:], process=False)
    m.export(path)
    return path


class ViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="atlas_viewer_"))
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
        if QApplication.instance() is None:           # as ui/app.py: the viewer's window shares the GL shaders
            QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
        cls.app = QApplication.instance() or QApplication([])
        from atlas_toolkit.core.history import History
        from atlas_toolkit.core.library import Library
        from atlas_toolkit.core.registry import registry
        from atlas_toolkit.core.settings import AppSettings
        from atlas_toolkit.ui.bridge import JobBridge
        from atlas_toolkit.ui.context import AppContext
        from atlas_toolkit.ui.library.hub import LibraryHub
        from atlas_toolkit.ui.shell import MainWindow
        from atlas_toolkit.ui.theme import load_fonts
        load_fonts()
        cls.ctx = AppContext(registry(), AppSettings(cls.tmp / "cfg"), JobBridge(), History(cls.tmp / "h.jsonl"))
        cls.ctx.settings.set("catalogue_dir", str(cls.tmp / "Catalogue"))
        cls.ctx.library_hub = LibraryHub(cls.ctx, Library(cls.tmp / "library.json", cls.tmp / "thumbs"))
        cls.win = MainWindow(cls.ctx)
        cls.win.quiet_close = True

    @classmethod
    def tearDownClass(cls):
        cls.win.close()
        cls.ctx.bridge.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.hub = self.ctx.library_hub
        self.hub.remove([a.id for a in self.hub.lib.assets])
        self.dir = Path(tempfile.mkdtemp(prefix="files_", dir=self.tmp))
        self.stl = sphere_stl(self.dir / "ball.stl")
        self.b = self.win.show_library().browser
        self.b.add_paths([str(self.stl)])
        self.a = self.hub.lib.by_path(str(self.stl))
        self.b.rail.setCurrentItem(self.b.rail_items["mine:all"])
        self.assertTrue(self.b.select_asset(self.a.id))

    def tearDown(self):
        from atlas_toolkit.ui.library.viewer import open_viewers
        for w in open_viewers():
            try:
                w.close()
            except RuntimeError:
                pass
        self.app.processEvents()

    def wait(self, cond, timeout=120.0):
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            self.app.processEvents()
            if cond():
                return
            time.sleep(0.02)
        self.fail("timed out")

    def ready(self, w):
        self.wait(lambda: w.stats is not None and w.shown and not w.working)
        return w

    def card(self, grid, role, test):
        proxy = grid.model()
        for r in range(proxy.rowCount()):
            idx = proxy.index(r, 0)
            if test(idx.data(role)):
                return idx
        self.fail("no such card")

    # ------------------------------------------------------------------ opening
    def test_double_click_on_a_mesh_asset_opens_the_viewer(self):
        from atlas_toolkit.ui.library.assets import ROLE_ASSET
        from atlas_toolkit.ui.library.viewer import viewer_for
        idx = self.card(self.b.a_grid, ROLE_ASSET, lambda a: a.id == self.a.id)
        with mock.patch.object(self.b, "_open_menu") as menu:
            self.b.a_grid.doubleClicked.emit(idx)
        menu.assert_not_called()                                   # the viewer, not Open in…
        w = viewer_for(self.stl)
        self.assertIsNotNone(w)
        self.ready(w)
        self.assertIs(w.parent(), self.b.window())
        self.assertEqual(w.stats.triangles, 20480)
        self.assertEqual(w.level, "full")
        self.assertEqual(w.shown, "full")
        rows = w.sections["geometry"].values
        self.assertIn("20 480", rows["Triangles"].text())
        self.assertIn("My assets", w.sections["model"].values["Source"].text())
        self.assertFalse(w.isModal())

    def test_one_window_per_file(self):
        from atlas_toolkit.ui.library.viewer import open_viewers
        w1 = self.b.view_in_3d()
        w2 = self.b.view_in_3d()
        self.assertIs(w1, w2)
        self.assertEqual(sum(1 for w in open_viewers() if w.source.path == str(self.stl)), 1)
        other = sphere_stl(self.dir / "other.stl", 3)
        self.b.add_paths([str(other)])
        self.assertTrue(self.b.select_asset(self.hub.lib.by_path(str(other)).id))
        w3 = self.b.view_in_3d()
        self.assertIsNot(w3, w1)
        self.assertEqual(len(open_viewers()), 2)                   # several at once

    def test_enter_and_the_footer_keep_open_in(self):
        from PySide6.QtGui import QShortcut
        enter = [s for s in self.b.a_grid.findChildren(QShortcut) if s.key().toString() == "Return"]
        self.assertTrue(enter)
        with mock.patch.object(self.b, "_open_menu") as menu:
            enter[0].activated.emit()
            self.b.b_use.click()
        self.assertEqual(menu.call_count, 2)

    def test_an_image_double_click_still_opens_open_in(self):
        from PIL import Image

        from atlas_toolkit.ui.library.assets import ROLE_ASSET
        from atlas_toolkit.ui.library.viewer import open_viewers
        png = self.dir / "flat.png"
        Image.new("RGB", (8, 8)).save(png)
        self.b.add_paths([str(png)])
        aid = self.hub.lib.by_path(str(png)).id
        self.assertTrue(self.b.select_asset(aid))
        idx = self.card(self.b.a_grid, ROLE_ASSET, lambda a: a.id == aid)
        with mock.patch.object(self.b, "_open_menu") as menu:
            self.b.a_grid.doubleClicked.emit(idx)
        menu.assert_called_once()
        self.assertEqual(open_viewers(), [])

    def test_a_pickers_double_click_still_chooses(self):
        from atlas_toolkit.ui.library.assets import ROLE_ASSET
        from atlas_toolkit.ui.library.browser import LibraryBrowser
        from atlas_toolkit.ui.library.viewer import open_viewers
        p = LibraryBrowser(self.ctx, mode="picker", accept=(".stl",), state_key="test_picker_view")
        try:
            p.rail.setCurrentItem(p.rail_items["mine:all"])
            self.assertTrue(p.select_asset(self.a.id))
            got = []
            p.used.connect(got.append)
            p.a_grid.doubleClicked.emit(self.card(p.a_grid, ROLE_ASSET, lambda a: a.id == self.a.id))
            self.assertEqual(got, [[str(self.stl)]])
            self.assertEqual(open_viewers(), [])
            w = p.view_in_3d()                                     # the viewer is still there, on request
            self.assertIsNotNone(w)
        finally:
            p.deleteLater()

    def test_space_opens_and_closes_it(self):
        from PySide6.QtGui import QShortcut

        from atlas_toolkit.ui.library.viewer import viewer_for
        space = next(s for s in self.b.a_grid.findChildren(QShortcut) if s.key().toString() == "Space")
        space.activated.emit()
        w = viewer_for(self.stl)
        self.assertIsNotNone(w)
        space.activated.emit()
        self.wait(lambda: viewer_for(self.stl) is None)

    def test_the_menus_and_buttons_offer_it(self):
        from PySide6.QtWidgets import QMenu

        from atlas_toolkit.ui.library.assets import ROLE_ASSET
        self.assertFalse(self.b.b_view3d.isHidden())
        self.assertTrue(self.b.b_view3d.isEnabled())
        seen = []

        class Recording(QMenu):                 # PySide ignores a patched QMenu.exec: a subclass records instead
            def exec(self, *a):
                seen.append([x.text() for x in self.actions()])

        with mock.patch("atlas_toolkit.ui.library.browser.QMenu", Recording):
            idx = self.card(self.b.a_grid, ROLE_ASSET, lambda a: a.id == self.a.id)
            self.b._asset_menu(self.b.a_grid.visualRect(idx).center())
            self.b.rail.setCurrentItem(self.b.rail_items[ALL])
            self.b.grid.setCurrentIndex(self.b.grid.model().index(0, 0))
            self.b._model_menu(self.b.grid.visualRect(self.b.grid.model().index(0, 0)).center())
        self.assertIn("View in 3D…", seen[0])
        self.assertIn("View in 3D…", seen[1])
        self.assertIn("Open in…", seen[1])
        self.assertFalse(self.b.b_view.isHidden())                 # the catalogue's details page too

    def test_a_catalogue_model_is_unpacked_then_shown(self):
        from atlas_toolkit.ui.catalogue import ROLE_MODEL
        from atlas_toolkit.ui.library.viewer import viewer_for
        self.b.rail.setCurrentItem(self.b.rail_items[ALL])
        bundled = sorted((m for m in self.b.cat.models() if self.b.cat.status(m) == "bundled"),
                         key=lambda m: m.triangles)
        if not bundled:
            self.skipTest("no bundled catalogue models in this checkout")
        m = bundled[0]
        idx = self.card(self.b.grid, ROLE_MODEL, lambda x: x.id == m.id)
        self.b.grid.setCurrentIndex(idx)
        with mock.patch.object(self.b, "_open_menu") as menu:
            self.b.grid.doubleClicked.emit(idx)
            self.wait(lambda: viewer_for(self.b.cat.path_for(m)) is not None)
        menu.assert_not_called()
        w = self.ready(viewer_for(self.b.cat.path_for(m)))
        self.assertEqual(w.source.kind, "catalogue")
        self.assertIn("Atlas catalogue", w.sections["model"].values["Source"].text())
        self.assertIn("Licence", w.sections["model"].values)
        self.assertEqual(w.stats.triangles, m.triangles)
        self.assertNotIn(m.id, self.b.proxy.recent)                # looking is not using

    # ------------------------------------------------------------------ in the window
    def test_quality_levels_keep_the_camera(self):
        from atlas_toolkit.geom import model_stats as ms
        caps = dict(ms.LEVELS)
        try:
            ms.LEVELS.update(draft=2_000, balanced=8_000)
            w = self.ready(self.b.view_in_3d())
            self.assertEqual(w.shown, "full")                       # 20 480 triangles: whole
            w.view.set_camera(33.0, 21.0)
            w.set_level("draft")
            self.wait(lambda: w.shown == "draft")
            self.assertLessEqual(w.shown_faces(), 2_000)
            w.set_level("balanced")
            self.wait(lambda: w.shown == "balanced")
            self.assertLessEqual(len(w.levels["balanced"][1]), 8_000)
            w.set_level("draft")                                    # kept: at once
            self.assertEqual(w.shown, "draft")
            self.assertIn("of 20 480 triangles · Draft", w.hud.lines[0])
            if w.view.view is None:
                self.skipTest("no OpenGL view offscreen")
            az, el = w.view.camera()
            self.assertAlmostEqual(az, 33.0, places=3)
            self.assertAlmostEqual(el, 21.0, places=3)
        finally:
            ms.LEVELS.clear()
            ms.LEVELS.update(caps)

    def test_a_big_model_starts_lighter(self):
        from atlas_toolkit.geom import model_stats as ms
        with mock.patch.object(ms, "FULL_UP_TO", 5_000), mock.patch.dict(ms.LEVELS, draft=1_000, balanced=4_000):
            w = self.ready(self.b.view_in_3d())
            self.assertEqual(w.level, "balanced")
            self.assertEqual(w.quality.value(), "balanced")
            self.assertIsNotNone(w.preview)                          # the rough copy came first
            self.assertLessEqual(w.shown_faces(), 4_000)

    def test_presets_keys_and_projection(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        w = self.ready(self.b.view_in_3d())
        before = self.ctx.settings.get("mesh_display")
        try:
            QTest.keyClick(w, Qt.Key_W)                              # the next display style, shared with the tools
            self.assertEqual(self.ctx.settings.get("mesh_display")["style"], "edges")
            self.assertEqual(w.view.display["style"], "edges")
            if w.view.view is None:
                self.skipTest("no OpenGL view offscreen")
            w.look_from("top")
            self.assertEqual(w.view.camera(), (-90.0, 90.0))
            QTest.keyClick(w, Qt.Key_1, Qt.ControlModifier)
            self.assertEqual(w.view.camera(), (90.0, 0.0))           # Back
            QTest.keyClick(w, Qt.Key_3)
            self.assertEqual(w.view.camera(), (0.0, 0.0))            # Right
            QTest.keyClick(w, Qt.Key_Left)
            self.assertAlmostEqual(w.view.camera()[0], 15.0)
            self.assertFalse(w.view.orthographic())
            QTest.keyClick(w, Qt.Key_5)
            self.assertTrue(w.view.orthographic())
            self.assertEqual(w.projection.value(), "ortho")
            d0 = w.view.view.opts["distance"]
            QTest.keyClick(w, Qt.Key_Plus)
            self.assertLess(w.view.view.opts["distance"], d0)
            w.look_along("z")
            self.assertEqual(w.view.camera(), (-90.0, 90.0))
            w.look_along("z")                                         # again: from below
            self.assertEqual(w.view.camera(), (-90.0, -90.0))
            self.assertEqual(w.view.view.pan_button, Qt.RightButton)
        finally:
            self.ctx.settings.set("mesh_display", before or {})

    def test_upright_or_as_stored(self):
        box = self.dir / "tall.obj"                                   # tall along Y: an OBJ stands it up on Z
        V = np.array([[x, y, z] for x in (0, 1) for y in (0, 4) for z in (0, 2)], float)
        faces = [[1, 2, 4, 3], [5, 7, 8, 6], [1, 5, 6, 2], [3, 4, 8, 7], [1, 3, 7, 5], [2, 6, 8, 4]]
        box.write_text("\n".join([f"v {x} {y} {z}" for x, y, z in V]
                                 + ["f " + " ".join(map(str, f)) for f in faces]) + "\n")
        self.b.add_paths([str(box)])
        self.assertTrue(self.b.select_asset(self.hub.lib.by_path(str(box)).id))
        w = self.ready(self.b.view_in_3d())
        self.assertEqual(w.stats.polygons, 6)
        up = w.sections["geometry"].values["Size"].text()
        w.set_upright(False)
        stored = w.sections["geometry"].values["Size"].text()
        self.assertIn("1 × 4 × 2", stored)
        self.assertNotEqual(up, stored)
        self.assertEqual(w.orientation.value(), "stored")

    def test_health_and_repair(self):
        broken = sphere_stl(self.dir / "broken.stl", 3, hole=True)
        self.b.add_paths([str(broken)])
        self.assertTrue(self.b.select_asset(self.hub.lib.by_path(str(broken)).id))
        w = self.ready(self.b.view_in_3d())
        self.wait(lambda: w.health is not None)
        self.assertFalse(w.health.solid)
        self.assertIn("open edge", w.health_text.text())
        self.assertFalse(w.b_repair.isHidden())
        self.assertFalse(w.show_problems.isHidden())
        w.show_problems.setChecked(True)
        if w.view.view is not None:
            self.assertGreater(len(w.view.mesh.marks), 0)
        with mock.patch.object(self.ctx, "open_tool") as open_tool:
            w.b_repair.click()
        open_tool.assert_called_once_with("mesh-repair", [str(broken)])

    def test_a_clean_model_is_clean(self):
        w = self.ready(self.b.view_in_3d())
        self.wait(lambda: w.health is not None)
        self.assertTrue(w.health.solid)
        self.assertTrue(w.b_repair.isHidden())
        self.assertIn("clean closed solid", w.health_text.text())
        self.assertAlmostEqual(w.stats.volume, 4 / 3 * np.pi * 1000, delta=60)

    def test_a_big_model_checks_health_on_request(self):
        from atlas_toolkit.geom import model_stats as ms
        with mock.patch.object(ms, "HEALTH_AUTO", 100):
            w = self.ready(self.b.view_in_3d())
            self.assertIsNone(w.health)
            self.assertFalse(w.b_check.isHidden())
            w.b_check.click()
            self.wait(lambda: w.health is not None)
            self.assertTrue(w.b_check.isHidden())

    def test_space_closes_the_window_for_good(self):
        """Space (and any close the program makes) was ignored: QDialog's close went through reject(), which closed
        again, so the window stayed, emptied, with its model and GL context, and the next Space opened another."""
        w = self.ready(self.b.view_in_3d())
        self.b.toggle_viewer()
        self.app.processEvents()
        try:
            self.assertFalse(w.isVisible(), "the viewer is still on screen")
        except RuntimeError:                       # already deleted: gone, as it should be
            pass
        from atlas_toolkit.ui.library.viewer import open_viewers
        self.assertNotIn(w, open_viewers())
        self.b.toggle_viewer()
        self.app.processEvents()
        self.assertEqual(len(open_viewers()), 1, "Space opens it again, once")

    def test_the_panel_and_window_are_remembered(self):
        w = self.ready(self.b.view_in_3d())
        w.b_panel.setChecked(False)
        w.sections["display"].head.setChecked(False)
        self.assertTrue(w.panel.isHidden())
        w.close()
        self.app.processEvents()
        state = self.ctx.settings.get("model_viewer_panel")
        self.assertEqual(state, {"open": False, "folded": ["display"]})
        self.assertTrue(self.ctx.settings.get("model_viewer_geometry"))
        w2 = self.b.view_in_3d()
        self.assertTrue(w2.panel.isHidden())
        self.assertTrue(w2.sections["display"].body.isHidden())
        w2.b_panel.setChecked(True)
        w2.sections["display"].head.setChecked(True)

    def test_save_image(self):
        w = self.ready(self.b.view_in_3d())
        if w.view.view is None:
            self.assertIsNone(w.save_image(str(self.dir / "shot.png")))
            self.skipTest("no OpenGL view offscreen")
        out = w.save_image(str(self.dir / "shot"))
        if out is None and os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            self.skipTest("no framebuffer offscreen")
        self.assertEqual(out, str(self.dir / "shot.png"))
        self.assertGreater((self.dir / "shot.png").stat().st_size, 1000)

    def test_a_file_that_cannot_be_read_says_so(self):
        from atlas_toolkit.ui.library.viewer import Source, open_viewer
        bad = self.dir / "bad.stl"
        bad.write_bytes(b"not a mesh at all")
        w = open_viewer(self.ctx, Source(str(bad), "bad"), self.win)
        self.wait(lambda: w.error)
        self.assertIn("Could not read", w.hud.lines[0])


if __name__ == "__main__":
    unittest.main()
