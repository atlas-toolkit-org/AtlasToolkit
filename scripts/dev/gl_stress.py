#!/usr/bin/env python3
"""
gl_stress.py - A long, heavy Atlas session without anyone at the keyboard: the real app and its real 3D views, driven
the way a person works for half an hour. It opens mesh tools on catalogue models one after another (each keeps its
page and its 3D view, as in the app), turns the 3D view all the time as if dragged, changes a setting and previews
again every few seconds, switches the display style, and times every 3D frame.

Made to reproduce the slowdown where, after a long session, the whole Windows desktop drags until the graphics driver
is reset (Win+Ctrl+Shift+B); run scripts/dev/desktop_probe.py beside it to see when the desktop slows.

    .venv\\Scripts\\python scripts\\dev\\gl_stress.py [--minutes 30] [--screen primary|panel|N] [--workers 4]
        [--tools mesh-twist,mesh-bend,...] [--models david-head,doryphoros,...] [--label NAME]
        [--no-orbit] [--no-tweaks] [--no-styles]

Writes build/qa/gl_stress/<label>/: stress.csv (one line every 30 s: paints, frame times, drafts, memory),
gl.txt (the OpenGL context it got), and keeps its own profile there (never the user's). Prints the same lines.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import os
import random
import shutil
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

TOOLS = ["mesh-twist", "mesh-bend", "plane-cut", "mesh-mirror", "mesh-strata", "mesh-holes", "remesh-decimate",
         "mesh-crumble", "cube-grid-slicer", "mesh-shatter", "mesh-melt", "mesh-ribbon"]
MODELS = ["david-head", "doryphoros", "ammonite-douvilleiceras", "lincoln-mask-mills", "apollo-belvedere-light",
          "lincoln-right-hand"]
STYLES = ["shaded", "edges", "hidden", "wire", "seethrough", "xray", "points", "shaded"]


def parse() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--minutes", type=float, default=30.0)
    ap.add_argument("--screen", default="primary", help="primary, panel (the laptop's own screen) or a screen index")
    ap.add_argument("--workers", type=int, default=4, help="Setup › Outputs › jobs at once")
    ap.add_argument("--tools", default=",".join(TOOLS))
    ap.add_argument("--models", default=",".join(MODELS))
    ap.add_argument("--workflows", default="bend_contours,crop_contours,bend_sketch",
                    help="docs/workflows/<name>.atlasflow opened every fourth turn ('' for none)")
    ap.add_argument("--label", default=time.strftime("%Y%m%d-%H%M%S"))
    ap.add_argument("--orbit-ms", type=int, default=16, help="how often the view turns (a drag sends ~60 a second)")
    ap.add_argument("--page-every", type=float, default=45.0, help="seconds between opening the next tool")
    ap.add_argument("--tweak-every", type=float, default=5.0, help="seconds between a setting change and a preview")
    ap.add_argument("--style-every", type=float, default=15.0, help="seconds between display style changes")
    ap.add_argument("--move-every", type=float, default=0.0,
                    help="seconds between moving the window to another screen (0: never)")
    ap.add_argument("--viewer-every", type=float, default=0.0,
                    help="seconds between opening a Model viewer window on the next model and closing it again "
                         "(each opening makes a new GL window; 0: never)")
    ap.add_argument("--seed", type=int, default=1, help="the settings changes are random, from this seed")
    ap.add_argument("--no-orbit", action="store_true")
    ap.add_argument("--no-tweaks", action="store_true")
    ap.add_argument("--no-styles", action="store_true")
    return ap.parse_args()


def prepare(a, out: Path) -> list[str]:
    """A profile of its own, and the models unpacked where tools can read them."""
    home = out / "home"
    shutil.rmtree(home, ignore_errors=True)
    home.mkdir(parents=True)
    os.environ["ATLAS_TOOLKIT_HOME"] = str(home)
    os.environ["ATLAS_TOOLKIT_NO_UPDATE_CHECK"] = "1"
    from atlas_toolkit.core.settings import AppSettings
    s = AppSettings()
    for k, v in {"workers": a.workers, "show_welcome": False, "confirm_quit": False, "start_page": "home"}.items():
        s.set(k, v)
    s.save()
    models = []
    src = ROOT / "src" / "atlas_toolkit" / "catalogue" / "models"
    for name in a.models.split(","):
        if Path(name).suffix.lower() in (".ply", ".stl", ".obj") and Path(name).is_file():
            models.append(str(Path(name).resolve()))          # a model file of your own, used where it is
            continue
        gz = src / f"{name}.ply.gz"
        if not gz.exists():
            print(f"no catalogue model {name}", flush=True)
            continue
        dst = home / "models" / f"{name}.ply"
        dst.parent.mkdir(exist_ok=True)
        with gzip.open(gz, "rb") as f, open(dst, "wb") as g:
            shutil.copyfileobj(f, g)
        models.append(str(dst))
    return models


def _alive(widget) -> bool:
    """False once Qt has deleted the widget under its Python wrapper."""
    try:
        widget.isVisible()
        return True
    except RuntimeError:
        return False


def _close_like_a_person(window) -> None:
    """The title bar's close button: Windows' WM_CLOSE, which reaches Qt another way than close() does."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.PostMessageW(int(window.winId()), 0x0010, 0, 0)
    else:
        window.close()


def keep_display_on() -> None:
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000002 | 0x00000001)


class Driver:
    def __init__(self, a, models: list[str], out: Path):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        self.a, self.models, self.out = a, models, out
        self.app = QApplication.instance()
        self.win = None
        self.tools = [t for t in a.tools.split(",") if t]
        self.flows = [str(ROOT / "docs" / "workflows" / f"{f}.atlasflow") for f in a.workflows.split(",") if f]
        self.flows = [f for f in self.flows if Path(f).exists()]
        self.flow_step = 0
        self.n_page = 0
        self.az, self.el = -60.0, 18.0
        self.paint_times: list[float] = []      # ms spent in each paintGL
        self.paint_gaps: list[float] = []       # ms between paints of the view being turned
        self.last_paint = None
        self.drafts = {"done": 0, "error": 0, "cancelled": 0}
        self.started = time.monotonic()
        self.csv = open(out / "stress.csv", "w", newline="", encoding="utf-8")
        self.rows = None
        self.timers = []
        self.gl_written = False
        self.styles = 0
        self._patch_paint()
        self._count_gl_work()
        random.seed(a.seed)
        for ms, fn, off in ((a.orbit_ms, self.orbit, a.no_orbit), (int(a.tweak_every * 1000), self.tweak, a.no_tweaks),
                            (int(a.style_every * 1000), self.style, a.no_styles),
                            (int(a.page_every * 1000), self.next_page, False), (30000, self.report, False),
                            (int(a.move_every * 1000), self.move, not a.move_every),
                            (int(a.viewer_every * 1000), self.viewer_cycle, not a.viewer_every)):
            if off:
                continue
            t = QTimer()
            t.timeout.connect(fn)
            self.timers.append((t, ms))
        QTimer.singleShot(4000, self.begin)

    # ------------------------------------------------------------------ setup
    def _patch_paint(self) -> None:
        # every pyqtgraph view: the preview's, and the tools' own (a Plane tab, the paint window, a gizmo)
        from pyqtgraph.opengl import GLViewWidget
        view_cls = GLViewWidget
        original = view_cls.paintGL
        driver = self
        last: dict = {}

        def paintGL(view, *args, **kwargs):
            t0 = time.perf_counter()
            original(view, *args, **kwargs)
            t1 = time.perf_counter()
            driver.paint_times.append((t1 - t0) * 1000)
            before = last.get(id(view))
            if before is not None and t1 - before < 2.0:     # turning: the time between its frames
                driver.paint_gaps.append((t1 - before) * 1000)
            last[id(view)] = t1
            if not driver.gl_written:
                driver.gl_written = True
                driver._write_gl(view)
        view_cls.paintGL = paintGL

    def _count_gl_work(self) -> None:
        """Count what the views ask of the driver: shader programs compiled, and GL items made (each item uploads its
        own buffers: a model's item, a copy of the whole model)."""
        from OpenGL.GL import shaders as glsl
        import pyqtgraph.opengl as gl
        self.compiled = 0
        self.made = 0
        compile_program = glsl.compileProgram
        driver = self

        def counted(*args, **kwargs):
            driver.compiled += 1
            return compile_program(*args, **kwargs)
        glsl.compileProgram = counted
        for cls in (gl.GLMeshItem, gl.GLLinePlotItem, gl.GLScatterPlotItem):
            init = cls.__init__

            def made(item, *args, _init=init, **kwargs):
                driver.made += 1
                _init(item, *args, **kwargs)
            cls.__init__ = made

    def _write_gl(self, view) -> None:
        try:
            from OpenGL import GL
            info = {k: GL.glGetString(getattr(GL, k)).decode() for k in ("GL_VENDOR", "GL_RENDERER", "GL_VERSION")}
        except Exception as e:                       # noqa: BLE001 - only a report
            info = {"error": str(e)}
        text = "\n".join(f"{k}: {v}" for k, v in info.items())
        (self.out / "gl.txt").write_text(text + "\n", encoding="utf-8")
        print("OpenGL: " + "; ".join(info.values()), flush=True)

    def begin(self) -> None:
        from atlas_toolkit.ui import app as app_mod
        app_mod._Errors.unattended = True            # an error is logged, never a dialog nobody can close
        self.win = next(w for w in self.app.topLevelWidgets() if type(w).__name__ == "MainWindow")
        self.win.quiet_close = self.win.unattended = True
        self.place(self.a.screen)
        for t, ms in self.timers:
            t.start(ms)
        self.win.ctx.bridge.event.connect(self._job_event)
        self.next_page()
        print(f"stress: {self.a.minutes:g} min on screen {self.a.screen}, {len(self.models)} models, "
              f"{len(self.tools)} tools, workers {self.a.workers}", flush=True)

    def screens(self):
        return self.app.screens()

    def place(self, which: str) -> None:
        screens = self.screens()
        primary = self.app.primaryScreen()
        if which == "primary":
            screen = primary
        elif which == "panel":                         # the laptop's own screen: the largest native resolution
            screen = max(screens, key=lambda s: s.size().width() * s.devicePixelRatio())
        else:
            screen = screens[int(which) % len(screens)]
        self.win.showNormal()
        self.win.setGeometry(screen.availableGeometry().adjusted(40, 40, -40, -40))
        self.win.showMaximized()
        self.on_screen = screen.name()

    # ------------------------------------------------------------------ what a person does
    def _page(self):
        return self.win.stack.currentWidget() if self.win is not None else None

    def _turned(self):
        page = self._page()
        stage = getattr(page, "stage", None)
        mv = getattr(stage, "mesh_view", None)
        return getattr(mv, "view", None)

    def _visible_views(self) -> list:
        """The 3D views on screen in the current page: the preview's and a tool's own (a Plane tab, say)."""
        from pyqtgraph.opengl import GLViewWidget
        page = self._page()
        if page is None:
            return []
        return [v for v in page.findChildren(GLViewWidget) if v.isVisible() and v.width() > 1]

    def viewer_cycle(self) -> None:
        """Open a Model viewer (a window of its own) on the next model; the next call closes it."""
        from PySide6.QtCore import QTimer
        from atlas_toolkit.ui.library.viewer import Source, open_viewer, open_viewers
        open_now = [w for w in open_viewers() if _alive(w)]
        for w in open_now:
            _close_like_a_person(w)
        self.viewers_opened = getattr(self, "viewers_opened", 0) + 1
        model = self.models[self.viewers_opened % len(self.models)]
        try:
            w = open_viewer(self.win.ctx, Source(path=model, title=Path(model).stem), self.win)
            QTimer.singleShot(int(self.a.viewer_every * 600), lambda: _alive(w) and _close_like_a_person(w))
        except Exception as e:                              # noqa: BLE001
            print(f"viewer: {type(e).__name__}: {e}", flush=True)

    def orbit(self) -> None:
        views = self._visible_views()
        try:
            from pyqtgraph.opengl import GLViewWidget
            from atlas_toolkit.ui.library.viewer import open_viewers
            for w in open_viewers():
                if _alive(w) and w.isVisible():
                    views += [v for v in w.findChildren(GLViewWidget) if v.isVisible()]
        except Exception:                                   # noqa: BLE001
            pass
        if not views:
            return
        self.az += 2.5
        self.el = 18 + 25 * __import__("math").sin(self.az / 90)
        for view in views:
            view.setCameraPosition(azimuth=self.az, elevation=self.el)

    def next_page(self) -> None:
        if not self.models or not self.tools:
            return
        tool = self.tools[self.n_page % len(self.tools)]
        model = self.models[self.n_page % len(self.models)]
        self.n_page += 1
        if self.flows and self.n_page % 4 == 0:              # every fourth turn: a workflow, as a person mixes them
            flow = self.flows[(self.n_page // 4) % len(self.flows)]
            try:
                self.win.open_workflow(flow, [model])
                self.flow_step = 0
            except Exception as e:                          # noqa: BLE001
                print(f"workflow {Path(flow).name}: {type(e).__name__}: {e}", flush=True)
            return
        page = self.win.open_tool(tool, [model])
        if page is not None:
            self._preview_when_ready(page, tries=40)

    def _preview_when_ready(self, page, tries: int) -> None:
        from PySide6.QtCore import QTimer
        row = page._current_row() if hasattr(page, "_current_row") else None
        if row is not None and row.info is not None:
            page.preview_selected()
        elif tries > 0:
            QTimer.singleShot(1000, lambda: self._preview_when_ready(page, tries - 1))

    def tweak(self) -> None:
        page = self._page()
        if type(page).__name__ == "WorkflowPage":           # preview its steps in turn
            from atlas_toolkit.core import workflow as W
            try:
                steps = [n for n in page.wf.order() if page.wf.nodes[n].type == W.TOOL]
                if steps:
                    self.flow_step += 1
                    page.preview_node(steps[self.flow_step % len(steps)], quiet=True)
            except Exception as e:                          # noqa: BLE001
                print(f"workflow preview: {type(e).__name__}: {e}", flush=True)
            return
        if page is None or not hasattr(page, "values") or not hasattr(page, "tool"):
            return
        values = page.values()
        keys = []
        for k, v in values.items():
            if isinstance(v, bool) or not isinstance(v, (int, float)) or "seed" in k:
                continue
            try:
                p = page.tool.param(k)
            except Exception:                         # noqa: BLE001
                continue
            if getattr(p, "advanced", False):
                continue
            keys.append((k, v, p))
        if not keys:
            return
        k, v, p = random.choice(keys)
        lo, hi = getattr(p, "min", -1e9), getattr(p, "max", 1e9)
        new = v * random.choice((0.85, 1.15)) if v else getattr(p, "step", 1)
        new = min(max(new, lo), hi)
        new = int(round(new)) if isinstance(v, int) else round(float(new), 4)
        if new == v:
            return
        try:
            page.set_values({k: new})
            row = page._current_row()
            if row is not None and row.info is not None:
                page.preview_selected(keep_view=True)
        except Exception as e:                        # noqa: BLE001 - keep going, but say so
            print(f"tweak {k} on {page.tool.id}: {type(e).__name__}: {e}", flush=True)

    def style(self) -> None:
        view = self._turned()
        page = self._page()
        mv = getattr(getattr(page, "stage", None), "mesh_view", None)
        if view is None or mv is None or mv.mesh is None:
            return
        self.styles += 1
        mv.set_display(style=STYLES[self.styles % len(STYLES)], grid=self.styles % 3 != 0,
                       bbox=self.styles % 4 == 0)

    def move(self) -> None:
        others = [s for s in self.screens() if s.name() != self.on_screen]
        if others:
            self.place(str(self.screens().index(random.choice(others))))

    def _job_event(self, *args) -> None:
        kind = args[1] if len(args) > 1 else None
        if kind in self.drafts:
            self.drafts[kind] += 1

    # ------------------------------------------------------------------ report
    def report(self) -> None:
        elapsed = (time.monotonic() - self.started) / 60
        paints, gaps = self.paint_times, self.paint_gaps
        self.paint_times, self.paint_gaps = [], []
        q = lambda xs, f: sorted(xs)[min(len(xs) - 1, int(len(xs) * f))] if xs else float("nan")  # noqa: E731
        pages = getattr(self.win, "pages", {})
        views = sum(1 for p in pages.values() if getattr(getattr(p, "stage", None), "mesh_view", None) is not None)
        items = 0
        for p in pages.values():
            mv = getattr(getattr(p, "stage", None), "mesh_view", None)
            if mv is not None and mv.view is not None:
                items += len(mv.view.items)
        row = {"time": time.strftime("%H:%M:%S"), "minutes": round(elapsed, 1), "screen": self.on_screen,
               "pages": len(pages), "gl_views": views, "gl_items": items,
               "viewers": getattr(self, "viewers_opened", 0),
               "programs_compiled": self.compiled, "gl_items_made": self.made,
               "paints_per_s": round(len(paints) / 30, 1),
               "paint_ms_mean": round(statistics.fmean(paints), 2) if paints else float("nan"),
               "paint_ms_p95": round(q(paints, .95), 2), "paint_ms_max": round(max(paints), 1) if paints else 0,
               "frame_gap_p50": round(q(gaps, .5), 1), "frame_gap_p95": round(q(gaps, .95), 1),
               "frame_gap_max": round(max(gaps), 0) if gaps else 0, "rss_mb": round(self._rss(), 0), **self.drafts}
        if self.rows is None:
            self.rows = csv.DictWriter(self.csv, fieldnames=list(row))
            self.rows.writeheader()
        self.rows.writerow(row)
        self.csv.flush()
        print(" | ".join(f"{k} {v}" for k, v in row.items()), flush=True)
        if elapsed >= self.a.minutes:
            self.finish()

    def _rss(self) -> float:
        if sys.platform != "win32":
            return float("nan")
        import ctypes
        from ctypes import wintypes as W

        class PMC(ctypes.Structure):
            _fields_ = [("cb", W.DWORD), ("PageFaultCount", W.DWORD)] + [(n, ctypes.c_size_t) for n in (
                "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
                "PrivateUsage")]
        c = PMC(cb=ctypes.sizeof(PMC))
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = W.HANDLE
        info = ctypes.windll.psapi.GetProcessMemoryInfo
        info.argtypes = [W.HANDLE, ctypes.c_void_p, W.DWORD]
        info(k32.GetCurrentProcess(), ctypes.byref(c), c.cb)
        return c.PrivateUsage / 2 ** 20

    def finish(self) -> None:
        for t, _ in self.timers:
            t.stop()
        print("stress: done, closing the app", flush=True)
        self.csv.close()
        self.win.close()
        self.app.quit()


def main() -> int:
    a = parse()
    from atlas_toolkit.devpaths import qa_dir
    out = Path(qa_dir("gl_stress")) / a.label
    out.mkdir(parents=True, exist_ok=True)
    models = prepare(a, out)
    keep_display_on()
    from PySide6.QtCore import QTimer, Qt
    from PySide6.QtWidgets import QApplication
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv[:1])
    holder = {}
    QTimer.singleShot(0, lambda: holder.setdefault("driver", Driver(a, models, out)))
    print(f"stress: pid {os.getpid()}, writing {out}", flush=True)
    from atlas_toolkit.ui.app import run_app
    code = run_app([])
    print(f"stress: app exited with {code}", flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
