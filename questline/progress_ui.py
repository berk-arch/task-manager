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
                               QWidget, QToolTip, QGridLayout, QComboBox)

from . import progress as P
from . import progress_tracks as T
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
        self.setMinimumHeight(130 if what in ("closed", "track") else 90)
        self.data = None
        self.hover = -1

    def set_data(self, data):
        self.data = data
        self.update()

    # ---- where things are
    def plot_rect(self):
        bottom = 22 if self.what in ("closed", "track") else 8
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


COLOURS = {"teal": TEAL, "blue": BLUE, "red": RED, "amber": AMBER, "side": SIDE, "muted": MUTED}
ROW_H = 20              # one row of a sideways bar chart
ROW_MIN = 15            # ... at the smallest


class TrackChart(Chart):
    """The v0.25.1 chart under the three others: draws the track picked with "Show:"
    (see progress_tracks.track for the four kinds of picture)."""

    def __init__(self, page):
        super().__init__(page, "track")
        self.spec = None

    def set_spec(self, spec, data):
        self.spec, self.data = spec, data
        self.update()

    def colour(self, key):
        return QColor(COLOURS.get(key, key))

    def plot_rect(self):
        if self.spec and self.spec["type"] == "line":
            return QRectF(44, 8, max(10, self.width() - 54), max(10, self.height() - 8 - 22))
        return super().plot_rect()

    def scale(self):
        s = self.spec
        if s["type"] == "line":
            return s["lo"], s["hi"]
        if s.get("unit") == "%":
            return 0, 100
        top = max([v for _n, _c, vals in s["series"] for v in vals if v is not None] + [1])
        step = 1 if top <= 5 else 2 if top <= 10 else 5 if top <= 25 else 10
        hi = -(-top // step) * step
        return 0, hi + step if hi % 2 else hi

    def paintEvent(self, _ev):
        if not self.spec or not self.data:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        f = QFont(self.font())
        f.setPointSizeF(8.5)
        p.setFont(f)
        kind = self.spec["type"]
        if kind == "hbars":
            self.paint_hbars(p, QFontMetrics(f))
        elif kind == "big":
            self.paint_big(p)
        else:
            self.paint_axis(p)
            if self.hover >= 0:
                p.fillRect(self.slot(self.hover), QColor(255, 255, 255, 14))
            if kind == "bars":
                self.paint_series(p, QFontMetrics(f))
            else:
                self.paint_times(p)
                self.paint_labels(p, QFontMetrics(f))
        p.end()

    def paint_axis(self, p):
        r = self.plot_rect()
        lo, hi = self.scale()
        if self.spec["type"] == "line":
            ticks = range(lo, hi + 1, 60)
        else:
            ticks = (lo, (lo + hi) / 2, hi)
        for t in ticks:
            y = self.y_of(t)
            p.setPen(QPen(QColor(BORDER), 1, Qt.PenStyle.DotLine if t != lo else Qt.PenStyle.SolidLine))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(QColor(MUTED))
            if self.spec["type"] == "line":
                txt = "%02d:00" % (t // 60)
            else:
                txt = (("%d" % t) if t == int(t) else ("%.1f" % t)) + self.spec.get("unit", "")
            p.drawText(QRectF(0, y - 8, r.left() - 6, 16),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, txt)

    def paint_series(self, p, fm):
        """One bar per slot, or two side by side (opened / closed, on time / late)."""
        series = self.spec["series"]
        r = self.plot_rect()
        for i, b in enumerate(self.data["bars"]):
            s = self.slot(i)
            w = min(28.0, s.width() * 0.6) / len(series)
            x0 = s.center().x() - w * len(series) / 2
            for j, (_name, key, vals) in enumerate(series):
                v = vals[i]
                if v == 0 and self.spec.get("unit") == "%":     # a list, none done: a stub,
                    p.setPen(Qt.PenStyle.NoPen)                 # unlike a day with no list
                    p.setBrush(QColor(MUTED))
                    p.drawRect(QRectF(x0 + j * w + 1, r.bottom() - 2, w - 2, 2))
                if not v:
                    continue
                y = self.y_of(v)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(self.colour(key))
                p.drawRoundedRect(QRectF(x0 + j * w + 1, y, w - 2, r.bottom() - y), 2, 2)
        self.paint_labels(p, fm)
        if len(series) > 1:                                     # the key, top right
            x = r.right()
            for name, key, _v in reversed(series):
                tw = fm.horizontalAdvance(name)
                x -= tw
                p.setPen(QColor(MUTED))
                p.drawText(QPointF(x, r.top() + 9), name)
                x -= 14
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(self.colour(key))
                p.drawRoundedRect(QRectF(x, r.top() + 1, 10, 10), 2, 2)
                x -= 12

    def paint_labels(self, p, fm):
        bars, r = self.data["bars"], self.plot_rect()
        widest = max(fm.horizontalAdvance(b["label"]) for b in bars) + 6
        every = 1
        while widest * len(bars) / every > r.width() and every < len(bars):
            every += 1
        for i, b in enumerate(bars):
            if (len(bars) - 1 - i) % every == 0:
                s = self.slot(i)
                p.setPen(QColor(AMBER if b["now"] else MUTED))
                p.drawText(QRectF(s.left() - 20, r.bottom() + 4, s.width() + 40, 16),
                           Qt.AlignmentFlag.AlignHCenter, b["label"])

    def paint_times(self, p):
        """Arrival time as a line with dots; an amber mark on top for overtime."""
        s, r = self.spec, self.plot_rect()
        pts = [None if v is None else QPointF(self.slot(i).center().x(), self.y_of(v))
               for i, v in enumerate(s["values"])]
        p.setPen(QPen(QColor(TEAL), 2))
        path, open_ = QPainterPath(), False
        for pt in pts:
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
                p.setBrush(QColor(TEAL))
                p.drawEllipse(pt, 4, 4)
            if s["marks"][i]:
                c = self.slot(i).center().x()
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(AMBER))
                p.drawRoundedRect(QRectF(c - 7, r.top(), 14, 4), 2, 2)

    def y_of(self, v):
        lo, hi = self.scale()
        r = self.plot_rect()
        if self.spec["type"] == "line":                         # earlier arrival higher up
            return r.top() + (v - lo) / (hi - lo) * r.height()
        return r.bottom() - (v - lo) / (hi - lo) * r.height()

    def paint_hbars(self, p, fm):
        """Sideways bars: chapters, categories, weekdays. Rows that don't fit: "+N more"."""
        rows = self.spec["rows"]
        if not rows:
            return
        row_h = self.row_h()
        fit = max(1, int((self.height() - 8) / row_h + 0.01))     # 7 rows of 18.1 px: 7
        shown = rows if len(rows) <= fit else rows[:fit - 1]
        name_w = min(170, max(fm.horizontalAdvance(r[0]) for r in shown) + 12)
        top = max(r[1] for r in rows) or 1
        width = self.width() - name_w - 50
        for i, (label, value, key) in enumerate(shown):
            y = 4 + i * row_h
            if i == self.hover:
                p.fillRect(QRectF(0, y, self.width(), row_h), QColor(255, 255, 255, 14))
            p.setPen(QColor(TEXT))
            p.drawText(QRectF(0, y, name_w - 8, row_h), Qt.AlignmentFlag.AlignRight
                       | Qt.AlignmentFlag.AlignVCenter, fm.elidedText(label, Qt.TextElideMode.ElideRight,
                                                                      name_w - 8))
            w = max(2.0, width * value / top) if value else 0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self.colour(key))
            p.drawRoundedRect(QRectF(name_w, y + row_h * 0.2, w, row_h * 0.6), 3, 3)
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(name_w + w + 6, y, 44, row_h), Qt.AlignmentFlag.AlignVCenter, str(value))
        if len(shown) < len(rows):
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(name_w, 4 + len(shown) * row_h, 200, row_h), Qt.AlignmentFlag.AlignVCenter,
                       "+ %d more" % (len(rows) - len(shown)))

    def row_h(self):
        """Rows shrink (down to ROW_MIN) so a short list, like the 7 weekdays, always fits."""
        n = max(1, len(self.spec["rows"]))
        return max(ROW_MIN, min(ROW_H, (self.height() - 8) / n))

    def paint_big(self, p):
        items = self.spec["items"]
        w = self.width() / len(items)
        for i, (big, small) in enumerate(items):
            box = QRectF(i * w, 0, w, self.height())
            f = QFont(self.font())
            f.setPointSizeF(22)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(AMBER if i == 0 else TEXT))
            p.drawText(box.adjusted(0, 0, 0, -24), Qt.AlignmentFlag.AlignCenter, big)
            f.setPointSizeF(9)
            f.setBold(False)
            p.setFont(f)
            p.setPen(QColor(MUTED))
            p.drawText(box.adjusted(0, self.height() / 2 + 8, 0, 0), Qt.AlignmentFlag.AlignHCenter, small)

    # ---- hover
    def mouseMoveEvent(self, ev):
        if not self.spec or self.spec["type"] == "big":
            return
        if self.spec["type"] == "hbars":
            i = int((ev.position().y() - 4) // self.row_h())
            rows = self.spec["rows"]
            i = i if 0 <= i < len(rows) else -1
            if i != self.hover:
                self.hover = i
                self.update()
            if i >= 0:
                QToolTip.showText(ev.globalPosition().toPoint(), "%s: %d" % rows[i][:2], self)
            else:
                QToolTip.hideText()
            return
        super().mouseMoveEvent(ev)

    def tip(self, b):
        return self.spec["tips"][self.data["bars"].index(b)]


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
        self.data = None
        self._log = (None, ({}, {}))              # ((mtime, size), (answers, days)): read once per change
        self.setWindowTitle("Questline - Progress page")
        self.setStyleSheet(
            "QDialog{background:%s;}"
            "QFrame#progressCard, QFrame#progressBox{background:%s; border:1px solid %s;"
            " border-radius:8px;}"
            "QLabel#progressBig{color:%s; font-size:20px; font-weight:700;}"
            "QLabel#progressHead{color:%s; font-weight:700;}"
            "QLabel#progressRange{color:%s; font-weight:700; padding:0 6px;}"
            % (PANEL, CARD, BORDER, TEXT, TEXT, TEXT))
        self.resize(760, 860)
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
                                     ("feel", "Feeling  ·  1 Stressed … 4 Good", 2),
                                     ("track", "Show:", 3)):
            box = QFrame()
            box.setObjectName("progressBox")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(10, 8, 10, 6)
            bl.setSpacing(4)
            hl = QHBoxLayout()
            head = QLabel(title)
            head.setObjectName("progressHead")
            hl.addWidget(head)
            if what == "track":             # v0.25.1: one more chart, its track picked here
                self.chooser = QComboBox()
                for key, name in T.TRACKS:
                    self.chooser.addItem(name, key)
                self.chooser.setToolTip("Track chooser\nPick what this chart shows; "
                                        "the tabs and arrows move it with the others")
                pick = self.main.settings.get("progress_track")
                self.chooser.setCurrentIndex(max(0, T.TRACK_KEYS.index(pick)
                                                 if pick in T.TRACK_KEYS else 0))
                self.chooser.currentIndexChanged.connect(self.set_track)
                hl.addWidget(self.chooser)
            hl.addStretch(1)
            self.heads[what] = QLabel("")
            self.heads[what].setObjectName("muted")
            hl.addWidget(self.heads[what])
            bl.addLayout(hl)
            self.charts[what] = TrackChart(self) if what == "track" else Chart(self, what)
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
    def read_log(self):
        """The day log, read again only when the file changed: (answers, days), see
        progress.parse_log and progress_tracks.parse_days."""
        path = self.main.log_file
        try:
            st = os.stat(path)
            key = (st.st_mtime, st.st_size)
        except OSError:
            key = None
        if key != self._log[0]:
            text = ""
            if key:
                try:
                    with open(path, "r", encoding="utf-8-sig") as f:
                        text = f.read()
                except (OSError, UnicodeDecodeError):
                    pass
            self._log = (key, (P.parse_log(text), T.parse_days(text)))
        return self._log[1]

    def answers(self):
        return self.read_log()[0]

    def set_track(self, _i=None):
        self.main.settings.set("progress_track", self.chooser.currentData())
        self.refresh_track()

    def refresh_track(self):
        """Only the chosen track is worked out (the others cost nothing)."""
        d = self.data
        if d is None:                   # not opened yet
            return
        name = self.chooser.currentData()
        spec = T.track(name, self.kind, [b["start"] for b in d["bars"]], self.today(),
                       self.main.store, self.read_log()[1], [b["tip"] for b in d["bars"]])
        self.heads["track"].setText(spec["head"])
        self.charts["track"].set_spec(spec, d)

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
        for what in ("closed", "prod", "feel"):
            self.charts[what].set_data(d)
        self.refresh_track()
