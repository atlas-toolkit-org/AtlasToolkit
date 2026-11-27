"""
My assets in the Library (core/library.py, geom/asset_preview.py), without Qt: adding files and folders, what kind
each file is, what the search finds, files that moved or whose drive is gone, relinking, removing (the files stay),
and the stats and pictures of each kind. Everything happens in temporary folders.
"""
import _isolate  # first: settings and caches stay in a temporary folder
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np


def make_files(folder: Path) -> dict:
    """One file of each kind, and one that is none of them."""
    import trimesh
    from PIL import Image

    from atlas_toolkit.tools.raster_dem_to_mesh.engine import make_sample
    folder.mkdir(parents=True, exist_ok=True)
    out = {"dem": make_sample(folder / "terrain"), "mesh": folder / "models" / "ball.stl",
           "image": folder / "pictures" / "photo.png", "svg": folder / "drawing.svg",
           "other": folder / "readme.txt"}
    out["mesh"].parent.mkdir(parents=True, exist_ok=True)
    trimesh.creation.icosphere(subdivisions=2).export(out["mesh"])
    out["image"].parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.random.default_rng(1).random((30, 40, 3)) * 255).astype(np.uint8)).save(out["image"])
    out["svg"].write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="50mm" viewBox="0 0 100 50">'
                          '<path d="M5 5 L95 45" stroke="black" fill="none"/>'
                          '<circle cx="50" cy="25" r="10" stroke="red" fill="none"/></svg>')
    out["other"].write_text("not an asset")
    return out


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="atlas_library_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.files = make_files(self.tmp / "files")
        from atlas_toolkit.core.library import Library
        self.lib = Library(self.tmp / "library.json", self.tmp / "thumbs")

    def by_kind(self, kind):
        return next(a for a in self.lib.assets if a.kind == kind)

    def test_adding_files_and_folders(self):
        res = self.lib.add([self.tmp / "files"])
        self.assertEqual(sorted(a.kind for a in res.added), ["dem", "image", "mesh", "svg"])
        self.assertEqual(res.unsupported, [])          # a folder's other files are skipped quietly
        again = self.lib.add([self.files["mesh"], self.files["other"]])
        self.assertEqual(again.added, [])
        self.assertEqual([a.kind for a in again.already], ["mesh"])
        self.assertEqual(again.unsupported, [str(self.files["other"])])
        self.assertEqual(len(self.lib.assets), 4)
        self.assertIn("Added 4", res.text())
        self.assertIn("1 already there", again.text())

    def test_kinds(self):
        from atlas_toolkit.core.library import classify
        self.assertEqual(classify(self.files["dem"]), "dem")           # a GeoTIFF with a CRS
        self.assertEqual(classify(self.files["mesh"]), "mesh")
        self.assertEqual(classify(self.files["image"]), "image")
        self.assertEqual(classify(self.files["svg"]), "svg")
        self.assertEqual(classify(self.files["other"]), "")
        from PIL import Image
        plain = self.tmp / "plain.tif"                                 # a TIFF with no CRS is a picture
        Image.new("L", (8, 8)).save(plain)
        self.assertEqual(classify(plain), "image")

    def test_search_and_types(self):
        self.lib.add([self.tmp / "files"])
        mesh = self.by_kind("mesh")
        self.lib.update(mesh.id, name="Moon ball", tags="round, Grey", notes="for the hatching test")
        self.assertEqual(mesh.tags, ["round", "Grey"])
        find = lambda q, **kw: sorted(a.kind for a in self.lib.find(q, **kw))
        self.assertEqual(find("moon"), ["mesh"])
        self.assertEqual(find("hatching"), ["mesh"])                  # notes
        self.assertEqual(find("tag:grey"), ["mesh"])
        self.assertEqual(find("ball.stl"), ["mesh"])                  # file name
        self.assertEqual(find("pictures"), ["image"])                 # folder
        self.assertEqual(find("type:dem"), ["dem"])
        self.assertEqual(find("type:3d"), ["mesh"])
        self.assertEqual(find("ext:svg"), ["svg"])
        self.assertEqual(find("terrain"), ["dem"])
        self.assertEqual(find("", kinds=("image", "svg")), ["image", "svg"])
        self.assertEqual(find("moon type:image"), [])
        self.lib.update(mesh.id, favourite=True)
        self.assertEqual(find("", favourites=True), ["mesh"])

    def test_saved_and_read_again_keeping_unknown_keys(self):
        self.lib.add([self.tmp / "files"])
        self.lib.update(self.by_kind("svg").id, tags=["plot"], favourite=True)
        self.lib.save()
        data = json.loads(self.lib.file.read_text(encoding="utf-8"))
        self.assertEqual(data["format_version"], 1)
        data["from_the_future"] = {"x": 1}
        data["assets"][0]["colour_label"] = "red"
        self.lib.file.write_text(json.dumps(data), encoding="utf-8")
        from atlas_toolkit.core.library import Library
        lib = Library.load(self.lib.file, self.lib.thumbs)
        self.assertEqual(len(lib.assets), 4)
        svg = next(a for a in lib.assets if a.kind == "svg")
        self.assertEqual((svg.tags, svg.favourite), (["plot"], True))
        lib.save()
        data = json.loads(lib.file.read_text(encoding="utf-8"))
        self.assertEqual(data["from_the_future"], {"x": 1})
        self.assertEqual(data["assets"][0]["colour_label"], "red")

    def test_an_unreadable_file_starts_empty_and_is_kept(self):
        self.lib.file.write_text("{not json", encoding="utf-8")
        from atlas_toolkit.core.library import Library
        lib = Library.load(self.lib.file, self.lib.thumbs)
        self.assertEqual(lib.assets, [])
        self.assertTrue(lib.note)
        self.assertTrue(self.lib.file.with_suffix(".unreadable.json").is_file())

    def test_stats_and_pictures_of_each_kind(self):
        self.lib.add([self.tmp / "files"])
        for a in self.lib.assets:
            self.assertEqual(self.lib.status(a), "changed", a.kind)      # never inspected yet
            self.lib.inspect(a)
            self.assertEqual(self.lib.status(a), "ok", a.kind)
            self.assertTrue(self.lib.has_thumb(a), a.kind)
            from PIL import Image
            with Image.open(self.lib.thumb_path(a)) as im:
                self.assertLessEqual(max(im.size), 256)
        self.assertEqual(self.by_kind("mesh").stats["faces"], 320)
        self.assertTrue(self.by_kind("mesh").stats["watertight"])
        self.assertEqual((self.by_kind("image").stats["width"], self.by_kind("image").stats["height"]), (40, 30))
        dem = self.by_kind("dem").stats
        self.assertEqual((dem["width"], dem["height"], dem["crs"]), (48, 40, "EPSG:3763"))
        self.assertLess(dem["min"], dem["max"])
        self.assertGreater(dem["nodata"], 0)
        svg = self.by_kind("svg").stats
        self.assertEqual((svg["width"], svg["height"], svg["pens"]), (100.0, 50.0, 2))   # the circle counts too
        from atlas_toolkit.geom.asset_preview import short, summary
        for a in self.lib.assets:
            self.assertTrue(summary(a.kind, a.stats) and short(a.kind, a.stats), a.kind)
        # a changed file is read again, and its old picture goes
        a = self.by_kind("svg")
        old = self.lib.thumb_path(a)
        with open(a.path, "a", encoding="utf-8") as f:
            f.write("\n")
        os.utime(a.path, (a.mtime + 5, a.mtime + 5))
        self.assertEqual(self.lib.status(a), "changed")
        self.lib.inspect(a)
        self.assertNotEqual(self.lib.thumb_path(a), old)
        self.assertFalse(old.exists())

    def test_missing_offline_and_relinked_with_the_files_that_moved_with_it(self):
        self.lib.add([self.tmp / "files"])
        for a in self.lib.assets:
            self.lib.inspect(a)
        shutil.move(str(self.tmp / "files"), str(self.tmp / "moved"))
        self.assertEqual({self.lib.status(a) for a in self.lib.assets}, {"missing"})
        mesh = self.by_kind("mesh")
        mapping = self.lib.relink(mesh, self.tmp / "moved" / "models" / "ball.stl")
        self.assertEqual(len(mapping), 4)                              # the others came along
        self.assertEqual({self.lib.status(a) for a in self.lib.assets}, {"ok"})
        self.assertTrue(all(Path(a.path).is_relative_to(self.tmp / "moved") for a in self.lib.assets))
        # a drive that is not connected is offline, not missing
        a = self.by_kind("image")
        from atlas_toolkit.core import library as L
        with mock.patch.object(L, "volume_root", return_value=self.tmp / "no-such-drive"):
            a.path = str(self.tmp / "no-such-drive" / "photo.png")
            self.assertEqual(self.lib.status(a), "offline")

    def test_volume_roots(self):
        from atlas_toolkit.core.library import volume_root
        if sys.platform == "win32":
            self.assertEqual(str(volume_root(r"E:\models\a.stl")), "E:\\")
        else:
            self.assertEqual(str(volume_root("/Volumes/Disk/a.stl")), "/Volumes/Disk")
            self.assertEqual(str(volume_root("/media/me/Disk/a.stl")), "/media/me/Disk")
            self.assertIsNone(volume_root("/home/me/a.stl"))

    def test_removing_keeps_the_files(self):
        self.lib.add([self.tmp / "files"])
        for a in self.lib.assets:
            self.lib.inspect(a)
        thumbs = [self.lib.thumb_path(a) for a in self.lib.assets]
        self.assertEqual(self.lib.remove([a.id for a in self.lib.assets]), 4)
        self.assertEqual(self.lib.assets, [])
        for k in ("dem", "mesh", "image", "svg"):
            self.assertTrue(Path(self.files[k]).is_file(), k)
        self.assertFalse(any(t.exists() for t in thumbs))               # only the Library's own pictures go

    def test_changing_the_type_reads_it_again(self):
        self.lib.add([self.files["dem"]])
        a = self.lib.assets[0]
        self.lib.inspect(a)
        self.lib.update(a.id, kind="image")
        self.assertEqual((a.kind, a.kind_auto, a.stats, a.thumb), ("image", False, {}, ""))
        self.lib.inspect(a)
        self.assertEqual(a.stats["width"], 48)
        self.lib.update(a.id, kind="nonsense")
        self.assertEqual(a.kind, "image")

    def test_used_and_recent(self):
        self.lib.add([self.tmp / "files"])
        mesh, svg = self.by_kind("mesh"), self.by_kind("svg")
        self.lib.touch_used([svg.id])
        self.lib.used_paths([mesh.path])
        self.assertEqual({a.id for a in self.lib.recent()}, {mesh.id, svg.id})

    def test_folders_nest_and_hold_their_subfolders_assets(self):
        lib = self.lib
        lib.add([self.tmp / "files"])
        terrain = lib.add_folder("Terrain")
        alps = lib.add_folder("Alps", terrain.id)
        self.assertEqual(lib.add_folder("terrain").name, "terrain 2")          # names are free among siblings
        self.assertEqual(lib.folder_path(alps.id), "Terrain / Alps")
        dem, mesh = self.by_kind("dem"), self.by_kind("mesh")
        self.assertEqual(lib.move_assets([dem.id], alps.id), 1)
        self.assertEqual(lib.move_assets([mesh.id], terrain.id), 1)
        self.assertEqual({a.kind for a in lib.assets_in(terrain.id)}, {"dem", "mesh"})   # its subfolders' too
        self.assertEqual([a.kind for a in lib.assets_in(terrain.id, recursive=False)], ["mesh"])
        self.assertEqual([a.kind for a in lib.find(folder=alps.id)], ["dem"])
        self.assertEqual([a.kind for a in lib.find("alps")], ["dem"])           # the folder's name is searched
        # renaming, moving (never into itself)
        self.assertTrue(lib.rename_folder(alps.id, "Pyrenees"))
        self.assertEqual(lib.folder_path(alps.id), "Terrain / Pyrenees")
        self.assertFalse(lib.move_folder(terrain.id, alps.id))                  # inside its own subfolder
        self.assertTrue(lib.move_folder(alps.id, ""))
        self.assertEqual(lib.folder_path(alps.id), "Pyrenees")
        self.assertEqual(lib.move_assets([mesh.id], ""), 1)                     # back to the top level
        self.assertEqual(mesh.folder_id, "")

    def test_deleting_a_folder_removes_what_it_holds_from_the_library_only(self):
        lib = self.lib
        lib.add([self.tmp / "files"])
        terrain = lib.add_folder("Terrain")
        alps = lib.add_folder("Alps", terrain.id)
        lib.move_assets([self.by_kind("dem").id], alps.id)
        lib.move_assets([self.by_kind("image").id], terrain.id)
        self.assertEqual(lib.delete_folder(terrain.id), (2, 2))
        self.assertEqual(lib.folders, [])
        self.assertEqual(sorted(a.kind for a in lib.assets), ["mesh", "svg"])
        self.assertTrue(Path(self.files["dem"]).is_file())
        self.assertTrue(Path(self.files["image"]).is_file())

    def test_folders_are_saved_and_a_broken_tree_is_mended(self):
        lib = self.lib
        lib.add([self.files["mesh"], self.files["svg"]])
        f = lib.add_folder("Heads")
        lib.move_assets([self.by_kind("mesh").id], f.id)
        lib.save()
        data = json.loads(lib.file.read_text(encoding="utf-8"))
        self.assertEqual(data["folders"], [{"id": f.id, "name": "Heads", "parent": ""}])
        data["folders"].append({"id": "orphan", "name": "Lost", "parent": "nowhere"})
        data["folders"].append({"id": "loop", "name": "Loop", "parent": "loop"})
        data["assets"][1]["folder_id"] = "gone"
        lib.file.write_text(json.dumps(data), encoding="utf-8")
        from atlas_toolkit.core.library import Library
        again = Library.load(lib.file, lib.thumbs)
        self.assertEqual(again.folder_path(again.get(self.by_kind("mesh").id).folder_id), "Heads")
        self.assertEqual({x.parent for x in again.folders}, {""})               # orphans and loops: top level
        self.assertEqual(again.get(self.by_kind("svg").id).folder_id, "")       # a folder that is gone
        # a file from before folders: every asset at the top level
        data = json.loads(lib.file.read_text(encoding="utf-8"))
        data.pop("folders")
        lib.file.write_text(json.dumps(data), encoding="utf-8")
        old = Library.load(lib.file, lib.thumbs)
        self.assertEqual((old.folders, {a.folder_id for a in old.assets}), ([], {""}))

    def test_a_disk_folder_becomes_library_folders_or_goes_flat(self):
        lib = self.lib
        box = lib.add_folder("Inbox")
        res = lib.add([self.tmp / "files"], folder=box.id, mirror=True)
        self.assertEqual(len(res.added), 4)
        place = {a.kind: lib.folder_path(a.folder_id) for a in lib.assets}
        self.assertEqual(place, {"mesh": "Inbox / files / models", "image": "Inbox / files / pictures",
                                 "dem": "Inbox / files / terrain", "svg": "Inbox / files"})
        n = len(lib.folders)
        (self.tmp / "files" / "models" / "more.obj").write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
        lib.add([self.tmp / "files"], folder=box.id, mirror=True)               # the same folders are used again
        self.assertEqual(len(lib.folders), n)
        self.assertEqual(lib.folder_path(lib.by_path(self.tmp / "files" / "models" / "more.obj").folder_id),
                         "Inbox / files / models")
        from atlas_toolkit.core.library import Library
        flat = Library(self.tmp / "flat.json", self.tmp / "thumbs")
        flat.add([self.tmp / "files"], folder="", mirror=False)
        self.assertEqual((flat.folders, {a.folder_id for a in flat.assets}), ([], {""}))
        f = flat.add_folder("Here")
        extra = self.tmp / "extra.svg"
        shutil.copy(self.files["svg"], extra)
        flat.add([extra], folder=f.id)
        self.assertEqual(flat.by_path(extra).folder_id, f.id)

    def test_tags_and_notes_for_several(self):
        lib = self.lib
        lib.add([self.tmp / "files"])
        a, b = self.by_kind("mesh"), self.by_kind("svg")
        lib.update(a.id, tags=["round", "Grey"], notes="first")
        lib.update(b.id, tags=["grey"])
        self.assertEqual(lib.tag_many([a.id, b.id], add=["Test"], drop=["GREY"]), 2)
        self.assertEqual((a.tags, b.tags), (["round", "Test"], ["Test"]))
        self.assertEqual(lib.tag_many([a.id, b.id], add=["test"]), 0)          # letter case aside: already there
        self.assertEqual(lib.note_many([a.id, b.id], "  for the plotter  "), 2)
        self.assertEqual((a.notes, b.notes), ("first\nfor the plotter", "for the plotter"))
        self.assertEqual(lib.note_many([a.id], "   "), 0)

    def test_tools_take_asset_types_through_the_contract(self):
        from atlas_toolkit.core.registry import registry
        reg = registry()
        self.assertEqual(reg.get("raster-dem-to-mesh").inputs.assets, ("dem",))
        self.assertEqual(reg.get("image-to-mesh").inputs.assets, ("image", "dem"))
        self.assertEqual(reg.get("contour-lines").inputs.assets, ("mesh",))
        self.assertEqual(reg.get("svg-overlap-cleaner").inputs.assets, ("svg",))


if __name__ == "__main__":
    unittest.main()
