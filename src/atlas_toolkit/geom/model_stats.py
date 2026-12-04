"""
What the Library's Model viewer (ui/library/viewer.py) says about a 3D model, and the lighter copies it shows. No Qt.

    level = auto_level(triangles, file_bytes)   # draft | balanced | full: quick to show on most machines
    s = stats(V, F, path)                       # counts, size, centre, area, volume (closed only), file size/format
    V2, F2 = fast_preview(V, F)                 # vertex clustering: rough, but in a moment, to show at once
    V3, F3 = level_copy(V, F, "balanced")       # quadric decimation to the level's face count (the shape kept)

The levels are face budgets: Draft 150 000, Balanced 600 000, Full everything. A model up to 600 000 triangles is
shown whole; up to 3 million at Balanced; beyond that at Draft, and the user can still ask for more.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

LEVELS = {"draft": 150_000, "balanced": 600_000, "full": None}
LEVEL_NAMES = {"draft": "Draft", "balanced": "Balanced", "full": "Full"}
FULL_UP_TO = 600_000              # triangles shown whole by default
BALANCED_UP_TO = 3_000_000        # beyond this, Draft by default
FULL_WARN = 3_000_000             # Full above this asks for memory and frame rate: the viewer says so once
HEALTH_AUTO = 2_000_000           # the health check runs by itself up to this many triangles
EDGES_UP_TO = 2_000_000           # edge styles above this many shown faces are drawn from the Draft level

# bytes a triangle takes in each format, roughly: a guess at the count from the file's size before it is read
BYTES_PER_TRIANGLE = {".stl": 50.0, ".ply": 30.0, ".obj": 60.0, ".off": 45.0, ".glb": 25.0, ".gltf": 40.0}
FORMATS = {".stl": "STL", ".ply": "PLY", ".obj": "OBJ (Wavefront)", ".off": "OFF", ".glb": "glTF binary (GLB)",
           ".gltf": "glTF"}


def guess_triangles(file_bytes: int, path=None) -> int:
    """Roughly how many triangles a file of this size holds, from its format."""
    ext = Path(path).suffix.lower() if path else ".ply"
    return int(max(0, file_bytes) / BYTES_PER_TRIANGLE.get(ext, 35.0))


def auto_level(triangles: int | None, file_bytes: int = 0, path=None) -> str:
    """The level a model starts at: Full up to 600 000 triangles, Balanced up to 3 million, else Draft. Without a
    count (a file not read yet) the file's size stands in."""
    n = int(triangles or 0) or guess_triangles(file_bytes, path)
    if n <= FULL_UP_TO:
        return "full"
    if n <= BALANCED_UP_TO:
        return "balanced"
    return "draft"


def level_faces(level: str, total: int) -> int:
    """Faces shown at a level for a model of `total` triangles."""
    cap = LEVELS.get(level)
    return int(total) if cap is None else int(min(total, cap))


def fast_preview(V, F, max_faces: int = LEVELS["draft"]) -> tuple:
    """A rough copy in a moment (vertex clustering), float32 / int32, to show while the real level is worked out."""
    from .mesh import decimate
    return decimate(V, F, max_faces)


def level_copy(V, F, level: str) -> tuple:
    """The model at a level (float32 / int32): itself when it fits, else quadric decimation to the level's faces,
    which keeps the shape (geom/mesh.simplify_faces)."""
    cap = LEVELS.get(level)
    if cap is None or len(F) <= cap:
        return np.asarray(V, np.float32), np.asarray(F, np.int32)
    from .mesh import simplify_faces
    v, f = simplify_faces(np.asarray(V, np.float64), np.asarray(F, np.int64), cap)
    return v.astype(np.float32), f.astype(np.int32)


@dataclass
class ModelStats:
    triangles: int
    vertices: int
    polygons: int | None             # native polygons (OBJ / PLY / OFF quads and n-gons), None for triangles only
    extents: tuple                   # X, Y, Z sizes in model units, in the frame the arrays are in
    centre: tuple
    bounds: tuple                    # ((x0, y0, z0), (x1, y1, z1))
    diagonal: float
    area: float
    watertight: bool
    volume: float | None             # closed meshes only; negative when inside out
    file_bytes: int
    format: str


def surface_area(V, F, chunk: int = 1_000_000) -> float:
    """The total area of the triangles, in pieces so a big scan does not need a copy of every corner at once."""
    V = np.asarray(V, np.float64)
    F = np.asarray(F, np.int64)
    total = 0.0
    for i in range(0, len(F), chunk):
        f = F[i:i + chunk]
        a = V[f[:, 0]]
        total += 0.5 * float(np.linalg.norm(np.cross(V[f[:, 1]] - a, V[f[:, 2]] - a), axis=1).sum())
    return total


def file_format(path) -> str:
    ext = Path(path).suffix.lower() if path else ""
    return FORMATS.get(ext, ext.lstrip(".").upper() or "")


def stats(V, F, path=None, polygons: int | None = None) -> ModelStats:
    """Counts, extents, centre, diagonal, area, watertight and volume (when closed) of a triangle mesh, and the
    size and format of its file."""
    from .mesh import is_closed
    from .repair import signed_volume
    V = np.asarray(V, np.float64)
    F = np.asarray(F, np.int64)
    if len(V):
        lo, hi = V.min(0), V.max(0)
    else:
        lo = hi = np.zeros(3)
    ext = hi - lo
    closed = bool(len(F)) and is_closed(F)
    try:
        size = Path(path).stat().st_size if path else 0
    except OSError:
        size = 0
    return ModelStats(
        triangles=int(len(F)), vertices=int(len(V)), polygons=polygons,
        extents=tuple(float(x) for x in ext), centre=tuple(float(x) for x in (lo + hi) / 2),
        bounds=(tuple(float(x) for x in lo), tuple(float(x) for x in hi)), diagonal=float(np.linalg.norm(ext)),
        area=surface_area(V, F), watertight=closed, volume=signed_volume(V, F) if closed else None,
        file_bytes=int(size), format=file_format(path))


def number(x: float) -> str:
    """A measure in model units, short: 4 significant figures, thin-space thousands."""
    if x is None:
        return "—"
    a = abs(x)
    if a >= 1e10 or (a and a < 1e-3):
        return f"{x:.3e}"
    return f"{x:,.0f}".replace(",", " ") if a >= 1000 else f"{x:.4g}"


def count(n: int | None) -> str:
    return "—" if n is None else f"{int(n):,}".replace(",", " ")
