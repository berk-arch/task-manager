"""The Progress page (v0.25, Ctrl+P): quests closed, productivity and feeling over time.

Its own window, not modal. Daily / Weekly / Monthly / Yearly tabs and ‹ › arrows move every
chart together. The charts are painted by hand (no extra library). The numbers are worked out
in progress.py, only while this window is open: when it opens, comes back to the front, or
the tab / page changes."""
import datetime
import os

from PySide6.QtCore import Qt, QRectF, QPointF, QEvent
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QPainterPath, QFontMetrics
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
                               QWidget, QToolTip, QGridLayout)

from . import progress as P
from .endday import MOODS
from .theme import PANEL, CARD, BORDER, TEXT, MUTED, TEAL, AMBER, BLUE, SIDE, RED

PROD_NAMES = [label for _k, _e, label in MOODS]         # 1 Very slow ... 5 Very productive


def _name(names, value):
    """'Steady (3 of 5)' for a day, 'Steady (3.4 of 5)' for an average."""
    i = max(0, min(len(names) - 1, round(value) - 1))
    num = ("%d" % value) if value == int(value) else ("%.1f" % value)
    return "%s (%s of %d)" % (names[i], num, len(names))


class Chart(QWidget):
    """One chart: bars ("closed") or a line with dots ("prod", "feel"), one slot per period."""

    def __init__(self, page, what):
        super().__init__()
        self.page, self.what = page, what
        self.setMouseTracking(True)
        self.setMinimumHeight(150 if what == "closed" else 110)
        self.data = None
        self.hover = -1

    def set_data(self, data):
        self.data = data
        self.update()

    # ---- where things are
    def plot_rect(self):
        bottom = 22 if self.what == "closed" else 8
        return QRectF(36, 8, max(10, self.width() - 46), max(10, self.height() - 8 - bottom))

    def slot(self, i):
        r = self.plot_rect()
        w = r.width() / len(self.data["bars"])
        return QRectF(r.left() + i * w, r.top(), w, r.height())

    def scale(self):
        """(lowest, highest) value on the y axis."""
        if self.what == "closed":
            top = max(1, self.data["top"])
            step = 1 if top <= 5 else 2 if top <= 10 else 5 if top <= 25 else 10
            hi = -(-top // step) * step
            return 0, hi + step if hi % 2 else hi          # even: the middle line is a whole number
        return 1, (5 if self.what == "prod" else 4)

    def y_of(self, v):
        lo, hi = self.scale()
        r = self.plot_rect()
        return r.bottom() - (v - lo) / (hi - lo) * r.height()

    def value(self, b):
        return b["closed"] if self.what == "closed" else b[self.what]

    # ---- painting
    def paintEvent(self, _ev):
        if not self.data:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        f = QFont(self.font())
        f.setPointSizeF(8.5)
        p.setFont(f)
        fm = QFontMetrics(f)
        r = self.plot_rect()
        lo, hi = self.scale()
        ticks = (lo, (lo + hi) / 2, hi) if self.what == "closed" else range(lo, hi + 1)
        for t in ticks:                                         # grid lines and their numbers
            y = self.y_of(t)
            p.setPen(QPen(QColor(BORDER), 1, Qt.PenStyle.DotLine if t != lo else Qt.PenStyle.SolidLine))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(QColor(MUTED))
            txt = ("%d" % t) if t == int(t) else ("%.1f" % t)
            p.drawText(QRectF(0, y - 8, r.left() - 6, 16),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, txt)
        bars = self.data["bars"]
        if self.hover >= 0:
            p.fillRect(self.slot(self.hover), QColor(255, 255, 255, 14))
        if self.what == "closed":
            self.paint_bars(p, bars, fm)
        else:
            self.paint_line(p, bars)
        p.end()

    def paint_bars(self, p, bars, fm):
        r = self.plot_rect()
        widest = max(fm.horizontalAdvance(b["label"]) for b in bars) + 6
        every = 1
        while widest * len(bars) / every > r.width() and every < len(bars):
            every += 1                                          # too tight: label every 2nd...
        for i, b in enumerate(bars):
            s = self.slot(i)
            if not b["future"] and b["closed"]:
                w = min(28.0, s.width() * 0.6)
                y = self.y_of(b["closed"])
                bar = QRectF(s.center().x() - w / 2, y, w, r.bottom() - y)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(AMBER if b["now"] else TEAL))
                p.drawRoundedRect(bar, 3, 3)
            if (len(bars) - 1 - i) % every == 0:                # always label the newest
                p.setPen(QColor(AMBER if b["now"] else MUTED))
                p.drawText(QRectF(s.left() - 20, r.bottom() + 4, s.width() + 40, 16),
                           Qt.AlignmentFlag.AlignHCenter, b["label"])

    def paint_line(self, p, bars):
        color = QColor(BLUE if self.what == "prod" else SIDE)
        pts = [None if b[self.what] is None else QPointF(self.slot(i).center().x(), self.y_of(b[self.what]))
               for i, b in enumerate(bars)]
        p.setPen(QPen(color, 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        path, open_ = QPainterPath(), False
        for pt in pts:                                          # a day with no answer is a gap
            if pt is None:
                open_ = False
            elif open_:
                path.lineTo(pt)
            else:
                path.moveTo(pt)
                open_ = True
        p.drawPath(path)
        for i, pt in enumerate(pts):
            if pt is not None:
                p.setPen(QPen(QColor(PANEL), 2))
                p.setBrush(QColor(AMBER) if bars[i]["now"] else color)
                p.drawEllipse(pt, 4.5, 4.5)

    # ---- hover: the date and the number
    def mouseMoveEvent(self, ev):
        if not self.data:
            return
        r = self.plot_rect()
        x = ev.position().x()
        i = int((x - r.left()) / r.width() * len(self.data["bars"])) if r.left() <= x <= r.right() else -1
        if i != self.hover:
            self.hover = i
            self.update()
        if i < 0 or self.data["bars"][i]["future"]:
            QToolTip.hideText()
            return
        QToolTip.showText(ev.globalPosition().toPoint(), self.tip(self.data["bars"][i]), self)

    def leaveEvent(self, _ev):
        self.hover = -1
        self.update()

    def tip(self, b):
        if self.what == "closed":
            n = b["closed"]
            return "%s\n%d quest%s closed" % (b["tip"], n, "" if n == 1 else "s")
        v = b[self.what]
        names = PROD_NAMES if self.what == "prod" else P.FEEL_NAMES
        return "%s\n%s" % (b["tip"], _name(names, v) if v is not None else "No answer")


class Card(QFrame):
    """A summary card: a small heading, a big value, a muted line under it."""

    def __init__(self, title, tip):
        super().__init__()
        self.setObjectName("progressCard")
        self.setToolTip(tip)
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 8, 12, 8)
        v.setSpacing(2)
        head = QLabel(title.upper())
        head.setObjectName("h")
        self.big = QLabel("")
        self.big.setObjectName("progressBig")
        self.small = QLabel("")
        self.small.setObjectName("muted")
        for w in (head, self.big, self.small):
            v.addWidget(w)

    def set(self, big, small=""):
        self.big.setText(big)
        self.small.setText(small)


class ProgressWindow(QDialog):
    """Not modal: the map stays usable while it is open."""

    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.kind = "day"
        self.today = datetime.date.today          # tests replace it
        self.end = self.today()
        self._log = (None, {})                    # ((mtime, size), answers): read once per change
        self.setWindowTitle("Questline - Progress page")
        self.setStyleSheet(
            "QDialog{background:%s;}"
            "QFrame#progressCard, QFrame#progressBox{background:%s; border:1px solid %s;"
            " border-radius:8px;}"
            "QLabel#progressBig{color:%s; font-size:20px; font-weight:700;}"
            "QLabel#progressHead{color:%s; font-weight:700;}"
            "QLabel#progressRange{color:%s; font-weight:700; padding:0 6px;}"
            % (PANEL, CARD, BORDER, TEXT, TEXT, TEXT))
        self.resize(760, 680)
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 14)
        v.setSpacing(10)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.tabs = {}
        for k in P.KINDS:
            b = QPushButton(P.TAB_NAMES[k])
            b.setObjectName("miniTab")
            b.setCheckable(True)
            b.setMinimumWidth(78)
            b.setToolTip("One bar per %s" % k)
            b.clicked.connect(lambda _c=False, k=k: self.set_kind(k))
            self.tabs[k] = b
            bar.addWidget(b)
        bar.addStretch(1)
        self.btn_prev = QPushButton("‹")
        self.btn_prev.setToolTip("Earlier  (Left arrow)")
        self.btn_prev.clicked.connect(lambda: self.step(-1))
        self.range = QLabel("")
        self.range.setObjectName("progressRange")
        self.btn_next = QPushButton("›")
        self.btn_next.setToolTip("Later  (Right arrow)")
        self.btn_next.clicked.connect(lambda: self.step(1))
        self.btn_today = QPushButton("Today")
        self.btn_today.setToolTip("Back to today  (Home)")
        self.btn_today.clicked.connect(self.go_today)
        for b in (self.btn_prev, self.btn_next):
            b.setObjectName("calNav")
            b.setFixedWidth(34)
            b.setStyleSheet("font-size:18px; padding:0 0 3px 0;")
        for w in (self.btn_prev, self.range, self.btn_next, self.btn_today):
            bar.addWidget(w)
        v.addLayout(bar)

        cards = QGridLayout()
        cards.setSpacing(8)
        self.c_closed = Card("Quests closed", "Quests finished in the dates shown, and the "
                             "difference with the same length of time just before")
        self.c_prod = Card("Productivity", "The average of your end-of-day answers "
                           "(1 Very slow ... 5 Very productive)")
        self.c_feel = Card("Feeling", "The feeling you picked most often at the end of the day")
        self.c_days = Card("Days answered", "Days with an end-of-day answer in the dates shown")
        for i, c in enumerate((self.c_closed, self.c_prod, self.c_feel, self.c_days)):
            cards.addWidget(c, 0, i)
        v.addLayout(cards)

        self.charts = {}
        self.heads = {}
        for what, title, stretch in (("closed", "Quests closed", 3),
                                     ("prod", "Productivity  ·  1 Very slow … 5 Very productive", 2),
                                     ("feel", "Feeling  ·  1 Stressed … 4 Good", 2)):
            box = QFrame()
            box.setObjectName("progressBox")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(10, 8, 10, 6)
            bl.setSpacing(4)
            hl = QHBoxLayout()
            head = QLabel(title)
            head.setObjectName("progressHead")
            hl.addWidget(head)
            hl.addStretch(1)
            self.heads[what] = QLabel("")
            self.heads[what].setObjectName("muted")
            hl.addWidget(self.heads[what])
            bl.addLayout(hl)
            self.charts[what] = Chart(self, what)
            bl.addWidget(self.charts[what], 1)
            v.addWidget(box, stretch)
        self.set_kind("day", refresh=False)

    # ---- opening and moving around
    def open(self):
        """Show (or bring back) the window at today, worked out fresh."""
        self.end = self.today()
        self.refresh()
        self.show()
        self.raise_()
        self.activateWindow()

    def set_kind(self, kind, refresh=True):
        self.kind = kind
        for k, b in self.tabs.items():
            b.setChecked(k == kind)
        if refresh:
            self.refresh()

    def step(self, n):
        """Move a whole page (14 days, 12 weeks, 12 months or 5 years); never past today."""
        end = P.shift(self.kind, self.end, n * P.SPAN[self.kind])
        self.end = min(end, self.today())
        self.refresh()

    def go_today(self):
        self.end = self.today()
        self.refresh()

    def keyPressEvent(self, ev):
        k = ev.key()
        if k == Qt.Key.Key_Left:
            self.step(-1)
        elif k == Qt.Key.Key_Right and self.btn_next.isEnabled():
            self.step(1)
        elif k == Qt.Key.Key_Home:
            self.go_today()
        else:
            super().keyPressEvent(ev)

    def changeEvent(self, ev):
        """Coming back to the front: the numbers may have changed meanwhile."""
        super().changeEvent(ev)
        if ev.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and self.isVisible():
            self.refresh()

    # ---- the numbers
    def answers(self):
        """The day log's answers, read again only when the file changed."""
        path = self.main.log_file
        try:
            st = os.stat(path)
            key = (st.st_mtime, st.st_size)
        except OSError:
            key = None
        if key != self._log[0]:
            self._log = (key, P.read_log(path) if key else {})
        return self._log[1]

    def refresh(self):
        today = self.today()
        self.data = P.compute(self.kind, self.end, P.closed_days(self.main.store.quests),
                              self.answers(), today)
        d = self.data
        self.range.setText(P.range_text(self.kind, d["first"], d["last"]))
        self.btn_next.setEnabled(d["has_next"])
        self.btn_today.setEnabled(d["has_next"])
        diff = d["total"] - d["before"]
        self.c_closed.set(str(d["total"]), ("▲ %d" % diff if diff > 0 else "▼ %d" % -diff if diff < 0
                                            else "same") + " vs before")
        self.c_prod.set("%.1f" % d["prod"] if d["prod"] is not None else "–",
                        _name(PROD_NAMES, d["prod"]).split(" (")[0] if d["prod"] is not None
                        else "no answers yet")
        self.c_feel.set(d["feel"] or "–", "most often" if d["feel"] else "no answers yet")
        self.c_days.set(str(d["answered"]), "end-of-day answers")
        self.c_closed.small.setStyleSheet("color:%s;" % (TEAL if diff > 0 else RED if diff < 0 else MUTED))
        avg = d["average"]
        self.heads["closed"].setText("Top: %d   Average: %s" % (d["top"], ("%d" % avg) if avg == int(avg)
                                                               else "%.1f" % avg))
        unit = {"day": "", "week": "weekly average", "month": "monthly average", "year": "yearly average"}
        for what in ("prod", "feel"):
            self.heads[what].setText(unit[self.kind])
        for c in self.charts.values():
            c.set_data(d)
