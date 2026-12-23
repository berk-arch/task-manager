"""Things drawn on the quest map: quest cards, dependency arrows and the zoomable view."""
import json
import math
import time

from PySide6.QtCore import Qt, QRectF, QPointF, QTimer
from PySide6.QtGui import (QColor, QPen, QPainter, QPainterPath, QPainterPathStroker,
                           QPolygonF, QFont, QFontMetrics, QFontMetricsF)
from PySide6.QtWidgets import QFrame, QGraphicsView, QGraphicsItem, QGraphicsPathItem

from .config import NODE_W, NODE_H, HOVER_GROW, PORT_HIT, IMPORTANCE, JIRA_SUFFIX
from .textfit import fit, suffix_x
from .icons import draw_bell, draw_link
from .eggs_ui import shine_band
from . import motion
from .theme import (SENT, CANCEL_TITLE, BG, TEXT, MUTED, TEAL, AMBER, SIDE, BLUE, WAIT_FILL, RED, STATUS_STYLE,
                    DUE_STYLE, IMPORTANCE_STYLE, DUE_TINT, LOW_TITLE, JIRA, blend, LOCKED_TITLE,
                    BADGE_EDGE, BADGE_TEXT, ARROW_OFF, ARROW_WAIT, GRID)

PORT_POS = {"left": QPointF(0, NODE_H / 2), "right": QPointF(NODE_W, NODE_H / 2),
            "top": QPointF(NODE_W / 2, 0), "bottom": QPointF(NODE_W / 2, NODE_H)}
PORT_DIR = {"left": QPointF(-1, 0), "right": QPointF(1, 0),       # outward direction
            "top": QPointF(0, -1), "bottom": QPointF(0, 1)}


# Card layout (card units). Title: up to 3 lines; bottom row: status / category / task count.
FLASH_S = 0.6           # v0.24: a card just done flashes, one just unlocked pulses once
SHINE_S = 1.0           # the shimmer lasts 1 second by the clock (fewer frames on a slow PC)
clock = time.monotonic  # tests replace it
TITLE_BOX = QRectF(14, 6, NODE_W - 22, 41)      # left of 14 leaves room for the category stripe
BOTTOM_Y, BOTTOM_H = 47, 14
TITLE_SIZES = (9.5, 8.5, 7.5)                   # tried in order; 7.5 pt allows a third line

_fit_cache = {}
MARK = {"done": "✓", "cancelled": "✗"}     # in link lists: done / cancelled / open (○)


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
    if status in ("done", "cancelled") or tint is None:
        return fill
    return blend(STATUS_STYLE["locked"][0], tint, 0.55) if status == "locked" else tint


def port_curve(a, dir_a, b, dir_b):
    """Smooth line leaving point a along dir_a and arriving at b from dir_b."""
    dist = math.hypot(b.x() - a.x(), b.y() - a.y())
    k = max(30.0, dist / 2.5)
    path = QPainterPath()
    path.moveTo(a)
    path.cubicTo(a + dir_a * k, b + dir_b * k, b)
    return path


def card_key(store, q, links):
    """Everything a card shows, in one comparable value: if it is the same as last time, the
    card can stay as it is. `links` = store.outside_links(q["id"])."""
    st = store
    other = tuple((o, st.status(o), st.quests[o]["title"], st.chapter_name(o))
                  for o in links[0] + links[1])
    held = tuple(st.held_by(q["id"])) if st.status(q["id"]) == "locked" else ()
    return (json.dumps(q, sort_keys=True, default=str), st.status(q["id"]),
            st.cat_color(q.get("category", "")), st.reminder_waiting(q["id"]), other, held)


def diamond(c, r):
    """A diamond around point c (a milestone: the card's corner, the timeline)."""
    path = QPainterPath()
    path.addPolygon(QPolygonF([c + QPointF(0, -r), c + QPointF(r, 0), c + QPointF(0, r),
                               c + QPointF(-r, 0)]))
    path.closeSubpath()
    return path


class QuestNode(QGraphicsItem):
    """A quest card. `ctl` is the main window: it receives moves and link drags."""

    def __init__(self, qid, store, ctl, links=None, key=None):
        """`links` = store.outside_links(qid) if already known; `key` = card_key() of what was
        drawn, so a redraw can keep this card when nothing it shows has changed."""
        super().__init__()
        self.key = key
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
        self.hover_t = 0.0          # 0..1 hover progress (grow / brightness)
        self.hover_port = None      # dot currently under the cursor
        self.shine = 0.0            # easter egg (v0.22): golden shimmer, 1 -> 0 over SHINE_S
        self.shine_from = 0.0       # when it started (clock())
        self.flash = 0.0            # v0.24: 1 -> 0 over FLASH_S after done / unlocked
        self.flash_kind = None      # "done" or "open"
        self.flash_from = 0.0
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
        self.waiting = bool(q.get("waiting")) and self.status not in ("done", "cancelled")
        # v0.24.3: a small target when it says what finishing it needs (filled: Result written)
        self.done_when = bool(q.get("done_when_on") and q.get("done_when", "").strip())
        self.milestone = bool(q.get("milestone"))            # v0.27: diamond on the corner
        self.has_result = bool(q.get("result", "").strip())
        self.cancel_note = q["cancel_note"]
        self.waiting_on = q.get("waiting_on", "")
        self.from_name = q["from_name"] if q.get("incoming") else ""    # from a teammate (v0.23.1)
        self.sent = ("" if not q.get("sent_to") or self.status in ("done", "cancelled") else
                     "↩ sent back by %s" % q["sent_to"] if q["sent_state"] == "returned" else
                     "→ %s · %s" % (q["sent_to"], q["sent_state"]))
        held = store.held_by(qid) if self.status == "locked" else []     # v0.23.3
        self.held = "Waits for " + ", ".join(held) if held else ""
        subs = q["subtasks"]
        self.sub = (sum(1 for s in subs if s["done"]), len(subs))
        self.importance = q["importance"]
        self.jira, self.jira_url = bool(q.get("jira")), q.get("jira_url", "")
        self.jira_hot = False       # Ctrl held while the cursor is over "| J"
        # links to quests in other chapters (Phase 9): shown as a small badge on the top edge
        self.out_waits, self.out_blocks = links if links is not None else store.outside_links(qid)
        self.title_fit = fit_card_title(self.title, self.jira)
        self.layout_title()
        self.setPos(q["x"], q["y"])
        self.refresh_due()

    def layout_title(self):
        """Baseline of each title line and the clickable "| J" area."""
        font, lines, lh, _complete = self.title_fit
        fm = QFontMetricsF(font)
        lines = lines or [""]
        y = TITLE_BOX.top() + (TITLE_BOX.height() - lh * len(lines)) / 2     # centred vertically
        off = (lh - fm.height()) / 2 + fm.ascent()
        self.title_lines = []
        for line in lines:
            self.title_lines.append((QPointF(TITLE_BOX.left(), y + off), line))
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
        old = (getattr(self, "due_state", None), getattr(self, "due_label", None),
               getattr(self, "remind_label", None))
        self.due_state = st.due_state(qid, now)
        self.due_label = st.due_label(qid, now) if self.due_state != "none" else ""
        self.days_left = st.days_left(qid, now)
        self.at_risk = st.at_risk(qid, now)
        self.remind_label = (st.short_stamp(st.quests[qid]["remind_at"], now)
                             if st.reminder_waiting(qid) else "")
        tip = [self.title, STATUS_STYLE[self.status][2] + (" (side quest)" if self.kind == "side" else "")]
        if self.status == "cancelled":
            tip.append("Cancelled %s%s   (right-click → Restore quest)" % (
                st.long_stamp(st.quests[qid]["cancelled"][:16]),
                (": " + self.cancel_note) if self.cancel_note else ""))
        if st.quests[qid]["due"]:
            tip.append(st.due_long(qid, now))
        if self.at_risk:
            tip.append("Warning: still locked by unfinished required quests")
        if self.importance != 1:
            tip.append("Importance: " + IMPORTANCE[self.importance])
        if self.cat_name:
            tip.append("Category: " + self.cat_name)
        if self.milestone:
            tip.append("Milestone   (Ctrl+L: the timeline)")
        if self.waiting:
            tip.append("Needs input from: " + (self.waiting_on or "someone else"))
        if self.jira:
            tip.append(("Jira: " + self.jira_url + "   (Ctrl+click | J to open)") if self.jira_url
                       else "Jira task, no link yet (Ctrl+click | J to add one)")
        if self.remind_label:
            tip.append("Reminder: " + st.long_stamp(st.quests[qid]["remind_at"]))
        for head, ids in (("Waits for (other chapter):", self.out_waits),
                          ("Blocks (other chapter):", self.out_blocks)):
            if ids:
                tip.append(head)
                for o in ids:
                    oq = st.quests[o]
                    tip.append("   %s %s  · %s" % (MARK.get(st.status(o), "○"), oq["title"],
                                                   st.chapter_name(o)))
        if self.out_waits or self.out_blocks:
            tip.append("(click the link badge to go there)")
        self.setToolTip("\n".join(tip))
        changed = old != (self.due_state, self.due_label, self.remind_label)
        if changed:
            self.update()
        return changed

    def boundingRect(self):
        return QRectF(-PORT_HIT - 2, -PORT_HIT - 2, NODE_W + 2 * PORT_HIT + 4, NODE_H + 2 * PORT_HIT + 4)

    def link_count(self):
        return len(self.out_waits) + len(self.out_blocks)

    def badge_rect(self, g=0.0):
        """Where the link badge sits (top edge, left, after the bell), or None."""
        n = self.link_count()
        if not n:
            return None
        x = 12 + (24 if self.remind_label else 0) - g
        return QRectF(x, -8 - g, 22 + 7 * len(str(n)), 14)

    def shape(self):                    # the card plus its connection dots
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, NODE_W, NODE_H), 10, 10)
        b = self.badge_rect()
        if b is not None:
            path.addRoundedRect(b, 7, 7)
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
        """Available main quests 'breathe' slowly (never in Calm mode)."""
        return (self.status == "available" and self.kind == "main" and not self.waiting
                and not self.ctl.calm)

    def hoverEnterEvent(self, ev):
        self.hover_on = True
        self.ctl.wake_anim()
        self.setZValue(10)              # draw the highlighted quest above its neighbours
        self.set_hover_port(self.port_at(ev.pos()))
        super().hoverEnterEvent(ev)

    def hoverLeaveEvent(self, ev):
        self.hover_on = False
        self.ctl.wake_anim()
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
        b = self.badge_rect()
        if ev.button() == Qt.MouseButton.LeftButton and b is not None and b.contains(ev.pos()):
            ev.accept()                 # link badge: go to the quest in the other chapter
            qid, ctl, gpos = self.qid, self.ctl, ev.screenPos()
            QTimer.singleShot(0, lambda: ctl.link_badge(qid, gpos))
            return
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
        super().mouseMoveEvent(ev)         # Qt moves every selected card together
        if ev.buttons() & Qt.MouseButton.LeftButton:
            self.ctl.drag_moved(self, bool(ev.modifiers() & Qt.KeyboardModifier.AltModifier))

    def animate(self):
        """Called ~60 times a second while anything moves: ease the hover effect in / out
        (in Calm mode it switches at once). Returns True while it is still changing."""
        shining = self.shine > 0
        if shining:                     # the secret code's shimmer (one second)
            self.shine = max(0.0, 1.0 - (clock() - self.shine_from) / SHINE_S)
            self.update()
        if self.flash > 0:              # v0.24: just done / just unlocked
            self.flash = max(0.0, 1.0 - (clock() - self.flash_from) / FLASH_S)
            self.update()
            shining = True
        target = 1.0 if self.hover_on else 0.0
        if self.hover_t == target:
            return shining
        self.hover_t += (target - self.hover_t) * 0.22
        if self.ctl.calm or abs(target - self.hover_t) < 0.01:
            self.hover_t = target
        if self.hover_t == 0.0:
            self.setZValue(0)
        self.update()
        return self.hover_t != target or shining

    def paint(self, p, option, widget=None):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        _fill, border, label = STATUS_STYLE[self.status]     # fill: see card_fill()
        if self.waiting:
            border = BLUE
            label = ("Waiting on " + self.waiting_on) if self.waiting_on else "Waiting for input"
        elif self.kind == "side" and self.status not in ("locked", "cancelled"):
            border = SIDE
        if self.from_name and self.status not in ("done", "cancelled"):
            border, label = AMBER, "New from " + self.from_name
        elif self.sent:                     # sent to a teammate (v0.23.2): outline + who / state
            border, label = SENT, self.sent
        elif self.held:                     # locked by quests teammates have (v0.23.3)
            label = self.held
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
            c.setAlpha(120 if self.status == "locked" else 70 if self.status == "cancelled" else 255)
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
        p.setFont(font)
        if self.status == "cancelled":
            font = QFont(font)
            font.setStrikeOut(True)
            p.setFont(font)
            p.setPen(QColor(CANCEL_TITLE))
        elif self.status == "locked":
            p.setPen(QColor(LOCKED_TITLE))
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
        if self.done_when:                  # v0.24.3: "Done when" set
            c = QPointF(x0 + 4.5, mid)
            col = QColor(TEAL if self.has_result or self.status == "done" else AMBER)
            p.setPen(QPen(col, 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, 4.2, 4.2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawEllipse(c, 1.8 if not self.has_result else 2.6, 1.8 if not self.has_result else 2.6)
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

        if self.status == "cancelled":
            self.paint_cancel_badge(p, r)
        elif self.due_label:
            self.paint_due_badge(p, r)
        if self.remind_label:               # small bell on the top edge, left: a reminder is set
            box = QRectF(r.left() + 12, r.top() - 8, 18, 14)
            p.setPen(QPen(QColor(AMBER), 1.2))
            p.setBrush(QColor(BG))
            p.drawRoundedRect(box, 7, 7)
            draw_bell(p, box.adjusted(4, 2, -4, -2), AMBER, 1.1)
        box = self.badge_rect(g)
        if box is not None:                 # link badge: linked to quests in other chapters
            p.setPen(QPen(QColor(TEAL), 1.2))
            p.setBrush(QColor(BG))
            p.drawRoundedRect(box, 7, 7)
            draw_link(p, QRectF(box.left() + 5, box.top() + 3, 11, 8), TEAL, 1.1)
            f = QFont("Segoe UI")
            f.setPointSizeF(7)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(TEAL))
            p.drawText(QRectF(box.left() + 16, box.top(), box.width() - 18, box.height()),
                       Qt.AlignmentFlag.AlignCenter, str(self.link_count()))
        if self.milestone:                  # v0.27: a diamond on the top left corner
            p.setPen(QPen(QColor(BG), 2))
            p.setBrush(QColor(border))
            p.drawPath(diamond(QPointF(r.left() + 3, r.top() + 3), 8))
        self.paint_ports(p, border)
        if self.shine > 0:
            shine_band(p, r, self.shine)
        if self.flash > 0:
            self.paint_flash(p, r)

    def start_shine(self):
        self.shine, self.shine_from = 1.0, clock()

    def react(self, was):
        """A redrawn card whose status just changed (v0.24): done flashes, newly available
        pulses once. Nothing in Calm mode, and nothing for a card that is new on the map."""
        if was is None or was == self.status or not motion.on() or self.ctl.calm:
            return
        if self.status == "done":
            self.flash_kind = "done"
        elif was == "locked" and self.status == "available":
            self.flash_kind = "open"
        else:
            return
        self.flash, self.flash_from = 1.0, clock()
        self.ctl.wake_anim()

    def paint_flash(self, p, r):
        """Done: a teal light over the card that fades. Unlocked: an amber ring that grows
        out from the card and fades."""
        f = self.flash
        p.save()
        if self.flash_kind == "done":
            c = QColor(TEAL)
            c.setAlpha(int(110 * f))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(r, 10, 10)
        else:
            g = 14 * (1 - f)
            c = QColor(AMBER)
            c.setAlpha(int(220 * f))
            p.setPen(QPen(c, 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(-g, -g, g, g), 10 + g, 10 + g)
        p.restore()

    def paint_cancel_badge(self, p, r):
        """"Cancelled" pill on the top edge, right side (where the deadline badge would be)."""
        f = QFont("Segoe UI")
        f.setPointSizeF(7.5)
        f.setBold(True)
        w = QFontMetrics(f).horizontalAdvance("Cancelled") + 14
        box = QRectF(r.right() - 10 - w, r.top() - 10, w, 16)
        p.setPen(QPen(QColor(BADGE_EDGE), 1.2))
        p.setBrush(QColor(BG))
        p.drawRoundedRect(box, 8, 8)
        p.setFont(f)
        p.setPen(QColor(BADGE_TEXT))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, "Cancelled")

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
        self.ctl.drag_finished(self)       # grid snap + save, for every card that moved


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
        elif src.status == "cancelled":                 # no longer blocks: faint grey
            pen = QPen(QColor(ARROW_OFF), 1.6, Qt.PenStyle.DotLine)
        else:
            pen = QPen(QColor(ARROW_WAIT), 2, Qt.PenStyle.DashLine)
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
        p.setPen(QPen(QColor(GRID), 1.6))
        left, top = int(rect.left()) - int(rect.left()) % step, int(rect.top()) - int(rect.top()) % step
        for x in range(left, int(rect.right()) + step, step):
            for y in range(top, int(rect.bottom()) + step, step):
                p.drawPoint(x, y)

    def wheelEvent(self, ev):
        f = 1.15 if ev.angleDelta().y() > 0 else 1 / 1.15
        if 0.3 <= self.transform().m11() * f <= 2.5:
            self.scale(f, f)

    def mousePressEvent(self, ev):
        # Ctrl+drag on empty space draws a selection box; a plain drag still pans.
        if (ev.button() == Qt.MouseButton.LeftButton
                and ev.modifiers() & Qt.KeyboardModifier.ControlModifier
                and not isinstance(self.itemAt(ev.position().toPoint()), QuestNode)):
            self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        super().mousePressEvent(ev)

    def mouseReleaseEvent(self, ev):
        super().mouseReleaseEvent(ev)
        if self.dragMode() != QGraphicsView.DragMode.ScrollHandDrag:
            self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)

    def keyPressEvent(self, ev):
        on_key = getattr(self, "on_key", None)      # easter egg: the secret code (v0.22)
        if on_key is not None and not ev.modifiers() & ~Qt.KeyboardModifier.KeypadModifier:
            on_key(ev.key())
        super().keyPressEvent(ev)

    def contextMenuEvent(self, ev):
        self.on_context(self.itemAt(ev.pos()), ev.globalPos(), self.mapToScene(ev.pos()))
