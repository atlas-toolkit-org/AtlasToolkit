"""
The Guide: one page of help for each part of the app (Project, Home, Tools, Workflows, Library, Activity), shown in the
About window's Guide tab.

The pages are data, not code: `help/guide/<NN>-<key>.md` in the package, one Markdown file each, so the next version
changes its help by editing text (and a new part of the app gets its page by adding a file; `tests/test_guide.py`
fails when a top tab has none). A file starts with a few `name: value` lines between `---` lines:

    ---
    key: library               the page's id: `guide:library` links to it
    title: Library
    icon: catalogue            an icon of ui/theme (the top tab's own)
    summary: One line under the title.
    keys: Ctrl+4 · Del         shortcuts shown as keys beside the title ("·" between them)
    go: Open the Library       the label of the button that goes there
    ---

and then a small, safe part of Markdown: `## Heading`, paragraphs, `- ` bullets, `1. ` steps, `> ` a tip, and inline
**bold**, `code` and [links](target). A link's target is a web address, `guide:<key>` (another page), `help:<tab>`
(another tab of the About window) or `setup:<tab>` (the Setup window).

Only the list (front matter) is read when the tab opens; a page's text is read and turned into HTML when it is shown.
Nothing here imports Qt: `to_html` takes the colours as plain `#rrggbb` strings.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .paths import resource

FOLDER = ("help", "guide")
FIELDS = ("key", "title", "icon", "summary", "keys", "go")


@dataclass(frozen=True)
class Topic:
    key: str
    title: str
    icon: str
    summary: str
    keys: tuple            # shortcuts, each shown as a key
    go: str                # the button's label ("" for none)
    path: Path

    def body(self) -> str:
        """The page's Markdown, without its front matter (read when it is shown)."""
        return split(self.path.read_text(encoding="utf-8"))[1]


def folder() -> Path:
    return resource(*FOLDER)


def split(text: str) -> tuple[dict, str]:
    """(front matter, body) of a guide file."""
    text = text.lstrip("﻿")
    m = re.match(r"---\s*\n(.*?)\n---\s*\n?", text, re.S)
    if not m:
        return {}, text
    head = {}
    for line in m.group(1).splitlines():
        name, sep, value = line.partition(":")
        if sep and name.strip():
            head[name.strip().lower()] = value.strip()
    return head, text[m.end():]


@lru_cache(maxsize=4)
def _topics(where: str) -> tuple[Topic, ...]:
    out = []
    for path in sorted(Path(where).glob("*.md")):
        with path.open(encoding="utf-8") as f:          # the front matter only: the first lines
            head_lines = []
            for i, line in enumerate(f):
                head_lines.append(line)
                if i and line.strip() == "---":
                    break
        head, _ = split("".join(head_lines))
        if not head.get("key"):
            continue
        keys = tuple(k.strip() for k in head.get("keys", "").split("·") if k.strip())
        out.append(Topic(head["key"], head.get("title", head["key"].title()), head.get("icon", "info"),
                         head.get("summary", ""), keys, head.get("go", ""), path))
    return tuple(out)


def topics(where: Path | None = None) -> list[Topic]:
    """Every guide page, in file-name order."""
    return list(_topics(str(where or folder())))


def topic(key: str, where: Path | None = None) -> Topic | None:
    return next((t for t in topics(where) if t.key == key), None)


# ---------------------------------------------------------------------- Markdown → HTML (a small, safe subset)
_INLINE = re.compile(r"\*\*(.+?)\*\*|`([^`]+)`|\[([^\]]+)\]\(([^)\s]+)\)")


def inline(text: str, c: dict) -> str:
    """**bold**, `code` and [text](target), everything else escaped."""
    out, pos = [], 0
    for m in _INLINE.finditer(text):
        out.append(html.escape(text[pos:m.start()], quote=False))
        bold, code, label, target = m.groups()
        if bold is not None:
            out.append(f'<b style="color:{c["text"]}">{inline(bold, c)}</b>')
        elif code is not None:
            out.append(f'<span style="font-family:\'Geist Mono\';color:{c["text"]};background:{c["code"]}">'
                       f"&nbsp;{html.escape(code, quote=False)}&nbsp;</span>")
        else:
            out.append(f'<a href="{html.escape(target)}" style="color:{c["link"]};text-decoration:none">'
                       f"{inline(label, c)}</a>")
        pos = m.end()
    out.append(html.escape(text[pos:], quote=False))
    return "".join(out)


def blocks(md: str) -> list[tuple[str, list[str]]]:
    """The page as (kind, lines): "h" a heading, "p" a paragraph, "ul" bullets, "ol" steps, "tip" a quoted tip.
    A list item or a tip goes on over its indented or unmarked following lines."""
    out: list[tuple[str, list[str]]] = []
    for line in md.splitlines():
        s = line.strip()
        if not s:
            out.append(("", []))
            continue
        if s.startswith("## "):
            out.append(("h", [s[3:].strip()]))
            continue
        bullet = re.match(r"[-*] +(.*)", s)
        step = re.match(r"\d+[.)] +(.*)", s)
        kind = "ul" if bullet else "ol" if step else "tip" if s.startswith(">") else "p"
        text = (bullet or step).group(1) if (bullet or step) else s.lstrip("> ").strip() if kind == "tip" else s
        last = out[-1] if out else ("", [])
        if kind in ("ul", "ol") and last[0] == kind:
            last[1].append(text)                     # the next item of the same list
        elif kind == "p" and last[0] in ("ul", "ol", "p", "tip") and last[1]:
            last[1][-1] += " " + text                # a wrapped line goes on the item or paragraph before it
        elif kind == "tip" and last[0] == "tip":
            last[1][-1] += " " + text
        else:
            out.append((kind, [text]))
    return [b for b in out if b[0]]


def to_html(md: str, c: dict) -> str:
    """A page's body as HTML for a QTextBrowser. `c`: text, text2, text3, accent, link, code, tip, tip_line, line
    (plain #rrggbb colours of the theme)."""
    parts = []
    first = True
    for kind, lines in blocks(md):
        if kind == "h":
            top = 2 if first else 22
            parts.append(f'<p style="margin:{top}px 0 8px 0;font-family:\'Geist Mono\';font-size:11px;'
                         f'letter-spacing:1.4px;color:{c["accent"]};font-weight:600">'
                         f"{html.escape(lines[0].upper(), quote=False)}</p>")
        elif kind == "p":
            parts.append(f'<p style="margin:0 0 10px 0;color:{c["text2"]};line-height:135%">{inline(lines[0], c)}</p>')
        elif kind == "ul":
            rows = "".join(f'<tr><td width="18" valign="top" style="color:{c["accent"]};padding:0 0 7px 2px">•</td>'
                           f'<td valign="top" style="color:{c["text2"]};padding:0 0 7px 0">{inline(t, c)}</td></tr>'
                           for t in lines)
            parts.append(f'<table cellspacing="0" cellpadding="0" style="margin:0 0 8px 0">{rows}</table>')
        elif kind == "ol":
            rows = "".join(f'<tr><td width="30" valign="top" style="padding:1px 0 9px 0">'
                           f'<span style="font-family:\'Geist Mono\';font-weight:600;color:{c["accent"]}">'
                           f"{i:02d}</span></td>"
                           f'<td valign="top" style="color:{c["text2"]};padding:0 0 9px 0">{inline(t, c)}</td></tr>'
                           for i, t in enumerate(lines, 1))
            parts.append(f'<table cellspacing="0" cellpadding="0" style="margin:0 0 8px 0">{rows}</table>')
        elif kind == "tip":
            parts.append(f'<table width="100%" cellspacing="0" cellpadding="12" bgcolor="{c["tip"]}" '
                         f'style="margin:4px 0 14px 0;border:1px solid {c["tip_line"]}">'
                         f'<tr><td style="color:{c["text2"]}">{inline(lines[0], c)}</td></tr></table>')
        first = False
    return "".join(parts)


def links(md: str) -> list[str]:
    """Every link target in a page (tests check that each leads somewhere)."""
    return [m.group(4) for m in _INLINE.finditer(md) if m.group(4)]
