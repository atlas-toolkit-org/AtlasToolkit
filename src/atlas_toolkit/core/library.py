"""
The Library's **My assets**: the user's own 3D models, images, DEMs and SVG drawings, kept where they are (referenced,
never copied, never deleted), with a picture, a few numbers, a name, tags, notes and a star. The other section of the
Library, the Atlas catalogue, is core/catalogue.py. No Qt: ui/library/ shows it, the tests use it directly.

    lib = Library.load()                       # data_dir()/library.json
    res = lib.add(["D:/models", "head.stl"])   # folders are searched; res.added, res.already, res.unsupported
    lib.status(asset)                          # ok | changed | missing | offline
    lib.relink(asset, new_path)                # {old: new}, with the other assets that moved the same way
    lib.remove(ids)                            # from the library only: the files stay where they are
    lib.find("type:dem alps")                  # search words over name, file, folder, tags, notes, type
    f = lib.add_folder("Terrain")              # Library folders: a tree for organising (the files never move)
    lib.move_assets(ids, f.id)                 # an asset sits in one folder, or at the top level ("")
    lib.assets_in(f.id)                        # what the folder and its subfolders hold
    lib.set_view(a, {"azimuth": 20, "elevation": 30, "main": True})   # how a 3D model's picture is taken
    lib.upright(a, R)                          # an upright copy beside the file; the asset uses it from now on
    lib.use_original(a)                        # back to the file it was made from (the copy stays on disk)

The file is JSON, `format_version` 1. It only grows by optional keys: readers keep the keys they do not know (each
asset's and folder's `extra`) and write them back. `folders` ({id, name, parent}) and each asset's `folder_id` came
after the first files: a file without them has every asset at the top level. A 3D model's `view` (its picture's
camera) and `original` (the file its upright copy was made from, kept as it was) are written only when set. Pictures are cached in cache_dir()/library/thumbs/<thumb>.png, so clearing
the cache only costs remaking them; the stats live in the file, so a missing asset still shows what it was.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from . import paths
from . import sorting as S
from .project import same_key, sibling_shift
from .settings import _write

FORMAT = "atlas-toolkit.library"
FORMAT_VERSION = 1
FILE = "library.json"
THUMB_SIZE = 256
RECENT_MAX = 12
FOLDER_LIMIT = 20_000            # files looked at when a folder is added

KINDS = {   # kind: (label, plural, extensions)
    "mesh": ("3D model", "3D models", (".stl", ".obj", ".ply", ".glb", ".gltf", ".off")),
    "image": ("Image", "Images", (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp")),
    "dem": ("DEM", "DEMs", (".tif", ".tiff", ".png")),
    "svg": ("SVG drawing", "SVG drawings", (".svg",)),
}
ORDER = ("mesh", "image", "dem", "svg")
WORDS = {"mesh": ("3d", "model", "mesh"), "image": ("image", "picture", "photo"),
         "dem": ("dem", "terrain", "elevation", "raster"), "svg": ("svg", "drawing", "vector")}
RASTER_DEM = (".tif", ".tiff")   # rasters checked for a CRS when added (a PNG has none)


def supported(path) -> bool:
    ext = Path(path).suffix.lower()
    return any(ext in v[2] for v in KINDS.values())


def classify(path) -> str:
    """The kind a file is, from its extension; a TIFF with a coordinate reference system is a DEM."""
    ext = Path(path).suffix.lower()
    if ext in KINDS["mesh"][2]:
        return "mesh"
    if ext == ".svg":
        return "svg"
    if ext in KINDS["image"][2]:
        if ext in RASTER_DEM:
            from ..geom.asset_preview import is_dem
            if is_dem(path):
                return "dem"
        return "image"
    return ""


def kind_label(kind: str, plural: bool = False) -> str:
    return KINDS.get(kind, ("File", "Files"))[1 if plural else 0]


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def volume_root(path: str) -> Path | None:
    """The drive or mounted volume a path lives on, when that can be told apart from the system disk: D:\\, \\\\server\\
    share, /Volumes/Disk, /media/user/Disk, /run/media/user/Disk, /mnt/disk. None for a plain local path."""
    p = Path(path)
    if sys.platform == "win32":
        return Path(p.anchor) if p.anchor else None
    parts = p.parts
    if len(parts) >= 3 and parts[1] in ("Volumes", "mnt"):
        return Path(*parts[:3])
    if len(parts) >= 4 and parts[1] == "media":
        return Path(*parts[:4])
    if len(parts) >= 5 and parts[1] == "run" and parts[2] == "media":
        return Path(*parts[:5])
    return None


# ============================================================================ an asset
@dataclass
class Asset:
    id: str
    path: str
    kind: str
    kind_auto: bool = True            # False once the user chose the type
    name: str = ""                    # shown name ("" : the file's stem)
    tags: list = field(default_factory=list)
    notes: str = ""
    favourite: bool = False
    added: str = ""
    used: str = ""                    # last used (picked or opened in a tool)
    size: int | None = None           # when last inspected
    mtime: float | None = None
    stats: dict = field(default_factory=dict)
    thumb: str = ""                   # the cached picture's name ("" : not made yet)
    source: str = ""                  # "output:<tool-id>" for a tool's output added from its page
    folder_id: str = ""               # the Library folder it sits in ("" : the top level of My assets)
    view: dict = field(default_factory=dict)   # a 3D model's picture: {azimuth, elevation, main} ({} : the default)
    original: str = ""                # an upright copy's original file, untouched ("" : the asset is no copy)
    extra: dict = field(default_factory=dict)

    KNOWN = ("id", "path", "kind", "kind_auto", "name", "tags", "notes", "favourite", "added", "used", "size", "mtime",
             "stats", "thumb", "source", "folder_id", "view", "original")

    @property
    def title(self) -> str:
        return self.name or Path(self.path).stem

    @property
    def file_name(self) -> str:
        return Path(self.path).name

    @property
    def folder(self) -> str:
        """The file's folder on disk (its Library folder is `folder_id`)."""
        return str(Path(self.path).parent)

    @property
    def made_with(self) -> str:
        return self.source.split(":", 1)[1] if self.source.startswith("output:") else ""

    def to_dict(self) -> dict:
        d = {k: getattr(self, k) for k in self.KNOWN}
        d["tags"] = list(self.tags)
        d["view"] = dict(self.view)
        for k in ("view", "original"):          # only written when set: older files stay as they were
            if not d[k]:
                del d[k]
        return {**self.extra, **d}

    @classmethod
    def from_dict(cls, d: dict) -> "Asset | None":
        if not isinstance(d, dict) or not d.get("path") or d.get("kind") not in KINDS:
            return None
        known = {k: d[k] for k in cls.KNOWN if k in d}
        extra = {k: v for k, v in d.items() if k not in cls.KNOWN}
        known["tags"] = [str(t) for t in known.get("tags") or [] if str(t).strip()]
        known["stats"] = dict(known.get("stats") or {})
        known["view"] = dict(known["view"]) if isinstance(known.get("view"), dict) else {}
        known["original"] = str(known.get("original") or "")
        known.setdefault("id", uuid.uuid4().hex)
        return cls(**known, extra=extra)

    def text(self) -> str:
        """What the search looks through."""
        return " ".join([self.title, self.file_name, self.folder, Path(self.path).suffix.lstrip("."),
                         " ".join(self.tags), self.notes, kind_label(self.kind), " ".join(WORDS.get(self.kind, ())),
                         self.made_with]).lower()

    def matches(self, query: str, also: str = "") -> bool:
        """All words must match. `type:` (mesh, model, 3d, image, dem, svg …), `tag:` and `ext:` narrow further.
        Number words narrow by the asset's numbers: tris>100k, size<20mb, px>12, added>7d (core/sorting.py).
        `also`: more text a plain word may match (its Library folder's path)."""
        query, conds = S.split_query(query, FIELDS)
        if conds and not S.conditions_ok(self, conds, FIELDS):
            return False
        for word in query.split():
            key, _, value = word.partition(":")
            if value and key in ("type", "kind", "is"):
                if not any(value == k or value in WORDS[k] or kind_label(k).lower().startswith(value)
                           for k in (self.kind,)):
                    return False
            elif value and key == "tag":
                if not any(value in t.lower() for t in self.tags):
                    return False
            elif value and key == "ext":
                if Path(self.path).suffix.lower().lstrip(".") != value.lstrip("."):
                    return False
            elif word not in self.text() and word not in also.lower():
                return False
        return True


# ----------------------------------------------------------------------------- sorting and number words
# The Library browser's sort menu for My assets (core/sorting.py). Its ctx (sorting.ctx) brings `folder_path`
# (a Library folder's id → "Terrain / Alps").
def _faces(a: Asset):
    return int(a.stats["faces"]) if a.kind == "mesh" and a.stats.get("faces") is not None else None


def _pixels(a: Asset):
    if a.kind not in ("image", "dem") or not a.stats.get("width") or not a.stats.get("height"):
        return None
    return int(a.stats["width"]) * int(a.stats["height"])


SORTS = (
    S.SortKey("name", "Name", "By name, A to Z (numbers in order: 2 before 10)",
              lambda a, c: S.natural_key(a.title), up="A to Z", down="Z to A"),
    S.SortKey("added", "Date added", "By when the asset came into the Library", lambda a, c: S.when(a.added),
              descending=True, show=lambda a, c: S.day_text(a.added), up="Oldest first", down="Newest first"),
    S.SortKey("used", "Last used", "By when you last used it in a tool; those never used come last",
              lambda a, c: S.when(a.used), descending=True,
              show=lambda a, c: S.day_text(a.used) or "never used", up="Oldest first", down="Newest first"),
    S.SortKey("modified", "File modified", "By when the file itself last changed on disk",
              lambda a, c: a.mtime, descending=True, show=lambda a, c: S.day_text(a.mtime),
              up="Oldest first", down="Newest first"),
    S.SortKey("size", "File size", "By the size of the file on disk", lambda a, c: a.size, descending=True,
              show=lambda a, c: S.size_text(a.size) if a.size is not None else ""),
    S.SortKey("triangles", "Triangles", "3D models by how many triangles they have; other types come last",
              lambda a, c: _faces(a), up="Fewest first", down="Most first"),
    S.SortKey("resolution", "Resolution", "Images and DEMs by their pixel count; other types come last",
              lambda a, c: _pixels(a), descending=True,
              show=lambda a, c: f"{_pixels(a) / 1e6:.1f} MP" if _pixels(a) else ""),
    S.SortKey("type", "Type", "3D models, then images, DEMs and drawings; each by name",
              lambda a, c: ORDER.index(a.kind) if a.kind in ORDER else None, up="3D models first",
              down="Drawings first"),
    S.SortKey("folder", "Library folder", "By the Library folder each sits in (the top level first), then by name",
              lambda a, c: S.natural_key(c.folder_path(a.folder_id)) if a.folder_id else (),
              up="A to Z", down="Z to A"),
)
FIELDS = {
    "tris": S.Field("count", _faces),
    "size": S.Field("bytes", lambda a: a.size),
    "px": S.Field("mp", lambda a: _pixels(a) / 1e6 if _pixels(a) else None),
    "added": S.Field("date", lambda a: S.when(a.added)),
    "used": S.Field("date", lambda a: S.when(a.used)),
    "modified": S.Field("date", lambda a: S.when(a.mtime)),
}
FIELDS["triangles"] = FIELDS["faces"] = FIELDS["tris"]
SORTS_BY = {k.id: k for k in SORTS}


@dataclass
class Folder:
    """A Library folder in My assets: a name in a tree (parent "" : the top level). Nothing on disk."""
    id: str
    name: str
    parent: str = ""
    extra: dict = field(default_factory=dict)

    KNOWN = ("id", "name", "parent")

    def to_dict(self) -> dict:
        return {**self.extra, "id": self.id, "name": self.name, "parent": self.parent}

    @classmethod
    def from_dict(cls, d) -> "Folder | None":
        if not isinstance(d, dict) or not d.get("id") or not str(d.get("name") or "").strip():
            return None
        return cls(str(d["id"]), str(d["name"]).strip(), str(d.get("parent") or ""),
                   {k: v for k, v in d.items() if k not in cls.KNOWN})


@dataclass
class AddResult:
    added: list = field(default_factory=list)          # [Asset]
    already: list = field(default_factory=list)        # [Asset] already in the library
    unsupported: list = field(default_factory=list)    # [path]

    def text(self) -> str:
        bits = []
        if self.added:
            bits.append(f"Added {len(self.added)} to My assets")
        if self.already:
            bits.append(f"{len(self.already)} already there")
        if self.unsupported:
            bits.append(f"{len(self.unsupported)} not a 3D model, image, DEM or SVG")
        return (" · ".join(bits) or "Nothing to add") + "."


# ============================================================================ the library
class Library:
    def __init__(self, file: Path | None = None, thumbs: Path | None = None):
        self.file = Path(file) if file else paths.data_dir() / FILE
        self.thumbs = Path(thumbs) if thumbs else paths.cache_dir() / "library" / "thumbs"
        self.assets: list[Asset] = []
        self.folders: list[Folder] = []
        self.extra: dict = {}
        self.note = ""                     # a reading problem, said in words

    # ------------------------------------------------------------------ file
    @classmethod
    def load(cls, file: Path | None = None, thumbs: Path | None = None) -> "Library":
        lib = cls(file, thumbs)
        try:
            data = json.loads(lib.file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return lib
        except (OSError, ValueError) as e:
            lib.note = f"My assets could not be read ({type(e).__name__}); it starts empty and the old file is kept."
            try:
                lib.file.replace(lib.file.with_suffix(".unreadable.json"))
            except OSError:
                pass
            return lib
        if not isinstance(data, dict):
            return lib
        lib.extra = {k: v for k, v in data.items() if k not in ("format", "format_version", "assets", "folders")}
        for d in data.get("folders") or []:
            f = Folder.from_dict(d)
            if f is not None and lib.get_folder(f.id) is None:
                lib.folders.append(f)
        for d in data.get("assets") or []:
            a = Asset.from_dict(d)
            if a is not None:
                lib.assets.append(a)
        lib._mend()
        return lib

    def _mend(self) -> None:
        """A folder whose parent is gone (or that would hold itself) goes to the top level; so does an asset whose
        folder is gone. A hand-edited or half-written file never breaks the tree."""
        ids = {f.id for f in self.folders}
        for f in self.folders:
            if f.parent and (f.parent not in ids or f.id in self._ancestors(f.parent)):
                f.parent = ""
        for a in self.assets:
            if a.folder_id and a.folder_id not in ids:
                a.folder_id = ""

    def save(self) -> None:
        _write(self.file, {**self.extra, "format": FORMAT, "format_version": FORMAT_VERSION,
                           "folders": [f.to_dict() for f in self.folders],
                           "assets": [a.to_dict() for a in self.assets]})

    # ------------------------------------------------------------------ reading
    def get(self, aid: str) -> Asset | None:
        return next((a for a in self.assets if a.id == aid), None)

    def by_path(self, path) -> Asset | None:
        key = same_key(os.path.abspath(str(path)))
        return next((a for a in self.assets if same_key(a.path) == key), None)

    def find(self, query: str = "", kinds: Iterable[str] | None = None, favourites: bool = False,
             folder: str | None = None) -> list[Asset]:
        """Assets that match: words (also their Library folder's path), types, the star, inside a folder."""
        kinds = set(kinds) if kinds else None
        inside = self.descendants(folder) if folder else None
        return [a for a in self.assets if (kinds is None or a.kind in kinds) and (not favourites or a.favourite)
                and (inside is None or a.folder_id in inside) and a.matches(query, self.folder_path(a.folder_id))]

    # ------------------------------------------------------------------ folders
    def get_folder(self, fid: str) -> Folder | None:
        return next((f for f in self.folders if f.id == fid), None) if fid else None

    def children(self, fid: str = "") -> list[Folder]:
        return sorted((f for f in self.folders if f.parent == fid), key=lambda f: f.name.lower())

    def _ancestors(self, fid: str) -> list[str]:
        out, seen = [], set()
        f = self.get_folder(fid)
        while f is not None and f.id not in seen:
            seen.add(f.id)
            out.append(f.id)
            f = self.get_folder(f.parent)
        return out

    def descendants(self, fid: str) -> set[str]:
        """The folder and every folder inside it."""
        out, todo = {fid}, [fid]
        while todo:
            cur = todo.pop()
            for f in self.folders:
                if f.parent == cur and f.id not in out:
                    out.add(f.id)
                    todo.append(f.id)
        return out

    def folder_path(self, fid: str) -> str:
        """The names from the top: "Terrain / Alps" ("" for the top level)."""
        return " / ".join(self.get_folder(i).name for i in reversed(self._ancestors(fid)))

    def assets_in(self, fid: str, recursive: bool = True) -> list[Asset]:
        inside = self.descendants(fid) if recursive else {fid}
        return [a for a in self.assets if a.folder_id in inside]

    def _free_name(self, name: str, parent: str, but: str = "") -> str:
        taken = {f.name.lower() for f in self.folders if f.parent == parent and f.id != but}
        name = " ".join(str(name).split()) or "New folder"
        if name.lower() not in taken:
            return name
        n = 2
        while f"{name} {n}".lower() in taken:
            n += 1
        return f"{name} {n}"

    def find_folder(self, name: str, parent: str = "") -> Folder | None:
        return next((f for f in self.folders if f.parent == parent and f.name.lower() == name.strip().lower()), None)

    def add_folder(self, name: str = "New folder", parent: str = "") -> Folder:
        parent = parent if self.get_folder(parent) else ""
        f = Folder(uuid.uuid4().hex, self._free_name(name, parent), parent)
        self.folders.append(f)
        return f

    def folder_chain(self, parent: str, names: Iterable[str]) -> str:
        """The folder at parent / names…, made where missing (an existing one of the same name is reused)."""
        cur = parent if self.get_folder(parent) else ""
        for n in names:
            f = self.find_folder(n, cur) or self.add_folder(n, cur)
            cur = f.id
        return cur

    def rename_folder(self, fid: str, name: str) -> bool:
        f = self.get_folder(fid)
        if f is None or not str(name).strip():
            return False
        f.name = self._free_name(name, f.parent, but=f.id)
        return True

    def move_folder(self, fid: str, parent: str) -> bool:
        """Into another folder ("" : the top level); never into itself or a folder inside it."""
        f = self.get_folder(fid)
        parent = parent if self.get_folder(parent) else ""
        if f is None or parent in self.descendants(fid) or f.parent == parent:
            return False
        f.parent = parent
        f.name = self._free_name(f.name, parent, but=f.id)
        return True

    def move_assets(self, ids: Iterable[str], fid: str) -> int:
        fid = fid if self.get_folder(fid) else ""
        n = 0
        for aid in ids:
            a = self.get(aid)
            if a is not None and a.folder_id != fid:
                a.folder_id = fid
                n += 1
        return n

    def delete_folder(self, fid: str) -> tuple[int, int]:
        """The folder, its subfolders and every asset in them leave the Library (the files stay where they are).
        Returns (folders, assets) removed."""
        if self.get_folder(fid) is None:
            return 0, 0
        gone = self.descendants(fid)
        n = self.remove([a.id for a in self.assets if a.folder_id in gone])
        self.folders = [f for f in self.folders if f.id not in gone]
        return len(gone), n

    def recent(self, n: int = RECENT_MAX) -> list[Asset]:
        return sorted((a for a in self.assets if a.used), key=lambda a: a.used, reverse=True)[:n]

    def tags(self) -> list[str]:
        return sorted({t for a in self.assets for t in a.tags}, key=str.lower)

    def counts(self) -> dict:
        out = {k: 0 for k in KINDS}
        for a in self.assets:
            out[a.kind] = out.get(a.kind, 0) + 1
        return out

    # ------------------------------------------------------------------ adding
    def expand(self, items: Iterable, limit: int = FOLDER_LIMIT) -> tuple[list[str], list[str]]:
        """Files to add (folders searched, sorted) and the ones that are not assets."""
        files, other = [], []
        for item in items:
            p = Path(item)
            if p.is_dir():
                seen = 0
                for root, dirs, names in os.walk(p):
                    dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                    for n in sorted(names):
                        seen += 1
                        if supported(n) and not n.startswith("."):
                            files.append(os.path.join(root, n))
                        if seen >= limit:
                            break
                    if seen >= limit:
                        break
            elif p.is_file() and supported(p):
                files.append(str(p))
            else:
                other.append(str(p))
        return files, other

    def add(self, items: Iterable, source: str = "", classify_fn: Callable[[str], str] = classify,
            folder: str = "", mirror: bool = False) -> AddResult:
        """Add files, and the files in folders (searched with their subfolders), into the Library folder `folder`.
        `mirror`: a folder from disk becomes a Library folder of its name inside it, its subfolders too (only those
        that hold an asset). An asset already in the Library stays where it is."""
        res = AddResult()
        folder = folder if self.get_folder(folder) else ""
        items = list(items)
        files, res.unsupported = self.expand(items)
        roots = [Path(i) for i in items if Path(i).is_dir()] if mirror else []
        for f in files:
            dest = folder
            for r in roots:
                try:
                    rel = Path(f).relative_to(r)
                except ValueError:
                    continue
                dest = self.folder_chain(folder, [r.name, *rel.parts[:-1]])
                break
            f = os.path.normpath(os.path.abspath(f))
            known = self.by_path(f)
            if known is not None:
                if source and not known.source:
                    known.source = source
                res.already.append(known)
                continue
            kind = classify_fn(f)
            if not kind:
                res.unsupported.append(f)
                continue
            a = Asset(uuid.uuid4().hex, f, kind, added=_now(), source=source, folder_id=dest)
            self.assets.append(a)
            res.added.append(a)
        return res

    # ------------------------------------------------------------------ status
    def status(self, a: Asset) -> str:
        """ok, changed (there, but not the file last inspected), missing, or offline (its drive is not there)."""
        try:
            st = os.stat(a.path)
        except OSError:
            root = volume_root(a.path)
            try:
                gone = root is not None and not root.exists()
            except OSError:
                gone = True
            return "offline" if gone else "missing"
        if not os.path.isfile(a.path):
            return "missing"
        if a.size is None or a.size != st.st_size or a.mtime is None or abs(a.mtime - st.st_mtime) > 1e-3:
            return "changed"
        return "ok"

    def check_all(self) -> dict[str, str]:
        return {a.id: self.status(a) for a in self.assets}

    def missing(self) -> list[Asset]:
        return [a for a in self.assets if self.status(a) in ("missing", "offline")]

    # ------------------------------------------------------------------ pictures and stats
    def thumb_path(self, a: Asset) -> Path | None:
        return self.thumbs / f"{a.thumb}.png" if a.thumb else None

    def has_thumb(self, a: Asset) -> bool:
        p = self.thumb_path(a)
        return bool(p and p.is_file())

    def needs_inspect(self, a: Asset) -> bool:
        st = self.status(a)
        return st == "changed" or (st == "ok" and (not a.stats or not self.has_thumb(a)))

    def read_preview(self, path: str, kind: str, size: int = THUMB_SIZE, view: dict | None = None) -> dict:
        """Read a file's stats and write its picture into the cache (geom/asset_preview.py), from `view` for a 3D
        model (view_of). Touches no asset, so a worker thread may run it; `apply_preview` then stores the result.
        Raises for a file that cannot be read."""
        from ..geom.asset_preview import preview
        st = os.stat(path)
        view = view if kind == "mesh" and view else None
        stats, picture = preview(path, kind, size=size, view=view)
        how = json.dumps(view, sort_keys=True) if view else ""
        key = hashlib.sha1(f"{same_key(path)}|{st.st_size}|{st.st_mtime}|{kind}|{size}|{how}".encode()
                           ).hexdigest()[:20]
        if picture is not None:
            self.thumbs.mkdir(parents=True, exist_ok=True)
            tmp = self.thumbs / f"{key}.{uuid.uuid4().hex[:8]}.part"
            picture.save(tmp, format="PNG", optimize=True)
            os.replace(tmp, self.thumbs / f"{key}.png")
        return {"path": path, "kind": kind, "stats": stats, "size": st.st_size, "mtime": st.st_mtime,
                "thumb": key if picture is not None else "", "view": view or {}}

    def apply_preview(self, a: Asset, r: dict) -> bool:
        """Store what read_preview found, unless the asset moved, changed type or got another view meanwhile."""
        if r.get("path") != a.path or r.get("kind") != a.kind or (r.get("view") or {}) != (self.view_of(a) or {}):
            return False
        old = self.thumb_path(a)
        a.stats, a.size, a.mtime, a.thumb = r["stats"], r["size"], r["mtime"], r["thumb"]
        if old and old.stem != a.thumb and not any(b.thumb == old.stem for b in self.assets if b is not a):
            old.unlink(missing_ok=True)
        return True

    def inspect(self, a: Asset, size: int = THUMB_SIZE) -> Asset:
        """read_preview + apply_preview, in one go."""
        self.apply_preview(a, self.read_preview(a.path, a.kind, size, self.view_of(a)))
        return a

    # ------------------------------------------------------------------ a 3D model's picture, and an upright copy
    @staticmethod
    def view_of(a: Asset) -> dict | None:
        """The view its picture is taken from (geom/asset_preview.mesh_view), or None for the default."""
        if a.kind != "mesh" or not a.view:
            return None
        from ..geom.asset_preview import mesh_view
        return mesh_view(a.view)

    def set_view(self, a: Asset, view: dict | None) -> bool:
        """Take its picture from this view from now on (None or {}: the default). True when it changed; the picture
        is then remade (needs_inspect: it has none)."""
        if a.kind != "mesh":
            return False
        from ..geom.asset_preview import VIEW, mesh_view
        new = mesh_view(view) if view else {}
        if new == VIEW:
            new = {}
        if new == (mesh_view(a.view) if a.view else {}):
            return False
        a.view = new
        a.thumb = ""
        return True

    def upright(self, a: Asset, R, dst=None) -> dict[str, str]:
        """Write an upright copy of a 3D model beside its file (geom/orient.write_placed: turned by R, centred, its
        base on the floor) and point the asset at it. The original is never touched and the asset remembers it
        (`original`), so use_original goes back. Returns {old path: new path}, for the open session to follow."""
        from ..geom.orient import write_placed
        if a.kind != "mesh":
            raise ValueError("Only 3D models can be stood upright.")
        return self.adopt(a, write_placed(a.path, R, dst))

    def adopt(self, a: Asset, copy) -> dict[str, str]:
        """The asset uses `copy` (an upright copy written from its file) from now on, remembering the original."""
        old = a.path
        new = os.path.normpath(os.path.abspath(str(copy)))
        if not a.name:                          # the same model: its card keeps its name
            a.name = Path(old).stem
        a.original = a.original or old
        a.path = new
        a.stats, a.size, a.mtime, a.thumb = {}, None, None, ""
        return {old: new}

    def use_original(self, a: Asset) -> dict[str, str]:
        """Point an upright copy's asset back at its original file; the copy stays on disk. {} when there is no
        original, it is missing, or it is another asset of the Library already."""
        orig = a.original
        if not orig or not os.path.exists(orig):
            return {}
        other = self.by_path(orig)
        if other is not None and other is not a:
            return {}
        old = a.path
        a.path, a.original = os.path.normpath(orig), ""
        if a.name == Path(orig).stem:           # the name adopt gave it is the file's own again
            a.name = ""
        a.stats, a.size, a.mtime, a.thumb = {}, None, None, ""
        return {old: a.path}

    def thumbs_size(self) -> int:
        try:
            return sum(p.stat().st_size for p in self.thumbs.glob("*.png"))
        except OSError:
            return 0

    def clear_thumbs(self) -> int:
        n = 0
        for p in list(self.thumbs.glob("*.png")) if self.thumbs.is_dir() else []:
            try:
                p.unlink()
                n += 1
            except OSError:
                pass
        return n

    # ------------------------------------------------------------------ changing
    def tag_many(self, ids: Iterable[str], add: Iterable[str] = (), drop: Iterable[str] = ()) -> int:
        """Give these assets the tags `add` and take `drop` from them (letter case aside), keeping their others.
        Returns how many changed."""
        add, low_drop = _tags(list(add)), {t.lower() for t in drop}
        n = 0
        for aid in ids:
            a = self.get(aid)
            if a is None:
                continue
            new = [t for t in a.tags if t.lower() not in low_drop]
            new += [t for t in add if t.lower() not in {x.lower() for x in new}]
            if new != a.tags:
                a.tags = new
                n += 1
        return n

    def note_many(self, ids: Iterable[str], line: str) -> int:
        """Add a line to these assets' notes, after what each has."""
        line = line.strip()
        if not line:
            return 0
        n = 0
        for aid in ids:
            a = self.get(aid)
            if a is not None:
                a.notes = (a.notes.rstrip() + "\n" + line) if a.notes.strip() else line
                n += 1
        return n

    def update(self, aid: str, **kw) -> Asset | None:
        a = self.get(aid)
        if a is None:
            return None
        for k, v in kw.items():
            if k == "tags":
                v = _tags(v)
            elif k == "view":
                self.set_view(a, v)
                continue
            elif k == "kind":
                if v not in KINDS:
                    continue
                if v != a.kind:
                    a.stats, a.thumb = {}, ""
                a.kind_auto = False
            setattr(a, k, v)
        return a

    def touch_used(self, ids: Iterable[str]) -> None:
        now = _now()
        for aid in ids:
            a = self.get(aid)
            if a is not None:
                a.used = now

    def used_paths(self, used: Iterable[str]) -> None:
        """Assets picked by path (a tool page's queue, a workflow): mark them used."""
        keys = {same_key(os.path.abspath(str(p))) for p in used}
        now = _now()
        for a in self.assets:
            if same_key(a.path) in keys:
                a.used = now

    def remove(self, ids: Iterable[str]) -> int:
        """Take assets out of the library. Their files are left as they are."""
        ids = set(ids)
        gone = [a for a in self.assets if a.id in ids]
        self.assets = [a for a in self.assets if a.id not in ids]
        for a in gone:
            p = self.thumb_path(a)
            if p and not any(b.thumb == a.thumb for b in self.assets):
                p.unlink(missing_ok=True)
        return len(gone)

    def relink(self, a: Asset, new_path, siblings: bool = True) -> dict[str, str]:
        """The asset's file is now at `new_path`; the other missing assets that moved the same way follow it.
        Returns {old path: new path} for every asset moved."""
        new = os.path.normpath(os.path.abspath(str(new_path)))
        mapping = {a.path: new}
        if siblings:
            others = [b.path for b in self.assets if b is not a and self.status(b) in ("missing", "offline")]
            mapping.update(sibling_shift(a.path, new, others))
            mapping.update({k: v for k, v in folder_shift(a.path, new, others).items() if k not in mapping})
        self.apply(mapping)
        return mapping

    def apply(self, mapping: dict[str, str]) -> int:
        """{old: new} paths, as found by relink or the missing-files dialog. A path that is already another asset's
        is not taken twice."""
        n = 0
        for a in self.assets:
            new = mapping.get(a.path)
            if not new:
                continue
            other = self.by_path(new)
            if other is not None and other is not a:
                continue
            a.path = os.path.normpath(new)
            n += 1
        return n


def folder_shift(old: str, new: str, others: list[str]) -> dict[str, str]:
    """One file `old` was found at `new`: the folder that moved is what their paths do not share at the end
    (<old>/art/models/a.stl -> <new>/art/models/a.stl: <old> moved to <new>). The others under it that are there
    at the same place below the new folder moved with it."""
    o, n = Path(old).parts, Path(new).parts
    k = 0
    while k < min(len(o), len(n)) - 1 and same_key(o[-1 - k]) == same_key(n[-1 - k]):
        k += 1
    if k == 0:                         # renamed: only its folder can tell
        k = 1 if same_key(Path(old).name) != same_key(Path(new).name) else 0
    old_root, new_root = Path(*o[:len(o) - max(k, 1)]), Path(*n[:len(n) - max(k, 1)])
    out = {}
    for p in others:
        try:
            rel = Path(p).relative_to(old_root)
        except ValueError:
            continue
        cand = new_root / rel
        if cand.is_file():
            out[p] = str(cand)
    return out


def _tags(v) -> list[str]:
    if isinstance(v, str):
        v = v.replace(";", ",").split(",")
    out = []
    for t in v or []:
        t = str(t).strip()
        if t and t.lower() not in (x.lower() for x in out):
            out.append(t)
    return out


__all__ = ["AddResult", "Asset", "Folder", "KINDS", "Library", "classify", "kind_label", "supported", "volume_root"]
