"""The chapter list (left side).

Part of MainWindow (see window.py); split out of window.py in Phase 15."""

from PySide6.QtCore import Qt, QSize, QPoint
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QLabel, QListWidgetItem, QProgressBar, QMenu,
                               QInputDialog, QMessageBox)

from .config import INBOX
from .theme import RED
from .templates import TEMPLATES
from . import motion


class ChapterMixin:
    def refresh_sidebar(self):
        self._late_seen = self.overdue_ids()   # what the overdue counts below are based on
        self.chap_list.blockSignals(True)
        self.chap_list.clear()
        row = 0
        for i, c in enumerate(self.store.user_chapters_in_order()):
            done, total = self.store.progress(c["id"])
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, c["id"])
            item.setSizeHint(QSize(168 if self.layout_kind == "tall" else 190, 60))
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
            val = int(100 * done / total) if total else 0
            motion.glide_bar(bar, self._bar_vals.get(c["id"]), val)     # fills smoothly (v0.24)
            self._bar_vals[c["id"]] = val
            if c["id"] == INBOX:
                text = "%d waiting" % (total - done)
            else:
                text = "%d of %d done" % (done, total)
            late = sum(1 for q in self.store.chapter_quests(c["id"])
                       if self.store.due_state(q["id"]) == "overdue")
            if late:
                text += "  <span style='color:%s'>· %d overdue</span>" % (RED, late)
            info = QLabel(text)
            info.setObjectName("muted")
            for x in (name, bar, info):
                lay.addWidget(x)
            self.chap_list.setItemWidget(item, w)
            if c["id"] == self.cur:
                row = i
        self.chap_list.fixed = {i for i, c in enumerate(self.store.user_chapters_in_order())
                                if c.get("special")}         # Inbox and Loose stay put
        self.chap_list.setCurrentRow(row)
        self.chap_list.blockSignals(False)

    def on_chapter_selected(self, item, _prev=None):
        if item is None:
            return
        if self.flush_panel_edits():            # a typed title: mini window + list too (v0.23.9)
            self.schedule_refresh()
        self.cur = item.data(Qt.ItemDataRole.UserRole)
        self.selected = None
        self.refresh_scene()
        self.refresh_panel()
        self.center_view()
        ch = self.store.chapter(self.cur)
        self.chapter_label.setText("Chapter: " + (ch["name"] if ch else ""))
        self.refresh_calendar()

    def chapter_menu(self, pos):
        item = self.chap_list.itemAt(pos)
        if item is None:
            return
        cid = item.data(Qt.ItemDataRole.UserRole)
        ch = self.store.chapter(cid)
        if ch.get("special"):
            return
        users = [c["id"] for c in self.store.chapters if not c.get("special")]
        i = users.index(cid)
        menu = QMenu(self)
        a_ren = menu.addAction("Rename chapter\tF2")
        menu.addSeparator()
        a_up = menu.addAction("Move up\tAlt+Up")
        a_down = menu.addAction("Move down\tAlt+Down")
        a_up.setEnabled(i > 0)
        a_down.setEnabled(i < len(users) - 1)
        menu.addSeparator()
        a_del = menu.addAction("Delete chapter and its quests")
        chosen = menu.exec(self.chap_list.mapToGlobal(pos))
        if chosen is a_ren:
            self.rename_chapter(cid)
        elif chosen in (a_up, a_down):
            self.move_chapter(cid, i + (-1 if chosen is a_up else 1))
        elif chosen is a_del:
            if QMessageBox.question(self, "Delete chapter", "Delete '%s' and all its quests?" % ch["name"]) \
                    == QMessageBox.StandardButton.Yes:
                self.store.delete_chapter(cid)
                if self.cur == cid:
                    self.cur = INBOX
                    self.selected = None
                self.schedule_refresh()

    def rename_chapter(self, cid):
        ch = self.store.chapter(cid)
        if ch is None or ch.get("special"):
            self.statusBar().showMessage("Inbox and Loose quests can't be renamed.", 3000)
            return
        name, ok = QInputDialog.getText(self, "Rename chapter", "Name:", text=ch["name"])
        if ok and self.store.rename_chapter(cid, name):
            self.schedule_refresh()

    def move_chapter(self, cid, to):
        """to: position among your own chapters (0 = first, under the Inbox). One undo step."""
        self.flush_panel_edits()
        if self.store.move_chapter(cid, to):
            self.schedule_refresh()

    def on_chapter_moved(self, frm, to):
        """Dragged (or Alt+arrow) in the list: rows -> position among the user chapters."""
        cid = self.chap_list.item(frm).data(Qt.ItemDataRole.UserRole)
        target = self.chap_list.item(to).data(Qt.ItemDataRole.UserRole)
        users = [c["id"] for c in self.store.chapters if not c.get("special")]
        if cid in users and target in users:
            self.move_chapter(cid, users.index(target))

    def set_chapters_folded(self, folded, save=True):
        """Fold the CHAPTERS column to a thin strip (the map gets the width), or bring it back."""
        folded = bool(folded)
        self.side.setVisible(not folded)
        self.side_strip.setVisible(folded)
        if save:
            self.settings.set("chapters_folded", folded)
            self.settings.save()

    def add_chapter(self):
        name, ok = QInputDialog.getText(self, "New chapter", "Chapter name:")
        if ok and name.strip():
            self.cur = self.store.add_chapter(name.strip())
            self.selected = None
            self.schedule_refresh()

    def chapter_add_menu(self):
        m = QMenu(self)
        m.setToolTipsVisible(True)
        m.addAction("Empty chapter...", self.add_chapter)
        m.addSeparator()
        head = m.addAction("From a template:")
        head.setEnabled(False)
        for tpl in TEMPLATES:
            a = m.addAction("   " + tpl["name"], lambda tpl=tpl: self.add_from_template(tpl))
            a.setToolTip(tpl["description"])
        m.exec(self.b_chap.mapToGlobal(self.b_chap.rect().topLeft()) - QPoint(0, m.sizeHint().height()))

    def add_from_template(self, tpl):
        name = self.ask("New chapter from template", "Chapter name:", text=tpl["name"])
        if not name:
            return
        self.flush_panel_edits()
        self.cur = self.store.add_template(tpl, name)
        self.selected = None
        self.commit()                       # one undo step removes the whole questline
        self.refresh_all()
        self.zoom_to_fit()
        self.statusBar().showMessage('Added "%s" from a template: %d quests.  Ctrl+Z removes it.'
                                     % (name, len(self.store.chapter_quests(self.cur))), 8000)
