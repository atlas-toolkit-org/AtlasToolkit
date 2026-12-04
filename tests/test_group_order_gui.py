"""
The order of the tool groups in the window, offscreen (Setup › General › Tool groups): the side bar, the top bar and
its arrow keys, Home, Alt+1..9 and the workflow step list follow their order live, without rebuilding (the open tool
and the folds stay); Setup's list writes the options and Reset puts the standard order back.
"""
import _isolate  # first: settings and caches stay in a temporary folder
import os
import shutil
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class GroupOrderGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="atlas_group_order_"))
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
        cls.reg = cls.ctx.registry
        cls.standard = cls.reg.group_order(None)
        cls.moved = ["image2mesh"] + [c for c in cls.standard if c != "image2mesh"]   # not first by default

    @classmethod
    def tearDownClass(cls):
        if cls.win.setup is not None:
            cls.win.setup.close()
        cls.win.close()
        cls.ctx.bridge.shutdown()
        cls.leave_home()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.addCleanup(self.standard_order)
        self.addCleanup(self.close_setup)

    def close_setup(self):
        if self.win.setup is not None:
            self.win.setup.close()
        self.app.processEvents()

    def standard_order(self):
        for key, value in (("tool_group_order", []), ("workflow_group_order", []), ("workflow_group_follow", True)):
            self.ctx.set_pref(key, value)
        self.app.processEvents()

    def heading(self, cat: str) -> str:
        from atlas_toolkit.core.tool import CATEGORIES
        return CATEGORIES[cat][0]

    def headings(self, order) -> list[str]:
        return [self.heading(c) for c in self.reg.group_order(order)]

    def laid_out(self, layout, widgets) -> list:
        """`widgets` in the order a layout holds them."""
        return sorted(widgets, key=layout.indexOf)

    def step_groups(self) -> list[str]:
        tree = self.win.workflows.library.tree
        return [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())]

    # ------------------------------------------------------------------ the Tools tab
    def test_side_bar_top_bar_home_and_alt_keys_follow_the_tools_order(self):
        win = self.win
        heads = self.headings(None)
        self.assertEqual([c for c, *_ in win.sidebar.groups], heads)          # standard by default
        self.assertEqual(list(win.toolbar.cats), heads)
        first_moved = self.reg.ordered(self.moved)[0]
        win.open_tool("mesh-twist")
        win.sidebar.toggle_group(self.heading(self.standard[0]))              # folded before the move
        self.app.processEvents()

        self.ctx.set_pref("tool_group_order", self.moved)
        self.app.processEvents()
        want = self.headings(self.moved)
        self.assertEqual(want[0], "Image → Mesh")
        sb = win.sidebar
        self.assertEqual([c for c, *_ in sb.groups], want)
        self.assertEqual(self.laid_out(sb.body, [h for _c, h, _b, _l in sb.groups]), [h for _c, h, _b, _l in sb.groups])
        tool_buttons = [b for _c, _h, bs, _l in sb.groups for b in bs]
        self.assertEqual(self.laid_out(sb.body, tool_buttons), tool_buttons)
        self.assertEqual([b._tool.id for b in tool_buttons], [t.id for t in self.reg.ordered(self.moved)])
        self.assertTrue(sb.nav["mesh-twist"].isChecked())                     # the open tool stays
        self.assertIn(self.heading(self.standard[0]), sb.collapsed)           # and the folds
        self.assertTrue(sb.nav[self.reg.ordered()[0].id].isHidden())
        self.assertEqual(sb.nav[first_moved.id]._shortcut, "Alt+1")             # Alt+n renumbered with it
        self.assertIn("Alt+1", sb.nav[first_moved.id].toolTip())
        from atlas_toolkit.ui.sidebar import quick_keys
        was_first = self.reg.ordered()[0].id                                    # pushed down past the moved group
        self.assertEqual(sb.nav[was_first]._shortcut, quick_keys(self.reg.ordered(self.moved)).get(was_first, ""))
        self.assertNotEqual(sb.nav[was_first]._shortcut, "Alt+1")
        win._quick_tool("Alt+1")
        self.assertEqual(win.current_tool, first_moved.id)

        bar = win.toolbar
        win.show()
        self.addCleanup(lambda: self.ctx.set_pref("tool_nav", "side"))
        self.ctx.set_pref("tool_nav", "top")
        self.app.processEvents()
        self.assertEqual(list(bar.cats), want)
        self.assertEqual(self.laid_out(bar.row, list(bar.cats.values())), list(bar.cats.values()))
        bar.show_panel(want[0])
        bar._beside(1)                                                          # the arrow keys' next category
        self.assertEqual(bar.opened, want[1])
        bar._beside(-1)
        bar._beside(-1)
        self.assertEqual(bar.opened, want[-1])                                 # wraps round
        bar.close_panel()

        home = win.home
        self.assertEqual(list(home.sections)[0], "Workflows")                  # Workflows stays first
        self.assertEqual(list(home.sections)[1:], want)
        heads_home = [home.sections[k]["head"] for k in home.sections]
        self.assertEqual(self.laid_out(home.lay, heads_home), heads_home)
        for k, sec in home.sections.items():                                   # each body right under its head
            self.assertEqual(home.lay.indexOf(sec["body"]), home.lay.indexOf(sec["head"]) + 1, k)
        self.assertEqual(home.cards[len(home.sections["Workflows"]["widgets"])].tool.id, first_moved.id)

        self.assertEqual(win._tools_in_order()[0].id, first_moved.id)          # Tools tab, search, Send output to
        from atlas_toolkit.ui.home import tools_for
        stl = self.tmp / "m.stl"
        stl.write_text("solid x\nendsolid x\n")
        self.assertEqual(tools_for(self.reg, [stl], order=self.ctx.group_order("tools"))[0].category, "mesh")
        self.assertNotEqual(tools_for(self.reg, [stl])[0].category, "svg")

    # ------------------------------------------------------------------ the Workflows tab
    def test_step_list_follows_its_own_order_or_the_tools_order(self):
        first = self.step_groups()[0]
        self.assertEqual(first, "WORKFLOW")
        self.assertEqual(self.step_groups()[1], self.heading(self.standard[0]).upper())
        self.ctx.set_pref("tool_group_order", self.moved)                  # following the Tools tab
        self.app.processEvents()
        self.assertEqual(self.step_groups()[:2], ["WORKFLOW", "IMAGE → MESH"])
        own = ["image"] + [c for c in self.standard if c != "image"]
        self.ctx.set_pref("workflow_group_order", own)                           # unused while following
        self.app.processEvents()
        self.assertEqual(self.step_groups()[1], "IMAGE → MESH")
        self.ctx.set_pref("workflow_group_follow", False)
        self.app.processEvents()
        self.assertEqual(self.step_groups()[1], "IMAGE → SVG")
        self.assertEqual(self.win.sidebar.groups[0][0], "Image → Mesh")         # the Tools tab keeps its own
        from atlas_toolkit.ui.workflow.library import entries
        tools = [e for e in entries(self.reg, self.ctx.group_order("workflows")) if e[0].startswith("tool:")]
        self.assertEqual(tools[0][4], "Image → SVG")                            # the Tab quick-add's list too
        self.win.workflows.quick._filter("")
        self.assertTrue(self.win.workflows.quick.list.count() > 0)

    # ------------------------------------------------------------------ Setup
    def test_setup_list_writes_the_options_and_reset_restores_them(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        d = self.win.show_setup("general")
        lst = d.group_list
        self.assertEqual(lst.ids(), self.standard)
        self.assertEqual(lst.item(0).text(), self.heading(self.standard[0]))
        self.assertRegex(lst.item(0).data(Qt.UserRole + 1), r"^\d+ tools?$")
        lst.setCurrentRow(2)
        self.assertTrue(lst.move_to_top())
        moved = self.standard[2]
        self.assertEqual(self.ctx.pref("tool_group_order")[0], moved)
        self.assertEqual(lst.current_id(), moved)                                # the selection follows the row
        self.assertEqual(self.win.sidebar.groups[0][0], self.heading(moved))   # live
        QTest.keyClick(lst, Qt.Key_Down, Qt.AltModifier)
        self.assertEqual(self.ctx.pref("tool_group_order")[1], moved)
        self.assertEqual(list(self.win.toolbar.cats)[1], self.heading(moved))
        self.assertFalse(lst.move_row(0, 0))
        self.assertEqual(lst._drop_row(lst.viewport().rect().bottomLeft())[0], lst.count())

        d.group_seg._click("workflows")                                         # the Workflows tab: following
        self.assertFalse(d.group_follow.isHidden())
        self.assertTrue(d.group_follow.isChecked())
        self.assertFalse(lst.isEnabled())
        self.assertEqual(lst.ids(), self.ctx.group_order("tools"))
        d.group_follow.setChecked(False)                                        # its own, from the Tools order
        self.assertTrue(lst.isEnabled())
        self.assertIs(self.ctx.pref("workflow_group_follow"), False)
        self.assertEqual(self.ctx.pref("workflow_group_order"), self.ctx.group_order("tools"))
        tools_before = self.ctx.pref("tool_group_order")
        lst.setCurrentRow(lst.count() - 1)
        last = lst.current_id()
        lst.move_to_top()
        self.assertEqual(self.ctx.pref("workflow_group_order")[0], last)
        self.assertEqual(self.ctx.pref("tool_group_order"), tools_before)       # the Tools order is untouched
        self.assertEqual(self.step_groups()[1], self.heading(last).upper())
        d.default_group_order()
        self.assertEqual(self.ctx.pref("workflow_group_order"), [])
        self.assertEqual(lst.ids(), self.standard)
        d.group_seg._click("tools")
        self.assertTrue(d.group_follow.isHidden())
        self.assertEqual(lst.ids(), self.ctx.group_order("tools"))

        self.assertTrue(d.reset_options(ask=False))                             # Reset: the standard order back
        self.app.processEvents()
        self.app.processEvents()
        self.assertEqual(self.ctx.pref("tool_group_order"), [])
        self.assertIs(self.ctx.pref("workflow_group_follow"), True)
        self.assertEqual([c for c, *_ in self.win.sidebar.groups], self.headings(None))
        self.assertEqual(list(self.win.toolbar.cats), self.headings(None))
        self.assertEqual(list(self.win.home.sections)[1:], self.headings(None))
        self.assertEqual(self.win.sidebar.nav[self.reg.ordered()[0].id]._shortcut, "Alt+1")
        self.assertEqual(self.win.setup.group_list.ids(), self.standard)       # the window shown afresh

    def test_setup_general_tab_still_fits_its_smallest_size(self):
        d = self.win.show_setup("general")
        d.resize(d.minimumSize())
        self.app.processEvents()
        page = d.tabs.currentWidget()
        self.assertLessEqual(page.widget().width(), page.viewport().width())
        d.group_seg._click("workflows")
        self.app.processEvents()
        self.assertLessEqual(page.widget().width(), page.viewport().width())


if __name__ == "__main__":
    unittest.main()
