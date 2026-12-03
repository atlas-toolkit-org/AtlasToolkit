"""
The Model viewer's numbers and levels (geom/model_stats.py), no GUI: the level a model starts at, a cube's stats
(area 6, volume 1, closed), an open box's (no volume), and the face caps of each level.
"""
import _isolate  # first: settings and caches stay in a temporary folder
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from atlas_toolkit.geom import model_stats as ms


def cube():
    V = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], np.float64)
    F = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
                  [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]], np.int64)
    # wound outward (the volume comes out positive)
    from atlas_toolkit.geom.repair import signed_volume
    if signed_volume(V, F) < 0:
        F = F[:, ::-1].copy()
    return V, F


def sphere(n=80):
    import trimesh
    m = trimesh.creation.icosphere(subdivisions=n)
    return np.asarray(m.vertices), np.asarray(m.faces)


class LevelTests(unittest.TestCase):
    def test_auto_level_thresholds(self):
        self.assertEqual(ms.auto_level(1_000), "full")
        self.assertEqual(ms.auto_level(600_000), "full")
        self.assertEqual(ms.auto_level(600_001), "balanced")
        self.assertEqual(ms.auto_level(3_000_000), "balanced")
        self.assertEqual(ms.auto_level(3_000_001), "draft")

    def test_the_file_size_stands_in_for_an_unknown_count(self):
        self.assertEqual(ms.auto_level(0, 10_000_000, "scan.stl"), "full")         # ~200 000 triangles
        self.assertEqual(ms.auto_level(None, 100_000_000, "scan.stl"), "balanced")  # ~2 million
        self.assertEqual(ms.auto_level(0, 400_000_000, "scan.stl"), "draft")
        self.assertEqual(ms.auto_level(0, 0), "full")

    def test_level_faces(self):
        self.assertEqual(ms.level_faces("draft", 1_000_000), 150_000)
        self.assertEqual(ms.level_faces("balanced", 1_000_000), 600_000)
        self.assertEqual(ms.level_faces("full", 1_000_000), 1_000_000)
        self.assertEqual(ms.level_faces("draft", 1_000), 1_000)

    def test_level_copy_caps_the_faces(self):
        V, F = sphere(5)                                     # 20 480 faces
        caps = dict(ms.LEVELS)
        try:
            ms.LEVELS.update(draft=2_000, balanced=8_000)
            v, f = ms.level_copy(V, F, "draft")
            self.assertLessEqual(len(f), 2_000)
            self.assertGreater(len(f), 500)
            self.assertEqual((v.dtype, f.dtype), (np.float32, np.int32))
            self.assertLessEqual(len(ms.level_copy(V, F, "balanced")[1]), 8_000)
            self.assertEqual(len(ms.level_copy(V, F, "full")[1]), len(F))
            v, f = ms.fast_preview(V, F, 3_000)
            self.assertLessEqual(len(f), 3_000)
        finally:
            ms.LEVELS.clear()
            ms.LEVELS.update(caps)

    def test_a_small_model_is_its_own_level(self):
        V, F = cube()
        v, f = ms.level_copy(V, F, "draft")
        np.testing.assert_array_equal(f, F)


class StatsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="atlas_stats_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_a_cube(self):
        V, F = cube()
        p = self.tmp / "cube.stl"
        p.write_bytes(b"x" * 684)
        s = ms.stats(V, F, p)
        self.assertEqual((s.triangles, s.vertices), (12, 8))
        self.assertAlmostEqual(s.area, 6.0)
        self.assertTrue(s.watertight)
        self.assertAlmostEqual(s.volume, 1.0)
        self.assertEqual(s.extents, (1.0, 1.0, 1.0))
        self.assertEqual(s.centre, (0.5, 0.5, 0.5))
        self.assertAlmostEqual(s.diagonal, 3 ** 0.5)
        self.assertEqual((s.file_bytes, s.format), (684, "STL"))
        self.assertIsNone(s.polygons)

    def test_an_open_box_has_no_volume(self):
        V, F = cube()
        s = ms.stats(V, F[2:], None)
        self.assertFalse(s.watertight)
        self.assertIsNone(s.volume)
        self.assertAlmostEqual(s.area, 5.0)
        self.assertEqual((s.file_bytes, s.format), (0, ""))

    def test_area_in_chunks_is_the_same(self):
        V, F = sphere(4)
        self.assertAlmostEqual(ms.surface_area(V, F, chunk=97), ms.surface_area(V, F), places=9)

    def test_numbers_read_well(self):
        self.assertEqual(ms.count(1234567), "1 234 567")
        self.assertEqual(ms.number(12.3456), "12.35")
        self.assertEqual(ms.number(12345.6), "12 346")
        self.assertEqual(ms.number(None), "—")


if __name__ == "__main__":
    unittest.main()
