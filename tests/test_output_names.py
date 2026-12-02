"""
Output names: the tool's own (its template) or a file name of the user's own, with fields; how several inputs are kept
apart (numbered, never over an input, never two on one file); Setup's rule for files that exist, applied after; the
command line's --out-name; and the setting a tool keeps.
"""
import _isolate  # first: settings and caches stay in a temporary folder
import shutil
import tempfile
import unittest
from pathlib import Path

from atlas_toolkit.core import prefs, samples
from atlas_toolkit.core.io import custom_name, is_default_name, name_error, output_path, plan_outputs
from atlas_toolkit.core.registry import registry

TODAY = "2026-11-26"


class OutputNameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="atlas_names_"))
        cls.leave_home = _isolate.fresh_home()
        reg = registry()
        cls.svg = reg.get("svg-overlap-cleaner")        # {stem}--nooverlap.svg
        cls.mesh = reg.get("cube-grid-slicer")          # {stem}_grid{n}.stl, formats .stl .obj .ply
        cls.out = cls.tmp / "out"

    @classmethod
    def tearDownClass(cls):
        cls.leave_home()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def items(self, *names, folder=None):
        folder = folder or self.tmp / "in"
        return [(folder / n, self.svg.defaults()) for n in names]

    def plan(self, items, name="", mode="folder", tool=None, fmt=""):
        return [p.name for p in plan_outputs(tool or self.svg, items, mode, str(self.out), fmt, name, TODAY)]

    def test_the_tools_own_name_is_unchanged(self):
        src = self.tmp / "in" / "head.svg"
        self.assertEqual(output_path(self.svg, src), src.parent / "head--nooverlap.svg")
        self.assertEqual(output_path(self.svg, src, name="{name}"), src.parent / "head--nooverlap.svg")
        self.assertEqual(output_path(self.svg, src, None, "folder", str(self.out)), self.out / "head--nooverlap.svg")
        self.assertTrue(is_default_name("") and is_default_name(" {name} ") and not is_default_name("plot"))
        vals = self.mesh.defaults()
        self.assertEqual(output_path(self.mesh, Path("bust.stl"), vals, fmt=".obj").name, f"bust_grid{vals['n']}.obj")

    def test_one_file_takes_the_name_given(self):
        src = self.tmp / "in" / "head.svg"
        self.assertEqual(output_path(self.svg, src, None, "folder", str(self.out), name="My plot"),
                         self.out / "My plot.svg")
        self.assertEqual(output_path(self.svg, src, name="final.svg").name, "final.svg")     # typed extension dropped
        self.assertEqual(output_path(self.svg, src, name="v1.2").name, "v1.2.svg")           # a dot is not one
        self.assertEqual(output_path(self.svg, src, name="{stem}_A3_{date}").name, "head_A3_" +
                         output_path(self.svg, src, name="{date}").stem + ".svg")
        self.assertEqual(self.plan(self.items("head.svg"), "plot"), ["plot.svg"])           # one file: no number
        self.assertEqual(self.plan(self.items("head.svg"), "{name}_v2"), ["head--nooverlap_v2.svg"])

    def test_a_mesh_name_takes_the_chosen_format(self):
        src = Path("bust.stl")
        vals = self.mesh.defaults()
        self.assertEqual(output_path(self.mesh, src, vals, fmt=".ply", name="cubes").name, "cubes.ply")
        self.assertEqual(output_path(self.mesh, src, vals, fmt=".ply", name="cubes.ply").name, "cubes.ply")
        self.assertEqual(output_path(self.mesh, src, vals, fmt=".obj", name="cubes.stl").name, "cubes.obj")
        self.assertEqual(output_path(self.mesh, src, {**vals, "n": 5}, name="{stem}_{n}x").name, "bust_5x.stl")

    def test_one_name_for_several_files_numbers_them(self):
        self.assertEqual(self.plan(self.items("a.svg", "b.svg", "c.svg"), "series"),
                         ["series-1.svg", "series-2.svg", "series-3.svg"])
        many = self.plan(self.items(*(f"f{i}.svg" for i in range(12))), "series")
        self.assertEqual((many[0], many[9], many[11]), ("series-01.svg", "series-10.svg", "series-12.svg"))
        self.assertEqual(self.plan(self.items("a.svg", "b.svg"), "series_{date}"),
                         [f"series_{TODAY}-1.svg", f"series_{TODAY}-2.svg"])

    def test_a_name_that_differs_per_file_is_not_numbered_again(self):
        self.assertEqual(self.plan(self.items("a.svg", "b.svg"), "plot_{stem}"), ["plot_a.svg", "plot_b.svg"])
        self.assertEqual(self.plan(self.items("a.svg", "b.svg"), "plot_{index}"), ["plot_1.svg", "plot_2.svg"])
        self.assertEqual(self.plan(self.items("a.svg", "b.svg"), "{name}"),
                         ["a--nooverlap.svg", "b--nooverlap.svg"])

    def test_two_inputs_never_meet_on_one_file(self):
        same = [(self.tmp / "x" / "head.svg", {}), (self.tmp / "y" / "head.svg", {}), (self.tmp / "z" / "foot.svg", {})]
        self.assertEqual(self.plan(same), ["head--nooverlap-1.svg", "head--nooverlap-2.svg", "foot--nooverlap.svg"])
        self.assertEqual(self.plan(same, "{stem}_plot"), ["head_plot-1.svg", "head_plot-2.svg", "foot_plot.svg"])
        self.assertEqual(self.plan(same, mode="next"),                 # in their own folders they do not meet
                         ["head--nooverlap.svg", "head--nooverlap.svg", "foot--nooverlap.svg"])

    def test_an_output_never_lands_on_an_input(self):
        d = self.tmp / "in"
        self.assertEqual(output_path(self.svg, d / "a.svg", name="{stem}").name, "a-1.svg")
        # nor on another input of the batch: b's output would be a.svg
        got = plan_outputs(self.svg, [(d / "a.svg", {}), (d / "b.svg", {})], name="a", today=TODAY)
        self.assertNotIn(d / "a.svg", got)
        self.assertEqual(len({p.name.lower() for p in got}), 2)

    def test_bad_names_are_explained(self):
        self.assertEqual(name_error(self.svg, ""), "")
        self.assertEqual(name_error(self.svg, "{stem}_{index}_{date}_{name}"), "")
        self.assertEqual(name_error(self.mesh, "{stem}_{n}"), "")                # a setting's key
        self.assertIn("{size}", name_error(self.svg, "{size}"))
        self.assertIn("not closed", name_error(self.svg, "plot_{stem"))
        self.assertIn("cannot hold", name_error(self.svg, "plots/a"))
        self.assertIn("cannot hold", name_error(self.svg, "a:b"))
        self.assertIn("empty", name_error(self.svg, ".svg"))

    def test_names_are_safe_on_every_system(self):
        self.assertEqual(custom_name(self.svg, Path("a.svg"), {}, "con"), "con_.svg")
        self.assertEqual(custom_name(self.svg, Path("a.svg"), {}, "plot. "), "plot.svg")
        self.assertEqual(custom_name(self.mesh, Path("a.stl"), {"n": "a/b"}, "x{n}"), "xa_b.stl")

    def test_setups_rule_applies_to_names_of_ones_own(self):
        d = self.folder("existing")
        src = samples.svg(d)
        first = output_path(self.svg, src, name="plot")
        first.write_text("old")
        plan, exists = prefs.plan({"a": first}, "ask")
        self.assertEqual(exists, [first])
        plan, exists = prefs.plan({"a": first}, "suffix", "20261126-101500")
        self.assertEqual((plan["a"].name, exists), ("plot_20261126-101500.svg", []))

    def test_command_line_out_name(self):
        from atlas_toolkit.core.cli import main
        d = self.folder("cli")
        a = samples.svg(d)
        b = a.with_name("second.svg")
        shutil.copy(a, b)
        out = self.folder("cli-out")
        self.assertEqual(main(["run", "svg-overlap-cleaner", str(a), str(b), "-q", "--out-dir", str(out),
                               "--out-name", "series"]), 0)
        made = sorted(p.name for p in out.glob("*.svg"))
        self.assertEqual(made, ["series-1.svg", "series-2.svg"])
        self.assertIn(b"<desc>svg-overlap-cleaner</desc>", (out / "series-1.svg").read_bytes()[:600])
        self.assertEqual(main(["run", "svg-overlap-cleaner", str(a), "-q", "--out-name", "a/b"]), 2)

    def test_a_tool_keeps_its_file_name(self):
        from atlas_toolkit.core.settings import ToolSettings
        cfg = self.folder("cfg")
        s = ToolSettings(self.svg, cfg)
        self.assertEqual(s.out_name, "{name}")
        s.out_name = "  plot_{stem} "
        s.save()
        self.assertEqual(ToolSettings(self.svg, cfg).out_name, "plot_{stem}")
        s.out_name = ""
        self.assertEqual(s.out_name, "{name}")

    def folder(self, name: str) -> Path:
        d = self.tmp / name
        d.mkdir(parents=True, exist_ok=True)
        return d


if __name__ == "__main__":
    unittest.main()
