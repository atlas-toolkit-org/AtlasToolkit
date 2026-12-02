"""
Ticked files (ui/widgets/file_queue.py): every row of a file list has a tick box and only ticked files run; the
header's box ticks all or none, right-click and Space tick the selected rows, and Run says "2 / 5 files" when only some
are ticked. Offscreen, no files needed (the pages' runs are tested in test_project_gui.py).
"""
import _isolate  # noqa: F401
import unittest

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QMenu

from atlas_toolkit.ui.theme import Theme
from atlas_toolkit.ui.widgets.file_queue import FileQueue, run_label


class Ticks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.q = FileQueue(Theme("dark"), [], "drop here")
        self.events = []
        self.q.ticks_changed.connect(lambda: self.events.append(1))
        for k in "abc":
            self.q.add_row(k, f"{k}.svg")

    def test_rows_come_ticked_and_untick_one_by_one(self):
        self.assertEqual(self.q.ticked_keys(), ["a", "b", "c"])
        self.assertEqual(self.q.tick_all.checkState(), Qt.Checked)
        self.assertEqual(self.events, [], "adding rows is not a tick")
        self.q.topLevelItem(1).setCheckState(0, Qt.Unchecked)        # the row's own box
        self.assertEqual((self.q.ticked_keys(), self.q.unticked_keys()), (["a", "c"], {"b"}))
        self.assertEqual(self.q.tick_all.checkState(), Qt.PartiallyChecked)
        self.assertEqual(len(self.events), 1)
        self.q.topLevelItem(1).setText(0, "renamed.svg")               # not a tick
        self.assertEqual(len(self.events), 1)
        self.q.add_row("d", "d.svg", ticked=False)
        self.assertFalse(self.q.is_ticked("d"))

    def test_header_box_menu_and_space(self):
        self.q.tick_all.click()                                         # all ticked: none
        self.assertEqual(self.q.ticked_keys(), [])
        self.assertEqual(self.q.tick_all.checkState(), Qt.Unchecked)
        self.q.tick_all.click()                                         # then all
        self.assertEqual(self.q.ticked_keys(), ["a", "b", "c"])
        self.q.topLevelItem(2).setSelected(True)
        m = QMenu()
        self.q.tick_actions(m)
        acts = {a.text(): a for a in m.actions()}
        self.assertEqual(list(acts), ["Tick only this file", "Tick this file", "Untick this file"])
        self.assertFalse(acts["Tick this file"].isEnabled())
        acts["Tick only this file"].trigger()
        self.assertEqual(self.q.ticked_keys(), ["c"])
        self.q.topLevelItem(0).setSelected(True)                        # a and c selected: a unticked
        self.q.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier, " "))
        self.assertEqual(self.q.ticked_keys(), ["a", "c"])
        self.q.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier, " "))
        self.assertEqual(self.q.ticked_keys(), [], "all selected ticked: Space unticks them")

    def test_removing_rows_keeps_the_header_true(self):
        self.q.set_ticked(["b"], False)
        self.q.takeTopLevelItem(1)
        self.assertEqual(self.q.tick_all.checkState(), Qt.Checked)
        self.q.clear()
        self.assertTrue(self.q.tick_all.isHidden())

    def test_run_label(self):
        self.assertEqual(run_label("Run", 0, 0), "Run")
        self.assertEqual(run_label("Run", 5, 5), "Run  ·  5 files")
        self.assertEqual(run_label("Run", 1, 1), "Run  ·  1 file")
        self.assertEqual(run_label("Run", 2, 5), "Run  ·  2 / 5 files")
        self.assertEqual(run_label("Run", 0, 3), "Run  ·  0 / 3 files")


if __name__ == "__main__":
    unittest.main()
