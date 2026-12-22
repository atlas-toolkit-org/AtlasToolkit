"""
The Setup window (the gear button, Ctrl+, or "Setup" in the palette): the app's general options, its optional
components and its folders. A resizable, modeless window with tabs, built like the About window:

    General     theme and artwork at start, side bar or top bar, interface scale, the order of the tool groups (for
                the Tools tab and for the Workflows tab), what opens at start, quitting during a run, preview delay
    Outputs     when an output file exists (overwrite / ask / keep both), where a tool's outputs go until it has its
                own choice, heavy jobs at once, what happens when a run ends
    Components  the optional components (core/runtimes): status, which tools use them, why, how to install
    Presets     preset packs and every preset, yours and the packs' (ui/setup_presets.py)
    Storage     where the app keeps its files (Open buttons, cache size); clear the cache or the history, export,
                import or reset the options

Options take effect as they change and are saved at once (core/prefs, in app.json). Like the About window it
shows nothing particular to this computer, except a default output folder the person chose.
"""
from __future__ import annotations

import html
import shutil
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QGuiApplication
from shiboken6 import isValid
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton,
                               QTabWidget, QVBoxLayout, QWidget)

from ..core import portable as portable_copy
from ..core import prefs, runtimes, updates
from ..core.tool import CATEGORIES
from ..core.paths import PORTABLE_DIR, cache_dir, config_dir, program_inside, reveal
from ..core.settings import ToolSettings
from ..version import APP_NAME, __version__
from .about import (_card, _logo, _page, _scroll, _text, _tile, display_path, folder_size, generic_locations,
                    human_size, portable, runtime_users, setup_commands)
from .theme import icon, mono, sans
from .widgets.common import Segmented, badge, hairline, hint, label, set_badge
from .widgets.flow import FlowLayout
from .widgets.order_list import OrderList
from .widgets.spin import IntSpin


_INSTALLERS: dict = {}                    # runtime key -> its open installer window (they outlive the Setup window)


def when(stamp, now: float | None = None) -> str:
    """An epoch time in words for a status line: "today at 14:05", "yesterday at 09:30" or "on 3 Nov 2026"."""
    import datetime as dt
    try:
        t = dt.datetime.fromtimestamp(float(stamp))
    except (TypeError, ValueError, OverflowError, OSError):
        return "at an unknown time"
    today = dt.datetime.fromtimestamp(now).date() if now is not None else dt.date.today()
    days = (today - t.date()).days
    if days == 0:
        return f"today at {t:%H:%M}"
    if days == 1:
        return f"yesterday at {t:%H:%M}"
    return f"on {t.day} {t:%b %Y}"


def venv_exists(folder) -> bool:
    return Path(folder).is_dir() and any(Path(folder).glob("pyvenv.cfg"))


class SetupDialog(QDialog):
    cache_measured = Signal(str)          # from the thread that adds up the cache folder
    runtime_checked = Signal(str, bool, object)   # from the thread that checks a component: key, works, lines
    TABS = ("general", "outputs", "components", "presets", "storage")

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.theme = ctx.theme
        self.runtime_checked.connect(self._runtime_checked)
        self._wired: set = set()              # installer windows whose signals reach this window
        self.setObjectName("setupDialog")
        self.setWindowTitle(f"Setup · {APP_NAME}")
        self.setWindowIcon(icon("gear", self.theme["highlight"], 32))
        self.setWindowFlags(Qt.Window | Qt.WindowTitleHint | Qt.WindowSystemMenuHint | Qt.WindowMinMaxButtonsHint
                            | Qt.WindowCloseButtonHint)
        self.setSizeGripEnabled(True)
        self.setMinimumSize(640, 460)
        self.resize(900, 680)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._header())
        self.tabs = QTabWidget(objectName="aboutTabs")
        self.tabs.setDocumentMode(True)
        ic = lambda name: icon(name, self.theme["text-3"], 16)   # noqa: E731
        self.tabs.addTab(self._general_tab(), ic("sliders"), "General")
        self.tabs.addTab(self._outputs_tab(), ic("save"), "Outputs")
        self.tabs.addTab(self._components_tab(), ic("layers"), "Components")
        self.tabs.addTab(self._presets_tab(), ic("tag"), "Presets")
        self.tabs.addTab(self._storage_tab(), ic("folder"), "Storage")
        self.tabs.setIconSize(QSize(16, 16))
        self.tabs.tabBar().setDrawBase(False)
        lay.addWidget(self.tabs, 1)
        lay.addWidget(self._footer())

    def show_tab(self, key: str) -> None:
        if key in self.TABS:
            self.tabs.setCurrentIndex(self.TABS.index(key))

    # ------------------------------------------------------------------ frame
    def _header(self) -> QWidget:
        bar = QFrame(objectName="aboutHead")
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(28, 20, 24, 18)
        hl.setSpacing(16)
        hl.addWidget(_logo(48))
        col = QVBoxLayout()
        col.setSpacing(3)
        name = QLabel("SETUP")
        f = sans(17, 600)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 17 * 0.16)
        name.setFont(f)
        col.addWidget(name)
        col.addWidget(_text("How the toolkit looks, starts, writes its files and runs; its optional components and "
                            "folders.", "summary"))
        hl.addLayout(col, 1)
        return bar

    def _footer(self) -> QWidget:
        bar = QFrame(objectName="aboutFoot")
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(28, 10, 24, 12)
        foot = _text("Changes apply and are saved as you make them.", "hint", wrap=False)
        foot.setFont(mono(11))
        hl.addWidget(foot, 1)
        close = QPushButton("Close")
        close.setProperty("variant", "primary")
        close.setDefault(True)
        close.clicked.connect(self.close)
        hl.addWidget(close)
        return bar

    # ------------------------------------------------------------------ small parts
    @staticmethod
    def _option(grid: QGridLayout, title: str, tip: str, widget: QWidget) -> None:
        """One option on a card: its name and a line under it on the left, the control on the right."""
        r = grid.rowCount()
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(_text(title, "muted", wrap=False))
        if tip:
            col.addWidget(hint(tip))
        grid.addLayout(col, r, 0)
        grid.addWidget(widget, r, 1, Qt.AlignRight | Qt.AlignVCenter)

    @staticmethod
    def _grid() -> QGridLayout:
        g = QGridLayout()
        g.setHorizontalSpacing(24)
        g.setVerticalSpacing(14)
        g.setColumnStretch(0, 1)
        return g

    def _combo(self, key: str, choices: dict) -> QComboBox:
        c = QComboBox()
        c.setMinimumWidth(240)
        for value, text in choices.items():
            c.addItem(text, value)
        c.setCurrentIndex(max(0, c.findData(self.ctx.pref(key))))
        c.currentIndexChanged.connect(lambda _i, k=key, c=c: self._set(k, c.currentData()))
        return c

    def _check(self, key: str, text: str) -> QCheckBox:
        b = QCheckBox(text)
        b.setChecked(bool(self.ctx.pref(key)))
        b.toggled.connect(lambda on, k=key: self._set(k, bool(on)))
        return b

    def show_nav(self) -> None:
        """The tool list was moved from the main window: the choice here follows."""
        self.nav_combo.blockSignals(True)
        self.nav_combo.setCurrentIndex(max(0, self.nav_combo.findData(self.ctx.pref("tool_nav"))))
        self.nav_combo.blockSignals(False)

    def show_welcome_pref(self) -> None:
        """The welcome window's own box was changed: the choice here follows."""
        self.welcome_check.blockSignals(True)
        self.welcome_check.setChecked(bool(self.ctx.pref("show_welcome")))
        self.welcome_check.blockSignals(False)

    def _set(self, key: str, value) -> None:
        self.ctx.set_pref(key, value)
        if key == "theme_start" and value != "last":              # see it now, not only at the next start
            name = self.ctx.start_theme()
            if name != self.ctx.theme.name:
                self.ctx.set_theme(name)                          # rebuilds this window for the theme
        elif key == "art_start" and value != "last" and value != self.ctx.art:
            self.ctx.set_art(value)

    # ------------------------------------------------------------------ General
    def _general_tab(self) -> QWidget:
        w, lay = _page()
        card, cl = _card("Appearance")
        g = self._grid()
        self.theme_combo = self._combo("theme_start", prefs.THEMES)
        self._option(g, "Theme at start", "The sun / moon button in the top bar still switches it any time.",
                     self.theme_combo)
        self._option(g, "Artwork at start", "Previews on paper or blueprint (the paper button in the top bar).",
                     self._combo("art_start", prefs.ARTS))
        self.nav_combo = self._combo("tool_nav", prefs.TOOL_NAVS)
        self._option(g, "Tool list", "A side bar, or a bar along the top whose groups drop down: more width for the "
                                     "drawing.", self.nav_combo)
        scale = QComboBox()
        scale.setMinimumWidth(240)
        for s in prefs.UI_SCALES:
            scale.addItem(f"{s * 100:.0f} %", s)
        scale.setCurrentIndex(max(0, scale.findData(self.ctx.pref("ui_scale"))))
        scale.currentIndexChanged.connect(lambda _i: self._set("ui_scale", scale.currentData()))
        self._option(g, "Interface scale", "Text and controls larger or smaller. Applies the next time the app "
                                           "starts.", scale)
        self._option(g, "Units", "Paper sizes, custom sizes and margins in millimetres (or centimetres) or in inches. "
                                 "Pen widths and spacings stay in mm, as pens are sold. Settings are kept in mm, so "
                                 "presets and projects read the same in either.",
                     self._combo("units", prefs.CHOICES["units"]))
        cl.addLayout(g)
        lay.addWidget(card)
        lay.addWidget(self._groups_card())

        card, cl = _card("Start and quit")
        g = self._grid()
        self._option(g, "Open at start", "Home, the tool, workflow or page the app was closed on, or the last "
                                         "project.",
                     self._combo("start_page", prefs.START_PAGES))
        self.welcome_check = self._check("show_welcome", "Show it when the app opens")
        self._option(g, "Welcome window", "Notes before you start, what's new and tips. The search box opens it at any "
                                          "time.", self.welcome_check)
        self._option(g, "Quitting during a run", "", self._check("confirm_quit", "Ask before stopping it"))
        cl.addLayout(g)
        lay.addWidget(card)

        card, cl = _card("Updates")
        g = self._grid()
        self._option(g, "New versions", "Once a day the app asks atlas-toolkit.org for the latest version number, "
                                        "and says when a newer one is out. Nothing about you or your files is "
                                        "sent.",
                     self._combo("update_check", prefs.UPDATE_CHECKS))
        cl.addLayout(g)
        cl.addWidget(hairline())
        cl.addLayout(self._version_row())
        lay.addWidget(card)

        card, cl = _card("Preview")
        g = self._grid()
        delay = IntSpin()
        delay.setRange(*prefs.RANGES["preview_delay_ms"])
        delay.setSingleStep(50)
        delay.setSuffix(" ms")
        delay.setValue(self.ctx.pref("preview_delay_ms"))
        delay.valueChanged.connect(lambda v: self._set("preview_delay_ms", int(v)))
        self.delay_spin = delay
        self._option(g, "Preview delay", "The pause after a setting changes before the preview updates: longer "
                                         "for heavy tools on a slow computer.", delay)
        cl.addLayout(g)
        lay.addWidget(card)
        lay.addStretch(1)
        return _scroll(w)

    # ------------------------------------------------------------------ General › Tool groups
    def _groups_card(self) -> QWidget:
        """The order of the tool groups: one list, for the Tools tab or for the Workflows tab (the switch above it).
        Changes apply at once (ctx.set_pref; the main window moves its lists, MainWindow._reorder_tools)."""
        card, cl = _card("Tool groups")
        cl.addWidget(hint("The order of the groups in the tool list, on Home, in the search and in Open with; and, "
                          "for workflows, in the step list. Drag a group, or select it and use the arrows "
                          "(Alt+Up, Alt+Down)."))
        top = QHBoxLayout()
        top.setSpacing(12)
        self.group_seg = Segmented([("tools", "Tools tab"), ("workflows", "Workflows tab")],
                                   tips={"tools": "The side bar or top bar, Home, the search, Send output to, "
                                                  "Open with",
                                         "workflows": "The Workflows tab's step list and its Tab quick-add"})
        self.group_seg.setFixedWidth(280)
        self.group_seg.set_value("tools")
        self.group_seg.picked.connect(lambda _v: self._show_groups())
        top.addWidget(self.group_seg)
        top.addStretch(1)
        self.group_default = QPushButton("Default order")
        self.group_default.setProperty("variant", "ghost")
        self.group_default.setToolTip("Put the groups back in the standard order")
        self.group_default.clicked.connect(self.default_group_order)
        top.addWidget(self.group_default)
        cl.addLayout(top)
        self.group_follow = QCheckBox("Same order as the Tools tab")
        self.group_follow.setToolTip("The step list follows the Tools tab's order; untick it to give workflows "
                                     "their own")
        self.group_follow.toggled.connect(self._follow_tools)
        cl.addWidget(self.group_follow)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.group_list = OrderList(self.theme)
        self.group_list.reordered.connect(self._groups_reordered)
        row.addWidget(self.group_list, 1)
        row.addWidget(self.group_list.controls())
        cl.addLayout(row)
        self._show_groups()
        return card

    def _group_view(self) -> str:
        return self.group_seg.value() or "tools"

    def _show_groups(self) -> None:
        """The list for the chosen tab, as the settings hold it."""
        view = self._group_view()
        follow = bool(self.ctx.pref("workflow_group_follow"))
        reg = self.ctx.registry
        counts: dict[str, int] = {}
        for t in reg.tools.values():
            cat = t.category if t.category in CATEGORIES else "other"
            counts[cat] = counts.get(cat, 0) + 1
        self.group_list.set_items([(c, CATEGORIES[c][0], f"{counts.get(c, 0)} tool{'s' if counts.get(c, 0) != 1 else ''}")
                                   for c in self.ctx.group_order(view)])
        locked = view == "workflows" and follow
        self.group_follow.setVisible(view == "workflows")
        self.group_follow.blockSignals(True)
        self.group_follow.setChecked(follow)
        self.group_follow.blockSignals(False)
        self.group_list.setEnabled(not locked)
        self.group_default.setEnabled(not locked)

    def _group_key(self) -> str:
        return "workflow_group_order" if self._group_view() == "workflows" else "tool_group_order"

    def _groups_reordered(self, ids: list) -> None:
        self.ctx.set_pref(self._group_key(), list(ids))

    def _follow_tools(self, on: bool) -> None:
        if not on:                                   # workflows get their own order, starting from the Tools tab's
            self.ctx.set_pref("workflow_group_order", self.ctx.group_order("tools"))
        self.ctx.set_pref("workflow_group_follow", bool(on))
        self._show_groups()

    def default_group_order(self) -> None:
        """The shown list back to the standard order."""
        self.ctx.set_pref(self._group_key(), [])
        self._show_groups()

    def _version_row(self) -> QHBoxLayout:
        """This version, what the last check found, and Check now (whatever the schedule above says)."""
        row = QHBoxLayout()
        row.setSpacing(24)
        col = QVBoxLayout()
        col.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(_text(f"Version {__version__}", "muted", wrap=False))
        self.version_badge = badge("")
        top.addWidget(self.version_badge)
        top.addStretch(1)
        col.addLayout(top)
        self.update_note = hint("")
        self.update_note.setTextFormat(Qt.RichText)
        col.addWidget(self.update_note)
        row.addLayout(col, 1)
        self.btn_check = QPushButton("Check now")
        self.btn_check.setIcon(icon("refresh", self.theme["text-2"], 14))
        self.btn_check.setMinimumWidth(150)
        self.btn_check.setToolTip("Ask atlas-toolkit.org for the latest version number now (nothing about you is sent)")
        self.btn_check.clicked.connect(lambda: self.check_updates())
        self.btn_check.setEnabled(callable(getattr(self.ctx, "check_updates", None)))
        row.addWidget(self.btn_check, 0, Qt.AlignRight | Qt.AlignVCenter)
        self._show_update_state()
        return row

    def _show_update_state(self, note: str = "") -> None:
        """The badge and the line under the version, from what the last check left in app.json."""
        s = self.ctx.settings
        offered = updates.offer(s) if s.get("update_last") else None
        latest = s.get("update_latest")
        if offered:
            set_badge(self.version_badge, f"{offered} is out", "live")
        elif latest and not updates.newer(latest):
            set_badge(self.version_badge, "latest", "success")
        self.version_badge.setVisible(bool(offered or (latest and not updates.newer(latest))))
        if not note:
            note = f"Last checked {when(s.get('update_last'))}." if s.get("update_last") else "Not checked yet."
            if offered:
                note += f" <b>{APP_NAME} {offered}</b> is out: Download it from the strip at the top of the window."
        self.update_note.setText(note)

    def check_updates(self) -> None:
        """Ask now (the main window's update strip does the work and shows a newer version)."""
        check = getattr(self.ctx, "check_updates", None)
        if not callable(check):
            return
        self.btn_check.setEnabled(False)
        self.btn_check.setText("Checking…")

        def done(latest, offered):
            if not isValid(self):
                return
            self.btn_check.setEnabled(True)
            self.btn_check.setText("Check now")
            if latest is None:
                self._show_update_state("Could not reach atlas-toolkit.org or GitHub. Check the connection and try "
                                        "again.")
            elif offered:
                set_badge(self.version_badge, f"{offered} is out", "live")
                self.version_badge.show()
                self.update_note.setText(f"<b>{APP_NAME} {offered}</b> is out: Download it from the strip at the top "
                                         "of the window.")
            else:
                self._show_update_state(f"{__version__} is the latest version. Checked just now.")
        check(done)

    # ------------------------------------------------------------------ Outputs
    def _outputs_tab(self) -> QWidget:
        w, lay = _page()
        card, cl = _card("When an output file exists")
        cl.addWidget(hint("For every tool and workflow. Inputs are never overwritten."))
        example = f"sample_contours_{prefs.stamp()}.svg"
        tips = {"overwrite": "The new file replaces the old one. Quickest when you tune a design.",
                "ask": "Lists the files that exist before a run; you choose to overwrite them or not.",
                "suffix": f"The old file stays; the new one gets the run's date and time, e.g. <b>{example}</b>. "
                          "For random variations, new seeds and designs you want to compare."}
        self.existing = QButtonGroup(self)
        current = self.ctx.pref("on_existing")
        for value, text in prefs.ON_EXISTING.items():
            b = QRadioButton(text)
            b.setChecked(value == current)
            b.toggled.connect(lambda on, v=value: on and self._set("on_existing", v))
            self.existing.addButton(b)
            b._value = value
            cl.addWidget(b)
            t = hint(tips[value])
            t.setContentsMargins(24, 0, 0, 6)
            cl.addWidget(t)
        lay.addWidget(card)

        card, cl = _card("Where outputs go")
        cl.addWidget(hint("For a tool you have not run yet. Once you run it, each tool remembers its own choice "
                          "(on its page, under Output)."))
        self.out_next = QRadioButton("Next to each input")
        self.out_folder = QRadioButton("In one folder")
        grp = QButtonGroup(self)
        grp.addButton(self.out_next)
        grp.addButton(self.out_folder)
        folder_mode = self.ctx.pref("default_out_mode") == "folder"
        (self.out_folder if folder_mode else self.out_next).setChecked(True)
        cl.addWidget(self.out_next)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.out_folder)
        self.out_dir = QLineEdit(self.ctx.pref("default_out_dir"), readOnly=True, objectName="pathField")
        self.out_dir.setPlaceholderText("no folder chosen")
        row.addWidget(self.out_dir, 1)
        choose = QPushButton("Choose…")
        choose.setIcon(icon("folder", self.theme["text-2"], 14))
        choose.clicked.connect(lambda: self.choose_out_dir())
        row.addWidget(choose)
        cl.addLayout(row)
        self.out_next.toggled.connect(lambda on: on and self._set("default_out_mode", "next"))
        self.out_folder.toggled.connect(self._folder_mode)
        lay.addWidget(card)

        card, cl = _card("Running")
        g = self._grid()
        workers = IntSpin()
        workers.setRange(1, prefs.max_workers())
        workers.setValue(min(self.ctx.pref("workers"), prefs.max_workers()))
        workers.valueChanged.connect(lambda v: self._set("workers", int(v)))
        self.workers_spin = workers
        self._option(g, "Heavy jobs at once",
                     "Mesh and hatching runs, each in its own worker process. More finishes a batch sooner, "
                     "but each one takes its own memory. They share the processor's cores and run below the "
                     "window, so the rest of the computer stays responsive. "
                     f"1 is the safest; up to {prefs.max_workers()} here.",
                     workers)
        cl.addLayout(g)
        lay.addWidget(card)

        card, cl = _card("When a run ends")
        cl.addWidget(self._check("reveal_after_run", "Show the first output in its folder"))
        cl.addWidget(self._check("finish_alert", "Flash the app in the taskbar when it is in the background"))
        cl.addWidget(self._check("finish_sound", "Play a sound"))
        lay.addWidget(card)
        lay.addStretch(1)
        return _scroll(w)

    def _folder_mode(self, on: bool) -> None:
        if not on:
            return
        if not self.ctx.pref("default_out_dir") and not self.choose_out_dir():
            self.out_next.setChecked(True)                       # no folder, no folder mode
            return
        self._set("default_out_mode", "folder")

    def choose_out_dir(self, path: str | None = None) -> bool:
        """Pick the default output folder (a dialog, or `path`); True when one was chosen."""
        if path is None:
            path = QFileDialog.getExistingDirectory(self, "Default output folder", self.ctx.pref("default_out_dir"))
        if not path:
            return False
        self.ctx.set_pref("default_out_dir", str(path))
        self.out_dir.setText(str(path))
        if not self.out_folder.isChecked():
            self.out_folder.setChecked(True)
        else:
            self._set("default_out_mode", "folder")
        return True

    # ------------------------------------------------------------------ Components
    def _components_tab(self) -> QWidget:
        w, lay = _page()
        lay.addWidget(_text(
            "The toolkit is self-contained: every tool runs without installing anything else. A few tools can do "
            "more with an optional component installed on this computer. Install one only when you use those "
            "tools; the app finds it by itself, and you can always point to it with <b>Locate</b>.", "summary"))
        self.rt_status: dict = {}
        self.rt_installer: dict = {}
        self.rt_progress: dict = {}           # key -> "Installing … 45%" while an installer window works
        self.rt_details: dict = {}            # key -> (Details button, the folding body)
        self.rt_open: set[str] = set(self.ctx.settings.get("setup_open_components") or [])
        for key, rt in runtimes.RUNTIMES.items():
            lay.addWidget(self._runtime_card(key, rt))
        lay.addStretch(1)
        return _scroll(w)

    def _runtime_card(self, key: str, rt) -> QWidget:
        card, cl = _card()
        cl.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(_text(rt.label, "h2", wrap=False))
        state = badge("")
        top.addWidget(state)
        top.addStretch(1)
        toggle = QPushButton("Details")               # folds what follows the status: who uses it, why, how
        toggle.setProperty("variant", "ghost")
        toggle.setCursor(Qt.PointingHandCursor)
        top.addWidget(toggle)
        cl.addLayout(top)
        buttons = FlowLayout()                    # under the name, wrapping: long labels never widen the window
        if rt.installer:                          # it can install itself: Install / Update / Change build, Check, Remove
            install = QPushButton("Install…")
            install.setProperty("variant", "primary")
            install.setIcon(icon("down", self.theme["on-accent"], 14))
            install.clicked.connect(lambda _=False, k=key: self.open_installer(k))
            check = QPushButton("Check")
            check.setIcon(icon("activity", self.theme["text-2"], 14))
            check.setToolTip("Prove it works: versions, the device it runs on, and a model run")
            check.clicked.connect(lambda _=False, k=key: self.check_runtime(k))
            remove = QPushButton("Remove…")
            remove.setProperty("variant", "danger")
            remove.setIcon(icon("trash", self.theme["danger"], 14))
            remove.clicked.connect(lambda _=False, k=key: self.remove_runtime(k))
            for b in (install, check, remove):
                buttons.addWidget(b)
            self.rt_installer[key] = (install, check, remove)
        locate = QPushButton(f"Locate {rt.label}…")
        locate.setIcon(icon("folder", self.theme["text-2"], 14))
        locate.clicked.connect(lambda _=False, k=key: self.locate(k))
        buttons.addWidget(locate)
        if rt.url:
            get = QPushButton(rt.get or f"Get {rt.label}")
            get.setIcon(icon("external", self.theme["text-2"], 14))
            get.setToolTip(rt.url)
            get.clicked.connect(lambda _=False, u=rt.url: self._open_url(u))
            buttons.addWidget(get)
        cl.addLayout(buttons)
        where = _text("", "muted")
        cl.addWidget(where)
        self.rt_status[key] = (state, where)
        self._refresh_runtime(key)

        body = QWidget(objectName="transparent")      # the details, folded until asked for (remembered)
        outer = cl
        cl = QVBoxLayout(body)
        cl.setContentsMargins(0, 4, 0, 0)
        cl.setSpacing(12)
        outer.addWidget(body)
        self.rt_details[key] = (toggle, body)
        toggle.clicked.connect(lambda _=False, k=key: self.show_details(k, k not in self.rt_open))
        need, can = runtime_users(self.ctx.registry, key)
        if need or can:
            cl.addWidget(label("When you need it"))
            for t in need:
                cl.addWidget(self._use_row(t, f"<b>{t.name}</b> needs it: the tool waits for it before it runs."))
            for t, what in can:
                cl.addWidget(self._use_row(t, f"<b>{t.name}</b> (optional): {what}."))
        if rt.why:
            cl.addWidget(label("Why"))
            cl.addWidget(_text(rt.why, "muted"))
        if rt.steps:
            cl.addWidget(label("How to install"))
            for i, step in enumerate(rt.steps, 1):
                row = QHBoxLayout()
                row.setSpacing(10)
                n = QLabel(str(i), objectName="stepNo")
                n.setFont(mono(11, QFont.Medium))
                n.setAlignment(Qt.AlignCenter)
                n.setFixedSize(22, 22)
                row.addWidget(n, 0, Qt.AlignTop)
                row.addWidget(_text(step, "muted"), 1)
                cl.addLayout(row)
        if rt.commands:
            text = setup_commands(rt)
            box = QPlainTextEdit(text, readOnly=True, objectName="commands")
            box.setFont(mono(11.5))
            box.setLineWrapMode(QPlainTextEdit.NoWrap)
            box.setFixedHeight(box.fontMetrics().lineSpacing() * (text.count("\n") + 1) + 30)
            cl.addWidget(box)
            copy = QPushButton("Copy commands")
            copy.setIcon(icon("copy", self.theme["text-2"], 14))
            copy.clicked.connect(lambda _=False, t=text, b=copy: (QGuiApplication.clipboard().setText(t),
                                                                  b.setText("Copied")))
            cl.addWidget(copy, 0, Qt.AlignLeft)
        if rt.notes:
            cl.addWidget(label("Good to know"))
            for note in rt.notes:
                row = QHBoxLayout()
                row.setSpacing(10)
                dot = QLabel("·", objectName="noteDot")
                dot.setFixedWidth(10)
                row.addWidget(dot, 0, Qt.AlignTop)
                row.addWidget(_text(note, "muted"), 1)
                cl.addLayout(row)
        self.show_details(key, key in self.rt_open, remember=False)
        return card

    def show_details(self, key: str, open_: bool, remember: bool = True) -> None:
        """Unfold (or fold) a component card's details; the cards left open are remembered."""
        toggle, body = self.rt_details[key]
        body.setVisible(open_)
        toggle.setIcon(icon("down" if open_ else "right", self.theme["text-2"], 14))
        toggle.setToolTip("Hide the details" if open_ else "Which tools use it, why, and how to install it")
        (self.rt_open.add if open_ else self.rt_open.discard)(key)
        if remember:
            self.ctx.settings.set("setup_open_components", sorted(self.rt_open))

    def _use_row(self, tool, text: str) -> QWidget:
        row = QWidget(objectName="transparent")
        hl = QHBoxLayout(row)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(10)
        hl.addWidget(_tile(tool.icon, self.theme, 28), 0, Qt.AlignTop)
        hl.addWidget(_text(text, "muted"), 1)
        return row

    def _refresh_runtime(self, key: str) -> None:
        state, where = self.rt_status[key]
        found = runtimes.find(key)
        rt = runtimes.get(key)
        busy = self.rt_progress.get(key, "")
        blocked = runtimes.unavailable(key)                 # no build for this computer (the depth environment on Intel)
        why = "" if found or busy else blocked
        set_badge(state, "installing" if busy else "found" if found else "not available" if why else "not installed",
                  "live" if busy else "success" if found else "")
        text = (f"Found: {html.escape(display_path(found))}" if found else html.escape(why) if why else
                f"Not found. {'Press Install…, or' if rt.installer else 'Install it as below, or'} point to one with "
                f"Locate {rt.label}.")
        inst = rt.installer_module()
        if inst is not None:
            st = inst.status()
            install, check, remove = self.rt_installer[key]
            stamp = st["stamp"]
            if stamp:
                text += html.escape(f"\nInstalled by Atlas on {stamp.get('date', '?')[:10]}: {stamp.get('label')} · "
                                    f"PyTorch {stamp.get('torch')} · runs on {stamp.get('device')}.").replace("\n", "<br>")
            if st["update"]:
                text += "<br><b>An update is available</b>: Update… installs the newer version."
            install.setText("Installing…" if busy else "Update…" if st["update"] else
                            "Change build…" if st["ours"] else "Install…")
            install.setEnabled(not busy and not blocked)       # even beside one the user located: nothing to install
            install.setToolTip(blocked)
            check.setEnabled(found is not None and not busy)
            remove.setVisible(st["ours"] or venv_exists(st["folder"]))
            remove.setEnabled(not busy)
        if busy:
            text += f"<br>{html.escape(busy)}"
        where.setTextFormat(Qt.RichText)
        where.setText(text)
        where.setToolTip("" if not found else
                         "<app> is the folder of Atlas Toolkit; " +
                         ("%…% names a standard Windows folder." if sys.platform == "win32" else "~ is your home folder."))

    def open_installer(self, key: str) -> None:
        """The installer window, one per component. Its parent is the main window, so closing Setup does not stop it."""
        from .runtime_install import RuntimeInstallDialog
        dlg = _INSTALLERS.get(key)
        if dlg is not None and (not isValid(dlg) or not (dlg.isVisible() or dlg.running())):   # closed, not deleted yet
            _INSTALLERS.pop(key, None)
            dlg = None
        if dlg is None:
            dlg = RuntimeInstallDialog(self.ctx, key, self.parent() or self)
            dlg.setAttribute(Qt.WA_DeleteOnClose)
            _INSTALLERS[key] = dlg
            dlg.destroyed.connect(lambda *_a, k=key: _INSTALLERS.pop(k, None))
        if dlg not in self._wired:          # once per pair: bound methods, so Qt drops them when Setup closes
            self._wired.add(dlg)
            dlg.progress_text.connect(self._installer_text)
            dlg.changed.connect(self._installer_changed)
            dlg.destroyed.connect(lambda *_a, d=dlg: self._wired.discard(d))
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _installer_text(self, text: str) -> None:
        if isValid(self) and getattr(self.sender(), "key", None):
            self._installer_progress(self.sender().key, text)

    def _installer_changed(self) -> None:
        if isValid(self) and getattr(self.sender(), "key", None) in self.rt_status:
            self._refresh_runtime(self.sender().key)

    def _installer_progress(self, key: str, text: str) -> None:
        if self.rt_progress.get(key, "") == text:
            return
        self.rt_progress[key] = text
        if key in self.rt_status:
            self._refresh_runtime(key)

    def check_runtime(self, key: str) -> None:
        """Run the installer's check off the UI thread and show what it says."""
        inst = runtimes.get(key).installer_module()
        _, check, _ = self.rt_installer[key]
        check.setEnabled(False)
        check.setText("Checking…")

        def work():
            try:
                ok, _info, lines = inst.check(None, None)
            except Exception as e:
                ok, lines = False, [f"{type(e).__name__}: {e}"]
            if isValid(self):                 # Setup may have closed while the check ran
                self.runtime_checked.emit(key, ok, lines)

        threading.Thread(target=work, daemon=True).start()

    def _runtime_checked(self, key: str, ok: bool, lines) -> None:
        _, check, _ = self.rt_installer[key]
        check.setText("Check")
        check.setEnabled(True)
        box = QMessageBox(QMessageBox.Information if ok else QMessageBox.Warning, f"{runtimes.get(key).label}",
                          ("It works." if ok else "It does not work.") + "\n\n" + "\n".join(lines), parent=self)
        box.setInformativeText("To run a model once and see its speed, use Check with a model in the installer window "
                               "(Install… → after an install), or the command line: components check KEY --model …"
                               .replace("KEY", key))
        box.exec()

    def remove_runtime(self, key: str) -> None:
        rt = runtimes.get(key)
        inst = rt.installer_module()
        st = inst.status()
        if self.ctx.bridge.busy():
            QMessageBox.information(self, "Wait for the running jobs", "Some tools are still running and may be using "
                                    f"the {rt.label}. Let them finish (or cancel them), then remove it.")
            return
        box = QMessageBox(QMessageBox.Question, f"Remove the {rt.label}?",
                          f"This deletes {display_path(st['folder'])} and the installer's files beside it "
                          f"({display_path(Path(str(st['folder']) + '-base'))}). Tools then use their fallbacks until "
                          "you install it again.", QMessageBox.Yes | QMessageBox.Cancel, self)
        models = QCheckBox("Also delete the downloaded models")
        box.setCheckBox(models)
        if box.exec() != QMessageBox.Yes:
            return
        try:
            freed, gone = inst.remove(self.ctx.bridge.runner.recycle_process_lane, models.isChecked())
        except Exception as e:
            QMessageBox.warning(self, "Not removed", str(getattr(e, "message", e)))
            return
        self._refresh_runtime(key)
        self.ctx.refresh_runtimes()
        QMessageBox.information(self, "Removed", (f"Freed {human_size(int(freed * 2**20))}:\n" + "\n".join(gone))
                                if gone else "There was nothing to remove.")

    def locate(self, key: str, path: str | None = None) -> None:
        """Point at a runtime's program (a file dialog, or `path`); remembered in the app settings."""
        rt = runtimes.get(key)
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, f"Locate {rt.label}", "", rt.file_filter)
        if path:
            self.ctx.settings.set(rt.setting, program_inside(str(path)))
            self._save_settings()
            self._refresh_runtime(key)
            self.ctx.refresh_runtimes()

    def _save_settings(self) -> None:
        try:
            self.ctx.settings.save()
        except OSError as e:
            self.ctx.toast(f"Could not save the settings: {e.strerror or e}", "danger")

    def _open_url(self, url: str) -> None:
        from ..core.paths import open_url
        open_url(url)

    # ------------------------------------------------------------------ Storage
    def _storage_tab(self) -> QWidget:
        w, lay = _page()
        card, cl = _card("Where your files live")
        mode = (f"Portable mode: everything lives in the <b>{PORTABLE_DIR}</b> folder next to the app."
                if portable() else
                "Per user, in your profile. Put a folder named "
                f"<b>{PORTABLE_DIR}</b> next to the app to keep everything there instead (portable mode).")
        cl.addWidget(hint(mode))
        if portable():
            self.portable_advice = hint("".join(f"<br>· {line}" for line in portable_copy.advice()).removeprefix("<br>"))
            cl.addWidget(self.portable_advice)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        for r, (what, where, path) in enumerate(generic_locations(self.ctx)):
            grid.addWidget(_text(what, "muted", wrap=False), r, 0)
            p = QLineEdit(where, readOnly=True, objectName="pathField")
            p.setFont(mono(11.5))
            p.setCursorPosition(0)
            grid.addWidget(p, r, 1)
            if what == "Cache":                                    # its size, added up off the UI thread
                self.cache_size = _text("measuring…", "mono", wrap=False)
                self.cache_size.setToolTip("The cache: depth maps, 3D networks, stripe curves, workflow steps. "
                                           "Safe to delete; it fills again as tools need it.")
                grid.addWidget(self.cache_size, r, 2)
                self.cache_measured.connect(self.cache_size.setText)
                self._measure_cache(path)
            b = QPushButton("Open")
            b.setProperty("variant", "ghost")
            b.setIcon(icon("folder", self.theme["text-2"], 14))
            b.clicked.connect(lambda _=False, p=path: reveal(Path(p)))
            grid.addWidget(b, r, 3)
        grid.setColumnStretch(1, 1)
        cl.addLayout(grid)
        lay.addWidget(card)
        lay.addWidget(self._catalogue_card())
        lay.addWidget(self._library_card())

        card, cl = _card("Housekeeping")
        g = self._grid()
        for title, tip, text, ic, fn in (
                ("Cache", "Intermediate files of every tool and workflow. They are made again when needed.",
                 "Clear cache", "trash", self.clear_cache),
                ("History", "The Activity page's past runs and the recent files list. Your outputs stay.",
                 "Clear history", "trash", self.clear_history),
                ("Project back-ups", "The earlier versions each project save keeps (the last ten of each). Your "
                                     "project files stay.", "Clear back-ups", "trash", self.clear_backups),
                ("Settings", "Options, every tool's last settings and your own presets, as one file: to keep or "
                             "to move to another computer (preset packs are not included).", "Export…", "save",
                 self.export_settings),
                ("", "Take the settings of an exported file (tools already open take them at the next start).",
                 "Import…", "folder", self.import_settings),
                ("Options", "Every option on this window back to how the app comes. Tool settings, presets and "
                            "located components stay.", "Reset options", "reset", self.reset_options)):
            b = QPushButton(text)
            b.setIcon(icon(ic, self.theme["text-2"], 14))
            b.setMinimumWidth(150)
            b.clicked.connect(lambda _=False, fn=fn: fn())
            self._option(g, title, tip, b)
        cl.addLayout(g)
        lay.addWidget(card)
        lay.addStretch(1)
        return _scroll(w)

    def _catalogue_card(self) -> QWidget:
        """The model catalogue's folder (where its models go, and the outputs written beside them)."""
        from ..core import catalogue
        card, cl = _card("Model catalogue")
        cl.addWidget(hint("Models you take from the catalogue go here, in a folder per category, each with a text "
                          "file of its credits. Tools write their outputs beside them unless you choose an output "
                          "folder."))
        row = QHBoxLayout()
        self.cat_path = QLineEdit(readOnly=True, objectName="pathField")
        self.cat_path.setFont(mono(11.5))
        row.addWidget(self.cat_path, 1)
        self.cat_size = _text("", "mono", wrap=False)
        row.addWidget(self.cat_size)
        for text, ic, fn in (("Change…", "folder", self._choose_catalogue_dir), ("Default", "reset",
                             lambda: self._set_catalogue_dir("")), ("Open", "folder", self._open_catalogue_dir)):
            b = QPushButton(text)
            b.setProperty("variant", "ghost")
            b.setIcon(icon(ic, self.theme["text-2"], 14))
            b.clicked.connect(lambda _=False, fn=fn: fn())
            row.addWidget(b)
        cl.addLayout(row)
        g = self._grid()
        b = QPushButton("Remove downloaded models")
        b.setIcon(icon("trash", self.theme["text-2"], 14))
        b.setMinimumWidth(150)
        b.clicked.connect(lambda: self.clear_catalogue())
        self._option(g, "Downloads", "Every catalogue model in the folder goes; outputs beside them stay. A model "
                                     "comes back the next time you use it.", b)
        cl.addLayout(g)
        self._catalogue = lambda: catalogue.Catalogue.load(settings=self.ctx.settings)
        self._refresh_catalogue_card()
        return card

    def _library_card(self) -> QWidget:
        """My assets in the Library: how many, and the pictures cached for them."""
        from .library import hub
        card, cl = _card("Library · My assets")
        cl.addWidget(hint("Your own files in the Library stay where they are: the Library keeps a link to each, with "
                          "its name, tags and notes, and a picture made once and kept in the cache."))
        g = self._grid()
        self.lib_size = _text("", "mono", wrap=False)
        b = QPushButton("Clear pictures")
        b.setIcon(icon("trash", self.theme["text-2"], 14))
        b.setMinimumWidth(150)
        b.clicked.connect(lambda: self.clear_library_pictures())
        self._option(g, "Pictures", "They are made again when the Library shows them. Your assets, names, tags "
                                    "and notes stay.", b)
        cl.addWidget(self.lib_size)
        cl.addLayout(g)
        self._hub = lambda: hub(self.ctx)
        self._refresh_library_card()
        return card

    def _refresh_library_card(self) -> None:
        lib = self._hub().lib
        n = len(lib.assets)
        self.lib_size.setText(f"{n} asset{'s' if n != 1 else ''} · pictures {human_size(lib.thumbs_size())}")

    def clear_library_pictures(self) -> int:
        h = self._hub()
        n = h.lib.clear_thumbs()
        h.check()
        self._refresh_library_card()
        self.ctx.toast(f"Cleared {n} picture{'s' if n != 1 else ''}; they are made again when needed.", "success")
        return n

    def _refresh_catalogue_card(self) -> None:
        try:
            cat = self._catalogue()
        except (OSError, ValueError):
            self.cat_path.setText("the catalogue's index is missing: reinstall Atlas Toolkit")
            return
        self.cat_path.setText(display_path(cat.folder))      # as the other folders: nothing of this computer shown
        self.cat_path.setCursorPosition(0)
        n = len(cat.local_models())
        self.cat_size.setText(f"{n} model{'s' if n != 1 else ''} · {human_size(cat.disk_usage())}" if n else "empty")

    def _choose_catalogue_dir(self) -> None:
        start = str(self._catalogue().folder)
        folder = QFileDialog.getExistingDirectory(self, "Put catalogue models in", start)
        if folder:
            self._set_catalogue_dir(folder)

    def _set_catalogue_dir(self, folder: str) -> None:
        self.ctx.set_pref("catalogue_dir", folder)
        self._refresh_catalogue_card()

    def _open_catalogue_dir(self) -> None:
        folder = self._catalogue().folder
        folder.mkdir(parents=True, exist_ok=True)
        reveal(folder)

    def clear_catalogue(self, ask: bool = True) -> bool:
        cat = self._catalogue()
        if not cat.local_models():
            self.ctx.toast("No catalogue models on this computer.", "")
            return False
        if not self._confirm("Remove every catalogue model from its folder? Outputs written beside them stay, and a "
                             "model downloads again the next time you use it.", ask):
            return False
        n = cat.remove_all()
        self._refresh_catalogue_card()
        self.ctx.toast(f"Removed {n} catalogue model{'s' if n != 1 else ''}.", "success")
        return True

    def _presets_tab(self) -> QWidget:
        from .setup_presets import PresetsPanel
        w, lay = _page()
        self.presets_panel = PresetsPanel(self.ctx)
        lay.addWidget(self.presets_panel, 1)
        return _scroll(w)

    def _measure_cache(self, folder: Path) -> None:
        def work():
            size, files = folder_size(folder)
            try:
                self.cache_measured.emit(f"{human_size(size)} · {files:,} file{'s' if files != 1 else ''}"
                                         .replace(",", " ") if files else "empty")
            except RuntimeError:                                  # the window closed meanwhile
                pass
        threading.Thread(target=work, daemon=True).start()

    def _confirm(self, text: str, ask: bool) -> bool:
        return not ask or QMessageBox.question(self, "Setup", text) == QMessageBox.Yes

    def clear_cache(self, ask: bool = True) -> bool:
        if self.ctx.bridge.busy():
            self.ctx.toast("Wait for the runs to finish (or cancel them) before clearing the cache.", "warning")
            return False
        if not self._confirm("Delete every file in the cache? Tools make them again when they need them.", ask):
            return False
        root = cache_dir()
        for p in list(root.iterdir()):
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink(missing_ok=True)
        self.cache_size.setText("measuring…")
        self._measure_cache(root)
        self.ctx.toast("Cache cleared.", "success")
        return True

    def clear_history(self, ask: bool = True) -> bool:
        if not self._confirm("Clear the run history (Activity) and the recent files? Output files stay.", ask):
            return False
        try:
            self.ctx.history.path.unlink(missing_ok=True)
        except OSError as e:
            self.ctx.toast(f"Could not clear the history: {e}", "danger")
            return False
        self.ctx.settings.set("recent", [])
        self._save_settings()
        self.ctx.history_changed.emit()
        self.ctx.toast("History cleared.", "success")
        return True

    def clear_backups(self, ask: bool = True) -> bool:
        from ..core.project import backups_root
        if not self._confirm("Delete every project's earlier versions (back-ups)? Your project files stay.", ask):
            return False
        shutil.rmtree(backups_root(), ignore_errors=True)
        self.ctx.toast("Project back-ups cleared.", "success")
        return True

    def export_settings(self, path: str | None = None) -> bool:
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, "Export settings", "atlas-toolkit-settings.json",
                                                  "Settings (*.json)")
        if not path:
            return False
        try:
            self.ctx.settings.save()
            n = prefs.export_settings(self.ctx.settings, Path(path), config_dir() / "tools")
        except OSError as e:
            self.ctx.toast(f"Could not export: {e}", "danger")
            return False
        self.ctx.toast(f"Settings exported (options and {n} tool{'s' if n != 1 else ''}).", "success", "Show",
                       lambda: reveal(Path(path)))
        return True

    def import_settings(self, path: str | None = None) -> bool:
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "Import settings", "", "Settings (*.json)")
        if not path:
            return False
        try:
            n = prefs.import_settings(self.ctx.settings, Path(path), config_dir() / "tools")
        except (OSError, ValueError) as e:
            self.ctx.toast(f"Could not import: {e}", "danger")
            return False
        for store in self.ctx._tool_settings.values():          # tools not open yet read their file again
            store.data = ToolSettings(store.tool).data
        self.ctx.toast(f"Settings imported (options and {n} tool{'s' if n != 1 else ''}).", "success")
        self._reopen()
        return True

    def reset_options(self, ask: bool = True) -> bool:
        if not self._confirm("Set every option of the Setup window back to its default?", ask):
            return False
        prefs.reset(self.ctx.settings)
        self._save_settings()
        self.ctx.toast("Options reset.", "success")
        self._reopen()
        return True

    def _reopen(self) -> None:
        """After an import or a reset: tell the app every option changed and show the window afresh."""
        for key in prefs.DEFAULTS:
            self.ctx.prefs_changed.emit(key)
        tab = self.TABS[self.tabs.currentIndex()]
        geo = self.geometry()
        self.close()
        QTimer.singleShot(0, lambda: self.ctx.show_setup(tab).setGeometry(geo))
