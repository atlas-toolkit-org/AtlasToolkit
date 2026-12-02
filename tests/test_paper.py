"""
Paper sizes and units: one list of sheets for every tool that lays a drawing out on paper, a custom size everywhere,
lengths kept in mm whatever the inspector shows them in (core/units.py, geom/paper.py, Length in core/params.py).
"""
import _isolate  # first: settings and caches stay in a temporary folder
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from atlas_toolkit.core import prefs, units
from atlas_toolkit.core.params import Choice, Length, resolve
from atlas_toolkit.core.registry import registry
from atlas_toolkit.geom import paper
from atlas_toolkit.geom.camera import frame_of

REG = registry()
PAPER_TOOLS = [t for t in REG.ordered() if any(p.key == "paper" for p in t.param_list)]
MESH2SVG = [t for t in REG.ordered() if t.category == "mesh2svg"]


class UnitTests(unittest.TestCase):
    def test_conversions(self):
        self.assertEqual(units.to_mm(8.5, "in"), 215.9)
        self.assertEqual(units.to_mm(29.7, "cm"), 297.0)
        self.assertAlmostEqual(units.from_mm(25.4, "in"), 1.0)
        self.assertEqual(units.fmt_size(297, 420, "mm"), "297 × 420 mm")
        self.assertEqual(units.fmt_size(8.5 * 25.4, 11 * 25.4, "in"), "8.5 × 11 in")

    def test_systems_and_picked_units(self):
        self.assertEqual(units.base_unit("metric"), "mm")
        self.assertEqual(units.base_unit("imperial"), "in")
        self.assertEqual(units.pick_unit("metric", "cm"), "cm")
        self.assertEqual(units.pick_unit("imperial", "cm"), "in")      # a metric unit is not offered in imperial
        self.assertEqual(units.pick_unit("nonsense", None), "mm")
        self.assertEqual(units.step("in", 1.0), 0.05)
        self.assertEqual(units.step("cm", 1.0), 0.1)

    def test_the_option(self):
        self.assertEqual(prefs.DEFAULTS["units"], "metric")
        self.assertEqual(prefs.get({"units": "imperial"}, "units"), "imperial")
        self.assertEqual(prefs.get({"units": "furlongs"}, "units"), "metric")


class PaperTests(unittest.TestCase):
    def test_every_paper_tool_offers_the_same_sheets_and_a_custom_size(self):
        self.assertGreaterEqual(len(MESH2SVG), 6)
        self.assertTrue({t.id for t in MESH2SVG} <= {t.id for t in PAPER_TOOLS})
        want = list(paper.PAPERS) + [paper.CUSTOM]
        for t in PAPER_TOOLS:
            ps = {p.key: p for p in t.param_list}
            with self.subTest(tool=t.id):
                self.assertEqual([v for v, _ in ps["paper"].pairs()], want)
                self.assertIsNotNone(ps["paper"].unit_pairs)
                for key in ("paper_width", "paper_height", "margin"):
                    self.assertIsInstance(ps[key], Length)
                    self.assertEqual(ps[key].unit, "mm")

    def test_every_family_lists_every_sheet_once(self):
        listed = [k for fam in paper.FAMILIES.values() for k in fam]
        self.assertEqual(sorted(listed), sorted(paper.PAPERS))
        for system in units.SYSTEMS:
            keys = [x[0] for x in paper.pairs(system) if x is not None]
            self.assertEqual(sorted(keys), sorted(want for want in list(paper.PAPERS) + [paper.CUSTOM]))
        self.assertEqual(paper.pairs("imperial")[0][0], "Letter")
        self.assertEqual(paper.pairs("metric")[0][0], "A5")
        self.assertEqual(paper.label("A3", "imperial"), "A3 · 11.7 × 16.5 in")
        self.assertEqual(paper.label("9×12 in", "imperial"), "9 × 12 in")

    def test_custom_sheets_reach_the_frame(self):
        for t in PAPER_TOOLS:
            p = resolve(t.param_list, {"paper": "Custom", "paper_width": 215.9, "paper_height": 279.4,
                                       "orientation": "landscape"})
            with self.subTest(tool=t.id):
                self.assertEqual(paper.sheet_of(p), (279.4, 215.9))
                self.assertEqual(frame_of(p).sheet, (279.4, 215.9))
        self.assertEqual(paper.describe({"paper": "Custom", "paper_width": 215.9, "paper_height": 279.4}),
                         "Custom 215.9 × 279.4 mm portrait")
        with self.assertRaises(ValueError):
            paper.sheet("B7")

    def test_old_settings_keep_their_sheet(self):
        for key in ("A5", "A4", "A3", "A2", "A1", "30×40", "50×70"):     # the sheets before 2.6.0: never renamed
            self.assertIn(key, paper.PAPERS)


class FormTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        from atlas_toolkit.ui.widgets.units import unit_state
        unit_state().configure("metric")

    def test_lengths_are_shown_in_units_and_kept_in_mm(self):
        from atlas_toolkit.ui.theme import Theme
        from atlas_toolkit.ui.widgets.param_form import ParamForm
        from atlas_toolkit.ui.widgets.units import unit_state
        picked = []
        unit_state().configure("metric", None, picked.append)
        tool = REG.get("stipple")
        form = ParamForm(tool, Theme("dark"))
        form.set_values({"paper": "Custom", "paper_width": 210.0, "paper_height": 297.0, "margin": 18.0})
        w, h, m = (form.fields[k] for k in ("paper_width", "paper_height", "margin"))
        self.assertEqual(w.widgets[0].text(), "210.0")
        self.assertEqual(m.widgets[0].text(), "18.0 mm")

        unit_state().set_system("imperial")            # shown in inches, nothing rounded by being looked at
        self.assertEqual(w.widgets[0].text(), "8.27 in")
        self.assertFalse(w.unit_combo.isVisibleTo(form))
        self.assertEqual(form.values()["paper_width"], 210.0)
        self.assertEqual(form.values()["margin"], 18.0)
        self.assertEqual(form.fields["paper"].widgets[0].itemData(0), "Letter")
        self.assertEqual(form.fields["paper"].widgets[0].currentData(), "Custom")
        w.widgets[0].setValue(8.5)
        self.assertEqual(form.values()["paper_width"], 215.9)

        unit_state().set_system("metric")
        w.unit_combo.activated.emit(w.unit_combo.findData("cm"))   # one picker sets both
        self.assertEqual(picked, ["cm"])
        self.assertEqual(h.widgets[0].text(), "29.70")
        self.assertEqual(h.unit_combo.currentData(), "cm")
        self.assertEqual(m.widgets[0].text(), "18.0 mm")            # margins keep the system's own unit
        self.assertEqual(form.values()["paper_height"], 297.0)


if __name__ == "__main__":
    unittest.main()
