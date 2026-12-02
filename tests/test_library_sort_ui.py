"""
Sorting in the Library browser (ui/library/browser.py, ui/catalogue.py, ui/library/assets.py) offscreen: the sort
menu and its direction for both sections, each section's choice remembered apart and restored, Recently used in its
own order, the cards' number following the key, a live re-sort when an asset's numbers are read, and number words in
the search box. Assets are made up (their files do not exist); settings go to temporary folders.
"""
import _isolate  # first: settings and caches stay in a temporary folder
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_sorting import assets  # noqa: E402


class LibrarySortUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="atlas_library_sort_ui_"))
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        from atlas_toolkit.core.history import History
        from atlas_toolkit.core.library import Library
        from atlas_toolkit.core.registry import registry
        from atlas_toolkit.core.settings import AppSettings
        from atlas_toolkit.ui.bridge import JobBridge
        from atlas_toolkit.ui.context import AppContext
        from atlas_toolkit.ui.library.hub import LibraryHub
        from atlas_toolkit.ui.theme import load_fonts
        load_fonts()
        cls.ctx = AppContext(registry(), AppSettings(cls.tmp / "cfg"), JobBridge(), History(cls.tmp / "h.jsonl"))
        cls.ctx.settings.set("catalogue_dir", str(cls.tmp / "Catalogue"))
        cls.ctx.library_hub = LibraryHub(cls.ctx, Library(cls.tmp / "library.json", cls.tmp / "thumbs"))

    @classmethod
    def tearDownClass(cls):
        cls.ctx.bridge.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        from atlas_toolkit.core.library import Folder
        self.hub = self.ctx.library_hub
        lib = self.hub.lib
        lib.folders = [Folder("f1", "Terrain"), Folder("f2", "Busts"), Folder("f3", "Roman", parent="f2")]
        lib.assets = assets()
        lib.assets[0].folder_id = "f3"                       # Busts / Roman, as in test_sorting
        self.ctx.settings.set("sort_ui_view", {})

    def browser(self, key="sort_ui_view"):
        from atlas_toolkit.ui.library.browser import LibraryBrowser
        b = LibraryBrowser(self.ctx, mode="page", state_key=key)
        self.addCleanup(b.deleteLater)
        b.resize(1300, 800)
        return b

    def wait(self, cond, timeout=10.0):
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            self.app.processEvents()
            if cond():
                return
            time.sleep(0.02)
        self.fail("timed out")

    def shown(self, b):
        from atlas_toolkit.ui.library.assets import ROLE_ASSET
        return [b.a_proxy.index(r, 0).data(ROLE_ASSET).id for r in range(b.a_proxy.rowCount())]

    def models(self, b):
        from atlas_toolkit.ui.catalogue import ROLE_MODEL
        return [b.proxy.index(r, 0).data(ROLE_MODEL) for r in range(b.proxy.rowCount())]

    def go(self, b, key):
        b.rail.setCurrentItem(b.rail_items[key])

    def expected(self, b, key_id, desc=None):
        from atlas_toolkit.core import library as L
        from atlas_toolkit.core import sorting as S
        c = S.ctx(folder_path=self.hub.lib.folder_path)
        return [a.id for a in S.order(self.hub.lib.assets, L.SORTS_BY[key_id], desc, c, name=lambda a: a.title,
                                      tie=lambda a: a.path.lower())]

    # ------------------------------------------------------------------ My assets
    def test_each_key_and_direction_orders_my_assets(self):
        from atlas_toolkit.core import library as L
        b = self.browser()
        self.go(b, "mine:all")
        self.assertEqual(b.sort_box.currentData(), "name")
        self.assertEqual([b.sort_box.itemData(i) for i in range(b.sort_box.count())], [k.id for k in L.SORTS])
        self.assertEqual(self.shown(b), ["a4", "a2", "a1", "a3", "a5", "a6"])
        for i, key in enumerate(L.SORTS):
            b.sort_box.setCurrentIndex(i)
            b.sort_box.activated.emit(i)
            self.assertIs(b.a_proxy.sort_by, key)
            self.assertEqual(b.a_proxy.descending, key.descending, key.id)
            self.assertEqual(self.shown(b), self.expected(b, key.id), key.id)
            self.assertEqual(b.sort_dir.text(), key.down if key.descending else key.up)
            b.sort_dir.click()
            self.assertEqual(b.a_proxy.descending, not key.descending)
            self.assertEqual(self.shown(b), self.expected(b, key.id, not key.descending), key.id)
            b.a_grid.viewport().grab()                       # the cards paint with the key's number
        b.set_sort("size")
        self.assertEqual(self.shown(b), ["a4", "a3", "a1", "a2", "a5", "a6"])
        b.set_sort("triangles", descending=True)
        self.assertEqual(self.shown(b)[:2], ["a1", "a2"])
        self.assertEqual(self.shown(b)[2:], ["a4", "a3", "a5", "a6"])   # no triangles: last, by name

    def test_the_sort_works_with_folders_types_and_the_search(self):
        b = self.browser()
        self.go(b, "mine:all")
        b.set_sort("size")
        self.go(b, "mine:folder:f1")
        self.assertEqual(self.shown(b), ["a4", "a3"])
        self.assertEqual(b.sort_box.currentData(), "size")         # the section's sort in every folder
        self.go(b, "mine:all")
        b.type_seg.picked.emit("mesh")
        self.assertEqual(self.shown(b), ["a1", "a2", "a6"])
        b.type_seg.picked.emit("all")
        b.search.setText("tris>1k")
        self.assertEqual(self.shown(b), ["a1", "a2"])
        b.search.setText("size>1mb")
        self.assertEqual(self.shown(b), ["a4", "a3", "a1"])
        b.search.setText("added:2026-11 type:mesh")
        self.assertEqual(self.shown(b), ["a1"])
        b.search.setText("tris>lots")                              # does not read: a plain word, finds nothing
        self.assertEqual(self.shown(b), [])
        b.search.setText("")

    def test_the_choice_is_remembered_for_each_section(self):
        b = self.browser()
        self.go(b, "mine:all")
        b.set_sort("added")
        b.sort_dir.click()                                         # oldest first
        self.go(b, "__all__")
        b.set_sort("triangles", descending=True)
        b.save_state()
        saved = self.ctx.settings.get("sort_ui_view")["sort"]
        self.assertEqual(saved, {"mine": {"by": "added", "desc": False},
                                 "catalogue": {"by": "triangles", "desc": True}})
        b2 = self.browser()
        self.assertEqual(b2.section, "catalogue")
        self.assertEqual((b2.proxy.sort_by.id, b2.proxy.descending), ("triangles", True))
        self.assertEqual(b2.sort_box.currentData(), "triangles")
        tris = [m.triangles for m in self.models(b2)]
        self.assertEqual(tris, sorted(tris, reverse=True))
        self.go(b2, "mine:all")
        self.assertEqual((b2.a_proxy.sort_by.id, b2.a_proxy.descending), ("added", False))
        self.assertEqual(self.shown(b2), self.expected(b2, "added", False))

    def test_a_saved_choice_this_version_does_not_know_falls_back(self):
        self.ctx.settings.set("sort_ui_view", {"sort": {"mine": {"by": "colour", "desc": "x"},
                                                        "catalogue": "nonsense"}, "category": "mine:all"})
        b = self.browser()
        self.assertEqual(b.section, "mine")
        self.assertEqual((b.a_proxy.sort_by.id, b.a_proxy.descending), ("name", False))
        self.go(b, "__all__")
        self.assertEqual(b.proxy.sort_by.id, "catalogue")

    def test_recently_used_keeps_its_order_and_the_saved_sort(self):
        b = self.browser()
        self.go(b, "mine:all")
        b.set_sort("size")
        self.go(b, "mine:recent")
        self.assertIsNone(b.a_proxy.sort_by)
        self.assertEqual(b.sort_box.currentText(), "Most recent")
        self.assertFalse(b.sort_dir.isEnabled())
        self.assertEqual(self.shown(b), ["a3", "a1", "a4"])           # newest first; never used are not here
        b.set_sort("name")                                          # sorting here is fine, but not remembered
        self.assertEqual(self.shown(b), ["a4", "a1", "a3"])
        self.assertEqual(b.view_state["sort"]["mine"]["by"], "size")
        self.go(b, "mine:all")
        self.assertEqual(b.a_proxy.sort_by.id, "size")
        self.assertEqual(b.sort_box.findText("Most recent"), -1)
        # the catalogue's Recently used: the models in the order used
        self.go(b, "__all__")
        b.set_sort("name")
        ids = [m.id for m in b.cat.models()]
        b.proxy.set(recent=[ids[5], ids[0], ids[9]])
        self.go(b, "__recent__")
        self.assertEqual([m.id for m in self.models(b)], [ids[5], ids[0], ids[9]])
        self.go(b, "__all__")
        self.assertEqual(b.proxy.sort_by.id, "name")

    def test_numbers_read_later_sort_the_cards_again_keeping_the_choice(self):
        b = self.browser()
        self.go(b, "mine:all")
        b.set_sort("triangles", descending=True)
        late = self.hub.lib.get("a6")
        b.select_asset("a2")
        self.assertEqual(self.shown(b)[-1], "a6")
        late.stats = {"faces": 9_000_000}                         # its stats arrive
        self.hub.asset_changed.emit("a6")
        self.wait(lambda: self.shown(b)[0] == "a6")
        self.assertEqual([a.id for a in b.selected_assets()], ["a2"])
        b.set_sort("name")
        self.assertEqual(self.shown(b)[-1], "a6")                 # Unread
        late.name = "Aardvark"                                     # renamed: its place changes too
        self.hub.asset_changed.emit("a6")
        self.wait(lambda: self.shown(b)[0] == "a6")

    def test_cards_show_the_value_sorted_by(self):
        from atlas_toolkit.core import library as L
        b = self.browser()
        self.go(b, "mine:all")
        a1 = self.hub.lib.get("a1")
        for key_id, text in (("size", "5.0 MB"), ("added", "2026-11-01"), ("used", "2026-11-29"), ("name", "")):
            b.set_sort(key_id)
            self.assertEqual(b.a_proxy.sort_by.text(a1), text)
            self.assertIs(b.a_proxy.sort_by, L.SORTS_BY[key_id])
            b.a_grid.viewport().grab()

    # ------------------------------------------------------------------ the catalogue
    def test_catalogue_keys_in_a_category_and_with_the_local_filter(self):
        b = self.browser()
        self.go(b, "__all__")
        self.assertEqual(b.sort_box.currentData(), "catalogue")
        self.assertEqual([m.id for m in self.models(b)], [m.id for m in b.cat.models()])
        b.set_sort("size")
        sizes = [m.bytes for m in self.models(b)]
        self.assertEqual(sizes, sorted(sizes))
        b.sort_dir.click()
        sizes = [m.bytes for m in self.models(b)]
        self.assertEqual(sizes, sorted(sizes, reverse=True))
        b.delegate.cache.clear()
        b.grid.viewport().grab()
        self.go(b, "shapes")
        tris_sort = [m for m in self.models(b)]
        self.assertTrue(all(m.category == "shapes" for m in tris_sort))
        self.assertEqual([m.bytes for m in tris_sort], sorted((m.bytes for m in tris_sort), reverse=True))
        self.go(b, "__all__")
        b.set_sort("ready")
        states = [b.list_model.state[m.id] for m in self.models(b)]
        rank = {"local": 0, "bundled": 1, "remote": 2}
        self.assertEqual([rank[s] for s in states], sorted(rank[s] for s in states))
        b._filter(show="app")
        self.assertTrue(all(m.kind == "bundled" for m in self.models(b)))
        b._filter(show="all")
        b.set_sort("category")
        cats = [c.id for c in b.cat.categories]
        seen = list(dict.fromkeys(m.category for m in self.models(b)))
        self.assertEqual(seen, [c for c in cats if c in seen])
        b.search.setText("tris<40k")
        self.assertTrue(self.models(b))
        self.assertTrue(all(m.triangles < 40_000 for m in self.models(b)))
        b.search.setText("")


if __name__ == "__main__":
    unittest.main()
