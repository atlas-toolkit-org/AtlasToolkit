"""Atlas pen-plotter toolkit."""
import tempfile

from .version import __version__, APP_NAME, APP_ID  # noqa: F401

# In a folder Windows refuses to write to (Program Files, a protected drive), tempfile takes the refusal for a name already
# in use and tries TMP_MAX names, 2 147 483 647 there: the app froze instead of failing. A name of 8 random characters is
# free the first time, so 100 tries lose nothing. Here, because every process of Atlas passes here first.
tempfile.TMP_MAX = min(tempfile.TMP_MAX, 100)
