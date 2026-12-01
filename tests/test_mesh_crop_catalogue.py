"""Shape Crop on real models from the Atlas catalogue, from small to large: what people do with the tool.

The models come in three tiers of density (the catalogue's models are all closed solids, scaled to 200 units):

    small    15k-40k faces     Venus of Willendorf (light), Utah teapot, David head (light), Venus de Milo (light)
    medium   94k-260k faces    Spot, Lincoln mask, Doryphoros, an ammonite, David head, Nefertiti
    large    815k-1M faces     Pietà, David, Venus de Milo

The small and medium tiers are the starter set the build puts in the package; the large tier is read from
`build/catalogue/out` (scripts/catalogue.py prepare), so a machine that has built the catalogue runs it. A model that
is in neither place is skipped (CI has neither: it does not fetch the catalogue).

Each test is a use the tool is made for: crop a statue's head for a portrait, add a plinth under a bust, carve with a
catalogue model as the shape, clip a relief scan that is open at the back, run one setting over a batch, and the same
crop on the light and full versions of a model. The checks are the tool's promises: closed results stay closed, the
parts add up (inclusion and exclusion), open clips lie on the shape, the density of a model does not change what is
kept, and large models stay quick.
"""
import _isolate  # first: settings and caches stay in a temporary folder
import gzip
import re
import shutil
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np
import trimesh

from atlas_toolkit.core.catalogue import Catalogue
from atlas_toolkit.core.job import Job, execute
from atlas_toolkit.core.registry import registry
from atlas_toolkit.geom import mesh as gm
from atlas_toolkit.geom import region as R
from atlas_toolkit.geom import repair
from atlas_toolkit.tools.mesh_crop.engine import crop
from atlas_toolkit.tools.mesh_crop.mesh_crop import clip

TOOL = registry().get("mesh-crop")
ROOT = Path(__file__).resolve().parents[1]
PREPARED = ROOT / "build" / "catalogue" / "out"           # scripts/catalogue.py prepare writes every model here

SMALL = ("venus-of-willendorf-light", "utah-teapot", "david-head-light", "venus-de-milo-light")
MEDIUM = ("spot", "lincoln-mask-mills", "doryphoros", "ammonite-douvilleiceras", "david-head", "nefertiti")
LARGE = ("pieta", "david", "venus-de-milo")

_CATALOGUE = Catalogue.load()
_DIR = Path(tempfile.mkdtemp(prefix="atlas_crop_catalogue_"))
_MESHES: dict = {}


def model_path(model_id: str) -> Path | None:
    """The model's .ply, unpacked from the package's starter set or the prepared catalogue; None when neither has it."""
    target = _DIR / f"{model_id}.ply"
    if target.is_file():
        return target
    m = _CATALOGUE.get(model_id)
    for gz in (_CATALOGUE.bundled_file(m), PREPARED / f"{model_id}.ply.gz"):
        if gz.is_file():
            with gzip.open(gz, "rb") as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            return target
    return None


def load(test: unittest.TestCase, model_id: str):
    """The loaded model (a copy), or the test skipped when this machine does not have it."""
    if model_id not in _MESHES:
        path = model_path(model_id)
        if path is None:
            test.skipTest(f"catalogue model {model_id} is not on this machine (build the catalogue to run it)")
        _MESHES[model_id] = gm.load_mesh(path)
    return _MESHES[model_id].copy()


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


def values(**kw):
    return TOOL.values({"rotation": (0.0, 0.0, 0.0), **kw})


def volume(pieces) -> float:
    return float(sum(trimesh.Trimesh(v, f, process=False).volume for _, v, f in pieces))


def area(V, F) -> float:
    return float(np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1).sum() / 2)


def all_closed(test, pieces, msg=""):
    test.assertTrue(pieces, msg)
    for label, v, f in pieces:
        test.assertTrue(repair.closed_and_consistent(f), f"{msg} {label}: not closed")
        test.assertGreater(trimesh.Trimesh(v, f, process=False).volume, 0, f"{msg} {label}: inside out")


def front_half(mesh):
    """A relief scan: the model's faces in front of its middle (-Y), open where the back was."""
    c = mesh.triangles_center
    mid = float(mesh.bounds.mean(axis=0)[1])
    return trimesh.Trimesh(mesh.vertices, mesh.faces[c[:, 1] < mid], process=False)


class HeadCropTests(unittest.TestCase):
    """Keep the top of a standing statue for a portrait: a box across the top fifth, closed cut."""

    def crop_head(self, model_id):
        mesh = load(self, model_id)
        lo, hi = mesh.bounds
        height = hi[2] - lo[2]
        top = height * .2
        size = (100.0, 100.0, 100.0 * top / R.model_size(mesh.bounds))
        p = values(size=size, position=(0.0, 0.0, height / 2 - top / 2))
        pieces, info = crop(Ctx(), mesh, p)
        self.assertEqual(info["path"], "closed", model_id)
        all_closed(self, pieces, model_id)
        v = pieces[0][1]
        self.assertGreaterEqual(v[:, 2].min(), hi[2] - top - 1e-6, model_id)       # nothing below the box
        self.assertAlmostEqual(v[:, 2].max(), hi[2], delta=1e-6, msg=model_id)      # the crown is kept
        self.assertTrue(0.0 < info["kept"] < 0.35, (model_id, info["kept"]))
        self.assertLess(len(pieces[0][2]), len(mesh.faces), model_id)
        return info

    def test_small_venus_de_milo(self):
        self.crop_head("venus-de-milo-light")

    def test_medium_doryphoros(self):
        self.crop_head("doryphoros")

    def test_large_david(self):
        self.crop_head("david")


class DensityTests(unittest.TestCase):
    """The light and full versions of a model are the same form: the same crop keeps the same share of it."""

    SHAPES = ({"shape": "sphere", "size": (55.0, 55.0, 55.0), "position": (0.0, -10.0, 40.0)},
              {"shape": "faceted", "facets": 18, "irregularity": 70.0, "seed": 4, "size": (60.0, 50.0, 70.0),
               "rotation": (15.0, 0.0, 30.0)},
              {"shape": "prism", "prism_sides": 6, "size": (22.0, 22.0, 120.0), "operation": "subtract"})

    def compare(self, light_id, full_id, tolerance):
        light, full = load(self, light_id), load(self, full_id)
        np.testing.assert_allclose(light.bounds, full.bounds, atol=2.0)          # the same form, the same frame
        for p in self.SHAPES:
            kept = [crop(Ctx(), mesh.copy(), values(**p))[1]["kept"] for mesh in (light, full)]
            self.assertTrue(0.05 < kept[1] < 0.95, f"{full_id}: {p} keeps {kept[1]:.3f}, which compares nothing")
            self.assertAlmostEqual(kept[0], kept[1], delta=tolerance, msg=f"{light_id} vs {full_id}: {p}")

    def test_david_head_light_and_full(self):          # 30k and 259k faces
        self.compare("david-head-light", "david-head", 0.005)

    def test_venus_de_milo_light_and_full(self):       # 40k and 1M faces
        self.compare("venus-de-milo-light", "venus-de-milo", 0.005)


class PlinthTests(unittest.TestCase):
    """Add the shape: a block under a bust, sunk a little into it, as one solid to print or draw."""

    def plinth(self, model_id):
        mesh = load(self, model_id)
        lo, hi = mesh.bounds
        unit = R.model_size(mesh.bounds) / 100.0
        thick = 12.0
        centre_z = lo[2] - thick / 2 + 2.0 - mesh.bounds.mean(axis=0)[2]           # 2 units into the model
        p = values(operation="union", size=(np.ptp(mesh.bounds[:, 0]) * 0.9 / unit,
                                            np.ptp(mesh.bounds[:, 1]) * 0.9 / unit, thick / unit),
                   position=(0.0, 0.0, centre_z))
        pieces, info = crop(Ctx(), mesh.copy(), p)
        all_closed(self, pieces, model_id)
        joined = trimesh.Trimesh(pieces[0][1], pieces[0][2], process=False)
        self.assertEqual(len(joined.split(only_watertight=False)), len(mesh.split(only_watertight=False)), model_id)
        self.assertAlmostEqual(joined.bounds[0][2], lo[2] - thick + 2.0, delta=1e-6)
        inter, _ = crop(Ctx(), mesh.copy(), values(**{**p, "operation": "intersect"}))
        a, b = mesh.volume, info["shape_volume"]
        self.assertAlmostEqual(joined.volume + volume(inter), a + b, delta=1e-6 * (a + b), msg=model_id)

    def test_small_venus_of_willendorf(self):
        self.plinth("venus-of-willendorf-light")

    def test_medium_nefertiti(self):
        self.plinth("nefertiti")


class CatalogueShapeTests(unittest.TestCase):
    """From a file: a catalogue model is the shape, on another catalogue model."""

    def test_a_torus_carves_spot(self):
        torus = model_path("torus")
        if torus is None:
            self.skipTest("the catalogue torus is not on this machine")
        cow = load(self, "spot")
        p = values(shape="file", shape_file=str(torus), size=(70.0, 70.0, 70.0), rotation=(90.0, 0.0, 0.0))
        parts = {}
        for op in ("intersect", "subtract"):
            pieces, info = crop(Ctx(), cow.copy(), values(**{**p, "operation": op}))
            all_closed(self, pieces, op)
            parts[op] = volume(pieces)
            self.assertIn("file torus.ply", info["shape"])
        self.assertAlmostEqual(parts["intersect"] + parts["subtract"], cow.volume, delta=1e-6 * cow.volume)
        self.assertGreater(parts["intersect"], 0.01 * cow.volume)

    def test_the_catalogue_sphere_cuts_like_the_built_in_one(self):
        ball = model_path("sphere")
        if ball is None:
            self.skipTest("the catalogue sphere is not on this machine")
        head = load(self, "david-head")
        place = {"size": (60.0, 60.0, 60.0), "position": (0.0, -30.0, 20.0)}
        built, _ = crop(Ctx(), head.copy(), values(shape="sphere", segments=360, **place))
        filed, _ = crop(Ctx(), head.copy(), values(shape="file", shape_file=str(ball), **place))
        self.assertAlmostEqual(volume(filed) / volume(built), 1.0, delta=0.005)

    def test_a_shape_file_with_a_real_opening_is_refused_for_a_closed_cut(self):
        teapot = load(self, "utah-teapot")
        lid = front_half(load(self, "david-head-light"))                  # an open shell, not a solid
        path = _DIR / "open-shell.stl"
        gm.write_stl(path, lid.vertices, lid.faces, "test")
        with self.assertRaises(Exception) as e:
            crop(Ctx(), teapot.copy(), values(shape="file", shape_file=str(path), operation="union"))
        self.assertIn("Repair Mesh", getattr(e.exception, "hint", ""))


class OpenScanTests(unittest.TestCase):
    """A relief scan, open at the back: Keep inside and Cut away clip its surface exactly along the shape."""

    def check_partition(self, model_id, p):
        scan = front_half(load(self, model_id))
        V, F = np.asarray(scan.vertices), np.asarray(scan.faces)
        pieces, info = crop(Ctx(), scan.copy(), values(**p))
        self.assertEqual(info["path"], "open", model_id)
        self.assertTrue(any("not a closed solid" in n for n in info["notes"]), model_id)
        m = info["frame"]
        shape = R.shape(TOOL.values(p))
        inside = clip(V, F, shape, m, "inside")
        outside = clip(V, F, shape, m, "outside")
        total = area(V, F)
        self.assertAlmostEqual((area(*inside[:2]) + area(*outside[:2])) / total, 1.0, delta=1e-9, msg=model_id)
        # the cut's rim (open edges through vertices not in the scan) lies on the shape; the scan's own back edge
        # is left as it was (and a curved shape's refinement adds midpoints away from the rim, which are not checked)
        v, f = inside[0], inside[1]
        known = {tuple(x) for x in V}
        rim = v[np.unique(repair.open_half_edges(f))]
        new = np.array([x for x in rim if tuple(x) not in known])
        self.assertGreater(len(new), 50, model_id)
        local = R.to_local(new, m)
        gap = np.min(np.abs(np.column_stack([R.value(c, local) for c in R.constraints(shape)])), axis=1)
        self.assertLess(gap.max(), 1e-9, model_id)
        self.assertTrue(R.inside(shape, local * (1 - 1e-9)).all(), model_id)

    def test_small_david_head_and_a_sphere(self):
        self.check_partition("david-head-light", {"shape": "sphere", "size": (70.0, 70.0, 70.0),
                                                  "position": (0.0, -40.0, 10.0)})

    def test_medium_lincoln_mask_and_a_faceted_solid(self):
        self.check_partition("lincoln-mask-mills", {"shape": "faceted", "facets": 24, "irregularity": 80.0,
                                                    "seed": 7, "size": (60.0, 80.0, 70.0),
                                                    "rotation": (10.0, 20.0, 0.0)})

    def test_large_pieta_and_a_prism(self):
        self.check_partition("pieta", {"shape": "prism", "prism_sides": 5, "size": (50.0, 80.0, 50.0),
                                       "rotation": (90.0, 0.0, 15.0), "position": (10.0, 0.0, 15.0)})


class BatchTests(unittest.TestCase):
    """One setting for a whole batch, as the tool page runs it: centre-relative, sizes in % of each model."""

    def setUp(self):
        self.out = Path(tempfile.mkdtemp(prefix="atlas_crop_batch_"))

    def run_tool(self, src, p):
        box = {}
        dst = self.out / f"{src.stem}_crop.stl"
        job = Job(TOOL.id, "run", str(src), str(dst), dict(TOOL.values(p)))
        execute(TOOL, job, lambda k, v: box.__setitem__(k, v) if k in ("done", "error") else None, lambda: False)
        self.assertNotIn("error", box, f"{src.name}: {box.get('error')}")
        return box["done"][0]

    def test_a_chipped_stone_crop_across_the_tiers(self):
        p = {"shape": "faceted", "facets": 16, "irregularity": 90.0, "seed": 11, "size": (70.0, 70.0, 70.0),
             "rotation": (20.0, 10.0, 40.0)}
        ran = 0
        for model_id in ("utah-teapot", "ammonite-douvilleiceras", "david"):
            src = model_path(model_id)
            if src is None:
                continue
            res = self.run_tool(src, p)
            ran += 1
            self.assertEqual(res.data["path"], "closed", model_id)
            self.assertEqual([Path(o).name for o in res.outputs], [f"{model_id}_crop.stl"])
            self.assertTrue(gm.read_signature(Path(res.outputs[0])).startswith("atlas-toolkit:mesh-crop"))
            out = gm.load_mesh(res.outputs[0])
            source = gm.load_mesh(src)
            self.assertTrue(repair.closed_and_consistent(np.asarray(out.faces)), model_id)
            m = R.frame(source.bounds, TOOL.values(p))
            local = R.to_local(out.vertices, m)
            self.assertTrue(R.inside(R.shape(TOOL.values(p)), local * (1 - 1e-5)).all(), model_id)   # STL: float32
            self.assertTrue(np.all(out.bounds[0] >= source.bounds[0] - 1e-3), model_id)
            self.assertTrue(np.all(out.bounds[1] <= source.bounds[1] + 1e-3), model_id)
            self.assertIn("faceted, 16 faces", res.report)
            self.assertTrue(re.search(r"kept\s+\d", res.report), model_id)
        if not ran:
            self.skipTest("no catalogue model on this machine")

    def test_both_remainders_of_the_teapot_as_two_files(self):
        src = model_path("utah-teapot")
        if src is None:
            self.skipTest("the catalogue teapot is not on this machine")
        res = self.run_tool(src, {"operation": "xor", "export_mode": "separate", "shape": "icosahedron",
                                  "size": (55.0, 55.0, 55.0), "position": (30.0, 0.0, 0.0)})
        self.assertEqual([Path(o).name for o in res.outputs], ["utah-teapot_crop.stl", "utah-teapot_crop_shape.stl"])
        for o in res.outputs:
            self.assertTrue(repair.closed_and_consistent(np.asarray(gm.load_mesh(o).faces)), o)


class SpeedTests(unittest.TestCase):
    """Crop time across the tiers, the closed cut through the whole tool's geometry (load excluded). Generous
    ceilings for a busy runner; a desktop takes well under a second for the small and medium tiers and a few
    seconds for a million faces."""

    CEILING = {"small": 5.0, "medium": 12.0, "large": 40.0}

    def timed(self, tier, model_id, **p):
        mesh = load(self, model_id)
        t = time.perf_counter()
        pieces, info = crop(Ctx(), mesh, values(**p))
        took = time.perf_counter() - t
        self.assertLess(took, self.CEILING[tier], f"{model_id} ({len(mesh.faces):,} faces): {info['times']}")
        all_closed(self, pieces, model_id)
        return took

    def test_each_tier_is_quick(self):
        p = {"shape": "faceted", "facets": 30, "irregularity": 50.0, "size": (60.0, 60.0, 60.0)}
        for tier, model_id in (("small", "david-head-light"), ("medium", "david-head"), ("large", "pieta")):
            with self.subTest(tier=tier):
                self.timed(tier, model_id, **p)


if __name__ == "__main__":
    unittest.main()
