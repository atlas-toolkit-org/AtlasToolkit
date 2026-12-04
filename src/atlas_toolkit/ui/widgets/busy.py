"""
A busy card painted over a view while work it waits for runs in the background (loading a big model, say): a turning
arc in the accent colour, a title, and a detail line (the file, its size, the seconds so far). Painted, not a widget,
so a canvas that draws itself (the Aim view) can show it in its own paintEvent; Spinner drives the turning.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen

from ..theme import mono, qcolor, sans

CARD_W, CARD_H = 340, 92
TURN_S = 1.1                       # one turn of the arc, in seconds


class Spinner(QObject):
    """Repaints a widget about 30 times a second while it runs, and says how long it has run."""

    def __init__(self, widget):
        super().__init__(widget)
        self.widget = widget
        self.t0 = 0.0
        self.timer = QTimer(self, interval=33, timeout=widget.update)

    def start(self) -> None:
        self.t0 = time.monotonic()
        self.timer.start()

    def stop(self) -> None:
        self.timer.stop()

    def running(self) -> bool:
        return self.timer.isActive()

    def elapsed(self) -> float:
        return time.monotonic() - self.t0 if self.t0 else 0.0

    def phase(self) -> float:
        """0..1 round the turn."""
        return (self.elapsed() / TURN_S) % 1.0


def paint_busy(qp: QPainter, area: QRectF, theme, title: str, detail: str = "", phase: float = 0.0) -> QRectF:
    """The card, centred in `area` (narrower when the area is): returns where it went."""
    w = min(CARD_W, max(area.width() - 24, 160))
    card = QRectF(area.center().x() - w / 2, area.center().y() - CARD_H / 2, w, CARD_H)
    qp.save()
    qp.setRenderHint(QPainter.Antialiasing)
    shadow = QColor(0, 0, 0, 60 if theme.dark else 28)
    qp.setPen(Qt.NoPen)
    qp.setBrush(shadow)
    qp.drawRoundedRect(card.translated(0, 3), 14, 14)
    fill = qcolor(theme["bg-2"])
    fill.setAlphaF(0.97)
    qp.setBrush(fill)
    qp.setPen(QPen(qcolor(theme["accent"]), 1.2))
    qp.drawRoundedRect(card, 14, 14)
    # the spinner: a faint ring and an accent arc going round it
    r = 15.0
    c = QPointF(card.left() + 24 + r, card.center().y())
    ring = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
    track = qcolor(theme["line-2"])
    qp.setPen(QPen(track, 3.0))
    qp.setBrush(Qt.NoBrush)
    qp.drawEllipse(ring)
    arc = QPen(qcolor(theme["accent"]), 3.0)
    arc.setCapStyle(Qt.RoundCap)
    qp.setPen(arc)
    qp.drawArc(ring, int(-phase * 360 * 16), 110 * 16)
    # the words
    x = c.x() + r + 18
    room = card.right() - 18 - x
    qp.setPen(qcolor(theme["text"]))
    qp.setFont(sans(14, 600))
    fm = qp.fontMetrics()
    y = card.center().y() - (4 if detail else -fm.ascent() / 2 + 2)
    qp.drawText(QPointF(x, y), fm.elidedText(title, Qt.ElideRight, int(room)))
    if detail:
        qp.setPen(qcolor(theme["text-3"]))
        qp.setFont(mono(11))
        fm = qp.fontMetrics()
        qp.drawText(QPointF(x, y + 21), fm.elidedText(detail, Qt.ElideMiddle, int(room)))
    qp.restore()
    return card
