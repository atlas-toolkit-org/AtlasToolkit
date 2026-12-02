"""Shape Crop: the shape's geometry, the exact open clip, the solid booleans, the engine, and big meshes quickly."""
import _isolate  # first: settings and caches stay in a temporary folder
import math
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np
import trimesh

from atlas_toolkit.core.errors import ToolError
from atlas_toolkit.core.job import Job, execute, inspect_input
from atlas_toolkit.core.registry import registry
from atlas_toolkit.geom import mesh as gm
from atlas_toolkit.geom import region as R
from atlas_toolkit.geom import repair
from atlas_toolkit.tools.mesh_crop.engine import crop
from atlas_toolkit.tools.mesh_crop.mesh_crop import clip

TOOL = registry().get("mesh-crop")
PLACE = {"position": (4.0, 2.0, -3.0), "rotation": (20.0, 35.0, 10.0), "size": (70.0, 50.0, 90.0)}


class Ctx:
    def __init__(self):
        self.notes = []

    def progress(self, *a):
        pass

    def note(self, m):
        self.notes.append(m)

    warn = log = note

    def check_cancel(self):
        pass


def sphere(sub=5, radius=10.0, offset=(0.0, 0.0, 0.0)):
    s = trimesh.creation.icosphere(subdivisions=sub, radius=radius)
    s.apply_translation(offset)
    return s


def values(**kw):
    return TOOL.values({**PLACE, **kw})


def area(V, F):
    return float(np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1).sum() / 2)


def open_edges(F):
    return repair.open_half_edges(F)


class RegionTests(unittest.TestCase):
    def test_crossings_lie_on_the_shape(self):
        rng = np.random.default_rng(1)
        for kind in R.BUILT_IN:
            for c in R.constraints(kind):
                a = rng.uniform(-1, 1, (4000, 3))
                b = rng.uniform(-1, 1, (4000, 3))
                va, vb = R.value(c, a), R.value(c, b)
                cross = (va <= 0) != (vb <= 0)
                t = R.crossing(c, a[cross], b[cross], va[cross], vb[cross])
                p = a[cross] + t[:, None] * (b[cross] - a[cross])
                np.testing.assert_allclose(R.value(c, p), 0, atol=1e-12, err_msg=f"{kind} {c[0]}")

    def test_frame_sizes_and_reference(self):
        bounds = np.array([[0., 0., 0.], [10., 20., 40.]])
        p = {"reference": "center", "position": (1, 2, 3), "rotation": (0, 0, 0), "size_unit": "percent",
             "size": (50, 25, 100)}
        m = R.frame(bounds, p)
        np.testing.assert_allclose(np.linalg.norm(m[:3, :3], axis=0), (20, 10, 40))
        np.testing.assert_allclose(m[:3, 3], (6, 12, 23))
        m = R.frame(bounds, {**p, "reference": "world", "size_unit": "units"})
        np.testing.assert_allclose(np.linalg.norm(m[:3, :3], axis=0), (50, 25, 100))
        np.testing.assert_allclose(m[:3, 3], (1, 2, 3))

    def test_solids_match_the_exact_volumes(self):
        m = R.frame(np.array([[0., 0., 0.], [1., 1., 1.]]),
                    {"position": (0, 0, 0), "rotation": (10, 20, 30), "size_unit": "units", "size": (3, 4, 5)})
        for kind in R.BUILT_IN:
            body = R.solid(kind, m, 360)
            self.assertAlmostEqual(body.volume() / R.volume(kind, m), 1.0, delta=2e-3, msg=kind)

    def test_box_and_square_pyramid_are_as_in_0_1(self):
        """Saved settings keep their meaning: 0.1's box and pyramid constraints, as half-spaces."""
        def halfspaces(cs):
            rows = [np.append(n, d) / np.linalg.norm(n) for _, (n, d) in cs]
            return sorted(tuple(np.round(r, 9)) for r in rows)
        old_box = [("plane", (np.eye(3)[i] * s, .5)) for i in range(3) for s in (1.0, -1.0)]
        old_pyramid = [("plane", (np.array([0., 0., -1.]), .5))] + [
            ("plane", (np.array(n, float), .5)) for n in ((2, 0, 1), (-2, 0, 1), (0, 2, 1), (0, -2, 1))]
        self.assertEqual(halfspaces(R.constraints("box")), halfspaces(old_box))
        self.assertEqual(halfspaces(R.constraints(TOOL.values({"shape": "pyramid"}))), halfspaces(old_pyramid))
        self.assertEqual(TOOL.values({}).shape, "box")

    def test_polyhedra_agree_with_their_solids(self):
        rng = np.random.default_rng(3)
        m = np.eye(4)
        q = rng.uniform(-.55, .55, (20000, 3))
        cases = [{"shape": k} for k in R.POLYHEDRA] + [
            {"shape": "prism", "prism_sides": n} for n in (3, 5, 64)] + [
            {"shape": "pyramid", "pyramid_sides": n} for n in (3, 7)] + [
            {"shape": "faceted", "facets": n, "irregularity": 100.0, "seed": 9} for n in (4, 11, 64)]
        for p in cases:
            s = R.shape(TOOL.values(p))
            self.assertLessEqual(len(s.planes), R.MAX_PLANES)
            body = R.solid(s, m)
            data = body.to_mesh64()
            mesh = trimesh.Trimesh(np.asarray(data.vert_properties)[:, :3], np.asarray(data.tri_verts), process=False)
            away = np.abs(np.column_stack([R.value(c, q) for c in R.constraints(s)])).min(1) > 1e-6
            np.testing.assert_array_equal(R.inside(s, q[away]), mesh.contains(q[away]), err_msg=str(p))
            self.assertAlmostEqual(body.volume(), R.unit_volume(s), delta=1e-9, msg=str(p))
            self.assertTrue(np.all(s.points >= -.5 - 1e-12) and np.all(s.points <= .5 + 1e-12), p)
            self.assertAlmostEqual(float(np.ptp(s.points, axis=0).max()), 1.0, places=9)

    def test_regular_shapes_keep_their_proportions(self):
        hexagon = R.shape({"shape": "prism", "prism_sides": 6}).points
        ring = hexagon[hexagon[:, 2] > 0][:, :2]
        ring = ring[np.argsort(np.arctan2(*(ring - ring.mean(0)).T[::-1]))]
        sides = np.linalg.norm(np.roll(ring, -1, 0) - ring, axis=1)
        np.testing.assert_allclose(sides, sides[0], rtol=1e-9)
        for kind in ("tetrahedron", "octahedron", "dodecahedron", "icosahedron"):
            s = R.shape(kind)
            np.testing.assert_allclose(np.ptp(s.points, axis=0), 1.0, err_msg=kind)
            e = np.linalg.norm(s.edges[:, 1] - s.edges[:, 0], axis=1)
            np.testing.assert_allclose(e, e[0], rtol=1e-9, err_msg=kind)
            self.assertEqual(len(s.edges), {"tetrahedron": 6, "octahedron": 12}.get(kind, 30), kind)

    def test_faceted_solids(self):
        def facet(**kw):
            return R.shape({"shape": "faceted", **kw})
        a = facet(facets=17, irregularity=60.0, seed=5)
        self.assertIs(facet(facets=17, irregularity=60.0, seed=5), a)              # cached, the same solid
        b = R._built.__wrapped__("faceted", 17, 60.0, 5)
        np.testing.assert_allclose(a.planes, b.planes)                            # and reproducible
        self.assertFalse(np.allclose(np.sort(a.planes, 0), np.sort(facet(facets=17, irregularity=60.0,
                                                                          seed=6).planes, 0)))
        cube = facet(facets=6, irregularity=0.0)
        self.assertEqual(sorted(map(tuple, np.round(cube.planes, 9))),
                         sorted(map(tuple, np.round(R.shape("box").planes, 9))))
        for n in (4, 5, 9, 20, 40, 64):
            for seed in range(4):
                s = facet(facets=n, irregularity=100.0, seed=seed)
                self.assertTrue(4 <= len(s.planes) <= n, (n, seed, len(s.planes)))
                np.testing.assert_allclose(s.points.min(0), -.5)
                np.testing.assert_allclose(s.points.max(0), .5)
                self.assertIn(f"{len(s.planes)} faces", s.label)

    def test_choices_with_separators(self):
        p = TOOL.param("shape")
        self.assertNotIn(None, p.pairs())
        self.assertEqual([v for v, _ in p.pairs()], list(R.SHAPES))
        self.assertEqual(p.menu().count(None), 3)
        self.assertEqual(p.describe("faceted"), "Faceted solid")
        self.assertEqual(TOOL.values({"shape": "prism"}).shape, "prism")


class FileShapeTests(unittest.TestCase):
    """Any closed model as the shape: read, fitted into the unit cube, cut with like a built-in shape."""

    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="atlas_crop_file_"))

    def save(self, mesh, name):
        path = self.dir / name
        gm.write_stl(path, mesh.vertices, mesh.faces, "test")
        return str(path)

    def test_fit_and_native_placement(self):
        V = np.array([[0., 0, 0], [4, 0, 0], [0, 2, 0], [0, 0, 1]]) + (10, 20, 30)
        F = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
        for fit, ext in (("contain", (1, .5, .25)), ("stretch", (1, 1, 1))):
            s = R.file_shape(V, F, fit)
            np.testing.assert_allclose(np.ptp(s.mesh[0], axis=0), ext)
            np.testing.assert_allclose((s.mesh[0].min(0) + s.mesh[0].max(0)) / 2, 0, atol=1e-12)
            centre, size = R.native_placement(V, fit)
            m = R.frame(np.array([[0., 0, 0], [1, 1, 1]]), {"reference": "world", "position": centre,
                                                           "rotation": (0, 0, 0), "size_unit": "units",
                                                           "size": size})
            np.testing.assert_allclose(R.to_world(s.mesh[0], m), V, atol=1e-9)

    def test_a_ball_from_a_file_cuts_like_the_sphere(self):
        ball = trimesh.creation.icosphere(subdivisions=5, radius=7.0)
        ball.apply_translation((3.0, -2.0, 1.0))                   # its own place does not matter: it is fitted
        path = self.save(ball, "ball.stl")
        s = sphere(5)
        place = {"size": (60.0, 60.0, 60.0), "rotation": (0.0, 0.0, 0.0)}
        for op in ("intersect", "subtract", "union", "xor"):
            built, info_b = crop(Ctx(), s.copy(), values(shape="sphere", operation=op, segments=256, **place))
            filed, info_f = crop(Ctx(), s.copy(), values(shape="file", shape_file=path, operation=op, **place))
            vb = sum(trimesh.Trimesh(v, f, process=False).volume for _, v, f in built)
            vf = sum(trimesh.Trimesh(v, f, process=False).volume for _, v, f in filed)
            self.assertAlmostEqual(vf / vb, 1.0, delta=0.01, msg=op)
            for _, v, f in filed:
                self.assertTrue(repair.closed_and_consistent(f), op)
            self.assertIn("file ball.stl", info_f["shape"])

    def test_open_clip_by_a_file_box_matches_the_box(self):
        path = self.save(trimesh.creation.box((2.0, 2.0, 2.0)), "cube.stl")
        s = sphere(5)
        V, F = np.asarray(s.vertices), np.asarray(s.faces)
        p = values(shape="file", shape_file=path)
        m = R.frame(s.bounds, p)
        box = R.file_shape(*gm.load_arrays_cached(path))
        for keep in ("inside", "outside"):
            v1, f1, _ = clip(V, F, "box", m, keep)
            v2, f2, _ = clip(V, F, box, m, keep)
            # a crease of a mesh shape that falls inside one of the model's faces is cut straight across
            self.assertAlmostEqual(area(v2, f2) / area(v1, f1), 1.0, delta=2e-3, msg=keep)
            rim = np.unique(open_edges(f2))
            local = R.to_local(v2[rim], m)
            on_box = np.abs(np.abs(local).max(1) - .5)
            self.assertLess(on_box.max(), 1e-7, keep)

    def test_problems_with_the_file_are_explained(self):
        s = sphere(3)
        with self.assertRaises(ToolError) as e:
            crop(Ctx(), s.copy(), values(shape="file"))
        self.assertIn("Choose a shape file", str(e.exception))
        with self.assertRaises(ToolError) as e:
            crop(Ctx(), s.copy(), values(shape="file", shape_file=str(self.dir / "gone.stl")))
        self.assertIn("missing", str(e.exception))
        cap = sphere(3, radius=12.0)
        z = cap.vertices[cap.faces].mean(1)[:, 2]
        bowl = trimesh.Trimesh(cap.vertices, cap.faces[z < 2], process=False)    # a wide opening: no tidy closes it
        path = self.save(bowl, "bowl.stl")
        with self.assertRaises(ToolError) as e:
            crop(Ctx(), s.copy(), values(shape="file", shape_file=path, operation="union"))
        self.assertIn("Repair Mesh", e.exception.hint)
        pieces, info = crop(Ctx(), s.copy(), values(shape="file", shape_file=path, cut="open"))
        self.assertGreater(len(pieces[0][2]), 0)
        self.assertEqual(info["path"], "open")


class ClipTests(unittest.TestCase):
    def test_open_clip_is_exact_and_conforming(self):
        s = sphere(5)
        V, F = np.asarray(s.vertices), np.asarray(s.faces)
        for kind in R.BUILT_IN:
            p = values(shape=kind)
            m = R.frame(s.bounds, p)
            v, f, _ = clip(V, F, kind, m, "inside")
            self.assertGreater(len(f), 100)
            local = R.to_local(v, m)
            self.assertTrue(R.inside(kind, local * (1 - 1e-9)).all(), kind)
            # every open edge of the result is on the cut, i.e. on the shape's surface (no cracks inside)
            rim = np.unique(open_edges(f))
            on_surface = np.min(np.abs(np.column_stack([R.value(c, local[rim]) for c in R.constraints(kind)])), 1)
            self.assertLess(on_surface.max(), 1e-9, kind)
            # inside + outside give back the whole surface
            v2, f2, _ = clip(V, F, kind, m, "outside")
            self.assertAlmostEqual(area(v, f) + area(v2, f2), area(V, F), delta=1e-6 * area(V, F), msg=kind)

    def test_open_and_closed_cuts_keep_the_same_surface(self):
        s = sphere(6)
        for kind in R.BUILT_IN:
            pieces, _ = crop(Ctx(), s.copy(), values(shape=kind, cut="open"))
            open_area = area(pieces[0][1], pieces[0][2])
            pieces, info = crop(Ctx(), s.copy(), values(shape=kind))
            v, f = pieces[0][1], pieces[0][2]
            local = R.to_local(v, info["frame"])
            on_model = np.abs(np.linalg.norm(v[f].mean(1), axis=1) - 10) < 0.02    # faces of the model's own skin
            self.assertAlmostEqual(area(v, f[on_model]) / open_area, 1.0, delta=0.02, msg=kind)
            self.assertTrue(R.inside(kind, local * (1 - 1e-6)).all())

    def test_a_coarse_surface_still_meets_a_curved_shape(self):
        V = np.array([[-50., -50, 0], [50, -50, 0], [50, 50, 0], [-50, 50, 0]])
        F = np.array([[0, 1, 2], [0, 2, 3]])
        m = R.frame(np.array([[-50., -50, -1], [50, 50, 1]]),
                    {"position": (0, 0, 0), "rotation": (0, 0, 0), "size_unit": "units", "size": (40, 40, 40)})
        v, f, notes = clip(V, F, "sphere", m, "inside")
        self.assertAlmostEqual(area(v, f) / (math.pi * 20 ** 2), 1.0, delta=0.02)
        v, f, notes = clip(V, F, "sphere", m, "outside")
        self.assertAlmostEqual(area(v, f), 100 * 100 - math.pi * 400, delta=0.02 * math.pi * 400)
        self.assertEqual(len(open_edges(f)) > 4, True)


class BooleanTests(unittest.TestCase):
    def test_inclusion_exclusion_for_every_shape(self):
        for offset in ((0.0, 0.0, 0.0), (1e6, -2e6, 5e5)):
            s = sphere(5, offset=offset)
            A = s.volume
            for kind in R.BUILT_IN:
                vol = {}
                for op in ("intersect", "subtract", "union", "xor"):
                    pieces, info = crop(Ctx(), s.copy(), values(shape=kind, operation=op))
                    meshes = [trimesh.Trimesh(v, f, process=False) for _, v, f in pieces]
                    for mesh in meshes:
                        self.assertTrue(repair.closed_and_consistent(mesh.faces), f"{kind} {op} {offset}")
                    vol[op] = sum(mesh.volume for mesh in meshes)
                B = info["shape_volume"]
                tol = 1e-6 * (A + B)
                self.assertAlmostEqual(vol["union"] + vol["intersect"], A + B, delta=tol, msg=kind)
                self.assertAlmostEqual(vol["intersect"] + vol["subtract"], A, delta=tol, msg=kind)
                self.assertAlmostEqual(vol["xor"], vol["union"] - vol["intersect"], delta=tol, msg=kind)
                self.assertGreater(vol["intersect"], 0)


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="atlas_crop_"))

    def run_tool(self, src, out="out_crop.stl", **kw):
        box = {}
        job = Job(TOOL.id, "run", str(src), str(self.dir / out), dict(values(**kw)))
        execute(TOOL, job, lambda k, p: box.__setitem__(k, p) if k in ("done", "error") else None, lambda: False)
        return box

    def save(self, mesh, name):
        path = self.dir / name
        gm.write_stl(path, mesh.vertices, mesh.faces, "test")
        return path

    def test_signed_output_and_separate_remainders(self):
        src = self.save(sphere(4), "ball.stl")
        box = self.run_tool(src)
        self.assertNotIn("error", box)
        res = box["done"][0]
        self.assertTrue(gm.read_signature(Path(res.outputs[0])).startswith("atlas-toolkit:mesh-crop"))
        self.assertEqual(res.data["path"], "closed")
        box = self.run_tool(src, out="ball_crop.stl", operation="xor", shape="pyramid", export_mode="separate")
        res = box["done"][0]
        self.assertEqual([Path(o).name for o in res.outputs], ["ball_crop.stl", "ball_crop_shape.stl"])
        self.assertTrue(all(TOOL.inputs.exclude and any(__import__("re").search(x, Path(o).name)
                                                         for x in TOOL.inputs.exclude) for o in res.outputs))

    def test_open_models_clip_and_union_asks_for_repair(self):
        s = sphere(4)
        z = s.vertices[s.faces].mean(1)[:, 2]
        cut = trimesh.Trimesh(s.vertices, s.faces[z > -8], process=False)
        src = self.save(cut, "scan.stl")
        box = self.run_tool(src)
        res = box["done"][0]
        self.assertEqual(res.data["path"], "open")
        self.assertTrue(any("not a closed solid" in n for n in res.notes))
        box = self.run_tool(src, operation="union")
        err = box["error"]
        self.assertIn("Repair Mesh", str(err))
        info = inspect_input(TOOL, str(src))
        check = info.values["input_check"]
        self.assertEqual(check["state"], "repair")
        self.assertIn("union", check["when"])
        self.assertIsNone(TOOL.needs_for(TOOL.values({"operation": "intersect"})))
        self.assertEqual(TOOL.needs_for(TOOL.values({"operation": "xor"})), "solid")

    def test_the_report_names_the_shape(self):
        src = self.save(sphere(4), "ball.stl")
        cutter = self.save(trimesh.creation.icosphere(subdivisions=3, radius=4.0), "pebble.stl")
        for kw, words in (({"shape": "faceted", "facets": 9, "seed": 2}, "faceted, 9 faces"),
                          ({"shape": "prism", "prism_sides": 5}, "prism, 5 sides"),
                          ({"shape": "file", "shape_file": str(cutter)}, "file pebble.stl, proportions kept")):
            box = self.run_tool(src, **kw)
            self.assertNotIn("error", box, kw)
            self.assertIn(words, box["done"][0].report)

    def test_a_shape_away_from_the_model(self):
        s = sphere(3)
        with self.assertRaises(ToolError):
            crop(Ctx(), s.copy(), values(position=(100.0, 0.0, 0.0)))
        pieces, info = crop(Ctx(), s.copy(), values(position=(100.0, 0.0, 0.0), operation="subtract"))
        self.assertEqual(len(pieces[0][2]), len(s.faces))
        self.assertTrue(any("does not reach" in n for n in info["notes"]))

    def test_the_contract_fields(self):
        self.assertFalse(TOOL.official_presets)
        self.assertEqual(TOOL.per_input_label, "shape")
        self.assertEqual(set(TOOL.input_keys), set(TOOL.preset_skip))
        self.assertEqual(TOOL.strongest_need, "solid")
        self.assertIn("symmetric difference", TOOL.need_options("solid"))


class LargeMeshTests(unittest.TestCase):
    """A 1.3-million-face model through the whole tool. Generous ceilings (a busy CI runner), well above what a
    desktop takes (about 4 to 6 s each; scripts/dev/validate_mesh_crop.py measures up to 5M faces)."""

    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="atlas_crop_big_"))
        s = trimesh.creation.icosphere(subdivisions=8, radius=50.0)
        cls.V, cls.F = np.asarray(s.vertices), np.asarray(s.faces)
        cls.src = cls.dir / "big.stl"
        gm.write_stl(cls.src, cls.V, cls.F, "test")

    def run_tool(self, **kw):
        box = {}
        job = Job(TOOL.id, "run", str(self.src), str(self.dir / "big_crop.stl"), dict(values(**kw)))
        t = time.perf_counter()
        execute(TOOL, job, lambda k, p: box.__setitem__(k, p) if k in ("done", "error") else None, lambda: False)
        self.assertNotIn("error", box)
        return box["done"][0], time.perf_counter() - t

    def test_closed_crop_and_union_are_quick(self):
        for op, kind in (("intersect", "box"), ("union", "cylinder")):
            res, took = self.run_tool(operation=op, shape=kind)
            self.assertEqual(res.data["path"], "closed")
            self.assertLess(took, 40.0, f"{op} {kind}: {res.data['times']}")

    def test_open_clip_alone_is_quick(self):
        m = R.frame(np.array([self.V.min(0), self.V.max(0)]), values(shape="sphere", size=(130.0, 80.0, 110.0)))
        t = time.perf_counter()
        v, f, _ = clip(self.V, self.F, "sphere", m, "inside")
        self.assertLess(time.perf_counter() - t, 8.0)
        self.assertGreater(len(f), 10000)


if __name__ == "__main__":
    unittest.main()
