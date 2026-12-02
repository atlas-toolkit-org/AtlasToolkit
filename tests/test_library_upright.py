"""
A 3D model of My assets, shown better and stood upright (geom/orient.py, Library.set_view / upright / use_original,
ui/library/adjust.py): turns, the base finder, crumbs left out of the framing, the upright copy (format, polygons,
frame, centre and floor, never over the original), the saved view and its picture, and both windows driven
offscreen, with the open tools following the copy. Everything happens in temporary folders.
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

from atlas_toolkit.geom import frame3d, orient  # noqa: E402


def box_obj(path: Path, size=(1.0, 4.0, 2.0), at=(5.0, 3.0, -1.0)) -> Path:
    """A box of quads, written as an OBJ (so stored Y-up, its tall side along Y)."""
    corners = {}
    lines = ["# a test box"]
    for x in (0, 1):
        for y in (0, 1):
            for z in (0, 1):
                corners[(x, y, z)] = len(corners) + 1
                lines.append(f"v {at[0] + x * size[0]} {at[1] + y * size[1]} {at[2] + z * size[2]}")
    quads = [((0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)), ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)),
             ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)), ((0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)),
             ((0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)), ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1))]
    lines += ["f " + " ".join(str(corners[c]) for c in q) for q in quads]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def tilted_box_stl(path: Path, angle=0.4) -> Path:
    import trimesh
    m = trimesh.creation.box((2.0, 2.0, 1.0))
    m.apply_transform(trimesh.transformations.rotation_matrix(angle, (1, 0, 0)))
    m.export(path)
    return path


class OrientTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="atlas_upright_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_start_is_the_tools_auto(self):
        obj = box_obj(self.tmp / "statue.obj")
        R, how = orient.start_rotation(obj)
        self.assertEqual(how, "guessed")
        up, front = frame3d.guess_axes(frame3d.model_extent(obj), "obj")
        np.testing.assert_allclose(R, frame3d.rotation(up, front))
        self.assertEqual(orient.axes_of(R), ("+y", "+z"))

    def test_quarter_turns_stay_exact_and_compose(self):
        R = np.eye(3)
        for _ in range(4):
            R = orient.turn(R, "z", 90)
        np.testing.assert_array_equal(R, np.eye(3))
        R = orient.turn(np.eye(3), "x", 90)
        self.assertTrue(orient.is_rotation(R))
        self.assertEqual(orient.axes_of(R), ("+y", "+z"))       # tipped a quarter turn: its +Y is up now
        self.assertIsNone(orient.axes_of(orient.turn(np.eye(3), "z", 15)))
        self.assertIn("°", orient.describe_turn(orient.turn(np.eye(3), "z", 15)))
        self.assertFalse(orient.is_rotation(np.diag([1.0, 1.0, -1.0])))       # a mirror is not a turn

    def test_placed_is_centred_and_on_the_floor(self):
        V = np.array([[5.0, 3, -1], [6, 7, 1], [5.5, 5, 0]])
        P = orient.placed(V, np.eye(3))
        self.assertAlmostEqual(P[:, 2].min(), 0.0)
        np.testing.assert_allclose((P.min(0) + P.max(0))[:2] / 2, [0, 0])

    def test_a_slanted_box_stands_on_its_base(self):
        import trimesh
        m = trimesh.load(tilted_box_stl(self.tmp / "slant.stl"), process=True)
        B = orient.stand_on_base(m.vertices, m.faces)
        self.assertTrue(orient.is_rotation(B))
        P = np.asarray(m.vertices) @ B.T
        self.assertAlmostEqual(float(np.ptp(P[:, 2])), 1.0, places=5)       # its 1-thick side is upright again
        flat = trimesh.creation.box((2.0, 2.0, 1.0))
        np.testing.assert_allclose(orient.stand_on_base(flat.vertices, flat.faces), np.eye(3))   # already standing

    def test_crumbs_are_left_out_of_the_main_piece(self):
        import trimesh
        big = trimesh.creation.icosphere(3)
        speck = trimesh.creation.icosphere(0, radius=0.05)
        speck.apply_translation((10, 0, 0))
        both = trimesh.util.concatenate([big, speck])
        keep = orient.main_piece(both.vertices, both.faces)
        self.assertEqual(int(keep.sum()), len(big.vertices))
        twin = big.copy()
        twin.apply_translation((3, 0, 0))
        pair = trimesh.util.concatenate([big, twin])
        self.assertTrue(orient.main_piece(pair.vertices, pair.faces).all())     # two real pieces stay

    def test_the_copy_is_upright_keeps_its_quads_and_says_so(self):
        obj = box_obj(self.tmp / "statue.obj")
        before = obj.read_bytes()
        R, _ = orient.start_rotation(obj)
        dst = orient.write_placed(obj, R)
        self.assertEqual(dst, self.tmp / "statue_upright.obj")
        self.assertEqual(obj.read_bytes(), before)                       # the original is untouched
        from atlas_toolkit.geom.surface import load_surface, read_frame
        s = load_surface(dst)
        self.assertEqual(len(s.faces), 6)
        self.assertTrue(all(len(f) == 4 for f in s.faces))
        np.testing.assert_allclose(s.vertices.min(0), [-0.5, -1.0, 0.0], atol=1e-9)
        np.testing.assert_allclose(s.vertices.max(0), [0.5, 1.0, 4.0], atol=1e-9)
        self.assertEqual(read_frame(dst), orient.CANONICAL)
        R2, how = orient.start_rotation(dst)                             # every tool's Auto takes it as it is
        self.assertEqual(how, "its own frame")
        np.testing.assert_allclose(R2, np.eye(3))
        up, front, _rot, source = frame3d.resolve_axes(str(dst), {"up_axis": "auto", "front": "auto"})
        self.assertEqual((up, front, source), ("+z", "-y", "embedded mesh frame"))
        from atlas_toolkit.geom.mesh import read_signature
        self.assertTrue(read_signature(dst).startswith("atlas-toolkit:library-upright"))

    def test_formats_and_names(self):
        stl = tilted_box_stl(self.tmp / "slant.stl")
        out = orient.write_placed(stl, np.eye(3))
        self.assertEqual(out.suffix, ".stl")
        from atlas_toolkit.geom.surface import read_frame
        self.assertEqual(read_frame(out)["up"], "+z")
        self.assertEqual(orient.placed_name(stl).name, "slant_upright-2.stl")          # the first is taken
        self.assertEqual(orient.placed_name(out).name, "slant_upright-2.stl")          # no _upright_upright
        self.assertEqual(orient.placed_name(self.tmp / "a.glb").name, "a_upright.ply")
        self.assertEqual(orient.placed_name(self.tmp / "a.off", self.tmp / "x").parent, self.tmp / "x")
        import trimesh
        glb = self.tmp / "piece.glb"
        trimesh.creation.box((1, 2, 3)).export(glb)
        out = orient.write_placed(glb, np.eye(3))
        self.assertEqual(out.name, "piece_upright.ply")
        with self.assertRaises(ValueError):
            orient.write_placed(stl, np.diag([1.0, 1.0, -1.0]))
        with self.assertRaises(ValueError):
            orient.write_placed(stl, np.eye(3), stl)
        self.assertFalse([p for p in self.tmp.iterdir() if p.name.startswith(".")])     # no temporary left


class PictureTests(unittest.TestCase):
    def test_a_view_is_made_whole_and_safe(self):
        from atlas_toolkit.geom.asset_preview import VIEW, mesh_view
        self.assertEqual(mesh_view(None), VIEW)
        self.assertEqual(mesh_view({"azimuth": "x", "elevation": float("nan")}), VIEW)
        v = mesh_view({"azimuth": 270, "elevation": 120, "main": 1})
        self.assertEqual((v["azimuth"], v["elevation"], v["main"]), (-90.0, 89.0, True))

    def test_framing_the_main_piece_draws_it_larger(self):
        import trimesh
        from atlas_toolkit.geom.asset_preview import render_mesh
        big = trimesh.creation.icosphere(3)
        speck = trimesh.creation.icosphere(0, radius=0.05)          # 20 faces: under 5 % of the sphere's 1280
        speck.apply_translation((12, 0, 0))
        m = trimesh.util.concatenate([big, speck])
        V, F = np.asarray(m.vertices), np.asarray(m.faces)
        cover = [int((np.asarray(render_mesh(V, F, 96, {"main": main}))[..., 3] > 128).sum()) for main in (0, 1)]
        self.assertGreater(cover[1], 4 * cover[0])


class LibraryRecordTests(unittest.TestCase):
    def setUp(self):
        from atlas_toolkit.core.library import Library
        self.tmp = Path(tempfile.mkdtemp(prefix="atlas_upright_lib_"))
        self.obj = box_obj(self.tmp / "statue.obj")
        self.lib = Library(self.tmp / "library.json", self.tmp / "thumbs")
        self.lib.add([str(self.obj)])
        self.a = self.lib.assets[0]

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_a_view_is_kept_and_makes_its_own_picture(self):
        lib, a = self.lib, self.a
        lib.inspect(a)
        first = a.thumb
        self.assertFalse(lib.set_view(a, {"azimuth": -28, "elevation": 14}))   # the default is no view
        self.assertTrue(lib.set_view(a, {"azimuth": 40, "elevation": 30, "main": True}))
        self.assertEqual(a.thumb, "")
        self.assertTrue(lib.needs_inspect(a))
        lib.inspect(a)
        self.assertNotEqual(a.thumb, first)
        stale = lib.read_preview(a.path, a.kind)                     # made for the old view meanwhile
        self.assertFalse(lib.apply_preview(a, stale))
        lib.save()
        from atlas_toolkit.core.library import Library
        b = Library.load(self.tmp / "library.json", self.tmp / "thumbs").assets[0]
        self.assertEqual(b.view, {"azimuth": 40.0, "elevation": 30.0, "main": True})
        self.assertTrue(lib.set_view(a, None))
        self.assertNotIn("view", a.to_dict())                        # unset keys are not written

    def test_upright_switches_to_the_copy_and_back(self):
        lib, a = self.lib, self.a
        before = self.obj.read_bytes()
        R, _ = orient.start_rotation(self.obj)
        mapping = lib.upright(a, R)
        new = self.tmp / "statue_upright.obj"
        self.assertEqual(mapping, {str(self.obj): str(new)})
        self.assertEqual((a.path, a.original), (str(new), str(self.obj)))
        self.assertEqual(a.title, "statue")                          # the same model: the card keeps its name
        self.assertEqual(lib.status(a), "changed")                  # read again
        self.assertEqual(self.obj.read_bytes(), before)
        lib.upright(a, orient.turn(np.eye(3), "z", 90))              # again, from the copy: the first original stays
        self.assertEqual(a.original, str(self.obj))
        self.assertEqual(Path(a.path).name, "statue_upright-2.obj")
        lib.save()
        from atlas_toolkit.core.library import Library
        b = Library.load(self.tmp / "library.json", self.tmp / "thumbs").assets[0]
        self.assertEqual(b.original, str(self.obj))
        self.assertEqual(lib.use_original(a), {str(self.tmp / "statue_upright-2.obj"): str(self.obj)})
        self.assertEqual((a.path, a.original, a.name), (str(self.obj), "", ""))
        self.assertEqual(lib.use_original(a), {})                     # no copy any more
        self.assertTrue(new.is_file())                                # the copies are never deleted

    def test_use_original_refuses_when_it_cannot(self):
        lib, a = self.lib, self.a
        lib.upright(a, np.eye(3))
        lib.add([str(self.obj)])                                     # the original is an asset of its own now
        self.assertEqual(lib.use_original(a), {})
        lib.remove([lib.by_path(str(self.obj)).id])
        os.remove(self.obj)
        self.assertEqual(lib.use_original(a), {})
        with self.assertRaises(ValueError):
            lib.upright(type(a)(id="x", path=str(self.tmp / "p.png"), kind="image"), np.eye(3))

    def test_older_files_and_junk_read(self):
        from atlas_toolkit.core.library import Asset
        a = Asset.from_dict({"path": "x.stl", "kind": "mesh", "view": "nonsense", "original": None})
        self.assertEqual((a.view, a.original), ({}, ""))
        d = Asset.from_dict({"path": "x.stl", "kind": "mesh"}).to_dict()
        self.assertNotIn("view", d)
        self.assertNotIn("original", d)


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="atlas_upright_ui_"))
        from PySide6.QtWidgets import QApplication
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
        self.obj = box_obj(self.dir / "statue.obj")
        self.b = self.win.show_library().browser
        self.b.add_paths([str(self.obj)])
        self.a = self.hub.lib.assets[0]
        self.b.rail.setCurrentItem(self.b.rail_items["mine:all"])
        self.assertTrue(self.b.select_asset(self.a.id))
        self.wait(lambda: self.hub.lib.has_thumb(self.a))

    def wait(self, cond, timeout=120.0):
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            self.app.processEvents()
            if cond():
                return
            time.sleep(0.02)
        self.fail("timed out")

    def test_the_buttons_show_for_one_model(self):
        b = self.b
        self.assertFalse(b.a_tools3d.isHidden())
        self.assertTrue(b.b_preview.isEnabled() and b.b_upright.isEnabled())
        png = self.dir / "flat.png"
        from PIL import Image
        Image.new("RGB", (8, 8)).save(png)
        b.add_paths([str(png)])
        self.assertTrue(b.select_asset(self.hub.lib.by_path(str(png)).id))
        self.assertTrue(b.a_tools3d.isHidden())                      # an image has neither

    def test_adjust_preview_keeps_the_view(self):
        dlg = self.b.adjust_preview()
        try:
            self.wait(lambda: dlg.V is not None)
            self.assertTrue(dlg.b_ok.isEnabled())
            dlg.main.setChecked(True)
            dlg.set_view({"azimuth": 35.0, "elevation": 25.0, "main": True})
            if dlg.view.view is None:                                  # no OpenGL here: the camera is the start
                self.skipTest("no OpenGL view offscreen")
            dlg._render()
            self.wait(lambda: dlg._shown is not None and not dlg._rendering)
            self.assertIsNotNone(dlg.picture.pm)
            old = self.a.thumb
            dlg.b_ok.click()
            self.assertAlmostEqual(self.a.view["azimuth"], 35.0, places=3)
            self.assertAlmostEqual(self.a.view["elevation"], 25.0, places=3)
            self.assertTrue(self.a.view["main"])
            self.wait(lambda: self.hub.lib.has_thumb(self.a) and self.a.thumb != old)
        finally:
            dlg.close()

    def test_the_azimuths_match(self):
        from atlas_toolkit.ui.library.adjust import from_view_azimuth, to_view_azimuth
        for a in (-28.0, 0.0, 90.0, 179.0):
            self.assertAlmostEqual(from_view_azimuth(to_view_azimuth(a)), a)
        # the picture's 0 looks at the front from -Y; the 3D view's -90 looks from -Y as well
        self.assertEqual(to_view_azimuth(0.0), -90.0)

    def test_stand_upright_writes_a_copy_and_the_tools_follow(self):
        tool = self.win.open_tool("contour-lines", [str(self.obj)])
        self.win.show_library()
        before = self.obj.read_bytes()
        dlg = self.b.stand_upright()
        self.wait(lambda: dlg.V is not None)
        self.assertEqual(dlg.up.value(), "+y")                       # an OBJ: Y up, as the tools guess it
        dlg.up.buttons["+z"].click()                                # say Z, then turn it back with the buttons
        self.assertEqual(dlg.up.value(), "+z")
        dlg.b_xp.click()                                            # tip a quarter turn
        self.assertEqual(dlg.up.value(), "+y")
        dlg.b_xm.click()
        dlg.b_again.click()
        self.assertEqual(dlg.up.value(), "+y")
        dlg.step.set_value(15.0)
        dlg.b_zp.click()                                            # 15° spin: no longer a plain axis frame
        self.assertIsNone(dlg.up.value())
        dlg.b_zm.click()
        self.assertIn("4 tall", dlg.where.text())
        dlg.b_ok.click()
        self.wait(lambda: not dlg.isVisible())
        copy = self.dir / "statue_upright.obj"
        self.assertTrue(copy.is_file())
        self.assertEqual(self.obj.read_bytes(), before)
        self.assertEqual((self.a.path, self.a.original), (str(copy), str(self.obj)))
        self.assertIn(str(copy.resolve()), [str(Path(k).resolve()) for k in tool.rows])
        self.wait(lambda: self.hub.lib.has_thumb(self.a) and self.a.stats)
        self.assertIn("Upright copy of statue.obj", self.b.a_facts.text())
        self.assertIn("href='original'", self.b.a_facts.text())
        self.b.a_facts.linkActivated.emit("original")
        self.assertEqual((self.a.path, self.a.original), (str(self.obj), ""))
        self.assertNotIn("Upright copy", self.b.a_facts.text())
        self.assertIn(str(self.obj.resolve()), [str(Path(k).resolve()) for k in tool.rows])

    def test_a_folder_that_cannot_be_written_asks_for_another(self):
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        dlg = self.b.stand_upright()
        self.wait(lambda: dlg.V is not None)
        other = self.dir / "elsewhere"
        other.mkdir()
        real = orient.write_placed
        calls = []

        def write(src, R, dst=None):
            calls.append(dst)
            if len(calls) == 1:
                raise PermissionError("read-only")
            return real(src, R, dst)
        with mock.patch.object(orient, "write_placed", write), \
                mock.patch.object(QMessageBox, "warning", return_value=QMessageBox.Save), \
                mock.patch.object(QFileDialog, "getExistingDirectory", return_value=str(other)):
            dlg.b_ok.click()
            self.wait(lambda: not dlg.isVisible())
        self.assertEqual(Path(self.a.path), other / "statue_upright.obj")
        self.assertEqual(self.a.original, str(self.obj))


if __name__ == "__main__":
    unittest.main()
