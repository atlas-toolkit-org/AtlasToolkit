"""
The Library: the Atlas catalogue's ready-made models and the user's own assets, in one place (core/catalogue.py and
core/library.py have the data).

    browser.py   the browser both hosts use: rail, cards, details, search, drops
    page.py      the Library tab
    dialog.py    the picker every file chooser opens (pick_assets)
    assets.py    My assets' list, filter and cards
    hub.py       the one My assets of the running app, and the worker that makes pictures
"""
from .dialog import LibraryDialog, pick_assets
from .hub import LibraryHub, hub

__all__ = ["LibraryDialog", "LibraryHub", "hub", "pick_assets"]
