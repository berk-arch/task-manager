"""Part names on the real widgets, and the labelled pictures of the F1 help "Parts" page (Phase 14).

`name_main_window()` and `name_mini()` give each widget its part name (see parts.py). The help
page grabs the real windows when it opens and draws numbered badges on top, so the picture is
never out of date and no image files are needed. Nothing here runs while you work, only when
the Parts page is opened.
"""
from html import escape

from PySide6.QtCore import Qt, QRect, QRectF, QPoint, QPointF
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QFrame, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from . import parts
from .config import NODE_W, NODE_H
from .theme import TEXT, MUTED, AMBER, BORDER, HELP_BACK

BADGE = "#ffcc33"
OUTLINE = "#ffcc33"
PICTURE_W = 860                 # pictures are scaled down to this width


# ---------------------------------------------------------------- naming the widgets

def _button(parent, text):
    return next(b for b in parent.findChildren(QPushButton) if b.text() == text)


def name_main_window(w):
    """Called once at the end of MainWindow.build_ui()."""
    top = w.findChild(QFrame, "top")
    L = parts.label
    L(top, "top_bar", tooltip=False)
    L(w.findChild(QLabel, "appTitle"), "program_name")
    L(w.chapter_label, "chapter_name")
    L(w.filter_combo, "highlight_box")
    L(w.overall_label, "overall_progress")
    L(w.overall_bar, "overall_progress")
    L(_button(top, "Quick add  (Ctrl+N)"), "quick_add_btn")
    L(_button(top, "+ New quest"), "new_quest_btn")
    L(w.btn_focus, "focus_btn")
    L(w.btn_end, "end_day_btn")
    L(_button(top, "Mini"), "mini_btn")
    L(w.btn_calm, "calm_btn")
    L(w.btn_bell, "bell_btn")
    L(_button(top, "?"), "help_btn")
    L(w.chap_list, "chapter_list")
    L(w.btn_fold, "fold_btn")
    L(w.btn_unfold, "fold_btn")
    L(w.b_chap, "add_chapter_btn")
    L(w.view, "quest_map", tooltip=False)           # a tooltip there would cover the cards
    L(w.findChild(QFrame, "panel"), "quest_panel", tooltip=False)
    L(w.statusBar(), "message_line", tooltip=False)
    # calendar (Phase 19)
    L(w.btn_cal, "calendar_btn")
    cal = w.cal
    L(cal.btn_prev, "cal_arrows")
    L(cal.btn_next, "cal_arrows")
    L(cal.btn_today, "cal_arrows")
    L(cal.title, "cal_title", tooltip=False)
    L(cal.all_tick, "all_chapters_tick")
    L(cal.btn_month, "month_week_btns")
    L(cal.btn_week, "month_week_btns")
    L(cal.btn_map, "back_to_map_btn")
    L(cal.grid, "cal_days", tooltip=False)          # the chips have their own tooltips
    L(cal.undated, "no_deadline_list")
    # quest panel
    L(w.tag, "status_tag")
    L(w.title_edit, "title_box")
    L(w.due_btn, "deadline_btn")
    L(w.imp_combo, "importance_box")
    L(w.remind_btn, "reminder_btn")
    L(w.cat_combo, "category_box")
    L(w.wait_check, "waiting_tick")
    L(w.jira_check, "jira_tick")
    L(w.mile_check, "milestone_tick")
    L(w.jira_edit, "jira_link_box")
    L(w.jira_open, "open_btn")
    L(w.desc_edit, "notes_box")
    L(w.links_head, "waits_for_list")
    L(w.links_add, "waits_for_btn")
    L(w.sub_list, "task_list")
    L(w.sub_add, "add_task_box")
    L(w.btn_complete, "complete_btn")
    L(w.btn_del, "delete_btn")
    L(w.stack.widget(2), "group_panel", tooltip=False)


def name_mini(m):
    """Called once at the end of MiniWindow's set-up."""
    L = parts.label
    L(m.head, "mini_title_bar")
    L(m.count, "quest_count")
    L(_button(m.head, "Main"), "main_btn")
    L(_button(m.head, "×"), "hide_btn")
    L(m.tab_all, "all_tab")
    L(m.tab_focus, "focus_tab")
    L(m.quick, "mini_quick_add")
    L(m.hide_wait, "hide_waiting_tick")
    L(m.hide_sent, "hide_sent_tick")
    L(m.done_head, "done_today")
    L(m.btn_prev, "page_arrows")
    L(m.btn_next, "page_arrows")


def name_row(row, check, due):
    """A mini window row (its own tooltip, about the quest, stays)."""
    parts.label(row, "quest_row", tooltip=False)
    parts.label(check, "row_tick", tooltip=False)
    if due is not None:
        parts.label(due, "row_deadline", tooltip=False)


# ---------------------------------------------------------------- the labelled pictures

def _rect_in(widget, top):
    return QRect(widget.mapTo(top, QPoint(0, 0)), widget.size())


def part_rects(top, group):
    """{key: QRect in top's coordinates} for the visible widgets of a group inside `top`.
    Several widgets with the same part (a label and its bar) become one rect."""
    keys = {k for k, _n, _w in parts.in_group(group)}
    found = {}
    for wd in [top] + top.findChildren(QWidget):
        key = wd.property("part")
        if key not in keys or not wd.isVisible() or wd.width() < 3 or wd.height() < 3:
            continue
        r = _rect_in(wd, top)
        if not r.intersects(top.rect()):
            continue
        if key in ("quest_row", "row_tick", "row_deadline") and key in found:
            continue                                # only the first row
        found[key] = found[key].united(r) if key in found else r
    return found


def card_rects(view, node, top):
    """{key: QRect in top's coordinates} for the parts of one card on the map."""
    def r(x, y, w, h):
        sr = node.mapRectToScene(QRectF(x, y, w, h))
        vr = view.mapFromScene(sr).boundingRect()
        return QRect(view.viewport().mapTo(top, vr.topLeft()), vr.size())
    out = {"card": r(0, 0, NODE_W, NODE_H),
           "card_title": r(14, 6, NODE_W - 22, 34),
           "category_stripe": r(0, 4, 6, NODE_H - 8),
           "status_line": r(14, 47, NODE_W - 50, 14),
           "task_count": r(NODE_W - 24, 47, 20, 14),
           "dots": r(NODE_W - 7, NODE_H / 2 - 7, 14, 14)}
    if getattr(node, "due_label", ""):
        out["deadline_badge"] = r(NODE_W - 70, -10, 60, 16)
    if getattr(node, "remind_label", ""):
        out["card_bell"] = r(12, -8, 18, 14)
    return out


def _badge(p, c, key):
    p.setPen(QPen(QColor("#000000"), 2))
    p.setBrush(QColor(BADGE))
    p.drawEllipse(c, 11, 11)
    p.setPen(QColor("#000000"))
    p.drawText(QRectF(c.x() - 14, c.y() - 10, 28, 20), Qt.AlignmentFlag.AlignCenter,
               str(parts.number(key)))


def draw_badges_beside(img, rects, scale=1.0, margin=34):
    """For tall, narrow pictures (quest panel, mini window): each badge sits in a margin, level
    with its part and joined to it by a short line, so it covers nothing. Parts on the left
    edge use the left margin, the others (a button next to a box) the right margin."""
    out = QImage(img.width() + 2 * margin, img.height(), QImage.Format.Format_ARGB32)
    out.fill(QColor(HELP_BACK))
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.drawImage(margin, 0, img)
    f = QFont("Segoe UI", 9)
    f.setBold(True)
    p.setFont(f)
    left = min((r.x() for r in rects.values()), default=0)
    last = {True: -100.0, False: -100.0}            # lowest badge so far, per side
    right_x = margin + img.width() + margin / 2
    for key, r in sorted(rects.items(), key=lambda kv: (kv[1].y() // 12, kv[1].x())):
        rr = QRectF(r.x() * scale + margin, r.y() * scale, r.width() * scale, r.height() * scale)
        mid = rr.top() + min(rr.height() / 2, 14)
        on_left = r.x() - left <= 40
        y = min(max(mid, last[on_left] + 24, 12), out.height() - 12)
        last[on_left] = y
        p.setPen(QPen(QColor(BADGE), 1.5))
        if on_left:
            p.drawLine(QPointF(margin / 2 + 11, y), QPointF(rr.left() + 1, mid))
            _badge(p, QPointF(margin / 2, y), key)
        else:
            p.drawLine(QPointF(right_x - 11, y), QPointF(rr.right() - 1, mid))
            _badge(p, QPointF(right_x, y), key)
    p.end()
    return out


def draw_badges(img, rects, scale=1.0):
    """Draw numbered badges (and a dashed outline for big areas) on a QImage; returns it.
    Sizes are judged before scaling; a badge that would sit on another one moves aside."""
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    f = QFont("Segoe UI", 9)
    f.setBold(True)
    p.setFont(f)
    placed = []
    for key, r in sorted(rects.items(), key=lambda kv: parts.number(kv[0])):
        rr = QRectF(r.x() * scale, r.y() * scale, r.width() * scale, r.height() * scale)
        if r.width() > 200 and r.height() > 100:            # an area: outline, badge inside
            p.setPen(QPen(QColor(OUTLINE), 2, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rr.adjusted(1, 1, -1, -1), 4, 4)
            c = rr.topLeft() + QPointF(16, 16)
        elif r.width() > 400:                                # a strip (the top bar)
            c = QPointF(rr.left() + 12, rr.bottom() + 11)   # just under its left end
        else:                       # small parts: below; else left, right or above (Phase 17:
            others = [QRectF(o.x() * scale, o.y() * scale, o.width() * scale, o.height() * scale)
                      for k, o in rects.items()                   # the tall layout's top bar
                      if k != key and o.width() <= 400]           # has buttons under row 1)
            spots = [QPointF(rr.center().x(), rr.bottom() + 11), QPointF(rr.left() - 13, rr.center().y()),
                     QPointF(rr.right() + 13, rr.center().y()), QPointF(rr.center().x(), rr.top() - 11)]
            ok = [c for c in spots if 12 <= c.y() <= img.height() - 12 and 12 <= c.x() <= img.width() - 12
                  and not any(o.adjusted(-9, -9, 9, 9).contains(c) for o in others)]
            c = ok[0] if ok else (spots[0] if rr.bottom() + 24 < img.height() else spots[3])
        c.setX(min(max(c.x(), 12), img.width() - 12))
        c.setY(min(max(c.y(), 12), img.height() - 12))
        for _ in range(12):                                  # don't cover another badge
            if all(abs(c.x() - o.x()) > 23 or abs(c.y() - o.y()) > 23 for o in placed):
                break
            c = QPointF(c.x() + 24 if c.x() + 36 < img.width() else c.x(), c.y() + (0 if c.x() + 36 < img.width() else 24))
        placed.append(c)
        p.setPen(QPen(QColor("#000000"), 2))
        p.setBrush(QColor(BADGE))
        p.drawEllipse(c, 11, 11)
        p.setPen(QColor("#000000"))
        p.drawText(QRectF(c.x() - 14, c.y() - 10, 28, 20), Qt.AlignmentFlag.AlignCenter,
                   str(parts.number(key)))
    p.end()
    return img


def _fit(img, width=PICTURE_W, zoom=1.0):
    s = min(zoom, width / img.width())
    if abs(s - 1.0) < 0.01:
        return img, 1.0
    return img.scaledToWidth(int(img.width() * s), Qt.TransformationMode.SmoothTransformation), s


def picture(widget, group, extra=None, crop=None, zoom=1.0, beside=False):
    """A labelled picture of `widget` (a window or part of one), as a QPixmap."""
    img = widget.grab().toImage().convertToFormat(QImage.Format.Format_ARGB32)
    rects = part_rects(widget, group)
    rects.update(extra or {})
    if crop is not None:
        img = img.copy(crop)
        rects = {k: r.translated(-crop.x(), -crop.y()) for k, r in rects.items()
                 if r.intersects(crop)}
    img, s = _fit(img, zoom=zoom)
    draw = draw_badges_beside if beside else draw_badges
    return QPixmap.fromImage(draw(img, rects, s)), rects


def legend_html(group, shown):
    """The numbered list under a picture. Parts not in the picture are marked "(not shown)"."""
    rows = []
    for key, name_, what_ in parts.in_group(group):
        n = parts.number(key)
        missing = "" if key in shown else " <i style='color:%s'>(not shown)</i>" % MUTED
        rows.append("<tr><td style='padding:3px 10px 3px 0; color:%s;'><b>%d</b></td>"
                    "<td style='padding:3px 14px 3px 0; white-space:nowrap; color:%s;'><b>%s</b>%s</td>"
                    "<td style='padding:3px 0; color:%s;'>%s</td></tr>"
                    % (BADGE, n, TEXT, escape(name_), missing, MUTED, escape(what_)))
    return "<table cellspacing='0'>%s</table>" % "".join(rows)


def _section(lay, title, note=""):
    h = QLabel(title)
    h.setStyleSheet("font-size:15px; font-weight:700; color:%s; margin-top:12px;" % AMBER)
    lay.addWidget(h)
    if note:
        n = QLabel(note)
        n.setWordWrap(True)
        n.setStyleSheet("color:%s;" % MUTED)
        lay.addWidget(n)


def _add_picture(lay, pm):
    lab = QLabel()
    lab.setPixmap(pm)
    lab.setStyleSheet("border:1px solid %s;" % BORDER)
    lab.setAlignment(Qt.AlignmentFlag.AlignLeft)
    lay.addWidget(lab)


def _add_legend(lay, group, shown):
    lab = QLabel(legend_html(group, shown))
    lab.setTextFormat(Qt.TextFormat.RichText)
    lab.setWordWrap(True)
    lay.addWidget(lab)


def build_page(main):
    """The help window's "Parts" page, drawn from the real windows right now."""
    inner = QWidget()
    lay = QVBoxLayout(inner)
    lay.setSpacing(6)
    intro = QLabel("Every part of Questline has a short name. Use these names to say exactly "
                   "where something is (“the Row deadline in the mini window”). "
                   "Pointing at a part also shows its name in the tooltip.")
    intro.setWordWrap(True)
    lay.addWidget(intro)
    if main is not None:
        _section(lay, "1 · Main window")
        extra = {}
        item = main.chap_list.currentItem()
        if item is not None and main.chap_list.isVisible():
            vr = main.chap_list.visualItemRect(item)
            extra["chapter_row"] = QRect(main.chap_list.viewport().mapTo(main, vr.topLeft()), vr.size())
        pm, rects = picture(main, "main", extra)
        _add_picture(lay, pm)
        _add_legend(lay, "main", rects)

        _section(lay, "2 · Quest map and cards")
        node = None
        nodes = getattr(main, "nodes", {})
        if nodes:
            node = nodes.get(getattr(main, "selected", None)) or next(iter(nodes.values()))
        if node is not None and main.view.isVisible():
            main.view.ensureVisible(node, 60, 60)
            extra = card_rects(main.view, node, main)
            area = extra["card"].adjusted(-130, -70, 130, 70).intersected(_rect_in(main.view, main))
            pm, rects = picture(main, "map", extra, crop=area, zoom=1.6)
            _add_picture(lay, pm)
        else:
            rects = {}
        _add_legend(lay, "map", rects)

        _section(lay, "3 · Quest panel")
        panel = main.findChild(QFrame, "panel")
        if main.stack.currentIndex() == 1 and panel is not None:
            pm, rects = picture(panel, "panel", zoom=1.2, beside=True)
            _add_picture(lay, pm)
        else:
            rects = {}
            lay.addWidget(QLabel("Select one quest on the map and open this page again to see "
                                 "the labelled quest panel."))
        _add_legend(lay, "panel", rects)

        _section(lay, "4 · Mini window")
        mini = getattr(main, "mini", None)
        if mini is not None and mini.isVisible():
            pm, rects = picture(mini, "mini", zoom=1.2, beside=True)
            _add_picture(lay, pm)
        else:
            rects = {}
            lay.addWidget(QLabel("Open the mini window (Ctrl+M) and this page again to see "
                                 "its picture."))
        _add_legend(lay, "mini", rects)

        _section(lay, "5 · Calendar")
        cal = getattr(main, "cal", None)
        if cal is not None and cal.isVisible():
            extra = {}
            if cal.grid.chips:
                r = cal.grid.chips[0][0].toRect()
                extra["quest_chip"] = QRect(cal.grid.mapTo(cal, r.topLeft()), r.size())
            pm, rects = picture(cal, "cal", extra)
            _add_picture(lay, pm)
        else:
            rects = {}
            lay.addWidget(QLabel("Open the calendar (📅 or Ctrl+K) and this page again "
                                 "to see its picture."))
        _add_legend(lay, "cal", rects)

    _section(lay, "6 · Pop-up windows")
    rows = "".join("<tr><td style='padding:3px 14px 3px 0; white-space:nowrap;'><b>%s</b></td>"
                   "<td style='padding:3px 14px 3px 0; color:%s;'>%s</td><td style='padding:3px 0;'>%s</td></tr>"
                   % (escape(n), MUTED, escape(how), escape(what_)) for n, how, what_ in parts.WINDOWS)
    lab = QLabel("<table cellspacing='0'>%s</table>" % rows)
    lab.setTextFormat(Qt.TextFormat.RichText)
    lab.setWordWrap(True)
    lay.addWidget(lab)
    _section(lay, "7 · Menus and the tray")
    lab = QLabel("<br>".join("<b>%s</b> <span style='color:%s'>– %s</span>"
                             % (escape(n), MUTED, escape(how)) for n, how in parts.MENUS))
    lab.setTextFormat(Qt.TextFormat.RichText)
    lab.setWordWrap(True)
    lay.addWidget(lab)
    lay.addStretch(1)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(inner)
    return area
