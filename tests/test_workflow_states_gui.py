"""
Steps turned off or bypassed on the Workflows page, offscreen: the cards' tick boxes, M and B, the right-click
actions, the inspector's notice, undo, and a run that saves only the branch that is on. Temporary folders only.
"""
import _isolate  # first: settings and caches stay in a temporary folder
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class WorkflowStateGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="atlas_wfstate_gui_"))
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
        cls.win.resize(1400, 900)
        cls.win.show()

    @classmethod
    def tearDownClass(cls):
        cls.win.close()
        cls.ctx.bridge.shutdown()
        cls.leave_home()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def wait(self, cond, timeout=180.0):
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            self.app.processEvents()
            if cond():
                return
            time.sleep(0.02)
        self.fail("timed out")

    def folder(self, name: str) -> Path:
        d = self.tmp / name
        d.mkdir(exist_ok=True)
        return d

    def page(self, name: str):
        from atlas_toolkit.core import workflow as W
        page = self.win.open_workflow()
        page._set_workflow(W.Workflow(name=name), None)
        page.queue.clear()
        page.files.clear()
        page._update_controls()
        return page

    def chain(self, page, out: Path):
        """Mesh input → Shatter → Hatch Maker → Save (into `out`)."""
        a = page.add_entry("input:mesh")
        s = page.add_entry("tool:mesh-shatter")
        h = page.add_entry("tool:stl-hatch-maker")
        o = page.add_entry("save")
        page.set_node_values(s, {"num_pieces": 6}, partial=True)
        page.set_node_values(h, {"style": "contours", "levels": 10, "draft_faces": 20000}, partial=True)
        page.set_node_attrs(o, "folder", where="folder", folder=str(out))
        return a, s, h, o

    def click_box(self, page, nid):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from atlas_toolkit.ui.workflow.canvas import box_rect
        item = page.view.nodes[nid]
        page.view.ensureVisible(item)
        self.app.processEvents()
        pos = page.view.mapFromScene(item.mapToScene(box_rect().center()))
        QTest.mouseClick(page.view.viewport(), Qt.LeftButton, Qt.NoModifier, pos)
        self.app.processEvents()

    def test_tick_box_keys_and_undo(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from atlas_toolkit.core import workflow as W
        page = self.page("Tick boxes")
        a, s, h, o = self.chain(page, self.folder("tick-out"))
        page.select(h)
        self.click_box(page, s)
        self.assertEqual(page.wf.nodes[s].state, W.OFF)
        self.assertEqual(page.selected, h)                        # the click neither selected nor moved the card
        self.assertEqual([page.view.nodes[n].card.state for n in (s, h, o)], ["off", "upstream", "upstream"])
        self.assertEqual(page.view.nodes[s].card.chip, "off")
        self.assertIn("Mesh Shatter is off", page.view.nodes[h].toolTip())
        self.assertFalse(page.check())                            # nothing would be saved
        page.undo.undo()
        self.assertEqual(page.wf.nodes[s].state, W.ON)
        self.assertEqual(page.view.nodes[h].card.state, "on")
        page.select(s)
        page.view.setFocus()
        QTest.keyClick(page.view, Qt.Key_B)
        self.assertEqual(page.wf.nodes[s].state, W.BYPASS)
        self.assertEqual((page.view.nodes[s].card.state, page.view.nodes[s].card.own), ("bypass", "bypass"))
        self.assertTrue(page.check())
        QTest.keyClick(page.view, Qt.Key_M)                       # a bypassed step turns on
        self.assertEqual(page.wf.nodes[s].state, W.ON)
        QTest.keyClick(page.view, Qt.Key_M)
        self.assertEqual(page.wf.nodes[s].state, W.OFF)

    def test_menu_actions_and_the_inspector_notice(self):
        from PySide6.QtWidgets import QMenu, QPushButton
        from atlas_toolkit.core import workflow as W
        page = self.page("Menu")
        a, s, h, o = self.chain(page, self.folder("menu-out"))
        c = page.add_entry("tool:svg-overlap-cleaner", from_node=h)
        page.connect_nodes(c, o)

        menus = []                                                 # kept: a menu's actions die with it

        def actions(nid):
            page.select(nid)
            m = QMenu()
            menus.append(m)
            page._state_actions(m, page.wf.nodes[nid], "#888888")
            return {x.text().split("\t")[0]: x for x in m.actions()}

        acts = actions(s)
        self.assertTrue(acts["Bypass"].isEnabled())
        self.assertIn("Turn off", acts)
        acts = actions(h)                                          # mesh → SVG in front of an SVG step
        self.assertFalse(acts["Bypass"].isEnabled())
        self.assertIn("Overlap Cleaner", acts["Bypass"].toolTip())
        self.assertNotIn("Bypass", actions(o))                     # a Save is turned off, never bypassed
        actions(s)["Turn off"].trigger()
        self.assertEqual(page.wf.nodes[s].state, W.OFF)
        self.assertIn("Turn everything on", actions(h))
        page.select(h)                                             # its notice offers to turn the cause on
        button = next(b for b in page.inspector_widget.findChildren(QPushButton) if b.text() == "Turn on Mesh Shatter")
        button.click()
        self.assertEqual(page.wf.nodes[s].state, W.ON)
        page.set_states([c], W.OFF)
        page.all_on()
        self.assertTrue(all(n.state == W.ON for n in page.wf.nodes.values()))

    def test_only_the_branch_that_is_on_runs_and_saves(self):
        from atlas_toolkit.core import samples
        from atlas_toolkit.core import workflow as W
        src = samples.mesh(self.folder("branch-in"))
        out = self.folder("branch-out")
        page = self.page("Branches")
        a, s, h, o = self.chain(page, out)
        page.set_node_attrs(o, "name", name="{name}-a")
        h2 = page.add_entry("tool:stl-hatch-maker", from_node=s)
        page.set_node_values(h2, {"style": "screen", "spacing": 3.0}, partial=True)
        o2 = page.add_entry("save", from_node=h2)
        page.set_node_attrs(o2, "folder", where="folder", folder=str(out), name="{name}-b")
        page.only_saves_after(h)                                   # run one branch
        self.assertEqual((page.wf.nodes[o].state, page.wf.nodes[o2].state), (W.ON, W.OFF))
        page.add_paths([str(src)])
        self.assertTrue(page.check())
        page.run_all()
        self.assertNotIn(h2, page.states.get(str(src), {}))       # never queued
        self.wait(lambda: not page.busy() and page.idle())
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["sample_shattered_6pcs_hatch-a.svg"])
        page.set_states([o2], W.ON)
        page.set_states([s], W.BYPASS)                             # now both, without the shatter
        self.assertTrue(page.check())
        page.run_all()
        self.wait(lambda: not page.busy() and page.idle())
        self.assertEqual(sorted(p.name for p in out.iterdir()),
                         ["sample_hatch-a.svg", "sample_hatch-b.svg", "sample_shattered_6pcs_hatch-a.svg"])


if __name__ == "__main__":
    unittest.main()
