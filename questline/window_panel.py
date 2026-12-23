"""The quest panel (right side): building it, filling it, and what its boxes and buttons do. Also the Group panel (several selected).

Part of MainWindow (see window.py); split out of window.py in Phase 15."""

from PySide6.QtCore import Qt, QUrl, QTimer
from PySide6.QtGui import QDesktopServices, QTextCursor
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
                               QPlainTextEdit, QComboBox, QMenu, QInputDialog, QMessageBox,
                               QCheckBox, QBoxLayout, QFrame)

from .config import IMPORTANCE
from .store import valid_url, new_task, set_task_done
from .theme import (PANEL, MUTED, BLUE, AMBER, RED, STATUS_STYLE, DUE_TEXT_COLOR, IMPORTANCE_STYLE,
                    swatch)
from .icons import TrashButton, bell_icon, link_icon
from .editors import TitleEdit, TaskList
from .donewhen_ui import DoneWhenBox
from .dialogs import ask_deadline
from . import parts
from . import motion


class PanelMixin:
    def build_detail(self):
        w = QWidget()
        w.setObjectName("detail")
        w.setStyleSheet("#detail{background:%s;} #panelCol{background:transparent;}" % PANEL)
        # Three groups: they stack (side by side layout) or sit next to each other as columns
        # (tall layout, Phase 17): details | notes and links | tasks.
        self.detail_box = QBoxLayout(QBoxLayout.Direction.TopToBottom, w)
        self.detail_box.setContentsMargins(18, 18, 18, 18)
        self.detail_box.setSpacing(10)
        self.detail_cols = []
        for _i in range(3):
            col = QWidget()
            col.setObjectName("panelCol")
            cl = QVBoxLayout(col)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.setSpacing(10)
            self.detail_box.addWidget(col)
            self.detail_cols.append(cl)
        v = self.detail_cols[0]
        self.tag = QLabel("")
        self.title_edit = TitleEdit()       # wraps onto up to 3 lines (Phase 10)
        self.title_edit.setStyleSheet("font-size:16px;font-weight:600;")
        self.title_edit.editingFinished.connect(self.on_title_edited)
        self.title_edit.returnPressed.connect(self.title_done)
        self.cat_combo = QComboBox()
        self.cat_combo.activated.connect(self.on_category_chosen)
        self.due_btn = QPushButton("No deadline")
        self.due_btn.setObjectName("dueBtn")
        self.due_btn.setToolTip("Set or change the deadline  (D)")
        self.due_btn.clicked.connect(lambda: self.pick_deadline(self.selected))
        self.imp_combo = QComboBox()
        self.imp_combo.setToolTip("Importance  (keys 1-4 on the map)")
        for i, name in enumerate(IMPORTANCE):
            self.imp_combo.addItem(name, i)
        self.imp_combo.activated.connect(self.on_importance_chosen)
        due_row = QHBoxLayout()
        due_row.setSpacing(8)
        due_row.addWidget(self.due_btn, 1)
        self.remind_btn = QPushButton("")
        self.remind_btn.setObjectName("remindBtn")
        self.remind_btn.setIcon(bell_icon(MUTED))
        self.remind_btn.clicked.connect(self.remind_button_menu)
        due_row.addWidget(self.imp_combo)
        self.wait_check = QCheckBox("Needs input from someone else")
        self.wait_check.clicked.connect(self.on_wait_clicked)
        self.wait_edit = QLineEdit()
        self.wait_edit.setPlaceholderText("Waiting on (name / team), optional")
        self.wait_edit.editingFinished.connect(self.on_wait_edited)
        self.jira_check = QCheckBox("Jira task   (shows “| J” after the title)")
        self.jira_check.setToolTip("Mark this quest as a Jira task  (J on the map)")
        self.jira_check.clicked.connect(self.on_jira_clicked)
        self.mile_check = QCheckBox("Milestone")
        self.mile_check.setToolTip("A diamond on the card, and a place on the milestone timeline  (Ctrl+L)")
        self.mile_check.clicked.connect(self.on_milestone_clicked)
        self.jira_edit = QLineEdit()
        self.jira_edit.setPlaceholderText("Jira link: https://...")
        self.jira_edit.setToolTip("Web address of the Jira task. Ctrl+click “| J” on the card to open it")
        self.jira_edit.editingFinished.connect(self.on_jira_edited)
        self.jira_edit.textEdited.connect(self.on_jira_typed)
        self._jira_typed = False
        self.jira_open = QPushButton("Open")
        self.jira_open.setToolTip("Open the Jira link in your web browser")
        self.jira_open.clicked.connect(lambda: self.open_jira(self.selected))
        jira_row = QHBoxLayout()
        jira_row.setSpacing(8)
        jira_row.addWidget(self.jira_edit, 1)
        jira_row.addWidget(self.jira_open)
        self.desc_edit = QPlainTextEdit()
        self.desc_edit.setPlaceholderText("Notes / description")
        self.desc_edit.setFixedHeight(72)
        self.desc_edit.textChanged.connect(self.on_desc_changed)
        self.dw_box = DoneWhenBox()         # v0.24.3: Done when / Result
        self.dw_box.toggled.connect(self.on_done_when_clicked)
        self.dw_box.edited.connect(self.on_done_when_typed)
        parts.label(self.dw_box, "done_when_box")
        self.req_label = QLabel("")         # side quests: "Optional. Hangs under: ..."
        self.req_label.setObjectName("muted")
        self.req_label.setWordWrap(True)
        self.links_box = QWidget()          # main quests: what it waits for / what waits for it
        self.links_box.setObjectName("linksBox")
        lv = QVBoxLayout(self.links_box)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(2)
        head = QHBoxLayout()
        head.setSpacing(4)
        self.links_head = QLabel("WAITS FOR")
        self.links_head.setObjectName("h")
        self.links_add = QPushButton("+ Waits for...")
        self.links_add.setObjectName("linkBtn")
        self.links_add.setToolTip("Make this quest wait for other quests, in any chapter  (L on the map)")
        self.links_add.clicked.connect(lambda: self.pick_links())
        head.addWidget(self.links_head)
        head.addStretch(1)
        head.addWidget(self.links_add)
        lv.addLayout(head)
        self.links_rows = QVBoxLayout()
        self.links_rows.setSpacing(1)
        lv.addLayout(self.links_rows)
        self.sub_list = TaskList()          # each task in its own box (Phase 10)
        self.sub_list.toggled.connect(self.on_task_toggled)
        self.sub_list.renamed.connect(self.on_task_renamed)
        self.sub_list.moved.connect(self.on_task_moved)
        self.sub_list.deleted.connect(self.on_task_deleted)
        self.sub_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.sub_list.customContextMenuRequested.connect(self.subtask_menu)
        self.sub_add = QLineEdit()
        self.sub_add.setPlaceholderText("Add a task and press Enter")
        self.sub_add.returnPressed.connect(self.add_subtask)
        self.btn_complete = QPushButton("Complete quest")
        self.btn_complete.setObjectName("primary")
        self.btn_complete.clicked.connect(self.toggle_complete)
        self.btn_del = TrashButton("Delete quest  (Del)")
        self.btn_del.clicked.connect(self.delete_selected)
        end_row = QHBoxLayout()
        end_row.setSpacing(8)
        end_row.addWidget(self.btn_complete, 1)        # wide, on the left
        end_row.addWidget(self.btn_del)
        self.team_box = QFrame()            # "New from Berk" + Accept / Decline (v0.23.1)
        self.team_box.setObjectName("teamBox")
        tb = QVBoxLayout(self.team_box)
        tb.setContentsMargins(10, 8, 10, 8)
        tb.setSpacing(6)
        self.team_line = QLabel("")
        self.team_line.setWordWrap(True)
        tb.addWidget(self.team_line)
        self.team_btns = QWidget()
        tr = QHBoxLayout(self.team_btns)
        tr.setContentsMargins(0, 0, 0, 0)
        tr.setSpacing(8)
        self.btn_accept = QPushButton("Accept")
        self.btn_accept.setObjectName("primary")
        self.btn_accept.clicked.connect(lambda: self.selected and self.team_accept(self.selected))
        self.btn_decline = QPushButton("Decline...")
        self.btn_decline.clicked.connect(lambda: self.selected and self.team_decline(self.selected))
        tr.addWidget(self.btn_accept, 1)
        tr.addWidget(self.btn_decline, 1)
        tb.addWidget(self.team_btns)
        self.team_talk = QWidget()          # Ask for help / Send back / Reply (v0.23.7)
        tt = QHBoxLayout(self.team_talk)
        tt.setContentsMargins(0, 0, 0, 0)
        tt.setSpacing(8)
        self.btn_team_write = QPushButton("Ask for help...")
        self.btn_team_write.clicked.connect(lambda: self.selected and self.team_write(self.selected))
        self.btn_send_back = QPushButton("Send back...")
        self.btn_send_back.clicked.connect(
            lambda: self.selected and self.team_send_back(self.selected))
        self.btn_take_back = QPushButton("Take back...")    # v0.24.2: a quest I sent
        self.btn_take_back.clicked.connect(
            lambda: self.selected and self.team_take_back_ask([self.selected]))
        tt.addWidget(self.btn_team_write, 1)
        tt.addWidget(self.btn_send_back, 1)
        tt.addWidget(self.btn_take_back, 1)
        tb.addWidget(self.team_talk)
        parts.label(self.team_box, "team_box")
        self.team_box.hide()
        for wdg in (self.tag, self.team_box, self.title_edit):
            v.addWidget(wdg)
        v.addLayout(due_row)
        v.addWidget(self.remind_btn)
        cat_row = QHBoxLayout()             # side by side: the panel must not get any taller
        cat_row.setSpacing(8)
        cat_row.addWidget(self.cat_combo, 1)
        cat_row.addWidget(self.mile_check)
        v.addLayout(cat_row)
        for wdg in (self.wait_check, self.wait_edit, self.jira_check):
            v.addWidget(wdg)
        self.jira_box = QWidget()           # link box + Open: only shown for Jira tasks
        self.jira_box.setObjectName("jiraBox")
        jira_row.setContentsMargins(0, 0, 0, 0)
        self.jira_box.setLayout(jira_row)
        v.addWidget(self.jira_box)
        v.addStretch(1)                     # keeps them at the top of their column
        v = self.detail_cols[1]
        for wdg in (self.desc_edit, self.dw_box, self.req_label, self.links_box):
            v.addWidget(wdg)
        v = self.detail_cols[2]
        hh = QLabel("TASKS")
        hh.setObjectName("h")
        v.addWidget(hh)
        v.addWidget(self.sub_list, 1)
        v.addWidget(self.sub_add)
        v.addLayout(end_row)
        return w

    def build_multi(self):
        """Panel shown while several quests are selected: edits apply to all of them."""
        w = QWidget()
        w.setObjectName("multi")
        w.setStyleSheet("#multi{background:%s;} #panelCol{background:transparent;}" % PANEL)
        self.multi_box = QBoxLayout(QBoxLayout.Direction.TopToBottom, w)    # like detail_box
        self.multi_box.setContentsMargins(18, 18, 18, 18)
        self.multi_box.setSpacing(10)
        self.multi_cols = []
        for _i in range(3):
            col = QWidget()
            col.setObjectName("panelCol")
            cl = QVBoxLayout(col)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.setSpacing(10)
            self.multi_box.addWidget(col)
            self.multi_cols.append(cl)
        v = self.multi_cols[0]
        self.m_head = QLabel("")
        self.m_head.setStyleSheet("color:%s;font-weight:700;font-size:11px;" % BLUE)
        self.m_names = QLabel("")
        self.m_names.setObjectName("muted")
        self.m_names.setWordWrap(True)
        self.m_cat = QComboBox()
        self.m_cat.activated.connect(self.on_multi_category)
        self.m_due = QPushButton("Deadline...")
        self.m_due.setObjectName("dueBtn")
        self.m_due.setToolTip("Set the same deadline for all of them  (D)")
        self.m_due.clicked.connect(self.pick_deadline_selected)
        self.m_imp = QComboBox()
        self.m_imp.setToolTip("Importance for all of them  (keys 1-4 on the map)")
        self.m_imp.activated.connect(self.on_multi_importance)
        due_row = QHBoxLayout()
        due_row.setSpacing(8)
        due_row.addWidget(self.m_due, 1)
        due_row.addWidget(self.m_imp)
        self.m_wait = QCheckBox("Need input from someone else")
        self.m_wait.clicked.connect(lambda _c: self.toggle_flag_selected("waiting"))
        self.m_jira = QCheckBox("Jira tasks")
        self.m_jira.clicked.connect(lambda _c: self.toggle_flag_selected("jira"))
        self.m_mile = QCheckBox("Milestones")
        self.m_mile.clicked.connect(lambda _c: self.toggle_flag_selected("milestone"))
        self.m_links = QPushButton("  All wait for...")
        self.m_links.setIcon(link_icon())
        self.m_links.setToolTip("Make all selected quests wait for other quests, in any chapter  (L)")
        self.m_links.clicked.connect(lambda: self.pick_links())
        hint = QLabel("Right-click one of the selected quests for more: links, arrange, "
                      "move to a chapter, copy.\nCtrl+click adds or removes a quest.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        self.m_complete = QPushButton("Complete all")
        self.m_complete.setObjectName("primary")
        self.m_complete.clicked.connect(self.toggle_selected_done)
        self.m_del = TrashButton("Delete these quests  (Del)")
        self.m_del.clicked.connect(self.delete_selected)
        end_row = QHBoxLayout()
        end_row.setSpacing(8)
        end_row.addWidget(self.m_complete, 1)
        end_row.addWidget(self.m_del)
        for wdg in (self.m_head, self.m_names):
            v.addWidget(wdg)
        v.addStretch(1)
        v = self.multi_cols[1]
        v.addWidget(self.m_cat)
        v.addLayout(due_row)
        for wdg in (self.m_mile, self.m_wait, self.m_jira, self.m_links):
            v.addWidget(wdg)
        v.addStretch(1)
        v = self.multi_cols[2]
        v.addWidget(hint)
        v.addStretch(1)
        v.addLayout(end_row)
        return w

    def refresh_panel(self):
        q = self.store.quests.get(self.selected)
        if q is None:
            self.selected = self.panel_qid = None
            if len(self.sel_ids()) > 1:
                self.refresh_multi()
            else:
                self.stack.setCurrentIndex(0)
            return
        self._loading = True
        same_quest = self.panel_qid == q["id"]
        self.panel_qid = q["id"]
        self.stack.setCurrentIndex(1)
        if not same_quest:                  # v0.24: the panel fades in for another quest
            self.sub_list.pops.clear()
            motion.fade_widget(self.stack.currentWidget())
        st = self.store.status(q["id"])
        col = STATUS_STYLE[st][1]
        label = STATUS_STYLE[st][2].upper() + ("  ·  SIDE QUEST" if q["kind"] == "side" else "")
        if q["waiting"] and st not in ("done", "cancelled"):
            label += "  ·  WAITING"
            col = BLUE
        held = self.store.held_by(q["id"]) if st == "locked" else []
        if held:                            # v0.23.3: a teammate has what it waits for
            label += "  ·  WAITS FOR " + ", ".join(held).upper()
        tip = ""
        if st == "cancelled":
            label = label.replace("CANCELLED", "CANCELLED " + q["cancelled"][8:10] + "."
                                  + q["cancelled"][5:7])
            note = q["cancel_note"]
            if note:
                label += "  ·  " + (note if len(note) <= 26 else note[:24] + "…")
                tip = "Why: " + note
        self.tag.setText(label)
        self.tag.setToolTip(tip)
        self.tag.setStyleSheet("color:%s;font-weight:700;font-size:11px;" % col)
        self.refresh_team_box(q)
        typing = lambda box: same_quest and box.hasFocus()  # v0.23.9: a refresh from the team
        if not typing(self.title_edit):                     # check never wipes what you type
            self.title_edit.setText(q["title"])
        if self.desc_edit.toPlainText() != q["desc"]:   # keeps the cursor while typing
            self.desc_edit.setPlainText(q["desc"])
            if any(i == q["id"] and q["desc"].endswith(line)
                   for i, line in self.team_note_lines[-20:]):
                self.desc_edit.moveCursor(QTextCursor.MoveOperation.End)   # newest note (v0.23.7)
        self.refresh_due_button(q)
        self.refresh_remind_button(q)
        self.imp_combo.setCurrentIndex(q["importance"])
        self.imp_combo.setStyleSheet("color:%s;" % IMPORTANCE_STYLE[q["importance"]][1]
                                     if q["importance"] != 1 else "")

        self.cat_combo.clear()
        self.cat_combo.addItem("No category", "")
        for c in self.store.categories:
            self.cat_combo.addItem(swatch(c["color"]), c["name"], c["name"])
        self.cat_combo.addItem("+ New category...", "__new__")
        idx = self.cat_combo.findData(q["category"])
        self.cat_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.wait_check.setChecked(q["waiting"])
        if not typing(self.wait_edit):
            self.wait_edit.setText(q["waiting_on"])
        self.wait_edit.setVisible(q["waiting"])        # only while ticked
        self.mile_check.setChecked(q["milestone"])
        self.jira_check.setChecked(q["jira"])
        if not typing(self.jira_edit):
            self.jira_edit.setText(q["jira_url"])
            self._jira_typed = False
        self.jira_box.setVisible(q["jira"])
        self.jira_open.setEnabled(bool(q["jira_url"]))
        self.check_jira_text(q["jira_url"])
        self.dw_box.show_quest(q, bool(q["from_name"] and q["team_id"]), typing)

        side = q["kind"] == "side"
        self.req_label.setVisible(side)
        self.links_box.setVisible(not side)
        if side:
            p = self.store.quests.get(q["deps"][0]) if q["deps"] else None
            self.req_label.setText("Optional. Hangs under: " + (p["title"] if p else "-"))
        else:
            self.refresh_links(q)
        keep = self._task_row if self._task_row is not None else (
            self.sub_list.currentRow() if same_quest else -1)
        self._task_row = None
        if not (same_quest and self.sub_list.state() == self.sub_list.State.EditingState):
            self.sub_list.set_tasks(q["subtasks"], keep)    # (not while renaming a task)
        self.btn_complete.setText("Restore quest" if st == "cancelled" else
                                  "Reopen quest" if q["done"] else "Complete quest")
        self.btn_complete.setEnabled(st in ("done", "cancelled") or st != "locked")
        self._loading = False

    def refresh_team_box(self, q):
        """Received and not answered: Accept / Decline. Sent: to whom, and their answer."""
        if q["incoming"]:
            self.team_line.setText("<b>New from %s</b><br>Accept it to make it yours, or decline "
                                   "with a short note." % q["from_name"])
        elif q["from_name"]:
            self.team_line.setText("From %s" % q["from_name"])
        elif q["sent_state"] == "returned":
            self.team_line.setText("↩ Sent back by %s (see the notes)" % q["sent_to"])
        elif q["sent_to"]:
            self.team_line.setText("Sent to %s · %s" % (q["sent_to"], q["sent_state"]))
        self.team_btns.setVisible(q["incoming"])
        to = self.team_partner(q["id"])
        self.btn_team_write.setText("Ask for help..." if q["from_name"] else "Reply...")
        self.btn_team_write.setToolTip(("A note to %s; the quest stays yours" if q["from_name"]
                                        else "A note to %s about this quest") % to)
        self.btn_send_back.setToolTip("Give it back to %s, with a note" % to)
        self.btn_send_back.setVisible(self.team_can_send_back(q["id"]))
        back = self.team_can_take_back(q["id"])
        self.btn_take_back.setVisible(back)
        if back:
            self.btn_take_back.setToolTip("Take it back from %s: it is your quest again" % q["sent_to"])
        self.team_talk.setVisible(bool(to) or back)
        self.team_box.setVisible(bool(q["incoming"] or q["from_name"] or q["sent_to"]))

    def refresh_remind_button(self, q):
        live = self.store.reminder_waiting(q["id"])
        b = self.remind_btn
        b.setIcon(bell_icon(AMBER if live else MUTED))
        b.setProperty("live", bool(live))
        b.style().unpolish(b)
        b.style().polish(b)
        b.setText("  Reminder: " + self.store.short_stamp(q["remind_at"]) if live else "  Remind me...")
        b.setToolTip(parts.tip("reminder_btn", (
            "Reminder: %s  (click to change)" % self.store.long_stamp(q["remind_at"])) if live
            else "Remind me about this quest...  (R on the map)"))

    def refresh_due_button(self, q, btn=None):
        btn = btn or self.due_btn
        state = self.store.due_state(q["id"])
        text = self.store.due_long(q["id"])
        if self.store.at_risk(q["id"]):
            text += "  - still locked!"
        btn.setText(text)
        btn.setStyleSheet("color:%s;" % (DUE_TEXT_COLOR[state] if q["due"] else MUTED))

    def refresh_links(self, q):
        """The 'Waits for' / 'Blocks' lines in the panel."""
        lay = self.links_rows
        while lay.count():
            it = lay.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
        st, qid = self.store, q["id"]
        waits, blocks = st.waits_for(qid), st.blocks(qid)
        if not waits:
            none = QLabel("nothing: it can be done any time")
            none.setObjectName("muted")
            lay.addWidget(none)
        for o in waits:
            lay.addWidget(self.link_row(o, q["chapter"], lambda o=o: self.unlink(o, qid),
                                        "Stop waiting for this quest"))
        if blocks:
            h = QLabel("BLOCKS")
            h.setObjectName("h")
            parts.label(h, "blocks_list", "These quests wait for this one")
            lay.addWidget(h)
            for o in blocks:
                lay.addWidget(self.link_row(o, q["chapter"], lambda o=o: self.unlink(qid, o),
                                            "That quest stops waiting for this one"))

    def link_row(self, other, here_cid, remove, remove_tip):
        st = self.store
        row = QWidget()
        row.setObjectName("linkRow")
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(2)
        full = self.link_line(other, here_cid)
        jump = QPushButton()
        jump.setObjectName("linkJump")
        o = st.quests[other]
        jump.setProperty("done", bool(o["done"] or o["cancelled"]))
        jump.setText(jump.fontMetrics().elidedText(full, Qt.TextElideMode.ElideRight, 220))
        jump.setToolTip("%s\n%s · %s\nClick to go there" % (
            o["title"], st.chapter_name(other), STATUS_STYLE[st.status(other)][2].lower()))
        jump.clicked.connect(lambda: self.open_quest(other))
        x = QPushButton("✕")
        x.setObjectName("linkX")
        x.setToolTip(remove_tip)
        x.clicked.connect(lambda _c=False: remove())
        h.addWidget(jump, 1)
        h.addWidget(x)
        return row

    # ---- category / waiting
    def set_category(self, qid, name):
        self.store.quests[qid]["category"] = name
        self.schedule_refresh()

    def set_waiting(self, qid, flag):
        q = self.store.quests[qid]
        q["waiting"] = flag
        if not flag:
            q["waiting_on"] = ""
        self.schedule_refresh()

    def on_category_chosen(self, index):
        q = self.current_quest()
        if not q:
            return
        val = self.cat_combo.itemData(index)
        if val == "__new__":
            name = self.ask("New category", "Category name:")
            if not name:
                self.refresh_panel()        # put the box back to the real value
                return
            val = self.store.add_category(name)
        self.set_category(q["id"], val or "")

    def on_wait_clicked(self, checked):
        q = self.current_quest()
        if q:
            self.set_waiting(q["id"], checked)

    def on_wait_edited(self):
        q = self.store.quests.get(self.panel_qid)
        if q and not self._loading:
            t = self.wait_edit.text().strip()
            if t != q["waiting_on"]:
                q["waiting_on"] = t
                self.schedule_refresh()

    # ---- milestones (v0.27)
    def set_milestone(self, qid, flag):
        if qid in self.store.quests:
            self.store.set_milestone(qid, flag)
            self.schedule_refresh()

    def on_milestone_clicked(self, checked):
        q = self.current_quest()
        if q:
            self.set_milestone(q["id"], checked)

    # ---- Jira flag and link
    def set_jira(self, qid, flag):
        if qid in self.store.quests:
            self.store.set_jira(qid, flag)
            self.schedule_refresh()

    def jira_key(self):
        """J on the map: switch the Jira flag of the selected quest(s)."""
        if self.several():
            on = self.toggle_flag_selected("jira")
            self.statusBar().showMessage("%d quests are %s Jira tasks"
                                         % (len(self.sel_ids()), "now" if on else "no longer"), 3000)
            return
        q = self.current_quest()
        if q is None:
            self.statusBar().showMessage("Select a quest first.", 3000)
            return
        self.set_jira(q["id"], not q["jira"])
        self.statusBar().showMessage('"%s" is %s a Jira task' % (q["title"], "now" if q["jira"] else "no longer"), 3000)

    def on_jira_clicked(self, checked):
        q = self.current_quest()
        if q:
            self.set_jira(q["id"], checked)

    def on_jira_typed(self, text):
        self._jira_typed = True
        self.check_jira_text(text)

    def check_jira_text(self, text):
        """Red outline while the link box holds something that is not a web address."""
        bad = bool(text.strip()) and not valid_url(text)
        self.jira_edit.setStyleSheet("border:1px solid %s;" % RED if bad else "")
        self.jira_edit.setToolTip(parts.tip("jira_link_box", "Not a web address. It must start with "
                                            "http:// or https://" if bad else "Web address of the "
                                            "Jira task. Ctrl+click “| J” on the card to open it"))

    def on_jira_edited(self):
        q = self.store.quests.get(self.panel_qid)
        if q is None or self._loading:
            return
        u = self.jira_edit.text().strip()
        if u == q["jira_url"]:
            return
        if u and not valid_url(u):
            self.statusBar().showMessage("Jira link not saved: it must start with http:// or https://", 5000)
            return
        self.store.set_jira_url(q["id"], u)
        self._jira_typed = False
        self.schedule_refresh()

    def open_jira(self, qid):
        """Open the quest's Jira link in the web browser; without a link, ask for one first."""
        q = self.store.quests.get(qid)
        if q is None:
            return
        url = q["jira_url"]
        if not url:
            while True:
                text, ok = QInputDialog.getText(self, "Jira link", '"%s" has no Jira link yet.\n'
                                                "Paste the address of the Jira task:" % q["title"])
                if not ok or not text.strip():
                    return
                if valid_url(text):
                    break
                QMessageBox.warning(self, "Jira link", "That is not a web address.\n"
                                    "It must start with http:// or https://")
            url = text.strip()
            self.store.set_jira_url(qid, url)
            self.schedule_refresh()
        self.statusBar().showMessage("Opening " + url, 4000)
        if not self.open_url(QUrl(url)):
            QMessageBox.warning(self, "Jira link", "Windows could not open:\n" + url)

    def open_url(self, qurl):           # replaced in tests so no real browser starts
        return QDesktopServices.openUrl(qurl)

    # ---- detail panel actions
    def current_quest(self):
        return self.store.quests.get(self.selected)

    def set_done(self, qid, done):
        """Returns False when it was not finished after all (a teammate question said no)."""
        self.flush_panel_edits()                # a Result just typed goes with it (v0.24.3)
        if done and not self.team_ok_to_finish([qid]):
            return False
        self.store.set_done(qid, done)
        self.schedule_refresh()
        return True

    # ---- deadlines and importance
    def pick_deadline(self, qid):
        q = self.store.quests.get(qid)
        if q is None:
            self.statusBar().showMessage("Select a quest first.", 3000)
            return
        res = ask_deadline(self, q)
        if res is not None:
            self.set_due(qid, *res)

    def set_due(self, qid, date_str, time_str=""):
        self.store.set_due(qid, date_str, time_str)
        self.schedule_refresh()

    def set_importance(self, qid, level):
        if qid in self.store.quests:
            self.store.set_importance(qid, level)
            self.schedule_refresh()

    def on_importance_chosen(self, index):
        q = self.current_quest()
        if q:
            self.set_importance(q["id"], index)

    def importance_key(self, level):
        """Keys 1-4 on the map: Low / Normal / High / Critical for the selected quest(s)."""
        if self.several():
            self.set_all(lambda i: self.store.set_importance(i, level))
            self.statusBar().showMessage("Importance of %d quests: %s"
                                         % (len(self.sel_ids()), IMPORTANCE[level]), 3000)
            return
        q = self.current_quest()
        if q is None:
            self.statusBar().showMessage("Select a quest first.", 3000)
            return
        self.set_importance(q["id"], level)
        self.statusBar().showMessage('Importance of "%s": %s' % (q["title"], IMPORTANCE[level]), 3000)

    def toggle_complete(self):
        q = self.current_quest()
        if q and q["cancelled"]:
            self.restore_cancelled([q["id"]])
        elif q:
            self.set_done(q["id"], not q["done"])

    def refresh_multi(self):
        ids = self.sel_ids()
        qs = [self.store.quests[i] for i in ids]
        self._loading = True
        self.stack.setCurrentIndex(2)
        self.m_head.setText("%d QUESTS SELECTED" % len(qs))
        names = ["• " + (q["title"] if len(q["title"]) <= 42 else q["title"][:40] + "…") for q in qs[:6]]
        if len(qs) > 6:
            names.append("… and %d more" % (len(qs) - 6))
        self.m_names.setText("\n".join(names))

        cats = {q["category"] for q in qs}
        self.m_cat.clear()
        if len(cats) > 1:
            self.m_cat.addItem("Category: mixed", "__mixed__")
        self.m_cat.addItem("No category", "")
        for c in self.store.categories:
            self.m_cat.addItem(swatch(c["color"]), c["name"], c["name"])
        self.m_cat.addItem("+ New category...", "__new__")
        self.m_cat.setCurrentIndex(0 if len(cats) > 1 else max(0, self.m_cat.findData(cats.pop())))

        levels = {q["importance"] for q in qs}
        self.m_imp.clear()
        if len(levels) > 1:
            self.m_imp.addItem("Mixed", None)
        for i, name in enumerate(IMPORTANCE):
            self.m_imp.addItem(name, i)
        self.m_imp.setCurrentIndex(0 if len(levels) > 1 else self.m_imp.findData(levels.pop()))

        dues = {(q["due"], q["due_time"]) for q in qs}
        if len(dues) > 1:
            self.m_due.setText("Deadlines: mixed")
            self.m_due.setStyleSheet("color:%s;" % MUTED)
        else:
            self.refresh_due_button(qs[0], self.m_due)

        for box, key in ((self.m_wait, "waiting"), (self.m_jira, "jira"),
                         (self.m_mile, "milestone")):
            n = sum(1 for q in qs if q[key])
            box.setTristate(0 < n < len(qs))
            box.setCheckState(Qt.CheckState.PartiallyChecked if 0 < n < len(qs) else
                              Qt.CheckState.Checked if n else Qt.CheckState.Unchecked)
        self.m_complete.setText("Reopen all" if all(q["done"] for q in qs) else "Complete all")
        self._loading = False

    def on_multi_category(self, index):
        val = self.m_cat.itemData(index)
        if val == "__mixed__" or self._loading:
            return
        if val == "__new__":
            val = self.ask("New category", "Category name:")
            if not val:
                self.refresh_panel()
                return
            val = self.store.add_category(val)
        self.set_all(lambda i: self.store.quests[i].__setitem__("category", val or ""))

    def on_multi_importance(self, index):
        level = self.m_imp.itemData(index)
        if level is not None and not self._loading:
            self.set_all(lambda i: self.store.set_importance(i, level))

    def on_title_edited(self):
        q = self.store.quests.get(self.panel_qid)
        if q and not self._loading:
            t = self.title_edit.text().strip()
            if t and t != q["title"]:
                q["title"] = t
                self.schedule_refresh()

    def on_done_when_clicked(self, on):
        """v0.24.3: the tick opens / folds the Done when and Result boxes."""
        q = self.current_quest()
        if q and not self._loading:
            q["done_when_on"] = bool(on)
            self.schedule_refresh()

    def on_done_when_typed(self, field, text):
        """Saved after a short pause, like the notes; the card's mark follows."""
        q = self.store.quests.get(self.panel_qid)
        if q is None or self._loading:
            return
        had = self.store.needs_result(q["id"]), bool(q["done_when"].strip())
        q[field] = text
        self.desc_timer.start()
        if (self.store.needs_result(q["id"]), bool(q["done_when"].strip())) != had:
            QTimer.singleShot(0, self.refresh_scene)       # the mark on the card changes

    def on_desc_changed(self):
        q = self.store.quests.get(self.panel_qid)
        if q and not self._loading:
            q["desc"] = self.desc_edit.toPlainText()
            self.desc_timer.start()         # restarts the pause timer on every keystroke

    def add_subtask(self):
        q = self.current_quest()
        t = self.sub_add.text().strip()
        if q and t:
            q["subtasks"].append(new_task(t))
            self.sub_add.clear()
            self.schedule_refresh()

    def task_changed(self, row):
        """After a task edit: keep that task selected, record one undo step, redraw."""
        self._task_row = row
        self.schedule_refresh()

    def on_task_toggled(self, row, done):
        q = self.current_quest()
        if q and 0 <= row < len(q["subtasks"]):
            set_task_done(q["subtasks"][row], done)
            self.task_changed(row)
            if done:
                self.sub_list.pop_tick(row)     # v0.24: the tick pops in

    def on_task_renamed(self, row, text):
        q = self.current_quest()
        if q and 0 <= row < len(q["subtasks"]) and text:
            q["subtasks"][row]["text"] = text
            self.task_changed(row)

    def on_task_moved(self, frm, to):
        q = self.current_quest()
        if q and self.store.move_task(q, frm, to):
            self.task_changed(to)

    def on_task_deleted(self, row):
        q = self.current_quest()
        if q and 0 <= row < len(q["subtasks"]):
            del q["subtasks"][row]
            self.task_changed(min(row, len(q["subtasks"]) - 1))

    def subtask_menu(self, pos):
        item = self.sub_list.itemAt(pos)
        q = self.current_quest()
        if item is None or q is None:
            return
        row = self.sub_list.row(item)
        n = len(q["subtasks"])
        menu = QMenu(self)
        done = q["subtasks"][row]["done"]
        a_tick = menu.addAction("Mark not done\tSpace" if done else "Mark done\tSpace")
        a_ren = menu.addAction("Rename\tF2")
        menu.addSeparator()
        a_up = menu.addAction("Move up\tAlt+Up")
        a_down = menu.addAction("Move down\tAlt+Down")
        a_up.setEnabled(row > 0)
        a_down.setEnabled(row < n - 1)
        menu.addSeparator()
        a_del = menu.addAction("Delete task\tDel")
        chosen = menu.exec(self.sub_list.mapToGlobal(pos))
        if chosen is a_tick:
            self.on_task_toggled(row, not done)
        elif chosen is a_ren:
            self.sub_list.rename(row)
        elif chosen is a_up:
            self.on_task_moved(row, row - 1)
        elif chosen is a_down:
            self.on_task_moved(row, row + 1)
        elif chosen is a_del:
            self.on_task_deleted(row)
