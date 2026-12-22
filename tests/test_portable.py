"""A portable copy: the folder beside the app, what it warns about (core/portable.py, ui/portable.py), the depth models
and environment inside it, and the ZIP scripts/package.py makes. An installed copy must meet none of it."""
import _isolate  # first: settings and caches stay in a temporary folder

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from test_packaging import ROOT, script

from atlas_toolkit.core import gpu, paths, portable, updates
from atlas_toolkit.core.paths import venv_python
from atlas_toolkit.geom import depth
from atlas_toolkit.geom import depth_runtime as dr
from atlas_toolkit.version import __version__

HF = ("HF_HOME", "HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE", "XDG_CACHE_HOME", "HF_HUB_DISABLE_XET")


class Settings(dict):
    def set(self, key, value):
        self[key] = value

    def save(self):
        raise PermissionError(13, "read-only")


class Copy(unittest.TestCase):
    """A folder that stands for a copy of the app, with or without its data folder."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="atlas_portable_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    @contextlib.contextmanager
    def running(self, home: Path):
        """The app started from `home`, with none of the variables that would send its files elsewhere."""
        env = {k: v for k, v in os.environ.items() if k != paths.HOME_ENV and k not in HF}
        user = self.tmp / "user"
        env.update({k: str(user / k) for k in ("APPDATA", "LOCALAPPDATA", "USERPROFILE", "HOME")})
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(paths, "app_home", return_value=home), \
                mock.patch.object(portable, "app_home", return_value=home):
            paths._base.cache_clear()
            try:
                yield
            finally:
                paths._base.cache_clear()

    @contextlib.contextmanager
    def built(self):
        """As the built app sees it, with the temporary folder somewhere else: these copies stand for real ones."""
        with mock.patch.object(portable, "frozen", return_value=True), \
                mock.patch.object(portable.tempfile, "gettempdir", return_value=str(self.tmp / "temporary")):
            yield

    def copy(self, name: str = "app") -> Path:
        home = self.tmp / name
        (home / paths.PORTABLE_DIR).mkdir(parents=True)
        return home


class Folders(Copy):
    def test_portable_only_with_the_folder_and_never_through_the_variable(self):
        home = self.copy()
        with self.running(home):
            self.assertEqual(paths.portable_root(), home / paths.PORTABLE_DIR)
            self.assertEqual(paths.config_dir(), paths.portable_root())
            self.assertEqual(paths.catalogue_dir(), paths.portable_root() / "catalogue")
        with self.running(home), mock.patch.dict(os.environ, {paths.HOME_ENV: str(self.tmp / "other")}):
            self.assertIsNone(paths.portable_root(), "tests and frozen checks are not portable copies")
        self.assertIsNone(paths.portable_root())

    def test_an_installed_copy_meets_none_of_it(self):
        home = self.tmp / "installed"
        home.mkdir()
        with self.running(home):
            self.assertIsNone(paths.portable_root())
            self.assertEqual(portable.notices(Settings(blender_exe=str(self.tmp / "gone" / "blender.exe"))), [])
            self.assertIsNone(dr.portable_models())
            self.assertEqual(depth.download_env(), {"HF_HUB_DISABLE_XET": "1"})
            with mock.patch.object(dr, "relocate", side_effect=AssertionError("never for an installed copy")):
                depth.runtime_python()

    def test_a_folder_made_while_the_app_runs_counts_from_the_next_start(self):
        home = self.tmp / "app"
        home.mkdir()
        with self.running(home):
            before = paths.config_dir()
            (home / paths.PORTABLE_DIR).mkdir()
            self.assertIsNone(paths.portable_root(), "the settings already go to the profile: nothing may split them")
            self.assertEqual(paths.config_dir(), before)


class Warnings(Copy):
    def listed(self, home: Path) -> None:
        """A whole copy with the list package.py writes."""
        (home / "_internal" / "lib").mkdir(parents=True)
        for name, size in (("Atlas Toolkit.exe", 9), ("_internal/python.dll", 5), ("_internal/lib/x.pyd", 7)):
            (home / name).write_bytes(b"x" * size)
        (home / "_internal" / "data.txt").write_text("not a program file", encoding="utf-8")
        text = script("package").portable_entries(home, __version__)[portable.FILES_LIST]
        (home / portable.FILES_LIST).write_text(text, encoding="utf-8")

    def test_a_whole_copy_says_nothing(self):
        home = self.copy()
        self.listed(home)
        (home / "my own tool.exe").write_bytes(b"the user's")            # beside the app: none of our business
        (home / "_internal" / "lib" / "__pycache__").mkdir()
        self.assertEqual(portable.compare(home), (0, 0))
        self.assertEqual(portable.mixed(home), "")
        with self.running(home), self.built():
            self.assertEqual(portable.notices(), [])

    def test_mixed_missing_and_changed_files(self):
        home = self.copy()
        self.listed(home)
        (home / "_internal" / "lib" / "old.pyd").write_bytes(b"old")
        self.assertEqual(portable.compare(home), (0, 1))
        self.assertIn("1 program file from another version", portable.mixed(home))
        self.assertIn(f"except {paths.PORTABLE_DIR}", portable.mixed(home), "the fix never costs the user's data")
        (home / "_internal" / "python.dll").unlink()
        (home / "Atlas Toolkit.exe").write_bytes(b"another version")
        self.assertEqual(portable.compare(home), (2, 1))
        with self.running(home), self.built():
            self.assertEqual([n.kind for n in portable.notices()], ["mixed"])

    def test_a_copy_without_the_list_is_not_judged(self):
        self.assertEqual(portable.mixed(self.copy()), "")

    def test_a_folder_that_cannot_be_written(self):
        home = self.copy()
        with self.running(home), mock.patch.object(portable.tempfile, "NamedTemporaryFile", side_effect=PermissionError), \
                mock.patch("atlas_toolkit.core.settings._write", side_effect=PermissionError):
            found = portable.notices()
        self.assertEqual([n.kind for n in found], ["unsaved"])
        self.assertIn("will be lost", found[0].text)

    def test_a_copy_started_from_inside_an_archive_program(self):
        """WinRAR and 7-Zip unpack to the temporary folder and delete it after: nothing saved there lasts."""
        home = self.copy()
        with self.running(home), mock.patch.object(portable, "frozen", return_value=True):
            with mock.patch.object(portable.tempfile, "gettempdir", return_value=str(self.tmp)):
                found = portable.notices()
            self.assertEqual([n.kind for n in found], ["unsaved"])
            self.assertIn("extract the whole ZIP", found[0].text)
            with mock.patch.object(portable.tempfile, "gettempdir", return_value=str(self.tmp / "ap")):
                self.assertEqual(portable.notices(), [], "a folder whose name only starts the same")

    def test_a_copy_from_the_zip_without_its_data_folder(self):
        home = self.copy()
        self.listed(home)
        (home / paths.PORTABLE_DIR).rmdir()
        with self.running(home):
            self.assertFalse(portable.concerned(), "not a built app")
            with mock.patch.object(portable, "frozen", return_value=True):
                self.assertTrue(portable.concerned())
                self.assertEqual([n.kind for n in portable.notices()], ["no data"])
                with mock.patch.dict(os.environ, {paths.HOME_ENV: str(self.tmp / "other")}):
                    self.assertFalse(portable.concerned(), "tests and frozen checks chose their folder")
                (home / portable.FILES_LIST).unlink()
                self.assertFalse(portable.concerned(), "an installed copy has no list")
                self.assertEqual(portable.notices(), [])

    def test_a_copy_in_onedrive_is_told_once_per_place(self):
        home = self.copy("OneDrive/Desktop/app")
        with self.running(home), mock.patch.dict(os.environ, {"OneDrive": str(self.tmp / "OneDrive")}):
            self.assertEqual([n.kind for n in portable.notices()], ["synced"])
            self.assertEqual(portable.notices(), [], "said once")
        with self.running(self.copy("elsewhere")), mock.patch.dict(os.environ, {"OneDrive": str(self.tmp / "OneDrive")}):
            self.assertEqual(portable.notices(), [])

    def test_the_update_strip_says_how_to_update_a_portable_copy(self):
        from types import SimpleNamespace

        from PySide6.QtWidgets import QApplication

        from atlas_toolkit.ui.theme import Theme
        from atlas_toolkit.ui.updates import UpdateBar
        app = QApplication.instance() or QApplication([])
        bar = UpdateBar(SimpleNamespace(theme=Theme("dark"), settings=Settings()))
        bar._show("available", "99.0.0")
        self.assertNotIn(paths.PORTABLE_DIR, bar.text.text(), "an installed copy updates with the installer")
        with self.running(self.copy()):
            bar._show("available", "99.0.0")
        self.assertIn(portable.how_to_update(), bar.text.text())
        self.assertIsNotNone(app)

    def test_moves_are_said_once_and_only_when_something_broke(self):
        home, settings = self.copy(), Settings()
        with self.running(home):
            self.assertEqual(portable.notices(settings), [], "the first start only notes the place")
        moved = self.tmp / "moved"
        home.rename(moved)
        with self.running(moved):
            self.assertEqual(portable.notices(settings), [], "a move that broke nothing")
        again = self.tmp / "again"
        moved.rename(again)
        settings.update(blender_exe=str(self.tmp / "no" / "blender.exe"), workflow_dir=str(self.tmp / "no flows"))
        with self.running(again):
            found = portable.notices(settings)
            self.assertEqual([n.kind for n in found], ["moved"])
            self.assertIn("Blender is not where you located it", found[0].text)
            self.assertIn("the workflows folder", found[0].text)
            self.assertNotIn(str(self.tmp), found[0].text, "no path of this computer on screen")
            self.assertEqual(portable.notices(settings), [], "said once")

    def test_a_check_that_fails_never_stops_the_app(self):
        with self.running(self.copy()), mock.patch.object(portable, "mixed", side_effect=RuntimeError("a bug")), \
                mock.patch.object(portable, "moved", side_effect=ValueError("a bug")):
            self.assertEqual(portable.notices(), [])

    def test_a_read_only_folder_does_not_break_the_update_check(self):
        s = Settings()
        updates.record(s, "99.0.0")
        self.assertEqual(updates.offer(s), "99.0.0")


@unittest.skipUnless(sys.platform == "win32", "Windows permissions")
class Refused(Copy):
    """A folder Windows really refuses to write to. A mocked refusal hides how long tempfile keeps trying."""
    CODE = """
import sys, tempfile
from pathlib import Path
from atlas_toolkit.core import portable, presets, settings
folder = Path(sys.argv[1])
print("said" if "cannot save" in portable.unsaved(folder) else "not said")
for write in (lambda: settings._write(folder / "app.json", {}), lambda: presets._write_json(folder / "p.json", {}),
              lambda: tempfile.mkdtemp(dir=folder)):
    try:
        write()
        print("written")
    except OSError:
        print("refused")
"""

    def test_it_is_refused_at_once_and_never_freezes(self):
        folder, everyone = self.copy() / paths.PORTABLE_DIR, "*S-1-1-0"
        subprocess.run(["icacls", str(folder), "/deny", f"{everyone}:(OI)(CI)(WD,AD)"], check=True, capture_output=True)
        try:
            env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
            done = subprocess.run([sys.executable, "-c", self.CODE, str(folder)], capture_output=True, text=True, env=env, timeout=60)
        finally:
            subprocess.run(["icacls", str(folder), "/remove:d", everyone, "/T"], check=True, capture_output=True)
        self.assertEqual(done.stdout.split(), ["said", "refused", "refused", "refused"], done.stderr)


class DepthModels(Copy):
    MODEL = "models--" + dr.server_models()[dr.default_model()][0].replace("/", "--")

    def test_they_stay_in_the_portable_folder(self):
        home = self.copy()
        with self.running(home):
            own = home / paths.PORTABLE_DIR / "models"
            self.assertEqual(depth.download_env()["HF_HOME"], str(own))
            self.assertEqual(dr.hf_hub_dir(), own / "hub")
            for key in ("HF_HOME", "HF_HUB_CACHE"):                       # a place the user chose wins
                with mock.patch.dict(os.environ, {key: str(self.tmp / "chosen")}):
                    self.assertNotIn("HF_HOME", depth.download_env())
                    self.assertIn("chosen", str(dr.hf_hub_dir()))

    def test_models_already_downloaded_are_not_downloaded_again(self):
        shared = self.tmp / "shared"
        (shared / "huggingface" / "hub" / self.MODEL).mkdir(parents=True)
        home = self.copy()
        with self.running(home), mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(shared)}):
            self.assertIsNone(dr.portable_models())
            self.assertEqual([p.name for p in dr.model_folders()], [self.MODEL])
            (home / paths.PORTABLE_DIR / "models").mkdir()                # once it has its own, it keeps to them
            self.assertEqual(dr.hf_hub_dir(), home / paths.PORTABLE_DIR / "models" / "hub")


class DepthEnvironment(Copy):
    def environment(self, rt: Path, by_atlas: bool = True) -> None:
        """A real venv whose base Python is beside it, as the installer makes them: a base that is itself a link to this
        Python is enough to see whether pyvenv.cfg is followed."""
        base = rt / "ml-runtime-base" / f"python-{dr.lock()['python_full']}"
        base.mkdir(parents=True)
        program = base / dr.folders(rt / "ml-runtime").python_exe.relative_to(base)
        program.parent.mkdir(exist_ok=True)
        program.write_bytes(b"")
        target = rt / "ml-runtime"
        venv_python(target).parent.mkdir(parents=True)
        venv_python(target).write_bytes(b"")
        (target / "pyvenv.cfg").write_text(f"home = {program.parent}\nuv = 0\nversion_info = 3.12\n", encoding="utf-8")
        if by_atlas:
            (target / dr.STAMP).write_text("{}", encoding="utf-8")

    def home_of(self, rt: Path) -> str:
        return (rt / "ml-runtime" / "pyvenv.cfg").read_text(encoding="utf-8").splitlines()[0]

    def test_a_moved_environment(self):
        rt, moved = self.tmp / "here", self.tmp / "there"
        self.environment(rt)
        self.assertEqual(dr.relocate(rt / "ml-runtime"), "", "in its place: nothing to do")
        rt.rename(moved)
        if sys.platform != "win32":
            self.assertEqual(dr.relocate(moved / "ml-runtime"), "", "its links are the system's to follow")
            return
        self.assertEqual(dr.relocate(moved / "ml-runtime"), "repaired")
        self.assertIn(str(moved), self.home_of(moved))
        self.assertIn("uv = 0\nversion_info = 3.12", (moved / "ml-runtime" / "pyvenv.cfg").read_text(encoding="utf-8"))
        self.assertEqual(dr.relocate(moved / "ml-runtime"), "")

    def test_without_its_python_only_a_new_install_helps(self):
        rt, moved = self.tmp / "here", self.tmp / "there"
        self.environment(rt)
        rt.rename(moved)
        shutil.rmtree(moved / "ml-runtime-base")
        self.assertEqual(dr.relocate(moved / "ml-runtime"), "broken")

    def test_one_made_by_hand_is_never_touched(self):
        rt, moved = self.tmp / "here", self.tmp / "there"
        self.environment(rt, by_atlas=False)
        rt.rename(moved)
        before = self.home_of(moved)
        self.assertEqual(dr.relocate(moved / "ml-runtime"), "")
        self.assertEqual(self.home_of(moved), before)

    @unittest.skipUnless(sys.platform == "win32", "where pyvenv.cfg is what a venv's python.exe follows")
    def test_a_repaired_environment_really_starts(self):
        """A real environment, moved for real: it does not start, and after the repair it does."""
        base = Path(sys.base_prefix)
        rt, moved = self.tmp / "here", self.tmp / "there"
        self.environment(rt)
        shutil.rmtree(rt / "ml-runtime")
        own = next((rt / "ml-runtime-base").iterdir())
        shutil.rmtree(own)
        shutil.copytree(base, own, ignore=lambda d, names: [n for n in names if n in ("site-packages", "test", "Doc", "tcl",
                        "include", "libs", "Tools", "__pycache__", "idlelib", "share")])
        subprocess.run([str(own / "python.exe"), "-m", "venv", "--without-pip", str(rt / "ml-runtime")], check=True,
                       timeout=120)
        (rt / "ml-runtime" / dr.STAMP).write_text("{}", encoding="utf-8")
        rt.rename(moved)
        ask = [str(venv_python(moved / "ml-runtime")), "-c", "print('alive')"]
        self.assertNotEqual(subprocess.run(ask, capture_output=True, timeout=60).returncode, 0)
        self.assertEqual(dr.relocate(moved / "ml-runtime"), "repaired")
        self.assertIn(b"alive", subprocess.run(ask, capture_output=True, timeout=60).stdout)

    def test_the_installer_warns_a_portable_copy(self):
        def titles():
            return {c.title: c for c in dr.plan(report=gpu.GpuReport("none"), online=False,
                                                target=self.tmp / "rt" / "ml-runtime").checks}
        if dr.unavailable():
            self.skipTest("no depth environment on this computer")
        with self.running(self.copy()):
            c = titles()["Portable copy"]
            self.assertNotIn("OneDrive", c.text)
            with mock.patch.dict(os.environ, {"OneDrive": str(self.tmp)}):
                self.assertIn("is in OneDrive", titles()["Portable copy"].text)
        self.assertEqual(c.level, "warn", "a warning, never a refusal")
        for word in ("move", "letter", "install it again", "GB"):
            self.assertIn(word, c.text)
        self.assertNotIn("Portable copy", titles())

    @unittest.skipUnless(sys.platform == "win32", "Windows' path limit")
    def test_a_folder_too_deep_for_it_says_where_to_move(self):
        """Extract All suggests one inside Downloads that is."""
        def refusal():
            checks = dr.plan(report=gpu.GpuReport("none"), online=False, target=self.tmp / ("d" * 60) / "ml-runtime").checks
            return next(c.text for c in checks if c.level == "fail" and "too long" in c.text)
        with mock.patch.object(dr, "_long_paths", return_value=False):
            self.assertIn("(portable mode)", refusal())
            with self.running(self.copy()):
                self.assertIn("move its whole folder", refusal())

    def test_an_environment_that_does_not_start_names_the_move(self):
        with mock.patch.object(depth, "_CLIENT", None), mock.patch.object(depth, "runtime_python", return_value=Path("p")), \
                mock.patch.object(depth, "DepthClient", side_effect=depth.DepthError("did not start")):
            with self.assertRaises(depth.DepthError) as plain:
                depth.client()
            with self.running(self.copy()), self.assertRaises(depth.DepthError) as hinted:
                depth.client()
        self.assertEqual(str(plain.exception), "did not start")
        self.assertIn(portable.MOVED_HINT, str(hinted.exception))


class Zip(Copy):
    def setUp(self):
        super().setUp()
        self.package = script("package")
        self.source = self.tmp / "dist" / "Atlas Toolkit"
        (self.source / "_internal").mkdir(parents=True)
        (self.source / "Atlas Toolkit.exe").write_bytes(b"MZ")
        (self.source / "_internal" / "python.dll").write_bytes(b"dll")

    def test_the_zip(self):
        [made] = self.package.package_portable("9.9.9", self.source, self.tmp / "out")
        self.assertEqual(made.name, "AtlasToolkit-9.9.9-windows-x64-portable.zip")
        self.assertEqual([p.name for p in made.parent.iterdir()], [made.name], "no half-made file stays")
        with zipfile.ZipFile(made) as z:
            z.extractall(self.tmp / "x")
        self.assertEqual([p.name for p in (self.tmp / "x").iterdir()], ["Atlas Toolkit"], "one folder at the top")
        app = self.tmp / "x" / "Atlas Toolkit"
        self.assertEqual([p.name for p in (app / paths.PORTABLE_DIR).iterdir()], ["README.txt"], "nobody's data")
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "READ ME FIRST.txt"):
            self.assertTrue((app / name).is_file(), name)
        self.assertEqual(portable.compare(app), (0, 0), "the app reads the list the package wrote")
        self.assertEqual((app / portable.FILES_LIST).read_text(encoding="utf-8").splitlines()[0], "9.9.9")

    def test_somebodys_data_is_never_packaged(self):
        """In the installer too: Inno Setup takes the whole folder."""
        (self.source / paths.PORTABLE_DIR).mkdir()
        with self.assertRaises(SystemExit) as refused:
            self.package.package_portable("9.9.9", self.source, self.tmp / "out")
        self.assertIn("must not be packaged", str(refused.exception))
        self.assertFalse((self.tmp / "out").exists())
        with mock.patch.object(self.package, "DIST", self.source.parent), \
                mock.patch.object(self.package.subprocess, "run", side_effect=AssertionError("packaged")), \
                self.assertRaises(SystemExit) as refused:
            self.package.package_windows("9.9.9")
        self.assertIn("must not be packaged", str(refused.exception))

    def test_a_failure_leaves_nothing(self):
        with mock.patch.object(self.package.zipfile.ZipFile, "testzip", return_value="a.dll"), self.assertRaises(SystemExit):
            self.package.package_portable("9.9.9", self.source, self.tmp / "out")
        self.assertEqual(list((self.tmp / "out").iterdir()), [])

    def test_the_names_agree(self):
        self.assertEqual(self.package.DATA_DIR, paths.PORTABLE_DIR)
        self.assertEqual(self.package.FILES_LIST, portable.FILES_LIST)
        self.assertEqual(self.package.PROGRAM_SUFFIXES, portable.PROGRAM_SUFFIXES)

    def test_the_read_me_keeps_its_warnings(self):
        text = (ROOT / "packaging" / "windows" / "portable" / "READ ME FIRST.txt").read_text(encoding="utf-8")
        text.encode("ascii")                                              # reads the same in any old editor
        for words in ("Extract the whole ZIP first", "depth environment", "another letter", "DO NOT SHARE",
                      f"EXCEPT {paths.PORTABLE_DIR}", "does not mean traceless", "not signed", "OneDrive",
                      "WinRAR", "separate settings", "too long"):
            self.assertIn(words, text)

    def test_it_is_a_release_file_built_tested_and_collected(self):
        flows = ROOT / ".github" / "workflows"
        build = (flows / "build.yml").read_text(encoding="utf-8")
        self.assertIn(self.package.portable_name("9.9.9"), script("release_notes").installer_names("9.9.9"))
        self.assertIn("pattern: installers-*", (flows / "release.yml").read_text(encoding="utf-8"))
        self.assertEqual(build.count("name: installers-portable-windows"), 2, "uploaded by one job, tested by another")
        self.assertNotIn("!inputs.depth", build, "a release run makes and tests it too")
        self.assertLess(build.index("name: installers-windows"), build.index("--portable"), "the installer is safe first")

    def test_the_guide_says_what_a_portable_copy_needs(self):
        text = (ROOT / "docs" / "install" / "windows.md").read_text(encoding="utf-8")
        for words in (self.package.portable_name(__version__), "extract", "WinRAR", "OneDrive", "depth environment",
                      f"except `{paths.PORTABLE_DIR}`", "Don't share", "separate settings", "not signed"):
            self.assertIn(words, text)


class Strip(Copy):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def bar(self):
        from types import SimpleNamespace

        from atlas_toolkit.ui.portable import PortableBar
        from atlas_toolkit.ui.theme import Theme
        self.refreshed, self.opened = [], []
        ctx = SimpleNamespace(theme=Theme("dark"), settings=Settings(), refresh_runtimes=lambda: self.refreshed.append(1))
        return PortableBar(ctx, lambda: self.opened.append(1))

    def test_each_notice_shows_and_closes(self):
        bar = self.bar()
        self.assertTrue(bar.isHidden())
        for kind in ("unsaved", "no data", "mixed", "synced", "moved"):
            bar.show_notices([portable.Notice(kind, "because <this>")])
            self.assertFalse(bar.isHidden(), kind)
            self.assertIn("because &lt;this&gt;", bar.text.text())
            self.assertTrue(bar.btn_components.isHidden(), "nothing to do in Components")
            bar.btn_close.click()
            self.assertTrue(bar.isHidden())
        self.assertEqual(self.refreshed, [1], "a move may have changed which programs are found")
        bar.show_notices([portable.Notice("moved", "It moved. Install it again from Setup › Components.")])
        self.assertFalse(bar.btn_components.isHidden())
        self.assertIn("<b>It moved. </b>Install", bar.text.text())
        bar.btn_components.click()
        self.assertEqual(self.opened, [1])
        bar.show_notices([])
        self.assertTrue(bar.isHidden())

    def test_it_only_looks_in_a_portable_copy(self):
        from PySide6.QtTest import QTest
        bar = self.bar()
        with mock.patch.object(bar, "check") as check:
            bar.start(0)
            QTest.qWait(30)
            check.assert_not_called()
            with self.running(self.copy()):
                bar.start(0)
                QTest.qWait(30)
            check.assert_called_once()

    def test_what_setup_says_about_it(self):
        text = " ".join(portable.advice())
        for word in ("move", "depth environment", "update", "OneDrive", "share"):
            self.assertIn(word, text)


if __name__ == "__main__":
    unittest.main()
