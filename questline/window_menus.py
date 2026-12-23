"""The right-click menus on the map (quest, group, arrow, empty map) and the links they offer.

Part of MainWindow (see window.py); split out of window.py in Phase 15."""

from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QMenu, QInputDialog

from .config import GRID, IMPORTANCE
from .theme import swatch
from .map_items import QuestNode, Edge, MARK
from .store import closed, sent_away
from .icons import link_icon
from . import links_ui
from .links_ui import WAITS, BLOCKS
from .dialogs import quick_dates


class MenuMixin:
    # ---- context menus on the map
    def ask(self, title, label="Title:", text=""):
        t, ok = QInputDialog.getText(self, title, label, text=text)
        return t.strip() if ok and t.strip() else None

    def show_context(self, item, gpos, spos):
        menu = QMenu(self)
        acts = {}

        def add(text, fn, parent=menu):
            a = parent.addAction(text)
            acts[a] = fn
            return a

        if isinstance(item, QuestNode) and item.isSelected() and self.several():
            self.bulk_menu(menu, add)
        elif isinstance(item, QuestNode):
            self.quest_menu(menu, add, item.qid)
        elif isinstance(item, Edge):
            a, b = item.src.qid, item.dst.qid
            if item.kind == "main":
                add("Insert quest here", lambda: self.insert_here(a, b))
                add("Remove this link", lambda: self.unlink(a, b))
            else:
                add("Detach side quest (make it a main quest)", lambda: self.detach_side(b))
        else:
            add("New quest here", lambda: self.new_quest_at(spos.x(), spos.y()))
            add("Quick add\tCtrl+N", self.quick_add)
            if self.clip or QGuiApplication.clipboard().text().strip():
                add("Paste here\tCtrl+V", lambda: self.paste(
                    (round(spos.x() / GRID) * GRID, round(spos.y() / GRID) * GRID)))
            menu.addSeparator()
            add("Zoom to fit\tCtrl+0", self.zoom_to_fit)
            add("Calendar\tCtrl+K", lambda: self.show_calendar(True))
            add("Milestone timeline\tCtrl+L", lambda: self.show_page("time"))
            add("Search all chapters...\tCtrl+F", self.open_search)
            add("Progress...\tCtrl+P", lambda: self.open_progress())
            add("Team...\tCtrl+T", lambda: self.open_team())
            add("Export backup\tCtrl+Shift+S", lambda: self.export_backup())
            add("Change backup folder...", lambda: self.export_backup(choose=True))
            self.layout_menu(menu, add)
            self.theme_menu(menu, add)
        if acts:
            chosen = menu.exec(gpos)
            if chosen in acts and self.menu_still_valid(item):
                acts[chosen]()

    def menu_still_valid(self, item):
        """The menu runs its own loop, so the team check may have removed the quest (a
        sender took it back) while it was open (v0.23.9): then the choice does nothing."""
        if isinstance(item, QuestNode):
            ids = self.sel_ids() if item.isSelected() and self.several() else [item.qid]
            ok = all(i in self.store.quests for i in ids)
        elif isinstance(item, Edge):
            ok = item.src.qid in self.store.quests and item.dst.qid in self.store.quests
        else:
            return True
        if not ok:
            self.statusBar().showMessage("That quest is gone (a teammate took it back).", 5000)
            self.schedule_refresh()
        return ok

    # Both quest menus follow the same order, so things are always in the same place:
    #   1. complete / reopen
    #   2. the properties (deadline, reminder, importance, category, flags), each a submenu
    #      whose title shows the current value
    #   3. structure: add quests, links, arrange, move to chapter
    #   4. clipboard, then delete
    def quest_menu(self, menu, add, qid):
        st = self.store
        q = st.quests[qid]
        if q["incoming"]:                   # from a teammate, not answered yet (v0.23.1)
            head = menu.addAction("New from %s" % q["from_name"])
            head.setEnabled(False)
            add("Accept", lambda: self.team_accept(qid))
            add("Decline...", lambda: self.team_decline(qid))
            menu.addSeparator()
        if q["cancelled"]:
            add("Restore quest", lambda: self.restore_cancelled([qid]))
        elif q["done"]:
            add("Reopen quest\tSpace", lambda: self.set_done(qid, False))
        elif st.status(qid) != "locked":
            add("Mark complete\tSpace", lambda: self.set_done(qid, True))
        else:
            held = st.held_by(qid)
            a = menu.addAction("Locked: waits for " + ", ".join(held) if held
                               else "Locked: waits for unfinished quests")
            a.setEnabled(False)
        menu.addSeparator()
        sub = menu.addMenu("Deadline: " + st.due_label(qid) if q["due"] else "Deadline")
        for label, d in quick_dates():
            add("%s\t%s" % (label, d.strftime("%d.%m")),
                lambda d=d: self.set_due(qid, d.isoformat(), q["due_time"]), sub)
        sub.addSeparator()
        add("Pick date and time...\tD", lambda: self.pick_deadline(qid), sub)
        if q["due"]:
            add("Remove deadline", lambda: self.set_due(qid, ""), sub)
        sub = menu.addMenu("Reminder: " + st.short_stamp(q["remind_at"])
                           if st.reminder_waiting(qid) else "Remind me")
        self.fill_remind_menu(sub, [qid], add)
        sub = menu.addMenu("Importance: " + IMPORTANCE[q["importance"]])
        for i, name in enumerate(IMPORTANCE):
            a = add("%s\t%d" % (name, i + 1), lambda i=i: self.set_importance(qid, i), sub)
            a.setCheckable(True)
            a.setChecked(i == q["importance"])
        self.category_menu(menu, add, [qid])
        sub = menu.addMenu("Mark as")
        a = add("Milestone", lambda: self.set_milestone(qid, not q["milestone"]), sub)
        a.setCheckable(True)
        a.setChecked(q["milestone"])
        if not q["done"]:
            a = add("Needs input from someone else", lambda: self.set_waiting(qid, not q["waiting"]), sub)
            a.setCheckable(True)
            a.setChecked(q["waiting"])
        a = add("Jira task\tJ", lambda: self.set_jira(qid, not q["jira"]), sub)
        a.setCheckable(True)
        a.setChecked(q["jira"])
        if q["jira"]:
            add("Open Jira link" if q["jira_url"] else "Add Jira link...",
                lambda: self.open_jira(qid), sub)
        menu.addSeparator()
        sub = menu.addMenu("Add quest")
        if q["kind"] == "main":
            add("Next quest  →\tEnter", lambda: self.add_with_title(st.add_next, qid, "Next quest"), sub)
            add("Required sub-quest  ←", lambda: self.add_with_title(st.add_required, qid, "Required sub-quest"), sub)
        add("Side quest  ↓", lambda: self.add_with_title(st.add_side, qid, "Side quest"), sub)
        if q["kind"] == "main":
            self.links_menu(menu, add, [qid])
        else:
            add("Make it a main quest", lambda: self.detach_side(qid))
        self.chapter_move_menu(menu, add, [qid], q["chapter"])
        self.send_menu(menu, add, [qid])
        menu.addSeparator()
        add("Copy\tCtrl+C", lambda: self.copy_selected([qid]))
        add("Cut\tCtrl+X", lambda: self.cut_selected([qid]))
        add("Duplicate\tCtrl+D", lambda: self.duplicate_selected([qid]))
        menu.addSeparator()
        if not closed(q):
            add("Cancel quest...", lambda: self.cancel([qid]))
        add("Delete quest\tDel", lambda: self.delete_quest(qid))

    def send_menu(self, menu, add, ids):
        """Send to... > a teammate (v0.23.1), and Ask a teammate first (v0.23.3).
        Only after joining a team."""
        if not self.team_joined():
            return
        st = self.store
        names = [n for n in self.team_names if n != self.team_name()]
        q = st.quests[ids[0]]
        if len(ids) == 1 and q["sent_state"] in ("waiting", "accepted"):
            a = menu.addAction("Sent to %s · %s" % (q["sent_to"], q["sent_state"]))
            a.setEnabled(False)
            if self.team_can_take_back(ids[0]):          # v0.24.2
                add("Take back from %s..." % q["sent_to"], lambda: self.team_take_back_ask(ids))
        else:
            back = [i for i in ids if self.team_can_take_back(i)] if len(ids) > 1 else []
            if back:                                    # v0.24.2: several sent quests
                add("Take back %d sent quest%s..." % (len(back), "" if len(back) == 1 else "s"),
                    lambda: self.team_take_back_ask(back))
            ok = [i for i in ids if self.team_can_send(i)]
            if ok:
                sub = menu.addMenu("Send to" if len(ok) == 1 else "Send %d quests to" % len(ok))
                for n in names:
                    add(n, lambda n=n: self.team_send(ok, n), sub)
                if not names:
                    a = sub.addAction("(nobody else yet - Ctrl+T shows your team)")
                    a.setEnabled(False)
        if len(ids) == 1 and names and q["kind"] == "main" and not closed(q):
            sub = menu.addMenu("Ask a teammate first")      # v0.23.3
            for n in names:
                add(n, lambda n=n: self.team_ask_first(ids[0], n), sub)
        to = self.team_partner(ids[0]) if len(ids) == 1 else ""
        if to:                                              # v0.23.7
            if q["from_name"]:
                add("Ask %s for help..." % to, lambda: self.team_write(ids[0]))
                if self.team_can_send_back(ids[0]):
                    add("Send back to %s..." % to, lambda: self.team_send_back(ids[0]))
            else:
                add("Reply to %s..." % to, lambda: self.team_write(ids[0]))

    def bulk_menu(self, menu, add):
        """Right-click on one of several selected quests: every choice applies to all of them."""
        st, ids = self.store, self.sel_ids()
        qs = [st.quests[i] for i in ids]
        head = menu.addAction("%d quests selected" % len(ids))
        head.setEnabled(False)
        if not all(closed(q) for q in qs):
            add("Complete all\tSpace", lambda: self.complete_or_reopen([i for i in ids if not closed(st.quests[i])]))
        if any(q["done"] for q in qs):
            add("Reopen all", lambda: self.set_all(lambda i: st.set_done(i, False), ids))
        menu.addSeparator()
        sub = menu.addMenu("Deadline")
        for label, d in quick_dates():
            add("%s\t%s" % (label, d.strftime("%d.%m")),
                lambda d=d: self.set_all(lambda i: st.set_due(i, d.isoformat(), st.quests[i]["due_time"]), ids), sub)
        sub.addSeparator()
        add("Pick date and time...\tD", self.pick_deadline_selected, sub)
        if any(q["due"] for q in qs):
            add("Remove deadlines", lambda: self.set_all(lambda i: st.set_due(i, ""), ids), sub)
        sub = menu.addMenu("Remind me")
        self.fill_remind_menu(sub, ids, add)
        sub = menu.addMenu("Importance")
        for i, name in enumerate(IMPORTANCE):
            add("%s\t%d" % (name, i + 1), lambda i=i: self.set_all(lambda q: st.set_importance(q, i), ids), sub)
        self.category_menu(menu, add, ids)
        sub = menu.addMenu("Mark as")
        a = add("Milestones", lambda: self.toggle_flag_selected("milestone", ids), sub)
        a.setCheckable(True)
        a.setChecked(all(q["milestone"] for q in qs))
        a = add("Need input from someone else", lambda: self.toggle_flag_selected("waiting", ids), sub)
        a.setCheckable(True)
        a.setChecked(all(q["waiting"] for q in qs))
        a = add("Jira tasks\tJ", lambda: self.toggle_flag_selected("jira", ids), sub)
        a.setCheckable(True)
        a.setChecked(all(q["jira"] for q in qs))
        menu.addSeparator()
        if any(q["kind"] == "main" for q in qs):
            self.links_menu(menu, add, [i for i in ids if st.quests[i]["kind"] == "main"])
        sub = menu.addMenu("Arrange")
        add("Align in a row", lambda: self.align_selected("row", ids), sub)
        add("Align in a column", lambda: self.align_selected("column", ids), sub)
        if len(ids) >= 3:
            add("Space evenly", lambda: self.align_selected("even", ids), sub)
        self.chapter_move_menu(menu, add, ids, self.cur, many=True)
        self.send_menu(menu, add, ids)
        menu.addSeparator()
        add("Copy\tCtrl+C", lambda: self.copy_selected(ids))
        add("Cut\tCtrl+X", lambda: self.cut_selected(ids))
        add("Duplicate\tCtrl+D", lambda: self.duplicate_selected(ids))
        menu.addSeparator()
        n_open = sum(1 for q in qs if not closed(q))
        if n_open:
            add("Cancel %d quest%s..." % (n_open, "" if n_open == 1 else "s"), lambda: self.cancel(ids))
        n_can = sum(1 for q in qs if q["cancelled"])
        if n_can:
            add("Restore %d cancelled" % n_can, lambda: self.restore_cancelled(ids))
        add("Delete %d quests\tDel" % len(ids), lambda: self.delete_many(ids))

    def category_menu(self, menu, add, ids):
        st = self.store
        names = {st.quests[i]["category"] for i in ids}
        cur = names.pop() if len(names) == 1 else None
        sub = menu.addMenu("Category: " + cur if cur else "Category")
        opts = [("No category", "", None)] + [(c["name"], c["name"], c["color"]) for c in st.categories]
        for text, name, color in opts:
            a = add(text, lambda n=name: self.set_all(
                lambda i: st.quests[i].__setitem__("category", n), ids), sub)
            if color:
                a.setIcon(swatch(color))
            if len(ids) == 1:
                a.setCheckable(True)
                a.setChecked(name == cur)

    def chapter_move_menu(self, menu, add, ids, here, many=False):
        others = [c for c in self.store.user_chapters_in_order() if c["id"] != here]
        if not others:
            return
        sub = menu.addMenu("Move to chapter")
        for c in others:
            if many:
                add(c["name"], lambda c=c: self.move_many(ids, c["id"]), sub)
            else:
                add(c["name"], lambda c=c: self.move_to_chapter(ids[0], c["id"]), sub)

    def link_line(self, other, here_cid):
        """'○ Title · Chapter' for menus and the panel (the chapter only if it is another one)."""
        st = self.store
        o = st.quests[other]
        mark = MARK.get(st.status(other), "○")
        text = "%s  %s" % (mark, o["title"])
        if o["chapter"] != here_cid:
            text += "   · " + st.chapter_name(other)
        if sent_away(o):                    # a teammate has it (v0.23.3)
            text += "   · with " + o["sent_to"]
        return text

    def links_menu(self, menu, add, ids):
        """'Links' submenu: add links (any chapter), go to or remove existing ones."""
        st = self.store
        one = len(ids) == 1
        n = len(st.waits_for(ids[0])) + len(st.blocks(ids[0])) if one else 0
        sub = menu.addMenu(link_icon(), "Links (%d)" % n if n else "Links")
        add(("Waits for...\tL" if one else "All wait for...\tL"), lambda: self.pick_links(ids, WAITS), sub)
        add("Make others wait for this..." if one else "Make others wait for these...",
            lambda: self.pick_links(ids, BLOCKS), sub)
        if not one:
            add("Chain them left to right", lambda: self.chain_selected(ids), sub)
            return
        qid = ids[0]
        here = st.quests[qid]["chapter"]
        waits, blocks = st.waits_for(qid), st.blocks(qid)
        if not waits and not blocks:
            return
        sub.addSeparator()
        go = sub.addMenu("Go to")
        rm = sub.addMenu("Remove link")
        for title, items, remove in (("Waits for", waits, lambda o: self.unlink(o, qid)),
                                     ("Blocks", blocks, lambda o: self.unlink(qid, o))):
            if not items:
                continue
            for m in (go, rm):
                h = m.addAction(title + ":")
                h.setEnabled(False)
            for o in items:
                line = "   " + self.link_line(o, here)
                add(line, lambda o=o: self.open_quest(o), go)
                add(line, lambda o=o, remove=remove: remove(o), rm)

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

    def link_targets(self, ids=None):
        """Main quests among ids (default: the selection)."""
        ids = self.sel_ids() if ids is None else ids
        return [i for i in ids if i in self.store.quests and self.store.quests[i]["kind"] == "main"]

    def pick_links(self, ids=None, mode=WAITS):
        """Pick quests from any chapter: the given quests wait for them (WAITS), or they wait
        for the given quests (BLOCKS)."""
        self.flush_panel_edits()
        ids = self.link_targets(ids)
        if not ids:
            self.statusBar().showMessage("Select a main quest first (side quests can't wait for others).", 4000)
            return 0
        picked = links_ui.pick_links(self, self.store, ids, mode, self.cur)
        if not picked:
            return 0
        if mode == WAITS:
            n = self.store.link_many(ids, picked)
        else:
            n = self.store.link_many(picked, ids)
        if n:
            self.schedule_refresh()
        return n

    def chain_selected(self, ids=None):
        """Each selected main quest waits for the one on its left (top first on a tie)."""
        st = self.store
        ids = sorted(self.link_targets(ids), key=lambda i: (st.quests[i]["x"], st.quests[i]["y"]))
        n = sum(st.link_many([b], [a]) for a, b in zip(ids, ids[1:]))
        if n:
            self.schedule_refresh()
        return n

    def link_badge(self, qid, gpos=None):
        """Click on a card's link badge: jump to the linked quest in another chapter
        (a small menu if there are several)."""
        st = self.store
        if qid not in st.quests:
            return
        waits, blocks = st.outside_links(qid)
        items = [("Waits for", o) for o in waits] + [("Blocks", o) for o in blocks]
        if not items:
            return
        if len(items) == 1:
            self.open_quest(items[0][1])
            return
        menu = QMenu(self)
        acts = {}
        here = st.quests[qid]["chapter"]
        last = None
        for kind, o in items:
            if kind != last:
                h = menu.addAction(kind + ":")
                h.setEnabled(False)
                last = kind
            acts[menu.addAction("   " + self.link_line(o, here))] = o
        chosen = menu.exec(gpos or QCursor.pos())
        if chosen in acts:
            self.open_quest(acts[chosen])
