"""Colours, the Qt stylesheet and small Qt helpers."""
from PySide6.QtGui import QColor, QPixmap, QIcon

BG = "#12161c"
PANEL = "#181d25"
CARD = "#1f2630"
BORDER = "#2c3542"
TEXT = "#e8ecf1"
MUTED = "#9aa6b5"
TEAL = "#4fc3a1"
AMBER = "#f2b04a"
SIDE = "#8b7cf6"
BLUE = "#4aa3ff"            # "waiting for someone else" colour
SENT = "#7b8cff"            # a quest you sent to a teammate (v0.23.2): thin outline only
WAIT_FILL = "#13233a"

RED = "#ff6b6b"
ORANGE = "#ff9f5a"

DUE_STYLE = {               # deadline badge: fill, border, text
    "overdue": ("#3a1518", RED, "#ffb3ad"),
    "today": ("#3a2a10", AMBER, "#ffd27a"),
    "soon": ("#2a2417", "#b98a3c", "#e8c27a"),
    "later": (CARD, "#3a4656", MUTED),
}
DUE_TEXT_COLOR = {"overdue": RED, "today": AMBER, "soon": "#e8c27a", "later": MUTED, "none": MUTED}
DUE_TINT = {                # whole-card fill by deadline (map cards and mini rows)
    "overdue": "#4a1c22",
    "today": "#5a3a0c",
    "soon": "#3c3b1c",
}
LOW_TITLE = "#aab3bf"       # Low importance: slightly dimmed title
JIRA = "#4c9aff"            # the "| J" tag


def blend(a, b, t):
    """Colour between a (t=0) and b (t=1), as '#rrggbb'."""
    ca, cb = QColor(a), QColor(b)
    return QColor(round(ca.red() + (cb.red() - ca.red()) * t),
                  round(ca.green() + (cb.green() - ca.green()) * t),
                  round(ca.blue() + (cb.blue() - ca.blue()) * t)).name()


IMPORTANCE_STYLE = {        # level: (marker on the card, colour); Normal shows nothing
    0: ("low", "#6f7b8b"),
    1: ("", MUTED),
    2: ("!!", ORANGE),
    3: ("!!!", RED),
}

STATUS_STYLE = {            # fill, border, label
    "done": ("#17302b", TEAL, "Done"),
    "available": ("#2a2417", AMBER, "Available"),
    "locked": ("#171c23", "#5a6676", "Locked"),
    "cancelled": ("#1a1d22", "#3f4752", "Cancelled"),      # Phase 16: grey, out of the way
}
CANCEL_TITLE = "#6b7380"        # crossed-out title of a cancelled card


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
QPushButton {{ background:transparent; border:1px solid #3a4656; border-radius:8px; padding:8px 14px; }}
QPushButton:hover {{ background:{CARD}; }}
QPushButton:disabled {{ color:#5a6676; border-color:{BORDER}; }}
QPushButton:checked {{ background:{CARD}; border-color:{BLUE}; color:{BLUE}; }}
QPushButton#primary {{ background:{AMBER}; color:#1a1405; border:0; font-weight:700; min-height:28px; }}
QPushButton#primary:hover {{ background:#f7c06a; }}
QPushButton#primary:disabled {{ background:#3a4656; color:#8d98a6; }}
QPushButton#danger {{ color:#ff8a80; }}
QPushButton#trash {{ border:1px solid {RED}; padding:7px; min-width:30px; max-width:30px; min-height:28px; }}
QPushButton#trash:hover {{ background:{RED}; }}
QPushButton#bell {{ padding:8px 10px; }}
QPushButton#bell[hot="true"] {{ border-color:{AMBER}; color:{AMBER}; font-weight:700; }}
QPushButton#remindBtn {{ text-align:left; padding:6px 10px; color:{MUTED}; }}
QPushButton#remindBtn[live="true"] {{ color:{AMBER}; }}
QLineEdit, QPlainTextEdit, QComboBox {{ background:{CARD}; border:1px solid {BORDER}; border-radius:6px; padding:6px; }}
QLineEdit:disabled {{ color:#5a6676; }}
QComboBox QAbstractItemView {{ background:{PANEL}; border:1px solid {BORDER}; selection-background-color:{CARD}; }}
QCheckBox {{ background:transparent; spacing:8px; }}
QCheckBox::indicator {{ width:16px; height:16px; border:1.5px solid #5a6676; border-radius:4px; background:{CARD}; }}
QCheckBox::indicator:checked {{ background:{BLUE}; border-color:{BLUE}; }}
QRadioButton {{ background:transparent; spacing:8px; }}
QRadioButton::indicator {{ width:14px; height:14px; border:1.5px solid #5a6676; border-radius:8px; background:{CARD}; }}
QRadioButton::indicator:checked {{ background:{BLUE}; border:4px solid {CARD}; outline:none; }}
QRadioButton:disabled {{ color:#5a6676; }}
QListWidget {{ background:transparent; border:0; outline:0; }}
QListWidget::item {{ border-radius:8px; border:1px solid transparent; }}
QListWidget::item:selected {{ background:{CARD}; border-color:{BORDER}; }}
QProgressBar {{ background:{BORDER}; border:0; border-radius:3px; max-height:6px; min-height:6px; }}
QProgressBar::chunk {{ background:{TEAL}; border-radius:3px; }}
QMenu {{ background:{PANEL}; border:1px solid {BORDER}; padding:4px; }}
QMenu::item {{ padding:6px 22px; border-radius:4px; }}
QMenu::item:selected {{ background:{CARD}; }}
QMenu::item:disabled {{ color:#6b7685; }}
QMenu::separator {{ height:1px; background:{BORDER}; margin:4px 10px; }}
#linksBox, #linkRow, #jiraBox {{ background:transparent; }}
QTreeWidget {{ background:{CARD}; border:1px solid {BORDER}; border-radius:6px; outline:0; }}
QTreeWidget::item {{ padding:4px 2px; }}
QTreeWidget::item:selected {{ background:#24405a; color:{TEXT}; }}
QTreeWidget::item:hover {{ background:#263040; }}
QPushButton#linkJump {{ border:0; background:transparent; text-align:left; padding:3px 4px; color:{TEXT}; }}
QPushButton#linkJump[done="true"] {{ color:{TEAL}; }}
QPushButton#linkJump:hover {{ background:{CARD}; }}
QPushButton#linkX {{ border:0; background:transparent; color:{MUTED}; padding:2px 6px; }}
QPushButton#linkX:hover {{ color:{RED}; background:transparent; }}
#detail QListWidget {{ background:{CARD}; border:1px solid {BORDER}; border-radius:6px; }}
QPushButton#dueBtn {{ text-align:left; padding:6px 10px; }}
QCalendarWidget QWidget {{ alternate-background-color:{CARD}; }}
QCalendarWidget QAbstractItemView {{ background:{CARD}; selection-background-color:{AMBER};
    selection-color:#1a1405; outline:0; }}
QCalendarWidget QToolButton {{ background:transparent; color:{TEXT}; border:0; padding:4px 8px; }}
QCalendarWidget QToolButton:hover {{ background:{BORDER}; border-radius:4px; }}
QCalendarWidget #qt_calendar_navigationbar {{ background:{PANEL}; }}
QTimeEdit {{ background:{CARD}; border:1px solid {BORDER}; border-radius:6px; padding:5px; }}
QTimeEdit:disabled {{ color:#5a6676; }}
QStatusBar {{ background:{PANEL}; color:{MUTED}; border-top:1px solid {BORDER}; }}
#mini {{ background:{PANEL}; border:1px solid #3a4656; }}
#miniHead {{ background:{CARD}; border-bottom:1px solid {BORDER}; }}
#miniHead QLabel {{ background:transparent; }}
QPushButton#miniBtn {{ padding:2px 8px; border-radius:6px; }}
#miniRow {{ background:{CARD}; border:1px solid transparent; border-radius:8px; }}
#miniRow:hover {{ border-color:#3a4656; }}
#miniRow QLabel, #miniRow QCheckBox {{ background:transparent; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background:transparent; }}
QPushButton#pageBtn {{ padding:0px 4px; font-size:16px; border-radius:6px; }}
QPushButton#doneHead {{ text-align:left; border:0; border-top:1px solid {BORDER}; border-radius:0;
    padding:8px 2px 4px 2px; color:{TEAL}; font-weight:700; font-size:12px; }}
QPushButton#doneHead:hover {{ background:transparent; color:#7fe0c4; }}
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
#focusDlg QTreeWidget::indicator {{ width:15px; height:15px; border:1.5px solid #5a6676;
    border-radius:4px; background:{BG}; }}
#focusDlg QTreeWidget::indicator:checked {{ background:{BLUE}; border-color:{BLUE}; }}
#focusDlg QTreeWidget::indicator:hover {{ border-color:{TEAL}; }}
QLabel#focusHello {{ font-size:18px; font-weight:700; color:{AMBER}; }}
QPushButton#focusBtn {{ padding:8px 12px; }}
QLabel#byeLine {{ font-size:15px; color:{TEXT}; }}
QLabel#eggLine {{ font-size:18px; color:{TEXT}; }}
QFrame#teamBox {{ background:#1d2430; border:1px solid #3a4656; border-radius:8px; }}
QFrame#teamBox QLabel {{ border:0; background:transparent; }}
"""
