"""The quest map: drawing the cards, selecting, dragging, linking with the dots, and the actions on the selected quests (complete, delete, align, copy / paste).

Part of MainWindow (see window.py); split out of window.py in Phase 15."""

import math

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPen, QCursor, QGuiApplication, QTransform
from PySide6.QtWidgets import (QMessageBox, QGraphicsSimpleTextItem, QGraphicsPathItem,
                               QGraphicsLineItem, QInputDialog)

from .config import GRID, PORT_MATCH, PORT_SNAP, DUE_WEEK_DAYS, NODE_W, NODE_H
from .theme import MUTED, AMBER, TEAL, swatch
from .search_ui import SearchWindow
from .map_items import card_key, QuestNode, Edge, PORT_DIR, port_curve
from .store import closed
from .layout import snap_to_neighbours, align_row, align_column, space_evenly, text_to_titles
from .dialogs import ask_deadline
from . import motion

ZOOM_MS = 280          # Zoom to fit glides this long (v0.24)


class MapMixin:
    def refresh_filter(self):
        cb = self.filter_combo
        cb.clear()
        cb.addItem("All quests", "")
        cb.addItem("Overdue", "__overdue__")
        cb.addItem("Due this week", "__week__")
        cb.addItem("High & critical", "__high__")
        cb.addItem("Waiting on others", "__waiting__")
        cb.addItem("Jira tasks", "__jira__")
        cb.addItem("Cancelled", "__cancelled__")
        cb.insertSeparator(cb.count())
        for c in self.store.categories:
            cb.addItem(swatch(c["color"]), c["name"], c["name"])
        idx = cb.findData(self.filter_cat)
        if idx < 0:
            self.filter_cat, idx = "", 0
        cb.setCurrentIndex(idx)

    def on_filter_changed(self, index):
        self.filter_cat = self.filter_combo.itemData(index) or ""
        self.apply_filter()
        self.refresh_calendar()

    def apply_filter(self):
        f = self.filter_cat
        for n in self.nodes.values():
            if not f:
                match = True
            elif f == "__waiting__":
                match = n.waiting
            elif f == "__jira__":
                match = n.jira
            elif f == "__overdue__":
                match = n.due_state == "overdue"
            elif f == "__week__":
                match = n.due_state != "none" and n.days_left is not None and n.days_left <= DUE_WEEK_DAYS
            elif f == "__high__":
                match = n.importance >= 2 and n.status not in ("done", "cancelled")
            elif f == "__cancelled__":
                match = n.status == "cancelled"
            else:
                match = n.cat_name == f
            n.setOpacity(1.0 if match else 0.22)

    def refresh_scene(self):
        """Redraw the map. Cards whose content didn't change are kept as they are (Phase 15);
        only changed, new or removed cards are rebuilt. The arrows are always redrawn (cheap).
        Another chapter, or full=True, rebuilds everything."""
        self.cancel_link()
        self.clear_guides()
        self.scene.blockSignals(True)
        if getattr(self, "_scene_cid", None) != self.cur:
            self.scene.clear()                  # another chapter: start from scratch
            self.nodes, self.edges, self._hint = {}, [], None
            self._scene_cid = self.cur
        for e in self.edges:
            self.scene.removeItem(e)
        self.edges = []
        if self._hint is not None:
            self.scene.removeItem(self._hint)
            self._hint = None
        st = self.store
        bmap = st.blocks_map()                  # one pass, instead of one per card
        qs = st.chapter_quests(self.cur)
        old, self.nodes = self.nodes, {}
        for q in qs:
            qid = q["id"]
            links = st.outside_links(qid, bmap)
            key = card_key(st, q, links)
            n = old.pop(qid, None)
            if n is None or n.key != key:
                was = n.status if n is not None else None
                if n is not None:
                    self.scene.removeItem(n)
                n = QuestNode(qid, st, self, links, key)
                self.scene.addItem(n)
                n.react(was)                    # just done: flash; just unlocked: pulse (v0.24)
            else:
                n.edges = []
            self.nodes[qid] = n
        for n in old.values():                  # quests gone from this chapter
            self.scene.removeItem(n)
        for q in qs:
            for d in q["deps"]:
                if d not in self.nodes:
                    continue
                kind = "side" if q["kind"] == "side" else "main"
                if kind == "main" and st.quests[d]["kind"] == "side":
                    continue
                e = Edge(self.nodes[d], self.nodes[q["id"]], kind)
                self.scene.addItem(e)
                self.edges.append(e)
        if not qs:
            hint = QGraphicsSimpleTextItem("Right-click here to add a quest")
            hint.setBrush(QColor(MUTED))
            hint.setPos(-110, -10)
            self.scene.addItem(hint)
            self._hint = hint
        want = [self.selected] if self.selected else self.sel_set
        self.sel_set = [qid for qid in want if qid in self.nodes]
        self.scene.clearSelection()
        for qid in self.sel_set:
            self.nodes[qid].setSelected(True)
        self.apply_filter()
        self.scene.blockSignals(False)
        self.wake_anim()                    # new cards may pulse

    def rebuild_scene(self):
        """Redraw every card from scratch (e.g. after the look of all cards changed)."""
        self._scene_cid = None
        self.refresh_scene()

    def refresh_due_states(self):
        """Every minute: let badges/filters/panel follow the clock (no full rebuild,
        so it never interrupts a drag)."""
        changed = False
        for n in self.nodes.values():
            changed = n.refresh_due() or changed
        if changed:
            self.apply_filter()
        # overdue counts in the chapter list cover every chapter, not just the visible one
        if changed or self.overdue_ids() != self._late_seen:
            self.refresh_sidebar()
        self.refresh_calendar()             # only does something while it is on screen
        q = self.current_quest()
        if q is not None and not self._loading:
            self.refresh_due_button(q)
        self.mini.refresh()                 # badges/order follow the clock there too

    def center_view(self):
        if self.nodes:
            self.view.centerOn(self.scene.itemsBoundingRect().center())
        else:
            self.view.centerOn(0, 0)

    def zoom_to_fit(self, max_scale=1.0, min_scale=0.45):
        """Show the whole chapter, never zooming in past 100% or out past min_scale."""
        if not self.nodes:
            return
        rect = self.scene.itemsBoundingRect().adjusted(-40, -40, 40, 40)
        vp = self.view.viewport().rect()
        s = min(vp.width() / rect.width(), vp.height() / rect.height())
        s = max(min_scale, min(max_scale, s))
        view = self.view
        s0 = view.transform().m11()
        c0, c1 = view.mapToScene(view.viewport().rect().center()), rect.center()

        def step(t):                        # glides there (v0.24); Calm jumps at once
            k = s0 * (s / s0) ** t if s0 > 0 else s
            view.setTransform(QTransform.fromScale(k, k))
            view.centerOn(c0 + (c1 - c0) * t)
        motion.run(ZOOM_MS, step, key=("zoom", id(view)), owner=view)

    # ---- events from the map and sidebar
    def on_selection(self):
        if self.flush_panel_edits():
            QTimer.singleShot(0, self.refresh_all)
        ids = [i.qid for i in self.scene.selectedItems() if isinstance(i, QuestNode)]
        keep = [q for q in self.sel_set if q in ids]           # keep the order they were picked in
        self.sel_set = keep + [q for q in ids if q not in keep]
        self.selected = self.sel_set[0] if len(self.sel_set) == 1 else None
        self.refresh_panel()

    # ---- drag a line from a dot to a dot to connect quests
    def link_active(self):
        return self.link_drag is not None

    def link_start(self, node, port):
        self.cancel_link()
        want = PORT_MATCH[port]
        targets = []
        for n in self.nodes.values():
            if n is not node and want in n.ports:
                if self.store.resolve_connection(node.qid, port, n.qid, want):
                    n.target_port = want
                    targets.append((n, want))
            n.update()
        node.source_port = port
        node.update()
        line = QGraphicsPathItem()
        line.setZValue(20)
        self.scene.addItem(line)
        self.link_drag = {"node": node, "port": port, "targets": targets, "line": line, "hit": None}
        self.link_move(node.port_scene_pos(port))
        if targets:
            self.statusBar().showMessage("Drop the line on a green dot to connect.  Esc cancels.", 0)
        else:
            self.statusBar().showMessage("No quest in this chapter can be connected from this dot.", 4000)

    def link_move(self, spos):
        d = self.link_drag
        if d is None:
            return
        a = d["node"].port_scene_pos(d["port"])
        dir_a = PORT_DIR[d["port"]]
        best, best_dist = None, PORT_SNAP
        for n, tp in d["targets"]:
            pt = n.port_scene_pos(tp)
            dist = math.hypot(pt.x() - spos.x(), pt.y() - spos.y())
            if dist <= best_dist:
                best, best_dist = (n, tp), dist
        d["hit"] = best
        if best:
            b, dir_b = best[0].port_scene_pos(best[1]), PORT_DIR[best[1]]
            pen = QPen(QColor(TEAL), 2.5)
        else:
            b, dir_b = spos, dir_a * -1
            pen = QPen(QColor(AMBER), 2, Qt.PenStyle.DashLine)
        d["line"].setPen(pen)
        d["line"].setPath(port_curve(a, dir_a, b, dir_b))

    def link_drop(self, spos):
        d = self.link_drag
        if d is None:
            return
        self.link_move(spos)
        hit, src, port = d["hit"], d["node"].qid, d["port"]
        self.cancel_link()
        if hit is None:
            self.statusBar().showMessage("Not connected - drop the line on a green dot.", 4000)
            return
        r = self.store.connect(src, port, hit[0].qid, hit[1])
        if r is None:
            return
        kind, child, parent = r
        ct, pt = self.store.quests[child]["title"], self.store.quests[parent]["title"]
        if kind == "main":
            msg = '"%s" now requires "%s".' % (ct, pt)
        else:
            msg = '"%s" is now a side quest of "%s".' % (ct, pt)
        self.statusBar().showMessage(msg + "  (Ctrl+Z to undo)", 6000)
        self.schedule_refresh()

    def cancel_link(self):
        d = self.link_drag
        if d is None:
            return
        self.link_drag = None
        for n in self.nodes.values():
            n.target_port = n.source_port = None
            n.update()
        if d["line"].scene() is not None:
            self.scene.removeItem(d["line"])
        self.statusBar().clearMessage()

    def drag_moved(self, node, alt):
        """While a card is dragged: with Alt held, line it up with the nearest other card's
        column / row (the other selected cards move along) and show guide lines."""
        self.clear_guides()
        self._snap_axes = (False, False)
        if not alt:
            return
        moving = [n for n in self.nodes.values() if n.isSelected() or n is node]
        others = [(n.x(), n.y()) for n in self.nodes.values() if n not in moving]
        x, y, col, row = snap_to_neighbours(node.x(), node.y(), others)
        dx, dy = x - node.x(), y - node.y()
        if dx or dy:
            for n in moving:
                n.moveBy(dx, dy)
        self._snap_axes = (col is not None, row is not None)
        pen = QPen(QColor(AMBER), 1.4, Qt.PenStyle.DashLine)
        if col:
            cx = x + NODE_W / 2
            self.add_guide(cx, min(y, col[1]) - 16, cx, max(y, col[1]) + NODE_H + 16, pen)
        if row:
            cy = y + NODE_H / 2
            self.add_guide(min(x, row[0]) - 16, cy, max(x, row[0]) + NODE_W + 16, cy, pen)

    def add_guide(self, x1, y1, x2, y2, pen):
        g = QGraphicsLineItem(x1, y1, x2, y2)
        g.setPen(pen)
        g.setZValue(15)
        self.scene.addItem(g)
        self.guides.append(g)

    def clear_guides(self):
        for g in self.guides:
            if g.scene() is not None:
                self.scene.removeItem(g)
        self.guides = []

    def drag_finished(self, node):
        """A card was let go: snap every moved card to the grid (not on an axis Alt lined up)
        and save all their positions as one undo step."""
        self.clear_guides()
        sx, sy = self._snap_axes
        self._snap_axes = (False, False)
        changed = False
        for n in [n for n in self.nodes.values() if n.isSelected() or n is node]:
            x = n.x() if sx else round(n.x() / GRID) * GRID
            y = n.y() if sy else round(n.y() / GRID) * GRID
            x, y = int(round(x)), int(round(y))
            q = self.store.quests.get(n.qid)
            if q and abs(n.x() - q["x"]) < 0.5 and abs(n.y() - q["y"]) < 0.5:
                continue                # only clicked, not moved (v0.23.9): don't snap it
            n.setPos(x, y)
            if q and (q["x"], q["y"]) != (x, y):
                q["x"], q["y"] = x, y
                changed = True
        if changed:
            self.commit()

    def unlink(self, dep, qid):
        self.store.unlink(dep, qid)
        self.schedule_refresh()

    def move_to_chapter(self, qid, cid):     # not "move": that is Qt's own window move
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

    # ---- keyboard: Enter = next quest, F2 = rename (Phase 15)
    def add_next_key(self):
        """Enter on the map: a new quest to the right of the selected one, waiting for it, with
        its name selected in the quest panel, ready to type. Nothing selected: a new quest in
        this chapter. Enter after typing goes back to the map, so Enter again adds the next."""
        if self.several():
            self.statusBar().showMessage("Select one quest, then press Enter to add the next one.", 4000)
            return None
        self.flush_panel_edits()
        st, q = self.store, self.current_quest()
        if q is None:
            new = st.add_quest(self.cur, "New quest", 0, st.next_free_row(self.cur))
        elif q["kind"] == "side":
            new = st.add_side(q["id"], "Side quest")        # side quests get another side quest
        else:
            new = st.add_next(q["id"], "Next quest")
        self.selected = new
        self.commit()
        self.refresh_all()
        node = self.nodes.get(new)
        if node is not None:
            self.view.ensureVisible(node, 60, 60)
        self.rename_selected()
        return new

    def rename_selected(self):
        """F2 on the map: type a new name in the quest panel's title box."""
        if self.current_quest() is None or self.several():
            self.statusBar().showMessage("Select one quest, then press F2 to rename it.", 3000)
            return
        self._rename_from_map = True
        self.title_edit.setFocus()
        self.title_edit.selectAll()

    def title_done(self):
        """Enter / Esc in the title box: back to the map if F2 / Enter started the rename."""
        if self._rename_from_map:
            self._rename_from_map = False
            self.view.setFocus()

    def open_search(self):
        if self.search_win is None:
            self.search_win = SearchWindow(self)
        self.flush_panel_edits()
        self.search_win.open()
        return self.search_win

    def quick_add(self):
        t = self.ask("Quick add", "What popped up? (goes to Loose quests)")
        if t:
            self.store.add_to_loose(t)
            self.schedule_refresh()

    def detach_side(self, qid):
        self.store.detach_side(qid)
        self.schedule_refresh()

    def toggle_selected_done(self):
        """Space on the map: complete / reopen the selected quest(s)."""
        if self.several():
            self.complete_or_reopen(self.sel_ids())
            return
        q = self.current_quest()
        if q is None:
            self.statusBar().showMessage("Select a quest first, then press Space.", 3000)
            return
        if q["cancelled"]:
            self.statusBar().showMessage("Cancelled - right-click → Restore quest to bring it back.", 3000)
            return
        if not q["done"] and self.store.status(q["id"]) == "locked":
            self.statusBar().showMessage("Locked - finish the quests it requires first.", 3000)
            return
        was = q["done"]
        self.set_done(q["id"], not q["done"])
        if q["done"] == was:            # e.g. "a teammate still has it" answered No (v0.23.9)
            return
        self.statusBar().showMessage(('Completed "%s".' if q["done"] else 'Reopened "%s".') % q["title"], 3000)

    def delete_quest(self, qid):
        if QMessageBox.question(self, "Delete quest", "Delete '%s'?" % self.store.quests[qid]["title"]) \
                == QMessageBox.StandardButton.Yes:
            self.store.delete_quest(qid)
            self.selected = None
            self.schedule_refresh()

    def delete_selected(self):
        ids = self.sel_ids()
        if len(ids) > 1:
            self.delete_many(ids)
        elif self.selected:
            self.delete_quest(self.selected)

    def delete_many(self, ids):
        if QMessageBox.question(self, "Delete quests", "Delete these %d quests?" % len(ids)) \
                != QMessageBox.StandardButton.Yes:
            return
        for qid in ids:
            self.store.delete_quest(qid)
        self.selected, self.sel_set = None, []
        self.schedule_refresh()
        self.statusBar().showMessage("Deleted %d quests.  (Ctrl+Z to undo)" % len(ids), 5000)

    # ---- several quests selected: edits apply to all of them, as one undo step
    def sel_ids(self):
        return [qid for qid in self.sel_set if qid in self.store.quests]

    def several(self):
        return len(self.sel_ids()) > 1

    def set_all(self, fn, ids=None):
        for qid in (ids if ids is not None else self.sel_ids()):
            fn(qid)
        self.schedule_refresh()

    def toggle_flag_selected(self, key, ids=None):
        """Switch "waiting", "jira" or "milestone" for all: on unless every one already has it.
        Returns the new value."""
        ids = ids if ids is not None else self.sel_ids()
        if not ids:
            return False
        flag = not all(self.store.quests[i][key] for i in ids)

        def one(qid):
            if key == "jira":
                self.store.set_jira(qid, flag)
            elif key == "milestone":
                self.store.set_milestone(qid, flag)
            else:
                q = self.store.quests[qid]
                q["waiting"] = flag
                if not flag:
                    q["waiting_on"] = ""
        self.set_all(one, ids)
        return flag

    # ---- cancel / restore (Phase 16)
    def ask_cancel_note(self, n):
        """Why? (optional). Returns the text, or None if the window was closed with Cancel."""
        t, ok = QInputDialog.getText(
            self, "Cancel quest" if n == 1 else "Cancel %d quests" % n,
            "Why? (optional, e.g. \"customer dropped the variant\")\n"
            "Side quests are cancelled too. Right-click → Restore quest brings it back.")
        return " ".join(t.split()) if ok else None

    def cancel(self, ids):
        """Cancel the open quests among ids (and their side quests). One undo step."""
        self.flush_panel_edits()
        ids = [i for i in ids if i in self.store.quests and not closed(self.store.quests[i])]
        if not ids:
            return []
        note = self.ask_cancel_note(len(ids))
        if note is None:
            return []
        done = self.store.cancel_quests(ids, note)
        self.schedule_refresh()
        self.statusBar().showMessage("Cancelled %d quest%s.  (Ctrl+Z to undo)"
                                     % (len(done), "" if len(done) == 1 else "s"), 5000)
        return done

    def restore_cancelled(self, ids):
        back = self.store.restore_quests(ids)
        if back:
            self.schedule_refresh()
            self.statusBar().showMessage("Restored %d quest%s." % (len(back), "" if len(back) == 1 else "s"), 3000)
        return back

    def complete_or_reopen(self, ids):
        ids = [i for i in ids if not self.store.quests[i]["cancelled"]]
        if not ids:
            return
        qs = [self.store.quests[i] for i in ids]
        if all(q["done"] for q in qs):
            self.set_all(lambda i: self.store.set_done(i, False), ids)
            self.statusBar().showMessage("Reopened %d quests." % len(ids), 3000)
            return
        self.flush_panel_edits()            # a Result just typed goes with it (v0.24.3)
        if not self.team_ok_to_finish(ids):
            return
        locked = self.store.complete_many(ids)
        self.schedule_refresh()
        done = len([q for q in qs if q["done"]])
        msg = "Completed %d quests." % done
        if locked:
            msg += "  %d stay locked: they need other quests first." % len(locked)
        self.statusBar().showMessage(msg + "  (Ctrl+Z to undo)", 5000)

    def pick_deadline_selected(self):
        """D on the map / the panel's deadline button: one deadline for the selected quest(s)."""
        ids = self.sel_ids()
        if len(ids) <= 1:
            self.pick_deadline(self.selected)
            return
        qs = [self.store.quests[i] for i in ids]
        same = len({(q["due"], q["due_time"]) for q in qs}) == 1
        first = next((q for q in qs if q["due"]), qs[0])
        proxy = {"title": "%d quests" % len(ids), "due": first["due"],
                 "due_time": first["due_time"] if same else ""}
        res = ask_deadline(self, proxy)
        if res is not None:
            self.set_all(lambda i: self.store.set_due(i, *res), ids)

    def select_all(self):
        """Ctrl+A on the map: every quest in this chapter."""
        self.scene.blockSignals(True)
        for n in self.nodes.values():
            n.setSelected(True)
        self.scene.blockSignals(False)
        self.on_selection()

    def align_selected(self, how, ids=None):
        ids = ids if ids is not None else self.sel_ids()
        cards = {i: (self.store.quests[i]["x"], self.store.quests[i]["y"]) for i in ids}
        fn = {"row": align_row, "column": align_column, "even": space_evenly}[how]
        for qid, (x, y) in fn(cards).items():
            self.store.quests[qid]["x"], self.store.quests[qid]["y"] = x, y
        self.schedule_refresh()

    def move_many(self, ids, cid):
        self.store.move_many(ids, cid)
        self.selected, self.sel_set = None, []
        self.schedule_refresh()
        ch = self.store.chapter(cid)
        self.statusBar().showMessage('Moved %d quests to "%s".' % (len(ids), ch["name"] if ch else ""), 5000)

    # ---- copy, cut, paste, duplicate
    def with_side_quests(self, ids):
        """The quests plus the side quests hanging under them (they belong together)."""
        out = list(ids)
        for qid in ids:
            out += [s for s in sorted(self.store.side_tree(qid)) if s not in out]
        return out

    def copy_selected(self, ids=None):
        ids = self.with_side_quests(ids if ids is not None else self.sel_ids())
        if not ids:
            self.statusBar().showMessage("Select a quest first.", 3000)
            return False
        self.clip = self.store.copy_quests(ids)
        self.clip_text = "\n".join(q["title"] for q in self.clip)
        QGuiApplication.clipboard().setText(self.clip_text)     # titles, for an email or Jira
        self.statusBar().showMessage("Copied %d quest%s.  Ctrl+V pastes (in any chapter)."
                                     % (len(ids), "" if len(ids) == 1 else "s"), 4000)
        return True

    def cut_selected(self, ids=None):
        ids = self.with_side_quests(ids if ids is not None else self.sel_ids())
        if not self.copy_selected(ids):
            return
        for qid in ids:
            self.store.delete_quest(qid, quiet=True)   # a move, not a deletion (v0.23.9)
        self.selected, self.sel_set = None, []
        self.schedule_refresh()
        self.statusBar().showMessage("Cut %d quest%s.  Ctrl+V pastes them, Ctrl+Z undoes."
                                     % (len(ids), "" if len(ids) == 1 else "s"), 5000)

    def paste_pos(self):
        """Where pasted quests go: the mouse position on the map, else the middle of the view."""
        vp = self.view.viewport()
        pt = vp.mapFromGlobal(QCursor.pos())
        if not vp.rect().contains(pt):
            pt = vp.rect().center()
        sp = self.view.mapToScene(pt)
        return round(sp.x() / GRID) * GRID, round(sp.y() / GRID) * GRID

    def paste(self, at=None):
        """Ctrl+V on the map: quests copied here, or one new quest per line of text copied
        somewhere else (an email, a list)."""
        text = QGuiApplication.clipboard().text().replace("\r\n", "\n")
        x, y = at if at is not None else self.paste_pos()
        if self.clip and (not text.strip() or text == self.clip_text):
            new = self.store.paste_quests(self.cur, self.clip, x, y)
            what = "quests" if len(new) > 1 else "quest"
        else:
            titles = text_to_titles(text)
            if not titles:
                self.statusBar().showMessage("Nothing to paste: copy quests or some lines of text first.", 4000)
                return
            if len(titles) > 15 and QMessageBox.question(
                    self, "Paste", "Make %d new quests, one per line?" % len(titles))                     != QMessageBox.StandardButton.Yes:
                return
            new = [self.store.add_quest(self.cur, t, x, y + i * (NODE_H + 30))
                   for i, t in enumerate(titles)]
            what = "quests from the text" if len(new) > 1 else "quest from the text"
        self.selected = new[0] if len(new) == 1 else None
        self.sel_set = new
        self.schedule_refresh()
        self.statusBar().showMessage("Pasted %d %s.  (Ctrl+Z to undo)" % (len(new), what), 5000)

    def duplicate_selected(self, ids=None):
        """Ctrl+D: copies of the selected quests right below them (the clipboard is untouched)."""
        ids = self.with_side_quests(ids if ids is not None else self.sel_ids())
        if not ids:
            self.statusBar().showMessage("Select a quest first.", 3000)
            return
        items = self.store.copy_quests(ids)
        x = min(q["x"] for q in items)
        y = max(q["y"] for q in items) + NODE_H + 30
        new = self.store.paste_quests(self.cur, items, x, y)
        self.selected = new[0] if len(new) == 1 else None
        self.sel_set = new
        self.schedule_refresh()
        self.statusBar().showMessage("Duplicated %d quest%s.  (Ctrl+Z to undo)"
                                     % (len(new), "" if len(new) == 1 else "s"), 4000)
