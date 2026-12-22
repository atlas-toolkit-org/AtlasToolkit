"""
The main window, laid out like the Atlas gallery:

    top bar   brand · Project / Home / Tools / Workflows / Library / Activity tabs · search & command palette · jobs badge · art
              mode · theme · setup · help
    title     the project's name, * while it has unsaved changes (ui/project.py)
    sidebar   tools by category (cyan bar on the active one), groups fold; full or icons only (]), hidden with [
    tool bar  the same list along the top instead (Setup › General › Tool list; ui/toolbar.py)
    page      Project | Home | a tool page | Workflows | Library (ui/library/) | Activity
    footer    status · progress · log drawer toggle
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
                               QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSplitter,
                               QStackedWidget, QVBoxLayout, QWidget)

from ..core.paths import config_dir, reveal
from ..core.runtimes import RUNTIMES
from ..version import APP_NAME, __version__
from .about import AboutDialog
from .activity import ActivityPage
from .home import HomePage
from .palette import Palette
from .project import ProjectPage, ProjectSession
from .setup import SetupDialog
from .sidebar import Sidebar, quick_keys
from .keys import shown
from .theme import icon, label_font, logo_icon, make_logo, mono, sans
from .theme.qss import stylesheet
from .tool_page import ToolPage
from .toolbar import ToolBar
from .portable import PortableBar
from .updates import UpdateBar
from .welcome import WelcomeDialog
from .workflow import WorkflowPage
from .widgets.common import Toaster, apply_icon, badge, icon_button, label, set_badge

# The top tabs: (key, label, icon). Each has a page in the About window's Guide (help/guide/*.md, test_guide checks).
TOP_TABS = (("project", "Project", "project"), ("home", "Home", "grid"), ("tools", "Tools", "process"),
            ("workflows", "Workflows", "pipeline"), ("library", "Library", "catalogue"), ("activity", "Activity", "activity"))

SHORTCUTS = [
    ("/  or  Ctrl+K", "Search tools and actions"),
    ("Ctrl+S · Ctrl+Shift+S", "Save the project · save it as"),
    ("Ctrl+Shift+O", "Open a project"),
    ("Ctrl+O", "Add files to the current tool"),
    ("Ctrl+Enter", "Run the current tool"),
    ("Esc", "Cancel the current run / close the palette"),
    ("[", "Show or hide the tool list (on Workflows, the step list)"),
    ("]", "Tool list: icons only or names"),
    ("Ctrl+L", "Show or hide the log"),
    ("Ctrl+,", "Setup: theme, outputs, components, storage"),
    ("Up / Down  or  the triangles", "Number field: step  (Shift × 10, Ctrl ÷ 10)"),
    ("Ctrl+1 / Ctrl+2 / Ctrl+3 / Ctrl+4", "Home / Activity / Workflows / Library"),
    ("Del", "Library: remove the chosen assets from My assets (the files stay)"),
    ("Tab · Del · P · L · F", "Workflows: add a step · delete · preview · lay out · fit"),
    ("Ctrl+Alt+S · Ctrl+Z / Ctrl+Y", "Workflows: save the workflow · undo / redo"),
    ("Ctrl+N · Ctrl+PgUp / Ctrl+PgDn", "Workflows: add a workflow · show the previous / next one"),
    ("Alt+1 … Alt+9", "Open the n-th tool"),
    ("0  or double-click", "Fit the preview"),
    ("Wheel / drag", "Zoom / pan the preview"),
]


def build_menu_bar(win, bar) -> None:
    """macOS's global menu. People look there for About, Settings and Quit, and Qt moves them to the app menu by their
    roles. Other systems have no menu bar: the window's header holds all of this."""
    def action(menu, text, slot, role=QAction.MenuRole.NoRole, shortcut=None):
        act = QAction(text, win)
        act.setMenuRole(role)
        if shortcut is not None:
            act.setShortcut(shortcut)
        act.triggered.connect(lambda _checked=False: slot())
        menu.addAction(act)
        return act

    app_menu = bar.addMenu("File")
    action(app_menu, f"About {APP_NAME}", lambda: win.show_help("about"), QAction.MenuRole.AboutRole)
    action(app_menu, "Setup…", win.show_setup, QAction.MenuRole.PreferencesRole, "Ctrl+,")
    action(app_menu, f"Quit {APP_NAME}", win.close, QAction.MenuRole.QuitRole, QKeySequence.StandardKey.Quit)
    action(app_menu, "New Project", lambda: win.session.new())
    action(app_menu, "Open Project…", lambda: win.session.open_dialog(), shortcut="Ctrl+Shift+O")
    action(app_menu, "Save Project", lambda: win.session.save(), shortcut="Ctrl+S")
    action(app_menu, "Save Project As…", lambda: win.session.save_as(), shortcut="Ctrl+Shift+S")
    app_menu.addSeparator()
    action(app_menu, "Add Files…", lambda: win._page_call("pick_files"))
    action(app_menu, "Close Window", win.close, shortcut=QKeySequence.StandardKey.Close)
    view = bar.addMenu("View")
    action(view, "Project", win.show_project)
    action(view, "Home", win.show_home)
    action(view, "Activity", win.show_activity)
    action(view, "Workflows", win.open_workflow)
    action(view, "Library", win.show_library)
    help_menu = bar.addMenu("Help")
    help_menu.addAction(f"{APP_NAME} Help", lambda: win.show_help("about"))
    help_menu.addAction("Welcome Window", lambda: win.show_welcome())


class MainWindow(QMainWindow):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.pages: dict[str, ToolPage] = {}
        self.nav: dict[str, QPushButton] = {}
        self.current_tool: str | None = None
        self.about: AboutDialog | None = None
        self.setup: SetupDialog | None = None
        self.welcome: WelcomeDialog | None = None
        self.library_page = None                  # the Library tab, made when first shown
        self._start_page = ctx.settings.get("last_page", "home")   # before show_home() below overwrites it
        self._sidebar_on = bool(ctx.settings.get("sidebar_on", True))
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(logo_icon())
        self.setAcceptDrops(True)
        self.resize(1440, 900)
        self.setMinimumSize(1180, 700)
        ctx.toast = self.toast
        ctx.open_tool = self.open_tool
        ctx.open_workflow = self.open_workflow
        ctx.show_project = self.show_project
        ctx.show_library = self.show_library
        ctx.show_page = self.show_page
        ctx.show_help = self.show_help
        ctx.show_setup = self.show_setup
        from . import catalogue as _catalogue
        _catalogue.set_context(ctx)          # the model catalogue window, from any place a mesh is chosen
        ctx.run_finished = self.run_finished
        ctx.status = self.set_status
        ctx.log = self.log
        self.toaster = None
        self.quiet_close = False                  # a snapshot closes without asking about the project
        self.unattended = False                   # a snapshot: nothing waits for an answer (missing files)
        self.session = ProjectSession(self)      # the project the window holds (ui/project.py)
        ctx.project = self.session
        self._build()
        self.toaster = Toaster(self.centralWidget())
        ctx.bridge.activity.connect(self._activity)
        ctx.bridge.progress.connect(self._progress)
        ctx.theme_changed.connect(self._retheme)
        ctx.art_changed.connect(self._reart)
        ctx.runtimes_changed.connect(self._runtimes_changed)
        ctx.prefs_changed.connect(self._pref_changed)
        self._shortcuts()
        self._retheme(ctx.theme)
        self.show_home()
        self.updatebar.start()
        geo = ctx.settings.get("geometry")
        if geo:
            try:
                self.restoreGeometry(bytes.fromhex(geo))
            except ValueError:
                pass

    # ================================================================== layout
    def _build(self) -> None:
        root = QWidget(objectName="root")
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.setCentralWidget(root)
        lay.addWidget(self._topbar())
        self.updatebar = UpdateBar(self.ctx)          # new versions: asks once, then tells (ui/updates.py)
        self.ctx.check_updates = self.updatebar.check_now
        lay.addWidget(self.updatebar)
        self.portablebar = PortableBar(self.ctx, lambda: self.show_setup("components"))    # only a portable copy shows it
        lay.addWidget(self.portablebar)
        self.toolbar = ToolBar(self.ctx, root)
        self.toolbar.open_tool.connect(self.open_tool)
        self.toolbar.move_to_side.connect(lambda: self.ctx.set_pref("tool_nav", "side"))
        lay.addWidget(self.toolbar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.sidebar = Sidebar(self.ctx)
        self.sidebar.open_tool.connect(self.open_tool)
        self.sidebar.move_to_top.connect(lambda: self.ctx.set_pref("tool_nav", "top"))
        self.nav = self.sidebar.nav
        body.addWidget(self.sidebar)
        self.vsplit = QSplitter(Qt.Vertical)
        self.vsplit.setChildrenCollapsible(True)
        self.vsplit.setHandleWidth(1)
        self.stack = QStackedWidget()
        self.home = HomePage(self.ctx)
        self.activity = ActivityPage(self.ctx)
        self.workflows = WorkflowPage(self.ctx)
        self.workflows.saved_changed.connect(self._palette_entries)
        self.workflows.saved_changed.connect(self.home.refresh_workflows)
        self.project_page = ProjectPage(self.ctx, self.session)
        self.session.changed.connect(self._update_title)
        self.session.recent_changed.connect(self._palette_entries)
        self.stack.addWidget(self.project_page)
        self.stack.addWidget(self.home)
        self.stack.addWidget(self.activity)
        self.stack.addWidget(self.workflows)
        self.vsplit.addWidget(self.stack)
        self.logbox = QPlainTextEdit(readOnly=True)
        self.logbox.setMaximumBlockCount(10000)
        self.logbox.setPlaceholderText("Messages from every tool appear here.")
        self.vsplit.addWidget(self.logbox)
        self.vsplit.setSizes([800, 0])
        bw = QWidget()
        bw.setLayout(body)
        body.addWidget(self.vsplit, 1)
        lay.addWidget(bw, 1)
        lay.addWidget(self._footer())
        self.palette = Palette(root, self.search, self.ctx.theme)
        self._palette_entries()

    def _topbar(self) -> QWidget:
        bar = QFrame(objectName="topbar")
        bar.setFixedHeight(60)
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(18, 0, 16, 0)
        hl.setSpacing(10)
        self.btn_side = icon_button("sidebar", "Show or hide the tool list  ( [ )", None)
        self.btn_side.clicked.connect(self.toggle_sidebar)
        hl.addWidget(self.btn_side)
        logo = QLabel()
        logo.setPixmap(make_logo(68).scaled(34, 34, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        hl.addWidget(logo)
        brand = QVBoxLayout()
        brand.setSpacing(0)
        brand.setContentsMargins(0, 0, 0, 0)
        name = QLabel("ATLAS")
        name.setObjectName("brandName")
        f = sans(13, 600)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 13 * 0.22)
        name.setFont(f)
        sub = QLabel(f"PEN-PLOTTER TOOLKIT · V{__version__}")
        sub.setObjectName("brandSub")
        sub.setFont(label_font(9.5))
        brand.addStretch(1)
        brand.addWidget(name)
        brand.addWidget(sub)
        brand.addStretch(1)
        hl.addLayout(brand)
        hl.addSpacing(22)
        self.tabs = {}
        grp = QButtonGroup(self)
        for key, text, ic in TOP_TABS:
            b = QPushButton(text, checkable=True)
            b.setProperty("tab", "true")
            b.setIconSize(QSize(16, 16))
            b._icon_name = ic
            b.setCursor(Qt.PointingHandCursor)
            grp.addButton(b)
            hl.addWidget(b)
            self.tabs[key] = b
        self.tabs["project"].clicked.connect(self.show_project)
        self.tabs["project"].setToolTip("Save and open projects: the tools, their files and settings, the workflow")
        self.tabs["home"].clicked.connect(self.show_home)
        self.tabs["tools"].clicked.connect(lambda: self.open_tool(self.current_tool or self._tools_in_order()[0].id))
        self.tabs["activity"].clicked.connect(self.show_activity)
        self.tabs["workflows"].clicked.connect(lambda: self.open_workflow())
        self.tabs["library"].clicked.connect(self.show_library)
        self.tabs["library"].setToolTip("The Library: your own models, images, DEMs and drawings, and the Atlas "
                                        "catalogue's ready-made models  (Ctrl+4)")
        hl.addSpacing(16)
        sw = QWidget()
        sl = QHBoxLayout(sw)
        sl.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("Search tools and actions   ( / )")
        self.search.setMinimumWidth(260)
        self.search.setMaximumWidth(520)
        self.search_icon = QAction(self.search)
        self.search.addAction(self.search_icon, QLineEdit.LeadingPosition)
        sl.addWidget(self.search, 1)
        hl.addWidget(sw, 1)
        hl.addStretch(0)
        self.jobs_badge = badge("idle")
        self.jobs_badge.setToolTip("Jobs running and queued")
        hl.addWidget(self.jobs_badge)
        self.btn_art = icon_button("paper", "Artwork on paper or blueprint", None, checkable=True)
        self.btn_art.setChecked(self.ctx.art == "blueprint")
        self.btn_art.toggled.connect(lambda on: self.ctx.set_art("blueprint" if on else "paper"))
        self.btn_theme = icon_button("moon", "Dark or light theme", None)
        self.btn_theme.clicked.connect(lambda: self.ctx.set_theme("light" if self.ctx.theme.dark else "dark"))
        self.btn_setup = icon_button("gear", shown("Setup: theme, outputs, components, storage  (Ctrl+,)"), None)
        self.btn_setup.clicked.connect(lambda: self.show_setup())
        self.btn_help = icon_button("info", "About: tools, shortcuts, changelog, credits", None)
        self.btn_help.clicked.connect(self.show_help)
        for b in (self.btn_art, self.btn_theme, self.btn_setup, self.btn_help):
            hl.addWidget(b)
        return bar

    def _footer(self) -> QWidget:
        foot = QFrame(objectName="footer")
        foot.setFixedHeight(32)
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(18, 0, 12, 0)
        fl.setSpacing(10)
        self.status = QLabel("Ready.", objectName="status")
        self.status.setFont(mono(11.5))
        fl.addWidget(self.status, 1)
        self.progress = QProgressBar(textVisible=False)
        self.progress.setFixedWidth(200)
        self.progress.hide()
        fl.addWidget(self.progress)
        self.btn_log = QPushButton("Log")
        self.btn_log.setProperty("variant", "ghost")
        self.btn_log.setCheckable(True)
        self.btn_log.setIconSize(QSize(14, 14))
        self.btn_log._icon_name = "log"
        self.btn_log.toggled.connect(self.toggle_log)
        fl.addWidget(self.btn_log)
        self.warn_count = 0
        return foot

    def _palette_entries(self) -> None:
        e = []
        for t in self._tools_in_order():
            needs = self.ctx.needs_short(t)
            e.append((t.name, f"{t.place} · {t.io_badge}" + (f" · ⚠ {needs} (not found)" if needs else ""),
                      t.icon, lambda tid=t.id: self.open_tool(tid)))
        e += [
            ("Project", "save and open projects, recent projects, missing files", "project", self.show_project),
            ("New project", "an empty session: tools' lists empty, the workflow closes", "plus",
             lambda: self.session.new()),
            ("Open project…", ".atlasproject  (Ctrl+Shift+O)", "folder", lambda: self.session.open_dialog()),
            ("Save project", "the tools, their files and settings, the workflow  (Ctrl+S)", "save",
             lambda: self.session.save()),
            ("Save project as…", "under another name  (Ctrl+Shift+S)", "save", lambda: self.session.save_as()),
            ("Find missing files", "files the project names that are not there", "search",
             lambda: self.session.find_missing()),
            ("Home", "overview and drop zone", "grid", self.show_home),
            ("Workflows", "chain tools into a pipeline", "pipeline", lambda: self.open_workflow()),
            ("New workflow", "an empty pipeline", "plus", lambda: self.open_workflow().new_workflow()),
            ("Library", "your assets and the Atlas catalogue  (Ctrl+4)", "catalogue", self.show_library),
            ("Add to Library…", "3D models, images, DEMs, SVG drawings: kept where they are", "plus",
             lambda: self.show_library().pick_files()),
            ("Find missing assets", "Library files that moved or whose drive is not connected", "search",
             lambda: self.show_library().browser.find_missing()),
            ("Clear workflow cache", "intermediate files of workflow runs", "trash", self.workflows.clear_cache),
            ("Activity", "past runs", "activity", self.show_activity),
            ("Toggle dark / light theme", "appearance", "moon",
             lambda: self.ctx.set_theme("light" if self.ctx.theme.dark else "dark")),
            ("Toggle paper / blueprint", "appearance", "blueprint", lambda: self.btn_art.toggle()),
            ("Show log", "messages from every run", "log", lambda: self.btn_log.setChecked(True)),
            ("Show or hide the tool list", "side bar or top bar", "sidebar", self.toggle_sidebar),
            ("Tool list: side bar or top bar", "layout", "topbar", self.switch_nav),
            ("Tool list: icons only or names", "side bar", "sidebar", self.toggle_rail),
            ("Fold or unfold every tool group", "side bar", "layers", self._fold_all),
            ("Open plug-ins folder", "add tools without rebuilding", "folder",
             lambda: reveal(config_dir() / "plugins")),
            ("Open settings folder", "settings, presets, history", "folder", lambda: reveal(config_dir())),
            ("Setup", "theme, start-up, outputs, jobs, components, presets, storage", "gear",
             lambda: self.show_setup()),
            ("When an output exists", "overwrite, ask, or keep both (date-time suffix)", "gear",
             lambda: self.show_setup("outputs")),
            ("Clear cache, history or settings", "storage and housekeeping", "trash",
             lambda: self.show_setup("storage")),
            ("Manage presets", "your presets and preset packs: load, save to a file, rename, delete, hide", "tag",
             lambda: self.show_setup("presets")),
            ("Load presets or a preset pack", ".atlaspreset, .atlaspack or a .zip holding them", "folder",
             lambda: self.show_setup("presets").presets_panel.import_files()),
            ("About Atlas Toolkit", "version, system, diagnostics", "info", self.show_help),
            ("Welcome window", "notes before you start, what's new, tips", "star", self.show_welcome),
            ("Keyboard shortcuts", "help", "info", lambda: self.show_help("shortcuts")),
            ("Changelog", "what's new in each version", "clock", lambda: self.show_help("changelog")),
            ("Guide", "help: how Project, Home, Tools, Workflows, Library and Activity work", "doc",
             lambda: self.show_help("guide")),
            ("All tools", "every tool with its icon and summary, and a table of its settings", "process",
             lambda: self.show_help("tools")),
            ("Credits", "who made it, open-source parts", "star", lambda: self.show_help("credits")),
            ("Command line", "run tools from a terminal: commands, options, examples", "code",
             lambda: self.show_help("cli")),
            ("Optional components", "set up " + ", ".join(rt.label for rt in RUNTIMES.values()), "layers",
             lambda: self.show_setup("components")),
        ]
        e += [(p.stem, "open workflow", "pipeline", lambda p=p: self.open_workflow(p))
              for p in self.workflows.saved_workflows()[:20]]
        e += [(Path(r["path"]).stem, "open project", "project", lambda p=r["path"]: self.session.open(p))
              for r in self.session.recent() if Path(r["path"]).is_file()]
        self.palette.set_entries(e)

    def _shortcuts(self) -> None:
        def sc(seq, fn):
            s = QShortcut(QKeySequence(seq), self)
            s.setContext(Qt.WindowShortcut)
            s.activated.connect(fn)
            return s
        sc("Ctrl+K", self.palette.open)
        sc("/", self._slash)
        sc("[", self._bracket)
        sc("]", lambda: None if self._typing() else self.toggle_rail())
        sc("Ctrl+L", lambda: self.btn_log.toggle())
        if sys.platform == "darwin":
            build_menu_bar(self, self.menuBar())     # it has the Setup shortcut there: two would cancel each other
        else:
            sc("Ctrl+,", lambda: self.show_setup())
        sc("Ctrl+1", self.show_home)
        sc("Ctrl+2", self.show_activity)
        sc("Ctrl+3", lambda: self.open_workflow())
        sc("Ctrl+4", self.show_library)
        sc("Ctrl+O", lambda: self._page_call("pick_files"))
        if sys.platform != "darwin":              # the File menu has them there
            sc("Ctrl+S", lambda: self.session.save())
            sc("Ctrl+Shift+S", lambda: self.session.save_as())
            sc("Ctrl+Shift+O", lambda: self.session.open_dialog())
        sc("Ctrl+Return", lambda: self._page_call("run_all"))
        sc("Ctrl+Enter", lambda: self._page_call("run_all"))
        sc("Escape", lambda: self.palette.close_palette() if self.palette.isVisible() else self._page_call("cancel"))
        for i in range(1, 10):                    # the side bar's Alt+n, in the order Setup gives the groups
            sc(f"Alt+{i}", lambda key=f"Alt+{i}": self._quick_tool(key))

    def _tools_in_order(self) -> list:
        """Every tool as the Tools tab lists them (Setup › General › Tool groups)."""
        return self.ctx.registry.ordered(self.ctx.group_order("tools"))

    def _quick_tool(self, key: str) -> None:
        tool_id = next((tid for tid, k in quick_keys(self._tools_in_order()).items() if k == key), None)
        if tool_id is not None:
            self.open_tool(tool_id)

    def _typing(self) -> bool:
        w = QApplication.focusWidget()
        return isinstance(w, (QLineEdit, QPlainTextEdit)) or (w is not None and w.inherits("QAbstractSpinBox"))

    def _slash(self) -> None:
        if not self._typing():
            self.palette.open()

    def _bracket(self) -> None:
        if not self._typing():
            self.toggle_sidebar()

    def toggle_sidebar(self) -> None:
        """Show or hide the tool list; on Workflows, the step list that takes its place."""
        page = self.stack.currentWidget()
        if page is self.workflows:
            self.workflows.toggle_library()
            return
        if not self._on_tool_page():               # Project, Home, Library, Activity: no tool list to show
            return
        self._sidebar_on = not self._sidebar_on
        self.ctx.settings.set("sidebar_on", self._sidebar_on)
        self._show_nav()

    def switch_nav(self) -> None:
        self.ctx.set_pref("tool_nav", "top" if self.ctx.pref("tool_nav") == "side" else "side")

    def _on_tool_page(self) -> bool:
        page = self.stack.currentWidget()
        return page is not None and any(page is p for p in self.pages.values())

    def _show_nav(self) -> None:
        """The tool list as the settings have it: a side bar or a top bar, shown or hidden. Only on the tools' own
        pages: Project, Home, Library and Activity are not where tools are picked, and on Workflows its step list
        takes its place (the button then shows or hides that)."""
        top = self.ctx.pref("tool_nav") == "top"
        tools = self._on_tool_page()
        on = self._sidebar_on and tools
        self.sidebar.setVisible(on and not top)
        self.toolbar.setVisible(on and top)
        apply_icon(self.btn_side, self.ctx.theme, "topbar" if top else "sidebar")
        self.btn_side.setEnabled(tools or self.stack.currentWidget() is self.workflows)

    def _mark_current(self, tool_id: str | None) -> None:
        self.sidebar.set_current(tool_id)
        self.toolbar.set_current(tool_id)

    def toggle_rail(self) -> None:
        """Icons only or names, showing the list if it was hidden."""
        if self.stack.currentWidget() is self.workflows:
            self.workflows.toggle_library_rail()
            return
        if self.ctx.pref("tool_nav") == "top":
            self.set_status("Icons only is for the side bar: the tool list is along the top.")
            return
        self.sidebar.set_mode("full" if self.sidebar.rail else "icons")
        if not self._sidebar_on:
            self.toggle_sidebar()

    def _fold_all(self) -> None:
        if self.stack.currentWidget() is self.workflows:
            self.workflows.library.fold_all()
        elif self.ctx.pref("tool_nav") == "top":
            self.set_status("The top bar shows its groups unfolded.")
        else:
            self.sidebar.fold_all()

    def _page_call(self, name: str) -> None:
        fn = getattr(self.stack.currentWidget(), name, None)
        if callable(fn):
            fn()

    # ================================================================== navigation
    def show_page(self, key: str) -> None:
        """A top tab by its key (project, home, tools, workflows, library, activity), as a click on it: the Guide's
        buttons go there."""
        if key in self.tabs:
            self.tabs[key].click()

    def _select_tab(self, key: str) -> None:
        for k, b in self.tabs.items():
            b.setChecked(k == key)

    def show_project(self) -> None:
        self.stack.setCurrentWidget(self.project_page)
        self._show_nav()
        self._select_tab("project")
        self._mark_current(None)
        self.ctx.settings.set("last_page", "project")
        self.set_status(f"Project: {self.session.name}.")

    def _update_title(self) -> None:
        s = self.session
        self.setWindowTitle(f"{s.title()} — {APP_NAME}" if (s.path or s.dirty) else APP_NAME)
        self.tabs["project"].setText("Project *" if s.dirty else "Project")

    def show_home(self) -> None:
        self.stack.setCurrentWidget(self.home)
        self._show_nav()
        self._select_tab("home")
        self._mark_current(None)
        self.ctx.settings.set("last_page", "home")
        self.set_status("Ready.")

    def library(self):
        """The Library page, made the first time it is needed."""
        if self.library_page is None:
            from .library.page import LibraryPage
            self.library_page = LibraryPage(self.ctx)
            self.stack.addWidget(self.library_page)
        return self.library_page

    def show_library(self):
        """The Library tab: My assets and the Atlas catalogue (ui/library/)."""
        page = self.library()
        self.stack.setCurrentWidget(page)
        self._show_nav()
        self._select_tab("library")
        self._mark_current(None)
        self.ctx.settings.set("last_page", "library")
        page.shown()
        self.set_status(page.status_text())
        return page

    def _leave_library(self) -> None:
        if self.library_page is not None and self.stack.currentWidget() is self.library_page:
            self.library_page.leaving()

    def show_activity(self) -> None:
        self.activity.reload()
        self.stack.setCurrentWidget(self.activity)
        self._show_nav()
        self._select_tab("activity")
        self._mark_current(None)
        self.ctx.settings.set("last_page", "activity")

    def page(self, tool_id: str) -> ToolPage:
        if tool_id not in self.pages:
            p = ToolPage(self.ctx.registry.get(tool_id), self.ctx)
            p.send_to.connect(lambda tid, paths: self.open_tool(tid, paths))
            p.set_art(self.ctx.art)
            self.pages[tool_id] = p
            self.stack.addWidget(p)
            self.session.page_opened(tool_id)      # opening a tool is not using it (ui/project.py)
        return self.pages[tool_id]

    def open_tool(self, tool_id: str, paths: list | None = None, values: dict | None = None) -> ToolPage | None:
        if tool_id not in self.ctx.registry.tools:
            self.toast(f"Unknown tool {tool_id}.", "danger")
            return None
        p = self.page(tool_id)
        self.stack.setCurrentWidget(p)
        self._show_nav()
        self.current_tool = tool_id
        self.ctx.settings.set("last_tool", tool_id)
        self.ctx.settings.set("last_page", "tool")
        self._select_tab("tools")
        self._mark_current(tool_id)
        if paths:
            p.add_paths(paths, values)
        elif values:
            p.form.set_values(p.tool.values(values))
            p._settings_changed()
        self.set_status(p.status_text())
        return p

    def open_workflow(self, path=None, paths: list | None = None) -> WorkflowPage:
        """Show the Workflows page; open a saved workflow and add files to run on, when given."""
        self.stack.setCurrentWidget(self.workflows)
        self._show_nav()                         # the page's own step library takes its place
        self._select_tab("workflows")
        self._mark_current(None)
        self.ctx.settings.set("last_page", "workflows")
        if path:
            self.workflows.open_path(path)
        if paths:
            self.workflows.add_paths(paths)
        self.set_status(self.workflows.status_text())
        return self.workflows

    def restore_last_page(self) -> None:
        """Setup › General › "Open at start": the tool, workflow or page the app was closed on."""
        page, tool = self._start_page, self.ctx.settings.get("last_tool")
        if page == "tool" and tool in self.ctx.registry.tools:
            self.open_tool(tool)
        elif page == "workflows":
            self.open_workflow()              # the page reopens its last workflow by itself
        elif page == "activity":
            self.show_activity()
        elif page == "project":
            self.show_project()
        elif page == "library":
            self.show_library()

    # ================================================================== drops
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def import_preset_files(self, paths: list, ask: bool = True) -> int:
        """Load dropped or opened preset files, packs or .zip files holding them, after showing what they hold
        (ui/preset_install.py); returns how many packs and preset files were installed."""
        from .preset_install import install_files
        plan = install_files(self, self.ctx.presets, paths, self.toast, registry=self.ctx.registry, ask=ask)
        return sum(1 for i in plan.items if i.done) if plan else 0

    def dropEvent(self, e):
        from .app import is_preset_file
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        page = self.stack.currentWidget()
        preset_files = [p for p in paths if is_preset_file(p)]
        if preset_files:
            self.import_preset_files(preset_files)
            paths = [p for p in paths if p not in preset_files]
            if not paths:
                return
        projects = [p for p in paths if p.lower().endswith(".atlasproject")]
        flows = [p for p in paths if p.lower().endswith(".atlasflow")]
        if projects:
            self.session.open(projects[0])
        elif flows:
            self.open_workflow(flows[0])
        elif page is self.workflows or (page is not None and page is self.library_page):
            page.add_paths(paths)
        elif isinstance(page, ToolPage):
            page.add_paths(paths)
        else:
            self.home.route(paths)

    # ================================================================== status, jobs, log
    def set_status(self, text: str) -> None:
        self.status.setText(text)

    def _activity(self, running: int, queued: int) -> None:
        if running or queued:
            set_badge(self.jobs_badge, f"● {running} running" + (f" · {queued} queued" if queued else ""), "live")
        else:
            set_badge(self.jobs_badge, "idle", "")
            self.progress.hide()
            page = self.stack.currentWidget()
            if hasattr(page, "status_text"):
                self.set_status(page.status_text())

    def _progress(self, jid: int, frac: float, msg: str) -> None:
        job = self.ctx.bridge.meta.get(jid)
        if job is None or job.mode not in ("run", "draft"):
            return
        self.progress.setRange(0, 1000)
        self.progress.setValue(int(frac * 1000))
        self.progress.show()
        name = Path(job.src).name
        self.set_status(f"{name}: {frac * 100:.0f}%  {msg}")

    def log(self, level: str, msg: str, source: str = "") -> None:
        th = self.ctx.theme
        color = {"error": th["danger"], "warning": th["warning"]}.get(level, th["text-2"])
        stamp = time.strftime("%H:%M:%S")
        safe = msg.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.logbox.appendHtml(f'<span style="color:{th["text-3"]}">{stamp}</span>&nbsp;&nbsp;'
                               f'<span style="color:{color}">{level:<7}</span>&nbsp;&nbsp;'
                               f'<span style="color:{th["text-3"]}">{source}</span>&nbsp;&nbsp;{safe}')
        if level in ("warning", "error"):
            self.warn_count += 1
            self.btn_log.setText(f"Log · {self.warn_count}")

    def toggle_log(self, on: bool) -> None:
        sizes = self.vsplit.sizes()
        total = sum(sizes)
        self.vsplit.setSizes([total - 220, 220] if on else [total, 0])
        if on:
            self.warn_count = 0
            self.btn_log.setText("Log")

    def toast(self, text: str, tone: str = "", action_text: str = "", on_action=None, ms: int = 3200) -> None:
        if self.toaster is not None:
            self.toaster.show(text, self.ctx.theme, tone, action_text, on_action, ms)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toaster is not None:
            self.toaster.layout()

    def run_finished(self, outputs: list) -> None:
        """A Run batch (tool page or workflow) ended: what Setup › Outputs › "When a run ends" asks for."""
        if self.ctx.pref("finish_sound"):
            QApplication.beep()
        if self.ctx.pref("finish_alert") and not self.isActiveWindow():
            QApplication.alert(self)
        if self.ctx.pref("reveal_after_run") and outputs:
            reveal(Path(outputs[0]))

    # ================================================================== help
    def show_help(self, tab: str = "about"):
        """The About window (modeless; one at a time), on `tab`. Its former Setup tab is the Setup window's
        Components."""
        if tab == "setup":
            return self.show_setup("components")
        if self.about is None:
            self.about = AboutDialog(self.ctx, [(shown(keys), shown(what)) for keys, what in SHORTCUTS], self)
            self.about.finished.connect(lambda _r: setattr(self, "about", None))
            self.about.setAttribute(Qt.WA_DeleteOnClose)
        self.about.show_tab(tab)
        self.about.showNormal()
        self.about.raise_()
        self.about.activateWindow()
        return self.about

    def show_setup(self, tab: str = "general") -> SetupDialog:
        """The Setup window (modeless; one at a time), on `tab`."""
        if self.setup is None:
            self.setup = SetupDialog(self.ctx, self)
            self.setup.finished.connect(lambda _r: setattr(self, "setup", None))
            self.setup.setAttribute(Qt.WA_DeleteOnClose)
        self.setup.show_tab(tab)
        self.setup.showNormal()
        self.setup.raise_()
        self.setup.activateWindow()
        return self.setup

    def show_welcome(self) -> WelcomeDialog:
        """The welcome window (modeless; one at a time): at start (ui/app.py), and from the search box."""
        if self.welcome is None:
            self._open_welcome()
        self.welcome.raise_()
        self.welcome.activateWindow()
        return self.welcome

    def _open_welcome(self, tip_page: int | None = None) -> None:
        dialog = self.welcome = WelcomeDialog(self.ctx, self, tip_page)
        dialog.finished.connect(lambda _r: setattr(self, "welcome", None))
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.show()

    def _pref_changed(self, key: str) -> None:
        if key == "update_check":
            self.updatebar.pref_changed()
        elif key == "tool_nav":
            self._show_nav()
            if self.setup is not None:
                self.setup.show_nav()
        elif key == "show_welcome":
            if self.welcome is not None:
                self.welcome.show_pref()
            if self.setup is not None:
                self.setup.show_welcome_pref()
        elif key == "workers":
            self.ctx.bridge.runner.process.set_workers(self.ctx.pref("workers"))
        elif key == "preview_delay_ms":
            for p in self.pages.values():
                p.debounce.setInterval(self.ctx.pref("preview_delay_ms"))
        elif key == "tool_group_order":
            self._reorder_tools()
        elif key in ("workflow_group_order", "workflow_group_follow"):
            self.workflows.library.refresh()

    def _reorder_tools(self) -> None:
        """Setup › General › Tool groups changed the Tools tab's order: every list of tools follows at once, its
        widgets moved rather than rebuilt (the open tool, folds and views stay); Alt+n follows the side bar."""
        order = self.ctx.group_order("tools")
        self.sidebar.reorder(order)
        self.toolbar.reorder(order)
        self.home.reorder(order)
        self._palette_entries()
        if self.ctx.pref("workflow_group_follow"):
            self.workflows.library.refresh()

    # ================================================================== appearance
    def _runtimes_changed(self) -> None:
        """A required program was found or lost (located, installed, removed): every list and page updates."""
        self.sidebar.refresh_availability()
        self.toolbar.refresh_availability()
        self.home.refresh_availability()
        self.workflows.refresh_availability()
        for p in self.pages.values():
            p._check_runtimes()
        self._palette_entries()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.ActivationChange and self.isActiveWindow():
            self.ctx.refresh_runtimes()              # back from installing Blender, say: look again (cheap)
            if self.library_page is not None and self.stack.currentWidget() is self.library_page:
                self.library_page.shown()            # files moved or a drive came back meanwhile

    def _retheme(self, theme) -> None:
        app = QApplication.instance()
        app.setStyleSheet(stylesheet(theme))
        pal = app.palette()                          # links in rich text (hints) take the accent, not Qt's blue
        for role in (QPalette.Link, QPalette.LinkVisited):
            pal.setColor(role, QColor(theme["accent"]))
        app.setPalette(pal)
        self.search_icon.setIcon(icon("search", theme["text-3"], 16))
        for b in self.tabs.values():
            b.setIcon(icon(b._icon_name, theme["text-3"], 16, active=theme["text"]))
        self.sidebar.retheme(theme)
        self.toolbar.retheme(theme)
        apply_icon(self.btn_side, theme)
        self.updatebar.retheme(theme)
        self.portablebar.retheme(theme)
        apply_icon(self.btn_theme, theme, "sun" if theme.dark else "moon")
        apply_icon(self.btn_art, theme, "blueprint" if self.ctx.art == "blueprint" else "paper")
        apply_icon(self.btn_setup, theme)
        apply_icon(self.btn_help, theme)
        self.btn_log.setIcon(icon("log", theme["text-2"], 14))
        self.palette.theme = theme
        if self.about is not None:               # its icons and tiles are drawn for one theme: rebuild it
            tab = AboutDialog.TABS[self.about.tabs.currentIndex()]
            geo = self.about.geometry()
            self.about.close()
            self.about = None
            self.show_help(tab).setGeometry(geo)
        if self.setup is not None:               # the same for the Setup window
            tab = SetupDialog.TABS[self.setup.tabs.currentIndex()]
            geo = self.setup.geometry()
            self.setup.close()
            self.setup = None
            self.show_setup(tab).setGeometry(geo)
        if self.welcome is not None:             # and the welcome window, on the same tips
            page, geo = self.welcome.tip_page, self.welcome.geometry()
            self.welcome.close()
            self._open_welcome(page)
            self.welcome.setGeometry(geo)
        self.home.retheme(theme)
        self.project_page.retheme(theme)
        self.activity.retheme(theme)
        for p in self.pages.values():
            p.retheme(theme)
        self.workflows.retheme(theme)
        if self.library_page is not None:
            self.library_page.retheme(theme)

    def _reart(self, art: str) -> None:
        self.btn_art.blockSignals(True)          # set from Setup too: the button follows
        self.btn_art.setChecked(art == "blueprint")
        self.btn_art.blockSignals(False)
        apply_icon(self.btn_art, self.ctx.theme, "blueprint" if art == "blueprint" else "paper")
        if self.welcome is not None:
            self.welcome.plate.update()
        for p in self.pages.values():
            p.set_art(art)
        self.workflows.set_art(art)

    def closeEvent(self, e):
        if self.ctx.pref("confirm_quit") and self.ctx.bridge.busy() and (
                self.workflows.busy() or any(p.busy() for p in self.pages.values())):
            if QMessageBox.question(self, APP_NAME, "A run is still going. Stop it and quit?") != QMessageBox.Yes:
                e.ignore()
                return
        if not self.session.close_ok():
            e.ignore()
            return
        self.ctx.settings.set("geometry", bytes(self.saveGeometry()).hex())
        self._leave_library()
        h = getattr(self.ctx, "library_hub", None)
        if h is not None:
            h.shutdown()
        try:
            self.ctx.settings.save()
        except OSError:
            pass
        self.ctx.bridge.shutdown()
        super().closeEvent(e)
