"""Easter eggs (v0.22): the small windows and the "Chapter cleared!" banner.

Nothing here is modal, nothing takes long, and Calm mode turns the moving parts off.
The rules (when each one shows) are in eggs.py; the card shimmer is painted by the card
itself (QuestNode.paint calls shine_band below)."""
import math
import random

from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import QColor, QPainter, QFont, QPen, QPainterPath, QLinearGradient
from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QWidget

from .eggs import CLEARED_LINE
from .endday import is_arabic
from .theme import AMBER, TEAL, BLUE, SIDE, RED, PANEL, TEXT

CONFETTI_COLOURS = (AMBER, TEAL, BLUE, SIDE, RED, "#f7e27a")
CELEBRATE_MS = 2000
FRAME_MS = 33               # about 30 frames a second, only while the confetti falls


class NoteWindow(QDialog):
    """A small window with a line in Turkish and its Arabic version, and one Close button.
    Not modal: it never takes the keyboard away from the main window."""

    def __init__(self, lines, title="Questline", parent=None):
        super().__init__(parent, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.setObjectName("eggNote")
        self.setWindowTitle(title)
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        v = QVBoxLayout(self)
        v.setContentsMargins(26, 22, 26, 18)
        v.setSpacing(12)
        self.labels = []
        for text in lines:
            lab = QLabel(text)
            lab.setWordWrap(True)
            lab.setObjectName("eggLine")
            if is_arabic(text):             # Arabic reads right to left
                lab.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute)
                lab.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            v.addWidget(lab)
            self.labels.append(lab)
        row = QHBoxLayout()
        row.addStretch(1)
        ok = QPushButton("Close")
        ok.setObjectName("primary")
        ok.setDefault(True)
        ok.clicked.connect(self.close)
        row.addWidget(ok)
        v.addLayout(row)
        self.resize(440, 0)


class Celebration(QWidget):
    """"Chapter cleared!" over the map for 2 seconds, with a little confetti (no confetti in
    Calm mode). Clicks go straight through it to the map."""

    def __init__(self, host, chapter, calm, rng=None):
        super().__init__(host)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.chapter = chapter
        self.calm = calm
        self.t = 0.0                # 0 .. 1 over CELEBRATE_MS
        self.setGeometry(host.rect())
        rng = rng or random.Random()
        w, h = max(self.width(), 200), max(self.height(), 200)
        self.bits = [] if calm else [
            (rng.uniform(0, w), rng.uniform(-h * 0.5, 0), rng.uniform(0.35, 0.75) * h,
             rng.uniform(-40, 40), rng.uniform(0, math.tau), rng.choice(CONFETTI_COLOURS))
            for _ in range(36)]
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.timer.start(FRAME_MS if not calm else CELEBRATE_MS)
        self.show()
        self.raise_()

    def step(self):
        self.t += (FRAME_MS / CELEBRATE_MS) if not self.calm else 1.0
        if self.t >= 1.0:
            self.timer.stop()
            self.close()
            return
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fade = 1.0 if self.t < 0.75 else max(0.0, (1.0 - self.t) / 0.25)
        for x, y0, fall, drift, spin, col in self.bits:
            c = QColor(col)
            c.setAlphaF(0.9 * fade)
            p.save()
            p.translate(x + drift * self.t, y0 + fall * self.t * 2)
            p.rotate(math.degrees(spin + self.t * 9))
            p.fillRect(QRectF(-4, -2, 8, 4), c)
            p.restore()
        f = QFont(self.font())
        f.setPointSizeF(20)
        f.setBold(True)
        p.setFont(f)
        text = "%s  %s" % (CLEARED_LINE, self.chapter) if self.chapter else CLEARED_LINE
        fm = p.fontMetrics()
        bw = fm.horizontalAdvance(text) + 56
        box = QRectF((self.width() - bw) / 2, self.height() * 0.18, bw, fm.height() + 26)
        bg = QColor(PANEL)
        bg.setAlphaF(0.92 * fade)
        edge = QColor(AMBER)
        edge.setAlphaF(fade)
        p.setPen(QPen(edge, 2))
        p.setBrush(bg)
        p.drawRoundedRect(box, 14, 14)
        txt = QColor(TEXT)
        txt.setAlphaF(fade)
        p.setPen(txt)
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        p.end()


def shine_band(p, rect, shine, radius=10):
    """The golden shimmer on a card: a glow around it and a light band sweeping across.
    `shine` goes from 1 (start) to 0 (end)."""
    k = 1.0 - shine
    glow = QColor("#f7d36a")
    glow.setAlphaF(0.75 * math.sin(math.pi * k))
    p.save()
    p.setPen(QPen(glow, 5))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(rect, radius, radius)
    x = rect.left() - 40 + (rect.width() + 80) * k
    band = QColor("#fff4c2")
    band.setAlphaF(0.35 * math.sin(math.pi * k))
    clip = QPainterPath()
    clip.addRoundedRect(rect, radius, radius)
    p.setClipPath(clip)
    g = QLinearGradient(QPointF(x - 30, rect.top()), QPointF(x + 30, rect.bottom()))
    clear = QColor(band)
    clear.setAlphaF(0.0)
    g.setColorAt(0.0, clear)
    g.setColorAt(0.5, band)
    g.setColorAt(1.0, clear)
    p.fillRect(rect, g)
    p.restore()
