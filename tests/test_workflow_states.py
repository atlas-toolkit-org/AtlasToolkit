"""
Workflow steps turned off or bypassed (core/workflow.py: activity, Workflow.active, bypass_problem): what is left
out, what Check says, and real runs of the parts still on, with the files they save. Temporary folders only.
"""
import _isolate  # first: settings and caches stay in a temporary folder
import shutil
import tempfile
import threading
import unittest
from pathlib import Path

from atlas_toolkit.core import samples
from atlas_toolkit.core import workflow as W
from atlas_toolkit.core.registry import registry
from test_workflow import Recorder, example


def messages(issues, level=None):
    return [i.message for i in issues if level is None or i.level == level]


class StateModelTests(unittest.TestCase):
    """The graph alone: nothing runs."""

    @classmethod
    def setUpClass(cls):
        cls.reg = registry()
        cls.tmp = Path(tempfile.mkdtemp(prefix="atlas_wfstate_m_"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_state_round_trips_and_only_then_writes_version_2(self):
        wf, (src, shatter, hatch, clean, out) = example(self.reg, self.tmp)
        self.assertEqual(wf.to_dict()["version"], 1)              # every step on: older readers can still run it
        self.assertNotIn("state", wf.to_dict()["nodes"][1])
        wf.nodes[shatter.id].state = W.BYPASS
        wf.nodes[out.id].state = W.OFF
        d = wf.to_dict()
        self.assertEqual(d["version"], 2)
        back = W.Workflow.from_dict(d)
        self.assertEqual((back.nodes[shatter.id].state, back.nodes[out.id].state, back.nodes[hatch.id].state),
                         (W.BYPASS, W.OFF, W.ON))
        d["nodes"][0]["state"] = W.BYPASS                         # an input cannot pass anything on
        d["nodes"][2]["state"] = "sideways"
        back = W.Workflow.from_dict(d)
        self.assertEqual((back.nodes[src.id].state, back.nodes[hatch.id].state), (W.ON, W.ON))
        d["version"] = W.FORMAT_VERSION + 1
        with self.assertRaises(W.WorkflowError):
            W.Workflow.from_dict(d)

    def test_off_spreads_to_everything_after_it(self):
        wf, (src, shatter, hatch, clean, out) = example(self.reg, self.tmp)
        wf.nodes[shatter.id].state = W.OFF
        off, through = W.activity(wf)
        self.assertEqual(off, {n: shatter.id for n in (shatter.id, hatch.id, clean.id, out.id)})
        self.assertEqual(through, {})
        self.assertEqual(set(wf.active().nodes), {src.id})
        issues = W.check(wf, self.reg)
        self.assertIn("Every Save is off, or comes after a step that is off: nothing would be saved.",
                      messages(issues, "error"))
        self.assertIn("Everything after this input is off.", messages(issues, "warning"))
        # the step itself, previewed, counts as on; what follows stays off
        off, _ = W.activity(wf, keep=shatter.id)
        self.assertNotIn(shatter.id, off)
        self.assertEqual(off.get(hatch.id), None)

    def test_off_side_input_turns_its_step_off_and_bypass_passes_the_file(self):
        wf = W.Workflow(name="Cut to outline")
        src = wf.add(W.input_node("svg"))
        outline = wf.add(W.tool_node(self.reg.get("svg-shape-outline")))
        cutter = wf.add(W.tool_node(self.reg.get("svg-shape-cutter"), values={"shape_source": "file"}))
        out = wf.add(W.save_node(where="folder", folder=str(self.tmp)))
        wf.connect(src.id, outline.id)
        wf.connect(src.id, cutter.id)
        wf.connect(outline.id, cutter.id, "shape_file")
        wf.connect(cutter.id, out.id)
        wf.nodes[outline.id].state = W.OFF
        off, _ = W.activity(wf)
        self.assertEqual(off[cutter.id], outline.id)              # never quietly run without its shape
        wf.nodes[outline.id].state = W.BYPASS
        self.assertIsNone(W.bypass_problem(wf, outline.id, self.reg))
        view = wf.active()
        self.assertEqual(sorted((e.src, e.dst, e.port) for e in view.edges),
                         sorted([(src.id, cutter.id, W.MAIN), (src.id, cutter.id, "shape_file"),
                                 (cutter.id, out.id, W.MAIN)]))

    def test_bypass_is_refused_where_what_follows_cannot_take_the_input(self):
        wf, (src, shatter, hatch, clean, out) = example(self.reg, self.tmp)
        self.assertIsNone(W.bypass_problem(wf, shatter.id, self.reg))      # mesh → mesh
        self.assertIsNone(W.bypass_problem(wf, clean.id, self.reg))        # SVG → SVG
        problem = W.bypass_problem(wf, hatch.id, self.reg)                 # mesh → SVG, then an SVG step
        self.assertIn("Overlap Cleaner", problem)
        self.assertEqual(W.bypass_problem(wf, out.id, self.reg), "Only a tool step can be bypassed.")
        wf.nodes[hatch.id].state = W.BYPASS
        errs = W.errors(W.check(wf, self.reg))
        self.assertEqual([(i.node, i.message) for i in errs], [(hatch.id, problem)])   # told once, on the step
        # also bypassing the cleaner: the mesh goes straight to the Save, which is allowed, with a warning
        wf.nodes[clean.id].state = W.BYPASS
        self.assertIsNone(W.bypass_problem(wf, hatch.id, self.reg))
        issues = W.check(wf, self.reg)
        self.assertEqual(W.errors(issues), [])
        self.assertIn("Bypassed: the steps after it get its mesh input, not SVG.",
                      [i.message for i in issues if i.node == hatch.id])
        self.assertIn("2 are bypassed: this run writes 1 of 1 Save.", messages(issues, "warning"))
        unplugged = W.Workflow.from_dict(wf.to_dict())
        unplugged.disconnect(shatter.id, W.MAIN)
        self.assertEqual(W.bypass_problem(unplugged, shatter.id, self.reg), "Nothing comes into this step to pass on.")

    def test_names_and_seeds_follow_the_steps_that_run(self):
        wf, (src, shatter, hatch, clean, out) = example(self.reg, self.tmp)
        full = W.planned_names(wf, self.reg, "head.stl")[out.id]
        self.assertIn("shattered", full)
        seeded = {n for n, _k in W.seeds(wf, self.reg)}
        wf.nodes[shatter.id].state = W.BYPASS
        name = W.planned_names(wf, self.reg, "head.stl")[out.id]
        self.assertNotIn("shattered", name)
        self.assertTrue(name.startswith("head_hatch"))
        self.assertNotIn(shatter.id, {n for n, _k in W.seeds(wf, self.reg)})
        if shatter.id in seeded:
            self.assertNotEqual(seeded, {n for n, _k in W.seeds(wf, self.reg)})
        wf.nodes[out.id].state = W.OFF
        self.assertEqual(W.planned_names(wf, self.reg, "head.stl"), {})


class StateRunTests(unittest.TestCase):
    """Real runs of the parts of a workflow that are on, with the files they write."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="atlas_wfstate_"))
        cls.reg = registry()
        (cls.tmp / "in").mkdir()
        cls.mesh = samples.mesh(cls.tmp / "in")
        cls.svg = samples.svg(cls.tmp / "in")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def folder(self, name: str) -> Path:
        d = self.tmp / name
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        return d

    def cache(self, name: str) -> W.WorkflowCache:
        return W.WorkflowCache(self.folder(f"cache-{name}"))

    def run_wf(self, wf, src, cache, **kw):
        rec = Recorder()
        res = W.run_workflow(wf, src, rec, lambda: False, reg=self.reg, cache=cache,
                             tool_cache=str(self.tmp / "toolcache"), **kw)
        return res, rec

    def branched(self, out_dir):
        """The example with a second drawing (Lines) after the shatter, saved apart."""
        wf, (src, shatter, hatch, clean, out) = example(self.reg, out_dir)
        hm = self.reg.get("stl-hatch-maker")
        lines = wf.add(W.tool_node(hm, values=dict(hm.test_values, style="screen", spacing=3.0)))
        lines.label = "Lines"
        wf.connect(shatter.id, lines.id)
        out2 = wf.add(W.save_node(where="folder", folder=str(out_dir), name="{name}-{node}"))
        wf.connect(lines.id, out2.id)
        return wf, (src, shatter, hatch, clean, out, lines, out2)

    def test_an_off_branch_does_not_run_and_the_other_is_saved(self):
        out_dir = self.folder("out-branch-off")
        wf, (src, shatter, hatch, clean, out, lines, out2) = self.branched(out_dir)
        wf.nodes[lines.id].state = W.OFF
        wf.nodes[lines.id].values["style"] = "no such style"     # an off step's settings stop nothing
        self.assertEqual(W.errors(W.check(wf, self.reg)), [])
        res, rec = self.run_wf(wf, self.mesh, self.cache("branch-off"))
        self.assertEqual([Path(o).name for o in res.outputs], ["sample_shattered_6pcs_hatch--nooverlap.svg"])
        self.assertEqual(sorted(p.name for p in out_dir.iterdir()), ["sample_shattered_6pcs_hatch--nooverlap.svg"])
        self.assertNotIn(lines.id, rec.nodes("started"))
        self.assertIn("1 off", res.report.splitlines()[0])

    def test_an_off_save_writes_nothing_but_the_shared_steps_still_run(self):
        out_dir = self.folder("out-save-off")
        wf, (src, shatter, hatch, clean, out, lines, out2) = self.branched(out_dir)
        wf.nodes[out.id].state = W.OFF
        issues = W.check(wf, self.reg)
        self.assertEqual(W.errors(issues), [])
        self.assertIn("The steps after it are off: it is skipped.", [i.message for i in issues if i.node == clean.id])
        res, rec = self.run_wf(wf, self.mesh, self.cache("save-off"))
        self.assertEqual([Path(o).name for o in res.outputs], ["sample_shattered_6pcs_hatch-Lines.svg"])
        self.assertEqual(sorted(p.name for p in out_dir.iterdir()), ["sample_shattered_6pcs_hatch-Lines.svg"])
        self.assertEqual(rec.nodes("started"), [shatter.id, lines.id])     # hatch and cleaner are not needed

    def test_bypassing_a_mesh_step_runs_the_rest_on_the_input_and_back_on_hits_the_cache(self):
        out_dir = self.folder("out-bypass-mesh")
        wf, (src, shatter, hatch, clean, out) = example(self.reg, out_dir)
        cache = self.cache("bypass-mesh")
        full, _rec = self.run_wf(wf, self.mesh, cache)
        wf.nodes[shatter.id].state = W.BYPASS
        self.assertEqual(W.errors(W.check(wf, self.reg)), [])
        res, rec = self.run_wf(wf, self.mesh, cache)
        self.assertEqual(rec.nodes("started"), [hatch.id, clean.id])
        self.assertNotIn(shatter.id, [p[0] for k, p in rec.events if k == "node"])
        final = Path(res.outputs[0])
        self.assertEqual(final.name, "sample_hatch--nooverlap.svg")
        self.assertEqual(final.name, W.planned_names(wf, self.reg, self.mesh.name)[out.id])
        self.assertIn(b"<desc>svg-overlap-cleaner</desc>", final.read_bytes()[:800])
        self.assertTrue(Path(full.outputs[0]).exists())                # the full run's file is left as it was
        self.assertNotEqual(final.read_bytes(), Path(full.outputs[0]).read_bytes())
        self.assertIn("1 bypassed", res.report.splitlines()[0])
        wf.nodes[shatter.id].state = W.ON
        _res, rec = self.run_wf(wf, self.mesh, cache)
        self.assertEqual(set(rec.nodes("cached")), {shatter.id, hatch.id, clean.id})
        self.assertEqual(rec.nodes("started"), [])

    def test_bypassing_an_svg_step_saves_the_step_before_it(self):
        out_dir = self.folder("out-bypass-svg")
        wf, (src, shatter, hatch, clean, out) = example(self.reg, out_dir)
        wf.nodes[clean.id].state = W.BYPASS
        res, rec = self.run_wf(wf, self.mesh, self.cache("bypass-svg"))
        self.assertNotIn(clean.id, rec.nodes("started"))
        hatched = next(p[2]["output"] for k, p in rec.events if k == "node" and p[0] == hatch.id and p[1] == "done")
        final = Path(res.outputs[0])
        self.assertEqual(final.name, "sample_shattered_6pcs_hatch.svg")
        self.assertEqual(final.read_bytes(), Path(hatched).read_bytes())

    def test_bypassing_a_drawing_step_into_a_save_writes_the_mesh(self):
        out_dir = self.folder("out-bypass-draw")
        hm = self.reg.get("stl-hatch-maker")
        wf = W.Workflow(name="Draw")
        src = wf.add(W.input_node("mesh"))
        draw = wf.add(W.tool_node(hm, values=hm.test_values))
        out = wf.add(W.save_node(where="folder", folder=str(out_dir)))
        wf.connect(src.id, draw.id)
        wf.connect(draw.id, out.id)
        wf.nodes[draw.id].state = W.BYPASS
        res, rec = self.run_wf(wf, self.mesh, self.cache("bypass-draw"))
        self.assertEqual(rec.nodes("started"), [])
        final = Path(res.outputs[0])
        self.assertEqual(final.suffix, self.mesh.suffix)
        self.assertEqual(final.read_bytes(), self.mesh.read_bytes())

    def test_bypassed_side_input_hands_on_the_drawing(self):
        out_dir = self.folder("out-side-bypass")
        reg = self.reg
        wf = W.Workflow(name="Cut to outline")
        src = wf.add(W.input_node("svg"))
        outline = wf.add(W.tool_node(reg.get("svg-shape-outline")))
        cutter = wf.add(W.tool_node(reg.get("svg-shape-cutter"), values={"shape_source": "file"}))
        out = wf.add(W.save_node(where="folder", folder=str(out_dir)))
        wf.connect(src.id, outline.id)
        wf.connect(src.id, cutter.id)
        wf.connect(outline.id, cutter.id, "shape_file")
        wf.connect(cutter.id, out.id)
        wf.nodes[outline.id].state = W.OFF
        with self.assertRaises(W.WorkflowError):                       # nothing is left to save
            self.run_wf(wf, self.svg, self.cache("side-off"))
        self.assertEqual(list(out_dir.iterdir()), [])
        wf.nodes[outline.id].state = W.BYPASS
        res, rec = self.run_wf(wf, self.svg, self.cache("side-bypass"))
        self.assertEqual(rec.nodes("started"), [cutter.id])
        self.assertEqual(Path(res.outputs[0]).name, "sample_cutout.svg")
        self.assertIn(b"<desc>svg-shape-cutter</desc>", Path(res.outputs[0]).read_bytes()[:800])

    def test_preview_and_aim_treat_the_step_itself_as_on(self):
        out_dir = self.folder("out-preview-states")
        wf, (src, shatter, hatch, clean, out) = example(self.reg, out_dir)
        cache = self.cache("preview-states")
        wf.nodes[clean.id].state = W.OFF
        res, _rec = self.run_wf(wf, self.mesh, cache, action="preview", target=clean.id)
        self.assertTrue(res.preview["views"])
        self.assertEqual(list(out_dir.iterdir()), [])
        wf.nodes[clean.id].state = W.ON
        wf.nodes[shatter.id].state = W.OFF
        with self.assertRaises(W.WorkflowError) as ctx:
            self.run_wf(wf, self.mesh, cache, action="preview", target=hatch.id)
        self.assertIn("Turn on Mesh Shatter first", str(ctx.exception))
        wf.nodes[shatter.id].state = W.BYPASS
        wf.nodes[hatch.id].state = W.BYPASS                             # aim at a bypassed step: its real input
        wf.nodes[clean.id].state = W.OFF
        res, _rec = self.run_wf(wf, self.mesh, cache, action="prepare", target=hatch.id)
        self.assertEqual(Path(res.data["inputs"][W.MAIN]).resolve(), self.mesh.resolve())

    def test_job_with_a_bypass_runs_in_the_worker_process(self):
        from atlas_toolkit.core.runner import Runner
        out_dir = self.folder("out-worker-states")
        wf, (src, shatter, hatch, clean, out) = example(self.reg, out_dir)
        wf.nodes[shatter.id].state = W.BYPASS
        box, ev = {}, threading.Event()

        def on_event(_jid, kind, payload):
            if kind in ("done", "error", "cancelled"):
                box[kind] = payload
                ev.set()

        r = Runner(on_event)
        try:
            r.submit(W.workflow_job(wf, self.mesh, cache_root=self.folder("cache-worker-states"),
                                    tool_cache=str(self.tmp / "toolcache")), "process")
            self.assertTrue(ev.wait(300), "timed out")
        finally:
            r.shutdown()
        self.assertIn("done", box, box.get("error"))
        self.assertEqual(sorted(p.name for p in out_dir.iterdir()), ["sample_hatch--nooverlap.svg"])


if __name__ == "__main__":
    unittest.main()
