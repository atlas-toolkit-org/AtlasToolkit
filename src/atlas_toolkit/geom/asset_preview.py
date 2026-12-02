"""
A picture and a few numbers for a file in the Library's My assets (core/library.py). No Qt, so it runs in a worker
thread, the CLI and the tests alike.

    stats, picture = preview(path, kind, size=256)     # stats: a JSON-ready dict; picture: PIL RGBA or None
    preview(path, "mesh", view={"azimuth": 20, "elevation": 30, "main": True})   # a view the user chose

    mesh  faces, vertices, W × H × D (model units), watertight; a clay render (geom/thumbnail.py) of a lighter copy,
          turned upright as the tools' Auto turns it (its own frame, else geom/frame3d.guess_axes); `view` turns
          the camera and can frame the main pieces only (geom/orient.main_piece), for models the default shows
          poorly (ui/library/adjust.py)
    image width, height, mode, bits per channel; the picture itself, scaled
    dem   width, height, CRS, pixel size, elevation range, no-data share; a hillshade read from an overview
    svg   sheet size (mm), pens, strokes, ink; the lines drawn on a white sheet

`summary(kind, stats)` says the stats in one line for a card or a tooltip.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

THUMB_FACES = 150_000            # the clay render works on a copy at most this heavy
DEM_SIDE = 512                   # the hillshade reads an overview with this long side
VIEW = {"azimuth": -28.0, "elevation": 14.0, "main": False}     # a mesh picture's camera (geom/thumbnail.py's)


def mesh_view(view) -> dict:
    """A saved view made whole and safe: the defaults for what it lacks or cannot read."""
    out = dict(VIEW)
    if isinstance(view, dict):
        for k in ("azimuth", "elevation"):
            try:
                v = float(view.get(k, out[k]))
                if math.isfinite(v):
                    out[k] = v
            except (TypeError, ValueError):
                pass
        out["main"] = bool(view.get("main", False))
    out["azimuth"] = (out["azimuth"] + 180.0) % 360.0 - 180.0
    out["elevation"] = max(-89.0, min(89.0, out["elevation"]))
    return out


def preview(path, kind: str, size: int = 256, picture: bool = True, view: dict | None = None) -> tuple[dict, object]:
    if kind == "mesh":
        return _mesh(Path(path), size, picture, view)
    fn = {"image": _image, "dem": _dem, "svg": _svg}[kind]
    return fn(Path(path), size, picture)


def summary(kind: str, s: dict) -> str:
    """One line for a card's tooltip or the details panel."""
    if not s:
        return ""
    if kind == "mesh":
        e = s.get("extents") or (0, 0, 0)
        text = f"{s.get('faces', 0):,} triangles · {e[0]:.4g} × {e[1]:.4g} × {e[2]:.4g} units"
        if "watertight" in s:
            text += " · " + ("watertight" if s["watertight"] else "open")
        return text.replace(",", " ")
    if kind == "image":
        return f"{s.get('width', 0)} × {s.get('height', 0)} px · {s.get('mode', '')}" + \
            (f" · {s['bits']}-bit" if s.get("bits") else "")
    if kind == "dem":
        lo, hi = s.get("min"), s.get("max")
        rng = f" · {lo:.5g} to {hi:.5g}" if lo is not None and hi is not None else ""
        px = f" · {s['pixel']:.4g} m pixels" if s.get("pixel") and s.get("metric") else ""
        return f"{s.get('width', 0)} × {s.get('height', 0)} px · {s.get('crs') or 'no CRS'}{px}{rng}"
    if kind == "svg":
        return (f"{s.get('width', 0):.0f} × {s.get('height', 0):.0f} mm · {s.get('pens', 0)} pen"
                f"{'s' if s.get('pens', 0) != 1 else ''} · {s.get('strokes', 0):,} strokes").replace(",", " ")
    return ""


def short(kind: str, s: dict) -> str:
    """The one number a card shows."""
    if not s:
        return ""
    if kind == "mesh":
        n = int(s.get("faces", 0))
        return (f"{n / 1e6:.1f}M" if n >= 1e6 else f"{round(n / 1e3)}k" if n >= 1e3 else str(n)) + " △"
    if kind in ("image", "dem"):
        return f"{s.get('width', 0)} × {s.get('height', 0)}"
    if kind == "svg":
        return f"{s.get('width', 0):.0f} × {s.get('height', 0):.0f} mm"
    return ""


# ----------------------------------------------------------------------------- the kinds
def light_copy(path, mesh=None, max_faces: int = THUMB_FACES):
    """(V, F) of a lighter copy of a mesh file, as it is stored."""
    from .mesh import load_mesh, simplify_faces
    mesh = load_mesh(path) if mesh is None else mesh
    return simplify_faces(np.asarray(mesh.vertices, np.float64), np.asarray(mesh.faces, np.int64), max_faces)


def upright_copy(path, mesh=None, max_faces: int = THUMB_FACES):
    """light_copy turned upright as the tools' Auto turns it (geom/orient.start_rotation)."""
    from .orient import start_rotation
    V, F = light_copy(path, mesh, max_faces)
    R, _how = start_rotation(path, np.ptp(V, axis=0) if len(V) else None)
    return V @ R.T, F


def render_mesh(V, F, size: int = 256, view: dict | None = None):
    """The card's clay picture of an upright (V, F) from a view (mesh_view)."""
    from .thumbnail import render
    v = mesh_view(view)
    V, F = np.asarray(V, np.float64), np.asarray(F, np.int64)
    fit = None
    if v["main"]:
        from .orient import main_piece
        keep = main_piece(V, F)
        if keep.any() and not keep.all():
            fit = V[keep]
    try:                                    # hard edges stay hard (a box, a CAD part): split the vertices there
        import trimesh
        from trimesh.graph import smooth_shade
        s = smooth_shade(trimesh.Trimesh(V, F, process=False), angle=math.radians(30))
        V, F = np.asarray(s.vertices, np.float64), np.asarray(s.faces, np.int64)
    except Exception:
        pass
    return render(V, F, size=size, azimuth=v["azimuth"], elevation=v["elevation"], ao_rays=8, shadow_rays=2,
                  fit=fit)


def _mesh(path: Path, size: int, picture: bool, view: dict | None = None):
    from .mesh import describe, load_mesh
    mesh = load_mesh(path)
    _text, v = describe(mesh)
    stats = {"faces": v["faces"], "vertices": v["vertices"], "extents": [round(x, 6) for x in v["extents"]],
             "watertight": bool(v["watertight"])}
    if v.get("native_faces"):
        stats["polygons"] = int(v["native_faces"])
    if not picture or not len(mesh.faces):
        return stats, None
    V, F = upright_copy(path, mesh)
    return stats, render_mesh(V, F, size, view)


def _bits(mode: str) -> int:
    return {"1": 1, "L": 8, "P": 8, "RGB": 8, "RGBA": 8, "LA": 8, "CMYK": 8, "I;16": 16, "I;16B": 16,
            "I;16L": 16, "I": 32, "F": 32}.get(mode, 0)


def _image(path: Path, size: int, picture: bool):
    from PIL import Image, ImageOps
    with Image.open(path) as im:
        w, h, mode = im.width, im.height, im.mode
        stats = {"width": w, "height": h, "mode": mode, "bits": _bits(mode)}
        if not picture:
            return stats, None
        im.draft("RGB", (size * 2, size * 2))                 # JPEGs decode small at once
        im = ImageOps.exif_transpose(im)
        if im.mode in ("I;16", "I;16B", "I;16L", "I", "F"):    # height maps: stretch to grey
            a = np.asarray(im, dtype=np.float64)
            ok = np.isfinite(a)
            lo, hi = (float(a[ok].min()), float(a[ok].max())) if ok.any() else (0.0, 1.0)
            g = np.where(ok, (a - lo) / max(hi - lo, 1e-12), 0.0)
            im = Image.fromarray((np.clip(g, 0, 1) * 255).astype(np.uint8), "L")
        im = im.convert("RGBA")
        im.thumbnail((size, size), Image.LANCZOS)
    return stats, im


def is_dem(path) -> bool:
    """A raster with a coordinate reference system: geographic elevations, not a picture."""
    try:
        import rasterio
        from rasterio.errors import NotGeoreferencedWarning
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", NotGeoreferencedWarning)
            with rasterio.open(path) as ds:
                return ds.crs is not None
    except Exception:
        return False


def _dem(path: Path, size: int, picture: bool):
    import warnings

    import rasterio
    from rasterio.errors import NotGeoreferencedWarning
    from PIL import Image
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        with rasterio.open(path) as ds:
            s = DEM_SIDE / max(ds.width, ds.height)
            shape = (max(1, round(ds.height * min(1.0, s))), max(1, round(ds.width * min(1.0, s))))
            band = ds.read(1, out_shape=shape, masked=True).astype(np.float64)
            crs = ds.crs
            metric = bool(crs) and bool(crs.is_projected)
            stats = {"width": ds.width, "height": ds.height, "bands": ds.count, "dtype": str(ds.dtypes[0]),
                     "crs": _crs_label(crs), "metric": metric, "pixel": float(abs(ds.res[0])) if crs else 0.0}
    valid = ~np.ma.getmaskarray(band) & np.isfinite(band.filled(np.nan))
    if valid.any():
        z = band.filled(np.nan)
        stats.update(min=float(np.nanmin(z[valid])), max=float(np.nanmax(z[valid])))
    stats["nodata"] = round(float(1.0 - valid.mean()), 4)
    if not picture:
        return stats, None
    z = np.where(valid, band.filled(0.0), np.nan)
    lo, hi = stats.get("min", 0.0), stats.get("max", 1.0)
    zn = np.nan_to_num((z - lo) / max(hi - lo, 1e-12), nan=0.0)
    gy, gx = np.gradient(zn * max(zn.shape) * 0.35)
    slope = np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    az, alt = math.radians(315.0), math.radians(45.0)
    shade = np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect)
    grey = np.clip(0.25 + 0.6 * np.clip(shade, 0, 1) + 0.15 * zn, 0, 1)
    rgba = np.zeros(zn.shape + (4,), np.uint8)
    rgba[..., :3] = (grey[..., None] * np.array([232, 226, 214])).astype(np.uint8)
    rgba[..., 3] = np.where(valid, 255, 0)
    im = Image.fromarray(rgba, "RGBA")
    im.thumbnail((size, size), Image.LANCZOS)
    return stats, im


def _crs_label(crs) -> str:
    if crs is None:
        return ""
    try:
        epsg = crs.to_epsg()
    except Exception:
        epsg = None
    if epsg:
        return f"EPSG:{epsg}"
    try:
        name = crs.to_dict().get("proj") or crs.to_string()
    except Exception:
        name = str(crs)
    return str(name)[:40]


def _svg(path: Path, size: int, picture: bool):
    from .svg import BASIC_SHAPES, SHAPES, read_drawing
    d = read_drawing(path, flatten_mm=0.5, shapes=SHAPES | BASIC_SHAPES)     # circles and rects show too
    st = d.stats()
    stats = {"width": float(d.width), "height": float(d.height), "pens": int(st.pens), "strokes": int(st.strokes),
             "ink": float(st.ink)}
    if not picture:
        return stats, None
    from PIL import Image, ImageDraw
    vx, vy, vw, vh = (tuple(d.view) + (0, 0, 0, 0))[:4] if d.view else (0, 0, 0, 0)
    if not (vw and vh):
        vx, vy, vw, vh = 0.0, 0.0, float(d.width), float(d.height)
    w, h = max(float(vw), 1e-6), max(float(vh), 1e-6)
    k = (size - 2) / max(w, h)
    sw, sh = max(1, round(w * k)), max(1, round(h * k))
    ss = 2                                              # drawn at twice the size, then scaled: smooth hairlines
    im = Image.new("RGBA", (sw * ss, sh * ss), (255, 255, 255, 255))
    dr = ImageDraw.Draw(im)
    for pen in d.pens:
        colour = pen.color if isinstance(pen.color, str) and pen.color.startswith("#") else "#0B1220"
        for line in pen.polylines():
            pts = [((float(x) - vx) * k * ss, (float(y) - vy) * k * ss) for x, y in np.asarray(line)[:, :2]]
            if len(pts) > 1:
                dr.line(pts, fill=colour, width=ss)
    im = im.resize((sw, sh), Image.LANCZOS)
    return stats, im
