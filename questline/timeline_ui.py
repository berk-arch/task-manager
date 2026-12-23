"""The milestone timeline (v0.27): one date line with a diamond for every milestone.

It takes the map's place in the main window (📅 menu or Ctrl+L). Nothing is worked out while
it is hidden. The window does the actions (select, open, menu): see window_calendar.py. The
dates and label rows are worked out in timeline.py (no Qt)."""
import os

from PySide6.QtCore import Qt, QRectF, QPointF, QEvent, QSize
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QFontMetricsF, QImage
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
                               QListWidget, QListWidgetItem, QToolTip, QFrame, QFileDialog)

from . import timeline as T
from .map_items import diamond
from .theme import BG, CARD, BORDER, TEXT, MUTED, TEAL, AMBER, RED, EDGE, LOW_MARK, FAINT

COLOR = {"done": TEAL, "overdue": RED, "soon": AMBER, "later": LOW_MARK}
LEGEND = [("done", "Done"), ("overdue", "Overdue"), ("soon", "Due soon"), ("later", "Later"),
          ("locked", "Locked (dashed)")]
ROW_H = 38              # one label row: title + date
FIRST = 34              # from the date line to the middle of the first row above it
UNDER = 22              # extra room below the line for the date marks
TAG_Y = 28              # the "Today" tag, under the legend
TOP = 48                # labels start below both
R = 7                   # half a diamond
LABEL_W = 200           # longer titles end in ...


def font(size, bold=False):
    f = QFont("Segoe UI")
    f.setPointSizeF(size)
    f.setBold(bold)
    return f


class Chart(QWidget):
    """The painted line. Wheel zooms, dragging moves along it."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.items, self.range = [], None
        self.spots = []                 # [(item, centre, label rect or None)] as last painted
        self.press = self.press_range = None
        self.dragged = False
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(320, 220)

    # ---- where things are
    @staticmethod
    def ends(width):
        """Left and right end of the line (room for the last label on the right)."""
        return 24.0, max(120.0, width - min(170.0, width * 0.25))

    def x_of(self, day, width=None):
        a, b = self.ends(width or self.width())
        lo, hi = self.range
        return a + (day - lo) / (hi - lo) * (b - a)

    def day_at(self, x):
        a, b = self.ends(self.width())
        lo, hi = self.range
        return lo + (x - a) / (b - a) * (hi - lo)

    def arrange(self, w, h):
        """[(item, centre of its diamond, label rect or None)] for a picture of this size."""
        a, b = self.ends(w)
        fm, fs = QFontMetricsF(font(9, True)), QFontMetricsF(font(8))
        shown, spans = [], []
        for m in self.items:
            x = self.x_of(m["day"].toordinal(), w)
            if a - 1 <= x <= b + 1:
                tw = min(LABEL_W, max(fm.horizontalAdvance(m["title"]),
                                      fs.horizontalAdvance(m["sub"])) + 2)
                tw = min(tw, w - x - R - 8)
                shown.append((m, x, tw))
                spans.append((x - R - 4, x + R + 6 + tw + 8))
        y = self.axis(h)
        up = max(0, int((y - TOP - FIRST - ROW_H / 2) // ROW_H) + 1)
        down = max(0, int((h - y - UNDER - FIRST - ROW_H / 2) // ROW_H) + 1)
        out = []
        for (m, x, tw), spot in zip(shown, T.place(spans, up, down)):
            if spot is None:
                out.append((m, QPointF(x, y), None))
                continue
            side, row = spot
            cy = y + side * (FIRST + row * ROW_H) + (UNDER if side > 0 else 0)
            out.append((m, QPointF(x, cy), QRectF(x + R + 5, cy - 16, tw, 32)))
        return out

    @staticmethod
    def axis(h):
        return TOP + (h - TOP) * 0.5

    def item_at(self, pos):
        for m, c, box in reversed(self.spots):
            if (abs(pos.x() - c.x()) <= R + 4 and abs(pos.y() - c.y()) <= R + 4) or (
                    box is not None and box.contains(pos)):
                return m
        return None

    # ---- painting (the picture export uses the same code)
    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.spots = self.draw(p, self.width(), self.height(), self.page.selected())
        p.end()

    def draw(self, p, w, h, selected=None):
        p.fillRect(QRectF(0, 0, w, h), QColor(BG))
        if self.range is None:
            return []
        self.draw_legend(p)
        a, b = self.ends(w)
        y = self.axis(h)
        spots = self.arrange(w, h)
        today = self.page.now().date()
        # today: a thin line behind everything, its name at the top
        x = self.x_of(today.toordinal(), w)
        if a <= x <= b:
            p.setPen(QPen(QColor(EDGE), 1))
            p.drawLine(QPointF(x, TAG_Y + 14), QPointF(x, h - 6))
        for m, c, box in spots:                         # thin lines from the date to the label
            if box is not None:
                p.setPen(QPen(QColor(BORDER), 1))
                p.drawLine(QPointF(c.x(), y), c)
        p.setPen(QPen(QColor(MUTED), 2))
        p.drawLine(QPointF(a, y), QPointF(b, y))
        p.setFont(font(8))
        fm = QFontMetricsF(p.font())
        for d, text in T.ticks(self.range, b - a):
            tx = self.x_of(d, w)
            if not a <= tx <= b:
                continue
            p.setPen(QPen(QColor(MUTED), 1))
            p.drawLine(QPointF(tx, y), QPointF(tx, y + 5))
            r = QRectF(tx - fm.horizontalAdvance(text) / 2 - 2, y + 6,
                       fm.horizontalAdvance(text) + 4, 15)
            p.fillRect(r, QColor(BG))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)
        if a <= x <= b:
            p.setFont(font(8, True))
            text = "Today, " + T.date_text(today, today)
            tw = QFontMetricsF(p.font()).horizontalAdvance(text) + 14
            box = QRectF(min(max(x - tw / 2, 2), w - tw - 2), TAG_Y, tw, 17)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(TEXT))
            p.drawRoundedRect(box, 8, 8)
            p.setPen(QColor(BG))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(TEXT))
            p.drawEllipse(QPointF(x, y), 4, 4)
        for m, c, box in spots:
            self.draw_item(p, m, c, box, m["id"] == selected)
        hidden = sum(1 for _m, _c, box in spots if box is None)
        if hidden:
            p.setFont(font(8))
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(0, 6, w - 8, 16), Qt.AlignmentFlag.AlignRight,
                       "%d without room for a title: zoom in" % hidden)
        if not self.items:
            p.setFont(font(10))
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(20, y - 90, w - 40, 60), Qt.AlignmentFlag.AlignCenter,
                       "No milestones with a deadline here yet.\n"
                       "Tick “Milestone” in a quest's panel and give it a deadline.")
        return spots

    def draw_mark(self, p, c, state, locked, r=R):
        """Filled diamond; hollow with a dashed edge while locked."""
        col = QColor(COLOR[state])
        pen = QPen(col, 1.8)
        if locked:
            pen.setStyle(Qt.PenStyle.CustomDashLine)
            pen.setDashPattern([2, 1.4])
        p.setPen(QPen(QColor(BG), 4))                   # a gap around it, also over lines
        p.setBrush(QColor(BG))
        p.drawPath(diamond(c, r))
        p.setPen(pen)
        p.setBrush(QColor(BG) if locked else col)
        p.drawPath(diamond(c, r))

    def draw_item(self, p, m, c, box, selected):
        p.save()
        if not m["match"]:
            p.setOpacity(0.3)                           # the Highlight box, as on the map
        if box is not None:
            back = box.adjusted(-2, 0, 2, 0)
            p.setPen(QPen(QColor(AMBER), 1.2) if selected else Qt.PenStyle.NoPen)
            p.setBrush(QColor(CARD if selected else BG))
            p.drawRoundedRect(back, 5, 5)
            for f, col, text, dy in ((font(9, True), TEXT, m["title"], 0),
                                     (font(8), MUTED, m["sub"], 16)):
                p.setFont(f)
                p.setPen(QColor(col))
                p.drawText(QRectF(box.left() + 1, box.top() + dy, box.width(), 16),
                           Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                           QFontMetricsF(f).elidedText(text, Qt.TextElideMode.ElideRight, box.width()))
        self.draw_mark(p, c, m["state"], m["locked"])
        p.restore()

    def draw_legend(self, p):
        p.setFont(font(8))
        fm = QFontMetricsF(p.font())
        x = 16.0
        for state, text in LEGEND:
            self.draw_mark(p, QPointF(x, 14), "later" if state == "locked" else state,
                           state == "locked", 5)
            p.setPen(QColor(MUTED))
            tw = fm.horizontalAdvance(text)
            p.drawText(QRectF(x + 10, 5, tw + 4, 18), Qt.AlignmentFlag.AlignVCenter, text)
            x += tw + 30

    # ---- mouse
    def wheelEvent(self, ev):
        if self.range is not None and ev.angleDelta().y():
            self.page.zoom(0.8 ** (ev.angleDelta().y() / 120.0), self.day_at(ev.position().x()))
        ev.accept()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self.press, self.press_range, self.dragged = ev.position(), self.range, False

    def mouseMoveEvent(self, ev):
        if self.press is not None and self.press_range is not None:
            dx = ev.position().x() - self.press.x()
            if self.dragged or abs(dx) > 4:
                self.dragged = True
                a, b = self.ends(self.width())
                lo, hi = self.press_range
                self.page.set_range(T.pan(self.press_range, -dx / (b - a) * (hi - lo)))
            return
        self.setCursor(Qt.CursorShape.PointingHandCursor if self.item_at(ev.position())
                       else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, ev):
        if ev.button() != Qt.MouseButton.LeftButton or self.press is None:
            return
        self.press = None
        if not self.dragged:
            m = self.item_at(ev.position())
            self.page.owner.cal_select(m["id"] if m else None)

    def mouseDoubleClickEvent(self, ev):
        m = self.item_at(ev.position())
        if m and ev.button() == Qt.MouseButton.LeftButton:
            self.page.owner.cal_open(m["id"])

    def contextMenuEvent(self, ev):
        m = self.item_at(QPointF(ev.pos()))
        if m:
            self.page.owner.cal_menu(m["id"], ev.globalPos())

    def event(self, ev):
        if ev.type() == QEvent.Type.ToolTip:
            m = self.item_at(QPointF(ev.pos()))
            if m:
                QToolTip.showText(ev.globalPos(), self.page.tooltip(m), self)
            else:
                QToolTip.hideText()
            return True
        return super().event(ev)


class TimelineView(QWidget):
    """The page: a bar (◀ Everything ▶, the chapter, Save picture), the line, and the
    milestones without a deadline."""

    def __init__(self, owner):
        super().__init__()
        self.setObjectName("calendar")
        self.owner, self.store = owner, owner.store
        self.cid = ""                   # "" = every chapter
        self.own_range = None           # None = everything fits (until you zoom or move)
        self.undated = []
        self.pick_file_fn = lambda start: QFileDialog.getSaveFileName(
            self, "Save the timeline as a picture", start, "Picture (*.png)")[0]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 10)
        lay.setSpacing(8)
        bar = QHBoxLayout()
        bar.setSpacing(6)

        def button(text, tip, fn, name=""):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.setObjectName(name)
            b.clicked.connect(lambda: fn())
            return b
        self.btn_prev = button("◀", "Earlier  (Page Up)", lambda: self.step(-1), "calNav")
        self.btn_fit = button("Show all", "Fit every milestone and today  (Home)", self.fit)
        self.btn_next = button("▶", "Later  (Page Down)", lambda: self.step(1), "calNav")
        self.title = QLabel("Milestones")
        self.title.setObjectName("calTitle")
        self.chapter_box = QComboBox()
        self.chapter_box.setToolTip("Show the milestones of one chapter, or of all of them")
        self.chapter_box.setMinimumWidth(150)
        self.chapter_box.activated.connect(self.chapter_chosen)
        self.btn_save = button("Save picture...", "Save the timeline as a PNG picture, for a "
                               "report or an email", self.save_picture)
        self.btn_map = button("Back to map", "Back to the quest map  (Esc or Ctrl+L)",
                              lambda: owner.show_page("map"))
        for w in (self.btn_prev, self.btn_fit, self.btn_next):
            bar.addWidget(w)
        bar.addSpacing(8)
        bar.addWidget(self.title, 1)
        for w in (self.chapter_box, self.btn_save, self.btn_map):
            bar.addWidget(w)
        lay.addLayout(bar)
        body = QHBoxLayout()
        body.setSpacing(10)
        self.chart = Chart(self)
        body.addWidget(self.chart, 1)
        self.side = QFrame()
        self.side.setObjectName("calSide")
        self.side.setFixedWidth(190)
        sl = QVBoxLayout(self.side)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(4)
        self.side_head = QLabel("NO DEADLINE")
        self.side_head.setObjectName("h")
        self.side_list = QListWidget()
        self.side_list.itemClicked.connect(
            lambda it: self.owner.cal_select(it.data(Qt.ItemDataRole.UserRole)))
        self.side_list.itemDoubleClicked.connect(
            lambda it: self.owner.cal_open(it.data(Qt.ItemDataRole.UserRole)))
        self.side_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.side_list.customContextMenuRequested.connect(self.side_menu)
        sl.addWidget(self.side_head)
        sl.addWidget(self.side_list, 1)
        body.addWidget(self.side)
        lay.addLayout(body, 1)

    def now(self):
        return self.owner.now_fn()

    def selected(self):
        return self.owner.selected

    # ---- the date range
    def set_range(self, rng):
        self.own_range = self.chart.range = rng
        self.chart.update()

    def zoom(self, factor, at):
        self.set_range(T.zoom(self.chart.range, factor, at))

    def step(self, n):
        lo, hi = self.chart.range
        self.set_range(T.pan(self.chart.range, n * (hi - lo) / 2))

    def fit(self):
        self.own_range = None
        self.refresh()

    def chapter_chosen(self, index):
        self.cid = self.chapter_box.itemData(index) or ""
        self.fit()

    # ---- filling in
    def refresh(self):
        """Work out what is shown. Called only while the timeline is on screen."""
        box = self.chapter_box
        chapters = [(c["name"], c["id"]) for c in self.store.user_chapters_in_order()]
        if self.cid not in [cid for _n, cid in chapters]:
            self.cid = ""                               # that chapter is gone
        box.clear()
        for name, cid in [("All chapters", "")] + chapters:
            box.addItem(name, cid)
        box.setCurrentIndex(box.findData(self.cid))
        now = self.now()
        self.chart.items, self.undated = T.milestones(
            self.store, [self.cid] if self.cid else None, now, self.owner.filter_cat)
        self.chart.range = self.own_range or T.fit_range([m["day"] for m in self.chart.items],
                                                         now.date())
        self.fill_side()
        self.chart.update()

    def fill_side(self):
        lst = self.side_list
        lst.clear()
        for m in self.undated:
            it = QListWidgetItem("◇  " + m["title"])
            it.setData(Qt.ItemDataRole.UserRole, m["id"])
            it.setToolTip(self.tooltip(m))
            if not m["match"]:
                it.setForeground(QColor(FAINT))
            lst.addItem(it)
        self.side_head.setText("NO DEADLINE  (%d)" % len(self.undated))
        self.side.setVisible(bool(self.undated))        # empty: the line gets the room
        self.update_selection()

    def update_selection(self):
        lst, sel = self.side_list, self.selected()
        lst.clearSelection()
        for i in range(lst.count()):
            if lst.item(i).data(Qt.ItemDataRole.UserRole) == sel:
                lst.setCurrentRow(i)
        self.chart.update()

    def side_menu(self, pos):
        it = self.side_list.itemAt(pos)
        if it is not None:
            self.owner.cal_menu(it.data(Qt.ItemDataRole.UserRole),
                                self.side_list.viewport().mapToGlobal(pos))

    def tooltip(self, m):
        q = self.store.quests.get(m["id"])
        if q is None:
            return ""
        lines = [m["title"], m["chapter"], self.store.due_long(m["id"], self.now())]
        if m["state"] == "done":
            d = T.done_day(q)
            lines.append("Done" + (" " + T.date_text(d, self.now().date()) if d else ""))
        if m["waits"]:
            lines.append("Still waits for:")
            lines += ["   ○ " + t for t in m["waits"][:8]]
            if len(m["waits"]) > 8:
                lines.append("   +%d more" % (len(m["waits"]) - 8))
        lines.append("Double-click: show it on the map")
        return "\n".join(x for x in lines if x)

    # ---- the picture
    def picture(self):
        """The line as shown now, twice as sharp, with a heading."""
        size, head = QSize(max(900, self.chart.width()), max(420, self.chart.height())), 46
        y = self.chart.axis(size.height())              # no empty space above and below
        far = max([abs(c.y() - y) for _m, c, box in self.chart.arrange(size.width(), size.height())
                   if box is not None] + [100])
        size.setHeight(min(size.height(), int(TOP + 2 * (far + 30)) + 1))
        img = QImage(size.width() * 2, (size.height() + head) * 2, QImage.Format.Format_RGB32)
        img.setDevicePixelRatio(2)
        img.fill(QColor(BG))
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(font(14, True))
        p.setPen(QColor(TEXT))
        p.drawText(QRectF(12, 8, size.width() - 24, 30), Qt.AlignmentFlag.AlignVCenter,
                   "Milestones: " + self.chapter_box.currentText())
        if self.undated:
            p.setFont(font(8))
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(12, 8, size.width() - 24, 30),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                       "%d more without a deadline" % len(self.undated))
        p.translate(0, head)
        self.chart.draw(p, size.width(), size.height())
        p.end()
        return img

    def save_picture(self):
        name = "milestones_%s.png" % self.now().date().isoformat()
        path = self.pick_file_fn(os.path.join(os.path.expanduser("~"), name))
        if not path:
            return None
        if not path.lower().endswith(".png"):
            path += ".png"
        ok = self.picture().save(path, "PNG")
        self.owner.statusBar().showMessage(
            "Timeline saved: %s" % path if ok else
            "Could not save the picture there. Try another folder: %s" % path, 8000)
        return path if ok else None
