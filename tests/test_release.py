"""
scripts/release.py's edits, on text only (no git, no network): the install guides move to the new version in their
file names, links and "current version" line and nowhere else, and the changelog heading takes the release date.
"""
import _isolate  # first: settings and caches stay in a temporary folder
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("release_script", ROOT / "scripts" / "release.py")
rel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rel)


class ReleaseEditTests(unittest.TestCase):
    def test_install_guides_move_their_file_names_only(self):
        text = ("The current version is\n**2.3.1**:\n"
                "| [`AtlasToolkit-2.3.1-windows-x64-setup.exe`](https://x/releases/download/v2.3.1/AtlasToolkit-2.3.1-"
                "windows-x64-setup.exe) |\n"
                "sudo apt install ./atlas-toolkit_2.3.1_amd64.deb\nsudo dnf install ./atlas-toolkit-2.3.1-1.x86_64.rpm\n"
                "and 2.3.1 was used by hand on a remote Mac.\n")
        new = rel.install_docs_for(text, "2.3.1", "2.4.0")
        self.assertIn("**2.4.0**:", new)
        self.assertIn("/v2.4.0/AtlasToolkit-2.4.0-windows-x64-setup.exe", new)
        self.assertIn("atlas-toolkit_2.4.0_amd64.deb", new)
        self.assertIn("atlas-toolkit-2.4.0-1.x86_64.rpm", new)
        self.assertIn("and 2.3.1 was used by hand", new, "what a version was tested on stays true")

    def test_the_guides_in_the_repository_name_this_version(self):
        """The guides name this version once it is released (prepare moves them); while the changelog still calls it
        unreleased, they name the newest release, whose files can be downloaded."""
        import re
        version = rel.app_version()
        text = rel.CHANGELOG.read_text(encoding="utf-8")
        if re.search(rf"^## {re.escape(version)} \(unreleased\)", text, re.M):
            version = re.search(r"^## (\d+\.\d+\.\d+) \(\d{4}-\d\d-\d\d", text, re.M).group(1)
        for f in rel.INSTALL_DOCS:
            self.assertIn(f"**{version}**:", f.read_text(encoding="utf-8"), f.name)

    def test_changelog_heading_takes_the_date(self):
        text = "# Changelog\n\n## 2.4.0 (2026-11-18)\n\n- a\n\n## 2.3.1 (2026-11-14)\n"
        self.assertIn("## 2.4.0 (2026-12-01)\n", rel.dated_changelog(text, "2.4.0", "2026-12-01"))
        self.assertIn("## 2.3.1 (2026-11-14)", rel.dated_changelog(text, "2.4.0", "2026-12-01"))
        self.assertIn("## 2.5.0 (2026-12-01)", rel.dated_changelog("## 2.5.0\n", "2.5.0", "2026-12-01"))

    def test_the_server_script_survives_windows_line_endings(self):
        """Piped from Windows in text mode the script picked up CRLF and bash read "set -eu\\r" (2.4.0's publish)."""
        self.assertNotIn("\r", rel.SERVER_FILL)
        self.assertTrue(rel.REMOTE_FILL.startswith("tr -d '\\r' | bash -s --"), rel.REMOTE_FILL)
        import inspect
        self.assertIn('SERVER_FILL.encode("utf-8")', inspect.getsource(rel.fill_server), "sent as bytes, not text")

    def test_the_server_step_goes_live_only_after_every_checksum(self):
        s = rel.SERVER_FILL
        self.assertLess(s.index("sha256sum -c"), s.index("mv sums.tmp SHA256SUMS.txt"))
        # then /download/'s cached answer from GitHub goes, so it names the new release at once (2.4.0 showed 2.3.2)
        self.assertLess(s.index("mv sums.tmp SHA256SUMS.txt"), s.rindex('rm -f "$cache"'))
        for name in rel.INSTALLERS:
            self.assertIn(name.split("{v}")[0], s)


def _row(v, live=True, kib=1000):
    return {"version": v, "live": live, "kib": kib}


class PruneTests(unittest.TestCase):
    """release.py prune: the server's old public versions go, the one served and its rollback never do."""

    def names(self, rows):
        return [r["version"] for r in rows]

    def test_the_newest_two_live_versions_stay(self):
        rows = [_row("2.3.1"), _row("2.4.10"), _row("2.4.9"), _row("2.5.2"), _row("2.6.0")]
        stays, goes = rel.prune_plan(rows)
        self.assertEqual(self.names(stays), ["2.5.2", "2.6.0"])
        self.assertEqual(self.names(goes), ["2.3.1", "2.4.9", "2.4.10"], "ordered as versions, not as text")
        self.assertEqual(self.names(rel.prune_plan(rows, keep=1)[1]), ["2.3.1", "2.4.9", "2.4.10", "2.5.2"])
        self.assertEqual(self.names(rel.prune_plan(rows, keep=0)[0]), ["2.6.0"], "the one served always stays")

    def test_an_upload_still_going_in_stays_and_a_named_version_too(self):
        rows = [_row("2.4.7"), _row("2.5.2"), _row("2.6.0"), _row("2.6.1", live=False), _row("2.3.0", live=False)]
        stays, goes = rel.prune_plan(rows, keep=1)
        self.assertEqual(self.names(stays), ["2.6.0", "2.6.1"])
        self.assertEqual(self.names(goes), ["2.3.0", "2.4.7", "2.5.2"], "an old half upload goes too")
        self.assertIn("2.4.7", self.names(rel.prune_plan(rows, keep=1, protect="2.4.7")[0]))

    def test_nothing_goes_without_a_live_version(self):
        rows = [_row("2.5.2", live=False), _row("2.6.0", live=False)]
        self.assertEqual(rel.prune_plan(rows)[1], [])
        self.assertEqual(rel.prune_plan([]), ([], []))

    def test_the_listing_keeps_version_folders_only(self):
        text = "2.6.0\t1\t1048576\r\n2.5.2\t0\t20\nnotes\t1\t5\n2.5.1;rm\t1\t5\n\n2.4.0\t1\tlots\n"
        self.assertEqual(rel.parse_listing(text), [_row("2.6.0", kib=1048576), _row("2.5.2", live=False, kib=20)])

    def test_the_server_scripts_touch_public_only(self):
        self.assertNotIn("\r", rel.SERVER_LIST)
        self.assertIn(rel.PUBLIC_DIR, rel.SERVER_LIST)
        self.assertIn(rel.PUBLIC_DIR, rel.SERVER_FILL, "prune and publish name the same folder")
        for other in ("releases", "packs", "rm "):
            self.assertNotIn(other, rel.SERVER_LIST)

    @unittest.skipIf(sys.platform == "win32" or not shutil.which("bash"), "the server's bash: Linux and macOS")
    def test_the_listing_script_on_a_real_shell(self):
        with tempfile.TemporaryDirectory() as home:
            pub = Path(home) / rel.PUBLIC_DIR
            for v, live in (("2.5.2", True), ("2.6.0", True), ("2.6.1", False)):
                (pub / v).mkdir(parents=True)
                (pub / v / "a.exe").write_bytes(b"x" * 5000)
                if live:
                    (pub / v / "SHA256SUMS.txt").write_text("sums")
            (pub / "notes").mkdir()
            (pub / "2.7.0").symlink_to(pub / "2.6.0")
            r = subprocess.run(["bash", "-c", rel.REMOTE_LIST], input=rel.SERVER_LIST.encode(), capture_output=True,
                               env={**os.environ, "HOME": home}, check=True)
            rows = rel.parse_listing(r.stdout.decode())
        self.assertEqual(sorted((x["version"], x["live"]) for x in rows),
                         [("2.5.2", True), ("2.6.0", True), ("2.6.1", False)], "never a link")
        self.assertTrue(all(x["kib"] >= 4 for x in rows))
        empty = subprocess.run(["bash", "-c", rel.REMOTE_LIST], input=rel.SERVER_LIST.encode(), capture_output=True,
                               env={**os.environ, "HOME": tempfile.gettempdir() + "/no-such-home"})
        self.assertEqual((empty.returncode, empty.stdout), (0, b""), "no public/ yet: nothing listed")

    def test_the_step_asks_then_removes_by_name_only(self):
        calls = []
        listing = "2.4.7\t1\t1048576\n2.5.2\t1\t1048576\n2.6.0\t1\t1048576\n"

        def fake_run(cmd, **kw):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout=listing.encode() if "input" in kw else b"", stderr=b"")

        with mock.patch.object(rel, "local_config", return_value={"ssh": "me@host"}), \
                mock.patch.object(rel.subprocess, "run", side_effect=fake_run), \
                mock.patch("builtins.input", return_value="n"), mock.patch("builtins.print"):
            rel.prune(None, 2, yes=False)
        self.assertEqual(len(calls), 1, "said no: listed, nothing removed")
        with mock.patch.object(rel, "local_config", return_value={"ssh": "me@host"}), \
                mock.patch.object(rel.subprocess, "run", side_effect=fake_run), mock.patch("builtins.print"):
            rel.prune(None, 2, yes=True)
        self.assertEqual(calls[-1], ["ssh", "me@host", f"cd ~/{rel.PUBLIC_DIR} && rm -rf -- 2.4.7"])


if __name__ == "__main__":
    unittest.main()
