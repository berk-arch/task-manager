"""Constants shared by the data layer and the UI (no Qt imports here)."""

VERSION = "0.23.5.1"
SCHEMA_VERSION = 9          # bump when the layout of quests.json changes (see store.migrate)

# Importance levels (index is what is stored in quests.json)
IMPORTANCE = ["Low", "Normal", "High", "Critical"]
DEFAULT_IMPORTANCE = 1
DUE_SOON_DAYS = 2           # "soon" = due tomorrow or the day after
DUE_WEEK_DAYS = 7           # "Due this week" filter window
JIRA_SUFFIX = "| J"          # shown after the title of a Jira quest (never saved in the title)

# Mini window (always on top)
MINI_ROW_CHOICES = (5, 7, 10, 15)
MINI_OPACITY_CHOICES = (100, 90, 80, 70, 60)
SETTINGS_FILE = "settings.json"     # window positions & options; never quest data
LOG_FILE = "questline_log.txt"      # the day log book (Phase 12); personal, git-ignored

NODE_W, NODE_H = 150, 64
GRID = 10
INBOX, LOOSE = "inbox", "loose"
HOVER_GROW = 4              # px a quest card visually grows on hover (painted; dots stay put)
UNDO_LIMIT = 100
UNDO_MAX_MB = 40            # undo steps are full copies: drop the oldest past this much memory
UNDO_MIN_STEPS = 10         # ... but always keep at least this many

# Connection dots on a quest card. A line dragged from one dot can only be dropped
# on the matching dot of another quest:  right -> left (next quest),
# left -> right (required quest),  bottom -> top (side quest),  top -> bottom (parent).
PORT_MATCH = {"right": "left", "left": "right", "bottom": "top", "top": "bottom"}
MAIN_PORTS = ("left", "right", "top", "bottom")
SIDE_PORTS = ("top", "bottom")      # side quests can't be in the main chain
PORT_HIT = 18                       # grab radius of a dot (card units)
PORT_SNAP = 40                      # how close (scene units) a drop must be to a dot
UNDO_MERGE_SECONDS = 2.0    # same-key edits within this window become one undo step
DESC_SAVE_DELAY_MS = 600    # typing in the notes box is saved after this pause

# Starting categories (name, colour). New ones can be added from the quest panel.
DEFAULT_CATEGORIES = [
    ("Document preparation", "#e0c25a"),
    ("3D design", "#b48cff"),
    ("Analysis", "#ff9f5a"),
    ("GD&T drawing", "#5fd3d0"),
    ("Production design", "#e8838f"),
    ("Management", "#f06fa3"),
    ("Testing / lab", "#8fd16a"),
    ("Research / reading", "#c7a27c"),
    ("Programming / scripting", "#a0a8ff"),
    ("Meeting / communication", "#d68fff"),
    ("Purchasing / supplier", "#9fb4c7"),
    ("Other", "#7f8aa0"),
]
EXTRA_COLORS = ["#ffd27a", "#7fe0a8", "#ff9aa8", "#8ad0ff", "#e0a0ff", "#c0c0c0"]
