"""
The one My assets of a running app (core/library.py), shared by the Library page and every picker window, with the
worker that makes the pictures and stats.

    h = hub(ctx)
    h.add(paths)          # -> AddResult; saved, pictures queued, `changed` emitted
    h.status_of(asset)    # ok | changed | missing | offline (as last checked; check() looks again)
    h.set_view(aid, view) # a 3D model's picture from another view: remade in the background
    h.upright(aid, R)     # its upright copy replaces it here, in the open tools, workflows and project

Pictures are made one at a time in a background thread (Library.read_preview touches no asset) and stored on the UI
thread (apply_preview), so nothing is shared while it works.
"""
from __future__ import annotations

import threading
from collections import deque

from PySide6.QtCore import QObject, QTimer, Signal

from ...core.library import Library


def _emit(signal, *args) -> None:
    try:
        signal.emit(*args)
    except RuntimeError:              # the receiver went away meanwhile
        pass


class _Worker(QObject):
    done = Signal(str, object)          # asset id, read_preview's result
    failed = Signal(str, str)           # asset id, message

    def __init__(self, lib: Library):
        super().__init__()
        self.lib = lib
        self.queue: deque = deque()
        self.queued: set = set()
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.stopping = False
        self.current = ""
        self.thread: threading.Thread | None = None

    def want(self, items: list) -> None:
        """[(id, path, kind, view)], first ones first."""
        with self.lock:
            for aid, path, kind, view in items:
                if aid not in self.queued and aid != self.current:
                    self.queue.append((aid, path, kind, view))
                    self.queued.add(aid)
        if self.thread is None or not self.thread.is_alive():
            self.thread = threading.Thread(target=self._run, daemon=True, name="library-previews")
            self.thread.start()
        self.wake.set()

    def busy(self) -> bool:
        with self.lock:
            return bool(self.queue) or bool(self.current)

    def _run(self) -> None:
        while not self.stopping:
            with self.lock:
                item = self.queue.popleft() if self.queue else None
                if item:
                    self.queued.discard(item[0])
                    self.current = item[0]
            if item is None:
                self.wake.clear()
                if not self.wake.wait(30):
                    return
                continue
            aid, path, kind, view = item
            try:
                r = self.lib.read_preview(path, kind, view=view)
                _emit(self.done, aid, r)
            except Exception as e:      # a file that cannot be read: say so, keep going
                _emit(self.failed, aid, f"{type(e).__name__}: {e}"[:300])
            finally:
                with self.lock:
                    self.current = ""

    def stop(self) -> None:
        self.stopping = True
        self.wake.set()


class LibraryHub(QObject):
    changed = Signal()                  # assets added, removed or moved: lists rebuild
    folders_changed = Signal()          # Library folders made, renamed, moved or deleted: the rail rebuilds
    asset_changed = Signal(str)         # one asset's picture, stats, name, tags, star or status
    note = Signal(str, str)             # text, tone: for a status line or a toast

    def __init__(self, ctx, lib: Library | None = None):
        super().__init__()
        self.ctx = ctx
        self.lib = lib or Library.load()
        self.statuses: dict[str, str] = {}
        self.errors: dict[str, str] = {}
        self.worker = _Worker(self.lib)
        self.worker.done.connect(self._done)
        self.worker.failed.connect(self._failed)
        self._save_timer = QTimer(self, singleShot=True, interval=400)
        self._save_timer.timeout.connect(self.save_now)
        if self.lib.note:
            QTimer.singleShot(0, lambda: self.note.emit(self.lib.note, "warning"))

    # ------------------------------------------------------------------ saving
    def save(self) -> None:
        self._save_timer.start()

    def save_now(self) -> None:
        self._save_timer.stop()
        try:
            self.lib.save()
        except OSError as e:
            self.note.emit(f"My assets could not be saved: {e}", "danger")

    # ------------------------------------------------------------------ status
    def check(self, assets=None) -> dict:
        """Look at the files again (a quick stat each) and queue pictures for those that need one."""
        assets = list(self.lib.assets if assets is None else assets)
        before = dict(self.statuses)
        for a in assets:
            self.statuses[a.id] = self.lib.status(a)
        self._queue(assets)
        for a in assets:
            if before.get(a.id) != self.statuses[a.id]:
                self.asset_changed.emit(a.id)
        return self.statuses

    def status_of(self, a) -> str:
        st = self.statuses.get(a.id)
        if st is None:
            st = self.statuses[a.id] = self.lib.status(a)
        return st

    def unavailable(self, a) -> bool:
        return self.status_of(a) in ("missing", "offline")

    def missing(self) -> list:
        return [a for a in self.lib.assets if self.unavailable(a)]

    def _queue(self, assets) -> None:
        want = []
        for a in assets:
            st = self.status_of(a)
            if a.id in self.errors and st != "changed":
                continue
            if st == "changed" or (st == "ok" and (not a.stats or not self.lib.has_thumb(a))):
                want.append((a.id, a.path, a.kind, self.lib.view_of(a)))
        if want:
            self.worker.want(want)

    def _done(self, aid: str, r) -> None:
        a = self.lib.get(aid)
        if a is None:
            return
        if not self.lib.apply_preview(a, r):        # it moved or got another view meanwhile: read it again
            QTimer.singleShot(0, lambda: self._queue([a]) if self.lib.get(aid) is a else None)
            return
        self.errors.pop(aid, None)
        self.statuses[aid] = self.lib.status(a)
        self.save()
        self.asset_changed.emit(aid)

    def _failed(self, aid: str, msg: str) -> None:
        self.errors[aid] = msg
        self.asset_changed.emit(aid)

    # ------------------------------------------------------------------ changing
    def add(self, paths, source: str = "", folder: str = "", mirror: bool = False):
        before = len(self.lib.folders)
        res = self.lib.add(paths, source=source, folder=folder, mirror=mirror)
        if res.added or res.already:
            self.save_now()
            self.check(res.added + res.already)
            if len(self.lib.folders) != before:
                self.folders_changed.emit()
            self.changed.emit()
        return res

    # ------------------------------------------------------------------ Library folders
    def _folders_done(self, assets_moved: bool = False) -> None:
        self.save_now()
        self.folders_changed.emit()
        if assets_moved:
            self.changed.emit()

    def add_folder(self, name: str = "New folder", parent: str = ""):
        f = self.lib.add_folder(name, parent)
        self._folders_done()
        return f

    def rename_folder(self, fid: str, name: str) -> bool:
        ok = self.lib.rename_folder(fid, name)
        if ok:
            self._folders_done()
        return ok

    def move_folder(self, fid: str, parent: str) -> bool:
        ok = self.lib.move_folder(fid, parent)
        if ok:
            self._folders_done(assets_moved=True)
        return ok

    def delete_folder(self, fid: str) -> tuple[int, int]:
        gone = {a.id for a in self.lib.assets_in(fid)}
        folders, n = self.lib.delete_folder(fid)
        for aid in gone:
            self.statuses.pop(aid, None)
            self.errors.pop(aid, None)
        if folders:
            self._folders_done(assets_moved=True)
        return folders, n

    def move_assets(self, ids, fid: str) -> int:
        n = self.lib.move_assets(ids, fid)
        if n:
            self.save_now()
            self.changed.emit()
        return n

    # ------------------------------------------------------------------ several at once
    def tag_many(self, ids, add=(), drop=()) -> int:
        ids = list(ids)
        n = self.lib.tag_many(ids, add, drop)
        if n:
            self.save()
            for aid in ids:
                self.asset_changed.emit(aid)
        return n

    def note_many(self, ids, line: str) -> int:
        ids = list(ids)
        n = self.lib.note_many(ids, line)
        if n:
            self.save()
            for aid in ids:
                self.asset_changed.emit(aid)
        return n

    def remove(self, ids) -> int:
        n = self.lib.remove(ids)
        for aid in ids:
            self.statuses.pop(aid, None)
            self.errors.pop(aid, None)
        if n:
            self.save_now()
            self.changed.emit()
        return n

    def update(self, aid: str, **kw) -> None:
        a = self.lib.update(aid, **kw)
        if a is None:
            return
        if "kind" in kw:
            self.errors.pop(aid, None)
            self.statuses.pop(aid, None)
            self._queue([a])
        self.save()
        self.asset_changed.emit(aid)

    def relink(self, a, new_path) -> dict:
        """The asset is at `new_path` now; those that moved with it follow (Library.relink)."""
        mapping = self.lib.relink(a, new_path)
        return self._moved(mapping, len(mapping))

    def apply(self, mapping: dict) -> dict:
        """{old: new} paths: the assets move, and so do the open tools, workflow and project that use them."""
        if not mapping:
            return {}
        return self._moved(mapping, self.lib.apply(mapping))

    def _moved(self, mapping: dict, n: int) -> dict:
        moved = [a for a in self.lib.assets if a.path in mapping.values()]
        for a in moved:
            self.statuses.pop(a.id, None)
            self.errors.pop(a.id, None)
        self.save_now()
        self.check(moved)
        self.changed.emit()
        session = getattr(self.ctx, "project", None)
        if n and session is not None and hasattr(session, "relink"):
            try:
                session.relink(mapping)
            except Exception:           # the session follows if it can; the library has moved either way
                pass
        return mapping

    # ------------------------------------------------------------------ a 3D model's picture, and an upright copy
    def set_view(self, aid: str, view) -> bool:
        """Its picture from this view (None: the default); remade in the background."""
        a = self.lib.get(aid)
        if a is None or not self.lib.set_view(a, view):
            return False
        self.errors.pop(aid, None)
        self.save_now()
        self._queue([a])
        self.asset_changed.emit(aid)
        return True

    def upright(self, aid: str, R) -> dict:
        """Write the model's upright copy (Library.upright) and switch to it: here, and in the open tools, workflows
        and project (as a relink). Raises what writing raises."""
        a = self.lib.get(aid)
        if a is None:
            return {}
        return self._switched(a, self.lib.upright(a, R))

    def adopt(self, aid: str, copy) -> dict:
        """Switch to an upright copy already written (geom/orient.write_placed in a worker), as upright does."""
        a = self.lib.get(aid)
        if a is None:
            return {}
        return self._switched(a, self.lib.adopt(a, copy))

    def use_original(self, aid: str) -> dict:
        """Back to the file an upright copy was made from (Library.use_original); {} when that cannot be."""
        a = self.lib.get(aid)
        if a is None:
            return {}
        return self._switched(a, self.lib.use_original(a))

    def _switched(self, a, mapping: dict) -> dict:
        if not mapping:
            return {}
        self.statuses.pop(a.id, None)
        self.errors.pop(a.id, None)
        self.save_now()
        self.check([a])
        self.changed.emit()
        session = getattr(self.ctx, "project", None)
        if session is not None and hasattr(session, "relink"):
            try:
                session.relink(mapping)
            except Exception:           # the session follows if it can; the Library has switched either way
                pass
        return mapping

    def used(self, ids) -> None:
        self.lib.touch_used(ids)
        self.save()

    def used_paths(self, paths) -> None:
        self.lib.used_paths(paths)
        self.save()

    def shutdown(self) -> None:
        self.worker.stop()
        if self._save_timer.isActive():
            self.save_now()


def hub(ctx) -> LibraryHub:
    """The app's one LibraryHub (made on first use, kept on the context)."""
    h = getattr(ctx, "library_hub", None)
    if h is None:
        h = LibraryHub(ctx)
        ctx.library_hub = h
    return h
