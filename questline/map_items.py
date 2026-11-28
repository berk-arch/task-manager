"""Things drawn on the quest map: quest cards, dependency arrows and the zoomable view."""
import math

from PySide6.QtCore import Qt, QRectF, QPointF, QTimer
from PySide6.QtGui import (QColor, QPen, QPainter, QPainterPath, QPainterPathStroker,
                           QPolygonF, QFont, QFontMetrics, QFontMetricsF, QImage)
from PySide6.QtWidgets import QFrame, QGraphicsView, QGraphicsItem, QGraphicsPathItem

from .config import NODE_W, NODE_H, GRID, HOVER_GROW, PORT_HIT, IMPORTANCE, JIRA_SUFFIX
from .textfit import fit, suffix_x
from .theme import (BG, TEXT, MUTED, TEAL, AMBER, SIDE, BLUE, WAIT_FILL, RED, STATUS_STYLE,
                    DUE_STYLE, IMPORTANCE_STYLE, DUE_TINT, GLOW, LOW_TITLE, JIRA, blend)

PORT_POS = {"left": QPointF(0, NODE_H / 2), "right": QPointF(NODE_W, NODE_H / 2),
            "top": QPointF(NODE_W / 2, 0), "bottom": QPointF(NODE_W / 2, NODE_H)}
PORT_DIR = {"left": QPointF(-1, 0), "right": QPointF(1, 0),       # outward direction
            "top": QPointF(0, -1), "bottom": QPointF(0, 1)}


# Card layout (card units). Title: up to 3 lines; bottom row: status / category / task count.
TITLE_BOX = QRectF(14, 6, NODE_W - 22, 41)      # left of 14 leaves room for the category stripe
BOTTOM_Y, BOTTOM_H = 47, 14
TITLE_SIZES = (9.5, 8.5, 7.5)                   # tried in order; 7.5 pt allows a third line
GLOW_RECT = TITLE_BOX.adjusted(-7, -7, 7, 7)    # area repainted when only the glow pulses

_fit_cache = {}


def fit_card_title(title, jira=False):
    """(font, lines, line_height, complete) for a card title; cached per title text.
    With jira=True room is kept on the last line for the "| J" tag."""
    key = (title, bool(jira))
    if key not in _fit_cache:
        if len(_fit_cache) > 2000:
            _fit_cache.clear()
        _fit_cache[key] = fit(title, "Segoe UI", TITLE_SIZES, TITLE_BOX.width(), TITLE_BOX.height(),
                              suffix=JIRA_SUFFIX if jira else "")
    return _fit_cache[key]


def card_fill(status, waiting, due_state):
    """Card background: status colour, tinted by the deadline. Done cards are never tinted;
    locked ones get a dimmed tint."""
    fill = WAIT_FILL if waiting else STATUS_STYLE[status][0]
    tint = DUE_TINT.get(due_state)
    if status == "done" or tint is None:
        return fill
    return blend(STATUS_STYLE["locked"][0], tint, 0.55) if status == "locked" else tint


def title_glow(importance, status):
    """(colour, strength 0..1) of the title glow, or None. Critical also pulses gently."""
    if status == "done" or importance not in GLOW:
        return None
    strength = 1.0 if importance == 3 else 0.6
    if status == "locked":
        strength *= 0.5
    return GLOW[importance], strength


def port_curve(a, dir_a, b, dir_b):
    """Smooth line leaving point a along dir_a and arriving at b from dir_b."""
    dist = math.hypot(b.x() - a.x(), b.y() - a.y())
    k = max(30.0, dist / 2.5)
    path = QPainterPath()
    path.moveTo(a)
    path.cubicTo(a + dir_a * k, b + dir_b * k, b)
    return path


class QuestNode(QGraphicsItem):
    """A quest card. `ctl` is the main window: it receives moves and link drags."""

    def __init__(self, qid, store, ctl):
        super().__init__()
        self.qid, self.store, self.ctl = qid, store, ctl
        self.ports = store.ports(qid)
        self.target_port = None     # set while a line is dragged and this dot would accept it
        self.source_port = None     # set on the card the line is dragged from
        self.linking = False
        self.edges = []
        self.pulse = 0.0
        # Hover only changes how the card is painted, never its geometry, so the
        # connection dots stay exactly where the cursor is aiming.
        self.hover_on = False
        self.hover_t = 0.0          # 0..1 hover progress (grow / glow / brightness)
        self.hover_port = None      # dot currently under the cursor
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable
                      | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
                      | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        q = store.quests[qid]
        self.title, self.kind = q["title"], q["kind"]
        self.status = store.status(qid)
        self.cat_name = q.get("category", "")
        self.cat_color = store.cat_color(self.cat_name) if self.cat_name else None
        self.waiting = bool(q.get("waiting")) and not q["done"]
        self.waiting_on = q.get("waiting_on", "")
        subs = q["subtasks"]
        self.sub = (sum(1 for s in subs if s["done"]), len(subs))
        self.importance = q["importance"]
        self.jira, self.jira_url = bool(q.get("jira")), q.get("jira_url", "")
        self.jira_hot = False       # Ctrl held while the cursor is over "| J"
        self.glow_phase = 0.0
        self.title_fit = fit_card_title(self.title, self.jira)
        self.layout_title()
        self.setPos(q["x"], q["y"])
        self.refresh_due()

    def layout_title(self):
        """Baseline of each title line, the text outline used for the glow,
        and the clickable "| J" area."""
        font, lines, lh, _complete = self.title_fit
        fm = QFontMetricsF(font)
        lines = lines or [""]
        y = TITLE_BOX.top() + (TITLE_BOX.height() - lh * len(lines)) / 2     # centred vertically
        off = (lh - fm.height()) / 2 + fm.ascent()
        self.title_lines = []
        self.title_path = QPainterPath()
        for line in lines:
            pt = QPointF(TITLE_BOX.left(), y + off)
            self.title_lines.append((pt, line))
            if line:
                self.title_path.addText(pt, font, line)
            y += lh
        self.jira_rect = self.jira_pos = None
        if self.jira:
            pt, last = self.title_lines[-1]
            x = pt.x() + suffix_x(fm, last)
            self.jira_pos = QPointF(x, pt.y())
            self.jira_rect = QRectF(x - 3, pt.y() - fm.ascent() - 2,
                                    fm.horizontalAdvance(JIRA_SUFFIX) + 6, fm.height() + 4)

    def over_jira(self, pos):
        return self.jira_rect is not None and self.jira_rect.contains(pos)

    def refresh_due(self, now=None):
        """Recompute everything that depends on the clock (called on build and every minute).
        Returns True if anything visible changed."""
        st, qid = self.store, self.qid
        old = (getattr(self, "due_state", None), getattr(self, "due_label", None))
        self.due_state = st.due_state(qid, now)
        self.due_label = st.due_label(qid, now) if self.due_state != "none" else ""
        self.days_left = st.days_left(qid, now)
        self.at_risk = st.at_risk(qid, now)
        tip = [self.title, STATUS_STYLE[self.status][2] + (" (side quest)" if self.kind == "side" else "")]
        if st.quests[qid]["due"]:
            tip.append(st.due_long(qid, now))
        if self.at_risk:
            tip.append("Warning: still locked by unfinished required quests")
        if self.importance != 1:
            tip.append("Importance: " + IMPORTANCE[self.importance])
        if self.cat_name:
            tip.append("Category: " + self.cat_name)
        if self.waiting:
            tip.append("Needs input from: " + (self.waiting_on or "someone else"))
        if self.jira:
            tip.append(("Jira: " + self.jira_url + "   (Ctrl+click | J to open)") if self.jira_url
                       else "Jira task, no link yet (Ctrl+click | J to add one)")
        self.setToolTip("\n".join(tip))
        changed = old != (self.due_state, self.due_label)
        if changed:
            self.update()
        return changed

    def boundingRect(self):
        return QRectF(-PORT_HIT - 2, -PORT_HIT - 2, NODE_W + 2 * PORT_HIT + 4, NODE_H + 2 * PORT_HIT + 4)

    def shape(self):                    # the card plus its connection dots
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, NODE_W, NODE_H), 10, 10)
        for p in self.ports:
            path.addEllipse(PORT_POS[p], PORT_HIT, PORT_HIT)
        return path

    def port_at(self, pos):
        """Which connection dot (if any) is under this point (card coordinates)."""
        for p in self.ports:
            c = PORT_POS[p]
            if math.hypot(pos.x() - c.x(), pos.y() - c.y()) <= PORT_HIT:
                return p
        return None

    def port_scene_pos(self, port):
        return self.mapToScene(PORT_POS[port])

    def pulses(self):
        return self.status == "available" and self.kind == "main" and not self.waiting

    def hoverEnterEvent(self, ev):
        self.hover_on = True
        self.setZValue(10)              # draw the highlighted quest above its neighbours
        self.set_hover_port(self.port_at(ev.pos()))
        super().hoverEnterEvent(ev)

    def hoverLeaveEvent(self, ev):
        self.hover_on = False
        self.set_hover_port(None)
        self.set_jira_hot(False)
        super().hoverLeaveEvent(ev)

    def hoverMoveEvent(self, ev):
        self.set_hover_port(self.port_at(ev.pos()))
        self.set_jira_hot(bool(ev.modifiers() & Qt.KeyboardModifier.ControlModifier)
                          and self.over_jira(ev.pos()))
        super().hoverMoveEvent(ev)

    def set_jira_hot(self, hot):
        if hot != self.jira_hot:
            self.jira_hot = hot
            self.update()

    def set_hover_port(self, port):
        if port != self.hover_port:
            self.hover_port = port
            self.setCursor(Qt.CursorShape.CrossCursor if port else Qt.CursorShape.PointingHandCursor)
            self.update()

    def mousePressEvent(self, ev):
        if (ev.button() == Qt.MouseButton.LeftButton and self.over_jira(ev.pos())
                and ev.modifiers() & Qt.KeyboardModifier.ControlModifier):
            ev.accept()                 # Ctrl+click on "| J": open the Jira link (after the click,
            qid, ctl = self.qid, self.ctl       # since it may show a dialog or rebuild the map)
            QTimer.singleShot(0, lambda: ctl.open_jira(qid))
            return
        port =self.port_at(ev.pos()) if ev.button() == Qt.MouseButton.LeftButton else None
        if port:                        # start dragging a new link instead of moving the card
            self.linking = True
            ev.accept()
            self.ctl.link_start(self, port)
            return
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        if self.linking:
            self.ctl.link_move(ev.scenePos())
            return
        super().mouseMoveEvent(ev)

    def animate(self):
        """Called ~60 times a second: ease the hover effect in / out."""
        target = 1.0 if self.hover_on else 0.0
        if self.hover_t == target:
            return
        self.hover_t += (target - self.hover_t) * 0.22
        if abs(target - self.hover_t) < 0.01:
            self.hover_t = target
        if self.hover_t == 0.0:
            self.setZValue(0)
        self.update()

    def paint(self, p, option, widget=None):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill, border, label = STATUS_STYLE[self.status]
        if self.waiting:
            fill, border = WAIT_FILL, BLUE
            label = ("Waiting on " + self.waiting_on) if self.waiting_on else "Waiting for input"
        elif self.kind == "side" and self.status != "locked":
            border = SIDE
        t = self.hover_t
        g = HOVER_GROW * t              # painted grow only; dots and hit areas don't move
        r = QRectF(-g, -g, NODE_W + 2 * g, NODE_H + 2 * g)

        glow_a = 70 * t
        if self.pulses():
            glow_a += 35 + 35 * math.sin(self.pulse)
        if glow_a > 1:
            glow = QColor(border)
            glow.setAlpha(int(min(glow_a, 200)))
            p.setPen(QPen(glow, 8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, 10, 10)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(card_fill(self.status, self.waiting, self.due_state)).lighter(100 + int(20 * t)))
        p.drawRoundedRect(r, 10, 10)

        if self.cat_color:                  # coloured category stripe on the left edge
            p.save()
            clip = QPainterPath()
            clip.addRoundedRect(r, 10, 10)
            p.setClipPath(clip)
            c = QColor(self.cat_color)
            c.setAlpha(120 if self.status == "locked" else 255)
            p.fillRect(QRectF(r.left(), r.top(), 6, r.height()), c)
            p.restore()

        pen = QPen(QColor(border), (3 if self.isSelected() else 1.5) + t)
        if self.status == "locked":
            pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 10, 10)

        # ---- title: up to 3 lines, font shrinks to fit (layout computed once in __init__)
        font = self.title_fit[0]
        glow = title_glow(self.importance, self.status)
        if glow:
            col, strength = glow
            if self.importance == 3:        # Critical: gentle pulse
                strength *= 0.75 + 0.25 * math.sin(self.glow_phase)
            self.paint_glow(p, col, strength)
        p.setFont(font)
        if self.status == "locked":
            p.setPen(QColor("#8d98a6"))
        else:
            p.setPen(QColor(LOW_TITLE if self.importance == 0 and self.status != "done" else TEXT))
        for pt, line in self.title_lines:
            p.drawText(pt, line)
        if self.jira:
            jf = QFont(font)
            jf.setUnderline(self.jira_hot)
            p.setFont(jf)
            jc = QColor(JIRA)
            if self.status == "locked":
                jc.setAlpha(150)
            p.setPen(jc)
            p.drawText(self.jira_pos, JIRA_SUFFIX)

        # ---- bottom row: [!!] [clock] status · category ......... 2/3
        f2 = QFont("Segoe UI")
        f2.setPointSizeF(7.5)
        p.setFont(f2)
        fm = QFontMetrics(f2)
        row = QRectF(TITLE_BOX.left(), BOTTOM_Y, TITLE_BOX.width(), BOTTOM_H)
        mid = row.center().y()
        counter = "%d/%d" % self.sub if self.sub[1] else ""
        cw = fm.horizontalAdvance(counter) + 6 if counter else 0
        x0 = row.left()
        mark, mark_col = IMPORTANCE_STYLE.get(self.importance, ("", MUTED))
        if mark and not (self.status == "done" and self.importance == 0):
            fb = QFont(f2)
            fb.setBold(True)
            p.setFont(fb)
            p.setPen(QColor(mark_col))
            p.drawText(QRectF(x0, row.top(), 40, row.height()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, mark)
            x0 += QFontMetrics(fb).horizontalAdvance(mark) + 4
            p.setFont(f2)
        if self.waiting:                    # small clock: waiting on someone else
            c = QPointF(x0 + 4.5, mid)
            p.setPen(QPen(QColor(BLUE), 1.2))
            p.setBrush(QColor(WAIT_FILL))
            p.drawEllipse(c, 4.5, 4.5)
            p.drawLine(c, c + QPointF(0, -3))
            p.drawLine(c, c + QPointF(2.5, 1))
            x0 += 13
        p.setPen(QColor(BLUE) if self.waiting else QColor(MUTED))
        text = ("Side · " if self.kind == "side" else "") + label
        if self.cat_name:
            text += " · " + self.cat_name
        avail = row.right() - x0 - cw
        text = fm.elidedText(text, Qt.TextElideMode.ElideRight, int(avail))
        p.drawText(QRectF(x0, row.top(), avail, row.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        if counter:
            p.setPen(QColor(MUTED))
            p.drawText(row, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, counter)

        if self.due_label:
            self.paint_due_badge(p, r)
        self.paint_ports(p, border)

    def paint_glow(self, p, col, strength):
        """Soft glow around the title. Stroking the text outline is slow (it was most of every
        frame), so it is drawn once into an image at the current zoom and then reused; the
        pulse only changes the image's opacity."""
        scale = p.worldTransform().m11() * (p.device().devicePixelRatioF() if p.device() else 1.0)
        scale = max(0.25, min(scale, 6.0))
        key = (col, round(scale, 3))
        if getattr(self, "_glow_key", None) != key:
            area = TITLE_BOX.adjusted(-6, -6, 6, 6)
            img = QImage(max(1, math.ceil(area.width() * scale)), max(1, math.ceil(area.height() * scale)),
                         QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(Qt.GlobalColor.transparent)
            ip = QPainter(img)
            ip.setRenderHint(QPainter.RenderHint.Antialiasing)
            ip.scale(scale, scale)
            ip.translate(-area.left(), -area.top())
            for width, alpha in ((8.0, 35), (5.0, 60), (2.4, 75)):
                c = QColor(col)
                c.setAlpha(alpha)
                ip.strokePath(self.title_path, QPen(c, width, Qt.PenStyle.SolidLine,
                                                    Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            ip.end()
            self._glow_key, self._glow_img, self._glow_area = key, img, area
        p.save()
        p.setOpacity(p.opacity() * strength)
        p.drawImage(self._glow_area, self._glow_img)
        p.restore()

    def paint_due_badge(self, p, r):
        """Deadline pill sitting on the top edge, right side."""
        fill, edge, txt = DUE_STYLE[self.due_state if self.due_state in DUE_STYLE else "later"]
        f = QFont("Segoe UI")
        f.setPointSizeF(7.5)
        f.setBold(True)
        fm = QFontMetrics(f)
        w = fm.horizontalAdvance(self.due_label) + 14
        box = QRectF(r.right() - 10 - w, r.top() - 10, w, 16)
        pen = QPen(QColor(RED if self.at_risk else edge), 1.4)
        if self.at_risk:                    # locked but due soon: dashed red outline
            pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(QColor(fill))
        p.drawRoundedRect(box, 8, 8)
        p.setFont(f)
        p.setPen(QColor(txt))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, self.due_label)

    def paint_ports(self, p, border):
        """Dots appear on hover; while a line is dragged only the dots that accept it light up."""
        dragging = self.ctl.link_active()
        for port in self.ports:
            c = PORT_POS[port]
            if port == self.target_port:
                glow = QColor(TEAL)
                glow.setAlpha(90)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(glow)
                p.drawEllipse(c, 11, 11)
                p.setPen(QPen(QColor(TEAL), 2))
                p.setBrush(QColor(TEAL))
                p.drawEllipse(c, 6, 6)
            elif port == self.source_port:
                p.setPen(QPen(QColor(AMBER), 2))
                p.setBrush(QColor(AMBER))
                p.drawEllipse(c, 6, 6)
            elif not dragging and port == self.hover_port:      # "you can grab this"
                col = QColor(SIDE if port in ("top", "bottom") else border)
                halo = QColor(col)
                halo.setAlpha(70)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(halo)
                p.drawEllipse(c, 12, 12)
                p.setPen(QPen(col, 2))
                p.setBrush(col)
                p.drawEllipse(c, 6.5, 6.5)
            elif not dragging and self.hover_t > 0.05:
                col = QColor(SIDE if port in ("top", "bottom") else border)
                col.setAlpha(int(255 * self.hover_t))
                p.setPen(QPen(col, 1.6))
                p.setBrush(QColor(BG))
                p.drawEllipse(c, 5, 5)

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            for e in self.edges:
                e.update_path()
        return super().itemChange(change, value)

    def mouseReleaseEvent(self, ev):
        if self.linking:
            self.linking = False
            self.ctl.link_drop(ev.scenePos())
            return
        super().mouseReleaseEvent(ev)
        x = round(self.pos().x() / GRID) * GRID
        y = round(self.pos().y() / GRID) * GRID
        self.setPos(x, y)
        self.ctl.on_moved(self.qid, x, y)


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
