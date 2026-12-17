"""
Atlas projects in the app (ui/project.py), offscreen: a session saved and opened again (tools, files, each file's
own values, output settings, the workflow), New, the unsaved mark, missing files (the dialog, Missing rows that do
not run, Locate, a missing file setting), the shortcuts, drops, recent projects and the recovery offer. Everything
is written to temporary folders.
"""
import _isolate  # first: settings and caches stay in a temporary folder
import os
import shutil
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SHAPE_SVG = """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="100mm" viewBox="0 0 100 100">
  <rect x="10" y="10" width="50" height="50" style="fill:none;stroke:#000"/>
</svg>
"""


def PJ_state(wf, batch=()):
    from atlas_toolkit.core import project as PJ
    return PJ.WorkflowState(wf.to_dict(), "", list(batch))


def PJ_statuses(session):
    """The project's paths as the session holds them now, found or not."""
    from atlas_toolkit.core import project as PJ
    return PJ.locate(session.capture(), None, session.reg)


class ProjectGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="atlas_project_gui_"))
        cls.leave_home = _isolate.fresh_home()
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        from atlas_toolkit.core.history import History
        from atlas_toolkit.core.registry import registry
        from atlas_toolkit.core.settings import AppSettings
        from atlas_toolkit.ui.bridge import JobBridge
        from atlas_toolkit.ui.context import AppContext
        from atlas_toolkit.ui.shell import MainWindow
        from atlas_toolkit.ui.theme import load_fonts
        load_fonts()
        cls.ctx = AppContext(registry(), AppSettings(cls.tmp / "cfg"), JobBridge(), History(cls.tmp / "h.jsonl"))
        cls.win = MainWindow(cls.ctx)
        cls.win.quiet_close = True

    @classmethod
    def tearDownClass(cls):
        cls.win.close()
        cls.ctx.bridge.shutdown()
        cls.leave_home()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.session = self.win.session
        self.session.new(ask=False)
        self.settle()

    def wait(self, cond, timeout=180.0):
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            self.app.processEvents()
            if cond():
                return
            time.sleep(0.02)
        self.fail("timed out")

    def settle(self, ms=0.6):
        """Let the debounced checks run (settings, the unsaved mark). Every change, a late page update too, restarts the
        unsaved check, so on a busy machine it can still be due after the fixed time: wait until it has run."""
        t0 = time.monotonic()
        while (took := time.monotonic() - t0) < ms or (self.session.check_timer.isActive() and took < 30):
            self.app.processEvents()
            time.sleep(0.02)

    def folder(self, name: str) -> Path:
        d = self.tmp / name
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        return d

    def idle(self):
        return all(p.idle() for p in self.win.pages.values()) and self.win.workflows.idle()

    def build_session(self, d: Path):
        """Two tools with files, a file with its own plane, output settings, a file setting, and a workflow."""
        from atlas_toolkit.core import samples
        from atlas_toolkit.core import workflow as W
        from atlas_toolkit.core.project import WorkflowState
        (d / "in" / "sub").mkdir(parents=True)
        a = samples.svg(d / "in", "a.svg")
        b = samples.svg(d / "in" / "sub", "b.svg")
        shape = d / "shapes" / "shape.svg"
        shape.parent.mkdir(parents=True)
        shape.write_text(SHAPE_SVG, encoding="utf-8")
        mesh = samples.mesh(d / "in", "m.stl")
        cutter = self.win.open_tool("svg-shape-cutter", [str(a), str(b)])
        cutter.set_values(cutter.tool.values({**cutter.values(), "shape_source": "file", "shape_file": str(shape)}))
        cutter.out_dir = str(d / "out")
        cutter.out_folder.setChecked(True)
        cutter.name_edit.setText("cut-{stem}")
        cutter._output_changed()
        mirror = self.win.open_tool("mesh-mirror", [str(mesh)])
        self.wait(self.idle)
        mirror.set_values(mirror.tool.values({**mirror.values(), "rotation": (0.0, 45.0, 0.0)}))
        wf = W.Workflow(name="Clean")
        src = wf.add(W.input_node("svg"))
        clean = wf.add(W.tool_node(self.ctx.registry.get("svg-overlap-cleaner")))
        wf.connect(src.id, clean.id)
        self.win.workflows.restore_session(WorkflowState(wf.to_dict(), "", [str(a)]))
        self.wait(self.idle)
        self.settle()
        return a.resolve(), b.resolve(), shape, mesh.resolve()

    # ------------------------------------------------------------------ round trip
    def test_save_new_and_open_bring_the_session_back(self):
        d = self.folder("round")
        a, b, shape, mesh = self.build_session(d)
        self.assertTrue(self.session.dirty)
        self.assertIn("*", self.win.windowTitle())
        path = d / "show.atlasproject"
        self.assertTrue(self.session._write(path))
        self.assertFalse(self.session.dirty)
        self.assertEqual(self.win.windowTitle(), "show — Atlas Toolkit")

        self.assertTrue(self.session.new(ask=False))
        self.settle()
        self.assertEqual(self.win.page("svg-shape-cutter").rows, {})
        self.assertEqual(self.win.page("mesh-mirror").rows, {})
        self.assertEqual(self.win.workflows.wf.nodes, {})
        self.assertFalse(self.session.dirty)

        self.assertTrue(self.session.open(path, ask=False))
        self.wait(self.idle)
        self.settle()
        cutter = self.win.page("svg-shape-cutter")
        self.assertEqual(list(cutter.rows), [str(a), str(b)])
        self.assertEqual(cutter.values()["shape_file"], str(shape))
        self.assertTrue(cutter.out_folder.isChecked())
        self.assertEqual(cutter.out_dir, str(d / "out"))
        self.assertEqual(cutter.name_template(), "cut-{stem}")
        mirror = self.win.page("mesh-mirror")
        self.assertEqual(tuple(mirror.values_for(str(mesh))["rotation"]), (0.0, 45.0, 0.0))
        self.assertEqual([n.type for n in self.win.workflows.wf.nodes.values()], ["input", "tool"])
        # the workflow keeps the file as it was given (a short 8.3 name on CI's temporary folder), a and the
        # tool rows are resolved: the same file
        self.assertEqual([str(Path(f).resolve()) for f in self.win.workflows.files], [str(a)])
        self.assertFalse(self.session.dirty, "a project that was just opened has nothing to save")
        self.assertEqual(set(self.session.members), {"svg-shape-cutter", "mesh-mirror"})
        recent = [Path(r["path"]) for r in self.session.recent() if not r["pinned"]]
        self.assertEqual(recent[0], path)

        cutter.set_values({**cutter.values(), "shape_file": ""})
        self.settle()
        self.assertTrue(self.session.dirty)

    def test_a_tool_not_in_the_project_loses_its_files(self):
        from atlas_toolkit.core import samples
        d = self.folder("replace")
        src = samples.svg(d, "x.svg")
        path = d / "empty.atlasproject"
        self.assertTrue(self.session._write(path))
        page = self.win.open_tool("svg-overlap-cleaner", [str(src)])
        self.wait(self.idle)
        self.assertTrue(page.rows)
        self.assertTrue(self.session.open(path, ask=False))
        self.assertEqual(page.rows, {})

    # ------------------------------------------------------------------ which tools are in the project
    def test_opening_a_tool_adds_nothing(self):
        cleaner = self.win.open_tool("svg-overlap-cleaner")
        self.win.open_tool("svg-shape-cutter")
        cleaner.out_dir = str(self.tmp / "remembered")              # remembered, but Output is "next to each file"
        cleaner.out_next.setChecked(True)
        cleaner._output_changed()
        self.settle()
        self.assertEqual(self.session.members, [])
        self.assertFalse(self.session.dirty)
        pr = self.session.capture()
        self.assertEqual(pr.tools, [])
        self.assertEqual(PJ_statuses(self.session), [])
        self.win.show_project()
        self.win.project_page.fill_contents()
        self.assertIn("Nothing yet", self.win.project_page.contents.topLevelItem(0).text(0))

    def test_no_tool_joins_by_being_opened(self):
        for tool in self.ctx.registry.ordered():
            self.win.open_tool(tool.id)
            self.settle(0.15)
        self.settle(1.0)
        self.assertEqual(self.session.members, [])
        self.assertFalse(self.session.dirty)

    def test_a_change_joins_and_undoing_it_leaves(self):
        page = self.win.open_tool("svg-overlap-cleaner")
        self.settle()
        before = page.values()
        key, value = self.changed_setting(page)
        page.set_values({**before, key: value})
        self.settle()
        self.assertEqual(self.session.members, ["svg-overlap-cleaner"])
        self.assertTrue(self.session.dirty)
        page.set_values(before)                                      # back to how it was: it leaves by itself
        self.settle()
        self.assertEqual(self.session.members, [])
        self.assertFalse(self.session.dirty)

    def test_files_join_and_an_emptied_list_leaves(self):
        from atlas_toolkit.core import samples
        d = self.folder("join")
        page = self.win.open_tool("svg-overlap-cleaner", [str(samples.svg(d, "j.svg"))])
        self.wait(self.idle)
        self.assertEqual(self.session.members, ["svg-overlap-cleaner"])
        page.clear()
        self.settle()
        self.assertEqual(self.session.members, [])

    def test_output_folders_count_only_when_in_use_and_list_apart(self):
        from atlas_toolkit.core import samples
        d = self.folder("outdir")
        page = self.win.open_tool("svg-overlap-cleaner", [str(samples.svg(d, "o.svg"))])
        self.wait(self.idle)
        page.out_dir = str(d / "plots")
        page.out_folder.setChecked(True)
        page._output_changed()
        statuses = PJ_statuses(self.session)
        self.assertEqual([(s.name, s.folder, s.missing) for s in statuses], [("o.svg", False, False),
                                                                            ("plots", True, True)])
        self.win.show_project()
        pp = self.win.project_page
        pp.fill_contents()
        rows = [(pp.files.topLevelItem(i).text(0), pp.files.topLevelItem(i).text(1))
                for i in range(pp.files.topLevelItemCount())]
        self.assertEqual(rows, [("found", "o.svg"), ("", "OUTPUT FOLDERS"), ("will be made", "plots")])
        self.assertFalse(pp.btn_find.isEnabled())                    # a folder to be made is not a missing file
        page.out_next.setChecked(True)
        page._output_changed()
        self.assertEqual([s.name for s in PJ_statuses(self.session)], ["o.svg"])

    def test_remove_from_project_by_hand(self):
        from atlas_toolkit.core import samples
        d = self.folder("remove")
        page = self.win.open_tool("svg-overlap-cleaner", [str(samples.svg(d, "r.svg"))])
        self.wait(self.idle)
        key, value = self.changed_setting(page)
        page.set_values({**page.values(), key: value})
        self.settle()
        self.assertIn("svg-overlap-cleaner", self.session.members)
        self.win.project_page.remove_tool("svg-overlap-cleaner", ask=False)
        self.settle()
        self.assertEqual(page.rows, {})
        self.assertEqual(self.session.members, [])
        self.assertEqual(page.values()[key], value)                  # it keeps its settings as the tool's last
        page.set_values({**page.values(), key: self.changed_setting(page)[1]})
        self.settle()
        self.assertEqual(self.session.members, ["svg-overlap-cleaner"])   # a new change joins again

    def test_a_projects_own_tools_stay_until_removed(self):
        from atlas_toolkit.core import samples
        d = self.folder("stay")
        page = self.win.open_tool("svg-overlap-cleaner", [str(samples.svg(d, "s.svg"))])
        self.wait(self.idle)
        path = d / "stay.atlasproject"
        self.session._write(path)
        self.session.new(ask=False)
        self.assertTrue(self.session.open(path, ask=False))
        self.wait(self.idle)
        page.clear()
        self.settle()
        self.assertEqual(self.session.members, ["svg-overlap-cleaner"])   # saved in the project: it stays
        self.win.open_tool("svg-shape-cutter")                       # looking at another tool adds nothing
        self.settle()
        self.assertEqual(self.session.members, ["svg-overlap-cleaner"])
        self.session.remove_tool("svg-overlap-cleaner")
        self.assertEqual(self.session.members, [])

    def test_a_page_lent_to_a_workflow_step_keeps_its_place(self):
        page = self.win.open_tool("svg-overlap-cleaner")
        self.settle()
        self.assertEqual(self.session.members, [])
        key, value = self.changed_setting(page)
        page.borrowed = {"key": "x"}                                 # what Aim in tool sets while it is lent
        try:
            page.form.set_values({key: value})
            self.assertEqual(self.session.members, [])
        finally:
            page.borrowed = None
            page.form.set_values({key: self.ctx.tool_settings(page.tool).values()[key]})

    def changed_setting(self, page):
        """A setting of the page and another valid value for it."""
        from atlas_toolkit.core.params import Bool, Choice
        values = page.values()
        for p in page.tool.param_list:
            if isinstance(p, Bool):
                return p.key, not values[p.key]
            if isinstance(p, Choice) and len(p.pairs()) > 1:
                other = next(k for k, _ in p.pairs() if k != values[p.key])
                return p.key, other
        self.fail("no setting to change")

    # ------------------------------------------------------------------ missing files
    def test_missing_files_open_as_missing_rows_that_do_not_run(self):
        d = self.folder("missing")
        a, b, shape, mesh = self.build_session(d)
        path = d / "show.atlasproject"
        self.session._write(path)
        self.session.new(ask=False)
        b.unlink()
        shape.unlink()
        seen = {}

        def none_found(gone, sizes):
            seen["names"] = sorted(s.name for s in gone)
            return {}
        with unittest.mock.patch.object(self.session, "resolve_missing", side_effect=none_found):
            self.assertTrue(self.session.open(path, ask=False))
        self.wait(self.idle)
        self.assertEqual(seen["names"], ["b.svg", "shape.svg"])
        cutter = self.win.page("svg-shape-cutter")
        self.assertTrue(cutter.rows[str(b)].missing)
        self.assertEqual(cutter.missing_keys(), [str(b)])
        self.assertNotIn(str(b), cutter.runnable())
        self.assertEqual(cutter.missing_refs(), ["Shape file"])
        cutter._update_controls()
        self.assertFalse(cutter.btn_run.isEnabled())
        self.assertIn("missing", cutter.btn_run.toolTip())
        self.assertEqual(cutter.queue.topLevelItem(1).text(1), "Missing")
        self.assertTrue(self.session._relinked is False)

        # the file setting chosen again: Run comes back, for the files that are there
        again = d / "shapes" / "shape-again.svg"
        again.write_text(SHAPE_SVG, encoding="utf-8")
        cutter.set_values({**cutter.values(), "shape_file": str(again)})
        self.wait(lambda: cutter.runnable() == [str(a)] and not cutter.missing_refs() and cutter.btn_run.isEnabled())
        self.assertTrue(cutter.btn_run.isEnabled())
        self.assertIn("left out", cutter.btn_run.toolTip())

        # Locate: the row points at the moved file, in its place, and is read
        moved = d / "moved" / "b.svg"
        moved.parent.mkdir()
        shutil.copy(a, moved)
        self.assertTrue(cutter.locate_row(str(b), str(moved)))
        self.assertEqual(list(cutter.rows), [str(a), str(moved.resolve())])
        self.assertFalse(cutter.rows[str(moved.resolve())].missing)
        self.wait(lambda: len(cutter.runnable()) == 2)

    def test_the_dialog_finds_files_that_moved_together(self):
        from atlas_toolkit.ui.project_files import MissingFilesDialog
        d = self.folder("moved")
        a, b, shape, mesh = self.build_session(d)
        path = d / "show.atlasproject"
        self.session._write(path)
        self.session.new(ask=False)
        shutil.move(str(d / "in"), str(d / "elsewhere"))         # the inputs moved; the project did not
        from atlas_toolkit.core import project as PJ
        pr = PJ.read(path)
        gone = PJ.missing(PJ.locate(pr, path, self.ctx.registry))
        self.assertEqual(sorted(s.name for s in gone), ["a.svg", "b.svg", "m.stl"])
        dlg = MissingFilesDialog(self.win, gone, {k: e.size for k, e in pr.files.items()}, self.ctx.theme)
        self.addCleanup(dlg.close)
        self.assertEqual(dlg.btn_ok.text(), "Open without them")
        n = dlg.locate(str(a), str(d / "elsewhere" / "a.svg"))
        self.assertEqual(n, 3)                                    # the other two moved the same way
        self.assertEqual(dlg.remaining(), [])
        self.assertEqual(dlg.btn_ok.text(), "Open")
        dlg2 = MissingFilesDialog(self.win, gone, {k: e.size for k, e in pr.files.items()}, self.ctx.theme)
        self.addCleanup(dlg2.close)
        self.assertEqual(dlg2.search(d / "elsewhere"), 3)

        with unittest.mock.patch.object(self.session, "resolve_missing", return_value=dict(dlg.mapping)):
            self.assertTrue(self.session.open(path, ask=False))
        self.wait(self.idle)
        cutter = self.win.page("svg-shape-cutter")
        self.assertEqual(cutter.missing_keys(), [])
        self.assertTrue(all(Path(k).is_file() for k in cutter.rows))
        self.assertTrue(self.session.dirty, "found files are new paths to save")

    def test_cancelling_the_dialog_keeps_the_session(self):
        d = self.folder("cancel")
        a, b, shape, mesh = self.build_session(d)
        path = d / "show.atlasproject"
        self.session._write(path)
        cutter = self.win.page("svg-shape-cutter")
        cutter.remove_selected()
        before = list(cutter.rows)
        b.unlink()
        with unittest.mock.patch.object(self.session, "resolve_missing", return_value=None):
            self.assertFalse(self.session.open(path, ask=False))
        self.assertEqual(list(cutter.rows), before)

    def test_a_missing_workflow_file_is_not_run(self):
        from atlas_toolkit.core import project as PJ
        from atlas_toolkit.core import samples
        from atlas_toolkit.core import workflow as W
        d = self.folder("flow")
        a = samples.svg(d, "a.svg")
        gone = str(d / "gone.svg")
        wf = W.Workflow(name="Clean")
        src = wf.add(W.input_node("svg"))
        clean = wf.add(W.tool_node(self.ctx.registry.get("svg-overlap-cleaner")))
        wf.connect(src.id, clean.id)
        page = self.win.workflows
        page.restore_session(PJ.WorkflowState(wf.to_dict(), "", [str(a), gone]), {gone})
        self.assertEqual(page.queue.topLevelItem(1).text(1), "Missing")
        self.assertEqual(page.run_files(), [str(a)])

    # ------------------------------------------------------------------ several workflows
    def clean_flow(self, name: str, out: Path | None = None):
        """An SVG input into the Overlap Cleaner (and a Save in `out`, when given)."""
        from atlas_toolkit.core import workflow as W
        wf = W.Workflow(name=name)
        src = wf.add(W.input_node("svg"))
        clean = wf.add(W.tool_node(self.ctx.registry.get("svg-overlap-cleaner")))
        wf.connect(src.id, clean.id)
        if out is not None:
            save = wf.add(W.save_node(where="folder", folder=str(out)))
            wf.connect(clean.id, save.id)
        return wf

    def test_the_next_start_opens_every_workflow(self):
        """A start with several workflows in the draft (the app's last session): they all come back, and the
        window, still being built, is not asked for its status line."""
        from atlas_toolkit.core.history import History
        from atlas_toolkit.core.settings import AppSettings
        from atlas_toolkit.ui.bridge import JobBridge
        from atlas_toolkit.ui.context import AppContext
        from atlas_toolkit.ui.shell import MainWindow
        page = self.win.workflows
        page.restore_session(PJ_state(self.clean_flow("Clean")))
        page.new_workflow()
        page.restore_session(PJ_state(self.clean_flow("Cut")))
        page._save_draft()
        ctx = AppContext(self.ctx.registry, AppSettings(self.tmp / "cfg2"), JobBridge(), History(self.tmp / "h2.jsonl"))
        win = MainWindow(ctx)
        try:
            self.assertEqual([x.name for x in win.workflows.docs], ["Clean", "Cut"])
            self.assertEqual(win.workflows.doc_index(), 1)
        finally:
            win.quiet_close = True
            win.close()
            ctx.bridge.shutdown()

    def test_several_workflows_are_saved_and_come_back(self):
        from atlas_toolkit.core import project as PJ
        from atlas_toolkit.core import samples
        from atlas_toolkit.core import workflow as W
        d = self.folder("multi")
        a, b = str(samples.svg(d, "a.svg").resolve()), str(samples.svg(d, "b.svg").resolve())
        page = self.win.workflows
        page.restore_session(PJ.WorkflowState(self.clean_flow("Clean").to_dict(), "", [a]))
        page.new_workflow()
        page.restore_session(PJ.WorkflowState(self.clean_flow("Cut").to_dict(), "", [b]))
        page.new_workflow()                                   # empty: opening a saved one takes its place
        lib = W.save(self.clean_flow("Saved"), d / "saved.atlasflow")
        self.assertTrue(page.open_path(lib))
        self.assertTrue(page.open_path(lib), "already open: shown, not added twice")
        page.new_workflow()                                   # empty: not part of the project
        self.assertEqual([x.name for x in page.docs], ["Clean", "Cut", "Saved", "Workflow"])
        page.show_doc(1)
        path = d / "multi.atlasproject"
        self.assertTrue(self.session._write(path))
        pr = PJ.read(path)
        self.assertEqual([w.workflow["name"] for w in pr.workflows], ["Clean", "Cut", "Saved"])
        self.assertEqual((pr.active_workflow, pr.workflows[0].batch, pr.workflows[1].batch), (1, [a], [b]))

        self.session.new(ask=False)
        self.assertEqual(len(page.docs), 1)
        self.assertTrue(page.docs[0].empty())
        self.assertTrue(self.session.open(path, ask=False))
        self.wait(self.idle)
        self.settle()
        self.assertEqual([x.name for x in page.docs], ["Clean", "Cut", "Saved"])
        self.assertEqual(page.doc_index(), 1, "the workflow shown when it was saved")
        self.assertEqual(list(page.files), [b])
        self.assertEqual(list(page.docs[0].rows), [a])
        self.assertEqual(page.doc_tabs.count(), 3)
        self.assertFalse(self.session.dirty)
        page.show_doc(0)
        self.settle()
        self.assertFalse(self.session.dirty, "showing another workflow is not a change")

    def test_removing_a_workflow_asks_first(self):
        from atlas_toolkit.core import project as PJ
        from atlas_toolkit.core import samples
        d = self.folder("remove-flow")
        a = str(samples.svg(d, "a.svg").resolve())
        page = self.win.workflows
        page.restore_session(PJ.WorkflowState(self.clean_flow("Clean").to_dict(), "", [a]))
        page.new_workflow()
        page.restore_session(PJ.WorkflowState(self.clean_flow("Cut").to_dict(), "", []))
        self.session._write(d / "p.atlasproject")
        pp = self.win.project_page
        pp.fill_contents()
        rows = [pp.contents.topLevelItem(i).data(0, 0x0100) for i in range(pp.contents.topLevelItemCount())]
        self.assertEqual(rows, ["workflow:0", "workflow:1"])
        ask = "atlas_toolkit.ui.workflow.page.QMessageBox.question"
        from PySide6.QtWidgets import QMessageBox
        with unittest.mock.patch(ask, return_value=QMessageBox.No) as q:
            self.assertFalse(pp.remove_workflow(1))
        self.assertIn("Remove “Cut” from the project?", q.call_args[0][2])
        self.assertEqual(len(page.docs), 2)
        pp.contents.setCurrentItem(pp.contents.topLevelItem(1))
        self.assertTrue(pp.btn_remove_part.isEnabled())
        with unittest.mock.patch(ask, return_value=QMessageBox.Yes):
            pp.remove_chosen()                                # the trash button (and Del)
        self.assertEqual([x.name for x in page.docs], ["Clean"])
        self.settle()
        self.assertTrue(self.session.dirty)
        page.new_workflow()
        with unittest.mock.patch(ask, side_effect=AssertionError("an empty workflow goes without asking")):
            self.assertTrue(page.remove_doc(page.doc_index()))
        with unittest.mock.patch(ask, return_value=QMessageBox.Yes):
            self.assertTrue(page.remove_doc(0))
        self.assertEqual(len(page.docs), 1, "the page always shows one workflow")
        self.assertTrue(page.docs[0].empty())

    def test_a_workflow_runs_on_while_another_is_shown(self):
        from atlas_toolkit.core import project as PJ
        from atlas_toolkit.core import samples
        d = self.folder("run-flow")
        a = str(samples.svg(d, "a.svg").resolve())
        page = self.win.workflows
        page.restore_session(PJ.WorkflowState(self.clean_flow("Clean", d / "out").to_dict(), "", [a]))
        self.assertTrue(page.check())
        page.run_all()
        self.assertTrue(page.busy_here())
        page.new_workflow()                                   # shown at once; the run goes on
        self.assertTrue(page.busy())
        self.assertFalse(page.busy_here())
        self.assertFalse(page.btn_run.isEnabled())
        with unittest.mock.patch("atlas_toolkit.ui.workflow.page.QMessageBox.question",
                                 side_effect=AssertionError("a running workflow is not removed")):
            self.assertFalse(page.remove_doc(0))
        self.wait(lambda: self.idle() and not page.busy())
        self.assertEqual(page.files, {}, "the other workflow's list is untouched")
        self.assertEqual(page.docs[0].rows[a][0], "Saved")
        page.show_doc(0)
        self.assertEqual(page.queue.topLevelItem(0).text(1), "Saved")
        self.assertTrue(any((d / "out").iterdir()))

    def test_relink_and_unreadable_workflows_reach_every_workflow(self):
        from atlas_toolkit.core import project as PJ
        from atlas_toolkit.core import samples
        d = self.folder("relink-flows")
        gone = str(d / "gone.svg")
        page = self.win.workflows
        page.restore_session(PJ.WorkflowState(self.clean_flow("Clean").to_dict(), "", [gone]), {gone})
        page.new_workflow()                                   # the missing file's workflow is not shown
        new = str(samples.svg(d, "found.svg").resolve())
        self.assertEqual(self.session.relink({gone: new}), 1)
        self.assertEqual(page.docs[0].rows, {new: ("Ready", "accent", "")})
        self.assertFalse(page.docs[0].missing)

        future = {"format": "atlas-toolkit.workflow", "version": 99, "name": "Future", "nodes": [{"id": "x"}]}
        pr = PJ.Project(workflows=[PJ.WorkflowState(self.clean_flow("Clean").to_dict(), "", [new]),
                                   PJ.WorkflowState(future, "", [])])
        path = PJ.write(pr, d / "future", self.session.reg)
        self.assertTrue(self.session.open(path, ask=False))
        self.assertEqual([x.raw is not None for x in page.docs], [False, True])
        page.show_doc(1)
        self.assertFalse(page.btn_check.isEnabled())
        self.assertTrue(self.session._write(d / "again.atlasproject"))
        self.assertEqual(PJ.read(d / "again.atlasproject").workflows[1].workflow, future,
                         "a workflow this app cannot read is kept as it is")

    # ------------------------------------------------------------------ ticked files
    def test_a_workflow_runs_only_its_ticked_files(self):
        from atlas_toolkit.core import project as PJ
        from atlas_toolkit.core import samples
        d = self.folder("ticks-flow")
        keys = [str(samples.svg(d, f"{n}.svg").resolve()) for n in "abc"]
        page = self.win.workflows
        page.restore_session(PJ.WorkflowState(self.clean_flow("Clean", d / "out").to_dict(), "", keys))
        self.assertTrue(page.check())
        self.assertEqual(page.btn_run.text(), "Run  ·  3 files")
        self.assertTrue(self.session._write(d / "p.atlasproject"))
        page.queue.set_ticked([keys[1]], False)
        self.assertEqual(page.btn_run.text(), "Run  ·  2 / 3 files")
        self.settle()
        self.assertFalse(self.session.dirty, "a tick lasts for the session: nothing to save")
        page.new_workflow()                                   # another workflow, then back: the ticks stay
        page.show_doc(0)
        self.assertEqual(page.queue.unticked_keys(), {keys[1]})
        page.run_all()
        self.wait(lambda: self.idle() and not page.busy())
        self.assertEqual([page.doc.rows[k][0] for k in keys], ["Saved", "Ready", "Saved"])
        page.queue.set_ticked([], False, only=True)           # every file ticked again
        self.assertEqual(page.btn_run.text(), "Run  ·  3 files")
        page.queue.set_ticked(keys, False)
        self.assertFalse(page.btn_run.isEnabled())
        self.assertIn("No file is ticked", page.run_note.text())

    def test_a_tool_runs_only_its_ticked_files(self):
        from atlas_toolkit.core import samples
        d = self.folder("ticks-tool")
        keys = [str(samples.svg(d, f"{n}.svg").resolve()) for n in "ab"]
        page = self.win.open_tool("svg-overlap-cleaner", keys)
        self.wait(lambda: self.idle() and len(page.runnable()) == 2)
        verb = page.tool.action                               # a live tool: "Clean all (2)", then "Clean (1 / 2)"
        self.assertEqual(page.btn_run.text(), f"{verb} all  (2)")
        page.queue.set_ticked([keys[0]], False)
        self.assertEqual(page.btn_run.text(), f"{verb}  (1 / 2)")
        page.run_all()
        self.wait(lambda: self.idle() and not page.busy())
        self.assertEqual(page.rows[keys[0]].saved, [])
        self.assertTrue(page.rows[keys[1]].saved)

    # ------------------------------------------------------------------ the page, shortcuts, files
    def test_project_page_lists_contents_files_and_recent(self):
        d = self.folder("page")
        a, b, shape, mesh = self.build_session(d)
        path = d / "show.atlasproject"
        self.session._write(path)
        b.unlink()
        self.win.show_project()
        pp = self.win.project_page
        pp.fill_contents()
        parts = [pp.contents.topLevelItem(i).text(0) for i in range(pp.contents.topLevelItemCount())]
        self.assertEqual(sorted(parts), ["Mirror", "Shape Cutter", "Workflow · Clean"])
        states = {pp.files.topLevelItem(i).text(1): pp.files.topLevelItem(i).text(0)
                  for i in range(pp.files.topLevelItemCount())}
        self.assertEqual(states["b.svg"], "missing")
        self.assertEqual(states["a.svg"], "found")
        self.assertIn("(1)", pp.btn_find.text())
        self.assertEqual(Path(pp.recent.topLevelItem(0).data(0, 0x0100)), path)
        self.session.pin_recent(path, True)
        self.assertTrue(pp.recent.topLevelItem(0).text(0).startswith("★"))
        pp.notes.setPlainText("for the show")
        self.settle()
        self.assertEqual(self.session.notes, "for the show")
        self.assertTrue(self.session.dirty)

    def test_author_and_a_preset_come_back_with_the_models(self):
        from atlas_toolkit.core import project as PJ
        from atlas_toolkit.core import samples
        d = self.folder("author")
        models = [samples.mesh(d, n) for n in ("bust.stl", "torso.stl", "head.stl")]
        page = self.win.open_tool("stipple", [str(m) for m in models])
        self.wait(self.idle)
        tool, lib = page.tool, self.ctx.presets
        mine = lib.save_mine(tool, "Soft grain", tool.values({**tool.defaults(), "min_spacing": 0.9, "seed": 7}))
        self.addCleanup(lib.delete_mine, tool, mine.uid)
        page.apply_preset(mine.uid)
        self.win.show_project()
        pp = self.win.project_page
        pp.author.setText("  Studio Plotter · Zoë ")
        self.settle()
        self.assertEqual(self.session.author, "Studio Plotter · Zoë", "kept without the spaces around it")
        self.assertTrue(self.session.dirty)
        path = d / "author.atlasproject"
        self.assertTrue(self.session._write(path))
        self.assertEqual(PJ.read(path).author, "Studio Plotter · Zoë")

        self.session.new(ask=False)
        self.settle()
        self.assertEqual(pp.author.text(), "")
        self.assertEqual(page.rows, {})
        self.assertTrue(self.session.open(path, ask=False))
        self.wait(self.idle)
        self.settle()
        self.assertEqual(pp.author.text(), "Studio Plotter · Zoë")
        self.assertEqual(list(page.rows), [str(m.resolve()) for m in models])
        self.assertEqual(page.presets.current_name(), "Soft grain")
        self.assertFalse(self.session.dirty)

    def test_relink_reaches_rows_file_settings_and_the_workflow(self):
        d = self.folder("relink")
        a, b, shape, mesh = self.build_session(d)
        new_dir = d / "new"
        new_dir.mkdir()
        new_a, new_shape = new_dir / "a.svg", new_dir / "shape.svg"
        shutil.copy(a, new_a)
        shutil.copy(shape, new_shape)
        n = self.session.relink({str(a): str(new_a), str(shape): str(new_shape)})
        self.assertEqual(n, 3)                     # a row, the shape setting, the workflow's batch
        cutter = self.win.page("svg-shape-cutter")
        self.assertIn(str(new_a), cutter.rows)
        self.assertEqual(cutter.values()["shape_file"], str(new_shape))
        self.assertEqual(list(self.win.workflows.files), [str(new_a)])

    def test_shortcuts_are_the_projects_and_not_ambiguous(self):
        from PySide6.QtGui import QKeySequence, QShortcut
        from PySide6.QtWidgets import QMenuBar
        seqs = {}                                                   # key -> what it fires
        for sc in self.win.findChildren(QShortcut):
            if sc.context() == 1 or sc.parent() is self.win:      # window-wide ones
                seqs.setdefault(sc.key().toString(), []).append(sc.activated.emit)
        bar = self.win.findChild(QMenuBar)                          # macOS: the File menu holds the project keys
        for menu in ([a.menu() for a in bar.actions() if a.menu()] if bar is not None else []):
            for act in menu.actions():
                if not act.shortcut().isEmpty():
                    seqs.setdefault(act.shortcut().toString(), []).append(act.trigger)
        for key in ("Ctrl+S", "Ctrl+Shift+S", "Ctrl+Shift+O"):
            self.assertEqual(len(seqs.get(QKeySequence(key).toString(), [])), 1, key)
        wf_keys = {sc.key().toString() for sc in self.win.workflows.findChildren(QShortcut)}
        self.assertIn(QKeySequence("Ctrl+Alt+S").toString(), wf_keys)
        self.assertNotIn(QKeySequence("Ctrl+S").toString(), wf_keys)
        d = self.folder("keys")
        with unittest.mock.patch("PySide6.QtWidgets.QFileDialog.getSaveFileName",
                                 return_value=(str(d / "via-key"), "")):
            seqs[QKeySequence("Ctrl+S").toString()][0]()
        self.assertTrue((d / "via-key.atlasproject").is_file())
        self.assertEqual(self.session.path, d / "via-key.atlasproject")

    def test_a_dropped_project_opens(self):
        from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
        from PySide6.QtGui import QDropEvent
        d = self.folder("drop")
        path = d / "dropped.atlasproject"
        self.session._write(path)
        self.session.new(ask=False)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(path))])
        ev = QDropEvent(QPointF(5, 5), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
        self.win.dropEvent(ev)
        self.assertEqual(self.session.path, path)

    def test_an_unreadable_project_says_why_and_is_not_opened(self):
        d = self.folder("bad")
        bad = d / "bad.atlasproject"
        bad.write_text("{nope", encoding="utf-8")
        with unittest.mock.patch("PySide6.QtWidgets.QMessageBox.warning") as warn:
            self.assertFalse(self.session.open(bad, ask=False))
        self.assertIn("damaged", warn.call_args[0][2])
        self.assertIsNone(self.session.path)

    def test_a_saved_project_with_changes_asks_before_quitting(self):
        from PySide6.QtWidgets import QMessageBox
        from atlas_toolkit.core import samples
        d = self.folder("quit")
        self.session._write(d / "q.atlasproject")
        self.win.open_tool("svg-overlap-cleaner", [str(samples.svg(d, "x.svg"))])
        self.settle()
        self.assertTrue(self.session.dirty)
        self.win.quiet_close = False
        self.addCleanup(setattr, self.win, "quiet_close", True)
        with unittest.mock.patch("PySide6.QtWidgets.QMessageBox.question", return_value=QMessageBox.Cancel) as q:
            self.assertFalse(self.session.close_ok())
        self.assertTrue(q.called)
        self.session.new(ask=False)
        with unittest.mock.patch("PySide6.QtWidgets.QMessageBox.question") as q:     # untitled: no question
            self.win.open_tool("svg-overlap-cleaner", [str(d / "x.svg")])
            self.settle()
            self.assertTrue(self.session.close_ok())
        self.assertFalse(q.called)

    def test_an_unsaved_session_is_recovered_after_a_crash(self):
        from atlas_toolkit.core import project as PJ
        from atlas_toolkit.core import samples
        d = self.folder("crash")
        src = samples.svg(d, "x.svg")
        self.win.open_tool("svg-overlap-cleaner", [str(src)])
        self.settle()
        self.session.autosave()
        self.assertTrue(PJ.autosave_path().is_file())
        left = PJ.autosave_path().read_bytes()        # what a crash leaves behind
        self.session.new(ask=False)                    # as if the app had started again
        PJ.autosave_path().write_bytes(left)
        self.assertTrue(self.session.find_recovery())
        self.assertTrue(self.win.project_page.recover_box.isVisibleTo(self.win.project_page))
        self.assertTrue(self.session.recover())
        self.assertIn(str(src.resolve()), self.win.page("svg-overlap-cleaner").rows)
        self.assertTrue(self.session.dirty)
        self.assertIsNone(self.session.recovery)


if __name__ == "__main__":
    unittest.main()
