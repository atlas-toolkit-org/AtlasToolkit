"""
Standing a model upright in Atlas's canonical frame (geom/frame3d.py: Z up, the front toward -Y), for the Library's
Orient window (ui/library/adjust.py) and the model catalogue's build (scripts/catalogue.py). No Qt.

    R, how = start_rotation(path, extent)     # how the tools' Auto would turn it: its own frame, or the guess
    R = turn(R, "z", 90)                      # a further turn about a canonical axis (spin about up, tip, roll)
    R = stand_on_base(V @ R.T, F) @ R         # a slanted scan stood on its plinth
    dst = write_placed(src, R)                # "<name>_upright.<ext>" beside it: turned, centred over the origin,
                                              # its base on the floor (Z = 0), marked as already canonical

The original file is never touched. The copy keeps the model's units and its polygons (OBJ, PLY and OFF quads stay
quads); STL stays STL, OBJ and PLY keep their format, and anything else (GLB, glTF, OFF) is written as PLY. It
carries the frame it is in, so every tool's Auto takes it as it is.

`main_piece(V, F)` says which vertices belong to the model's real pieces, not the loose crumbs a scan leaves, so a
picture can be framed on them.
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from . import frame3d

CANONICAL = {"up": "+z", "front": "-y", "rotate": [0.0, 0.0, 0.0]}
KEEP_EXTS = (".stl", ".obj", ".ply")
SUFFIX = "_upright"
CRUMB = 0.05                    # a piece with fewer faces than this share of the largest piece's is a crumb


def is_rotation(R) -> bool:
    R = np.asarray(R, dtype=np.float64)
    return R.shape == (3, 3) and bool(np.allclose(R @ R.T, np.eye(3), atol=1e-6)) and np.linalg.det(R) > 0


def start_rotation(path, extent=None) -> tuple[np.ndarray, str]:
    """The model -> canonical turn the tools' Auto would use: the frame written in the file (a toolkit output, a
    catalogue model, an upright copy), else the guess from its format and proportions."""
    from .surface import read_frame
    frame = read_frame(path) if path else None
    if frame:
        return frame3d.rotation(frame["up"], frame["front"], frame.get("rotate", (0, 0, 0))), "its own frame"
    if extent is None:
        extent = frame3d.model_extent(path)
    up, front = frame3d.guess_axes(extent, frame3d.fmt_of(path) if path else "stl")
    return frame3d.rotation(up, front), "guessed"


def turn(R, axis: str, degrees: float) -> np.ndarray:
    """R followed by a turn of `degrees` about the canonical axis x, y or z (right hand rule)."""
    a = [0.0, 0.0, 0.0]
    a["xyz".index(axis)] = float(degrees)
    T = frame3d.euler_xyz(a)
    if abs(round(degrees / 90.0) * 90.0 - degrees) < 1e-9:
        T = np.round(T)                       # quarter turns stay exact
    return T @ np.asarray(R, dtype=np.float64)


def axes_of(R) -> tuple[str, str] | None:
    """(up, front) as axis names when R is a plain axis swap (a quarter-turn frame), else None."""
    R = np.asarray(R, dtype=np.float64)
    if not np.allclose(np.abs(R), np.round(np.abs(R)), atol=1e-6):
        return None

    def name(v):
        i = int(np.argmax(np.abs(v)))
        return ("+" if v[i] > 0 else "-") + "xyz"[i]
    return name(R[2]), name(-R[1])


def stand_on_base(V, F) -> np.ndarray:
    """The turn that stands a slanted model on its plinth: the largest flat region whose normal points away from
    the model's mass (a plinth's underside, not its top) is made to face straight down. The identity when there is
    no such region. V is already roughly upright (in the canonical frame)."""
    V = np.asarray(V, dtype=np.float64)
    F = np.asarray(F, dtype=np.int64)
    if not len(F):
        return np.eye(3)
    tri = V[F]
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    a = np.linalg.norm(cross, axis=1) / 2.0
    ok = a > 0
    n = np.zeros_like(cross)
    n[ok] = cross[ok] / (2.0 * a[ok, None])
    centres = tri.mean(1)
    theta = np.degrees(np.arccos(np.clip(n[:, 2], -1, 1)))
    phi = np.where(np.abs(n[:, 2]) > 0.9997, 0.0, np.degrees(np.arctan2(n[:, 1], n[:, 0])))   # one bin at a pole
    key = np.round(theta / 1.5).astype(np.int64) * 1000 + np.round(phi / 3).astype(np.int64)
    _keys, inv = np.unique(key, return_inverse=True)
    inv = inv.reshape(-1)
    area = np.bincount(inv, weights=a)
    mass = V.mean(0)
    size = float(np.ptp(V, axis=0).max()) or 1.0
    found = []                                       # (area, normal) of each region the model lies behind
    for b in np.argsort(area)[::-1][:12]:
        sel = inv == b
        v = (n[sel] * a[sel, None]).sum(0)
        norm = np.linalg.norm(v)
        if norm == 0 or a[sel].sum() == 0:
            continue
        v /= norm
        p = (centres[sel] * a[sel, None]).sum(0) / a[sel].sum()
        if (mass - p) @ v < -0.15 * size:            # the model lies behind it: an underside
            found.append((float(area[b]), v))
    if not found:
        return np.eye(3)
    top = max(f[0] for f in found)
    # the largest; among near equals (a box's top and bottom), the one facing down already, so a model that stands
    # is left standing
    best = min((f for f in found if f[0] >= 0.9 * top), key=lambda f: (round(float(f[1][2]), 3), -f[0]))[1]
    target = np.array([0.0, 0.0, -1.0])
    axis = np.cross(best, target)
    s, c = np.linalg.norm(axis), float(best @ target)
    if s < 1e-9:
        return np.eye(3) if c > 0 else np.diag([1.0, -1.0, -1.0])
    k = axis / s
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + s * K + (1 - c) * (K @ K)


def placed(V, R) -> np.ndarray:
    """V turned by R, centred over the origin in X and Y, its lowest point on Z = 0."""
    P = np.asarray(V, dtype=np.float64) @ np.asarray(R, dtype=np.float64).T
    if not len(P):
        return P
    lo, hi = P.min(0), P.max(0)
    return P - np.array([(lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0, lo[2]])


def main_piece(V, F, crumb: float = CRUMB) -> np.ndarray:
    """A mask of the vertices in the model's real pieces: every connected piece with at least `crumb` of the
    largest piece's faces (a figure of several parts keeps them all; a scan's specks are left out)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    V = np.asarray(V)
    F = np.asarray(F, dtype=np.int64)
    n = len(V)
    if not len(F) or n == 0:
        return np.ones(n, bool)
    rows = np.concatenate([F[:, 0], F[:, 1], F[:, 2]])
    cols = np.concatenate([F[:, 1], F[:, 2], F[:, 0]])
    g = coo_matrix((np.ones(len(rows), np.int8), (rows, cols)), shape=(n, n))
    count, label = connected_components(g, directed=False)
    if count <= 1:
        return np.ones(n, bool)
    faces = np.bincount(label[F[:, 0]], minlength=count)
    keep = faces >= crumb * faces.max()
    used = np.zeros(n, bool)
    used[F.ravel()] = True
    return keep[label] & used


def placed_name(src, folder=None) -> Path:
    """A free name for the upright copy: <stem>_upright<ext> beside the original (then _upright-2, -3…)."""
    src = Path(src)
    ext = src.suffix.lower() if src.suffix.lower() in KEEP_EXTS else ".ply"
    stem = src.stem
    if stem.endswith(SUFFIX):                       # orienting a copy again: no _upright_upright
        stem = stem[: -len(SUFFIX)]
    folder = Path(folder) if folder else src.parent
    dst = folder / f"{stem}{SUFFIX}{ext}"
    k = 2
    while dst.exists() and dst.resolve() != src.resolve():
        dst = folder / f"{stem}{SUFFIX}-{k}{ext}"
        k += 1
    if dst.resolve() == src.resolve():              # never write over the file being read
        while dst.exists():
            dst = folder / f"{stem}{SUFFIX}-{k}{ext}"
            k += 1
    return dst


def write_placed(src, R, dst=None) -> Path:
    """Write the upright copy of `src` (see the module's notes) and return its path. Raises ValueError for a turn
    that is not a rotation and OSError when the folder cannot be written."""
    from ..version import __version__
    from .surface import from_arrays, load_surface, save_surface
    if not is_rotation(R):
        raise ValueError("The turn is not a rotation (it would mirror or stretch the model).")
    src = Path(src)
    dst = Path(dst) if dst else placed_name(src)
    if dst.exists() and dst.resolve() == src.resolve():
        raise ValueError("The upright copy must not replace the original.")
    surface = load_surface(src)
    V = placed(surface.vertices, R)
    out = from_arrays(V, surface.faces)
    out.frame = dict(CANONICAL)
    tool = SimpleNamespace(signature="atlas-toolkit:library-upright", version=__version__)
    tmp = dst.with_name(f".{dst.stem}.{uuid.uuid4().hex[:8]}{dst.suffix}")
    try:
        save_surface(out, tmp, tool)
        os.replace(tmp, dst)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return dst


def describe_turn(R) -> str:
    """'up +Y, front +Z' for an axis swap, else the turn as X, Y, Z angles."""
    ax = axes_of(R)
    if ax:
        return f"up {ax[0].upper()}, front {ax[1].upper()}"
    x, y, z = frame3d.euler_from_matrix(np.asarray(R, dtype=np.float64))
    return "turned " + ", ".join(f"{a:g}°" for a in (round(x, 1), round(y, 1), round(z, 1)))

