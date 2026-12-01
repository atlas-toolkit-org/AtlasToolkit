"""A region of space shaped as a box, sphere, cylinder, pyramid, prism, Platonic solid, faceted solid or a mesh from a
file, placed on a model by a frame; no Qt or file I/O.

The unit shape sits centred on the origin inside the cube [-1/2, 1/2]^3 (sizes 1 along its own axes; a cylinder's
axis, a prism's and a pyramid's apex point along +Z). A 4x4 frame (rotation x sizes, then the centre) places it on the
model. Each built-in shape is an intersection of elementary constraints in its own unit space: half-spaces, a sphere
and an infinite cylinder, each with an exact crossing on any segment (linear or quadratic), so a surface clipped
against them has its new vertices exactly on the shape. Every built-in shape is convex, which is what lets the shape
editor clip the model live on the GPU with the same constraints. A shape from a file is any closed mesh: its inside
is its winding number, its crossings are found by bisection, and the editor shows it without the live clip.

`shape(p)` builds the description from a tool's settings (`shape`, `pyramid_sides`, `prism_sides`, `facets`,
`irregularity`, `seed`, `file_fit`); a file's mesh is loaded by the caller and passed in. Shared by Shape Crop's engine
and the shape editor (ui/widgets/shape_editor.py).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np

SHAPES = ("box", "sphere", "cylinder", "pyramid", "prism", "tetrahedron", "octahedron", "dodecahedron",
          "icosahedron", "faceted", "file")
BUILT_IN = SHAPES[:-1]
POLYHEDRA = ("box", "pyramid", "prism", "tetrahedron", "octahedron", "dodecahedron", "icosahedron", "faceted")
CURVED = ("sphere", "cylinder")
MAX_SIDES = 64              # a prism's or a pyramid's sides, and a faceted solid's faces, at most
MAX_PLANES = MAX_SIDES + 2  # what the editor's shader holds (a prism's sides and its two caps)
PHI = (1.0 + math.sqrt(5.0)) / 2.0


@dataclass(eq=False)
class Shape:
    """A unit shape. `planes` are (n, d) rows with |n| = 1 meaning n.p <= d; `round` adds a sphere or an infinite
    cylinder of radius 1/2; `mesh` is a file's closed mesh in unit space. `points` bound the shape (its convex hull's
    corners, or the unit cube's), `faces` draw it, `edges` outline it."""
    kind: str
    label: str
    planes: np.ndarray = field(default_factory=lambda: np.zeros((0, 4)))
    round: str | None = None
    points: np.ndarray = field(default_factory=lambda: _CUBE.copy())
    faces: np.ndarray | None = None
    edges: np.ndarray | None = None
    mesh: tuple | None = None
    _field: object = None

    @property
    def curved(self) -> bool:
        """Whether the surface bends (a coarse model's long edges are split near it so the cut can follow it)."""
        return self.round is not None or self.mesh is not None

    @property
    def live(self) -> bool:
        """Whether the shape editor can clip the model by it on the GPU (planes and a sphere or cylinder)."""
        return self.mesh is None

    @property
    def winding_field(self):
        if self.mesh is not None and self._field is None:
            self._field = MeshField(*self.mesh)
        return self._field


_CUBE = np.array([[x, y, z] for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)], dtype=float)


def model_size(bounds) -> float:
    """The model's largest dimension (what % sizes are a share of)."""
    return float(np.ptp(np.asarray(bounds, dtype=float), axis=0).max()) or 1.0


def sizes(bounds, p) -> np.ndarray:
    """The shape's sizes along its own axes, in model units."""
    s = np.asarray(p["size"], dtype=float)
    return s * model_size(bounds) / 100.0 if p.get("size_unit", "units") == "percent" else s


def frame(bounds, p) -> np.ndarray:
    """The 4x4 matrix that takes the unit shape to the model: XYZ Euler rotation (degrees) times sizes, then the
    centre (`position` from the model's bounds centre or the world origin, as Plane Cut places its plane)."""
    from scipy.spatial.transform import Rotation
    from .plane import reference_origin
    rot = Rotation.from_euler("xyz", p["rotation"], degrees=True).as_matrix()
    m = np.eye(4)
    m[:3, :3] = rot * sizes(bounds, p)               # rot @ diag(sizes)
    m[:3, 3] = reference_origin(bounds, p.get("reference", "center")) + np.asarray(p["position"], dtype=float)
    return m


def to_local(points, m) -> np.ndarray:
    """World points in the unit shape's own coordinates."""
    return (np.asarray(points, dtype=np.float64) - m[:3, 3]) @ np.linalg.inv(m[:3, :3]).T


def to_world(points, m) -> np.ndarray:
    return np.asarray(points, dtype=np.float64) @ m[:3, :3].T + m[:3, 3]


# ------------------------------------------------------------------------------------------------ building shapes
def shape(p, cutter=None) -> Shape:
    """The unit shape the settings `p` describe (a kind name alone is enough for a built-in one). `cutter` is the
    loaded (vertices, faces) of a shape from a file."""
    if isinstance(p, Shape):
        return p
    if isinstance(p, str):
        p = {"shape": p}
    kind = p.get("shape", "box")
    if kind == "file":
        if cutter is None:
            raise ValueError("a shape from a file needs its mesh")
        return file_shape(*cutter, fit=p.get("file_fit", "contain"))
    if kind == "pyramid":
        return _built(kind, int(p.get("pyramid_sides", 4) or 4))
    if kind == "prism":
        return _built(kind, int(p.get("prism_sides", 6) or 6))
    if kind == "faceted":
        return _built(kind, int(p.get("facets", 20) or 20), round(float(p.get("irregularity", 50.0)), 6),
                      int(p.get("seed", 0) or 0))
    return _built(kind)


@lru_cache(maxsize=64)
def _built(kind: str, n: int = 0, irregularity: float = 0.0, seed: int = 0) -> Shape:
    if kind == "box":
        planes = np.array([[*(np.eye(3)[i] * s), .5] for i in range(3) for s in (1.0, -1.0)])
        return _polyhedron(kind, "box", _CUBE, planes=planes)
    if kind == "sphere":
        return Shape(kind, "sphere", round="sphere")
    if kind == "cylinder":
        return Shape(kind, "cylinder", planes=np.array([[0., 0., 1., .5], [0., 0., -1., .5]]), round="cylinder")
    if kind in ("pyramid", "prism"):
        n = min(max(n, 3), MAX_SIDES)
        ring = _polygon(n)
        if kind == "prism":
            pts = np.vstack([np.column_stack((ring, np.full(n, -.5))), np.column_stack((ring, np.full(n, .5)))])
        else:
            apex = -_polygon_shift(n)
            pts = np.vstack([np.column_stack((ring, np.full(n, -.5))), [[apex[0], apex[1], .5]]])
        return _polyhedron(kind, f"{kind}, {n} sides", pts)
    if kind in ("tetrahedron", "octahedron", "dodecahedron", "icosahedron"):
        return _polyhedron(kind, kind, _platonic(kind))
    if kind == "faceted":
        n = min(max(n, 4), MAX_SIDES)
        pts = _faceted(n, min(max(irregularity, 0.0), 100.0) / 100.0, seed)
        s = _polyhedron(kind, "", pts, fit="stretch")
        s.label = f"faceted, {len(s.planes)} faces, irregularity {irregularity:g}%, seed {seed}"
        return s
    raise ValueError(f"unknown shape {kind!r}")


def _polygon(n: int) -> np.ndarray:
    """A regular n-gon with an edge facing -Y, scaled evenly so that its bounds fit the unit square, centred (a
    square fills it, as the pyramid always has)."""
    t = math.pi / n - math.pi / 2 + 2 * math.pi * np.arange(n) / n
    ring = np.column_stack((np.cos(t), np.sin(t)))
    lo, hi = ring.min(0), ring.max(0)
    return (ring - (lo + hi) / 2) / float((hi - lo).max())


def _polygon_shift(n: int) -> np.ndarray:
    """How far `_polygon` moved the n-gon's centre (so a pyramid's apex stays over it)."""
    t = math.pi / n - math.pi / 2 + 2 * math.pi * np.arange(n) / n
    ring = np.column_stack((np.cos(t), np.sin(t)))
    lo, hi = ring.min(0), ring.max(0)
    return (lo + hi) / 2 / float((hi - lo).max())


def _platonic(kind: str) -> np.ndarray:
    """The solid's corners in its cube-aligned pose, whose bounds are the unit cube."""
    if kind == "tetrahedron":
        return np.array([[1, 1, 1], [1, -1, -1], [-1, 1, -1], [-1, -1, 1]], float) * .5
    if kind == "octahedron":
        return np.vstack([np.eye(3), -np.eye(3)]) * .5
    signs = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)
    if kind == "dodecahedron":
        a, b = 1 / PHI, PHI
        pts = [signs]
        for s1 in (-1, 1):
            for s2 in (-1, 1):
                pts.append([[0, s1 * a, s2 * b], [s1 * a, s2 * b, 0], [s2 * b, 0, s1 * a]])
        return np.vstack(pts) * (.5 / PHI)
    pts = []                                          # icosahedron
    for s1 in (-1, 1):
        for s2 in (-1, 1):
            pts.append([[0, s1, s2 * PHI], [s1, s2 * PHI, 0], [s2 * PHI, 0, s1]])
    return np.vstack(pts) * (.5 / PHI)


def _directions(n: int) -> np.ndarray:
    """n evenly spread unit directions: a Platonic solid's face normals when there is one with n faces (so 6 regular
    facets make a cube), else a Fibonacci sphere."""
    if n == 4:                                        # each Platonic solid's face normals are its dual's corners
        d = -_platonic("tetrahedron")
    elif n == 6:
        d = np.vstack([np.eye(3), -np.eye(3)])
    elif n == 8:
        d = _CUBE.copy()
    elif n == 12:
        d = _platonic("icosahedron")
    elif n == 20:
        d = _platonic("dodecahedron")
    else:
        i = np.arange(n) + .5
        z = 1 - 2 * i / n
        r = np.sqrt(np.maximum(1 - z * z, 0))
        t = math.pi * (3 - math.sqrt(5)) * i
        d = np.column_stack((r * np.cos(t), r * np.sin(t), z))
    return d / np.linalg.norm(d, axis=1, keepdims=True)


def _surrounds_origin(directions) -> bool:
    from scipy.spatial import ConvexHull, QhullError
    try:
        hull = ConvexHull(directions)
    except (QhullError, ValueError):
        return False
    return bool((hull.equations[:, 3] < -1e-3).all())


def _faceted(n: int, irregularity: float, seed: int) -> np.ndarray:
    """The corners of a convex solid cut by n planes: evenly spread directions, each turned by up to `irregularity`
    of half their mean spacing, and each plane moved in by up to `irregularity` of a depth that suits that spacing
    (chips of varied size, few planes left out)."""
    from scipy.spatial import HalfspaceIntersection
    rng = np.random.default_rng(seed)
    base = _directions(n)
    spacing = math.sqrt(4 * math.pi / n)
    # how far in a plane may move: deep enough to vary the faces, shallow enough to leave most neighbours standing
    depth = min(.3, .6 * (1 - math.cos(spacing)))
    for attempt in range(12):
        amount = irregularity * (0.5 ** (attempt // 4))      # if the planes keep missing the origin, jitter less
        dirs = base.copy()
        if amount > 0:
            t = rng.normal(size=(n, 3))
            t -= np.einsum("ij,ij->i", t, dirs)[:, None] * dirs
            t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12)
            a = rng.uniform(0, amount * spacing * .5, n)[:, None]
            dirs = dirs * np.cos(a) + t * np.sin(a)
        d = 1.0 - amount * depth * rng.random(n)
        if not _surrounds_origin(dirs):
            continue
        hs = HalfspaceIntersection(np.column_stack((dirs, -d)), np.zeros(3))
        pts = hs.intersections
        if np.isfinite(pts).all() and np.abs(pts).max() < 1e3:
            return pts
    raise ValueError("no bounded faceted solid")                  # pragma: no cover (attempt 8+ has no jitter)


def _polyhedron(kind, label, points, planes=None, fit="contain") -> Shape:
    """A convex polyhedron from its corners, fitted into the unit cube (evenly, or stretched to fill it): its planes
    (coplanar hull facets merged), outward faces to draw, and its outline (edges between different planes)."""
    from scipy.spatial import ConvexHull
    pts = np.asarray(points, float)
    lo, hi = pts.min(0), pts.max(0)
    ext = np.maximum(hi - lo, 1e-12)
    pts = (pts - (lo + hi) / 2) / (ext if fit == "stretch" else ext.max())
    hull = ConvexHull(pts)
    eq = hull.equations                                     # n.x + c <= 0 inside
    key = np.round(eq, 7)
    _, first, which = np.unique(key, axis=0, return_index=True, return_inverse=True)
    which = which.reshape(-1)
    found = np.column_stack((eq[first, :3], -eq[first, 3]))            # each plane once, its exact equation
    found /= np.linalg.norm(found[:, :3], axis=1, keepdims=True)
    used = np.unique(hull.simplices)
    pts_used = pts[used]
    remap = np.full(len(pts), -1)
    remap[used] = np.arange(len(used))
    faces = remap[hull.simplices]
    centre = pts_used.mean(0)
    tri = pts_used[faces]
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    flip = np.einsum("ij,ij->i", normal, tri.mean(1) - centre) < 0
    faces[flip] = faces[flip][:, ::-1]
    edges = {}
    for f, w in zip(faces, which):
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            edges.setdefault((min(a, b), max(a, b)), set()).add(int(w))
    outline = np.array([(pts_used[a], pts_used[b]) for (a, b), ws in edges.items() if len(ws) > 1])
    return Shape(kind, label, planes=found if planes is None else np.asarray(planes, float), points=pts_used,
                 faces=faces.astype(np.int64), edges=outline)


def file_shape(V, F, fit: str = "contain", name: str = "") -> Shape:
    """A file's mesh as a unit shape: centred on its bounds and scaled evenly into the unit cube (`contain`), or
    stretched to fill it (`stretch`)."""
    V = np.asarray(V, np.float64)
    F = np.asarray(F, np.int64)
    lo, hi = V.min(0), V.max(0)
    ext = np.maximum(hi - lo, 1e-12)
    U = (V - (lo + hi) / 2) / (ext if fit == "stretch" else ext.max())
    ulo, uhi = U.min(0), U.max(0)
    box = np.array([[x, y, z] for x in (ulo[0], uhi[0]) for y in (ulo[1], uhi[1]) for z in (ulo[2], uhi[2])])
    pairs = [(i, j) for i in range(8) for j in range(i + 1, 8) if bin(i ^ j).count("1") == 1]
    label = "file" + (f" {name}" if name else "") + (", stretched" if fit == "stretch" else ", proportions kept")
    return Shape("file", label, points=box, mesh=(U, F), edges=np.array([(box[i], box[j]) for i, j in pairs]))


def native_placement(V, fit: str = "contain"):
    """Where a file's mesh sits in its own coordinates, as (centre, sizes in units) for a frame with no turn that
    puts the unit shape back exactly there."""
    V = np.asarray(V, np.float64)
    lo, hi = V.min(0), V.max(0)
    ext = hi - lo
    return (lo + hi) / 2, (ext if fit == "stretch" else np.full(3, ext.max()))


class MeshField:
    """A closed mesh's inside, by its generalized winding number (igl's fast version)."""

    def __init__(self, V, F):
        self.V = np.ascontiguousarray(V, np.float64)
        self.F = np.ascontiguousarray(F, np.int64)

    def winding(self, points) -> np.ndarray:
        import igl
        points = np.ascontiguousarray(points, np.float64).reshape(-1, 3)
        if not len(points):
            return np.zeros(0)
        return np.asarray(igl.fast_winding_number(self.V, self.F, points)).reshape(-1)


# ------------------------------------------------------------------------------------------------ constraints
# A constraint is (kind, data): "plane" (n, d) means n.p <= d; "sphere" r means |p| <= r; "cylinder" r means
# x^2 + y^2 <= r; "mesh" a MeshField means inside the mesh. Values are negative inside.

def constraints(s) -> list[tuple]:
    s = shape(s)
    out = [("plane", (row[:3].copy(), float(row[3]))) for row in s.planes]
    if s.round == "sphere":
        out.append(("sphere", .5))
    elif s.round == "cylinder":
        out.append(("cylinder", .5))
    if s.mesh is not None:
        out.append(("mesh", s.winding_field))
    return out


def value(c, local) -> np.ndarray:
    kind, data = c
    if kind == "plane":
        n, d = data
        return local @ n - d
    if kind == "sphere":
        return np.einsum("ij,ij->i", local, local) - data * data
    if kind == "mesh":
        return 0.5 - data.winding(local)
    return local[:, 0] ** 2 + local[:, 1] ** 2 - data * data


BISECTIONS = 30


def crossing(c, a, b, va, vb) -> np.ndarray:
    """Where each segment a -> b (unit-space points, values va and vb of opposite sign) meets the constraint's
    surface, as t in [0, 1]: exact for planes (linear) and for the sphere and cylinder (the quadratic's root); for a
    mesh, to 2^-30 of the segment by bisection on the winding number."""
    kind, data = c
    if kind == "plane":
        return np.clip(va / (va - vb), 0.0, 1.0)
    if kind == "mesh":
        lo, hi = np.zeros(len(a)), np.ones(len(a))
        start_in = va <= 0
        for _ in range(BISECTIONS):
            mid = (lo + hi) / 2
            inside_mid = value(c, a + mid[:, None] * (b - a)) <= 0
            same = inside_mid == start_in
            lo = np.where(same, mid, lo)
            hi = np.where(same, hi, mid)
        return (lo + hi) / 2
    d = b - a
    if kind == "cylinder":
        a, d = a[:, :2], d[:, :2]
    qa = np.einsum("ij,ij->i", d, d)
    qb = 2.0 * np.einsum("ij,ij->i", a, d)
    qc = va                                          # |a|^2 - r^2
    disc = np.sqrt(np.maximum(qb * qb - 4.0 * qa * qc, 0.0))
    # the stable pair of roots; exactly one lies in [0, 1] because the values change sign along the segment
    q = -0.5 * (qb + np.copysign(disc, qb))
    with np.errstate(divide="ignore", invalid="ignore"):
        t1 = np.where(qa > 0, q / qa, np.nan)
        t2 = np.where(q != 0, qc / q, np.nan)
    t = np.where((t1 >= 0) & (t1 <= 1), t1, t2)
    bad = ~np.isfinite(t)
    if bad.any():                                    # degenerate: fall back to the linear estimate
        t[bad] = va[bad] / (va[bad] - vb[bad])
    return np.clip(t, 0.0, 1.0)


def inside(s, local) -> np.ndarray:
    """Which unit-space points are in the shape (boundary included)."""
    local = np.asarray(local, np.float64)
    ok = np.ones(len(local), bool)
    for c in constraints(s):
        ok &= value(c, local) <= 0
    return ok


def world_bounds(s, m) -> np.ndarray:
    """The shape's axis-aligned bounds in the model (its hull's corners, or its unit cube's, transformed)."""
    w = to_world(shape(s).points, m)
    return np.array([w.min(0), w.max(0)])


# ------------------------------------------------------------------------------------------------ drawing
def outline(s, segments: int = 64) -> np.ndarray:
    """The unit shape's wireframe as (N, 2, 3) segments, for overlays: edges, or rings and meridians."""
    s = shape(s)
    t = np.linspace(0, 2 * math.pi, segments + 1)
    ring = np.column_stack((np.cos(t), np.sin(t), np.zeros_like(t))) * .5

    def poly(points):
        return np.stack((points[:-1], points[1:]), axis=1)

    if s.round == "sphere":
        return np.concatenate([poly(ring), poly(ring[:, [0, 2, 1]]), poly(ring[:, [2, 0, 1]])])
    if s.round == "cylinder":
        top, bottom = ring + [0, 0, .5], ring - [0, 0, .5]
        sides = np.array([(bottom[i], top[i]) for i in range(0, segments, max(segments // 4, 1))])
        return np.concatenate([poly(top), poly(bottom), sides])
    return s.edges


def unit_mesh(s, segments: int = 48, limit: int = 200_000):
    """The unit shape as (vertices float32, faces int32) for drawing; a file's mesh above `limit` faces is
    simplified (for the drawing only)."""
    s = shape(s)
    import trimesh
    if s.round == "sphere":
        m = trimesh.creation.icosphere(subdivisions=3, radius=.5)
        return np.asarray(m.vertices, np.float32), np.asarray(m.faces, np.int32)
    if s.round == "cylinder":
        m = trimesh.creation.cylinder(radius=.5, height=1.0, sections=segments)
        return np.asarray(m.vertices, np.float32), np.asarray(m.faces, np.int32)
    if s.mesh is not None:
        from .mesh import decimate
        return decimate(*s.mesh, max_faces=limit)
    return np.asarray(s.points, np.float32), np.asarray(s.faces, np.int32)


def shader_planes(s) -> list[float]:
    """The shape's planes for the editor's shader: MAX_PLANES rows of (nx, ny, nz, d), unused rows never read."""
    s = shape(s)
    out = np.zeros((MAX_PLANES, 4))
    out[:len(s.planes)] = s.planes[:MAX_PLANES]
    return [float(v) for v in out.reshape(-1)]


# ------------------------------------------------------------------------------------------------ solids
def auto_segments(s, m, edge: float) -> int:
    """Segments around a sphere or cylinder so that its facets are about twice the model's edge length."""
    s = shape(s)
    if s.round is None:
        return 4
    sz = np.linalg.norm(m[:3, :3], axis=0)
    circumference = math.pi * float(sz.max() if s.round == "sphere" else max(sz[0], sz[1]))
    n = circumference / max(2.0 * edge, 1e-12)
    return int(min(max(round(n / 4) * 4, 48), 720))


class NotSolid(ValueError):
    """A shape from a file that is not a closed solid (the caller says what to do about it)."""


def solid(s, m, segments: int = 96):
    """The shape as a manifold3d solid, placed by frame m."""
    import manifold3d as mf
    s = shape(s)
    if s.kind == "box":
        body = mf.Manifold.cube((1.0, 1.0, 1.0), True)
    elif s.round == "sphere":
        body = mf.Manifold.sphere(.5, int(segments))
    elif s.round == "cylinder":
        body = mf.Manifold.cylinder(1.0, .5, .5, int(segments), True)
    elif s.mesh is not None:
        from . import repair
        body = repair.solid_body(*s.mesh)
        if body is None:
            raise NotSolid("the shape's mesh is not a closed solid")
    else:
        body = mf.Manifold.hull_points(np.ascontiguousarray(s.points))
    body = body.transform(np.ascontiguousarray(m[:3, :4]))
    if s.round == "cylinder":
        # its side is long slivers and its caps thin fans, whose bounds overlap a large share of a fine model, so
        # the boolean slowed to seconds per million faces (8 s at 1.3M); near-square facets take a fraction of one
        sz = np.linalg.norm(m[:3, :3], axis=0)
        body = body.refine_to_length(1.5 * math.pi * max(sz[0], sz[1]) / max(int(segments), 3))
    return body


def unit_volume(s) -> float:
    """The unit shape's exact volume (a polyhedron's from its hull; a file's from its mesh)."""
    s = shape(s)
    if s.round == "sphere":
        return math.pi / 6.0
    if s.round == "cylinder":
        return math.pi / 4.0
    if s.mesh is not None:
        V, F = s.mesh
        t = V[F]
        return float(abs(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum()) / 6.0)
    from scipy.spatial import ConvexHull
    return float(ConvexHull(s.points).volume)


def volume(s, m) -> float:
    """The exact volume of the placed shape."""
    return unit_volume(s) * abs(float(np.linalg.det(m[:3, :3])))
