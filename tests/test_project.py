"""
Atlas projects (src/atlas_toolkit/core/project.py): the file format and how it grows, values from other tool
versions, finding input files again (moved, missing, from another system), back-ups, the autosave and the recent
list. Made-up tools and temporary folders only.
"""
import _isolate  # noqa: F401
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path
from types import SimpleNamespace

from atlas_toolkit.core import project as PJ
from atlas_toolkit.core.params import Choice, FileRef, Float, Vec3
from atlas_toolkit.core.registry import ToolTable
from atlas_toolkit.core.settings import AppSettings
from atlas_toolkit.core.tool import Inputs, Output, Tool

MIGRATED = []


def migrate(values, from_version):
    """The made-up tool's migrate hook: 1.0 called the width "size"."""
    MIGRATED.append(from_version)
    if from_version == "1.0" and "size" in values:
        values["width"] = values.pop("size")
    return values


def demo_tool(**kw) -> Tool:
    params = [Float("width", "Width", 4.0, min=0, max=20), Choice("mode", "Mode", "a", ["a", "b"], former=("style",)),
              FileRef("shape", "Shape file", ""), Vec3("cam", "Camera", (0.0, 0.0, 1.0), per_input=True)]
    spec = dict(id="demo", name="Demo", version="1.2", category="svg", summary="A tool for tests.", inputs=Inputs(),
                output=Output("{stem}--demo.svg"), engine=".x:run", params=params, aliases=("old-demo",))
    spec.update(kw)
    return Tool(**spec)


def fake_registry(*tools):
    table = ToolTable()
    for t in tools:
        table[t.id] = t
        table.aliases.update({a: t.id for a in t.aliases})
    return SimpleNamespace(tools=table)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="atlas_project_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.tool = demo_tool()
        self.reg = fake_registry(self.tool)

    def file(self, rel: str, text: str = "x") -> Path:
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def project(self, folder: str = "work") -> PJ.Project:
        a = self.file(f"{folder}/inputs/a.svg", "aaaa")
        b = self.file(f"{folder}/inputs/sub/b.svg", "bb")
        shape = self.file(f"{folder}/shapes/shape.svg", "shape")
        out = self.tmp / folder / "out"
        out.mkdir(parents=True, exist_ok=True)
        ts = PJ.ToolState("demo", "1.2", {"width": 7.5, "mode": "b", "shape": str(shape), "cam": [0, 0, 1]},
                          [PJ.InputState(str(a), {"cam": [1.0, 0.0, 0.0]}), PJ.InputState(str(b))], str(a),
                          {"mode": "folder", "dir": str(out), "name": "{stem}-x", "format": ""})
        wf = {"format": "atlas-toolkit.workflow", "version": 1, "name": "Flow", "nodes": [
            {"id": "n1", "type": "input", "kind": "svg", "mode": "fixed", "path": str(b), "pos": [0, 0]},
            {"id": "n2", "type": "tool", "tool": "demo", "tool_version": "1.2", "values": {"shape": str(shape)},
             "pos": [1, 0]},
            {"id": "n3", "type": "save", "where": "folder", "folder": str(out), "name": "{name}", "pos": [2, 0]}],
            "edges": [{"from": "n1", "to": "n2", "port": "in"}, {"from": "n2", "to": "n3", "port": "in"}]}
        return PJ.Project(notes="plates for the show", page="tool:demo", tools=[ts],
                          workflows=[PJ.WorkflowState(wf, "", [str(a)])])


# ============================================================================ the format
class Format(Base):
    def test_round_trip_keeps_everything(self):
        pr = self.project()
        pr.extra["future_section"] = {"kept": True}
        pr.tools[0].extra["layout"] = "split"
        pr.tools[0].inputs[0].extra["colour"] = "red"
        path = PJ.write(pr, self.tmp / "work" / "show", self.reg)
        self.assertEqual(path.suffix, PJ.EXT)
        back = PJ.read(path)
        self.assertEqual(back.notes, "plates for the show")
        self.assertEqual(back.name, "show")
        self.assertEqual(back.page, "tool:demo")
        self.assertEqual(back.tools[0].to_dict(), pr.tools[0].to_dict())
        self.assertEqual(back.workflows[0].to_dict(), pr.workflows[0].to_dict())
        self.assertEqual(back.extra, {"future_section": {"kept": True}})
        self.assertEqual(back.tools[0].extra, {"layout": "split"})
        self.assertEqual(back.tools[0].inputs[0].extra, {"colour": "red"})
        self.assertEqual(back.saved_as, str(path))
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((data["format"], data["format_version"], data["readable_by"]), (PJ.FORMAT, 1, 1))
        entry = data["files"][pr.tools[0].inputs[1].path]
        self.assertEqual(entry["rel"], "inputs/sub/b.svg")
        self.assertEqual(entry["size"], 2)
        self.assertIn(pr.tools[0].output["dir"], data["files"])

    def test_canonical_ignores_the_saves_own_marks(self):
        pr = self.project()
        before = PJ.canonical(pr, self.reg)
        PJ.write(pr, self.tmp / "p", self.reg)
        self.assertEqual(PJ.canonical(pr, self.reg), before)
        pr.tools[0].values["width"] = 9.0
        self.assertNotEqual(PJ.canonical(pr, self.reg), before)

    def test_unreadable_files_say_why(self):
        cases = {
            "empty": b"",
            "damaged": b'{"format": "atlas-toolkit.project", "tools": [',
            "not json": b"hello",
            "binary": b"\xff\xfe\x00\x01garbage",
            "packed": b"PK\x03\x04rest",
            "other format": json.dumps({"format": "atlas-toolkit.workflow"}).encode(),
            "bad version": json.dumps({"format": PJ.FORMAT, "format_version": "x"}).encode(),
        }
        words = {"empty": "empty", "damaged": "damaged", "not json": "damaged", "binary": "not text",
                 "packed": "packed", "other format": "not an Atlas project", "bad version": "unreadable"}
        for name, raw in cases.items():
            p = self.tmp / f"{name}.atlasproject"
            p.write_bytes(raw)
            with self.subTest(name), self.assertRaises(PJ.ProjectError) as cm:
                PJ.read(p)
            self.assertIn(words[name], str(cm.exception))
        with self.assertRaises(PJ.ProjectError):
            PJ.read(self.tmp / "nowhere.atlasproject")

    def test_a_newer_format_opens_when_it_says_it_can(self):
        doc = self.project().to_dict(None, self.reg)
        doc.update(format_version=PJ.FORMAT_VERSION + 1, readable_by=PJ.FORMAT_VERSION, toolkit="9.0.0",
                   sketches=[1, 2])
        pr = PJ.Project.from_dict(doc)
        self.assertTrue(pr.warnings and "9.0.0" in pr.warnings[0])
        self.assertEqual(pr.tools[0].values["width"], 7.5)
        self.assertEqual(pr.to_dict()["sketches"], [1, 2])       # kept for the newer version
        doc["readable_by"] = PJ.FORMAT_VERSION + 1
        with self.assertRaises(PJ.ProjectError) as cm:
            PJ.Project.from_dict(doc)
        self.assertIn("Update Atlas Toolkit", str(cm.exception))

    def test_older_formats_are_brought_up_to_date(self):
        doc = self.project().to_dict(None, self.reg)
        doc["format_version"] = 0
        doc["old_notes"] = doc.pop("notes")

        def up(d):
            d = dict(d)
            d["notes"] = d.pop("old_notes")
            return d
        with unittest.mock.patch.dict(PJ.MIGRATIONS, {0: up}):
            pr = PJ.Project.from_dict(doc)
        self.assertEqual(pr.notes, "plates for the show")
        with self.assertRaises(PJ.ProjectError):        # no step from 0 without the patch
            PJ.Project.from_dict(doc)

    def test_a_byte_order_mark_is_fine(self):
        p = self.tmp / "bom.atlasproject"
        p.write_bytes(b"\xef\xbb\xbf" + json.dumps(self.project().to_dict()).encode())
        self.assertEqual(PJ.read(p).notes, "plates for the show")


# ============================================================================ values
class Values(Base):
    def test_values_from_an_older_tool_version_are_migrated(self):
        tool = demo_tool(migrate="test_project:migrate")
        reg = fake_registry(tool)
        MIGRATED.clear()
        ts = PJ.ToolState("demo", "1.0", {"size": 3.0, "style": "b"})
        got, values, problems = PJ.tool_values(ts, reg)
        self.assertIs(got, tool)
        self.assertEqual(MIGRATED, ["1.0"])
        self.assertEqual(values["width"], 3.0)
        self.assertEqual(values["mode"], "b")               # a former name
        self.assertTrue(any("1.0" in p for p in problems))  # the version change is said

    def test_values_that_no_longer_fit_get_the_default_and_are_reported(self):
        ts = PJ.ToolState("demo", "1.2", {"width": "wide", "mode": "zzz", "gone": 1})
        _tool, values, problems = PJ.tool_values(ts, self.reg)
        self.assertEqual(values["width"], 4.0)
        self.assertEqual(values["mode"], "a")
        self.assertTrue(any("no longer used: gone" in p for p in problems))
        self.assertTrue(len(problems) >= 3)

    def test_an_unknown_tool_is_kept_as_it_was(self):
        pr = self.project()
        pr.tools.append(PJ.ToolState("from-a-plugin", "0.3", {"x": 1}, [PJ.InputState("/a/b.svg")],
                                     extra={"its_own": [1]}))
        tool, values, problems = PJ.tool_values(pr.tools[1], self.reg)
        self.assertIsNone(tool)
        self.assertIn("not available", problems[0])
        back = PJ.Project.from_dict(json.loads(json.dumps(pr.to_dict(None, self.reg))))
        self.assertEqual(back.tools[1].to_dict(), pr.tools[1].to_dict())

    def test_a_renamed_tool_is_found_by_its_former_id(self):
        tool, _values, _problems = PJ.tool_values(PJ.ToolState("old-demo", "1.2", {}), self.reg)
        self.assertIs(tool, self.tool)

    def test_json_values_and_per_input_values(self):
        v = self.tool.values({"width": 2.0, "cam": (1.0, 2.0, 3.0)})
        jv = PJ.json_values(self.tool, v)
        self.assertEqual(jv["cam"], [1.0, 2.0, 3.0])
        self.assertEqual(PJ.json_values(self.tool, {**v, "width": "auto"})["width"], "auto")
        self.assertEqual(set(PJ.json_values(self.tool, v, keys={"cam"})), {"cam"})
        own = PJ.input_values(self.tool, PJ.InputState("x.svg", {"cam": [0, 1, 0]}))
        self.assertEqual(tuple(own["cam"]), (0.0, 1.0, 0.0))
        self.assertEqual(PJ.input_values(self.tool, PJ.InputState("x.svg")), {})


# ============================================================================ paths
class Paths(Base):
    def test_every_kind_of_path_is_found(self):
        pr = self.project()
        kinds = {s.kind for s in PJ.slots(pr, self.reg)}
        self.assertEqual(kinds, {"input", "setting", "folder", "workflow-input", "workflow-setting", "workflow-folder",
                                 "batch"})
        statuses = PJ.locate(pr, None, self.reg)
        self.assertTrue(all(s.found == s.path and s.how == "here" for s in statuses))
        b = next(s for s in statuses if s.name == "b.svg")
        self.assertEqual(b.users, ["Demo", "Flow · input"])
        self.assertEqual(PJ.missing(statuses), [])

    def test_a_project_moved_with_its_files_finds_them_by_relative_path(self):
        pr = self.project()
        saved = PJ.write(pr, self.tmp / "work" / "show", self.reg)
        shutil.move(str(self.tmp / "work"), str(self.tmp / "elsewhere"))
        moved = self.tmp / "elsewhere" / saved.name
        pr = PJ.read(moved)
        statuses = PJ.locate(pr, moved, self.reg)
        self.assertEqual(PJ.missing(statuses), [])
        self.assertTrue(all(s.how == "relative" for s in statuses))
        self.assertEqual(PJ.remap(pr, PJ.found_map(statuses), self.reg), 8)
        ts = pr.tools[0]
        self.assertTrue(Path(ts.inputs[0].path).is_file())
        self.assertEqual(ts.selected, ts.inputs[0].path)
        self.assertTrue(str(self.tmp / "elsewhere") in ts.values["shape"])
        nodes = {n["id"]: n for n in pr.workflows[0].workflow["nodes"]}
        self.assertTrue(Path(nodes["n1"]["path"]).is_file())
        self.assertTrue(Path(nodes["n2"]["values"]["shape"]).is_file())
        self.assertTrue(Path(nodes["n3"]["folder"]).is_dir())
        self.assertTrue(Path(pr.workflows[0].batch[0]).is_file())
        self.assertTrue(all(Path(k).exists() for k in pr.files))

    def test_moved_project_prefers_its_own_copies(self):
        pr = self.project()
        PJ.write(pr, self.tmp / "work" / "show", self.reg)
        shutil.copytree(self.tmp / "work", self.tmp / "copy")       # the originals are still there
        copy = self.tmp / "copy" / "show.atlasproject"
        statuses = PJ.locate(PJ.read(copy), copy, self.reg)
        self.assertTrue(all(str(self.tmp / "copy") in s.found for s in statuses))
        here = self.tmp / "work" / "show.atlasproject"              # not moved: the absolute paths
        statuses = PJ.locate(PJ.read(here), here, self.reg)
        self.assertTrue(all(s.how == "here" for s in statuses))

    def test_a_project_moved_alone_keeps_its_absolute_paths(self):
        pr = self.project()
        saved = PJ.write(pr, self.tmp / "work" / "show", self.reg)
        alone = self.tmp / "desk" / saved.name
        alone.parent.mkdir()
        shutil.move(str(saved), str(alone))
        statuses = PJ.locate(PJ.read(alone), alone, self.reg)
        self.assertEqual(PJ.missing(statuses), [])
        self.assertTrue(all(s.how == "here" for s in statuses))

    def test_missing_files_are_listed_with_who_uses_them(self):
        pr = self.project()
        saved = PJ.write(pr, self.tmp / "work" / "show", self.reg)
        (self.tmp / "work" / "inputs" / "sub" / "b.svg").unlink()
        shutil.rmtree(self.tmp / "work" / "out")
        statuses = PJ.locate(PJ.read(saved), saved, self.reg)
        gone = PJ.missing(statuses)
        self.assertEqual([s.name for s in gone], ["b.svg"])
        self.assertEqual(gone[0].users, ["Demo", "Flow · input"])
        out = next(s for s in statuses if s.folder)
        self.assertTrue(out.missing)                       # a folder: listed, but not among what blocks
        self.assertNotIn(out, gone)

    def test_a_changed_file_is_noticed(self):
        pr = self.project()
        saved = PJ.write(pr, self.tmp / "work" / "show", self.reg)
        (self.tmp / "work" / "inputs" / "a.svg").write_text("much longer now", encoding="utf-8")
        a = next(s for s in PJ.locate(PJ.read(saved), saved, self.reg) if s.name == "a.svg")
        self.assertTrue(a.changed and not a.missing)

    def test_a_path_from_another_system(self):
        other = "/srv/plots/in/head.stl" if sys.platform == "win32" else "C:\\Plots\\in\\head.stl"
        self.assertTrue(PJ.foreign(other))
        self.assertIsNone(PJ.native(other))
        self.assertEqual(PJ.base_name(other), "head.stl")
        pr = PJ.Project(tools=[PJ.ToolState("demo", "1.2", {}, [PJ.InputState(other)])],
                        files={other: PJ.FileEntry("in/head.stl", 4)})
        self.assertEqual([s.name for s in PJ.missing(PJ.locate(pr, None, self.reg))], ["head.stl"])
        self.file("proj/in/head.stl", "head")                 # its relative path still works
        statuses = PJ.locate(pr, self.tmp / "proj" / "p.atlasproject", self.reg)
        self.assertEqual(PJ.missing(statuses), [])
        found = self.tmp / "found"
        self.file("found/deep/head.stl", "head")
        got = PJ.search_folder({other: 4}, found)
        self.assertEqual(Path(got[other]).name, "head.stl")

    def test_folder_search_prefers_the_same_size(self):
        self.file("lib/one/a.svg", "123")
        exact = self.file("lib/two/a.svg", "1234")
        self.file("lib/three/b.svg", "b")
        wanted = {"/gone/a.svg": 4, "/gone/b.svg": None, "/gone/c.svg": None}
        got = PJ.search_folder(wanted, self.tmp / "lib")
        self.assertEqual(Path(got["/gone/a.svg"]), exact)
        self.assertEqual(Path(got["/gone/b.svg"]).name, "b.svg")
        self.assertNotIn("/gone/c.svg", got)
        first = PJ.search_folder(wanted, self.tmp / "lib", limit=1)     # stopped early: only the first look
        self.assertEqual(list(first), ["/gone/a.svg"])
        self.assertNotEqual(Path(first["/gone/a.svg"]), exact)

    def test_one_located_file_finds_its_neighbours(self):
        old = str(self.tmp / "old" / "a.svg")
        others = [str(self.tmp / "old" / "sub" / "b.svg"), str(self.tmp / "elsewhere" / "c.svg"),
                  str(self.tmp / "old" / "d.svg")]
        new = self.file("new/a.svg")
        self.file("new/sub/b.svg")
        self.file("new/c.svg")                               # not under the old folder: found by name beside
        got = PJ.sibling_shift(old, str(new), [old] + others)
        self.assertEqual(Path(got[others[0]]), self.tmp / "new" / "sub" / "b.svg")
        self.assertEqual(Path(got[others[1]]), self.tmp / "new" / "c.svg")
        self.assertNotIn(others[2], got)
        self.assertNotIn(old, got)


# ============================================================================ back-ups, autosave, recent
class Keeping(Base):
    def test_each_save_backs_up_the_last_and_keeps_ten(self):
        pr = self.project()
        path = self.tmp / "work" / "show.atlasproject"
        PJ.write(pr, path, self.reg)
        self.assertEqual(PJ.backups_for(path), [])
        for i in range(PJ.BACKUPS_KEPT + 3):
            pr.notes = f"version {i}"
            PJ.write(pr, path, self.reg)
        backs = PJ.backups_for(path)
        self.assertEqual(len(backs), PJ.BACKUPS_KEPT)
        self.assertEqual(PJ.read(backs[0]).notes, f"version {PJ.BACKUPS_KEPT + 1}")   # the one before the last
        self.assertTrue(str(backs[0]).startswith(str(PJ.backups_root())))
        self.assertNotEqual(PJ.backup_dir(path), PJ.backup_dir(self.tmp / "other" / "show.atlasproject"))

    def test_autosave_comes_back_and_goes(self):
        PJ.clear_autosave()
        self.assertIsNone(PJ.read_autosave())
        pr = self.project()
        PJ.write_autosave(pr, str(self.tmp / "work" / "show.atlasproject"), self.reg)
        got, of = PJ.read_autosave()
        self.assertEqual(of, str(self.tmp / "work" / "show.atlasproject"))
        self.assertEqual(got.notes, pr.notes)
        self.assertNotIn("autosave_of", got.to_dict())
        PJ.clear_autosave()
        self.assertIsNone(PJ.read_autosave())
        PJ.autosave_path().write_text("{broken", encoding="utf-8")
        self.assertIsNone(PJ.read_autosave())
        PJ.clear_autosave()

    def test_recent_list(self):
        s = AppSettings(self.tmp / "cfg")
        paths = [self.tmp / f"p{i}.atlasproject" for i in range(PJ.RECENT_KEPT + 4)]
        for p in paths:
            PJ.add_recent(s, p)
            time.sleep(0.002)
        got = [Path(e["path"]) for e in PJ.recent(s)]
        self.assertEqual(len(got), PJ.RECENT_KEPT)
        self.assertEqual(got[0], paths[-1])
        PJ.pin_recent(s, paths[-1])
        PJ.add_recent(s, paths[0])                           # opened again: on top, but under the pinned one
        got = [Path(e["path"]) for e in PJ.recent(s)]
        self.assertEqual(got[:2], [paths[-1], paths[0]])
        self.assertEqual(len([e for e in PJ.recent(s) if same(e["path"], paths[0])]), 1)
        PJ.forget_recent(s, paths[0])
        self.assertNotIn(paths[0], [Path(e["path"]) for e in PJ.recent(s)])
        PJ.pin_recent(s, paths[-1], False)
        self.assertFalse(PJ.recent(s)[0]["pinned"])

    def test_summary(self):
        pr = self.project()
        saved = PJ.write(pr, self.tmp / "work" / "show", self.reg)
        s = PJ.summary(saved, self.reg)
        self.assertEqual((s["name"], s["tools"], s["workflows"], s["missing"]), ("show", 1, 1, 0))
        self.assertEqual(s["files"], 3)
        bad = self.tmp / "bad.atlasproject"
        bad.write_text("nope", encoding="utf-8")
        self.assertIn("error", PJ.summary(bad))


def same(a, b) -> bool:
    return os.path.normcase(str(a)) == os.path.normcase(str(b))


class CommandLine(Base):
    def run_cli(self, *args):
        env = dict(os.environ)
        return subprocess.run([sys.executable, "-m", "atlas_toolkit", "project", *map(str, args)], capture_output=True,
                              text=True, env=env, timeout=120)

    def test_project_check(self):
        from atlas_toolkit.core.registry import registry
        reg = registry()
        src = self.file("cli/in/a.svg", "<svg/>")
        pr = PJ.Project(tools=[PJ.ToolState("svg-overlap-cleaner", "", {}, [PJ.InputState(str(src))])])
        path = PJ.write(pr, self.tmp / "cli" / "p", reg)
        r = self.run_cli("check", path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("a.svg", r.stdout)
        src.unlink()
        r = self.run_cli("check", path)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("missing", r.stdout.lower())
        bad = self.tmp / "cli" / "bad.atlasproject"
        bad.write_text("nope", encoding="utf-8")
        r = self.run_cli("check", bad)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
