"""Tall layout for a vertical monitor (Phase 17).

Side by side (the usual layout): chapter list on the left, map in the middle, quest panel on
the right. Top and bottom ("tall"): the top bar on two rows, the chapters as one row of
buttons, the map across the full width, and the quest panel at the bottom in three columns.
The same widgets are used in both; only their arrangement changes.

"auto" (the default) picks by the window's shape, so dragging the window to a monitor turned
on its side switches it. Part of MainWindow (see window.py)."""

from PySide6.QtWidgets import QBoxLayout
from PySide6.QtCore import QEvent, Qt, QTimer

from . import theme

PANEL_W = 290           # quest panel width, side by side
SIDE_W = 230            # chapter list width, side by side
STRIP_W = 34            # what is left of the chapter list when folded, side by side
CHAP_ROW_H = 92         # height of the chapter row, tall layout
STRIP_H = 30            # folded chapter row, tall layout
TOP_H = (56, 100)       # top bar height: side by side, tall
SWITCH = 1.05           # auto: switch only once clearly taller / wider (no flicker near square)
MAX = 16777215          # Qt's "no limit" for sizes

THEME_NAMES = [("dark", "Dark"), ("light", "Light")]
LAYOUT_NAMES = [("auto", "Automatic (by the window's shape)"),
                ("side", "Side by side"),
                ("tall", "Top and bottom (vertical monitor)")]


class LayoutMixin:
    layout_kind = None          # "side" or "tall": what is shown now

    def wanted_layout(self, w=None, h=None):
        mode = self.settings.get("layout")
        if mode in ("side", "tall"):
            return mode
        w = self.width() if w is None else w
        h = self.height() if h is None else h
        scr = self.screen()
        if scr is not None:                 # a monitor turned on its side: always tall
            g = scr.availableGeometry()
            if g.height() > g.width() * SWITCH:
                return "tall"
        if h > w * SWITCH:
            return "tall"
        if w > h * SWITCH:
            return "side"
        return self.layout_kind or "side"

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.layout_kind is not None:
            want = self.wanted_layout(ev.size().width(), ev.size().height())
            if want != self.layout_kind:
                self.apply_layout(want)
                if want == "tall":
                    QTimer.singleShot(0, self.fit_screen)   # once the new minimum size counts
            elif want == "tall":
                QTimer.singleShot(0, self.fit_panel)        # the map takes the new height

    def fit_screen(self):
        """After switching to the tall layout the window may be wider than the screen (the
        side by side layout needs more width): bring it back inside the screen."""
        scr = self.screen()
        if scr is None or self.isFullScreen():
            return
        avail = scr.availableGeometry()
        if self.isMaximized():
            QTimer.singleShot(0, lambda: (self.showNormal(), self.showMaximized()))
        elif self.frameGeometry().width() > avail.width():
            self.resize(avail.width() - (self.frameGeometry().width() - self.width()), self.height())

    def theme_menu(self, menu, add):
        """'Theme' submenu (v0.26): the tick shows the saved choice."""
        sub = menu.addMenu("Theme")
        acts = []
        for mode, text in THEME_NAMES:
            a = add(text, lambda m=mode: self.set_theme(m), sub)
            a.setCheckable(True)
            acts.append((mode, a))

        def tick():                     # the tray menu lives on: tick again each time it opens
            cur = self.settings.get("theme")
            for mode, a in acts:
                a.setChecked(mode == cur)
        tick()
        sub.aboutToShow.connect(tick)
        return sub

    def set_theme(self, mode):
        """Saved now; the colours change the next time Questline starts (themepick.py)."""
        self.settings.set("theme", mode)
        self.settings.save()
        name = dict(THEME_NAMES)[mode].lower()
        if mode == theme.MODE:
            msg = "The %s theme is the one in use: nothing changes." % name
        else:
            msg = "The %s theme is saved: it shows the next time you start Questline." % name
        self.statusBar().showMessage(msg, 10000)
        return msg

    def set_layout_mode(self, mode):
        """From the empty-map right-click menu: "auto", "side" or "tall" (saved)."""
        self.settings.set("layout", mode)
        self.settings.save()
        self.check_layout()

    def on_split_moved(self, _pos, _index):
        if self.layout_kind == "tall":
            h = self.split.sizes()[1]
            if h >= 200:
                self.settings.set("panel_height", int(h))
                self.settings.save()

    def apply_layout(self, kind, force=False):
        if kind == self.layout_kind and not force:
            return
        tall = kind == "tall"
        self.layout_kind = kind
        self.setUpdatesEnabled(False)
        try:
            self._arrange_top(tall)
            self._arrange_chapters(tall)
            self._arrange_panel(tall)
            if not force:
                self.refresh_sidebar()          # chapter buttons are narrower in a row
        finally:
            self.setUpdatesEnabled(True)

    def showEvent(self, ev):
        super().showEvent(ev)
        self.wake_anim()                        # the map's animation stops while hidden
        win = self.windowHandle()
        if win is not None and not getattr(self, "_screen_hooked", False):
            self._screen_hooked = True          # moved to another monitor: check the shape
            win.screenChanged.connect(lambda _s: self.check_layout())

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == QEvent.Type.WindowStateChange and not self.isMinimized():
            self.wake_anim()                    # back from the taskbar (v0.23.9)

    def check_layout(self):
        want = self.wanted_layout()
        if want != self.layout_kind:
            self.apply_layout(want)
            if want == "tall":
                QTimer.singleShot(0, self.fit_screen)

    # ---- the parts
    def _arrange_top(self, tall):
        row1, row2 = self.top_row1, self.top_row2
        for w in self.top_buttons:
            row1.removeWidget(w)
            row2.removeWidget(w)
        while row2.count():                     # the stretch from last time
            row2.takeAt(0)
        target = row2 if tall else row1
        if tall:
            row2.addStretch(1)
        for w in self.top_buttons:
            target.addWidget(w)
        self.top.setFixedHeight(TOP_H[1] if tall else TOP_H[0])
        m = (20, 8, 20, 8) if tall else (20, 0, 20, 0)
        self.top.layout().setContentsMargins(*m)

    def _arrange_chapters(self, tall):
        d = QBoxLayout.Direction
        self.body.setDirection(d.TopToBottom if tall else d.LeftToRight)
        side, strip, lst = self.side, self.side_strip, self.chap_list
        self.side_layout.setDirection(d.LeftToRight if tall else d.TopToBottom)
        self.side_layout.setContentsMargins(*((10, 6, 10, 6) if tall else (12, 10, 12, 12)))
        self.side_layout.setSpacing(8 if tall else 6)
        self.chapters_head.setVisible(not tall)
        self.btn_fold.setText("▴" if tall else "«")
        self.btn_unfold.setText("▾  Chapters" if tall else "»")
        self.btn_fold.setToolTip(self.btn_fold.toolTip().split("\n")[0] + "\n"
                                 + ("Fold the chapter row away  (Ctrl+B)" if tall
                                    else "Fold the chapter list away  (Ctrl+B)"))
        if tall:
            side.setMinimumWidth(0)
            side.setMaximumWidth(MAX)
            side.setFixedHeight(CHAP_ROW_H)
            strip.setMinimumWidth(0)
            strip.setMaximumWidth(MAX)
            strip.setFixedHeight(STRIP_H)
            self.strip_layout.setDirection(d.LeftToRight)
            self.strip_layout.setContentsMargins(10, 2, 10, 2)
        else:
            side.setMinimumHeight(0)
            side.setMaximumHeight(MAX)
            side.setFixedWidth(SIDE_W)
            strip.setMinimumHeight(0)
            strip.setMaximumHeight(MAX)
            strip.setFixedWidth(STRIP_W)
            self.strip_layout.setDirection(d.TopToBottom)
            self.strip_layout.setContentsMargins(3, 10, 3, 10)
        lst.set_horizontal(tall)

    def _arrange_panel(self, tall):
        d = QBoxLayout.Direction
        panel, split = self.panel, self.split
        split.setOrientation(Qt.Orientation.Vertical if tall else Qt.Orientation.Horizontal)
        split.setHandleWidth(6 if tall else 0)
        if tall:
            panel.setMinimumWidth(0)
            panel.setMaximumWidth(MAX)
        else:
            panel.setFixedWidth(PANEL_W)
        for box, stretches in ((self.detail_box, (4, 4, 5)), (self.multi_box, (3, 4, 3))):
            box.setDirection(d.LeftToRight if tall else d.TopToBottom)
            box.setSpacing(22 if tall else 10)
            for i, n in enumerate(stretches):
                box.setStretch(i, n if tall else (1 if i == 2 else 0))
        notes = self.desc_edit
        if tall:                                # the notes box fills its column
            notes.setMinimumHeight(72)
            notes.setMaximumHeight(MAX)
            self.detail_cols[1].setStretchFactor(notes, 1)
        else:
            notes.setFixedHeight(72)
            self.detail_cols[1].setStretchFactor(notes, 0)
        for page in (self.stack.widget(1), self.stack.widget(2), self.stack, panel):
            page.updateGeometry()               # forget the old arrangement's sizes
            if page.layout() is not None:
                page.layout().invalidate()
        self.fit_panel()
        QTimer.singleShot(0, self.fit_panel)    # again once the window has its final size

    def fit_panel(self):
        """Give the quest panel its size: the saved height at the bottom, or PANEL_W wide."""
        split = self.split
        if self.layout_kind == "tall":
            h = max(self.settings.get("panel_height"), self.panel.minimumSizeHint().height())
            total = sum(split.sizes()) or split.height()
            split.setSizes([max(100, total - h), h])
        else:
            total = sum(split.sizes()) or split.width()
            split.setSizes([max(100, total - PANEL_W), PANEL_W])

    def layout_menu(self, menu, add):
        """'Layout' submenu for the empty-map right-click menu."""
        sub = menu.addMenu("Layout")
        cur = self.settings.get("layout")
        for mode, text in LAYOUT_NAMES:
            a = add(text, lambda m=mode: self.set_layout_mode(m), sub)
            a.setCheckable(True)
            a.setChecked(mode == cur)

