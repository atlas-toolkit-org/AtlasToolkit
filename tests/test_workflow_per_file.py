"""
Each batch file's own settings in a workflow (core/workflow.py: Workflow.per_file; ui/workflow): one file's Aim,
plane or a setting made its own never reaches another file, in runs, previews, the cache, Check, Aim, undo, the
draft and projects; the library file stays free of them. Mirror (per-file plane) on generated meshes, temporary
folders only.
"""
import _isolate  # first: settings and caches stay in a temporary folder
import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from atlas_toolkit.core import project as PJ
from atlas_toolkit.core import samples
from atlas_toolkit.core import workflow as W
from atlas_toolkit.core.registry import registry

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

MIRROR = "mesh-mirror"


def mirror_flow(reg, out: Path):
    """Mesh files → Mirror → Save to a folder."""
    wf = W.Workflow(name="Mirror each")
    src = wf.add(W.input_node("mesh"))
    mir = wf.add(W.tool_node(reg.get(MIRROR)))
    save = wf.add(W.save_node(where="folder", folder=str(out), name="{stem}-m"))
    wf.connect(src.id, mir.id)
    wf.connect(mir.id, save.id)
    return wf, mir.id


class Core(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="atlas_wf_own_"))
        cls.reg = registry()
        (cls.tmp / "in").mkdir()
        cls.a = str(samples.mesh(cls.tmp / "in", "a.stl").resolve())
        cls.b = str(samples.mesh(cls.tmp / "in", "b.stl").resolve())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_one_files_settings_never_reach_another(self):
        wf, mir = mirror_flow(self.reg, self.tmp / "out")
        wf.set_own(self.a, mir, {"rotation": [0.0, 45.0, 0.0], "result_mode": "mirror"})
        a, b = W.for_file(wf, self.a), W.for_file(wf, self.b)
        self.assertEqual(a.nodes[mir].values["rotation"], [0.0, 45.0, 0.0])
        self.assertEqual(a.nodes[mir].values["result_mode"], "mirror")
        self.assertIs(b, wf)                                         # no own settings: the workflow as it is
        self.assertEqual(wf.nodes[mir].values["rotation"], [0.0, 90.0, 0.0])    # the step's own stays
        self.assertEqual(wf.own(self.a.upper() if os.name == "nt" else self.a, mir)["result_mode"], "mirror")
        self.assertEqual(a.per_file, {})
        wf.set_own(self.a, mir, {"offset": 2.0})                     # adds, keeps the rest
        self.assertEqual(set(wf.own(self.a, mir)), {"rotation", "result_mode", "offset"})
        wf.drop_own(self.a, mir, ["offset"])
        self.assertEqual(set(wf.own(self.a, mir)), {"rotation", "result_mode"})
        self.assertEqual(wf.batch_steps(), {mir})

    def test_documents_keep_them_and_the_library_file_does_not(self):
        wf, mir = mirror_flow(self.reg, self.tmp / "out")
        wf.set_own(self.a, mir, {"rotation": [0.0, 30.0, 0.0]})
        back = W.Workflow.from_dict(json.loads(json.dumps(wf.to_dict())))
        self.assertEqual(back.per_file, wf.per_file)
        self.assertEqual(wf.copy().per_file, wf.per_file)
        lib = W.save(wf, self.tmp / "lib" / "mirror")
        self.assertNotIn("per_file", json.loads(lib.read_text(encoding="utf-8")))
        self.assertNotIn(self.a.replace("\\", "\\\\"), lib.read_text(encoding="utf-8"))
        d = wf.to_dict()
        d["per_file"][self.b] = {"gone-step": {"x": 1}, mir: "nonsense"}
        self.assertNotIn(self.b, W.Workflow.from_dict(d).per_file)  # unknown steps and bad entries are dropped
        wf.remove(mir)
        self.assertEqual(wf.per_file, {})

    def test_runs_use_each_files_own_settings_and_cache(self):
        out = self.tmp / "out-run"
        wf, mir = mirror_flow(self.reg, out)
        cache = W.WorkflowCache(self.tmp / "cache")
        plain = {}
        for f in (self.a, self.b):
            W.run_workflow(wf, f, lambda *a: None, lambda: False, reg=self.reg, cache=cache,
                           tool_cache=str(self.tmp / "tc"))
            plain[f] = (out / f"{Path(f).stem}-m.stl").read_bytes()
        self.assertEqual(plain[self.a], plain[self.b])               # the same model, the same settings
        wf.set_own(self.a, mir, {"rotation": [0.0, 45.0, 0.0]})
        events = []
        for f in (self.a, self.b):
            W.run_workflow(wf, f, lambda k, p, f=f: events.append((f, k, p)), lambda: False, reg=self.reg,
                           cache=cache, tool_cache=str(self.tmp / "tc"))
        self.assertNotEqual((out / "a-m.stl").read_bytes(), plain[self.a])   # a's own plane
        self.assertEqual((out / "b-m.stl").read_bytes(), plain[self.b])      # b untouched
        states = {(f, p[0]): p[1] for f, k, p in events if k == "node" and p[0] == mir}
        self.assertEqual(states[(self.b, mir)], "cached")                    # b's result is still b's
        self.assertNotEqual(states[(self.a, mir)], "cached")                 # a's own settings: a new result

    def test_check_names_the_file_whose_own_settings_are_wrong(self):
        wf, mir = mirror_flow(self.reg, self.tmp / "out")
        wf.set_own(self.a, mir, {"result_mode": "nonsense", "no_such": 1})
        issues = W.check(wf, self.reg)
        msgs = [i.message for i in issues]
        self.assertTrue(any(m.startswith("a.stl:") and i.level == "error" for m, i in zip(msgs, issues)), msgs)
        self.assertTrue(any("no_such" in m and "a.stl" in m for m in msgs), msgs)

    def test_a_new_variation_draws_every_files_seed_anew(self):
        reg = self.reg
        wf = W.Workflow()
        src = wf.add(W.input_node("mesh"))
        tool = next(t for t in reg.ordered() if t.inputs.kind == "mesh" and any(p.key == "seed" for p in t.param_list))
        step = wf.add(W.tool_node(tool))
        wf.connect(src.id, step.id)
        wf.add(W.save_node())
        wf.connect(step.id, [n.id for n in wf.saves()][0])
        wf.set_own(self.a, step.id, {"seed": 7})
        out, drawn = W.reseeded(wf, reg)
        self.assertIn("seed", drawn[step.id])
        self.assertNotIn("seed", out.own(self.a, step.id))

    def test_projects_find_and_relink_the_files_own_settings(self):
        wf, mir = mirror_flow(self.reg, self.tmp / "out")
        wf.set_own(self.a, mir, {"rotation": [0.0, 10.0, 0.0]})
        pr = PJ.Project(workflows=[PJ.WorkflowState(wf.to_dict(), "", [self.a, self.b])])
        kinds = [(s.kind, s.path) for s in PJ.slots(pr, self.reg)]
        self.assertIn(("batch", self.a), kinds)
        moved = str(self.tmp / "moved" / "a.stl")
        PJ.remap(pr, {self.a: moved}, self.reg)
        back = W.Workflow.from_dict(pr.workflows[0].workflow)
        self.assertEqual(back.own(moved, mir)["rotation"], [0.0, 10.0, 0.0])
        self.assertEqual(back.own(self.a, mir), {})
        self.assertEqual(pr.workflows[0].batch[0], moved)


class Page(unittest.TestCase):
    """The Workflows page: the inspector shows and takes the selected file's settings."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="atlas_wf_own_gui_"))
        cls.leave_home = _isolate.fresh_home()
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        from atlas_toolkit.core.history import History
        from atlas_toolkit.core.settings import AppSettings
        from atlas_toolkit.ui.bridge import JobBridge
        from atlas_toolkit.ui.context import AppContext
        from atlas_toolkit.ui.shell import MainWindow
        from atlas_toolkit.ui.theme import load_fonts
        load_fonts()
        cls.ctx = AppContext(registry(), AppSettings(cls.tmp / "cfg"), JobBridge(), History(cls.tmp / "h.jsonl"))
        cls.win = MainWindow(cls.ctx)
        cls.win.quiet_close = True
        (cls.tmp / "in").mkdir()
        cls.a = str(samples.mesh(cls.tmp / "in", "a.stl").resolve())
        cls.b = str(samples.mesh(cls.tmp / "in", "b.stl").resolve())

    @classmethod
    def tearDownClass(cls):
        cls.win.close()
        cls.ctx.bridge.shutdown()
        cls.leave_home()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.win.session.new(ask=False)
        self.page = self.win.open_workflow()
        wf, self.mir = mirror_flow(self.ctx.registry, self.tmp / "out")
        self.page.restore_session(PJ.WorkflowState(wf.to_dict(), "", [self.a, self.b]))
        self.page.select(self.mir)
        self.settle()

    def settle(self, s=0.3):
        t0 = time.monotonic()
        while time.monotonic() - t0 < s:
            self.app.processEvents()
            time.sleep(0.02)

    def pick(self, f):
        self.page.queue.setCurrentItem(self.page.files[f])
        self.settle(0.1)

    def form(self):
        from atlas_toolkit.ui.workflow.inspector import NodeInspector
        insp = self.page.inspector_widget
        self.assertIsInstance(insp, NodeInspector)
        return insp

    def edit_form(self, **values):
        insp = self.form()
        insp.form.set_values({**insp.form.values(), **values})
        insp._values_changed()

    def test_aiming_one_file_leaves_the_others_alone(self):
        """The reported collision: the plane set for one file became every file's."""
        self.pick(self.a)
        self.assertEqual(self.form().file, self.a)
        self.edit_form(rotation=(0.0, 45.0, 0.0))
        self.pick(self.b)
        self.assertEqual(self.form().file, self.b)
        self.assertEqual(tuple(self.form().form.values()["rotation"]), (0.0, 90.0, 0.0))
        self.edit_form(rotation=(0.0, 135.0, 0.0))
        self.assertEqual(tuple(self.page.step_values(self.mir, self.a)["rotation"]), (0.0, 45.0, 0.0))
        self.assertEqual(tuple(self.page.step_values(self.mir, self.b)["rotation"]), (0.0, 135.0, 0.0))
        self.assertEqual(self.page.wf.nodes[self.mir].values["rotation"], [0.0, 90.0, 0.0])   # the step's stays
        self.assertEqual(self.form().form.rows["rotation"][0].property("own"), "true")

        # Back to workflow from Aim goes to the file that was aimed, whichever is selected now
        values = dict(self.page.step_values(self.mir, self.a))
        values["rotation"] = (0.0, 60.0, 0.0)
        self.page._aim_back(self.mir, values, self.a)
        self.assertEqual(tuple(self.page.step_values(self.mir, self.a)["rotation"]), (0.0, 60.0, 0.0))
        self.assertEqual(tuple(self.page.step_values(self.mir, self.b)["rotation"]), (0.0, 135.0, 0.0))

    def test_shared_settings_reach_every_file_unless_one_made_it_its_own(self):
        self.pick(self.a)
        self.edit_form(result_mode="mirror")                         # not a per-file setting: the step's
        self.assertEqual(self.page.step_values(self.mir, self.b)["result_mode"], "mirror")
        self.page.make_own(self.mir, ["export_mode"])                # This file only
        self.edit_form(export_mode="separate")
        self.assertEqual(self.page.step_values(self.mir, self.a)["export_mode"], "separate")
        self.assertEqual(self.page.step_values(self.mir, self.b)["export_mode"], "combined")
        self.assertEqual(self.form().form.rows["export_mode"][0].property("own"), "true")
        self.page.own_for_every_file(self.mir, ["export_mode"])      # Use this value for every file
        self.assertEqual(self.page.step_values(self.mir, self.b)["export_mode"], "separate")
        self.assertNotIn("export_mode", self.page.wf.own(self.a, self.mir))
        self.page.make_own(self.mir, ["export_mode"])
        self.edit_form(export_mode="combined")
        self.page.drop_own(self.mir, ["export_mode"])                # Back to the step's value
        self.assertEqual(self.page.step_values(self.mir, self.a)["export_mode"], "separate")

    def test_undo_draft_project_and_removal(self):
        self.pick(self.a)
        self.edit_form(rotation=(0.0, 20.0, 0.0))
        self.page.undo.undo()
        self.assertEqual(self.page.wf.own(self.a, self.mir), {})
        self.page.undo.redo()
        self.assertEqual(self.page.wf.own(self.a, self.mir)["rotation"], [0.0, 20.0, 0.0])
        self.page._save_draft()
        drafts = json.loads((self.page.workflow_dir() / ".draft-set.json").read_text(encoding="utf-8"))
        draft = drafts["workflows"][drafts["active"]]
        self.assertIn(self.a, draft["per_file"])

        path = self.tmp / "own.atlasproject"
        self.assertTrue(self.win.session._write(path))
        self.win.session.new(ask=False)
        self.assertEqual(self.page.wf.per_file, {})
        self.assertTrue(self.win.session.open(path, ask=False))
        self.assertEqual(self.page.wf.own(self.a, self.mir)["rotation"], [0.0, 20.0, 0.0])
        self.assertEqual(self.page.wf.own(self.b, self.mir), {})

        self.pick(self.a)
        self.page.queue.clearSelection()
        self.page.files[self.a].setSelected(True)
        self.page.remove_selected()
        self.assertEqual(self.page.wf.per_file, {})                  # a file removed takes its settings along
        self.page.add_paths([self.a])
        self.assertEqual(self.page.wf.own(self.a, self.mir), {})     # added again: the step's settings

    def test_the_card_and_the_cache_signature_follow_the_selected_file(self):
        self.pick(self.a)
        sig_a0 = self.page._sig(self.mir, self.a)
        self.edit_form(rotation=(0.0, 33.0, 0.0))
        self.assertNotEqual(self.page._sig(self.mir, self.a), sig_a0)
        self.assertEqual(self.page._sig(self.mir, self.b), sig_a0)   # b's results stay b's
        lib = self.page.workflow_dir() / "own-lib.atlasflow"
        self.assertTrue(self.page._write(lib))
        self.assertNotIn("per_file", json.loads(lib.read_text(encoding="utf-8")))
        self.assertEqual(self.page.wf.own(self.a, self.mir)["rotation"], [0.0, 33.0, 0.0])


if __name__ == "__main__":
    unittest.main()
