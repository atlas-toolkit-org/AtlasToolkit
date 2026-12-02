"""
The Library (ui/library/) offscreen: the tab after Workflows and Ctrl+4, files dropped and added, the pictures made
in the background, the type filter and search with "Also N in", Missing and Locate…, removing (the files stay), the
picker every file chooser opens, and a tool's "Add output to Library". Everything happens in temporary folders.
"""
import _isolate  # first: settings and caches stay in a temporary folder
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_library import make_files  # noqa: E402


class LibraryUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="atlas_library_ui_"))
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        from atlas_toolkit.core.history import History
        from atlas_toolkit.core.library import Library
        from atlas_toolkit.core.registry import registry
        from atlas_toolkit.core.settings import AppSettings
        from atlas_toolkit.ui.bridge import JobBridge
        from atlas_toolkit.ui.context import AppContext
        from atlas_toolkit.ui.library.hub import LibraryHub
        from atlas_toolkit.ui.shell import MainWindow
        from atlas_toolkit.ui.theme import load_fonts
        load_fonts()
        cls.ctx = AppContext(registry(), AppSettings(cls.tmp / "cfg"), JobBridge(), History(cls.tmp / "h.jsonl"))
        cls.ctx.settings.set("catalogue_dir", str(cls.tmp / "Catalogue"))
        cls.ctx.library_hub = LibraryHub(cls.ctx, Library(cls.tmp / "library.json", cls.tmp / "thumbs"))
        cls.win = MainWindow(cls.ctx)
        cls.win.quiet_close = True

    @classmethod
    def tearDownClass(cls):
        cls.win.close()
        cls.ctx.bridge.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.hub = self.ctx.library_hub
        self.hub.remove([a.id for a in self.hub.lib.assets])
        self.files_dir = Path(tempfile.mkdtemp(prefix="files_", dir=self.tmp))
        self.files = make_files(self.files_dir)

    def wait(self, cond, timeout=120.0):
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            self.app.processEvents()
            if cond():
                return
            time.sleep(0.02)
        self.fail("timed out")

    def page(self):
        return self.win.show_library()

    def titles(self, b):
        from atlas_toolkit.ui.library.assets import ROLE_ASSET
        return sorted(b.a_proxy.index(r, 0).data(ROLE_ASSET).kind for r in range(b.a_proxy.rowCount()))

    def test_the_tab_sits_after_workflows_and_ctrl_4_opens_it(self):
        keys = list(self.win.tabs)
        self.assertEqual(keys[keys.index("workflows") + 1], "library")
        self.win.show_home()
        from PySide6.QtGui import QShortcut
        sc = next(s for s in self.win.findChildren(QShortcut) if s.key().toString() == "Ctrl+4")
        sc.activated.emit()
        self.assertIs(self.win.stack.currentWidget(), self.win.library_page)
        self.assertTrue(self.win.tabs["library"].isChecked())
        self.assertFalse(self.win.sidebar.isVisible() or self.win.toolbar.isVisible())   # it has its own rail

    def test_dropped_files_get_pictures_and_stats(self):
        page = self.page()
        b = page.browser
        from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
        from PySide6.QtGui import QDropEvent
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(self.files_dir))])
        ev = QDropEvent(QPointF(10, 10), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
        from atlas_toolkit.ui.library.browser import LibraryBrowser
        with mock.patch.object(LibraryBrowser, "_ask_mirror", return_value=False):   # a disk folder: all in one
            self.win.dropEvent(ev)                    # the window hands drops to the page it shows
        self.assertEqual(len(self.hub.lib.assets), 4)
        self.assertEqual(b.section, "mine")
        self.wait(lambda: all(a.stats and self.hub.lib.has_thumb(a) for a in self.hub.lib.assets))
        self.assertEqual(self.titles(b), ["dem", "image", "mesh", "svg"])
        self.assertIn("4", b.rail_items["mine:all"].text(0))
        self.assertIn("4 assets", page.status_text())

    def test_type_filter_and_search_with_the_other_section(self):
        b = self.page().browser
        b.add_paths([str(self.files_dir)], mirror=False)
        b.rail.setCurrentItem(b.rail_items["mine:all"])
        b.type_seg.picked.emit("dem")
        self.assertEqual(self.titles(b), ["dem"])
        b.type_seg.picked.emit("all")
        b.search.setText("ball")
        self.assertEqual(self.titles(b), ["mesh"])
        b.search.setText("type:svg")
        self.assertEqual(self.titles(b), ["svg"])
        b.search.setText("torus")                       # a catalogue model, none of mine
        self.assertEqual(self.titles(b), [])
        self.assertFalse(b.a_empty.isHidden())
        self.assertFalse(b.also.isHidden())
        self.assertIn("the catalogue", b.also.text())
        b._go_other("__all__")
        self.assertEqual(b.section, "catalogue")
        self.assertGreater(b.proxy.rowCount(), 0)
        b.search.setText("ball")
        self.assertIn("My assets", b.also.text())
        b.search.setText("")

    def test_details_edit_name_tags_star_and_type(self):
        b = self.page().browser
        b.add_paths([self.files["dem"]])
        a = self.hub.lib.assets[0]
        self.assertTrue(b.select_asset(a.id))
        b.a_name.setText("Alps")
        b._name_edited()
        b.a_tags.setText("mountains, test")
        b._tags_edited()
        b.a_star.setChecked(True)
        b.a_notes.setPlainText("north face")
        b._notes_edited()
        self.assertEqual((a.title, a.tags, a.favourite, a.notes), ("Alps", ["mountains", "test"], True, "north face"))
        b.rail.setCurrentItem(b.rail_items["mine:fav"])
        self.assertEqual(self.titles(b), ["dem"])
        b.rail.setCurrentItem(b.rail_items["mine:all"])
        b.select_asset(a.id)
        self.assertEqual([b.a_kind.itemData(i) for i in range(b.a_kind.count())], ["image", "dem"])
        b.a_kind.setCurrentIndex(0)
        b._kind_picked(0)
        self.assertEqual((a.kind, a.kind_auto), ("image", False))
        self.hub.save_now()
        self.assertIn("Alps", self.hub.lib.file.read_text(encoding="utf-8"))

    def test_missing_files_are_flagged_and_located_with_those_that_moved(self):
        b = self.page().browser
        b.add_paths([str(self.files_dir)], mirror=False)
        moved = self.tmp / f"moved_{self.files_dir.name}"
        shutil.move(str(self.files_dir), str(moved))
        self.win.library_page.shown()                     # back on the tab: the files are looked at again
        self.assertEqual(len(self.hub.missing()), 4)
        self.assertFalse(b.rail_items["mine:missing"].isHidden())
        b.rail.setCurrentItem(b.rail_items["mine:missing"])
        self.assertEqual(len(self.titles(b)), 4)
        mesh = next(a for a in self.hub.lib.assets if a.kind == "mesh")
        b.a_grid.clearSelection()
        b.select_asset(mesh.id)
        self.assertFalse(b.b_locate.isHidden())
        b.use()                                           # a missing file is not used: Locate… first
        self.assertIn("Locate", b.status.text())
        with mock.patch("atlas_toolkit.ui.library.browser.QFileDialog.getOpenFileName",
                        return_value=(str(moved / "models" / "ball.stl"), "")):
            b.locate_selected()
        self.assertEqual(self.hub.missing(), [])
        self.assertTrue(all(Path(a.path).is_relative_to(moved) for a in self.hub.lib.assets))

    def test_relinking_moves_the_open_tools_files_too(self):
        b = self.page().browser
        b.add_paths([self.files["mesh"]])
        tool = self.win.open_tool("contour-lines", [str(self.files["mesh"])])
        self.assertTrue(tool.rows)
        new = self.tmp / f"elsewhere_{self.files_dir.name}.stl"
        shutil.copy(self.files["mesh"], new)
        self.hub.relink(self.hub.lib.assets[0], new)
        self.assertIn(str(Path(new).resolve()), [str(Path(k).resolve()) for k in tool.rows])

    def test_removing_asks_and_keeps_the_files(self):
        b = self.page().browser
        b.add_paths([str(self.files_dir)], mirror=False)
        b.rail.setCurrentItem(b.rail_items["mine:all"])
        b.a_grid.selectAll()
        from PySide6.QtWidgets import QMessageBox
        with mock.patch.object(QMessageBox, "exec", return_value=0), \
                mock.patch.object(QMessageBox, "clickedButton", return_value=None):
            b.remove_assets()                               # cancelled
        self.assertEqual(len(self.hub.lib.assets), 4)
        with mock.patch.object(QMessageBox, "exec", return_value=0), \
                mock.patch.object(QMessageBox, "clickedButton",
                                  lambda box: next(x for x in box.buttons() if x.text() == "Remove")):
            b.remove_assets()
        self.assertEqual(self.hub.lib.assets, [])
        for k in ("dem", "mesh", "image", "svg"):
            self.assertTrue(Path(self.files[k]).is_file(), k)

    def test_the_picker_shows_what_the_caller_takes(self):
        self.hub.add([str(self.files_dir)])
        from atlas_toolkit.ui.library import LibraryDialog
        reg = self.ctx.registry
        d = LibraryDialog(self.ctx, accept=reg.get("raster-dem-to-mesh").inputs)
        self.addCleanup(d.deleteLater)
        b = d.browser
        self.assertEqual(b.section, "mine")
        self.assertTrue(b.rail_items["head:catalogue"].isHidden())  # the catalogue has no DEMs
        self.assertEqual(self.titles(b), ["dem"])
        b.type_seg.picked.emit("all")
        self.assertEqual(self.titles(b), ["dem", "image"])        # a PNG is fine for it too; an SVG is not
        b.type_seg.picked.emit("dem")
        b.a_grid.setCurrentIndex(b.a_proxy.index(0, 0))
        b.use()
        self.assertEqual(d.paths, [str(self.files["dem"])])
        self.assertTrue(self.hub.lib.recent())
        d3 = LibraryDialog(self.ctx, accept=reg.get("contour-lines").inputs)
        self.addCleanup(d3.deleteLater)
        self.assertFalse(d3.browser.rail_items["__all__"].isHidden())   # 3D: both sections
        d3.browser.rail.setCurrentItem(d3.browser.rail_items["mine:all"])
        self.assertEqual(self.titles(d3.browser), ["mesh"])

    def test_picked_files_reach_a_tool_a_file_setting_and_the_workflow(self):
        path = str(self.files["image"])
        page = self.win.open_tool("image-to-mesh")
        self.assertIsNotNone(page.btn_catalogue)
        with mock.patch("atlas_toolkit.ui.library.pick_assets", return_value=[path]):
            page.pick_catalogue()
        self.assertIn(str(Path(path).resolve()), [str(Path(k).resolve()) for k in page.rows])
        wf = self.win.open_workflow()
        with mock.patch("atlas_toolkit.ui.library.pick_assets", return_value=[str(self.files["mesh"])]) as pick:
            wf.pick_catalogue()
        self.assertTrue(pick.called)
        from atlas_toolkit.ui.widgets.common import QToolButton
        fusion = self.win.open_tool("mesh-fusion")
        tips = [w.toolTip() for w in fusion.form.findChildren(QToolButton)]
        self.assertTrue(any("Library" in t for t in tips))

    def test_open_in_lists_the_tools_for_the_type_first(self):
        from atlas_toolkit.ui.home import tools_for
        reg = self.ctx.registry
        first = tools_for(reg, [str(self.files["dem"])], {"dem"})[0]
        self.assertEqual(first.id, "raster-dem-to-mesh")
        self.assertEqual(tools_for(reg, [str(self.files["image"])], {"image"})[-1].id, "raster-dem-to-mesh")
        b = self.page().browser
        from PySide6.QtWidgets import QMenu
        m = QMenu()
        b.fill_open_menu(m, [str(self.files["mesh"])])
        texts = [a.text() for a in m.actions()]
        self.assertTrue(any("Contour Lines" in t for t in texts))
        self.assertIn("Add to the workflow's files", texts)

    def test_a_tools_output_goes_to_the_library(self):
        page = self.win.open_tool("contour-lines")
        out = self.tmp / f"out_{self.files_dir.name}.svg"
        shutil.copy(self.files["svg"], out)
        page._to_library([str(out)], "output:contour-lines")
        a = self.hub.lib.by_path(out)
        self.assertIsNotNone(a)
        self.assertEqual((a.kind, a.made_with), ("svg", "contour-lines"))

    def select(self, b, assets):
        from PySide6.QtCore import QItemSelectionModel, QModelIndex
        b.a_grid.clearSelection()
        for a in assets:
            r = b.a_model.row_of(a.id)
            idx = b.a_proxy.mapFromSource(b.a_model.index(r)) if r >= 0 else QModelIndex()
            self.assertTrue(idx.isValid(), a.title)
            b.a_grid.selectionModel().select(idx, QItemSelectionModel.Select)

    def test_the_two_sections_fold_and_stay_folded(self):
        b = self.page().browser
        cat, mine = b.rail_items["head:catalogue"], b.rail_items["head:mine"]
        self.assertTrue(cat.isExpanded() and mine.isExpanded())
        b.rail.itemClicked.emit(cat, 0)                       # a click on the heading folds it
        self.assertFalse(cat.isExpanded())
        b.rail.itemClicked.emit(cat, 0)
        self.assertTrue(cat.isExpanded())
        b.rail.itemClicked.emit(mine, 0)
        b.save_state()
        from atlas_toolkit.ui.library.browser import LibraryBrowser
        again = LibraryBrowser(self.ctx, "page", state_key="library_view")
        self.addCleanup(again.deleteLater)
        self.assertFalse(again.rail_items["head:mine"].isExpanded())
        self.assertTrue(again.rail_items["head:catalogue"].isExpanded())
        b.rail.itemClicked.emit(mine, 0)
        b.save_state()

    def test_library_folders_from_the_rail(self):
        b = self.page().browser
        b.add_paths([str(self.files_dir)], mirror=False)
        b.rail.setCurrentItem(b.rail_items["mine:new-folder"])         # the row that makes a folder
        self.wait(lambda: self.hub.lib.folders)
        f = self.hub.lib.folders[0]
        it = b.rail_items[f"mine:folder:{f.id}"]
        self.assertIs(it.parent(), b.rail_items["mine:all"])
        it.setText(0, "Terrain")                                        # typed in the rail
        self.assertEqual(f.name, "Terrain")
        sub = b.new_folder(f.id, "Alps", edit=False)
        self.assertIs(b.rail_items[f"mine:folder:{sub.id}"].parent(), b.rail_items[f"mine:folder:{f.id}"])
        # cards dragged onto a folder
        dem = next(a for a in self.hub.lib.assets if a.kind == "dem")
        mesh = next(a for a in self.hub.lib.assets if a.kind == "mesh")
        md = b.a_model.mimeData([b.a_model.index(b.a_model.row_of(dem.id))])
        self.assertTrue(b.rail.drop(md, sub.id))
        self.assertEqual(dem.folder_id, sub.id)
        b.move_assets([mesh.id], f.id)
        b.rail.setCurrentItem(b.rail_items[f"mine:folder:{f.id}"])
        self.assertEqual(self.titles(b), ["dem", "mesh"])               # the folder and its subfolder
        self.assertEqual(b.cat_title.text(), "Terrain")
        b.rail.setCurrentItem(b.rail_items[f"mine:folder:{sub.id}"])
        self.assertEqual(self.titles(b), ["dem"])
        # files dropped from disk land in the folder they are dropped on
        extra = self.tmp / f"extra_{self.files_dir.name}.svg"
        shutil.copy(self.files["svg"], extra)
        from PySide6.QtCore import QMimeData, QUrl
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(str(extra))])
        b.rail.drop(md, sub.id)
        self.assertEqual(self.hub.lib.by_path(extra).folder_id, sub.id)
        # a folder dragged onto the top level, never into itself
        from atlas_toolkit.ui.library.rail import FOLDER_MIME
        md = QMimeData()
        md.setData(FOLDER_MIME, f.id.encode())
        b.rail.drop(md, sub.id)
        self.assertEqual(self.hub.lib.get_folder(f.id).parent, "")
        md = QMimeData()
        md.setData(FOLDER_MIME, sub.id.encode())
        b.rail.drop(md, "")
        self.assertIs(b.rail_items[f"mine:folder:{sub.id}"].parent(), b.rail_items["mine:all"])
        # deleting a folder asks, then takes what it holds out of the Library (not off the disk)
        from PySide6.QtWidgets import QMessageBox
        with mock.patch.object(QMessageBox, "exec", return_value=0), \
                mock.patch.object(QMessageBox, "clickedButton",
                                  lambda box: next(x for x in box.buttons() if x.text() == "Remove folder")):
            self.assertTrue(b.delete_folder(sub.id))
        self.assertIsNone(self.hub.lib.by_path(extra))
        self.assertIsNone(self.hub.lib.get(dem.id))
        self.assertTrue(extra.is_file() and Path(self.files["dem"]).is_file())
        self.assertNotIn(f"mine:folder:{sub.id}", b.rail_items)
        self.hub.delete_folder(f.id)

    def test_adding_goes_into_the_folder_shown_and_asks_about_disk_folders(self):
        b = self.page().browser
        f = b.new_folder("", "Inbox", edit=False)
        b.rail.setCurrentItem(b.rail_items[f"mine:folder:{f.id}"])
        b.add_paths([self.files["mesh"]])
        self.assertEqual(self.hub.lib.by_path(self.files["mesh"]).folder_id, f.id)
        from atlas_toolkit.ui.library.browser import LibraryBrowser
        with mock.patch.object(LibraryBrowser, "_ask_mirror", return_value=True) as ask:
            b.add_paths([str(self.files_dir)])
        self.assertTrue(ask.called)
        dem = self.hub.lib.by_path(self.files["dem"])
        self.assertEqual(self.hub.lib.folder_path(dem.folder_id), f"Inbox / {self.files_dir.name} / terrain")
        with mock.patch.object(LibraryBrowser, "_ask_mirror", return_value=None):    # Cancel adds nothing
            n = len(self.hub.lib.assets)
            self.assertIsNone(b.add_paths([str(self.files_dir.parent)]))
            self.assertEqual(len(self.hub.lib.assets), n)
        self.hub.delete_folder(f.id)

    def test_several_chosen_share_their_tags_and_a_note(self):
        b = self.page().browser
        b.add_paths([str(self.files_dir)], mirror=False)
        b.rail.setCurrentItem(b.rail_items["mine:all"])
        mesh = next(a for a in self.hub.lib.assets if a.kind == "mesh")
        svg = next(a for a in self.hub.lib.assets if a.kind == "svg")
        self.hub.update(mesh.id, tags=["plot", "round"], notes="mine")
        self.hub.update(svg.id, tags=["Plot", "lines"])
        self.select(b, [mesh, svg])
        self.assertFalse(b.a_name.isEnabled() or b.a_kind.isEnabled())   # one asset's own
        self.assertTrue(b.a_tags.isEnabled())
        self.assertEqual(b.a_tags.text(), "plot")                         # what both have
        self.assertFalse(b.a_some.isHidden())
        self.assertIn("lines", b.a_some.text())
        self.assertIn("round", b.a_some.text())
        b.a_tags.setText("plot, test")                                    # added for both
        b._tags_edited()
        self.assertEqual((mesh.tags, svg.tags), (["plot", "round", "test"], ["Plot", "lines", "test"]))
        b.a_tags.setText("test")                                          # plot deleted from both
        b._tags_edited()
        self.assertEqual((mesh.tags, svg.tags), (["round", "test"], ["lines", "test"]))
        i = next(i for i, (t, _c) in enumerate(b._some) if t == "round")
        b._some_tag(f"all:{i}")                                           # + all
        self.assertIn("round", svg.tags)
        i = next(i for i, (t, _c) in enumerate(b._some) if t == "lines")
        b._some_tag(f"none:{i}")                                          # × none
        self.assertNotIn("lines", svg.tags)
        self.assertFalse(b.b_note.isHidden())
        b.a_notes.setPlainText("for the A3 plotter")
        b.b_note.click()
        self.assertEqual((mesh.notes, svg.notes), ("mine\nfor the A3 plotter", "for the A3 plotter"))
        self.select(b, [mesh])                                            # one again: everything editable
        self.assertTrue(b.a_name.isEnabled())
        self.assertTrue(b.b_note.isHidden() and b.a_some.isHidden())

    def answer(self, text):
        """Stand in for the user: press the button called `text` (None: Cancel) in the next question asked."""
        from PySide6.QtWidgets import QMessageBox
        pick = (lambda box: next(x for x in box.buttons() if x.text() == text)) if text else (lambda box: None)
        return mock.patch.multiple(QMessageBox, exec=mock.Mock(return_value=0), clickedButton=pick)

    def test_the_views_are_never_removed(self):
        b = self.page().browser
        b.add_paths([str(self.files_dir)], mirror=False)
        n = len(self.hub.lib.assets)
        mesh = next(a for a in self.hub.lib.assets if a.kind == "mesh")
        self.hub.update(mesh.id, favourite=True)
        self.hub.used([mesh.id])
        self.assertTrue(b.selected_assets())                         # what was just added is chosen…
        b.rail.itemClicked.emit(b.rail.currentItem(), 0)             # …until its row in the rail is clicked
        self.assertEqual(b.selected_assets(), [])
        for key in ("mine:all", "mine:fav", "mine:recent"):
            b.rail.setCurrentItem(b.rail_items[key])
            self.assertEqual(b.selected_assets(), [], key)           # choosing a view chooses no card
            self.assertFalse(b.b_forget.isEnabled(), key)            # so there is nothing to remove
            with self.answer("Remove"):
                b.remove_chosen()                                    # the button's own action does nothing
                b.remove_current_folder()                            # nor does Del in the rail
            self.assertEqual(len(self.hub.lib.assets), n, key)
        self.assertIn("views of the Library", b.status.text())
        # cards chosen in a view: the button is theirs again
        self.select(b, [mesh])
        self.assertTrue(b.b_forget.isEnabled())
        self.assertEqual(b.b_forget.text(), "Remove from Library")
        with self.answer(None):                                      # Cancel keeps it
            b.remove_chosen()
        self.assertIsNotNone(self.hub.lib.get(mesh.id))

    def test_remove_from_library_takes_the_folder_chosen_after_asking(self):
        b = self.page().browser
        top = b.new_folder("", "Projects", edit=False)
        one = b.new_folder(top.id, "project-one", edit=False)
        empty = b.new_folder(top.id, "empty", edit=False)
        b.add_paths([str(self.files_dir)], folder=one.id, mirror=False)
        keep = next(a for a in self.hub.lib.assets if a.kind == "svg")
        b.move_assets([keep.id], top.id)
        b.rail.setCurrentItem(b.rail_items[f"mine:folder:{one.id}"])
        b.rail.itemClicked.emit(b.rail.currentItem(), 0)
        self.assertEqual(b.selected_assets(), [])
        self.assertTrue(b.b_forget.isEnabled())
        self.assertEqual(b.b_forget.text(), "Remove folder from Library…")
        self.assertEqual(b.a_name.text(), "project-one")
        b.a_name.setText("project-1")                                # the name field renames the folder
        b._name_edited()
        self.assertEqual(self.hub.lib.get_folder(one.id).name, "project-1")
        with self.answer(None):                                      # Cancel: nothing goes
            self.assertFalse(b.remove_current_folder())
        self.assertIsNotNone(self.hub.lib.get_folder(one.id))
        # cards chosen inside the folder: the button removes those cards, not the folder
        dem = next(a for a in self.hub.lib.assets if a.kind == "dem")
        self.select(b, [dem])
        self.assertEqual(b.b_forget.text(), "Remove from Library")
        with self.answer("Remove"):
            b.remove_chosen()
        self.assertIsNone(self.hub.lib.get(dem.id))
        self.assertIsNotNone(self.hub.lib.get_folder(one.id))
        # no card chosen: the folder, after asking; it lands on the folder that held it
        b.a_grid.clearSelection()
        inside = [a.id for a in self.hub.lib.assets_in(one.id)]
        self.assertTrue(inside)
        with self.answer("Remove folder"):
            b.remove_chosen()
        self.assertIsNone(self.hub.lib.get_folder(one.id))
        self.assertTrue(all(self.hub.lib.get(i) is None for i in inside))
        self.assertTrue(all(Path(self.files[k]).is_file() for k in ("mesh", "image", "dem")))   # disk untouched
        self.assertEqual(b.current_folder_id(), top.id)
        self.assertIsNotNone(self.hub.lib.get(keep.id))              # the parent's own assets stay
        # an empty folder still asks; Del in the rail does the same
        b.rail.setCurrentItem(b.rail_items[f"mine:folder:{empty.id}"])
        self.assertIn("empty", b.a_empty.text())
        with self.answer("Remove folder"):
            b.remove_current_folder()
        self.assertIsNone(self.hub.lib.get_folder(empty.id))
        self.hub.delete_folder(top.id)

    def test_setup_storage_shows_my_assets(self):
        self.hub.add([self.files["mesh"]])
        from atlas_toolkit.ui.setup import SetupDialog
        s = SetupDialog(self.ctx)
        self.addCleanup(s.deleteLater)
        self.assertIn("1 asset", s.lib_size.text())
        s.clear_library_pictures()


if __name__ == "__main__":
    unittest.main()
