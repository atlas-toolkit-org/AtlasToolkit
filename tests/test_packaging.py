"""The installers' descriptions agree with the app and with each other. Whether they really install is scripts/install_test.py."""
import _isolate  # first: settings and caches stay in a temporary folder

import ast
import importlib.util
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

from atlas_toolkit.version import APP_ID, __version__

ROOT = Path(__file__).resolve().parents[1]
LINUX = ROOT / "packaging" / "linux"
INNO = ROOT / "packaging" / "windows" / "atlas_toolkit.iss"
SCRIPTS = ROOT / "scripts"


def script(name: str):
    spec = importlib.util.spec_from_file_location(f"atlas_script_{name}", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LinuxPackages(unittest.TestCase):
    def setUp(self):
        self.desktop = dict(line.split("=", 1) for line in (LINUX / f"{APP_ID}.desktop").read_text(encoding="utf-8").splitlines() if "=" in line)
        self.mime = (LINUX / f"{APP_ID}.xml").read_text(encoding="utf-8")
        self.nfpm = (LINUX / "nfpm.yaml").read_text(encoding="utf-8")

    def test_the_desktop_entry_matches_the_app(self):
        # On Wayland the window finds its menu entry and icon through setDesktopFileName(APP_ID).
        self.assertEqual(self.desktop["Icon"], APP_ID)
        self.assertEqual(self.desktop["StartupWMClass"], APP_ID)
        self.assertEqual(self.desktop["Exec"], f"{APP_ID} %F")

    def test_the_file_types_the_entry_claims_are_the_ones_defined(self):
        claimed = [t for t in self.desktop["MimeType"].split(";") if t]
        self.assertEqual(len(claimed), 4)
        for mime in claimed:
            self.assertIn(f'mime-type type="{mime}"', self.mime)
        for ext in ("atlasproject", "atlasflow", "atlaspreset", "atlaspack"):
            self.assertIn(f'glob pattern="*.{ext}"', self.mime)

    def test_every_installer_opens_presets_and_packs(self):
        iss = (ROOT / "packaging" / "windows" / "atlas_toolkit.iss").read_text(encoding="utf-8")
        spec = (ROOT / "packaging" / "atlas_toolkit.spec").read_text(encoding="utf-8")
        for ext in ("atlasproject", "atlasflow", "atlaspreset", "atlaspack"):
            self.assertIn(f'Subkey: "Software\Classes\.{ext}"', iss)
            self.assertIn(f'["{ext}"]', spec)

    def test_every_file_the_package_names_exists(self):
        sources = re.findall(r"^\s*-\s*src:\s*(\S+)", self.nfpm, re.M)
        scripts = re.findall(r"^\s*post\w+:\s*(\S+)", self.nfpm, re.M)
        names = [s for s in sources + scripts if "$" not in s and not s.startswith("/")]
        self.assertGreaterEqual(len(names), 5)
        for name in names:
            self.assertTrue((ROOT / name).is_file(), name)

    def test_the_package_scripts_keep_unix_line_endings(self):
        for name in ("refresh-desktop.sh", "AppRun"):
            self.assertNotIn(b"\r", (LINUX / name).read_bytes(), name)

    def test_the_appimage_runs_the_program_the_deb_and_rpm_install(self):
        self.assertIn(f'usr/lib/{APP_ID}/{APP_ID}"', (LINUX / "AppRun").read_text(encoding="utf-8"))

    def test_deb_and_rpm_declare_the_same_libraries(self):
        deb = re.search(r"^  deb:\n    depends:\n((?:      - .*\n)+)", self.nfpm, re.M)[1]
        rpm = re.search(r"^  rpm:\n(?:    #.*\n)?    depends:\n((?:      - .*\n)+)", self.nfpm, re.M)[1]
        self.assertEqual(deb.count("\n"), rpm.count("\n"))


class WindowsInstaller(unittest.TestCase):
    def setUp(self):
        self.text = INNO.read_text(encoding="utf-8")

    def test_the_app_id_never_changes(self):
        # Windows finds the installed version by this: a new one would install a second copy beside the first.
        self.assertIn("AppId={{7C1E5A52-6D0B-4B7E-9C1E-3F0B8D2A4E11}", self.text)

    def test_it_installs_per_user_unless_asked(self):
        self.assertIn("PrivilegesRequired=lowest", self.text)
        self.assertIn("PrivilegesRequiredOverridesAllowed=dialog commandline", self.text)

    def test_an_upgrade_replaces_the_payload(self):
        self.assertRegex(self.text, r'\[InstallDelete\]\s+Type: filesandordirs; Name: "\{app\}\\_internal"')

    def test_every_define_the_script_uses_is_passed(self):
        used = set(re.findall(r"\{#(\w+)\}", self.text))
        passed = set(re.findall(r'/D(\w+)=', (SCRIPTS / "package.py").read_text(encoding="utf-8")))
        self.assertEqual(used, passed)


class Scripts(unittest.TestCase):
    def test_package_reads_the_app_version(self):
        self.assertEqual(script("package").version(), __version__)

    def test_the_install_test_reads_the_list_the_packages_declare(self):
        declared = script("install_test").declared_dependencies
        self.assertIn("libegl1", declared("deb"))
        self.assertIn("libc6", declared("deb"))            # without its version condition: this goes to apt-get as a name
        self.assertIn("libEGL.so.1()(64bit)", declared("rpm"))
        self.assertEqual(len(declared("deb")), len(declared("rpm")))

    def test_release_notes_hold_the_changelog_entry_and_every_installer(self):
        notes = script("release_notes").notes(f"v{__version__}")
        self.assertIn(script("release_notes").changelog_entry(__version__), notes)
        # and the entries of versions that were never published on their own, whose headings name this one
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        for old in re.findall(rf"^## (\S+) \([^)\n]*first released in {re.escape(__version__)}\)", text, re.M):
            self.assertIn(f"## From {old}\n\n" + script("release_notes").changelog_entry(old), notes)
        for name in script("release_notes").installer_names(__version__):
            self.assertIn(name, notes)

    def test_one_list_of_installers_and_every_os_in_it(self):
        """release_notes.INSTALLERS is the only list: the release check, release.py and the server step read it, so a new
        installer (the Intel Mac DMG, in 2.6.3) cannot be left out of one of them."""
        names = script("release_notes").installer_names("9.9.9")
        self.assertEqual(len(names), len(set(names)))
        for wanted in ("AtlasToolkit-9.9.9-windows-x64-setup.exe", "AtlasToolkit-9.9.9-windows-x64-portable.zip", "atlas-toolkit_9.9.9_amd64.deb",
                       "atlas-toolkit-9.9.9-1.x86_64.rpm", "AtlasToolkit-9.9.9-linux-x86_64.AppImage",
                       "AtlasToolkit-9.9.9-macos-arm64.dmg", "AtlasToolkit-9.9.9-macos-x86_64.dmg"):
            self.assertIn(wanted, names)
        release = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        self.assertIn('scripts/release_notes.py --installers "$GITHUB_REF_NAME"', release)
        self.assertNotIn(".dmg", release, "release.yml names no installer itself")
        rel = script("release")
        self.assertEqual(rel.INSTALLERS, tuple(n for _, n, _ in script("release_notes").INSTALLERS))
        for name in rel.INSTALLERS:
            self.assertIn(name.replace("{v}", "${v}"), rel.SERVER_FILL)
        done = subprocess.run([sys.executable, str(SCRIPTS / "release_notes.py"), "--installers", "v9.9.9"],
                              capture_output=True, text=True)
        self.assertEqual(done.stdout.split(), names)

    def test_each_mac_architecture_has_its_own_disk_image(self):
        package = script("package")
        names = script("release_notes").installer_names(__version__)
        for arch in ("arm64", "x86_64"):
            self.assertIn(package.dmg_name(__version__, arch), names)
        from unittest import mock
        for machine, arch in (("arm64", "arm64"), ("x86_64", "x86_64")):
            with mock.patch("platform.machine", return_value=machine):
                self.assertEqual(package.mac_arch(), arch)
                self.assertEqual(script("audit_bundle").mac_arch(), arch)

    def test_the_intel_mac_wheel_comes_from_atlas_own_release_pinned_by_hash(self):
        """PyNanoInstantMeshes has no Intel Mac wheel upstream: wheels.yml builds it, a pre-release wheels-N keeps it,
        and uv.lock pins its hash; every other platform still gets PyPI's, whose sdist the build's source is proven
        against (packaging/wheels/pynim.py)."""
        import tomllib
        intel = "sys_platform == 'darwin' and platform_machine == 'x86_64'"
        uv = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["uv"]
        self.assertIn(intel, uv["required-environments"])
        [source] = uv["sources"]["pynanoinstantmeshes"]
        self.assertEqual(source["marker"], intel)
        self.assertRegex(source["url"], r"^https://github\.com/atlas-toolkit-org/AtlasToolkit/releases/download/"
                                        r"wheels-\d+/pynanoinstantmeshes-[^/]+-cp312-abi3-macosx_15_0_x86_64\.whl$")
        lock = [p for p in tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]
                if p["name"] == "pynanoinstantmeshes"]
        ours = [p for p in lock if p["source"].get("url") == source["url"]]
        self.assertEqual(len(ours), 1)
        self.assertRegex(ours[0]["wheels"][0]["hash"], r"^sha256:[0-9a-f]{64}$")
        local = re.search(r'(?m)^LOCAL = "(atlas\.\d+)"',
                          (ROOT / "packaging" / "wheels" / "pynim.py").read_text(encoding="utf-8"))[1]
        self.assertEqual(ours[0]["version"].partition("+")[2], local,
                         "the pinned wheel is the build of today's patches: publish wheels.yml's build as the next "
                         "wheels-N and pin it (docs/BUILDING.md)")
        self.assertEqual(len([p for p in lock if "sdist" in p]), 1, "PyPI's sdist stays pinned: the source is proven against it")
        workflow = (ROOT / ".github" / "workflows" / "wheels.yml").read_text(encoding="utf-8")
        self.assertIn("runs-on: macos-15-intel", workflow)
        self.assertIn("pynim.py source", workflow)
        self.assertIn("--require-hashes", workflow)
        self.assertIn("pynim.py stress", workflow)

    def test_atlas_patches_to_that_wheel_say_why_and_touch_only_upstream_code(self):
        """Each fix is applied after the source is proven, and the version says the wheel is Atlas's build."""
        folder = ROOT / "packaging" / "wheels"
        patches = sorted(folder.glob("*.patch"))
        self.assertTrue(patches)
        for p in patches:
            raw = p.read_bytes()
            self.assertNotIn(b"\r", raw, f"{p.name}: git apply reads it against LF sources")
            reason, _, diff = raw.decode("utf-8").partition("\ndiff --git ")
            self.assertGreater(len(reason.split()), 30, f"{p.name} starts with what it fixes and why")
            for path in re.findall(r"^\+\+\+ b/(\S+)$", diff, re.M):
                self.assertTrue(path.startswith("native/im/"), f"{p.name} patches {path}")
        script = (folder / "pynim.py").read_text(encoding="utf-8")
        self.assertRegex(script, r'(?m)^LOCAL = "atlas\.\d+"')
        self.assertIn("return 1 if problems else patch(src)", script,
                      "patches go on only once the checkout is proven equal to the sdist")
        self.assertIn("*.patch text eol=lf", (ROOT / ".gitattributes").read_text(encoding="utf-8"))

    def test_pynim_patches_go_in_even_inside_another_repository(self):
        """CI builds in build/qa/, inside Atlas's checkout, from a source with no .git of its own. There git apply took
        the patch's paths as Atlas's, skipped every file and still exited 0, and wheels-2 shipped without its fix. Here
        each patched file is its patch's own before-image, in a folder inside another repository."""
        import contextlib
        import io
        import tempfile
        spec = importlib.util.spec_from_file_location("pynim", ROOT / "packaging" / "wheels" / "pynim.py")
        pynim = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pynim)

        def images(body):
            before, after = [], []
            for line in body.splitlines():
                if line.startswith("@@"):
                    continue
                mark, text = (line[:1], line[1:]) if line else (" ", "")
                if mark in " -":
                    before.append(text)
                if mark in " +":
                    after.append(text)
            return "\n".join(before) + "\n", "\n".join(after) + "\n"

        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True)
            src = Path(tmp) / "build" / "qa" / "src"
            want = {}
            for p in pynim.PATCHES:
                diff = p.read_text(encoding="utf-8").partition("\ndiff --git ")[2]
                for path, body in re.findall(r"^\+\+\+ b/(\S+)\n(.*?)(?=^diff --git |\Z)", diff, re.M | re.S):
                    before, want[path] = images(body)
                    (src / path).parent.mkdir(parents=True, exist_ok=True)
                    (src / path).write_bytes(before.encode("utf-8"))
            (src / "pyproject.toml").write_bytes(b'[project]\nversion = "0.0.3"\n')
            with contextlib.redirect_stdout(io.StringIO()) as said:
                self.assertEqual(pynim.patch(src), 0, said.getvalue())
            for path, after in want.items():
                self.assertEqual((src / path).read_bytes().decode("utf-8"), after, f"{path}: the patch is not in")
            self.assertIn(f'version = "0.0.3+{pynim.LOCAL}"', (src / "pyproject.toml").read_text(encoding="utf-8"))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pynim.patch(src), 1, "a patch already in, or one that does not fit, fails")

    def test_the_bundle_audit_checks_the_builds_architecture(self):
        audit = (SCRIPTS / "audit_bundle.py").read_text(encoding="utf-8")
        self.assertIn("audit.macos(a.arch)", audit)
        self.assertNotIn('"arm64" not in', audit, "no architecture is assumed")

    def test_the_native_helpers_build_each_mac_architecture_in_its_own_tree(self):
        import json
        presets = json.loads((ROOT / "native" / "CMakePresets.json").read_text(encoding="utf-8"))
        configure = {p["name"]: p for p in presets["configurePresets"]}
        build = {p["name"] for p in presets["buildPresets"]}
        for arch in ("arm64", "x86_64"):
            self.assertEqual(configure[f"macos-{arch}"]["cacheVariables"]["CMAKE_OSX_ARCHITECTURES"], arch)
            self.assertIn(f"macos-{arch}", build)
        self.assertTrue(configure["macos"].get("hidden"), "no macOS preset without an architecture")
        spec = importlib.util.spec_from_file_location("atlas_native_build", ROOT / "native" / "build.py")
        native = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(native)
        from unittest import mock
        for machine, wanted in (("arm64", "macos-arm64"), ("x86_64", "macos-x86_64")):
            with mock.patch.object(native.sys, "platform", "darwin"), mock.patch("platform.machine", return_value=machine):
                self.assertEqual(native.preset(), wanted)
                self.assertIn(native.preset(), build)
        with mock.patch.object(native.sys, "platform", "darwin"):
            self.assertEqual(native.preset("x86_64"), "macos-x86_64")
            with self.assertRaises(RuntimeError):
                native.preset("ppc")

    def test_a_tag_that_is_not_this_version_stops_the_release(self):
        with self.assertRaises(SystemExit) as stopped:
            script("release_notes").notes("v0.0.0")
        self.assertIn(f"v{__version__}", str(stopped.exception))

    def test_a_tag_only_ever_makes_a_draft(self):
        text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        self.assertIn("--draft", text)
        self.assertEqual(text.count("contents: write"), 1)      # only the job that makes the draft can write
        self.assertRegex(text, r"(?m)^permissions:\n  contents: read$")
        self.assertIn("uses: ./.github/workflows/build.yml", text)

    def test_build_runs_on_every_pull_request_and_can_be_called_for_a_release(self):
        text = (ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_call:", text)
        self.assertNotIn("full-ci", text)                       # no label gates it any more
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("needs: [lint, linux, windows, macos, oldest-python]", ci)    # ci-ok waits for every OS
        self.assertNotIn("full-ci", ci)

    def test_the_disk_image_shows_the_app_and_a_link_to_applications(self):
        settings = (ROOT / "packaging" / "macos" / "dmg_settings.py").read_text(encoding="utf-8")
        self.assertIn('symlinks = {"Applications": "/Applications"}', settings)
        self.assertIn('icon_locations = {appname:', settings)

    def test_the_install_test_will_not_change_a_machine_unasked(self):
        env = {k: v for k, v in os.environ.items() if k != "CI"}
        done = subprocess.run([sys.executable, str(SCRIPTS / "install_test.py"), "nothing.deb"], capture_output=True, text=True, env=env)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("--container or --throwaway", done.stderr)

    def test_the_install_test_only_uses_the_standard_library(self):
        # It runs in clean containers, under a Python that has nothing else.
        for name in ("install_test", "check_frozen_gui"):
            tree = ast.parse((SCRIPTS / f"{name}.py").read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                modules = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) else []
                for module in modules:
                    root = module.split(".")[0]
                    self.assertTrue(root in sys.stdlib_module_names or root == "check_frozen_gui", module)


if __name__ == "__main__":
    unittest.main()
