"""
Sorting and number words for the Library's two sections (core/catalogue.py, core/library.py). No Qt: the Library
browser's filters (ui/catalogue.py, ui/library/assets.py) rank their cards with `order`, and search words such as
`tris>100k` go through `split_query` and `conditions_ok`.

    order(items, key, descending, ctx, name=lambda a: a.title, tie=lambda a: a.path)
        # the key's value ascending (or descending); items without a value always last, whatever the direction;
        # equal values by natural name (head 2 before head 10), then `tie`, so the order is the same every time

    text, conds = split_query("bust tris>100k size<20mb", FIELDS)   # ("bust", [Condition…, Condition…])
    conditions_ok(item, conds, FIELDS)                              # an unknown value fails the condition

Search words:  field op value, with op one of  >  >=  <  <=  =  :   (`:` is `=`)
    numbers    tris>100k   tris<1.5m   size<20mb   px>=12   (k, m, g; kb, mb, gb; `=` means "rounds to")
    dates      added>2026-11 (after November)   added:2026-11-28 (that day)   used<2026 (before 2026)
               added>7d (in the last 7 days)   modified<30d (not for 30 days)   used:today   d, w, y
A word whose field is not known here, or whose value does not read, stays a plain search word.
"""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, Callable, Iterable

OPS = (">=", "<=", ">", "<", "=", ":")
_WORD = re.compile(r"^([a-z]+)(>=|<=|>|<|=|:)(.+)$")
_NUM = re.compile(r"^(\d+(?:\.\d*)?|\.\d+)(?:e(\d+))?([a-z]*)$")
_DIGITS = re.compile(r"(\d+)")
UNITS = {
    "count": {"": 1, "k": 1e3, "m": 1e6, "g": 1e9},
    "bytes": {"": 1, "b": 1, "k": 1e3, "kb": 1e3, "m": 1e6, "mb": 1e6, "g": 1e9, "gb": 1e9},
    "mp": {"": 1, "mp": 1},
}


def ctx(**kw) -> SimpleNamespace:
    """What a sort key may need besides the item: the catalogue's status, a Library folder's path…"""
    return SimpleNamespace(**kw)


# ----------------------------------------------------------------------------- sorting
@dataclass(frozen=True)
class SortKey:
    id: str
    label: str
    tip: str
    value: Callable[[Any, Any], Any]                  # (item, ctx) → something comparable, or None (unknown)
    descending: bool = False                          # the direction it starts in
    show: Callable[[Any, Any], str] | None = None     # the card's number while sorting by it ("" : the usual one)
    up: str = "Smallest first"                        # the direction button's words
    down: str = "Largest first"

    def text(self, item, c=None) -> str:
        return self.show(item, c) if self.show else ""


def natural_key(text: str) -> tuple:
    """Case-folded, with digit runs as numbers: "Head 2" before "head 10"."""
    return tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in _DIGITS.split(str(text).casefold()) if p)


def order(items: Iterable, key: SortKey, descending: bool | None = None, c=None,
          name: Callable[[Any], str] = str, tie: Callable[[Any], str] = lambda _x: "") -> list:
    """The items by `key`: known values in the direction asked, then the unknown ones; ties by name, then `tie`."""
    desc = key.descending if descending is None else descending
    base = sorted(items, key=lambda x: (natural_key(name(x)), str(tie(x))))
    known, unknown = [], []
    for x in base:
        try:
            v = key.value(x, c)
        except (TypeError, ValueError, KeyError, AttributeError):
            v = None
        (unknown if v is None else known).append((v, x))
    known.sort(key=lambda vx: vx[0], reverse=desc)                  # stable: equal values keep the name order
    return [x for _v, x in known] + [x for _v, x in unknown]


def pick(keys: Iterable[SortKey], key_id: str | None) -> SortKey:
    """The key with this id, else the first (a saved choice from an older or newer version is safe)."""
    keys = list(keys)
    return next((k for k in keys if k.id == key_id), keys[0])


# ----------------------------------------------------------------------------- what cards show
def size_text(n: int) -> str:
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{max(1, round(n / 1e3))} KB"


def day_text(stamp) -> str:
    """An ISO stamp or a POSIX time as YYYY-MM-DD ("" when there is none)."""
    if stamp in (None, ""):
        return ""
    if isinstance(stamp, (int, float)):
        return _dt.datetime.fromtimestamp(stamp).strftime("%Y-%m-%d")
    return str(stamp)[:10]


def when(stamp) -> _dt.datetime | None:
    """An ISO stamp or a POSIX time as a datetime; None when there is none or it does not read."""
    if stamp in (None, ""):
        return None
    try:
        if isinstance(stamp, (int, float)):
            return _dt.datetime.fromtimestamp(stamp)
        return _dt.datetime.fromisoformat(str(stamp))
    except (ValueError, OSError, OverflowError):
        return None


# ----------------------------------------------------------------------------- search words
@dataclass(frozen=True)
class Condition:
    field: str
    op: str                  # > >= < <= =
    value: Any               # a number, or the start of a period
    lo: Any                  # `=`: lo <= v < hi (a number rounds to it; a date falls in the period)
    hi: Any


@dataclass(frozen=True)
class Field:
    kind: str                                      # count | bytes | mp | date
    get: Callable[[Any], Any]                      # item → its value, or None (unknown)


def parse_number(text: str, kind: str = "count") -> tuple[float, float, float] | None:
    """(value, lo, hi) of "100k", "1.5m", "20mb", "2e6"; lo..hi is what rounds to it. None if it does not read."""
    m = _NUM.match(text.strip().lower())
    units = UNITS.get(kind, UNITS["count"])
    if not m or m.group(3) not in units:
        return None
    digits, exp, unit = m.groups()
    scale = units[unit] * (10 ** int(exp) if exp else 1)
    value = float(digits) * scale
    decimals = len(digits.split(".", 1)[1]) if "." in digits else 0
    half = 0.5 * 10 ** -decimals * scale
    return value, value - half, value + half


def parse_period(text: str, now: _dt.datetime | None = None) -> tuple[_dt.datetime, _dt.datetime] | None:
    """[start, end) of 2026, 2026-11, 2026-11-28, today, yesterday; a moment (start == end) for 7d, 2w, 1y ago."""
    now = now or _dt.datetime.now()
    t = text.strip().lower()
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if t == "today":
        return midnight, midnight + _dt.timedelta(days=1)
    if t == "yesterday":
        return midnight - _dt.timedelta(days=1), midnight
    m = re.fullmatch(r"(\d+)([dwy])", t)
    if m:
        days = int(m.group(1)) * {"d": 1, "w": 7, "y": 365}[m.group(2)]
        at = now - _dt.timedelta(days=days)
        return at, at
    m = re.fullmatch(r"(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?", t)
    if not m:
        return None
    y, mo, d = (int(g) if g else None for g in m.groups())
    try:
        if d is not None:
            start = _dt.datetime(y, mo, d)
            return start, start + _dt.timedelta(days=1)
        if mo is not None:
            start = _dt.datetime(y, mo, 1)
            return start, (_dt.datetime(y + 1, 1, 1) if mo == 12 else _dt.datetime(y, mo + 1, 1))
        return _dt.datetime(y, 1, 1), _dt.datetime(y + 1, 1, 1)
    except ValueError:
        return None


def parse_condition(word: str, fields: dict, now: _dt.datetime | None = None) -> Condition | None:
    m = _WORD.match(word.strip().lower())
    if not m or m.group(1) not in fields:
        return None
    name, op, raw = m.groups()
    op = "=" if op == ":" else op
    f = fields[name]
    if f.kind == "date":
        p = parse_period(raw, now)
        return Condition(name, op, p[0], p[0], p[1]) if p else None
    n = parse_number(raw, f.kind)
    return Condition(name, op, n[0], n[1], n[2]) if n else None


def split_query(query: str, fields: dict, now: _dt.datetime | None = None) -> tuple[str, list[Condition]]:
    """The plain words (lower case, as one string) and the conditions on `fields`."""
    words, conds = [], []
    for w in query.lower().split():
        c = parse_condition(w, fields, now)
        if c is None:
            words.append(w)
        else:
            conds.append(c)
    return " ".join(words), conds


def holds(c: Condition, v, kind: str) -> bool:
    if v is None:
        return False
    if kind != "date":
        return {">": v > c.value, ">=": v >= c.value, "<": v < c.value, "<=": v <= c.value,
                "=": c.lo <= v < c.hi}[c.op]
    moment = c.lo == c.hi                             # 7d: a moment, so > and = both mean "since then"
    return {">": v >= c.hi, ">=": v >= c.lo, "<": v < c.lo, "<=": v < c.hi,
            "=": v >= c.lo if moment else c.lo <= v < c.hi}[c.op]


def conditions_ok(item, conds: Iterable[Condition], fields: dict) -> bool:
    for c in conds:
        f = fields[c.field]
        try:
            v = f.get(item)
        except (TypeError, ValueError, KeyError, AttributeError):
            v = None
        if not holds(c, v, f.kind):
            return False
    return True


SEARCH_TIP = ("Search words narrow by numbers too: tris>100k, tris<1.5m, size<20mb (k, m; kb, mb, gb). "
              "In My assets also px>12 (megapixels) and dates: added>2026-11, used:today, added>7d (the last 7 "
              "days), modified<30d. > >= < <= and = (or :) work with each.")
