"""
Questline - an offline, quest-style task tracker (PySide6)

Run:   pip install PySide6        (once, needs internet)
       python quest_tracker.py

Your data is saved next to this file in quests.json (a backup is kept in quests.json.bak).

Mouse:  drag empty space = pan, wheel = zoom, drag a quest = move it,
        right-click a quest / a line / empty space = actions.
Keys:   Ctrl+N = quick add to Inbox, Delete = delete selected quest (when the map has focus).
"""
import sys
import os
import json
import math
import uuid
import shutil

from PySide6.QtCore import Qt, QRectF, QPointF, QTimer, QSize
from PySide6.QtGui import (QColor, QPen, QPainter, QPainterPath, QPainterPathStroker,
                           QPolygonF, QFont, QTextOption, QAction, QKeySequence, QShortcut)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QPlainTextEdit, QListWidget, QListWidgetItem, QComboBox,
    QProgressBar, QStackedWidget, QMenu, QInputDialog, QMessageBox,
    QGraphicsScene, QGraphicsView, QGraphicsItem, QGraphicsPathItem, QGraphicsSimpleTextItem)

try:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:  # e.g. pasted into a console
    APP_DIR = os.getcwd()
DATA_FILE = os.path.join(APP_DIR, "quests.json")

NODE_W, NODE_H = 150, 64
GRID = 10
INBOX, LOOSE = "inbox", "loose"

BG = "#12161c"
PANEL = "#181d25"
CARD = "#1f2630"
BORDER = "#2c3542"
TEXT = "#e8ecf1"
MUTED = "#9aa6b5"
TEAL = "#4fc3a1"
AMBER = "#f2b04a"
SIDE = "#8b7cf6"

STATUS_STYLE = {            # fill, border, label
    "done": ("#17302b", TEAL, "Done"),
    "available": ("#2a2417", AMBER, "Available"),
    "locked": ("#171c23", "#5a6676", "Locked"),
}


def new_id():
    return uuid.uuid4().hex[:8]


# --------------------------------------------------------------------------- data
class Store:
    """All quest data + the rules (dependencies, unlocking, inserting, moving)."""

    def __init__(self, path):
        self.path = path
        self.chapters = []
        self.quests = {}
        self.load()

    # ---- file handling
    def load(self):
        data = None
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                shutil.copyfile(self.path, self.path + ".bak")
            except Exception:
                try:
                    os.replace(self.path, self.path + ".broken")
                except OSError:
                    pass
                data = None
        if data is None:
            self.make_sample()
        else:
            self.chapters = data.get("chapters", [])
            self.quests = {q["id"]: q for q in data.get("quests", [])}
        self.ensure_special()

    def save(self):
        data = {"chapters": self.chapters, "quests": list(self.quests.values())}
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path)

    def ensure_special(self):
        ids = {c["id"] for c in self.chapters}
        if INBOX not in ids:
            self.chapters.insert(0, {"id": INBOX, "name": "Inbox", "special": True})
        if LOOSE not in ids:
            self.chapters.append({"id": LOOSE, "name": "Loose quests", "special": True})

    def make_sample(self):
        self.chapters = [{"id": INBOX, "name": "Inbox", "special": True},
                         {"id": "start", "name": "Getting started", "special": False},
                         {"id": LOOSE, "name": "Loose quests", "special": True}]
        self.quests = {}
        a = self.add_quest("start", "Right-click me", 0, 120)
        b = self.add_quest("start", "Add a next quest", 200, 40, [a])
        c = self.add_quest("start", "Try inserting between", 200, 200, [a])
        d = self.add_quest("start", "Finish the tour", 400, 120, [b, c])
        s = self.add_quest("start", "Optional: add a side quest", 200, 320, [c], kind="side")
        self.quests[a]["desc"] = "Right-click any quest to add next quests, sub-quests or side quests."
        self.quests[a]["subtasks"] = [{"text": "Open the right-click menu", "done": False}]
        self.quests[d]["desc"] = "Complete the quests on the left to unlock this one."
        del s

    # ---- queries
    def user_chapters_in_order(self):
        order = [c for c in self.chapters if c["id"] == INBOX]
        order += [c for c in self.chapters if not c.get("special")]
        order += [c for c in self.chapters if c["id"] == LOOSE]
        return order

    def chapter(self, cid):
        for c in self.chapters:
            if c["id"] == cid:
                return c
        return None

    def chapter_quests(self, cid):
        return [q for q in self.quests.values() if q["chapter"] == cid]

    def progress(self, cid):
        qs = self.chapter_quests(cid)
        return sum(1 for q in qs if q["done"]), len(qs)

    def status(self, qid, _seen=None):
        q = self.quests[qid]
        if q["done"]:
            return "done"
        seen = (_seen or set()) | {qid}
        if q["kind"] == "side":
            parent = self.quests.get(q["deps"][0]) if q["deps"] else None
            if parent is None:
                return "available"
            if parent["id"] in seen:
                return "locked"
            return "locked" if self.status(parent["id"], seen) == "locked" else "available"
        for d in q["deps"]:
            dq = self.quests.get(d)
            if dq and dq["kind"] != "side" and not dq["done"]:
                return "locked"
        return "available"

    def depends_on(self, a, b, _seen=None):
        """True if quest a depends (directly or not) on quest b."""
        seen = _seen if _seen is not None else set()
        for d in self.quests[a]["deps"]:
            if d == b:
                return True
            if d in self.quests and d not in seen:
                seen.add(d)
                if self.depends_on(d, b, seen):
                    return True
        return False

    def dependents(self, qid):
        return [q["id"] for q in self.quests.values() if qid in q["deps"]]

    def descendants(self, qid):
        out, stack = set(), [qid]
        while stack:
            for c in self.dependents(stack.pop()):
                if c not in out:
                    out.add(c)
                    stack.append(c)
        return out

    def free_spot(self, cid, x, y, ignore=()):
        qs = [q for q in self.chapter_quests(cid) if q["id"] not in ignore]
        for _ in range(300):
            if not any(abs(q["x"] - x) < NODE_W + 20 and abs(q["y"] - y) < NODE_H + 20 for q in qs):
                break
            y += NODE_H + 30
        return x, y

    # ---- changes
    def add_quest(self, cid, title, x, y, deps=None, kind="main"):
        x, y = self.free_spot(cid, x, y)
        qid = new_id()
        self.quests[qid] = {"id": qid, "chapter": cid, "title": title, "desc": "", "kind": kind,
                            "done": False, "x": x, "y": y, "deps": list(deps or []), "subtasks": []}
        return qid

    def add_to_inbox(self, title):
        n = len(self.chapter_quests(INBOX))
        return self.add_quest(INBOX, title, (n % 4) * 190, (n // 4) * 100)

    def next_free_row(self, cid):
        qs = self.chapter_quests(cid)
        return (max(q["y"] for q in qs) + NODE_H + 30) if qs else 0

    def add_next(self, src, title):
        s = self.quests[src]
        return self.add_quest(s["chapter"], title, s["x"] + 190, s["y"], [src])

    def add_required(self, target, title):
        t = self.quests[target]
        new = self.add_quest(t["chapter"], title, t["x"] - 190, t["y"])
        t["deps"].append(new)
        return new

    def add_side(self, parent, title):
        p = self.quests[parent]
        return self.add_quest(p["chapter"], title, p["x"], p["y"] + NODE_H + 36, [parent], kind="side")

    def insert_between(self, a, b, title):
        A, B = self.quests[a], self.quests[b]
        gap = B["x"] - A["x"]
        need = 2 * (NODE_W + 40)
        if gap < need:                      # make room: push B and everything after it to the right
            shift = need - gap
            for qid in {b} | self.descendants(b):
                if self.quests[qid]["chapter"] == B["chapter"]:
                    self.quests[qid]["x"] += shift
        new = self.add_quest(A["chapter"], title, (A["x"] + B["x"]) / 2, (A["y"] + B["y"]) / 2, [a])
        B["deps"] = [new if d == a else d for d in B["deps"]]
        return new

    def delete_quest(self, qid):
        if qid not in self.quests:
            return
        for c in [c for c in self.dependents(qid) if self.quests[c]["kind"] == "side"]:
            self.delete_quest(c)
        q = self.quests[qid]
        for other in self.quests.values():
            if qid in other["deps"]:     # reconnect the chain around the deleted quest
                other["deps"] = [d for d in other["deps"] if d != qid]
                if q["kind"] != "side":
                    other["deps"] += [d for d in q["deps"] if d not in other["deps"] and d != other["id"]]
        del self.quests[qid]

    def move_to_chapter(self, qid, cid):
        q = self.quests[qid]
        moved = {qid} | {c for c in self.descendants(qid) if self.quests[c]["kind"] == "side"}
        dx0, dy0 = q["x"], q["y"]
        for other in self.quests.values():
            if other["id"] not in moved:
                other["deps"] = [d for d in other["deps"] if d not in moved]
        q["deps"], q["kind"] = [], "main"
        x, y = self.free_spot(cid, 0, self.next_free_row(cid))
        for m in moved:
            mq = self.quests[m]
            mq["x"], mq["y"] = x + (mq["x"] - dx0), y + (mq["y"] - dy0)
            mq["chapter"] = cid

    def add_chapter(self, name):
        cid = new_id()
        idx = max(i for i, c in enumerate(self.chapters) if not c.get("special") or c["id"] == INBOX) + 1
        self.chapters.insert(idx, {"id": cid, "name": name, "special": False})
        return cid

    def delete_chapter(self, cid):
        for q in self.chapter_quests(cid):
            del self.quests[q["id"]]
        self.chapters = [c for c in self.chapters if c["id"] != cid]


# --------------------------------------------------------------------------- map items
class QuestNode(QGraphicsItem):
    def __init__(self, qid, store, on_moved):
        super().__init__()
        self.qid, self.store, self.on_moved = qid, store, on_moved
        self.edges = []
        self.pulse = 0.0
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable
                      | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
                      | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        q = store.quests[qid]
        self.title, self.kind = q["title"], q["kind"]
        self.status = store.status(qid)
        subs = q["subtasks"]
        self.sub = (sum(1 for s in subs if s["done"]), len(subs))
        self.setPos(q["x"], q["y"])

    def boundingRect(self):
        return QRectF(-8, -8, NODE_W + 16, NODE_H + 16)

    def paint(self, p, option, widget=None):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill, border, label = STATUS_STYLE[self.status]
        if self.kind == "side" and self.status != "locked":
            border = SIDE
        r = QRectF(0, 0, NODE_W, NODE_H)
        if self.status == "available" and self.kind == "main":
            glow = QColor(border)
            glow.setAlpha(int(35 + 35 * math.sin(self.pulse)))
            p.setPen(QPen(glow, 8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, 10, 10)
        pen = QPen(QColor(border), 3 if self.isSelected() else 1.5)
        if self.status == "locked":
            pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(QColor(fill))
        p.drawRoundedRect(r, 10, 10)
        f = QFont("Segoe UI")
        f.setPointSizeF(9.5)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#8d98a6") if self.status == "locked" else QColor(TEXT))
        opt = QTextOption(Qt.AlignmentFlag.AlignVCenter)
        opt.setWrapMode(QTextOption.WrapMode.WordWrap)
        p.drawText(QRectF(10, 5, NODE_W - 20, 36), self.title, opt)
        f2 = QFont("Segoe UI")
        f2.setPointSizeF(8)
        p.setFont(f2)
        p.setPen(QColor(MUTED))
        sub = ("Side quest · " if self.kind == "side" else "") + label
        if self.sub[1]:
            sub += "   %d/%d" % self.sub
        p.drawText(QRectF(10, 44, NODE_W - 20, 16), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, sub)

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            for e in self.edges:
                e.update_path()
        return super().itemChange(change, value)

    def mouseReleaseEvent(self, ev):
        super().mouseReleaseEvent(ev)
        x = round(self.pos().x() / GRID) * GRID
        y = round(self.pos().y() / GRID) * GRID
        self.setPos(x, y)
        self.on_moved(self.qid, x, y)


class Edge(QGraphicsPathItem):
    def __init__(self, src, dst, kind):
        super().__init__()
        self.src, self.dst, self.kind = src, dst, kind
        self.setZValue(-1)
        src.edges.append(self)
        dst.edges.append(self)
        if kind == "side":
            pen = QPen(QColor(SIDE), 1.8, Qt.PenStyle.DotLine)
        elif src.status == "done":
            pen = QPen(QColor(TEAL), 2.5)
        else:
            pen = QPen(QColor("#5a6676"), 2, Qt.PenStyle.DashLine)
        self.setPen(pen)
        self.update_path()

    def update_path(self):
        s, d = self.src.pos(), self.dst.pos()
        path = QPainterPath()
        if self.kind == "side":
            a, b = s + QPointF(NODE_W / 2, NODE_H), d + QPointF(NODE_W / 2, 0)
            k = max(30.0, abs(b.y() - a.y()) / 2)
            path.moveTo(a)
            path.cubicTo(a + QPointF(0, k), b - QPointF(0, k), b)
        else:
            a, b = s + QPointF(NODE_W, NODE_H / 2), d + QPointF(0, NODE_H / 2)
            k = max(40.0, abs(b.x() - a.x()) / 2)
            path.moveTo(a)
            path.cubicTo(a + QPointF(k, 0), b - QPointF(k, 0), b)
        self.prepareGeometryChange()
        self.setPath(path)

    def boundingRect(self):
        return super().boundingRect().adjusted(-14, -14, 14, 14)

    def shape(self):
        st = QPainterPathStroker()
        st.setWidth(16)
        return st.createStroke(self.path())

    def paint(self, p, option, widget=None):
        super().paint(p, option, widget)
        path = self.path()
        tip = path.pointAtPercent(1.0)
        ang = math.radians(path.angleAtPercent(1.0))
        dx, dy = math.cos(ang), -math.sin(ang)
        base = QPointF(tip.x() - dx * 10, tip.y() - dy * 10)
        nx, ny = -dy * 5, dx * 5
        p.setBrush(self.pen().color())
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon(QPolygonF([tip, QPointF(base.x() + nx, base.y() + ny), QPointF(base.x() - nx, base.y() - ny)]))


class QuestView(QGraphicsView):
    def __init__(self, scene, on_context):
        super().__init__(scene)
        self.on_context = on_context
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setFrameShape(QFrame.Shape.NoFrame)
        scene.setSceneRect(-6000, -6000, 12000, 12000)

    def drawBackground(self, p, rect):
        p.fillRect(rect, QColor(BG))
        step = 24 if self.transform().m11() >= 0.5 else 48
        p.setPen(QPen(QColor("#26303c"), 1.6))
        left, top = int(rect.left()) - int(rect.left()) % step, int(rect.top()) - int(rect.top()) % step
        for x in range(left, int(rect.right()) + step, step):
            for y in range(top, int(rect.bottom()) + step, step):
                p.drawPoint(x, y)

    def wheelEvent(self, ev):
        f = 1.15 if ev.angleDelta().y() > 0 else 1 / 1.15
        if 0.3 <= self.transform().m11() * f <= 2.5:
            self.scale(f, f)

    def contextMenuEvent(self, ev):
        self.on_context(self.itemAt(ev.pos()), ev.globalPos(), self.mapToScene(ev.pos()))


# --------------------------------------------------------------------------- main window
QSS = f"""
QWidget {{ background:{BG}; color:{TEXT}; font-family:'Segoe UI','Inter',Arial; font-size:13px; }}
QLabel {{ background:transparent; }}
#top, #side, #panel {{ background:{PANEL}; }}
#top {{ border-bottom:1px solid {BORDER}; }}
#side {{ border-right:1px solid {BORDER}; }}
#panel {{ border-left:1px solid {BORDER}; }}
#appTitle {{ font-size:17px; font-weight:700; }}
#muted, QLabel#muted {{ color:{MUTED}; }}
#h {{ color:{MUTED}; font-size:11px; letter-spacing:1px; }}
QPushButton {{ background:transparent; border:1px solid #3a4656; border-radius:8px; padding:8px 14px; }}
QPushButton:hover {{ background:{CARD}; }}
QPushButton#primary {{ background:{AMBER}; color:#1a1405; border:0; font-weight:700; min-height:28px; }}
QPushButton#primary:hover {{ background:#f7c06a; }}
QPushButton#primary:disabled {{ background:#3a4656; color:#8d98a6; }}
QPushButton#danger {{ color:#ff8a80; }}
QLineEdit, QPlainTextEdit, QComboBox {{ background:{CARD}; border:1px solid {BORDER}; border-radius:6px; padding:6px; }}
QListWidget {{ background:transparent; border:0; outline:0; }}
QListWidget::item {{ border-radius:8px; border:1px solid transparent; }}
QListWidget::item:selected {{ background:{CARD}; border-color:{BORDER}; }}
QProgressBar {{ background:{BORDER}; border:0; border-radius:3px; max-height:6px; min-height:6px; }}
QProgressBar::chunk {{ background:{TEAL}; border-radius:3px; }}
QMenu {{ background:{PANEL}; border:1px solid {BORDER}; padding:4px; }}
QMenu::item {{ padding:6px 22px; border-radius:4px; }}
QMenu::item:selected {{ background:{CARD}; }}
#detail QListWidget {{ background:{CARD}; border:1px solid {BORDER}; border-radius:6px; }}
"""


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Questline")
        self.resize(1280, 780)
        self.store = Store(DATA_FILE)
        self.cur = next((c["id"] for c in self.store.user_chapters_in_order() if not c.get("special")), INBOX)
        self.selected = None
        self.nodes, self.edges = {}, []
        self._loading = False
        self.build_ui()
        self.refresh_all()
        self.center_view()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(60)

    # ---- UI construction
    def build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        top = QFrame()
        top.setObjectName("top")
        top.setFixedHeight(56)
        tl = QHBoxLayout(top)
        tl.setContentsMargins(20, 0, 20, 0)
        tl.setSpacing(14)
        t = QLabel("Questline")
        t.setObjectName("appTitle")
        self.chapter_label = QLabel("")
        self.chapter_label.setObjectName("muted")
        self.overall_label = QLabel("")
        self.overall_label.setObjectName("muted")
        self.overall_bar = QProgressBar()
        self.overall_bar.setFixedWidth(140)
        self.overall_bar.setTextVisible(False)
        b_quick = QPushButton("Quick add  (Ctrl+N)")
        b_quick.clicked.connect(self.quick_add)
        b_new = QPushButton("+ New quest")
        b_new.clicked.connect(self.new_quest_here)
        for w in (t, self.chapter_label):
            tl.addWidget(w)
        tl.addStretch(1)
        for w in (self.overall_label, self.overall_bar, b_quick, b_new):
            tl.addWidget(w)
        root.addWidget(top)

        body = QHBoxLayout()
        body.setSpacing(0)
        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(230)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(12, 16, 12, 12)
        h = QLabel("CHAPTERS")
        h.setObjectName("h")
        sl.addWidget(h)
        self.chap_list = QListWidget()
        self.chap_list.currentItemChanged.connect(self.on_chapter_selected)
        self.chap_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.chap_list.customContextMenuRequested.connect(self.chapter_menu)
        sl.addWidget(self.chap_list, 1)
        b_chap = QPushButton("+ Chapter")
        b_chap.clicked.connect(self.add_chapter)
        sl.addWidget(b_chap)
        body.addWidget(side)

        self.scene = QGraphicsScene(self)
        self.scene.selectionChanged.connect(self.on_selection)
        self.view = QuestView(self.scene, self.show_context)
        sc = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.view)
        sc.setContext(Qt.ShortcutContext.WidgetShortcut)
        sc.activated.connect(self.delete_selected)
        body.addWidget(self.view, 1)

        panel = QFrame()
        panel.setObjectName("panel")
        panel.setFixedWidth(290)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        empty = QLabel("Select a quest on the map\nto see its details.")
        empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty.setObjectName("muted")
        self.stack.addWidget(empty)
        self.stack.addWidget(self.build_detail())
        pl.addWidget(self.stack)
        body.addWidget(panel)
        root.addLayout(body, 1)

        act = QAction("Quick add", self)
        act.setShortcut(QKeySequence("Ctrl+N"))
        act.triggered.connect(self.quick_add)
        self.addAction(act)

    def build_detail(self):
        w = QWidget()
        w.setObjectName("detail")
        w.setStyleSheet("#detail{background:%s;}" % PANEL)
        v = QVBoxLayout(w)
        v.setContentsMargins(18, 18, 18, 18)
        v.setSpacing(10)
        self.tag = QLabel("")
        self.title_edit = QLineEdit()
        self.title_edit.setStyleSheet("font-size:16px;font-weight:600;")
        self.title_edit.editingFinished.connect(self.on_title_edited)
        self.desc_edit = QPlainTextEdit()
        self.desc_edit.setPlaceholderText("Notes / description")
        self.desc_edit.setFixedHeight(90)
        self.desc_edit.textChanged.connect(self.on_desc_changed)
        self.req_label = QLabel("")
        self.req_label.setObjectName("muted")
        self.req_label.setWordWrap(True)
        self.sub_list = QListWidget()
        self.sub_list.itemChanged.connect(self.on_subtask_changed)
        self.sub_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.sub_list.customContextMenuRequested.connect(self.subtask_menu)
        self.sub_add = QLineEdit()
        self.sub_add.setPlaceholderText("Add a task and press Enter")
        self.sub_add.returnPressed.connect(self.add_subtask)
        self.move_combo = QComboBox()
        self.move_combo.activated.connect(self.on_move_chosen)
        self.btn_complete = QPushButton("Complete quest")
        self.btn_complete.setObjectName("primary")
        self.btn_complete.clicked.connect(self.toggle_complete)
        btn_del = QPushButton("Delete quest")
        btn_del.setObjectName("danger")
        btn_del.clicked.connect(self.delete_selected)
        for wdg in (self.tag, self.title_edit, self.desc_edit, self.req_label):
            v.addWidget(wdg)
        hh = QLabel("TASKS")
        hh.setObjectName("h")
        v.addWidget(hh)
        v.addWidget(self.sub_list, 1)
        v.addWidget(self.sub_add)
        v.addWidget(self.move_combo)
        v.addWidget(self.btn_complete)
        v.addWidget(btn_del)
        return w

    # ---- refreshing
    def schedule_refresh(self):
        self.store.save()
        QTimer.singleShot(0, self.refresh_all)

    def refresh_all(self):
        self.refresh_sidebar()
        self.refresh_scene()
        self.refresh_panel()
        done = total = 0
        for c in self.store.chapters:
            if c["id"] != INBOX:
                d, n = self.store.progress(c["id"])
                done, total = done + d, total + n
        self.overall_bar.setValue(int(100 * done / total) if total else 0)
        self.overall_label.setText("Overall %d%%" % (100 * done / total if total else 0))
        ch = self.store.chapter(self.cur)
        self.chapter_label.setText("Chapter: " + (ch["name"] if ch else ""))

    def refresh_sidebar(self):
        self.chap_list.blockSignals(True)
        self.chap_list.clear()
        row = 0
        for i, c in enumerate(self.store.user_chapters_in_order()):
            done, total = self.store.progress(c["id"])
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, c["id"])
            item.setSizeHint(QSize(190, 60))
            self.chap_list.addItem(item)
            w = QWidget()
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            lay = QVBoxLayout(w)
            lay.setContentsMargins(10, 8, 10, 8)
            lay.setSpacing(4)
            name = QLabel(c["name"])
            name.setStyleSheet("font-weight:600;background:transparent;")
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setValue(int(100 * done / total) if total else 0)
            info = QLabel(("%d waiting" % total) if c["id"] == INBOX else "%d of %d done" % (done, total))
            info.setObjectName("muted")
            for x in (name, bar, info):
                lay.addWidget(x)
            self.chap_list.setItemWidget(item, w)
            if c["id"] == self.cur:
                row = i
        self.chap_list.setCurrentRow(row)
        self.chap_list.blockSignals(False)

    def refresh_scene(self):
        self.scene.blockSignals(True)
        self.scene.clear()
        self.nodes, self.edges = {}, []
        qs = self.store.chapter_quests(self.cur)
        for q in qs:
            n = QuestNode(q["id"], self.store, self.on_moved)
            self.scene.addItem(n)
            self.nodes[q["id"]] = n
        for q in qs:
            for d in q["deps"]:
                if d not in self.nodes:
                    continue
                kind = "side" if q["kind"] == "side" else "main"
                if kind == "main" and self.store.quests[d]["kind"] == "side":
                    continue
                e = Edge(self.nodes[d], self.nodes[q["id"]], kind)
                self.scene.addItem(e)
                self.edges.append(e)
        if not qs:
            hint = QGraphicsSimpleTextItem("Right-click here to add a quest")
            hint.setBrush(QColor(MUTED))
            hint.setPos(-110, -10)
            self.scene.addItem(hint)
        if self.selected in self.nodes:
            self.nodes[self.selected].setSelected(True)
        self.scene.blockSignals(False)

    def refresh_panel(self):
        q = self.store.quests.get(self.selected)
        if q is None:
            self.selected = None
            self.stack.setCurrentIndex(0)
            return
        self._loading = True
        self.stack.setCurrentIndex(1)
        st = self.store.status(q["id"])
        col = STATUS_STYLE[st][1]
        label = STATUS_STYLE[st][2].upper() + ("  ·  SIDE QUEST" if q["kind"] == "side" else "")
        self.tag.setText(label)
        self.tag.setStyleSheet("color:%s;font-weight:700;font-size:11px;" % col)
        self.title_edit.setText(q["title"])
        self.desc_edit.setPlainText(q["desc"])
        if q["kind"] == "side":
            p = self.store.quests.get(q["deps"][0]) if q["deps"] else None
            self.req_label.setText("Optional. Hangs under: " + (p["title"] if p else "-"))
        else:
            names = [self.store.quests[d]["title"] for d in q["deps"]
                     if d in self.store.quests and self.store.quests[d]["kind"] != "side"]
            self.req_label.setText("Requires: " + (", ".join(names) if names else "nothing"))
        self.sub_list.clear()
        for s in q["subtasks"]:
            it = QListWidgetItem(s["text"])
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if s["done"] else Qt.CheckState.Unchecked)
            self.sub_list.addItem(it)
        self.move_combo.clear()
        self.move_combo.addItem("Move to chapter...", None)
        for c in self.store.user_chapters_in_order():
            if c["id"] != q["chapter"]:
                self.move_combo.addItem(c["name"], c["id"])
        self.btn_complete.setText("Reopen quest" if q["done"] else "Complete quest")
        self.btn_complete.setEnabled(q["done"] or st != "locked")
        self._loading = False

    def tick(self):
        for n in self.nodes.values():
            if n.status == "available" and n.kind == "main":
                n.pulse += 0.12
                n.update()

    def center_view(self):
        if self.nodes:
            self.view.centerOn(self.scene.itemsBoundingRect().center())
        else:
            self.view.centerOn(0, 0)

    # ---- events from the map and sidebar
    def on_selection(self):
        items = [i for i in self.scene.selectedItems() if isinstance(i, QuestNode)]
        self.selected = items[0].qid if items else None
        self.refresh_panel()

    def on_moved(self, qid, x, y):
        q = self.store.quests.get(qid)
        if q:
            q["x"], q["y"] = x, y
            self.store.save()

    def on_chapter_selected(self, item, _prev=None):
        if item is None:
            return
        self.cur = item.data(Qt.ItemDataRole.UserRole)
        self.selected = None
        self.refresh_scene()
        self.refresh_panel()
        self.center_view()
        ch = self.store.chapter(self.cur)
        self.chapter_label.setText("Chapter: " + (ch["name"] if ch else ""))

    def chapter_menu(self, pos):
        item = self.chap_list.itemAt(pos)
        if item is None:
            return
        cid = item.data(Qt.ItemDataRole.UserRole)
        ch = self.store.chapter(cid)
        if ch.get("special"):
            return
        menu = QMenu(self)
        a_ren, a_del = menu.addAction("Rename chapter"), menu.addAction("Delete chapter and its quests")
        chosen = menu.exec(self.chap_list.mapToGlobal(pos))
        if chosen is a_ren:
            name, ok = QInputDialog.getText(self, "Rename chapter", "Name:", text=ch["name"])
            if ok and name.strip():
                ch["name"] = name.strip()
                self.schedule_refresh()
        elif chosen is a_del:
            if QMessageBox.question(self, "Delete chapter", "Delete '%s' and all its quests?" % ch["name"]) \
                    == QMessageBox.StandardButton.Yes:
                self.store.delete_chapter(cid)
                if self.cur == cid:
                    self.cur = INBOX
                    self.selected = None
                self.schedule_refresh()

    def add_chapter(self):
        name, ok = QInputDialog.getText(self, "New chapter", "Chapter name:")
        if ok and name.strip():
            self.cur = self.store.add_chapter(name.strip())
            self.selected = None
            self.schedule_refresh()

    # ---- context menus on the map
    def ask(self, title, label="Title:", text=""):
        t, ok = QInputDialog.getText(self, title, label, text=text)
        return t.strip() if ok and t.strip() else None

    def show_context(self, item, gpos, spos):
        st = self.store
        menu = QMenu(self)
        acts = {}

        def add(text, fn, parent=menu):
            a = parent.addAction(text)
            acts[a] = fn
            return a

        if isinstance(item, QuestNode):
            qid = item.qid
            q = st.quests[qid]
            stat = st.status(qid)
            if q["done"]:
                add("Reopen quest", lambda: self.set_done(qid, False))
            elif stat != "locked":
                add("Mark complete", lambda: self.set_done(qid, True))
            menu.addSeparator()
            if q["kind"] == "main":
                add("Add next quest  →", lambda: self.add_with_title(st.add_next, qid, "Next quest"))
                add("Add required sub-quest  ←", lambda: self.add_with_title(st.add_required, qid, "Required sub-quest"))
            add("Add side quest  ↓", lambda: self.add_with_title(st.add_side, qid, "Side quest"))
            if q["kind"] == "main":
                cand = [o for o in st.chapter_quests(q["chapter"]) if o["id"] != qid and o["kind"] == "main"
                        and o["id"] not in q["deps"] and not st.depends_on(o["id"], qid)]
                if cand:
                    sub = menu.addMenu("Depends on...")
                    for o in cand:
                        add(o["title"], lambda o=o: self.link(qid, o["id"]), sub)
                have = [d for d in q["deps"] if d in st.quests and st.quests[d]["kind"] != "side"]
                if have:
                    sub = menu.addMenu("Remove dependency on...")
                    for d in have:
                        add(st.quests[d]["title"], lambda d=d: self.unlink(d, qid), sub)
            others = [c for c in st.user_chapters_in_order() if c["id"] != q["chapter"]]
            if others:
                sub = menu.addMenu("Move to chapter...")
                for c in others:
                    add(c["name"], lambda c=c: self.move(qid, c["id"]), sub)
            menu.addSeparator()
            add("Delete quest", lambda: self.delete_quest(qid))
        elif isinstance(item, Edge):
            if item.kind == "main":
                a, b = item.src.qid, item.dst.qid
                add("Insert quest here", lambda: self.insert_here(a, b))
                add("Remove this link", lambda: self.unlink(a, b))
        else:
            add("New quest here", lambda: self.new_quest_at(spos.x(), spos.y()))
            add("Quick add to Inbox", self.quick_add)
        if acts:
            chosen = menu.exec(gpos)
            if chosen in acts:
                acts[chosen]()

    def add_with_title(self, fn, qid, default):
        t = self.ask("New quest", text=default)
        if t:
            new = fn(qid, t)
            self.selected = new
            self.schedule_refresh()

    def insert_here(self, a, b):
        t = self.ask("Insert quest", text="New quest")
        if t:
            self.selected = self.store.insert_between(a, b, t)
            self.schedule_refresh()

    def link(self, qid, dep):
        self.store.quests[qid]["deps"].append(dep)
        self.schedule_refresh()

    def unlink(self, dep, qid):
        q = self.store.quests[qid]
        q["deps"] = [d for d in q["deps"] if d != dep]
        self.schedule_refresh()

    def move(self, qid, cid):
        self.store.move_to_chapter(qid, cid)
        self.selected = None
        self.schedule_refresh()

    def new_quest_at(self, x, y):
        t = self.ask("New quest")
        if t:
            x, y = round(x / GRID) * GRID, round(y / GRID) * GRID
            self.selected = self.store.add_quest(self.cur, t, x, y)
            self.schedule_refresh()

    def new_quest_here(self):
        t = self.ask("New quest")
        if t:
            self.selected = self.store.add_quest(self.cur, t, 0, self.store.next_free_row(self.cur))
            self.schedule_refresh()

    def quick_add(self):
        t = self.ask("Quick add", "What popped up? (goes to your Inbox)")
        if t:
            self.store.add_to_inbox(t)
            self.schedule_refresh()

    # ---- detail panel actions
    def current_quest(self):
        return self.store.quests.get(self.selected)

    def set_done(self, qid, done):
        self.store.quests[qid]["done"] = done
        self.schedule_refresh()

    def toggle_complete(self):
        q = self.current_quest()
        if q:
            self.set_done(q["id"], not q["done"])

    def delete_quest(self, qid):
        if QMessageBox.question(self, "Delete quest", "Delete '%s'?" % self.store.quests[qid]["title"]) \
                == QMessageBox.StandardButton.Yes:
            self.store.delete_quest(qid)
            self.selected = None
            self.schedule_refresh()

    def delete_selected(self):
        if self.selected:
            self.delete_quest(self.selected)

    def on_title_edited(self):
        q = self.current_quest()
        if q and not self._loading:
            t = self.title_edit.text().strip()
            if t and t != q["title"]:
                q["title"] = t
                self.schedule_refresh()

    def on_desc_changed(self):
        q = self.current_quest()
        if q and not self._loading:
            q["desc"] = self.desc_edit.toPlainText()
            self.store.save()

    def add_subtask(self):
        q = self.current_quest()
        t = self.sub_add.text().strip()
        if q and t:
            q["subtasks"].append({"text": t, "done": False})
            self.sub_add.clear()
            self.schedule_refresh()

    def on_subtask_changed(self, item):
        q = self.current_quest()
        if q and not self._loading:
            row = self.sub_list.row(item)
            q["subtasks"][row]["done"] = item.checkState() == Qt.CheckState.Checked
            self.schedule_refresh()

    def subtask_menu(self, pos):
        item = self.sub_list.itemAt(pos)
        q = self.current_quest()
        if item is None or q is None:
            return
        menu = QMenu(self)
        a = menu.addAction("Delete task")
        if menu.exec(self.sub_list.mapToGlobal(pos)) is a:
            del q["subtasks"][self.sub_list.row(item)]
            self.schedule_refresh()

    def on_move_chosen(self, index):
        cid = self.move_combo.itemData(index)
        q = self.current_quest()
        if cid and q:
            self.move(q["id"], cid)


_window = None


def main():
    global _window
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyleSheet(QSS)
    _window = MainWindow()
    _window.show()
    return app.exec()


if __name__ == "__main__":
    main()
