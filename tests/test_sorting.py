"""
Sorting and number words in the Library (core/sorting.py, the SORTS and FIELDS of core/library.py and
core/catalogue.py), without Qt: natural names, numbers, sizes and dates read from search words, every sort key in both
directions with unknown values last, and the conditions in Asset.matches, Model.matches, Library.find and
Catalogue.models.
"""
import _isolate  # first: settings and caches stay in a temporary folder
import datetime as dt
import random
import shutil
import tempfile
import unittest
from pathlib import Path

from atlas_toolkit.core import catalogue as C
from atlas_toolkit.core import library as L
from atlas_toolkit.core import sorting as S

NOW = dt.datetime(2026, 11, 30, 12, 0, 0)


def asset(aid, kind="mesh", name="", **kw):
    ext = {"mesh": ".stl", "image": ".png", "dem": ".tif", "svg": ".svg"}[kind]
    return L.Asset(id=aid, path=f"/files/{aid}{ext}", kind=kind, name=name or aid, **kw)


def assets():
    """A small library with every kind of value, and some unknown ones."""
    return [
        asset("a1", "mesh", "Head 10", added="2026-11-01T10:00:00", used="2026-11-29T09:00:00", size=5_000_000,
              mtime=1_700_000_000.0, stats={"faces": 120_000}, folder_id="f2"),
        asset("a2", "mesh", "head 2", added="2026-10-15T08:00:00", used="", size=800_000,
              mtime=1_750_000_000.0, stats={"faces": 2_400}, folder_id=""),
        asset("a3", "image", "Photo", added="2026-11-28T18:30:00", used="2026-11-30T08:00:00", size=12_000_000,
              mtime=1_760_000_000.0, stats={"width": 4000, "height": 3000}, folder_id="f1"),
        asset("a4", "dem", "Alps", added="2025-06-01T00:00:00", used="2026-01-02T00:00:00", size=40_000_000,
              mtime=None, stats={"width": 1000, "height": 1000}, folder_id="f1"),
        asset("a5", "svg", "Plot", added="2026-11-30T07:00:00", size=None, stats={"width": 100.0, "height": 50.0}),
        asset("a6", "mesh", "Unread", added="", size=None, stats={}),           # stats not read yet
    ]


FOLDERS = {"": "", "f1": "Terrain", "f2": "Busts / Roman"}
CTX = S.ctx(folder_path=lambda fid: FOLDERS.get(fid, ""))


def ids(items):
    return [x.id for x in items]


def arrange(items, key_id, desc=None):
    return ids(S.order(items, L.SORTS_BY[key_id], desc, CTX, name=lambda a: a.title, tie=lambda a: a.path))


class ParsingTests(unittest.TestCase):
    def test_natural_names(self):
        names = ["head 10", "Head 2", "head 1", "Alps", "head 2b", "10 heads"]
        self.assertEqual(sorted(names, key=S.natural_key), ["10 heads", "Alps", "head 1", "Head 2", "head 2b",
                                                            "head 10"])
        self.assertEqual(S.natural_key("ABC"), S.natural_key("abc"))

    def test_numbers_with_units_and_what_rounds_to_them(self):
        self.assertEqual(S.parse_number("100k")[0], 100_000)
        self.assertEqual(S.parse_number("1.5m")[0], 1_500_000)
        self.assertEqual(S.parse_number("2e6")[0], 2_000_000)
        self.assertEqual(S.parse_number("250")[0], 250)
        v, lo, hi = S.parse_number("1.5m")
        self.assertEqual((lo, hi), (1_450_000, 1_550_000))
        self.assertEqual(S.parse_number("20mb", "bytes")[0], 20e6)
        self.assertEqual(S.parse_number("500KB", "bytes")[0], 500e3)
        self.assertEqual(S.parse_number("1g", "bytes")[0], 1e9)
        self.assertEqual(S.parse_number("12mp", "mp")[0], 12)
        for bad, kind in (("abc", "count"), ("10mb", "count"), ("1.2.3", "count"), ("", "count"), ("-5", "count"),
                          ("5tb", "bytes"), ("k", "count")):
            self.assertIsNone(S.parse_number(bad, kind), bad)

    def test_periods_and_moments(self):
        self.assertEqual(S.parse_period("2026", NOW), (dt.datetime(2026, 1, 1), dt.datetime(2027, 1, 1)))
        self.assertEqual(S.parse_period("2026-11", NOW), (dt.datetime(2026, 11, 1), dt.datetime(2026, 12, 1)))
        self.assertEqual(S.parse_period("2026-12", NOW), (dt.datetime(2026, 12, 1), dt.datetime(2027, 1, 1)))
        self.assertEqual(S.parse_period("2026-11-28", NOW), (dt.datetime(2026, 11, 28), dt.datetime(2026, 11, 29)))
        self.assertEqual(S.parse_period("today", NOW), (dt.datetime(2026, 11, 30), dt.datetime(2026, 12, 1)))
        self.assertEqual(S.parse_period("yesterday", NOW), (dt.datetime(2026, 11, 29), dt.datetime(2026, 11, 30)))
        self.assertEqual(S.parse_period("7d", NOW), (NOW - dt.timedelta(days=7),) * 2)
        self.assertEqual(S.parse_period("2w", NOW)[0], NOW - dt.timedelta(days=14))
        self.assertEqual(S.parse_period("1y", NOW)[0], NOW - dt.timedelta(days=365))
        for bad in ("2026-13", "2026-02-30", "nov", "7x", "26"):
            self.assertIsNone(S.parse_period(bad, NOW), bad)

    def test_split_query_keeps_words_it_cannot_read(self):
        text, conds = S.split_query("Bust tris>100k size<=20mb tris:2k type:mesh", L.FIELDS, NOW)
        self.assertEqual(text, "bust type:mesh")
        self.assertEqual([(c.field, c.op, c.value) for c in conds],
                         [("tris", ">", 100_000), ("size", "<=", 20e6), ("tris", "=", 2_000)])
        text, conds = S.split_query("tris>lots colour>3 added>soon", L.FIELDS, NOW)
        self.assertEqual((text, conds), ("tris>lots colour>3 added>soon", []))
        self.assertEqual(S.split_query("px>12", C.FIELDS)[0], "px>12")            # the catalogue has no px
        for op in (">", ">=", "<", "<=", "=", ":"):
            self.assertEqual(len(S.split_query(f"tris{op}5k", C.FIELDS)[1]), 1, op)


class AssetSortTests(unittest.TestCase):
    def test_every_key_both_ways_with_unknown_values_last(self):
        items = assets()
        expect = {
            "name": ["a4", "a2", "a1", "a3", "a5", "a6"],
            "added": ["a5", "a3", "a1", "a2", "a4", "a6"],                  # newest first; a6 has no date
            "used": ["a3", "a1", "a4", "a2", "a5", "a6"],                   # never used last, by name
            "modified": ["a3", "a2", "a1", "a4", "a5", "a6"],
            "size": ["a4", "a3", "a1", "a2", "a5", "a6"],                   # largest first
            "triangles": ["a2", "a1", "a4", "a3", "a5", "a6"],              # fewest first; only read meshes known
            "resolution": ["a3", "a4", "a2", "a1", "a5", "a6"],             # images and DEMs, the rest by name
            "type": ["a2", "a1", "a6", "a3", "a4", "a5"],                   # mesh, image, dem, svg; then by name
            "folder": ["a2", "a5", "a6", "a1", "a4", "a3"],                 # top level, Busts / Roman, Terrain
        }
        for key_id, want in expect.items():
            self.assertEqual(arrange(items, key_id), want, key_id)
        self.assertEqual(set(expect), {k.id for k in L.SORTS})

    def test_reversed_keeps_unknown_values_last(self):
        items = assets()
        for key in L.SORTS:
            fwd = arrange(items, key.id, False)
            back = arrange(items, key.id, True)
            known = [a.id for a in items if key.value(a, CTX) is not None]
            self.assertEqual(fwd[len(known):], back[len(known):], key.id)          # the unknown ones, same order
            self.assertEqual(set(fwd[:len(known)]), set(known), key.id)
            values = [key.value(next(a for a in items if a.id == i), CTX) for i in fwd[:len(known)]]
            self.assertEqual(values, sorted(values), key.id)
            values = [key.value(next(a for a in items if a.id == i), CTX) for i in back[:len(known)]]
            self.assertEqual(values, sorted(values, reverse=True), key.id)

    def test_ties_go_by_natural_name_then_path_whatever_the_input_order(self):
        twins = [asset(f"t{i}", "mesh", n, stats={"faces": 500}) for i, n in
                 enumerate(["Cube 10", "cube 2", "Cube 1", "cube 2"])]
        rng = random.Random(4)
        first = arrange(twins, "triangles")
        self.assertEqual(first, ["t2", "t1", "t3", "t0"])
        for _ in range(20):
            rng.shuffle(twins)
            self.assertEqual(arrange(twins, "triangles"), first)
            self.assertEqual(arrange(twins, "triangles", True), first)          # equal values: name order both ways

    def test_a_value_that_does_not_read_counts_as_unknown(self):
        odd = [asset("x", added="not a date"), asset("y", added="2026-01-01T00:00:00")]
        self.assertEqual(arrange(odd, "added"), ["y", "x"])
        self.assertEqual(arrange(odd, "added", False), ["y", "x"])

    def test_what_cards_show(self):
        a1, a2, a3, a4, a5, a6 = assets()
        k = L.SORTS_BY
        self.assertEqual(k["added"].text(a1), "2026-11-01")
        self.assertEqual(k["used"].text(a2), "never used")
        self.assertEqual(k["size"].text(a1), "5.0 MB")
        self.assertEqual(k["size"].text(a2), "800 KB")
        self.assertEqual(k["size"].text(a6), "")
        self.assertEqual(k["resolution"].text(a3), "12.0 MP")
        self.assertEqual(k["resolution"].text(a1), "")
        self.assertRegex(k["modified"].text(a1), r"^\d{4}-\d\d-\d\d$")
        for plain in ("name", "triangles", "type", "folder"):
            self.assertEqual(k[plain].text(a1), "", plain)

    def test_a_saved_choice_from_another_version_falls_back(self):
        self.assertIs(S.pick(L.SORTS, "no-such-key"), L.SORTS[0])
        self.assertIs(S.pick(L.SORTS, None), L.SORTS[0])
        self.assertIs(S.pick(L.SORTS, "size"), L.SORTS_BY["size"])


class AssetQueryTests(unittest.TestCase):
    def found(self, query):
        cond_now = S.split_query(query, L.FIELDS, NOW)
        out = []
        for a in assets():
            text, conds = cond_now
            if S.conditions_ok(a, conds, L.FIELDS) and a.matches(text):
                out.append(a.id)
        return out

    def test_numbers(self):
        self.assertEqual(self.found("tris>100k"), ["a1"])
        self.assertEqual(self.found("tris<100k"), ["a2"])                   # unread stats never match
        self.assertEqual(self.found("tris>=2.4k"), ["a1", "a2"])
        self.assertEqual(self.found("tris:2k"), ["a2"])                     # 2400 rounds to 2k (1.5k..2.5k)
        self.assertEqual(self.found("tris:3k"), [])
        self.assertEqual(self.found("tris:2.4k"), ["a2"])
        self.assertEqual(self.found("size>10mb"), ["a3", "a4"])
        self.assertEqual(self.found("size<1mb"), ["a2"])
        self.assertEqual(self.found("size:5mb"), ["a1"])
        self.assertEqual(self.found("px>5"), ["a3"])
        self.assertEqual(self.found("px:1"), ["a4"])
        self.assertEqual(self.found("tris>1k head"), ["a1", "a2"])
        self.assertEqual(self.found("tris>1k photo"), [])

    def test_dates(self):
        self.assertEqual(self.found("added>2026-10"), ["a1", "a3", "a5"])      # after October
        self.assertEqual(self.found("added:2026-11"), ["a1", "a3", "a5"])
        self.assertEqual(self.found("added<2026"), ["a4"])
        self.assertEqual(self.found("added>=2026-10-15"), ["a1", "a2", "a3", "a5"])
        self.assertEqual(self.found("added<=2026-10-15"), ["a2", "a4"])
        self.assertEqual(self.found("added>7d"), ["a3", "a5"])                 # in the last 7 days
        self.assertEqual(self.found("added<7d"), ["a1", "a2", "a4"])           # before that
        self.assertEqual(self.found("used:today"), ["a3"])
        self.assertEqual(self.found("used:yesterday"), ["a1"])
        self.assertEqual(self.found("used<2026-02"), ["a4"])                   # never used: unknown, not "before"

    def test_through_matches_and_find(self):
        tmp = Path(tempfile.mkdtemp(prefix="atlas_sorting_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        lib = L.Library(tmp / "library.json", tmp / "thumbs")
        lib.assets = assets()
        self.assertEqual(ids(lib.find("tris>100k")), ["a1"])
        self.assertEqual(ids(lib.find("size>10mb", kinds=["dem"])), ["a4"])
        self.assertEqual(ids(lib.find("type:mesh tris<10k")), ["a2"])
        self.assertTrue(assets()[0].matches("added>2026-10 head"))
        self.assertFalse(assets()[0].matches("added>2026-11-02"))


class CatalogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = C.Catalogue.load()
        cls.models = cls.cat.models()
        cls.status = {m.id: ("local" if i % 3 == 0 else m.kind) for i, m in enumerate(cls.models)}
        cls.ctx = S.ctx(index={m.id: i for i, m in enumerate(cls.models)}, status=lambda m: cls.status[m.id],
                        categories=[c.id for c in cls.cat.categories])

    def arrange(self, key_id, desc=None):
        return S.order(self.models, C.SORTS_BY[key_id], desc, self.ctx, name=lambda m: m.name, tie=lambda m: m.id)

    def test_every_key_both_ways(self):
        self.assertEqual(self.arrange("catalogue"), self.models)
        self.assertEqual(self.arrange("catalogue", True), self.models[::-1])
        names = [S.natural_key(m.name) for m in self.arrange("name")]
        self.assertEqual(names, sorted(names))
        for key_id, attr in (("triangles", "triangles"), ("size", "bytes")):
            up = [getattr(m, attr) for m in self.arrange(key_id)]
            self.assertEqual(up, sorted(up), key_id)
            down = [getattr(m, attr) for m in self.arrange(key_id, True)]
            self.assertEqual(down, sorted(down, reverse=True), key_id)
        cats = [c.id for c in self.cat.categories]
        seen = [m.category for m in self.arrange("category")]
        self.assertEqual(list(dict.fromkeys(seen)), [c for c in cats if c in seen])
        for c in cats:                                        # each category by name
            names = [S.natural_key(m.name) for m in self.arrange("category") if m.category == c]
            self.assertEqual(names, sorted(names))
        ready = [C.READY[self.status[m.id]] for m in self.arrange("ready")]
        self.assertEqual(ready, sorted(ready))
        self.assertEqual(ready[0], 0)
        ready = [C.READY[self.status[m.id]] for m in self.arrange("ready", True)]
        self.assertEqual(ready, sorted(ready, reverse=True))
        self.assertEqual({k.id for k in C.SORTS}, {"catalogue", "name", "triangles", "size", "category", "ready"})

    def test_cards_show_the_download_size(self):
        m = max(self.models, key=lambda m: m.bytes)
        self.assertEqual(C.SORTS_BY["size"].text(m), S.size_text(m.bytes))
        self.assertEqual(C.SORTS_BY["triangles"].text(m), "")

    def test_number_words(self):
        big = self.cat.models(query="tris>500k")
        self.assertTrue(big)
        self.assertTrue(all(m.triangles > 500_000 for m in big))
        self.assertEqual(len(big) + len(self.cat.models(query="tris<=500k")), len(self.models))
        small = self.cat.models(query="size<1mb")
        self.assertTrue(all(m.bytes < 1e6 for m in small))
        shapes = self.cat.models("shapes", query="tris<40k")
        self.assertTrue(shapes and all(m.category == "shapes" and m.triangles < 40_000 for m in shapes))
        torus = self.cat.get("torus")
        self.assertTrue(torus.matches(f"torus tris:{torus.triangles}"))
        self.assertFalse(torus.matches(f"torus tris>{torus.triangles}"))


if __name__ == "__main__":
    unittest.main()
