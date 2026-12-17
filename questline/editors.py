"""Panel editors (Phase 10): the wrapping title box and the task list with boxes.

TitleEdit  - the quest name at the top of the panel. Wraps onto up to 3 lines and grows to
             fit; Enter or leaving it saves (editingFinished), Esc undoes the typing.
             Same small API as QLineEdit (text / setText / editingFinished / selectAll).
TaskList   - the quest's tasks, each painted as its own rounded box. Open tasks are slate
             blue, done ones dim green. Click the tick to complete, double-click or F2 to
             rename, press-hold-drag to move (a line shows where it lands), Alt+Up/Down to
             nudge, Del to delete. The list never changes the data itself: it emits signals
             and the window updates the quest (one undo step each) and refills the list.
"""
import datetime
from PySide6.QtCore import Qt, Signal, QRectF, QSize, QPointF
from PySide6.QtGui import QColor, QPen, QPainter, QFontMetrics, QTextOption
from PySide6.QtWidgets import (QPlainTextEdit, QListWidget, QListWidgetItem, QStyledItemDelegate,
                               QListView,
                               QLineEdit, QFrame, QAbstractItemView, QStyle)

from .store import DAY_ABBR, MONTH_ABBR
from .theme import (MUTED, BLUE, TASK_OPEN, TASK_DONE, TASK_HOVER, TASK_DONE_HOVER, TICK_ON,
                    TICK_OFF, TICK_MARK, STRIKE, TASK_EDIT)
from . import motion

TITLE_MAX_LINES = 3

TASK_HOVER_BORDER = TASK_HOVER                   # (the task colours live in theme.py, v0.26)
CHECK_SIZE = 14
PAD_X, PAD_Y, GAP = 10, 7, 4                    # inside a box / between boxes
DONE_ROLE = Qt.ItemDataRole.UserRole + 1
TICK_MS = 450           # v0.24: a new tick pops in and a line draws across the text


class TitleEdit(QPlainTextEdit):
    editingFinished = Signal()
    returnPressed = Signal()                    # Enter (after editingFinished)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._saved = ""
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setTabChangesFocus(True)
        self.setPlaceholderText("Quest name")
        self.document().setDocumentMargin(2)
        self.textChanged.connect(self.fit_height)

    # QLineEdit-like API used by the window and the tests
    def text(self):
        return self.toPlainText().replace("\n", " ")

    def setText(self, t):
        self._saved = t
        self.blockSignals(True)
        self.setPlainText(t)
        self.blockSignals(False)
        self.fit_height()

    def line_count(self):
        """Lines the text takes at the current width (after wrapping)."""
        doc = self.document()
        n = 0
        b = doc.begin()
        while b.isValid():
            lay = b.layout()
            n += max(1, lay.lineCount() if lay is not None else 1)
            b = b.next()
        return max(1, n)

    def fit_height(self):
        fm = QFontMetrics(self.font())
        lines = min(TITLE_MAX_LINES, self.line_count())
        m = self.contentsMargins()
        h = lines * fm.lineSpacing() + 2 * self.document().documentMargin() + m.top() + m.bottom() + 6
        if self.height() != h:
            self.setFixedHeight(int(h))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit_height()

    def keyPressEvent(self, ev):
        k = ev.key()
        if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._saved = self.text()
            self.editingFinished.emit()         # titles never contain line breaks
            self.returnPressed.emit()
            return
        if k == Qt.Key.Key_Escape:
            self.setText(self._saved)
            self.returnPressed.emit()           # also hands the keyboard back after F2
            return
        super().keyPressEvent(ev)

    def insertFromMimeData(self, src):
        if src.hasText():                       # pasted text: line breaks become spaces
            self.insertPlainText(" ".join(src.text().split()))
        else:
            super().insertFromMimeData(src)

    def focusOutEvent(self, ev):
        super().focusOutEvent(ev)
        if self.text() != self._saved:
            self._saved = self.text()
            self.editingFinished.emit()


def _overshoot(t):
    """0 -> 1 with a small bounce past 1 near the end (the tick's pop)."""
    c = 1.70158
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def _when(stamp):
    try:
        t = datetime.datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return ""
    return "%s %d %s, %s" % (DAY_ABBR[t.weekday()], t.day, MONTH_ABBR[t.month - 1], t.strftime("%H:%M"))


def task_dates(task):
    """'Added Thu 3 Dec, 09:12  ·  Ticked Fri 5 Dec, 14:20' (Phase 16; older tasks have none)."""
    out = []
    if _when(task.get("added", "")):
        out.append("Added " + _when(task["added"]))
    if task.get("done") and _when(task.get("done_at", "")):
        out.append("Ticked " + _when(task["done_at"]))
    return "  ·  ".join(out)


class TaskDelegate(QStyledItemDelegate):
    def __init__(self, view):
        super().__init__(view)
        self.view = view

    def text_rect(self, rect):
        return QRectF(rect).adjusted(PAD_X + CHECK_SIZE + 8, GAP / 2 + PAD_Y,
                                     -PAD_X, -(GAP / 2 + PAD_Y))

    def sizeHint(self, option, index):
        w = max(60, self.view.viewport().width() - 2)
        fm = QFontMetrics(option.font)
        tw = int(w - (PAD_X + CHECK_SIZE + 8) - PAD_X)
        r = fm.boundingRect(0, 0, max(10, tw), 10000, int(Qt.TextFlag.TextWordWrap), index.data() or "")
        return QSize(w, max(CHECK_SIZE, r.height()) + 2 * PAD_Y + GAP)

    def paint(self, p, option, index):
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        done = bool(index.data(DONE_ROLE))
        fill, border, fg = TASK_DONE if done else TASK_OPEN
        box = QRectF(option.rect).adjusted(1, GAP / 2, -1, -GAP / 2)
        dragging = self.view.drag_row is not None and self.view.drag_row == index.row()
        if option.state & QStyle.StateFlag.State_Selected and self.view.hasFocus():
            border = BLUE
        elif option.state & QStyle.StateFlag.State_MouseOver:
            border = TASK_HOVER_BORDER if not done else TASK_DONE_HOVER
        pen = QPen(QColor(BLUE if dragging else border), 1.4 if dragging else 1)
        if dragging:                            # the task being moved: dashed outline
            pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(QColor(fill))
        p.drawRoundedRect(box, 7, 7)
        cb = self.view.check_rect(option.rect)
        pop = self.view.pops.get(index.row()) if done else None
        if pop is not None:                     # v0.24: the box pops in, slightly too big first
            k = 0.55 + 0.45 * _overshoot(pop)
            c = cb.center()
            cb = QRectF(c.x() - cb.width() * k / 2, c.y() - cb.height() * k / 2, cb.width() * k, cb.height() * k)
        p.setPen(QPen(QColor(fg if done else MUTED), 1.4))
        p.setBrush(QColor(TICK_ON) if done else QColor(TICK_OFF))
        p.drawRoundedRect(cb, 3, 3)
        if done:                                # tick mark
            p.setPen(QPen(QColor(TICK_MARK), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            x, y, s = cb.left(), cb.top(), cb.width()
            p.drawLine(int(x + s * 0.25), int(y + s * 0.52), int(x + s * 0.43), int(y + s * 0.72))
            p.drawLine(int(x + s * 0.43), int(y + s * 0.72), int(x + s * 0.77), int(y + s * 0.30))
        p.setPen(QColor(fg))
        p.setFont(option.font)
        p.drawText(self.text_rect(option.rect),
                   int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap),
                   index.data() or "")
        if pop is not None:
            self.paint_strike(p, option, index, pop)
        p.restore()

    def paint_strike(self, p, option, index, t):
        """A line drawn across the text of a task just ticked; it fades away again, so a done
        task at rest looks as before."""
        tr = self.text_rect(option.rect)
        width = min(tr.width(), QFontMetrics(option.font).horizontalAdvance(index.data() or ""))
        grow = min(1.0, t / 0.6)
        fade = 1.0 if t < 0.6 else max(0.0, 1.0 - (t - 0.6) / 0.4)
        c = QColor(STRIKE)
        c.setAlphaF(fade)
        p.setPen(QPen(c, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        y = tr.center().y() + 0.5
        p.drawLine(QPointF(tr.left(), y), QPointF(tr.left() + width * grow, y))

    # renaming: a plain line editor over the text; the list emits `renamed`
    def createEditor(self, parent, option, index):
        e = QLineEdit(parent)
        e.setFrame(False)
        e.setStyleSheet("background:%s;border:1px solid %s;border-radius:4px;padding:2px 4px;" % (TASK_EDIT, BLUE))
        return e

    def updateEditorGeometry(self, editor, option, index):
        r = self.text_rect(option.rect).toRect()
        h = max(editor.sizeHint().height(), 24)
        editor.setGeometry(r.left() - 4, r.center().y() - h // 2, r.width() + 8, h)

    def setEditorData(self, editor, index):
        editor.setText(index.data() or "")
        editor.selectAll()

    def setModelData(self, editor, model, index):
        t = " ".join(editor.text().split())
        if t and t != index.data():
            self.view.renamed.emit(index.row(), t)


class ReorderList(QListWidget):
    """A list whose rows can be moved by press, hold and drag. A line shows where the row
    will land. Emits moved(from, to) and leaves the actual reordering to its owner, which
    refills the list. Subclasses say which rows may move and where (movable / drop_limits)."""
    moved = Signal(int, int)            # from row, to row (final position)

    DRAG_START = 6                      # px of mouse travel before a press becomes a drag

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self._press = None              # (row, pos) of the left press
        self.drag_row = None            # row being dragged
        self.drop_row = None            # insert position (0..count) while dragging
        self._line = QFrame(self.viewport())
        self._line.setObjectName("dropLine")
        self._line.setStyleSheet("background:%s;border:0;border-radius:1px;" % BLUE)
        self._line.hide()
        self.horizontal = False             # rows side by side (chapter row, tall layout)

    def set_horizontal(self, on):
        """Rows side by side in one line (tall layout, Phase 17), or one under the other."""
        self.horizontal = bool(on)
        self.setFlow(QListView.Flow.LeftToRight if on else QListView.Flow.TopToBottom)
        self.setWrapping(False)
        off, need = Qt.ScrollBarPolicy.ScrollBarAlwaysOff, Qt.ScrollBarPolicy.ScrollBarAsNeeded
        self.setHorizontalScrollBarPolicy(need if on else off)
        self.setVerticalScrollBarPolicy(off if on else need)
        self.setSpacing(3 if on else 0)

    def movable(self, row):
        return self.item(row) is not None

    def drop_limits(self):
        """Lowest and highest insert position a row may be dropped at."""
        return 0, self.count()

    def drop_index(self, pos):
        """Insert position for a drop at viewport point pos, kept inside drop_limits."""
        ins = self.count()
        for r in range(self.count()):
            rect = self.visualItemRect(self.item(r))
            if (pos.x() < rect.center().x()) if self.horizontal else (pos.y() < rect.center().y()):
                ins = r
                break
        lo, hi = self.drop_limits()
        return min(max(ins, lo), hi)

    def nudge(self, row, step):
        to = row + step
        lo, hi = self.drop_limits()
        if self.movable(row) and lo <= to <= hi - 1:
            self.moved.emit(row, to)
            self.setCurrentRow(to)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            pos = ev.position().toPoint()
            it = self.itemAt(pos)
            self._press = (self.row(it), pos) if it is not None else None
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        pos = ev.position().toPoint()
        if self._press is not None and ev.buttons() & Qt.MouseButton.LeftButton:
            if (self.drag_row is None and self.movable(self._press[0])
                    and (pos - self._press[1]).manhattanLength() >= self.DRAG_START):
                self.drag_row = self._press[0]
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            if self.drag_row is not None:
                self.drop_row = self.drop_index(pos)
                self.show_drop_line()
                self.viewport().update()
                return                  # no rubber-band selection while dragging
        super().mouseMoveEvent(ev)

    def finish_drag(self):
        """Ends a drag; returns True if there was one (the release is then used up)."""
        if self.drag_row is None:
            return False
        src, ins = self.drag_row, self.drop_row
        self.drag_row = self.drop_row = None
        self._line.hide()
        self.unsetCursor()
        self.viewport().update()
        if ins is not None:
            to = ins - 1 if ins > src else ins
            if to != src:
                self.moved.emit(src, to)
        return True

    def mouseReleaseEvent(self, ev):
        self._press = None
        if self.finish_drag():
            return
        super().mouseReleaseEvent(ev)

    def show_drop_line(self):
        """The blue line where the dragged row will land (a child widget, so it is drawn
        above item widgets too, like the chapter rows)."""
        if self.drag_row is None or self.drop_row is None or self.count() == 0:
            self._line.hide()
            return
        if self.horizontal:                 # a standing line between two chapter buttons
            if self.drop_row < self.count():
                x = self.visualItemRect(self.item(self.drop_row)).left()
            else:
                x = self.visualItemRect(self.item(self.count() - 1)).right() + 1
            self._line.setGeometry(max(0, x - 2), 2, 3, self.viewport().height() - 4)
            self._line.show()
            self._line.raise_()
            return
        if self.drop_row < self.count():
            y = self.visualItemRect(self.item(self.drop_row)).top()
        else:
            y = self.visualItemRect(self.item(self.count() - 1)).bottom() + 1
        self._line.setGeometry(2, max(0, y - 1), self.viewport().width() - 4, 3)
        self._line.show()
        self._line.raise_()


class TaskList(ReorderList):
    toggled = Signal(int, bool)         # row, done
    renamed = Signal(int, str)          # row, new text
    deleted = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("taskList")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setItemDelegate(TaskDelegate(self))
        self.pops = {}                  # row: 0..1 while its tick pops in (v0.24)

    def pop_tick(self, row):
        """A task was just ticked: its box pops in and a line draws across (v0.24)."""
        def step(t):
            self.pops[row] = t
            self.viewport().update()

        def done():
            self.pops.pop(row, None)
            self.viewport().update()
        motion.run(TICK_MS, step, done=done, key=("tick", id(self), row), owner=self, ease=motion.linear)

    # ---- filling
    def set_tasks(self, tasks, keep_row=None):
        cur = self.currentRow() if keep_row is None else keep_row
        self.clear()
        for s in tasks:
            it = QListWidgetItem(s["text"])
            it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEditable)
            it.setData(DONE_ROLE, bool(s["done"]))
            dates = task_dates(s)
            it.setToolTip((dates + chr(10) if dates else "")
                          + "Click the box to tick.  Double-click (F2) to rename.  "
                          "Drag to move (Alt+Up/Down).  Right-click for more.")
            self.addItem(it)
        if 0 <= cur < self.count():
            self.setCurrentRow(cur)

    def is_done(self, row):
        it = self.item(row)
        return bool(it.data(DONE_ROLE)) if it is not None else False

    @staticmethod
    def check_rect(rect):
        return QRectF(rect.left() + PAD_X, rect.center().y() - CHECK_SIZE / 2 + 0.5, CHECK_SIZE, CHECK_SIZE)

    def on_check(self, row, pos):
        it = self.item(row)
        return it is not None and self.check_rect(self.visualItemRect(it)).adjusted(-4, -4, 4, 4).contains(pos)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.doItemsLayout()            # boxes re-wrap to the new width

    def rename(self, row=None):
        row = self.currentRow() if row is None else row
        it = self.item(row)
        if it is not None:
            self.setCurrentRow(row)
            self.editItem(it)

    # ---- mouse: tick on release (not after a drag), double-click renames
    def mouseReleaseEvent(self, ev):
        press = self._press
        self._press = None
        if self.finish_drag():
            return
        QListWidget.mouseReleaseEvent(self, ev)
        if press is not None and ev.button() == Qt.MouseButton.LeftButton \
                and self.on_check(press[0], ev.position()):
            self.toggled.emit(press[0], not self.is_done(press[0]))

    def mouseDoubleClickEvent(self, ev):
        it = self.itemAt(ev.position().toPoint())
        if it is not None and not self.on_check(self.row(it), ev.position()):
            self.rename(self.row(it))
            return
        super().mouseDoubleClickEvent(ev)

    # ---- keys
    def keyPressEvent(self, ev):
        k, row = ev.key(), self.currentRow()
        alt = bool(ev.modifiers() & Qt.KeyboardModifier.AltModifier)
        if self.state() == QAbstractItemView.State.EditingState:
            super().keyPressEvent(ev)
        elif alt and k == Qt.Key.Key_Up:
            self.nudge(row, -1)
        elif alt and k == Qt.Key.Key_Down:
            self.nudge(row, 1)
        elif k == Qt.Key.Key_F2:
            self.rename(row)
        elif k == Qt.Key.Key_Space and self.item(row) is not None:
            self.toggled.emit(row, not self.is_done(row))
        elif k == Qt.Key.Key_Delete and self.item(row) is not None:
            self.deleted.emit(row)
        else:
            super().keyPressEvent(ev)


class ChapterList(ReorderList):
    """The CHAPTERS column. Rows in `fixed` (Inbox at the top, Loose quests at the bottom)
    stay put; the chapters between them can be dragged or nudged with Alt+Up/Down, and
    renamed with a double-click or F2 (rename_requested)."""
    rename_requested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.fixed = set()              # set by the window on every refresh

    def movable(self, row):
        return row not in self.fixed and self.item(row) is not None

    def drop_limits(self):
        lo, hi = 0, self.count()
        while lo in self.fixed:
            lo += 1
        while hi > lo and hi - 1 in self.fixed:
            hi -= 1
        return lo, hi

    def mouseDoubleClickEvent(self, ev):
        it = self.itemAt(ev.position().toPoint())
        if it is not None:
            self.rename_requested.emit(self.row(it))
            return
        super().mouseDoubleClickEvent(ev)

    def keyPressEvent(self, ev):
        k, row = ev.key(), self.currentRow()
        alt = bool(ev.modifiers() & Qt.KeyboardModifier.AltModifier)
        if alt and k == Qt.Key.Key_Up:
            self.nudge(row, -1)
        elif alt and k == Qt.Key.Key_Down:
            self.nudge(row, 1)
        elif k == Qt.Key.Key_F2 and self.item(row) is not None:
            self.rename_requested.emit(row)
        else:
            super().keyPressEvent(ev)
