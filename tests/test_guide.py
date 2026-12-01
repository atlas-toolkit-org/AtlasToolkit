"""The About window's help: the Guide's pages (help/guide/*.md, core/guide.py) and the Tools tab's settings tables
(core/tool_help.py), and that both are built only when they are shown."""
import _isolate  # noqa: F401

import re
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path

from atlas_toolkit.core import guide, tool_help
from atlas_toolkit.core.registry import registry

ROOT = Path(__file__).resolve().parents[1]


class GuidePagesTests(unittest.TestCase):
    def test_every_top_tab_has_a_page_in_its_order(self):
        from atlas_toolkit.ui.shell import TOP_TABS
        from atlas_toolkit.ui.theme import icon_paths
        pages = guide.topics()
        self.assertEqual([p.key for p in pages], [key for key, _label, _icon in TOP_TABS])
        for page, (_key, label, glyph) in zip(pages, TOP_TABS):
            self.assertEqual(page.title, label)
            self.assertEqual(page.icon, glyph, page.key)              # the same icon as its top tab
            self.assertIn(page.icon, icon_paths())
            self.assertTrue(page.summary.endswith("."), page.key)
            self.assertTrue(page.go, page.key)

    def test_pages_have_sections_steps_and_no_stray_markdown(self):
        colours = dict.fromkeys(("text", "text2", "text3", "accent", "link", "code", "tip", "tip_line", "line"),
                                "#123456")
        for page in guide.topics():
            body = page.body()
            kinds = [kind for kind, _lines in guide.blocks(body)]
            self.assertIn("h", kinds, page.key)
            self.assertIn("ol", kinds, page.key)                      # a few first steps
            self.assertEqual(kinds[0], "h", page.key)
            html = guide.to_html(body, colours)
            text = re.sub(r"<[^>]+>", "", html)
            for stray in ("**", "](", "## ", "`"):
                self.assertNotIn(stray, text, page.key)

    def test_every_link_leads_somewhere(self):
        from atlas_toolkit.ui.about import AboutDialog
        from atlas_toolkit.ui.setup import SetupDialog
        keys = {p.key for p in guide.topics()}
        for page in guide.topics():
            for target in guide.links(page.body()):
                place, _, rest = target.partition(":")
                if place == "guide":
                    self.assertIn(rest, keys, (page.key, target))
                elif place == "help":
                    self.assertIn(rest, AboutDialog.TABS, (page.key, target))
                elif place == "setup":
                    self.assertIn(rest, SetupDialog.TABS, (page.key, target))
                else:
                    self.assertTrue(target.startswith("https://"), (page.key, target))

    def test_markdown_subset(self):
        md = ("## Title here\n\nA paragraph\nthat wraps, with **bold**, `code` and [a link](guide:home).\n\n"
              "1. First step\n   goes on.\n2. Second\n\n- one\n- two\n\n> **Tip.** A tip\n> on two lines.\n")
        self.assertEqual([k for k, _ in guide.blocks(md)], ["h", "p", "ol", "ul", "tip"])
        blocks = dict(guide.blocks(md))
        self.assertEqual(blocks["ol"], ["First step goes on.", "Second"])
        self.assertEqual(blocks["tip"], ["**Tip.** A tip on two lines."])
        c = dict.fromkeys(("text", "text2", "text3", "accent", "link", "code", "tip", "tip_line", "line"), "#000000")
        self.assertIn('href="guide:home"', guide.to_html(md, c))
        self.assertIn("&lt;script&gt;", guide.inline("<script>", c))   # text is escaped, never markup
        self.assertEqual(guide.links(md), ["guide:home"])

    def test_a_new_page_is_a_file(self):
        """A later version adds a part of the app by adding a file: no code changes."""
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        for path in guide.folder().glob("*.md"):
            shutil.copy(path, tmp / path.name)
        (tmp / "70-gallery.md").write_text("---\nkey: gallery\ntitle: Gallery\nicon: image\nsummary: Pictures.\n"
                                           "keys: Ctrl+5 · G\ngo: Open it\n---\n## What\n\nText.\n", encoding="utf-8")
        pages = guide.topics(tmp)
        self.assertEqual(pages[-1].key, "gallery")
        self.assertEqual(pages[-1].keys, ("Ctrl+5", "G"))
        self.assertEqual(guide.topic("gallery", tmp).body().strip(), "## What\n\nText.")

    def test_the_pages_ship_with_the_app(self):
        data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertIn("help/guide/*.md", data["tool"]["setuptools"]["package-data"]["atlas_toolkit"])
        self.assertTrue(guide.folder().is_relative_to(ROOT / "src" / "atlas_toolkit"))


class ToolSettingsTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = registry().ordered()
        cls.shared = tool_help.shared_settings(cls.tools)

    def test_every_setting_is_in_the_table_or_named_as_shared(self):
        for tool in self.tools:
            groups, common = tool_help.settings(tool, self.shared)
            own = sum(len(g.rows) for g in groups)
            shared = [p for p in tool.param_list if (p.key, p.label, p.help, p.kind) in self.shared]
            self.assertEqual(own + len(shared), len(tool.param_list), tool.id)
            self.assertEqual(set(common), {p.label for p in shared}, tool.id)
            for g in groups:
                for row in g.rows:
                    self.assertTrue(row.label and row.default, (tool.id, row.label))
            self.assertTrue(tool_help.facts(tool)[0][1], tool.id)

    def test_shared_settings_are_the_same_everywhere(self):
        labels = {sig[1] for sig in self.shared}
        self.assertIn("Seed", labels)
        self.assertIn("Up", labels)
        self.assertIn("Save pens as", labels)
        crop = registry().tools["mesh-crop"]
        groups, _common = tool_help.settings(crop, self.shared)
        rows = {r.label: r for g in groups for r in g.rows}
        self.assertEqual([g.title for g in groups], ["Crop", "Shape", "Placement"])
        self.assertEqual(rows["Irregularity"].values, "0 to 100 %")
        self.assertEqual(rows["Irregularity"].when, "Shape: Faceted solid")
        self.assertTrue(rows["Curve segments"].advanced)
        self.assertIn("Prism", rows["Shape"].values)
        self.assertEqual(rows["Shape"].default, "Box")
        self.assertIn("Needs", dict(tool_help.facts(crop)))

    def test_values_in_words(self):
        from atlas_toolkit.core.params import Bool, Choice, Float, Int, Seed
        self.assertEqual(tool_help.values_text(Float("a", "A", 1.0, min=0, max=2.5, unit="mm")), "0 to 2.5 mm")
        self.assertEqual(tool_help.values_text(Float("a", "A", 1.0, min=0, max=1e12)), "0 or more")
        self.assertEqual(tool_help.values_text(Int("a", "A", 1, min=1, max=20000)), "1 to 20 000")
        self.assertEqual(tool_help.values_text(Bool("a", "A", True)), "on or off")
        self.assertIn("dice", tool_help.values_text(Seed("a", "A", 0)))
        many = Choice("a", "A", "c0", [f"c{i}" for i in range(12)])
        self.assertTrue(tool_help.values_text(many).endswith("and 4 more"))
        self.assertEqual(tool_help.default_text(Bool("a", "A", False)), "off")
        self.assertEqual(tool_help.default_text(Choice("a", "A", "x", [("x", "Ex"), None, ("y", "Why")])), "Ex")


class AboutWindowHelpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="atlas_guide_"))
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        from atlas_toolkit.core.history import History
        from atlas_toolkit.core.settings import AppSettings
        from atlas_toolkit.ui.bridge import JobBridge
        from atlas_toolkit.ui.context import AppContext
        from atlas_toolkit.ui.theme import load_fonts
        load_fonts()
        cls.ctx = AppContext(registry(), AppSettings(cls.tmp / "cfg"), JobBridge(), History(cls.tmp / "h.jsonl"))

    @classmethod
    def tearDownClass(cls):
        cls.ctx.bridge.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def dialog(self):
        from atlas_toolkit.ui.about import AboutDialog
        d = AboutDialog(self.ctx, [("Ctrl+K", "Search")])
        self.addCleanup(d.deleteLater)
        return d

    def test_tabs_are_built_when_shown(self):
        from atlas_toolkit.ui.about import AboutDialog
        d = self.dialog()
        self.assertEqual(d.TABS[:3], ("about", "guide", "tools"))      # the Guide comes before Tools
        self.assertEqual(d.tabs.count(), len(AboutDialog.TABS))
        self.assertEqual(d.built, {"about"})
        self.assertFalse(hasattr(d, "tool_rows"))
        d.tabs.setCurrentIndex(d.TABS.index("tools"))
        self.assertEqual(d.built, {"about", "tools"})
        self.assertEqual(len(d.tool_rows), len(self.ctx.registry.tools))
        self.assertIs(d.tabs.currentWidget().findChild(type(d.tool_filter)), d.tool_filter)
        self.assertEqual([d.tabs.tabText(i) for i in range(d.tabs.count())],
                         [d.TAB_HEADS[k][1] for k in d.TABS])

    def test_guide_pages_load_when_chosen_and_links_follow(self):
        d = self.dialog()
        d.show_tab("guide")
        self.assertEqual(list(d._guide_html), ["project"])               # only the page shown
        self.assertIn("WHAT IT IS FOR", d.guide_text.toPlainText())
        d.show_guide("library")
        self.assertEqual(d.guide_title.text(), "Library")
        self.assertIn("My assets", d.guide_text.toPlainText())
        d.follow_guide_link("guide:workflows")
        self.assertEqual(d.guide_title.text(), "Workflows")
        went = []
        self.ctx.show_page = went.append
        d._guide_go()
        self.assertEqual(went, ["workflows"])
        d.follow_guide_link("help:tools")
        self.assertEqual(d.tabs.currentIndex(), d.TABS.index("tools"))

    def test_settings_tables_are_made_on_demand(self):
        d = self.dialog()
        d.show_tab("tools")
        self.assertEqual(d._tool_panels, {})
        button = d.tool_more["mesh-crop"]
        button.setChecked(True)
        panel = d._tool_panels["mesh-crop"]
        self.assertFalse(panel.isHidden())
        self.assertEqual(button.text(), "Hide settings")
        self.assertIn("Irregularity", d.settings_html(self.ctx.registry.tools["mesh-crop"]))
        button.setChecked(False)
        self.assertTrue(panel.isHidden())
        button.setChecked(True)
        self.assertIs(d._tool_panels["mesh-crop"], panel)                # made once
        self.assertEqual(list(d._tool_panels), ["mesh-crop"])
        for tool in self.ctx.registry.ordered():                         # every tool's table can be made
            self.assertIn("<table", d.settings_html(tool), tool.id)


if __name__ == "__main__":
    unittest.main()
