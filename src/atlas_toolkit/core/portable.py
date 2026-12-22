"""
What a portable copy (paths.portable_root) should tell the person who uses it. No Qt: the strip under the top bar
(ui/portable.py) shows it, and the tests read it.

    not saved   the data folder cannot be written, or the whole copy sits in a temporary folder (started from inside
                WinRAR or 7-Zip): settings, presets and history would be lost without a word
    no data     a copy from the portable ZIP without its data folder: it uses the Windows profile, with other settings
    mixed       program files are missing, changed or left from another version (a ZIP extracted over an old copy, a
                half-finished extraction, an antivirus). Only copies from the portable ZIP carry the list to compare with
    synced      the copy is in a folder OneDrive keeps in sync, where files get locked: said once per place
    moved       the folder is somewhere else than last time: what that broke, and nothing when it broke nothing

An installed copy has no portable root and no list of files, so none of this runs there. No check may stop the app from starting: whatever
goes wrong in one is taken as "nothing to say".
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .paths import HOME_ENV, PORTABLE_DIR, app_home, frozen, portable_root

STATE = "portable.json"                          # in the data folder: where this copy was the last time it ran
FILES_LIST = "_internal/portable-files.txt"      # written by scripts/package.py: the version, then "size<tab>name" lines
PROGRAM_SUFFIXES = (".exe", ".dll", ".pyd")      # the files whose mixing breaks things
CHOSEN_FOLDERS = {"workflow_dir": "the workflows folder", "catalogue_dir": "the model catalogue's folder (Setup › Storage)",
                  "default_out_dir": "the output folder (Setup › Outputs)"}

ONEDRIVE = ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")       # what Windows sets to the synced folders
UPDATE_STEPS = (f"close Atlas, delete everything in its folder except {PORTABLE_DIR}, then extract the new version "
                "there")
MOVE_WARNING = ("This copy is portable. If you move its folder, or its drive gets another letter, the depth environment may "
                "stop working. Atlas repairs it when it can; if not, install it again from Setup › Components.")
MOVED_HINT = ("This is a portable copy of Atlas. If its folder was moved, or its drive has another letter, install the "
              "depth environment again from Setup › Components.")


@dataclass(frozen=True)
class Notice:
    kind: str            # "unsaved", "no data", "mixed", "synced" or "moved"
    text: str            # its first sentence says what is wrong: the strip shows it in bold


def notices(settings=None) -> list[Notice]:
    """Everything worth saying now, the most serious first. May read a few hundred file sizes: call it off the UI thread."""
    root = portable_root()
    if root is None:
        checks = (("no data", no_data),)
    else:                                        # "synced" before "moved", which notes the new place
        checks = (("unsaved", lambda: temporary(root) or unsaved(root)), ("mixed", mixed), ("synced", lambda: synced(root)),
                  ("moved", lambda: moved(root, settings)))
    found = []
    for kind, check in checks:
        try:
            text = check()
        except Exception:                        # a check that fails has nothing to say: never in the way of the app
            text = ""
        if text:
            found.append(Notice(kind, text))
    return found


def concerned() -> bool:
    """Is this a copy that may have something to say: a portable one, or one from the ZIP that lost its data folder?"""
    return portable_root() is not None or _without_data()


# ----------------------------------------------------------------------------- can it save?
def unsaved(root: Path) -> str:
    try:
        with tempfile.NamedTemporaryFile(dir=root, prefix=".atlas-write-test"):
            return ""
    except OSError:
        return ("Atlas cannot save in its folder, so settings, presets and history will be lost when you close it. Move "
                "the whole folder somewhere you can write to (not Program Files or a read-only drive).")


def _inside(path: Path, folder) -> bool:
    """Is `path` in `folder`? Real paths: Windows' TEMP often comes as a short name (JOHNSM~1)."""
    if not folder:
        return False
    real = [os.path.normcase(os.path.realpath(p)) for p in (path, folder)]
    return real[0] == real[1] or real[0].startswith(real[1].rstrip(os.sep) + os.sep)


def temporary(root: Path) -> str:
    """Started from inside an archive program's window, which unpacks to the temporary folder and deletes it after."""
    if not frozen() or not _inside(root, tempfile.gettempdir()):
        return ""
    return ("Atlas is running from a temporary folder, so settings, presets and history will be lost. Close it, extract "
            "the whole ZIP into a folder of your own, and start it from there.")


# ----------------------------------------------------------------------------- where its data goes
def _without_data() -> bool:
    return (frozen() and not os.environ.get(HOME_ENV) and (app_home() / FILES_LIST).is_file()
            and not (app_home() / PORTABLE_DIR).exists())


def no_data() -> str:
    if not _without_data():
        return ""
    return (f"The {PORTABLE_DIR} folder is missing, so Atlas uses the settings in your Windows profile. Close Atlas and put "
            "the folder back beside the program; if it is gone, make an empty one with that name to start again.")


def in_onedrive(root: Path) -> bool:
    return any(_inside(root, os.environ.get(k)) for k in ONEDRIVE)


def synced(root: Path) -> str:
    if not in_onedrive(root) or _read_state(root).get("folder") == str(root.parent):
        return ""
    return ("This copy of Atlas is in OneDrive, which can lock its files while they are in use and uploads all of them. "
            "Close Atlas and move the whole folder somewhere that does not sync, such as C:\\Apps.")


# ----------------------------------------------------------------------------- one version, whole?
def compare(home: Path) -> tuple[int, int]:
    """(program files missing or changed, program files that do not belong) against the list the ZIP brought."""
    lines = (home / FILES_LIST).read_text(encoding="utf-8").splitlines()
    wanted = {}
    for line in lines[1:]:
        size, _, name = line.partition("\t")
        wanted[os.path.normcase(name)] = int(size)
    here = {}
    stack = [home / "_internal"]
    while stack:
        with os.scandir(stack.pop()) as entries:
            for e in entries:
                if e.is_dir(follow_symlinks=False):
                    stack.append(Path(e.path))
                elif e.name.lower().endswith(PROGRAM_SUFFIXES):
                    here[os.path.normcase(os.path.relpath(e.path, home))] = e.stat().st_size
    for name in wanted:                          # beside the program only its own files count: the rest is the user's
        if os.path.dirname(name) == "" and (home / name).is_file():
            here[name] = (home / name).stat().st_size
    return sum(here.get(n) != size for n, size in wanted.items()), sum(n not in wanted for n in here)


def mixed(home: Path | None = None) -> str:
    if home is None:
        if not frozen():
            return ""
        home = app_home()
    if not (home / FILES_LIST).is_file():        # not from the portable ZIP: nothing to compare with
        return ""
    wrong, extra = compare(home)
    if not wrong and not extra:
        return ""
    parts = [f"{n} program file{'s' if n != 1 else ''} {what}" for n, what in
             ((wrong, "missing or changed"), (extra, "from another version")) if n]
    return (f"This copy of Atlas is not whole: {' and '.join(parts)}. It may be unstable. To repair it, {UPDATE_STEPS}. "
            "If files go missing again, look in your antivirus.")


# ----------------------------------------------------------------------------- moved?
def _read_state(root: Path) -> dict:
    try:
        data = json.loads((root / STATE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def remember(root: Path) -> None:
    """Note where this copy is now. Kept apart from app.json, so settings exported or reset never carry it."""
    from .settings import _write
    try:
        _write(root / STATE, {"folder": str(root.parent)})
    except OSError:
        pass


def moved(root: Path, settings=None) -> str:
    """What a move broke, said once per move. The first start only notes the place."""
    before, now = _read_state(root).get("folder"), str(root.parent)
    if before == now:
        return ""
    remember(root)
    if not isinstance(before, str) or os.path.normcase(before) == os.path.normcase(now):
        return ""
    broken = affected(settings)
    if not broken:
        return ""
    return "Atlas's folder has moved since the last time. " + " ".join(broken)


def affected(settings=None) -> list[str]:
    from . import runtimes
    out = []
    for rt in runtimes.RUNTIMES.values():
        relocate = getattr(rt.installer_module(), "relocate", None) if rt.installer else None
        state = relocate() if relocate else ""
        if state == "repaired":
            out.append(f"The {rt.label.lower()} was adjusted to the new place: use Check in Setup › Components to prove it.")
        elif state == "broken":
            out.append(f"The {rt.label.lower()} no longer works: install it again from Setup › Components.")
        picked = settings.get(rt.setting) if settings is not None else None
        if picked and not Path(picked).exists():
            out.append(f"{rt.label} is not where you located it: locate it again in Setup › Components.")
    missing = [name for key, name in CHOSEN_FOLDERS.items()
               if settings is not None and settings.get(key) and not Path(settings.get(key)).is_dir()]
    if missing:
        out.append(f"Not found here, choose again: {', '.join(missing)}.")
    return out


# ----------------------------------------------------------------------------- Setup › Storage, the update strip
def how_to_update() -> str:
    return (f"To update, {UPDATE_STEPS}." if sys.platform == "win32" else
            f"To update, replace the app and keep {PORTABLE_DIR} beside it.")


def advice() -> list[str]:
    """What Setup › Storage always says about a portable copy."""
    return [f"To move it, close Atlas and move the whole folder with {PORTABLE_DIR} in it.",
            "After a move the depth environment, Blender and folders or files on other drives may need setting up again.",
            how_to_update(),
            "Keep it out of folders that sync, such as OneDrive, and do not unplug its drive while Atlas is open.",
            f"Do not share {PORTABLE_DIR}: it holds your history, file paths and preset packs."]
