"""The name of every part of Questline (Phase 14), so we can talk about it precisely.

One list for everything: the F1 help "Parts" page, the tooltips (their first line is the part's
name) and the tests read it. The same names are in ROADMAP.md ("Parts of the window").
No Qt here, only the names; `label()` and `tip()` work on any Qt widget passed in.
"""

# (group, key, name, what it is). The number of a part is its place in its group (1, 2, ...).
PARTS = [
    # ---- main window
    ("main", "top_bar", "Top bar", "The strip across the top with the buttons."),
    ("main", "program_name", "Program name", "“Questline”, top left."),
    ("main", "chapter_name", "Chapter name", "Which chapter the map shows."),
    ("main", "highlight_box", "Highlight box", "Highlights matching quests; the others fade."),
    ("main", "overall_progress", "Overall progress", "All chapters together."),
    ("main", "quick_add_btn", "Quick add button", "Ctrl+N: an idea straight into Loose quests."),
    ("main", "new_quest_btn", "New quest button", "A new quest in this chapter."),
    ("main", "focus_btn", "Focus button", "\U0001F3AF Opens the Morning window."),
    ("main", "end_day_btn", "End day button", "\U0001F319 Opens the End-of-day window."),
    ("main", "mini_btn", "Mini button", "Ctrl+M: shows / hides the Mini window."),
    ("main", "calm_btn", "Calm button", "Turns every animation off."),
    ("main", "bell_btn", "Bell button", "Opens the Reminders window; shows how many wait."),
    ("main", "help_btn", "Help button", "F1: this Help window."),
    ("main", "chapter_list", "Chapter list", "Left side. Ctrl+B folds it away."),
    ("main", "chapter_row", "Chapter row", "One chapter: name, progress bar, done and overdue."),
    ("main", "fold_btn", "Fold button", "« folds the chapter list, » brings it back."),
    ("main", "add_chapter_btn", "+ Chapter button", "New chapter, or one from a template."),
    ("main", "quest_map", "Quest map", "The middle: quest cards joined by arrows."),
    ("main", "quest_panel", "Quest panel", "Right side: the selected quest's details."),
    ("main", "message_line", "Message line",
     "The short message at the very bottom that shows for a few seconds."),
    ("main", "calendar_btn", "Calendar button",
     "📅 Choose what the middle shows: map, calendar (Ctrl+K) or milestone timeline (Ctrl+L)."),
    ("main", "team_state", "Team state",
     "“Team: offline” at the bottom right when the team folder can't be reached (v0.23)."),
    # ---- the map (painted, so no widgets: help draws these on a card)
    ("map", "card", "Quest card", "One quest on the map."),
    ("map", "card_title", "Card title", "Up to 3 lines; the font shrinks to fit."),
    ("map", "category_stripe", "Category stripe", "Coloured left edge: the category."),
    ("map", "status_line", "Status line", "Bottom row: importance · status · category."),
    ("map", "importance_mark", "Importance mark", "!! high, !!! critical, “low”."),
    ("map", "task_count", "Task count", "Tasks done / all tasks."),
    ("map", "jira_tag", "Jira tag", "“| J” after the title. Ctrl+click opens the link."),
    ("map", "deadline_badge", "Deadline badge", "The pill on the top edge: Today, Tomorrow, 2 days late."),
    ("map", "card_bell", "Card bell", "A reminder is set."),
    ("map", "link_badge", "Link badge", "Linked to a quest in another chapter; click to go there."),
    ("map", "arrow", "Arrow", "Main chain: the next quest waits for this one."),
    ("map", "side_line", "Side line", "Dotted line down to a side quest."),
    ("map", "side_card", "Side quest card", "Optional extra under its parent."),
    ("map", "locked_card", "Locked card", "Dashed: waits for unfinished quests."),
    ("map", "waiting_card", "Waiting card", "Blue, with a clock: needs input from someone else."),
    ("map", "done_card", "Done card", "Teal."),
    ("map", "overdue_card", "Overdue card", "Red tint (amber = today, gold = soon)."),
    ("map", "dots", "Dots", "Appear when you point at a card; drag them to link quests."),
    ("map", "cancelled_card", "Cancelled card",
     "Grey, title crossed out, “Cancelled” pill. Right-click → Restore quest."),
    ("map", "milestone_mark", "Milestone mark", "Diamond on the top left corner: a milestone (v0.27)."),
    # ---- quest panel
    ("panel", "status_tag", "Status tag", "AVAILABLE, LOCKED, DONE, WAITING..."),
    ("panel", "title_box", "Title box", "The quest's name. Enter saves."),
    ("panel", "deadline_btn", "Deadline button", "D on the map."),
    ("panel", "importance_box", "Importance box", "Low / Normal / High / Critical (keys 1-4 on the map)."),
    ("panel", "reminder_btn", "Reminder button", "R on the map."),
    ("panel", "category_box", "Category box", "The quest's category (its colour is the card's stripe)."),
    ("panel", "waiting_tick", "Waiting tick", "Needs input from someone else; a Who box appears under it."),
    ("panel", "jira_tick", "Jira tick", "Marks a Jira task (J on the map)."),
    ("panel", "jira_link_box", "Jira link box", "The Jira web address."),
    ("panel", "open_btn", "Open button", "Opens the Jira link in your web browser."),
    ("panel", "notes_box", "Notes box", "Goal / Done when."),
    ("panel", "waits_for_list", "Waits-for list", "Quests this one waits for. ✕ removes a link."),
    ("panel", "waits_for_btn", "Waits for... button", "L on the map: pick quests from any chapter."),
    ("panel", "blocks_list", "Blocks list", "Quests that wait for this one."),
    ("panel", "task_list", "Task list", "Each task in its own box: tick, rename, drag to reorder."),
    ("panel", "add_task_box", "Add-task box", "Type a task and press Enter."),
    ("panel", "complete_btn", "Complete button", "Space on the map."),
    ("panel", "delete_btn", "Delete button", "Del on the map."),
    ("panel", "group_panel", "Group panel", "Replaces the quest panel when several quests are selected."),
    ("team", "team_message_btn", "Message everyone button",
     "One line for the whole team: a notification on everyone's PC (v0.23.8)."),
    ("team", "team_messages", "Team messages", "The last 10 team messages, newest first."),
    ("panel", "done_when_box", "Done when / Result",
     "What finishing the quest needs, and what came of it. Travels with a sent quest."),
    ("panel", "team_box", "Team box",
     "A quest from a teammate: who sent it, Accept / Decline. A sent quest: to whom, their answer, Take back."),
    ("panel", "milestone_tick", "Milestone tick",
     "Marks a milestone: a diamond on the card, and a place on the timeline (Ctrl+L)."),
    # ---- mini window
    ("mini", "mini_title_bar", "Mini title bar", "“Next quests”. Drag to move; right-click for options."),
    ("mini", "quest_count", "Quest count", "How many to do, and how many overdue."),
    ("mini", "main_btn", "Main button", "Brings back the main window."),
    ("mini", "hide_btn", "Hide button", "× hides the mini window (Ctrl+M)."),
    ("mini", "all_tab", "All tab", "Every quest you can do now."),
    ("mini", "focus_tab", "Focus tab", "Only today's focus quests."),
    ("mini", "mini_quick_add", "Mini quick add", "Type and press Enter: goes to Loose quests."),
    ("mini", "hide_waiting_tick", "Hide-waiting tick", "Leaves out quests waiting for someone else."),
    ("mini", "hide_sent_tick", "Hide-sent tick", "Leaves out quests you sent to a teammate."),
    ("mini", "quest_row", "Quest row", "One quest: tick, title, chapter line, deadline. Double-click opens it."),
    ("mini", "row_tick", "Row tick", "Completes the quest."),
    ("mini", "row_deadline", "Row deadline", "When it is due."),
    ("mini", "done_today", "Done today", "Quests closed today. Click to fold; untick one to reopen it."),
    ("mini", "page_arrows", "Page arrows", "‹ › when the list is longer than one page."),
    # ---- calendar (Phase 19)
    ("cal", "cal_arrows", "Calendar arrows", "◀ ▶ earlier / later (Page Up / Down); Today goes back (Home)."),
    ("cal", "cal_title", "Calendar title", "The month or week shown."),
    ("cal", "all_chapters_tick", "All-chapters tick", "Shows every chapter's quests, not just this one."),
    ("cal", "month_week_btns", "Month / Week buttons", "Six weeks at a glance, or one week in more detail."),
    ("cal", "back_to_map_btn", "Back-to-map button", "Esc or Ctrl+K: back to the quest map."),
    ("cal", "cal_days", "Calendar days", "One square per day; today has an amber edge."),
    ("cal", "quest_chip", "Quest chip",
     "One quest on its deadline day, coloured like the card. Drag it to another day; "
     "click selects, double-click shows it on the map. Done quests: ticked, on the day they were finished."),
    ("cal", "no_deadline_list", "No-deadline list",
     "Open quests without a deadline. Drag one onto a day; drag a chip here to remove its deadline."),
    # ---- team (v0.23)
    ("team", "team_name_box", "Your name box", "Join window: your name in the team folder."),
    ("team", "team_folder_box", "Team folder box", "Join window: paste the shared folder here."),
    ("team", "team_join_btn", "Join button", "Checks the folder, then joins (in the background)."),
    ("team", "team_change_btn", "Change... button", "Team window: rejoin, or fix the name / folder."),
    ("team", "friends_list", "Friends list",
     "Team window: everyone in the team folder, when they joined and were last seen."),
    ("team", "no_answer_list", "No-answer list",
     "Morning: quests you sent that nobody answered by midnight (v0.23.2)."),
    ("team", "send_again_btn", "Send again button",
     "Sends the ticked quests again; the old copy in their Inbox is replaced."),
    ("team", "share_btn", "Share... button",
     "Team window: choose the chapters for your Excel report and the team report."),
    ("team", "their_quests_btn", "Their quests button",
     "Team window: the quests sent to or from the selected person, read-only."),
    ("team", "share_list", "Share list",
     "Share window: tick the chapters for your Excel report and the team report."),
    ("team", "share_save_btn", "Save button (Share)", "Saves, and locks your shared file at once."),
    ("team", "overview_tree", "Their quests list",
     "Someone's open quests sent to or from colleagues; overdue deadlines in red."),
    ("team", "team_report_btn", "Team report... button",
     "Team window: the admin's Excel team report (the first time: sets the admin password)."),
    ("team", "admin_password_btn", "Change password... button",
     "Team window, admin only: a new admin password (the old one is needed)."),
    ("team", "admin_password_box", "Admin password box",
     "Admin password windows: the password is never saved."),
    ("team", "admin_ok_btn", "Set password / Make report / Change button",
     "Admin password windows: does the work in the background."),
    ("main", "report_share_btn", "Share... button (Excel report)",
     "Report window: choose the chapters in the report (the same as for the team)."),
]

GROUPS = [("main", "Main window"), ("map", "Quest map and cards"), ("panel", "Quest panel"),
          ("mini", "Mini window"), ("cal", "Calendar"),
          ("team", "Team")]

# The pop-up windows: (name, how it opens, its parts).
WINDOWS = [
    ("Morning window", "\U0001F3AF, or by itself in the morning",
     "Greeting, Arrival time, Focus filter box, Show choice, Focus picker, Picked count, Later / Done buttons"),
    ("End-of-day window", "\U0001F319, or by itself at 16:00",
     "Question, Productivity buttons, Feeling buttons, Day note, Overtime buttons "
     "(and Other time…), Excel tick, Save button"),
    ("Report window", "Ctrl+E, or the tray menu",
     "Your name box, Shared chapters list, Share... button, Folder button, File name line, Save report button"),
    ("Deadline picker", "D, or the Deadline button",
     "Quick days, Calendar, Time tick and time box, Quick times, Remove deadline, Set deadline"),
    ("Reminder picker", "R, or the Reminder button", "Looks like the Deadline picker"),
    ("Reminders window", "Bell button, or by itself when a reminder comes due",
     "Reminder row, Open / Done / Snooze, Dismiss (×), Reminder settings button, Dismiss all"),
    ("Search window", "Ctrl+F, or right-click the empty map", "Search box, Result list"),
    ("Progress page", "Ctrl+P, right-click the empty map, or the tray menu",
     "Daily / Weekly / Monthly / Yearly tabs, ‹ › arrows, Today, Summary cards, "
     "Quests closed chart, Productivity chart, Feeling chart, Track chooser (Show:), Track chart"),
    ("Milestone timeline", "Ctrl+L, or the 📅 button",
     "◀ Show all ▶, Chapter box, Save picture..., Back to map, Date line, No-deadline list"),
    ("Waits-for picker", "L, or “+ Waits for...”", "Search box, Quest picker list, Add link button"),
    ("Quick add box", "Ctrl+N, or the Quick add button", "One line: “What popped up?”"),
    ("Help window", "F1, or “?”", "Shortcuts & controls, Parts"),
    ("Join window", "by itself on the first start, or Change... / Join... in the Team window",
     "Your name box, Team folder box, Browse..., Not now / Join buttons"),
    ("Team window", "Ctrl+T, or right-click the empty map > Team...",
     "You and the folder, Change... button, Friends list (Open, Overdue, Last seen), "
     "Share... button, Their quests button, Refresh / Close"),
    ("Share window", "Team window > Share...", "Share list, Cancel, Save button (Share)"),
    ("Their quests", "Team window: double-click a person, or Their quests",
     "Their quests list (read-only), Close"),
    ("No answer yet", "by itself in the morning, after the Morning window",
     "No-answer list, Cancel sending, Close, Send again button"),
    ("Settings windows", "Right-click \U0001F3AF / \U0001F319, or Settings... in the Reminders window",
     "Focus settings, End-of-day settings, Reminder settings"),
]

MENUS = [
    ("Quest menu", "right-click a card"), ("Group menu", "right-click one of several selected cards"),
    ("Map menu", "right-click empty map"), ("Arrow menu", "right-click an arrow"),
    ("Chapter menu", "right-click a chapter row"), ("+ Chapter menu", "the + Chapter button"),
    ("Focus menu", "right-click \U0001F3AF"), ("End-day menu", "right-click \U0001F319"),
    ("Mini menu", "right-click the mini window"),
    ("Tray icon and Tray menu", "the small icon by the clock; right-click it"),
]

_BY_KEY = {key: (group, name, what) for group, key, name, what in PARTS}


def name(key):
    return _BY_KEY[key][1]


def what(key):
    return _BY_KEY[key][2]


def number(key):
    """The part's number in its group (1, 2, ...), as on the help pictures."""
    group = _BY_KEY[key][0]
    keys = [k for g, k, _n, _w in PARTS if g == group]
    return keys.index(key) + 1


def in_group(group):
    return [(key, name_, what_) for g, key, name_, what_ in PARTS if g == group]


def tip(key, text=None):
    """Tooltip text: the part's name on the first line, then what it does."""
    return "%s\n%s" % (name(key), text if text else what(key))


def label(widget, key, text=None, tooltip=True):
    """Give a widget its part name: the accessible name, a 'part' property (the help picture
    and the tests look for it) and, unless tooltip=False, a tooltip with the name first.
    The tooltip text is `text`, else the widget's own tooltip, else what the part is."""
    widget.setProperty("part", key)
    widget.setAccessibleName(name(key))
    if tooltip:
        widget.setToolTip(tip(key, text or widget.toolTip()))
    return widget
