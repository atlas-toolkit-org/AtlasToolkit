"""
The order of the tool groups (Setup › General › Tool groups): Registry.group_order checks and completes a saved list,
and ordered / by_category / by_group take it, while None keeps the standard order the command line and README use.
"""
import _isolate  # first: settings and caches stay in a temporary folder
import dataclasses
import unittest

from atlas_toolkit.core.registry import Registry, registry
from atlas_toolkit.core.tool import CATEGORIES

REG = registry()


def standard() -> list[str]:
    return sorted({t.category for t in REG.tools.values()}, key=lambda c: CATEGORIES[c][1])


def with_plugin() -> Registry:
    """The built-in tools and a plug-in in the "other" category."""
    reg = Registry()
    for t in REG.tools.values():
        reg.tools[t.id] = t
    reg.tools["x-plugin"] = dataclasses.replace(REG.get("mesh-twist"), id="x-plugin", name="X plug-in",
                                                category="other", group="", aliases=())
    return reg


class GroupOrderTests(unittest.TestCase):
    def test_empty_or_none_is_the_standard_order(self):
        self.assertEqual(REG.group_order(None), standard())
        self.assertEqual(REG.group_order([]), standard())
        self.assertEqual(standard()[:5], ["mesh", "mesh2svg", "image", "image2mesh", "svg"])

    def test_unknown_and_repeated_ids_are_dropped_and_missing_ones_filled_in(self):
        cats = standard()
        got = REG.group_order(["mesh", "nowhere", "mesh", 7, None, "svg"])
        self.assertEqual([c for c in got if c in ("mesh", "svg")], ["mesh", "svg"])   # the saved ones keep their order
        self.assertEqual(got, REG.group_order(["mesh", "svg"]))
        self.assertEqual(sorted(got), sorted(cats))                   # every category once
        self.assertEqual(len(got), len(set(got)))
        # a missing category goes after the one it follows in the standard order
        self.assertEqual(REG.group_order(["mesh", "svg"]).index("mesh2svg"), got.index("mesh") + 1)
        self.assertEqual(REG.group_order(list(reversed(cats))), list(reversed(cats)))
        self.assertEqual(REG.group_order(["Mesh → Mesh"]), cats)        # a heading is not an id

    def test_a_plugin_category_keeps_its_place(self):
        reg = with_plugin()
        self.assertEqual(reg.group_order(None)[-1], "other")
        saved = list(reversed(standard()))                              # saved before the plug-in was added
        got = reg.group_order(saved)
        self.assertEqual([c for c in got if c != "other"], saved)       # the saved order stays as it was
        self.assertEqual(got.index("other"), got.index(standard()[-1]) + 1)   # after the group it follows
        self.assertEqual(reg.group_order(["other", *standard()]), ["other", *standard()])
        self.assertEqual(reg.by_group(["other", *standard()])[0][0], CATEGORIES["other"][0])
        self.assertEqual(reg.ordered(["other", *standard()])[0].id, "x-plugin")

    def test_every_order_lists_every_tool_once(self):
        orders = [None, [], ["mesh"], list(reversed(standard())), ["image", "svg", "image2mesh"]]
        for order in orders:
            with self.subTest(order=order):
                listed = [t for _c, subs in REG.by_group(order) for _k, _h, ts in subs for t in ts]
                self.assertEqual(listed, REG.ordered(order))
                self.assertEqual(sorted(t.id for t in listed), sorted(REG.tools))
                self.assertEqual([t for _c, ts in REG.by_category(order) for t in ts], listed)
                heads = [CATEGORIES[c][0] for c in REG.group_order(order)]
                self.assertEqual([c for c, _s in REG.by_group(order)], heads)

    def test_subgroups_keep_their_order_inside_a_moved_group(self):
        first = REG.by_group(["mesh", *[c for c in standard() if c != "mesh"]])[0]
        canonical = next(g for g in REG.by_group() if g[0] == "Mesh → Mesh")
        self.assertEqual(first[0], "Mesh → Mesh")
        self.assertEqual([k for k, _h, _t in first[1]], [k for k, _h, _t in canonical[1]])

    def test_none_is_today_s_order(self):
        key = lambda t: (CATEGORIES[t.category][1], t.group_index, t.name)   # noqa: E731
        self.assertEqual(REG.ordered(), sorted(REG.tools.values(), key=key))
        self.assertEqual(REG.ordered(None), REG.ordered(REG.group_order(None)))


if __name__ == "__main__":
    unittest.main()
