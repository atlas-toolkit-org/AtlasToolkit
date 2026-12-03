"""
The Workflows page's controls folded and in a window of their own, and moving between many workflows (arrows, the
list), offscreen. Temporary folders only.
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


class WorkflowControlsGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="atlas_wfcontrols_gui_"))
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
        cls.win.quiet_close = True
        cls.win.close()
        cls.ctx.bridge.shutdown()
        cls.leave_home()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def settle(self, n: int = 5):
        for _ in range(n):
            self.app.processEvents()
            time.sleep(0.01)

    def page(self):
        page = self.win.open_workflow()
        self.settle()
        return page

    def tearDown(self):
        page = self.win.workflows
        page.set_controls_detached(False)
        page.set_controls_collapsed(False)
        page._replace_docs([])
        self.settle()

    # ------------------------------------------------------------------ fold
    def test_folded_controls_keep_the_next_thing_to_do(self):
        from atlas_toolkit.core import workflow as W
        page = self.page()
        panel = page.run_panel
        tall = panel.sizeHint().height()
        page.set_controls_collapsed(True)
        self.settle()
        self.assertTrue(panel.body.isHidden())
        self.assertFalse(panel.btn_quick.isHidden())
        self.assertLess(panel.sizeHint().height(), tall / 2, "folded to one line")
        self.assertTrue(self.ctx.settings.get("workflow_controls_collapsed"))
        # empty: Check is the bright one but cannot be pressed
        self.assertEqual(panel.btn_quick.text(), "Check")
        self.assertFalse(panel.btn_quick.isEnabled())
        # checked: the folded line is Run
        page._set_workflow(W.Workflow(name="Folded"), None)
        page.checked = True
        page._update_controls()
        self.assertIs(panel.target(), page.btn_run)
        self.assertEqual(panel.btn_quick.text(), page.btn_run.text())
        self.assertEqual(panel.btn_quick.property("variant"), "primary")
        # while this workflow runs: Cancel
        page.btn_cancel.setVisible(True)
        panel.sync()
        self.assertEqual(panel.btn_quick.text(), "Cancel")
        with mock.patch.object(page, "cancel") as cancel:
            page.btn_cancel.clicked.disconnect()
            page.btn_cancel.clicked.connect(page.cancel)
            panel.btn_quick.click()
            cancel.assert_called_once()
        page.btn_cancel.setVisible(False)
        page.set_controls_collapsed(False)
        self.assertFalse(panel.body.isHidden())
        self.assertTrue(panel.btn_quick.isHidden())

    # ------------------------------------------------------------------ detach
    def test_detached_controls_have_a_window_and_dock_back(self):
        from PySide6.QtGui import QCloseEvent
        page = self.page()
        panel = page.run_panel
        before = page.scroll.height()
        page.set_controls_detached(True)
        self.settle()
        w = page.controls_window
        self.assertIsNotNone(w)
        self.assertIs(panel.window(), w, "the same panel, in its own window")
        self.assertTrue(w.isVisible())
        self.assertTrue(self.ctx.settings.get("workflow_controls_detached"))
        self.assertGreater(page.scroll.height(), before, "the step settings get the inspector's height")
        # the buttons still work from there
        with mock.patch.object(page, "check") as check:
            page.btn_check.clicked.disconnect()
            page.btn_check.clicked.connect(page.check)
            page.btn_check.setEnabled(True)
            page.btn_check.click()
            check.assert_called_once()
        # folded in the window: the window is one line high
        tall = w.height()
        page.set_controls_collapsed(True)
        self.settle()
        self.assertLess(w.height(), tall)
        page.set_controls_collapsed(False)
        # another page: the window goes with the Workflows page, and comes back with it
        self.win.show_home()
        self.settle()
        self.assertFalse(w.isVisible())
        self.page()
        self.assertTrue(w.isVisible())
        # its place is remembered
        page._save_controls_place()
        self.assertTrue(self.ctx.settings.get("workflow_controls_geometry"))
        # closed by the user: docked back under the step settings
        e = QCloseEvent()
        e.setAccepted(True)
        with mock.patch.object(QCloseEvent, "spontaneous", return_value=True):
            w.closeEvent(e)
        self.settle()
        self.assertFalse(panel.detached)
        self.assertIs(panel.window(), self.win)
        self.assertFalse(self.ctx.settings.get("workflow_controls_detached"))

    def test_folded_and_detached_come_back_next_time(self):
        from atlas_toolkit.core.history import History
        from atlas_toolkit.core.settings import AppSettings
        from atlas_toolkit.ui.bridge import JobBridge
        from atlas_toolkit.ui.context import AppContext
        from atlas_toolkit.ui.shell import MainWindow
        settings = AppSettings(self.tmp / "cfg-again")
        settings.set("workflow_controls_collapsed", True)
        settings.set("workflow_controls_detached", True)
        ctx = AppContext(self.ctx.registry, settings, JobBridge(), History(self.tmp / "h2.jsonl"))
        win = MainWindow(ctx)
        try:
            win.resize(1400, 900)
            win.show()
            page = win.open_workflow()
            self.settle()
            self.assertTrue(page.run_panel.collapsed)
            self.assertTrue(page.run_panel.detached)
            self.assertTrue(page.controls_window.isVisible())
        finally:
            win.quiet_close = True
            win.close()
            ctx.bridge.shutdown()

    def test_the_detached_window_lands_on_a_screen(self):
        from atlas_toolkit.ui.workflow.controls import on_screen
        page = self.page()
        self.ctx.settings.set("workflow_controls_geometry", "not hex")
        page.set_controls_detached(True)
        self.settle()
        self.assertTrue(on_screen(page.controls_window.frameGeometry()))

    # ------------------------------------------------------------------ many workflows
    def test_arrows_and_list_move_between_workflows(self):
        page = self.page()
        self.assertTrue(page.btn_prev_doc.isHidden(), "one workflow: no arrows")
        self.assertTrue(page.btn_docs.isHidden())
        for _ in range(3):
            page.new_workflow()
        self.settle()
        self.assertEqual(len(page.docs), 4)
        self.assertFalse(page.btn_next_doc.isHidden())
        self.assertEqual(page.btn_docs.text(), "4")
        self.assertEqual(page.doc_index(), 3)
        page.btn_next_doc.click()
        self.assertEqual(page.doc_index(), 0, "wraps round")
        page.btn_prev_doc.click()
        self.assertEqual(page.doc_index(), 3)
        self.assertIn(page.docs[0].name, page.btn_next_doc.toolTip())
        m = page.doc_menu()
        self.assertEqual([a.text() for a in m.acts], [d.name for d in page.docs])
        self.assertEqual([a.isChecked() for a in m.acts], [False, False, False, True])
        self.assertFalse(hasattr(m, "field"), "a filter only with many")
        m.acts[1].trigger()
        self.assertEqual(page.doc_index(), 1)
        self.assertEqual(page.doc_tabs.currentIndex(), 1)

    def test_the_list_filters_many_workflows(self):
        page = self.page()
        for _ in range(9):
            page.new_workflow()
        page.set_workflow_attrs(name="Hatch and clean")
        m = page.doc_menu()
        self.assertTrue(hasattr(m, "field"))
        m.field.setText("hatch")
        shown = [a for a in m.acts if a.isVisible()]
        self.assertEqual([a.text() for a in shown], ["Hatch and clean"])
        self.assertLess(len(shown), len(m.acts))
        m.field.setText("")
        self.assertTrue(all(a.isVisible() for a in m.acts))


if __name__ == "__main__":
    unittest.main()
