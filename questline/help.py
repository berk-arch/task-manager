"""The "Shortcuts & controls" window (F1). Add new shortcuts to SHORTCUTS when you add them."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QLabel, QPushButton, QScrollArea, QWidget,
                               QTabWidget)

from .config import VERSION
from .theme import PANEL, MUTED, AMBER, TEAL, SIDE, BORDER

SHORTCUTS = [
    ("Keyboard", [
        ("Space", "Complete / reopen the selected quest(s) (click the map first)"),
        ("Delete", "Delete the selected quest(s)"),
        ("D", "Set / change the deadline of the selected quest(s)"),
        ("1  2  3  4", "Importance of the selected quest(s): Low / Normal / High / Critical"),
        ("J", "Mark / unmark the selected quest(s) as Jira tasks"),
        ("R", "Remind me about the selected quest(s) at a date and time"),
        ("L", "Links: pick quests (any chapter) the selected quest(s) must wait for"),
        ("Ctrl+C  /  Ctrl+X", "Copy / cut the selected quests (their side quests come along). "
                              "The titles also go on the normal clipboard, for an email or Jira"),
        ("Ctrl+V", "Paste at the mouse, in any chapter. Links between the copied quests are kept; "
                   "copies start not done. Text copied elsewhere becomes one quest per line"),
        ("Ctrl+D", "Duplicate the selected quests, right below them"),
        ("Ctrl+A", "Select every quest in this chapter"),
        ("Enter", "Add the next quest to the right of the selected one (it waits for it); type "
                  "its name, Enter again adds the one after. Nothing selected: a new quest"),
        ("F2", "Rename the selected quest (Enter saves and goes back to the map, Esc cancels)"),
        ("Ctrl+F", "Search every chapter (title, notes, tasks); Enter or click jumps to the quest"),
        ("Ctrl+0", "Zoom to fit: show the whole chapter"),
        ("Ctrl+Shift+S", "Export backup: a dated copy of all your quests, in a folder you choose "
                         "the first time (right-click the empty map to change it)"),
        ("Ctrl+N", "Quick add an idea to Loose quests (the Inbox is for quests from your team)"),
        ("Ctrl+M", "Show / hide the always-on-top mini window"),
        ("Ctrl+E", "Export your open quests to an Excel file for your supervisor"),
        ("Ctrl+B", "Fold the chapter list away (the map gets the width) / bring it back"),
        ("Ctrl+K", "Calendar: the quests by date instead of the map / back to the map"),
        ("Ctrl+L", "Milestone timeline instead of the map / back to the map"),
        ("Ctrl+P", "Progress page: quests closed, productivity and feeling over time"),
        ("Ctrl+T", "Team: who in your team uses Questline (the shared team folder)"),
        ("Ctrl+Z", "Undo"),
        ("Ctrl+Y  or  Ctrl+Shift+Z", "Redo"),
        ("Esc", "Cancel a link you are dragging"),
        ("F1", "Show this window. The Parts tab names every part of Questline, with labelled pictures"),
    ]),
    ("Templates", [
        ("+ Chapter → From a template",
         "Insert a ready-made questline: “Engineering design project” (worked example) or "
         "“Project skeleton” (blank 5 steps). Rename and adapt; Ctrl+Z removes it"),
        ("Writing good quests", "Title = verb + object.  Notes = Goal / Done when.  "
                                "Tasks = concrete steps.  Optional extras = side quests below"),
    ]),
    ("Map", [
        ("Drag empty space", "Pan the map"),
        ("Mouse wheel", "Zoom in / out"),
        ("“Calm” button (top bar)", "Turns off every animation: the cards (breathing outline, "
                                    "hover, flash when done), buttons, ticks, windows fading in, "
                                    "bars filling and the Zoom to fit glide. Use it if Questline "
                                    "feels slow on this PC"),
        ("Drag a quest", "Move it (snaps to the grid). Several selected: they all move together"),
        ("Alt + drag", "Line the quest up with the nearest card's column or row (guide lines show "
                       "which card)"),
        ("Click a quest", "Select it and show its details on the right"),
        ("Ctrl+click", "Add a quest to the selection, or remove it"),
        ("Ctrl + drag empty space", "Draw a box to select every quest inside it"),
        ("Several selected", "The right panel and the right-click menu change all of them: "
                             "category, deadline, importance, Jira, waiting, complete, move, "
                             "align in a row / column, space evenly, delete"),
        ("Right-click", "Actions for a quest, a line, or empty space. The quest menu is grouped: "
                        "complete, then the settings (deadline, reminder, importance, category, "
                        "Mark as), then Add quest / Links / Move to chapter, then copy and delete"),
        ("Right-click → Cancel quest...", "The quest is no longer needed: it stays on the map, "
                                          "grey and crossed out, with its side quests. Quests "
                                          "waiting for it unlock; it leaves progress, the mini "
                                          "window and focus. Right-click → Restore quest brings "
                                          "it back. Highlight box → Cancelled finds them"),
        ("Right-click empty map → Layout", "Automatic: a window taller than wide (a monitor "
                                           "turned on its side) puts the chapters in a row at "
                                           "the top and the quest panel at the bottom, in three "
                                           "columns; drag its top edge to resize it. Or fix it "
                                           "to Side by side / Top and bottom"),
        ("Right-click empty map → Theme", "Dark or Light (also in the tray menu). Saved at once; "
                                          "the colours change the next time you start Questline"),
    ]),
    ("Team  (Ctrl+T)", [
        ("Joining", "On the first start Questline asks for your name and the shared team folder "
                    "(your team lead sends it, e.g. \\\\server\\team\\Questline). "
                    "“Not now” is fine: join later with Ctrl+T > Join..."),
        ("Team window", "Everyone who joined: how many open and overdue sent quests they have, and "
                        "when they were last seen (“active now” = Questline is running on their "
                        "PC). Point at a name to see when they joined"),
        ("Share...", "Team window or Ctrl+E > Share...: tick the chapters for your Excel report "
                     "and the team report. Nothing is shared until you do. They are locked so "
                     "that only the admin's password opens them (open quests: title, locked / "
                     "waiting, deadline, importance), never notes or tasks"),
        ("Their quests", "Double-click a person in the Team window: the open quests sent to or "
                         "from them, read-only (sent quests are never locked). Updated about "
                         "every 10 minutes"),
        ("Team report...", "Only the admin: the first one to press it sets the admin password; "
                           "on everyone else's PC it is greyed out. Then, with the password "
                           "every time, it saves one Excel file for the supervisor: "
                           "“Team report YYYY-MM-DD.xlsx” in the Ctrl+E folder, with everyone's "
                           "shared open quests and the quests sent between colleagues (each "
                           "once).  Change password... (admin only) needs the old one"),
        ("Team: offline", "Shown at the bottom right when the folder can't be reached. "
                          "Questline keeps working as before and tries again by itself"),
        ("Send to...", "Right-click a quest (or several) > Send to > a name. A copy goes to "
                       "them; your quest shows “Sent to Ahmet · waiting” in the quest panel"),
        ("A quest from a teammate", "Arrives in your Inbox within about 30 seconds (“New from "
                                    "Berk”, a notification and the bell). Accept makes it yours; "
                                    "Decline... removes it, with an optional note"),
        ("Answers", "Accepted, declined, finished and cancelled go back to the sender by "
                    "themselves. When they finish it, your copy is ticked too"),
        ("Message everyone", "Team window (Ctrl+T) > Message everyone...: one line for the whole "
                             "team. They get a notification within about 30 seconds; the Team "
                             "window keeps the last 10"),
        ("Send back / ask for help", "On a quest from a teammate: right-click (or the quest "
                                     "panel) > Ask Berk for help... sends a note, the quest "
                                     "stays yours; Send back to Berk... returns it with a note. "
                                     "The sender can Reply... Every note is added to the "
                                     "quest's notes on both sides"),
        ("Take back", "A quest you sent: right-click > Take back from Ahmet... (or Take back... "
                      "in the quest panel; several selected: all at once). Asks first. Not "
                      "answered yet: it leaves their Inbox. Already accepted: their copy is "
                      "cancelled with “Taken back by ...”. Either way it is your quest again"),
        ("Sent quests on the map", "A thin violet-blue edge and “→ Ahmet · waiting” (accepted, "
                                   "declined...) on the card's bottom line"),
        ("Ask a teammate first", "Right-click a quest > Ask a teammate first > a name: type what "
                                 "they should do. It becomes a required quest in front of yours "
                                 "and is sent to them; yours unlocks when they finish it"),
        ("Hide sent", "Mini window: leave out quests a teammate has. The Morning window leaves "
                      "them out unless “Show sent” is ticked"),
        ("No answer yet", "In the morning, after the Morning window: quests nobody accepted or "
                          "declined by midnight. Send again replaces the old copy in their Inbox; "
                          "Cancel sending takes it back. Closing keeps them for tomorrow"),
        ("Ctrl+Z", "Never takes back what your team was already told: a quest that arrived "
                   "stays, and sending / accepting can't be undone"),
        ("Your quests", "Stay on your PC. The team folder only holds names, the join log and "
                        "the messages on their way"),
    ]),
    ("Milestones  (📅 or Ctrl+L)", [
        ("Make a milestone", "Tick “Milestone” in the quest panel, or right-click → Mark as → "
                             "Milestone (also for several quests at once). The card gets a "
                             "diamond on its corner"),
        ("The timeline", "One date line with today marked; each milestone is a diamond on its "
                         "deadline. Teal = done, red = overdue, amber = due soon, grey = later; "
                         "dashed and hollow = still locked by unfinished quests"),
        ("Mouse wheel / drag", "Zoom in and out / move along the dates (Page Up, Page Down). "
                               "“Show all” (Home) fits everything again"),
        ("Point at / click / double-click", "What it still waits for / its details in the panel / "
                                            "show it on the map"),
        ("Chapter box", "One chapter's milestones, or all of them"),
        ("No deadline", "Milestones without a deadline wait in the list on the right"),
        ("Save picture...", "Saves what you see as a PNG, for a report or an email"),
    ]),
    ("Calendar  (📅 or Ctrl+K)", [
        ("What it shows", "The same quests as the map, by date: each quest sits on its deadline "
                          "day as a chip, coloured like its card (red late, amber today, gold "
                          "soon). Done quests sit ticked on the day they were finished. Today "
                          "has an amber edge"),
        ("Month / Week", "Six weeks at a glance, or one week with more room. "
                         "“+3 more” on a busy day opens its week"),
        ("◀  Today  ▶", "Earlier / back to today / later  (Page Up, Home, Page Down)"),
        ("All chapters", "Tick it to see every chapter at once (the chapter name shows on the "
                         "chip in Week view and in its tooltip). The Highlight box fades the rest, "
                         "as on the map"),
        ("Drag a chip to another day", "Moves its deadline (the time stays). Ctrl+Z undoes it"),
        ("No-deadline list", "Drag a quest from it onto a day to give it a deadline; drag a chip "
                             "onto the list to remove its deadline"),
        ("Click / double-click a chip", "Click selects it (details in the panel; Space, D and "
                                        "Delete work as on the map). Double-click shows it on "
                                        "the map"),
        ("Right-click a chip", "The same menu as a card on the map"),
        ("Esc", "Back to the map"),
    ]),
    ("Progress page  (Ctrl+P)", [
        ("What it shows", "Quests closed as bars (today's in amber), and your end-of-day "
                          "answers: productivity (1-5) and feeling (1-4) as lines. A day with "
                          "no answer is a gap, not a zero"),
        ("Daily / Weekly / Monthly / Yearly", "One bar per day (14 days), week (12), month (12) "
                                              "or year (5). Weeks, months and years show the "
                                              "average of their answers"),
        ("‹  Today  ›", "Earlier / back to today / later  (Left, Home, Right)"),
        ("Cards at the top", "For the dates shown: quests closed (and the difference with the "
                             "same stretch just before), average productivity, the feeling "
                             "picked most often, days answered"),
        ("Hover a bar or a dot", "The date and the number"),
        ("Show: (the 4th chart)", "Pick one more track; the tabs and arrows move it too. Focus "
                                  "hits (how much of the morning list got done), Opened vs "
                                  "closed, On time vs late, By chapter, By category, Streak "
                                  "(weekends don't break it), Busiest weekday, Working hours "
                                  "(arrival time; amber mark = overtime), Cancelled"),
        ("Where it comes from", "The finish time of each quest and the day log. A deleted quest "
                                "drops out of the count. Nothing new to type in"),
    ]),
    ("Quest panel (right side)", [
        ("Quest name", "Wraps onto up to 3 lines.  Enter or clicking elsewhere saves; Esc undoes "
                       "the typing"),
        ("Tasks", "Each task is a box: blue = open, dim green = done.  Click the small box to tick"),
        ("Rename a task", "Double-click it, or select it and press F2.  Enter saves, Esc cancels"),
        ("Move a task", "Press, hold and drag it up or down (a blue line shows where it lands).  "
                        "Or Alt+Up / Alt+Down"),
        ("Task keys", "Space = tick / untick, Del = delete.  Right-click a task for the same actions"),
    ]),
    ("Chapters (left column)", [
        ("Rename", "Double-click a chapter, F2, or right-click → Rename chapter"),
        ("Reorder", "Drag a chapter up or down, Alt+Up / Alt+Down, or right-click → Move up / down.  "
                    "Inbox stays first and Loose quests last"),
        ("«  /  »", "Fold the list to a thin strip and back (Ctrl+B).  Remembered"),
    ]),
    ("Links across chapters", [
        ("Waits for...", "Panel: “+ Waits for...” under the notes, right-click → Links → Waits for, "
                         "or L. Pick quests from any chapter (search box; Ctrl+click picks several). "
                         "The quest stays locked until they are done"),
        ("Make others wait", "Right-click → Links → Make others wait for this..."),
        ("Greyed out in the picker", "Already linked, or it would make a loop"),
        ("Panel: WAITS FOR / BLOCKS", "✓ = done, ○ = not yet. Click a line to go to that quest; "
                                      "✕ removes the link"),
        ("Link badge on a card", "Linked to quests in other chapters (the number). The tooltip "
                                 "lists them; click the badge to go there"),
        ("Several selected", "Right-click → Links: all wait for..., or chain them left to right"),
        ("Moving to a chapter", "Keeps the links"),
    ]),
    ("Deadlines & importance", [
        ("Card colour",
         "Red tint = overdue, amber = due today, gold = within 2 days (also in the mini window). "
         "Done cards stay teal; locked ones get a dimmer tint"),
        ("Badge on the top edge",
         "Exact deadline: red = overdue, amber = today, gold = within 2 days, grey = later"),
        ("Dimmed title", "Low importance (!! = High, !!! = Critical in the bottom row)"),
        ("Dashed red badge", "Due soon but still locked by unfinished required quests"),
        ("!! / !!! on the card", "High / Critical importance (“low” for Low; Normal shows nothing)"),
        ("Filter box (top bar)", "Overdue, Due this week, High & critical, Waiting on others, "
                                 "Jira tasks, categories"),
    ]),
    ("Done when / Result", [
        ("The tick in the panel", "Opens two boxes: Done when (what finishing the quest needs) "
                                  "and Result (what came of it).  Searched by Ctrl+F; the "
                                  "Result is in the Excel report's Done sheet"),
        ("Small ring on the card", "It has a Done when: amber while the Result is empty, teal "
                                   "once it is written (or the quest is done)"),
        ("Sending a quest", "Done when goes with it, so your teammate sees what is asked (they "
                            "can read it, not change it).  When they finish, their Result comes "
                            "back into your Result box and a line in the notes"),
        ("Finishing a teammate's quest", "Asks first (it tells them it's done).  With a Done "
                                         "when, the Result must be written first; Cancel and "
                                         "Send back still work"),
    ]),
    ("Jira tasks", [
        ("Title | J", "This quest is also a Jira task (the tag is not part of the title)"),
        ("Set it", "Panel: “Jira task” box and link field.  Right-click → Jira task.  Or press J"),
        ("Ctrl+click on | J", "Open the Jira link in your web browser (on the map or in the mini "
                              "window). Without a link it asks you to paste one"),
        ("Right-click a quest", "Deadline → Today / Tomorrow / Friday / Next Monday / Pick..., Importance"),
    ]),
    ("Reminders", [
        ("Remind me...", "Panel button under the deadline, right-click → Remind me, or R. "
                         "Quick picks: in 10 minutes, in 1 hour, this afternoon, tomorrow morning"),
        ("Bell on a card", "That quest has a reminder coming (the time is in the tooltip)"),
        ("Automatic", "On the morning a quest is due, and 1 hour before its due time. Plus a daily "
                      "list of overdue quests. These wait for working hours"),
        ("When one comes", "A Windows notification and the Reminders window: Open, Done, Snooze "
                           "(10 min, 1 hour, tomorrow morning, pick), or ✕ to dismiss"),
        ("Bell button (top bar)", "Opens the Reminders window; shows how many are waiting"),
        ("Closing the window", "Questline keeps running in the tray (bottom-right, by the clock) so "
                               "reminders still come. Right-click the tray icon → Quit to close it"),
        ("Settings", "Reminders window → Settings, or the tray menu: times, working hours, "
                     "weekends, close-to-tray"),
        ("Only while running", "Reminders missed while Questline was closed show up when it starts. "
                               "start_questline.bat can start it with Windows"),
    ]),
    ("Daily focus (🎯 button)", [
        ("Morning window", "Opens at 08:30, or right after start if you open Questline later but "
                           "before 10:00.  Once a day.  After 10:00 use the 🎯 button"),
        ("Arrived at", "08:00 is selected; “Other time…” shows a time box.  On weekends it asks "
                       "the time straight away"),
        ("Pick quests", "Tick the quests for today (click anywhere on the row).  Yesterday's "
                        "unfinished ones are already ticked.  Type in the filter box to find one.  "
                        "Locked quests are not listed"),
        ("Show: Both / Not waiting / Waiting", "Leave out (or show only) quests that need input "
                                               "from someone else.  Remembered.  Quests you "
                                               "already ticked stay picked when hidden"),
        ("Done / Later", "Done saves the list (Ctrl+Z undoes it).  Later keeps the list as it was "
                         "but saves the arrival time"),
        ("🎯 2/5", "Top bar: how many of today's focus quests are done.  Click to change the "
                        "list; right-click → Focus settings (times, turn the window off)"),
        ("Midnight", "The focus list starts empty each day; unfinished picks are pre-ticked next "
                     "morning"),
    ]),
    ("End of day (🌙 button)", [
        ("How was your day?", "Opens at 16:00 (or when you start Questline later that evening).  "
                              "Pick your productivity (😴 Very slow … 🔥 Very productive), and if "
                              "you like how you feel and a note, then Save.  Click a "
                              "feeling again to clear it"),
        ("Later", "Asks again in 30 minutes"),
        ("I'll leave at 19:30 / 21:00", "Overtime: saves your answer so far and asks again at "
                                        "18:45 / 20:30, so you can change it then"),
        ("🌙", "Top bar (End day): answer now, e.g. when you leave early.  After Save it doesn't pop "
                      "up again that day.  Right-click → open the day log, or settings"),
        ("Day log", "questline_log.txt next to quests.json (opens in Notepad): one entry per "
                    "day with your productivity and feeling, focus done, arrival, overtime, note and the quests "
                    "closed.  Answering again updates the entry.  A day left unanswered is "
                    "logged as “no answer”"),
        ("Also save the Excel report", "Tick in the finish window: Save also writes today's "
                                       "Excel report (same folder as your last Ctrl+E "
                                       "export, the Share... chapters).  The tick is remembered"),
    ]),
    ("Excel report (Ctrl+E, or the tray menu)", [
        ("What it is", "“Open quests YYYY-MM-DD.xlsx”: a Summary, every open quest and what "
                       "you closed in the last 30 days.  Your notes are never included"),
        ("In the export window", "Your name and the folder (“Change folder…”), both "
                                 "remembered.  The chapters are the ones ticked in Share... "
                                 "(the Share... button is there too; the Inbox is never in it)"),
        ("Your supervisor", "Can pick her own priority and write comments in the yellow "
                            "columns, and add quests in the yellow rows at the bottom.  "
                            "Everything else is locked; the filters still work"),
        ("Needs openpyxl", "A small Python library, installed once (see README.md).  "
                           "Questline works without it, only the export is off"),
    ]),
    ("Mini window (Ctrl+M or the “Mini” button)", [
        ("What it shows", "Every quest you can do right now (not locked, not done), most urgent first"),
        ("Tick the box", "Complete the quest  (Ctrl+Z undoes it, in either window)"),
        ("Double-click a quest", "Open it on the map in the main window"),
        ("All  |  Focus", "Tabs: every quest you can do now, or only today's focus (done ones stay, "
                          "ticked and dimmed).  The tab is remembered"),
        ("Type + Enter at the top", "Quick add to Loose quests (on the Focus tab: also to today's focus)"),
        ("Hide waiting (tick)", "Leave out quests that need input from someone else, on both "
                                "tabs.  The header shows how many are hidden.  Remembered"),
        ("Drag the header", "Move it.  Drag the bottom-right corner to resize"),
        ("‹  2 / 3  ›", "More quests than fit: click the arrows, scroll the wheel over the list, "
                                  "or press PgUp / PgDn"),
        ("Done today", "Quests you completed today, newest first, with the time.  Untick to reopen; "
                       "click the header to fold"),
        ("Right-click", "Rows per page, opacity, Show “Done today”, "
                        "“Start in mini mode”, show main window"),
        ("Remembered", "Position, size, opacity and whether it was open (settings.json)"),
    ]),
    ("Connecting quests (drag the dots)", [
        ("Right dot  →  left dot",
         "The other quest becomes the NEXT quest (it requires this one)"),
        ("Left dot  →  right dot",
         "The other quest becomes REQUIRED before this one"),
        ("Bottom dot  →  top dot",
         "The other quest becomes a SIDE quest hanging under this one"),
        ("Top dot  →  bottom dot",
         "This quest becomes a side quest hanging under the other one"),
        ("While dragging",
         "Only dots that can accept the line turn green. Dropping anywhere else does nothing."),
        ("Right-click a line",
         "Insert a quest in between, remove the link, or detach a side quest"),
    ]),
]


def shortcuts_html():
    rows = []
    for section, items in SHORTCUTS:
        rows.append("<tr><td colspan='2' style='padding:14px 0 6px 0; color:%s; font-size:11px;"
                    " letter-spacing:1px;'><b>%s</b></td></tr>" % (MUTED, section.upper()))
        for keys, what in items:
            rows.append("<tr><td style='padding:4px 18px 4px 0; color:%s; white-space:nowrap;'><b>%s</b></td>"
                        "<td style='padding:4px 0;'>%s</td></tr>" % (AMBER, keys, what))
    legend = ("<p style='color:%s; margin-top:14px;'>Dots: <span style='color:%s'>left/right</span> = main chain,"
              " <span style='color:%s'>top/bottom</span> = side quests. Side quests only have top/bottom dots."
              " A green dot means “drop here”.</p>" % (MUTED, AMBER, SIDE))
    return "<table cellspacing='0'>%s</table>%s" % ("".join(rows), legend)


def shortcuts_page():
    area = QScrollArea()
    area.setWidgetResizable(True)
    inner = QWidget()
    iv = QVBoxLayout(inner)
    lab = QLabel(shortcuts_html())
    lab.setTextFormat(Qt.TextFormat.RichText)
    lab.setWordWrap(True)
    lab.setAlignment(Qt.AlignmentFlag.AlignTop)
    iv.addWidget(lab)
    area.setWidget(inner)
    return area


def help_dialog(parent, page=0):
    """The Help window: "Shortcuts & controls" and "Parts" (the Parts page is drawn from the
    real windows the first time you open it)."""
    from .parts_ui import build_page            # only needed when the help opens
    dlg = QDialog(parent)
    dlg.setWindowTitle("Questline %s - Help" % VERSION)
    dlg.resize(940, 760)
    dlg.setStyleSheet("QDialog{background:%s;} QScrollArea{border:1px solid %s;}" % (PANEL, BORDER))
    v = QVBoxLayout(dlg)
    tabs = QTabWidget()
    tabs.addTab(shortcuts_page(), "Shortcuts && controls")
    holder = QWidget()
    QVBoxLayout(holder).setContentsMargins(0, 0, 0, 0)
    tabs.addTab(holder, "Parts")

    def on_tab(i):
        if i == 1 and holder.layout().count() == 0:
            holder.layout().addWidget(build_page(parent))
    tabs.currentChanged.connect(on_tab)
    tabs.setCurrentIndex(page)
    on_tab(page)
    v.addWidget(tabs, 1)
    ok = QPushButton("Close")
    ok.setStyleSheet("border-color:%s;" % TEAL)
    ok.clicked.connect(dlg.accept)
    v.addWidget(ok, 0, Qt.AlignmentFlag.AlignRight)
    dlg.tabs = tabs
    return dlg


def show_help(parent):
    help_dialog(parent).exec()
