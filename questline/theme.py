"""Colours, the Qt stylesheet and small Qt helpers.

v0.26: two colour sets, dark and light. themepick.MODE (read from settings.json before
Questline is imported, see quest_tracker.py) says which one this run uses; every colour
name below comes from it. A new choice shows after a restart."""
from PySide6.QtGui import QColor, QPixmap, QIcon

from . import themepick

DARK = {
    "BG": "#12161c", "PANEL": "#181d25", "CARD": "#1f2630", "BORDER": "#2c3542",
    "TEXT": "#e8ecf1", "MUTED": "#9aa6b5", "TEAL": "#4fc3a1", "AMBER": "#f2b04a",
    "SIDE": "#8b7cf6", "BLUE": "#4aa3ff", "SENT": "#7b8cff", "WAIT_FILL": "#13233a",
    "RED": "#ff6b6b", "ORANGE": "#ff9f5a", "LOW_TITLE": "#aab3bf", "JIRA": "#4c9aff",
    "CANCEL_TITLE": "#6b7380",
    # lines, dim text and small things (v0.26: moved here from the other files)
    "EDGE": "#3a4656",          # button and box outlines
    "DIM": "#5a6676",           # disabled text, other-month days, untouched tick boxes
    "FAINT": "#4a5462",         # faded calendar chips (Highlight)
    "LOCKED_TITLE": "#8d98a6",  # title of a locked quest card
    "ON_AMBER": "#1a1405",      # text on an amber fill
    "AMBER_HOVER": "#f7c06a",
    "DANGER": "#ff8a80",        # error lines and "danger" buttons
    "OK_TEXT": "#7fe0a8",       # a "done / saved" line
    "MENU_OFF": "#6b7685",      # a menu line that can't be picked
    "SELECT": "#24405a", "HOVER": "#263040", "TEAL_HOVER": "#7fe0c4", "TEAM_BOX": "#1d2430",
    "LOW_MARK": "#6f7b8b",      # the "low" importance mark
    "SOON": "#e8c27a", "SOON_EDGE": "#b98a3c",
    "GRID": "#26303c",          # the map's background dots
    "ARROW_OFF": "#3f4752",     # arrow from a cancelled quest
    "ARROW_WAIT": "#5a6676",    # arrow still waiting
    "BADGE_EDGE": "#5b6472", "BADGE_TEXT": "#9aa3af",      # the "Cancelled" badge
    "DONE_FILL": "#17302b",     # a done chip in the calendar
    "SHADE": (255, 255, 255),   # hover glow over a bar or button (with a low alpha)
    # deadline badge (fill, text), card tints, card status fills
    "OVERDUE_FILL": "#3a1518", "OVERDUE_TEXT": "#ffb3ad", "TODAY_FILL": "#3a2a10",
    "TODAY_TEXT": "#ffd27a", "SOON_FILL": "#2a2417",
    "TINT_OVERDUE": "#4a1c22", "TINT_TODAY": "#5a3a0c", "TINT_SOON": "#3c3b1c",
    "ST_DONE": "#17302b", "ST_AVAIL": "#2a2417", "ST_LOCKED": "#171c23", "ST_LOCKED_EDGE": "#5a6676",
    "ST_CANCEL": "#1a1d22", "ST_CANCEL_EDGE": "#3f4752",
    # the task boxes in the quest panel
    "TASK_OPEN_FILL": "#1e2a3d", "TASK_OPEN_EDGE": "#34486a",
    "TASK_DONE_FILL": "#14261d", "TASK_DONE_EDGE": "#24503a", "TASK_DONE_TEXT": "#6fa886",
    "TASK_HOVER": "#5a76a6", "TASK_DONE_HOVER": "#2f6a4b", "TICK_ON": "#2f8a5c",
    "TICK_OFF": "#141a24", "TICK_MARK": "#d8f5e4", "STRIKE": "#9fe0bd", "TASK_EDIT": "#24324a",
    "HELP_BACK": "#0b0e12",     # around the help pictures
}

LIGHT = dict(DARK)
LIGHT.update({
    "BG": "#eef1f5", "PANEL": "#ffffff", "CARD": "#f4f6f9", "BORDER": "#d6dce4",
    "TEXT": "#1c2430", "MUTED": "#5c6878", "TEAL": "#178f6d", "AMBER": "#c27c0e",
    "SIDE": "#6a58d8", "BLUE": "#1d6bd0", "SENT": "#4f5fd6", "WAIT_FILL": "#e2ecfb",
    "RED": "#d23c3c", "ORANGE": "#d0691a", "LOW_TITLE": "#667282", "JIRA": "#1d6bd0",
    "CANCEL_TITLE": "#98a1ad",
    "EDGE": "#c3cbd6", "DIM": "#9ba5b2", "FAINT": "#b8c0ca", "LOCKED_TITLE": "#6d7887",
    "ON_AMBER": "#ffffff", "AMBER_HOVER": "#d68d1c", "DANGER": "#c62828", "OK_TEXT": "#1d8150",
    "MENU_OFF": "#a3acb8", "SELECT": "#d3e4fa", "HOVER": "#e7edf5", "TEAL_HOVER": "#0f7356",
    "TEAM_BOX": "#f7f9fb", "LOW_MARK": "#8a95a3", "SOON": "#835d0c", "SOON_EDGE": "#caa24c",
    "GRID": "#d3d9e1", "ARROW_OFF": "#c8ced6", "ARROW_WAIT": "#97a2b0",
    "BADGE_EDGE": "#b3bbc6", "BADGE_TEXT": "#6d7887", "DONE_FILL": "#dcf2ea",
    "SHADE": (0, 0, 0),
    "OVERDUE_FILL": "#fde3e3", "OVERDUE_TEXT": "#a81f1f", "TODAY_FILL": "#fdf0d6",
    "TODAY_TEXT": "#7d5300", "SOON_FILL": "#fbf4e2",
    "TINT_OVERDUE": "#fbdede", "TINT_TODAY": "#fcebc9", "TINT_SOON": "#f6f1d6",
    "ST_DONE": "#dcf2ea", "ST_AVAIL": "#fdf2dc", "ST_LOCKED": "#f1f3f6", "ST_LOCKED_EDGE": "#a7b0bc",
    "ST_CANCEL": "#f1f2f4", "ST_CANCEL_EDGE": "#c8ced6",
    "TASK_OPEN_FILL": "#e9f0fb", "TASK_OPEN_EDGE": "#b5c8e8",
    "TASK_DONE_FILL": "#e3f3ea", "TASK_DONE_EDGE": "#a8d3ba", "TASK_DONE_TEXT": "#2c7a50",
    "TASK_HOVER": "#6a8fd0", "TASK_DONE_HOVER": "#4a9a6e", "TICK_ON": "#2f8a5c",
    "TICK_OFF": "#ffffff", "TICK_MARK": "#ffffff", "STRIKE": "#2c7a50", "TASK_EDIT": "#ffffff",
    "HELP_BACK": "#dfe4ea",
})

PALETTES = {"dark": DARK, "light": LIGHT}
MODE = themepick.MODE if themepick.MODE in PALETTES else "dark"
_P = PALETTES[MODE]

BG, PANEL, CARD, BORDER = _P["BG"], _P["PANEL"], _P["CARD"], _P["BORDER"]
TEXT, MUTED, TEAL, AMBER = _P["TEXT"], _P["MUTED"], _P["TEAL"], _P["AMBER"]
SIDE = _P["SIDE"]
BLUE = _P["BLUE"]               # "waiting for someone else" colour
SENT = _P["SENT"]               # a quest you sent to a teammate (v0.23.2): thin outline only
WAIT_FILL = _P["WAIT_FILL"]
RED, ORANGE = _P["RED"], _P["ORANGE"]
LOW_TITLE = _P["LOW_TITLE"]     # Low importance: slightly dimmed title
JIRA = _P["JIRA"]               # the "| J" tag
CANCEL_TITLE = _P["CANCEL_TITLE"]   # crossed-out title of a cancelled card
EDGE, DIM, FAINT, LOCKED_TITLE = _P["EDGE"], _P["DIM"], _P["FAINT"], _P["LOCKED_TITLE"]
ON_AMBER, AMBER_HOVER, DANGER, OK_TEXT = _P["ON_AMBER"], _P["AMBER_HOVER"], _P["DANGER"], _P["OK_TEXT"]
MENU_OFF, SELECT, HOVER, TEAL_HOVER = _P["MENU_OFF"], _P["SELECT"], _P["HOVER"], _P["TEAL_HOVER"]
TEAM_BOX, GRID, ARROW_OFF, ARROW_WAIT = _P["TEAM_BOX"], _P["GRID"], _P["ARROW_OFF"], _P["ARROW_WAIT"]
BADGE_EDGE, BADGE_TEXT, DONE_FILL, HELP_BACK = (_P["BADGE_EDGE"], _P["BADGE_TEXT"], _P["DONE_FILL"],
                                                _P["HELP_BACK"])
TASK_OPEN = (_P["TASK_OPEN_FILL"], _P["TASK_OPEN_EDGE"], TEXT)          # fill, border, text
TASK_DONE = (_P["TASK_DONE_FILL"], _P["TASK_DONE_EDGE"], _P["TASK_DONE_TEXT"])
TASK_HOVER, TASK_DONE_HOVER = _P["TASK_HOVER"], _P["TASK_DONE_HOVER"]
LOW_MARK = _P["LOW_MARK"]
TICK_ON, TICK_OFF, TICK_MARK, STRIKE, TASK_EDIT = (_P["TICK_ON"], _P["TICK_OFF"], _P["TICK_MARK"],
                                                   _P["STRIKE"], _P["TASK_EDIT"])


def shade(alpha):
    """A see-through hover glow: white on dark, black on light."""
    return QColor(*_P["SHADE"], alpha)


DUE_STYLE = {               # deadline badge: fill, border, text
    "overdue": (_P["OVERDUE_FILL"], RED, _P["OVERDUE_TEXT"]),
    "today": (_P["TODAY_FILL"], AMBER, _P["TODAY_TEXT"]),
    "soon": (_P["SOON_FILL"], _P["SOON_EDGE"], _P["SOON"]),
    "later": (CARD, EDGE, MUTED),
}
DUE_TEXT_COLOR = {"overdue": RED, "today": AMBER, "soon": _P["SOON"], "later": MUTED, "none": MUTED}
DUE_TINT = {                # whole-card fill by deadline (map cards and mini rows)
    "overdue": _P["TINT_OVERDUE"],
    "today": _P["TINT_TODAY"],
    "soon": _P["TINT_SOON"],
}


def blend(a, b, t):
    """Colour between a (t=0) and b (t=1), as '#rrggbb'."""
    ca, cb = QColor(a), QColor(b)
    return QColor(round(ca.red() + (cb.red() - ca.red()) * t),
                  round(ca.green() + (cb.green() - ca.green()) * t),
                  round(ca.blue() + (cb.blue() - ca.blue()) * t)).name()


IMPORTANCE_STYLE = {        # level: (marker on the card, colour); Normal shows nothing
    0: ("low", _P["LOW_MARK"]),
    1: ("", MUTED),
    2: ("!!", ORANGE),
    3: ("!!!", RED),
}

STATUS_STYLE = {            # fill, border, label
    "done": (_P["ST_DONE"], TEAL, "Done"),
    "available": (_P["ST_AVAIL"], AMBER, "Available"),
    "locked": (_P["ST_LOCKED"], _P["ST_LOCKED_EDGE"], "Locked"),
    "cancelled": (_P["ST_CANCEL"], _P["ST_CANCEL_EDGE"], "Cancelled"),      # Phase 16: grey
}


def swatch(color):
    pm = QPixmap(12, 12)
    pm.fill(QColor(color))
    return QIcon(pm)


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
QPushButton {{ background:transparent; border:1px solid {EDGE}; border-radius:8px; padding:8px 14px; }}
QPushButton:hover {{ background:{CARD}; }}
QPushButton:disabled {{ color:{DIM}; border-color:{BORDER}; }}
QPushButton:checked {{ background:{CARD}; border-color:{BLUE}; color:{BLUE}; }}
QPushButton#primary {{ background:{AMBER}; color:{ON_AMBER}; border:0; font-weight:700; min-height:28px; }}
QPushButton#primary:hover {{ background:{AMBER_HOVER}; }}
QPushButton#primary:disabled {{ background:{EDGE}; color:{LOCKED_TITLE}; }}
QPushButton#danger {{ color:{DANGER}; }}
QPushButton#trash {{ border:1px solid {RED}; padding:7px; min-width:30px; max-width:30px; min-height:28px; }}
QPushButton#trash:hover {{ background:{RED}; }}
QPushButton#bell {{ padding:8px 10px; }}
QPushButton#bell[hot="true"] {{ border-color:{AMBER}; color:{AMBER}; font-weight:700; }}
QPushButton#remindBtn {{ text-align:left; padding:6px 10px; color:{MUTED}; }}
QPushButton#remindBtn[live="true"] {{ color:{AMBER}; }}
QLineEdit, QPlainTextEdit, QComboBox {{ background:{CARD}; border:1px solid {BORDER}; border-radius:6px; padding:6px; }}
QLineEdit:disabled {{ color:{DIM}; }}
QComboBox QAbstractItemView {{ background:{PANEL}; border:1px solid {BORDER}; selection-background-color:{CARD}; }}
QCheckBox {{ background:transparent; spacing:8px; }}
QCheckBox::indicator {{ width:16px; height:16px; border:1.5px solid {DIM}; border-radius:4px; background:{CARD}; }}
QCheckBox::indicator:checked {{ background:{BLUE}; border-color:{BLUE}; }}
QRadioButton {{ background:transparent; spacing:8px; }}
QRadioButton::indicator {{ width:14px; height:14px; border:1.5px solid {DIM}; border-radius:8px; background:{CARD}; }}
QRadioButton::indicator:checked {{ background:{BLUE}; border:4px solid {CARD}; outline:none; }}
QRadioButton:disabled {{ color:{DIM}; }}
QListWidget {{ background:transparent; border:0; outline:0; }}
QListWidget::item {{ border-radius:8px; border:1px solid transparent; }}
QListWidget::item:selected {{ background:{CARD}; border-color:{BORDER}; }}
QProgressBar {{ background:{BORDER}; border:0; border-radius:3px; max-height:6px; min-height:6px; }}
QProgressBar::chunk {{ background:{TEAL}; border-radius:3px; }}
QMenu {{ background:{PANEL}; border:1px solid {BORDER}; padding:4px; }}
QMenu::item {{ padding:6px 22px; border-radius:4px; }}
QMenu::item:selected {{ background:{CARD}; }}
QMenu::item:disabled {{ color:{MENU_OFF}; }}
QMenu::separator {{ height:1px; background:{BORDER}; margin:4px 10px; }}
#linksBox, #linkRow, #jiraBox {{ background:transparent; }}
QTreeWidget {{ background:{CARD}; border:1px solid {BORDER}; border-radius:6px; outline:0; }}
QTreeWidget::item {{ padding:4px 2px; }}
QTreeWidget::item:selected {{ background:{SELECT}; color:{TEXT}; }}
QTreeWidget::item:hover {{ background:{HOVER}; }}
QPushButton#linkJump {{ border:0; background:transparent; text-align:left; padding:3px 4px; color:{TEXT}; }}
QPushButton#linkJump[done="true"] {{ color:{TEAL}; }}
QPushButton#linkJump:hover {{ background:{CARD}; }}
QPushButton#linkX {{ border:0; background:transparent; color:{MUTED}; padding:2px 6px; }}
QPushButton#linkX:hover {{ color:{RED}; background:transparent; }}
#detail QListWidget {{ background:{CARD}; border:1px solid {BORDER}; border-radius:6px; }}
QPushButton#dueBtn {{ text-align:left; padding:6px 10px; }}
QCalendarWidget QWidget {{ alternate-background-color:{CARD}; }}
QCalendarWidget QAbstractItemView {{ background:{CARD}; selection-background-color:{AMBER};
    selection-color:{ON_AMBER}; outline:0; }}
QCalendarWidget QToolButton {{ background:transparent; color:{TEXT}; border:0; padding:4px 8px; }}
QCalendarWidget QToolButton:hover {{ background:{BORDER}; border-radius:4px; }}
QCalendarWidget #qt_calendar_navigationbar {{ background:{PANEL}; }}
QTimeEdit {{ background:{CARD}; border:1px solid {BORDER}; border-radius:6px; padding:5px; }}
QTimeEdit:disabled {{ color:{DIM}; }}
QStatusBar {{ background:{PANEL}; color:{MUTED}; border-top:1px solid {BORDER}; }}
#mini {{ background:{PANEL}; border:1px solid {EDGE}; }}
#miniHead {{ background:{CARD}; border-bottom:1px solid {BORDER}; }}
#miniHead QLabel {{ background:transparent; }}
QPushButton#miniBtn {{ padding:2px 8px; border-radius:6px; }}
#miniRow {{ background:{CARD}; border:1px solid transparent; border-radius:8px; }}
#miniRow:hover {{ border-color:{EDGE}; }}
#miniRow QLabel, #miniRow QCheckBox {{ background:transparent; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background:transparent; }}
QPushButton#pageBtn {{ padding:0px 4px; font-size:16px; border-radius:6px; }}
QPushButton#doneHead {{ text-align:left; border:0; border-top:1px solid {BORDER}; border-radius:0;
    padding:8px 2px 4px 2px; color:{TEAL}; font-weight:700; font-size:12px; }}
QPushButton#doneHead:hover {{ background:transparent; color:{TEAL_HOVER}; }}
#doneRow {{ background:transparent; border-radius:6px; }}
#doneRow:hover {{ background:{CARD}; }}
#doneRow QLabel, #doneRow QCheckBox {{ background:transparent; }}
#doneRow QCheckBox::indicator:checked {{ background:{TEAL}; border-color:{TEAL}; }}
QPushButton#linkBtn {{ border:0; color:{MUTED}; text-align:left; padding:2px 8px; font-size:11px; }}
QPushButton#linkBtn:hover {{ color:{TEXT}; background:transparent; }}
QCheckBox::indicator:hover {{ border-color:{TEAL}; }}
QPushButton#foldBtn {{ border:0; padding:0px 6px; color:{MUTED}; font-size:15px; border-radius:6px; }}
QPushButton#foldBtn:hover {{ color:{TEXT}; background:{CARD}; }}
#detail QListWidget#taskList {{ background:transparent; border:0; }}
QCheckBox#miniTick {{ font-size:11px; color:{MUTED}; spacing:5px; }}
QCheckBox#miniTick::indicator {{ width:13px; height:13px; }}
QPushButton#miniTab {{ padding:3px 12px; border-radius:6px; font-size:12px; color:{MUTED}; }}
QPushButton#miniTab:checked {{ color:{BLUE}; border-color:{BLUE}; background:{CARD}; font-weight:700; }}
#focusDlg QTreeWidget::indicator {{ width:15px; height:15px; border:1.5px solid {DIM};
    border-radius:4px; background:{BG}; }}
#focusDlg QTreeWidget::indicator:checked {{ background:{BLUE}; border-color:{BLUE}; }}
#focusDlg QTreeWidget::indicator:hover {{ border-color:{TEAL}; }}
QLabel#focusHello {{ font-size:18px; font-weight:700; color:{AMBER}; }}
QPushButton#focusBtn {{ padding:8px 12px; }}
QLabel#byeLine {{ font-size:15px; color:{TEXT}; }}
QLabel#eggLine {{ font-size:18px; color:{TEXT}; }}
QFrame#teamBox {{ background:{TEAM_BOX}; border:1px solid {EDGE}; border-radius:8px; }}
QFrame#teamBox QLabel {{ border:0; background:transparent; }}
"""
