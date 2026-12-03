"""
Work for a Library window in background threads, its results back on the UI thread: Adjust preview and Stand upright
(ui/library/adjust.py) and the Model viewer (ui/library/viewer.py) load models, render pictures and write copies this
way, so the windows never freeze.

    jobs = Jobs(window)
    jobs.finished.connect(lambda what, out: ...)       # on the UI thread
    jobs.failed.connect(lambda what, message: ...)     # a file that cannot be read or written, in plain words
    jobs.run("load", lambda: load_mesh(path))

A window that closes while a thread works simply never hears back (the signal's object is gone).
"""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal

from ..catalogue import _readable


def emit(signal, *args) -> None:
    try:
        signal.emit(*args)
    except RuntimeError:                  # the window closed meanwhile
        pass


class Jobs(QObject):
    finished = Signal(str, object)         # what, result
    failed = Signal(str, str)              # what, message

    def run(self, what: str, fn, done=None, spread: bool = False) -> threading.Thread:
        """fn() in a thread; its result goes to `done` (a signal; spread a tuple over its arguments) or, without
        one, to finished(what, result)."""
        def work():
            try:
                out = fn()
            except Exception as e:         # a file that cannot be read or written: say so
                emit(self.failed, what, _readable(e))
                return
            if done is None:
                emit(self.finished, what, out)
            else:
                emit(done, *(out if spread and isinstance(out, tuple) else (out,)))
        t = threading.Thread(target=work, daemon=True, name=f"library-{what}")
        t.start()
        return t
