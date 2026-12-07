"""What the 3D views ask of the graphics driver. A long session of previews and settings changes made the whole
Windows desktop drag until the driver was reset: the views re-uploaded the model on every change, left old buffers to
Python's collector and compiled programs they never deleted. These tests keep that work down."""
import _isolate  # first: settings and caches stay in a temporary folder
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import trimesh
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from atlas_toolkit.core.tool import InputInfo
from atlas_toolkit.geom import mesh as gm
from atlas_toolkit.ui.theme import Theme
from atlas_toolkit.ui.widgets import mesh_view
from atlas_toolkit.ui.widgets.mesh_view import MeshView, gl, release_items


class _Buffer:
    def __init__(self, created=True):
        self.created, self.destroyed = created, False

    def isCreated(self):
        return self.created and not self.destroyed

    def destroy(self):
        self.destroyed = True


class _Item:
    def __init__(self):
        self.m_vbo_position, self.m_vbo_color, self.m_ibo_faces = _Buffer(), _Buffer(), _Buffer(created=False)
        self.name = "not a buffer"


class _View:
    def __init__(self, valid):
        self.valid, self.removed, self.calls = valid, [], []

    def removeItem(self, item):
        self.removed.append(item)

    def isValid(self):
        return self.valid

    def makeCurrent(self):
        self.calls.append("current")

    def doneCurrent(self):
        self.calls.append("done")


class ReleaseTests(unittest.TestCase):
    def test_removed_items_free_their_buffers_at_once(self):
        view, items = _View(valid=True), [_Item(), _Item()]
        release_items(view, items)
        self.assertEqual(view.removed, items)
        for it in items:
            self.assertTrue(it.m_vbo_position.destroyed and it.m_vbo_color.destroyed)
            self.assertFalse(it.m_ibo_faces.destroyed, "a buffer never made is left alone")
        self.assertEqual(view.calls, ["current", "done"], "one context switch for the lot")

    def test_a_view_that_never_drew_only_forgets_them(self):
        view, item = _View(valid=False), _Item()
        release_items(view, [item])
        self.assertEqual(view.removed, [item])
        self.assertEqual(view.calls, [])
        self.assertFalse(item.m_vbo_position.destroyed)

    def test_nothing_to_release_touches_no_context(self):
        view = _View(valid=True)
        release_items(view, [])
        self.assertEqual(view.calls, [])

    def test_buffers_are_found_by_what_they_do(self):
        self.assertEqual(len(mesh_view.gpu_buffers(_Item())), 3)


@unittest.skipIf(gl is None, "no pyqtgraph.opengl")
class RedrawTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.leave_home = _isolate.fresh_home()
        cls.app = QApplication.instance() or QApplication([])

    @classmethod
    def tearDownClass(cls):
        cls.app.processEvents()
        cls.leave_home()

    def setUp(self):
        self.view = MeshView(Theme("dark"))
        self.data = gm.preview(trimesh.creation.icosphere(subdivisions=2))

    def test_the_mesh_on_show_is_not_uploaded_again(self):
        """A page shows its selection again after every settings change: the same mesh keeps its items."""
        self.view.show_mesh(self.data)
        before = list(self.view.items)
        self.assertTrue(before)
        self.view.show_mesh(self.data, keep_view=True)
        self.assertEqual([id(i) for i in self.view.items], [id(i) for i in before])

    def test_a_new_mesh_a_new_display_or_a_new_look_is_drawn_again(self):
        self.view.show_mesh(self.data)
        first = list(self.view.items)
        self.view.show_mesh(gm.preview(trimesh.creation.icosphere(subdivisions=2)), keep_view=True)
        second = list(self.view.items)
        self.assertNotIn(id(second[0]), {id(i) for i in first})
        self.view.set_display(style="wire")
        third = list(self.view.items)
        self.assertNotIn(id(third[0]), {id(i) for i in second})
        self.view.set_art("blueprint")
        self.assertNotIn(id(self.view.items[0]), {id(i) for i in third})

    def test_showing_nothing_lets_the_items_go(self):
        self.view.show_mesh(self.data)
        self.view.show_mesh(None)
        self.assertEqual(self.view.items, [])
        self.view.show_mesh(self.data)
        self.assertTrue(self.view.items, "the same mesh after nothing is drawn again")


@unittest.skipIf(gl is None, "no pyqtgraph.opengl")
class EditorProgramTests(unittest.TestCase):
    """The plane and shape editors made new shader programs for every input; pyqtgraph never deletes one."""

    @classmethod
    def setUpClass(cls):
        cls.leave_home = _isolate.fresh_home()
        cls.app = QApplication.instance() or QApplication([])

    @classmethod
    def tearDownClass(cls):
        cls.app.processEvents()
        cls.leave_home()

    def _page(self):
        from atlas_toolkit.tools.mesh_mirror import TOOL
        from atlas_toolkit.tools.mesh_mirror.viewer import MirrorView
        from atlas_toolkit.ui.widgets.param_form import ParamForm

        class Page(QWidget):
            def __init__(self):
                super().__init__()
                self.tool, self.theme = TOOL, Theme("dark")
                self.form = ParamForm(TOOL, self.theme)
                self.form.set_values(TOOL.defaults())
                self.debounce = QTimer(self)
                self.viewer = MirrorView(self)
                QVBoxLayout(self).addWidget(self.viewer)

            def values(self):
                return self.form.values()

            def _settings_changed(self):
                pass
        return Page()

    @staticmethod
    def _info(path, size):
        mesh = trimesh.creation.box(extents=(size, size + 2, size + 4))
        return InputInfo(path, "mesh", preview={"views": [{"kind": "mesh", "mesh": gm.preview(mesh)}]})

    def test_a_new_input_reuses_the_editor_s_programs(self):
        page = self._page()
        editor = page.viewer
        editor.set_input("a.stl", self._info("a.stl", 10))
        if not editor.mesh_items:
            self.skipTest("the editor draws nothing here")
        first = [it.opts["shader"] for it in editor.mesh_items]
        editor.set_input("b.stl", self._info("b.stl", 20))
        second = [it.opts["shader"] for it in editor.mesh_items]
        self.assertEqual([id(s) for s in first], [id(s) for s in second])

    def test_a_new_context_gets_new_programs(self):
        page = self._page()
        editor = page.viewer
        editor.set_input("a.stl", self._info("a.stl", 10))
        if not editor.mesh_items:
            self.skipTest("the editor draws nothing here")
        first = [it.opts["shader"] for it in editor.mesh_items]
        editor.shaders = {}                      # what the canvas does when Qt gives it a new context
        editor.rebuild_meshes()
        second = [it.opts["shader"] for it in editor.mesh_items]
        self.assertTrue(all(a is not b for a, b in zip(first, second)))


if __name__ == "__main__":
    unittest.main()
