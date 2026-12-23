# Questline roadmap

**Hard rule:** the program must run on an **offline work PC** that has
Python and PySide6, and nothing else. It is started from cmd or with `start_questline.bat`. So:

- Use only the standard library and PySide6. No pip installs, no network.
  (An optional .exe build, made on the personal PC, is the final version, v1.0. Running from cmd / `start_questline.bat` stays supported.)
- Write code that runs on **Python 3.10** and later (the work PC has 3.10 with PySide6
  Essentials + Addons; confirmed working on v0.6).
- Tests use `unittest` (built in), so they also run on the work PC.
- Development happens on the personal PC. To deploy, copy the folder.

---

## Done: v0.3 (Phases 0 and 1)

**Phase 0: Foundation**
- v0.1 and v0.2 are kept in `archive/`, along with a copy of the data before the upgrade.
- The code is split into modules:
  `questline/config.py`, `store.py` (data and rules, no Qt), `theme.py`, `map_items.py`,
  `window.py`, `app.py`. `quest_tracker.py` is the file you run.
- The data file has a format version (`"version": 3`), and older files are migrated when loaded.
  The original file is kept as `quests.json.v1.bak` or `.v2.bak`.
- 18 store tests: `python -m unittest discover -s tests`.

**Phase 1: Safety and reliability**
- Undo/redo history moved into a testable `History` class.
- Notes are saved after a 600 ms pause in typing, not on every keystroke.
- Title and "waiting on" edits are saved when you click another quest or chapter,
  undo, or close the window. Before, an edit could be lost.
- Save failures (locked file, full disk, network drive) show a warning plus a "NOT SAVED" status,
  and saving is retried on every change.
- An unreadable data file is set aside as `quests.json.broken-<time>` and never overwritten.
  A file from a newer version is refused and left untouched.
- On load, the file is repaired: links to missing quests are dropped,
  and quests in unknown chapters go to Loose quests.
- Fixed: deleting a chapter left dangling links in other chapters.
- Fixed: moving a quest also moved the side quests of the quests after it.
- Fixed: the Inbox count included done items.
- Fixed: the "Depends on…" menu now uses the same loop check as linking.
- New fields `created` and `done_at` on each quest, needed later for deadlines and stats.

**v0.3.1 additions**
- Saving retries when another program briefly locks quests.json.
- Drag-to-connect using dots on each card:
  - right → left = next quest, left → right = required quest;
  - bottom → top = side quest, top → bottom = hang this quest under the other.
  - Only matching dots accept the line.
- Right-click a side-quest line → "Detach side quest".
- Space completes or reopens the selected quest.
- A shortcuts and controls window: F1 or the "?" button. New shortcuts go in `questline/help.py`.

---

## Done: v0.4, Phase 2: Deadlines and importance (format v4)

- **Deadline badge** on each card's top edge: red = overdue ("2 days late", or past the time
  set for today), amber = today, gold = within 2 days, grey = later.
  A **dashed red** badge means the quest is due soon but still locked by unfinished required quests.
- **Importance:** Low / Normal / High / Critical, shown as `low` / nothing / `!!` / `!!!` on the card.
- **Panel:** a deadline button that opens a calendar with quick picks and an optional time,
  plus an importance selector.
- **Right-click a quest:**
  - Deadline → Today / Tomorrow / Friday / Next Monday / In 1 week / Pick… / Remove;
  - Importance (with a check mark on the current level).
- **Keys on the map:** D = deadline, 1–4 = importance.
- **Filter box:** Overdue, Due this week, High & critical.
- **Sidebar:** shows "· N overdue" for each chapter.
- **Clock:** badges are updated every minute without rebuilding the map,
  so a quest turns red at its due time even while the app stays open.
- **Store:** `due_state`, `due_label`, `due_long`, `at_risk`, `urgency_key`.
  `urgency_key` is the sort order the mini window will use. Dates use fixed English names,
  so they don't depend on the work PC's language settings.

(The original Phase 2 notes are below.)

New quest fields: `due` (`"YYYY-MM-DD"` or `""`), `due_time` (`"HH:MM"` or `""`),
`importance` (0 = Low, 1 = Normal (default), 2 = High, 3 = Critical).

- **Panel:** a date picker with a "No deadline" option, an optional time, and an importance selector.
- **Card:**
  - a deadline badge: red when overdue, amber when due today or tomorrow, grey later;
  - an importance marker (`!` / `!!` / `!!!`, or a coloured corner).
- **Right-click:** "Set deadline" (Today / Tomorrow / Next week / Pick…) and "Importance".
- **Filter box:** "Overdue", "Due this week", "High and critical".
- **Store:** `due_state(qid)`, which returns overdue / today / soon / later / none.
  It is pure logic with tests that use a fixed "today".
- **Open question:** should a locked quest with a deadline warn earlier,
  for example "blocked and due in 2 days"? I suggest yes, shown as a "blocked" hint on the badge.

## Done: v0.5, Phase 3: Always-on-top mini window

- **Opening it:** Ctrl+M or the **Mini** button. It's a small frameless window that stays on top
  of other windows and doesn't appear in the taskbar.
- **What it lists:** every quest you can do now (not done, not locked) from all chapters,
  Inbox included, most urgent first (`Store.next_quests`).
  - Each row shows the deadline in colour, importance, the chapter, and "waiting on …".
  - The header shows "N to do · M overdue", and the footer shows "+ N more".
- **Using it:**
  - Tick a box to complete a quest. A short message confirms it, and Ctrl+Z undoes it from either window.
  - Double-click a row to open that quest on the map.
  - The box at the top adds a quest straight to the Inbox.
- **Moving it:** drag the header to move it (using Windows' own window moving, so snapping and
  multiple monitors work), and drag the corner to resize it.
- **Right-click menu:** rows shown (5/7/10/15), opacity (100–60%), "Start in mini mode",
  show the main window.
- **Remembered in `settings.json`** (separate from quest data and git-ignored):
  position, size, opacity, the number of rows, and whether it was open.
  If a monitor disappears, it moves back onto a visible screen (`fit_on_screen`).
- **Safety:** Alt+F4 on the mini window only hides it. Hiding it while the main window is
  minimised brings the main window back, so you're never left with no window.
- **Tests:** `tests/test_mini.py` uses real clicks and keys, plus unit tests for
  `next_quests`, settings and screen fitting.

(The original Phase 3 notes are below.)

A small, frameless window with `Qt.WindowStaysOnTopHint | Qt.Tool`. It runs in the same process
and shares the same Store and History, so undo works across both windows.

- It lists the **next quests to do**: available, not done, sorted by overdue,
  then deadline, then importance. It shows the top 5 to 8.
- Each row has a checkbox to complete the quest, the title, a deadline badge and the chapter name.
  Double-click opens the quest in the main window.
- A quick-add line at the top sends new items to the Inbox.
- You can drag it anywhere and resize it. It remembers its position, size and opacity.
  These go in a separate `settings.json`, so they never touch the quest data.
- Toggle it with a top-bar button or Ctrl+M. Option: start in mini mode.
- If the screen layout changes (docking or undocking a laptop) and the saved position is
  off-screen, it moves back onto the screen.

## Done: v0.6, Phase 4: Mini window, "Done today" and pages

Built as planned below. Also fixed: long chapter names or "waiting on" text, and the
"Nothing completed yet" message, could make the mini window's rows wider than the window,
cutting off deadlines and arrows. A test now guards against that.

No change to the data file. It uses the `done_at` time every quest already records.

**Done today (optional)**
- A divider at the bottom of the mini window: "Done today (3)". Under it are the quests completed
  today, newest first, each with a ticked box, the title in teal, and the time it was completed (e.g. "14:32").
- Unticking a row reopens that quest (undo also works).
- Click the divider to fold or unfold the section. When it's long, it shows the 5 newest plus "+ N earlier".
- The section empties itself at midnight through the minute clock. Nothing is deleted;
  the quests just stay done on the map.
- Right-click menu: **Show "Done today"** (on/off, remembered in settings.json). Default: on.

**Pages instead of a hidden "+ N more"**
- "Rows shown" becomes the page size. The footer shows **‹  2 / 3  ›**: click the arrows,
  scroll the mouse wheel over the list, or press PgUp/PgDn.
- The header keeps "N to do · M overdue".
- The current page is kept while things change. If the last page empties, it moves back one page.

**Tests:** done-today filtering by date (a fixed clock across midnight), untick to reopen,
the setting being remembered, and page arrows, wheel and keys moving through all quests.

**Added after v0.6: questline templates.** Choose **+ Chapter → From a template** to insert a
ready-made questline as a new chapter, which Ctrl+Z removes in one step. The window zooms to show all of it.
- **Engineering design project:** a worked example, from kick-off through requirements,
  concept 3D, analysis, detail design, GD&T drawings and review to release.
  It includes a parallel supplier quote with a waiting flag and optional side quests.
- **Project skeleton:** a blank structure of goal → plan → work → review → deliver.
- **House style**, documented at the top of `questline/templates.py`:
  - the title is a verb plus an object;
  - the notes give a "Goal:" and a "Done when:";
  - the tasks are the concrete steps;
  - the main line runs left to right, parallel work goes above it, and optional extras go below.
- Dates are set relative to the day you insert the template, and a fresh copy never starts out overdue or "at risk".
- The panel's task list now wraps long task names instead of scrolling sideways.

## Versions: what's done and what's next

**How we work (from 2026-12-10):** the plan is by **version only**. One version = one step:
it is built, committed, shown to you, and pushed with its own tag (`v0.22`, `v0.23`...).
Small fixes after a push get a third number (`v0.21.1`). A big feature is split into steps
that share one version: the team feature is v0.23, then v0.23.1, v0.23.2... (owner's choice,
2026-12-10). Each step is still built, shown and pushed on its own. The old "Phase" numbers are kept in
brackets only, so older notes still make sense.

**Next up**

| Version | What | Priority | State |
| --- | --- | --- | --- |
| **v0.22** | Easter eggs (9 chosen, see below) | Medium | Done, pushed 2026-12-11 |
| **v0.23** | Team, step 1: join the shared team folder, friends list | High | Done, pushed 2026-12-11 |
| **v0.23.1** | Team: send a quest, accept / decline, answers back; Ctrl+N goes to Loose quests | High | Done, pushed 2026-12-12 |
| **v0.23.2** | Team: sent quests look, "Hide sent", morning "No answer yet" list with Send again | High | Done, pushed 2026-12-12 |
| **v0.23.3** | Team: your quest waits for the one you sent | High | Done, pushed 2026-12-12 |
| **v0.23.4** | Team: team overview | High | Done, pushed 2026-12-12 |
| **v0.23.5** | Team: admin password, encrypted shared files, Ctrl+E uses the Share... chapters | High | Done, pushed 2026-12-12 |
| **v0.23.5.1** | Fix: the admin password windows cut off their explanation | High | Done, pushed 2026-12-12 |
| **v0.23.6** | Team: one combined team Excel report (admin password) | High | Done, pushed 2026-12-12 |
| **v0.23.7** | Team: send back / ask for help, with a note | High | Done, pushed 2026-12-12 |
| **v0.23.8** | Team: one-line team message to everyone | High | Done, pushed 2026-12-13 |
| **v0.23.9** | Broad check and test of the whole program (after the team is done) | High | Done, pushed 2026-12-13 |
| **v0.23.9.1** | Fix: the Team report... button did nothing when clicked | High | Done, pushed 2026-12-14 |
| v0.23.10 | Demo team: fake people, quests and a team folder to try everything out | High | Built 2026-12-13, kept local: branch `demo-team`, never pushed |
| **v0.23.11** | Smaller, quicker tests (fewer tokens): shared start-up code, drop repeats | Medium | Done, pushed 2026-12-14 |
| **v0.24** | Livelier interface: small animations on buttons, ticks, windows, bars and zoom | High | Done, pushed 2026-12-14 |
| **v0.24.1** | Hide waiting quests in the Focus list; Waiting / Not waiting / Both filter in the Morning window | High | Done, pushed 2026-12-16 |
| **v0.24.2** | Team: take back a sent quest at any time (right-click / panel); after Accept their copy is cancelled | High | Done, pushed 2026-12-16 |
| **v0.24.3** | "Done when" and "Result" boxes on a quest; they travel with a sent quest; are-you-sure + Result required before finishing a teammate's quest (format v10) | High | Done, pushed 2026-12-16 |
| **v0.24.4** | Compact save: quests.json written on one line (40% smaller, save 10x faster); no format change | High | Done, pushed 2026-12-16 |
| **v0.25** | Progress page: quests closed, productivity and feeling per day | High | Done, pushed 2026-12-16 |
| **v0.25.1** | Progress page: more tracks (focus, on time, chapters, streak, overtime...) in one chart with a "Show:" chooser | Medium | Done, pushed 2026-12-17 |
| **v0.26** | Light theme (dark / light switch, shows after a restart) | Medium | Done, pushed 2026-12-17 |
| **v0.27** | Milestones and a milestone timeline (format v11) | Medium | Done 2026-12-23, not pushed yet |
| v0.28 | Notes area linked to quests and tasks | High | Design talk first |
| v1.0 | Standalone .exe (no Python needed on the PC) | Optional | Planned (final) |
| later | Look at quests on the iPhone (QR code or Outlook e-mail) | Lowest | Idea |
| - | Select several quests by holding the right mouse button | - | Dropped 2026-12-14 (Ctrl + left drag is enough) |
| - | Hand quests to the work PC's AI (see "Ideas parked") | - | Parked |

**Done**

| Version | What | (old phase) |
| --- | --- | --- |
| v0.21 (+ v0.21.1) | Calendar view; clearer No-deadline list | 19 |
| v0.20 | Day numbers in the day log and the Excel report | 18 |
| v0.19 | Tall layout for a vertical monitor | 17 |
| v0.18 | Cancel a quest; task dates (format v8) | 16 |
| v0.17 | Comfort: search, zoom to fit, Enter / F2, faster redraw, Export backup | 15 |
| v0.16 | Taskbar icon, a name for every part (F1 Parts page) | 14 |
| v0.15 | Open quests report as an Excel file | 13 |
| v0.14 (+ v0.14.1 - v0.14.4) | End of day, overtime, day log; small fixes | 12, 12.1 |
| v0.13 | Daily focus and arrival time (format v7) | 11 |
| v0.12 | Everyday editing: title box, task boxes, reordering, fold-away chapters | 10 |
| v0.11 | Dependencies across chapters, tidier right-click menu | 9 |
| v0.10 | Reminders (format v6) | 8 |
| v0.9 | Tidier panel, copy / paste, multi-select edits, Alt-snap | 7 |
| v0.8 | Deadline colours, Jira flag + link (format v5) | 6 |
| v0.7 | Long titles fit on the cards | 5 |
| v0.3 - v0.6 | The map, deadlines, the mini window | 0 - 4 |

Why this order (history, written in phase numbers):
- **Phase 5 comes first** because it's the most visible problem.
- **Phase 6 builds on Phase 5:** the new title layout has to leave room for the "| J" tag.
- **Phase 7 is independent of both,** but it's easier to test once cards look final.
- **The calendar comes late,** because it reuses the deadline colours from Phase 6.
- **New low-priority requests (2026-11-28) were placed where they cost least:**
  - the panel tidy-up goes at the **start of Phase 7**, because Phase 7 rebuilds that panel
    for multi-select anyway, so the layout is done once;
  - the fold-away chapter list goes into **Phase 10** (Comfort), it is independent of the rest.
- **New requests (2026-11-29):**
  - **dependencies across chapters** are high priority, so they become the next phase (9);
  - **milestones and a chart** come after the calendar (13): the chart reuses the calendar's
    date handling, and the milestone flag is a small format change best done once, late.
- **New requests (2026-11-29, after v0.11):** a bigger title box in the panel, tasks in their own boxes, renaming and
  reordering tasks and chapters, and a "hide waiting" tick in the mini window. These are everyday
  annoyances, so they become the next phase (10) together with the fold-away chapter list, which
  was waiting in Comfort. The rest of Comfort moves to Phase 11. Milestone chart: **timeline** chosen.
- **New requests (2026-11-29, after v0.12):** a daily focus list and an end-of-day check-in with
  a log. You will use these every day, so they come next (11 and 12), and everything after moves
  down by two.
  - **Focus comes first (11)** because the end-of-day log needs it: it counts how much of the
    day's focus list got closed.
  - **Two phases, not one,** so each can be tried on its own for a few days before the next is built.
  - Focus is the next data format change (v7), so milestones move to **v8**.
  - Added the same day: arrival time and welcome messages (morning window, Phase 11), and
    overtime in the finish window (Phase 12).

## Done after v0.8: speed fixes

- **Title glow removed.** It made every zoom step 7-10x slower. Zoom, hover and idle are
  back to v0.7 speed or a bit better.
- **Calm mode** ("Calm" button in the top bar, remembered in settings.json): no breathing
  outline on available cards, hover switches at once. About half the drawing work per frame.
- **The frame timer stops when nothing moves.** With Calm mode on (or no available cards on
  screen) an idle map uses no CPU at all; hovering or changing the map starts it again.
- Tests: `tests/test_calm.py`.

## Done: v0.7, Phase 5: Long titles fit on the cards

Built as planned below, with these results, measured with the real Segoe UI font:
- Short titles stay at 9.5 pt; the font steps 9.5 → 8.5 → 7.5 pt (3 lines) only when needed.
- Every realistic title up to 60 characters tested fits completely, including part numbers
  and Turkish characters. Longer ones end in "…" and the full text stays in the tooltip.
- Part numbers like `BRK-2024-00017-REV-B` break after a dash instead of being cut.
- The "waiting" clock moved from the title corner into the bottom row, so titles get the full width.
- Mini window titles wrap onto 2 lines, and the row grows to fit.
- New `questline/textfit.py` holds the wrapping, so Phase 6's "| J" tag can use the same fitting.
- Tests: `tests/test_textfit.py` (wrapping, shrinking, ellipsis, all template titles, mini rows).

(Original plan:)

**Goal:** a title of up to about 60 characters is fully readable on its card, without opening the panel.

- **Title gets up to 3 lines** instead of 2. The bottom line (status · category · task count)
  is made more compact to make room. The category colour stripe on the left stays.
- **Auto-fit font:** if the title doesn't fit at normal size, the font steps down
  (9.5 → 8.5 → 7.5 pt) until it does. Only very long titles end in "…".
- **Smarter line breaks:** words are kept together; a single very long word
  (e.g. a part number) breaks instead of being cut off.
- **The full title is always available:** in the tooltip on hover, in the panel, and in the mini window.
- **Mini window:** titles can use 2 lines instead of one shortened line.
- **The card size stays the same,** so your existing maps, dots and arrows don't move.
  - If that still isn't enough in practice, a follow-up option is a "Wide cards" setting.
  - That would need a one-time automatic re-spacing of every map, so it's only worth doing if the auto-fit isn't enough.
- **Tests:** a set of realistic long titles (engineering names, part numbers, Turkish characters)
  is measured with the real font metrics. Up to about 60 characters must fit without "…",
  longer ones must show "…" and keep the full text in the tooltip.

## Done: v0.8, Phase 6: Deadline colours, importance glow, Jira flag (format v5)

Built as planned below, with these details:
- Card tints: overdue = dark red, today = amber-orange, within 2 days = olive gold. They are tuned
  so today and tomorrow are easy to tell apart. A waiting quest keeps its blue border and takes the deadline tint.
- Glow: built, then **removed after v0.8**. Drawing a soft outline around the title text made
  zooming 7-10x slower (112-180 ms per mouse-wheel step against 17 ms), even with caching.
  Importance is shown by the `!!` / `!!!` marks and the dimmed Low title instead.
- "| J" is drawn in Jira blue after the last title line. The title fitting keeps room for it
  (`textfit.wrap(..., suffix=)`), so it is never cut off; with Ctrl held it underlines.
- Ctrl+click on "| J" (map or mini window) opens the link; with no link it asks for one.
  Right-click → **Jira task** / **Open Jira link**, the **J** key, and a **Jira tasks** filter.
- Link check: only `http://` / `https://` addresses are accepted; the link box turns red otherwise.
- Bug found and fixed while testing: the panel's link box could overwrite a link set from the
  right-click menu. It now only saves what you actually typed.
- Tests: `tests/test_jira_colours.py`.

(Original plan:)

(Content unchanged from the earlier plan. It now builds on the Phase 5 title layout:
the "| J" tag and the glow are part of the title fitting, so they never push text off the card.)

**Deadline colours the whole card, not only the small badge** (on the map and in mini rows):

| Deadline | Card |
| --- | --- |
| Overdue | Red-tinted fill |
| Today | Amber-tinted fill |
| Within 2 days | Light gold tint |
| Later / none | Unchanged |

- Status stays readable on the border: dashed = locked, teal = done.
  Done cards are always teal (the deadline colour is dropped).
- Locked quests with a deadline keep the tint, slightly dimmed.
- The badge stays, for the exact date and time.

**Importance makes the title glow** (built, then removed for speed, see above):
- Critical: a strong red glow around the title, with an optional gentle pulse.
- High: a soft orange glow.
- Normal: plain.
- Low: slightly dimmed title.
- The small `!!` / `!!!` marks stay. They also help where colours are hard to tell apart.

**Jira flag and link:**
- New fields: `jira` (true/false) and `jira_url` (the task's web address, optional).
  The data file moves to format v5, and old files are upgraded automatically.
- A Jira quest shows **"Title | J"** on its card and in the mini window.
  The suffix is only displayed and never saved into the title, so switching the flag off removes it cleanly.
  **In the panel, the title box shows the plain name**; the Jira state lives in its own controls there.
- **Panel:** a **Jira task** checkbox with a **Jira link** field under it.
  The field is checked for a web address (http/https) and has an **Open** button.
- **Ctrl+click on "| J"** (on the map card or in the mini window) opens the link in your web browser.
  - If no link is set yet, it tells you so and lets you paste one.
  - The cursor turns into a pointing hand while Ctrl is held over "| J".
- **Setting it:**
  - the panel checkbox;
  - **Jira task** in the right-click menu (plus "Open Jira link" when a link is set);
  - the **J** key on the map.
- The filter box gets a **Jira tasks** filter.
- **Offline note:** the link opens in the work PC's normal browser, so it works as long as
  that PC can reach your Jira server. Questline itself never goes online.

**Tests:** card colour per deadline state, glow per importance level, the Jira flag and link
(toggle, display suffix, plain title in the panel, link check, Ctrl+click opening the right address
(checked without starting a real browser), filter, undo, migration from v4).

## Done: v0.9, Phase 7: Tidier panel and faster editing

Built as planned below, with these details:
- Panel: the waiting-name box and the Jira link row only show while their box is ticked.
  The Jira link is kept when the tick is removed; the waiting name is cleared as before
  (unticking means "input received"). "Move to chapter" left the panel (right-click has it).
- Complete + a square red trash button share the bottom row (the trash icon is drawn in code).
- Copy / cut / duplicate take the **side quests** of the copied quests along, since they hang
  under them; cut would otherwise delete them.
- Several selected: a separate panel ("N QUESTS SELECTED") shows mixed values as
  "mixed" / a half-ticked box; one click makes them all the same. Every bulk change is one undo step.
  Complete all works in dependency order, so a selected chain completes in one go; quests
  still locked by unselected ones are reported in the bottom bar.
- Alt-snap reaches 30 px per axis; Alt-snapped positions are kept exactly (no grid rounding).
- New `questline/layout.py` (snap, align, text-to-titles; no Qt) and `questline/icons.py`.
- Tests: `tests/test_editing.py` (27 tests, real mouse/keyboard events offscreen).

(Original plan:)

**First: a tidier quest panel (right side)** - low priority request, done first because the
multi-select panel below reuses the same layout:
- **Fields only when needed:** the "Waiting on (name / team)" box only shows while
  **Needs input from someone else** is ticked, and the Jira link box (with its Open button)
  only while **Jira task** is ticked. Ticking brings them back with what was typed before.
- **"Move to chapter" is removed from the panel.** The right-click menu already has it.
- **Complete and Delete side by side** at the bottom:
  - **Complete** on the left, about three times wider;
  - **Delete** on the right as a square button with only a **trash-can icon** (drawn with
    QPainter, so no image files or emoji font are needed), tooltip "Delete quest (Del)";
  - Delete uses the theme's red (`#ff6b6b`, the same red as overdue / Critical): red icon and
    border on the dark panel, filled red with a dark icon on hover.
- **Tests:** the boxes hide and show with their ticks, typed text survives hiding, Complete is
  left of and wider than Delete, Delete still asks before deleting and can be undone.

Then three features, all on the map, each undoable in one step.

**Copy, cut and paste quests (Ctrl+C / Ctrl+X / Ctrl+V, plus Ctrl+D to duplicate)**
- **What's copied:** the selected quest(s) with everything on them:
  - notes, tasks, category, deadline, importance and Jira data;
  - **links between the copied quests** (copying a chain gives a chain).
- **Pasting:**
  - Pastes go into the chapter you're looking at, at the mouse position, keeping the quests'
    layout relative to each other. Paste works across chapters.
  - Pasted copies start as **not done**, with their tasks unticked.
  - Links to quests that weren't copied are left out.
  - A side quest copied without its parent becomes a normal quest.
- **Windows clipboard:** Ctrl+C also puts the titles on the normal clipboard as text, so you
  can paste them into an email or Jira.
- **Pasting from outside:** text copied from elsewhere (e.g. a list of lines from an email)
  becomes one new quest per line.
- Not done while you're typing in a text box: Ctrl+C / Ctrl+V there keep working as normal text copy and paste.

**Select several quests and edit them together**
- **Selecting:**
  - **Ctrl+click** adds or removes a quest from the selection.
  - **Ctrl+drag on empty space** draws a selection box. A plain drag still pans the map.
  - **Ctrl+A** selects every quest in the chapter.
- **Panel:** when several are selected, it switches to **"N quests selected"**, which can:
  - set the category, deadline (or clear it), importance, Jira flag or waiting flag;
  - complete or reopen them;
  - (moving them to a chapter is in the right-click menu, like for one quest);
  - delete them.
- **Shortcuts:** right-click on any selected quest applies the menu choice to all of them,
  Space completes them all, and the D and 1–4 keys work on all of them.
- **Moving:** dragging one selected quest moves them all together.

**Alt-snap alignment while dragging**
- **Hold Alt while dragging** a quest to snap it to its nearest neighbours:
  - it lines up exactly with the closest card's column (vertical axis) and/or row
    (horizontal axis), if one is within about 30 px;
  - thin guide lines show which card it's lining up with.
- Without Alt it snaps to the normal 10 px grid, as now. It also works when dragging several selected quests.
- **Extra for selections** (right-click): **Align in a row**, **Align in a column** and
  **Space evenly**, for tidying a messy branch in one go.

**Tests:** copy/paste keeps internal links and drops outside ones, pasted quests are not done,
plain-text paste creates one quest per line, Ctrl+C in a text box doesn't copy quests,
bulk edits apply to all selected quests and undo in one step, selection box picks the right cards,
Alt-snap lands exactly on the neighbour's row/column within the threshold and not outside it.

## Done: v0.10, Phase 8: Reminders (format v6)

Built as planned below, with these details:
- **Data format v6:** `remind_at` per quest, plus a `reminded` list of reminders already shown.
  That list is saved in quests.json but is not part of undo, so undo/redo never shows a
  reminder twice. Old records are forgotten after 45 days. v5 files are upgraded automatically
  (the original is kept as `quests.json.v5.bak`).
- **Setting a reminder:** a "Remind me..." button under the deadline in the panel, right-click →
  Remind me (also for several selected quests), or the **R** key. Quick picks plus a date/time picker.
  Cards with a reminder coming show a small bell on the top edge.
- **Automatic reminders:** the morning a quest is due (09:00), 1 hour before a due time, and a
  daily list of overdue quests (09:00). If both "morning" and "1 hour before" apply, only the
  closer one is shown. These wait for working hours (08:00-18:00, Mon-Fri, all adjustable).
  Reminders you set yourself always come at their time.
- **When one comes:** a Windows notification from the tray icon, and the **Reminders window**
  (always on top, bottom-right, doesn't take the keyboard). Each row: Open, Done, Snooze
  (10 min / 1 hour / tomorrow or Monday morning / pick), dismiss. Rows stay until handled.
  A bell button in the top bar opens it and shows how many are waiting.
- **Tray:** closing the main window keeps Questline in the tray (a one-time hint says so);
  tray menu: Show, Mini window, Reminders, Reminder settings, Quit. Can be switched to "quit".
- **Settings dialog** (Reminders window → Settings, or the tray menu), saved in settings.json.
- **`start_questline.bat`** starts Questline with pythonw (no console); a shortcut to it in
  `shell:startup` starts it at log-in, if IT allows.
- Checked every 20 seconds and 1.5 s after start-up (reminders missed while closed show then).
- Tests: `tests/test_reminders.py` (17 tests: rules with fixed clocks, format, window, tray, settings).

(Original plan:)


Offline, without extra libraries: `QSystemTrayIcon.showMessage` (Windows notifications) plus a `QTimer`.

- Per-quest `remind_at` (`"YYYY-MM-DDTHH:MM"`), and optional automatic reminders based on the deadline:
  morning of the due day, X hours before `due_time`, and a daily "overdue" summary.
- **Tray icon:** closing the window can hide it to the tray so reminders keep working.
  The tray menu has Show / Mini window / Quit.
- **Snooze:** 10 min, 1 h, tomorrow 09:00. Fired reminders are recorded (`reminded`)
  so they don't repeat after a restart. Reminders missed while the app was closed are shown once at start-up.
- **Limitation:** reminders only fire while Questline is running.
  Optional: a `start_questline.bat` (using `pythonw`) placed in the Windows Startup folder,
  if the work PC's IT policy allows it.
- **Settings:** working hours (no reminders outside them), and a daily summary time.

## Done: v0.11, Phase 9: Dependencies across chapters and a tidier right-click menu

Built as planned below, with these details:
- **No data format change** (still v6): `deps` could already point to any quest.
- **Panel:** a WAITS FOR list (and BLOCKS when something waits for this quest) under the notes.
  Each line: ✓ done / ○ not yet, the title, and the chapter if it is another one. Click = go
  there, ✕ = remove the link. "+ Waits for..." opens the picker. Side quests show "Hangs under"
  as before (they never wait for anything).
- **Picker:** every main quest in every chapter (current chapter first), with a search box and
  its state (Open / Locked / Done). Already-linked quests and ones that would make a loop are
  greyed out with the reason in the tooltip. Ctrl/Shift+click picks several.
- **L** on the map opens the picker. With several selected: "All wait for...", and
  "Chain them left to right" (each waits for the one on its left).
- **Link badge** on cards linked to other chapters (a chain icon and the count, next to the
  bell). Tooltip lists them; clicking it jumps there (a small menu if several).
- **Moving quests to another chapter now keeps their links** (before, they were cut).
  A side quest moved without its parent becomes a main quest, as before.
- **Right-click menu regrouped** (asked for in this phase): one order for one or many quests:
  complete / reopen; then the settings as submenus whose titles show the current value
  (Deadline, Remind me, Importance, Category, **Mark as** = waiting / Jira); then structure
  (**Add quest**, **Links**, **Arrange** for several, Move to chapter); then Copy / Cut /
  Duplicate; then Delete. Shortcuts are shown right-aligned. Locked quests say so at the top.
  Single quest: up to 17 top-level entries before, 13 now (with Cut added).
- Tests: `tests/test_links.py` (20 tests).

(Original plan:)


Today a quest can only wait for quests in the same chapter (you draw the arrow on the map).
This lets any quest wait for any other quest, in any chapter (Inbox and Loose included).

- **The data already allows it:** `deps` holds quest ids, and "locked until done" is worked out
  across all quests. The loop check (`can_link`) also already looks across chapters. So this is
  mostly UI, with **no data format change**.
- **Panel: a "Waits for" section.** It lists what the selected quest waits for, each line showing
  the chapter, the title and a done/open mark, with ✕ to remove. Below it, a "Blocks" list shows
  the quests waiting for this one. Clicking a line jumps to that quest (switching chapter).
- **Adding one:** "+ Waits for..." in the panel or right-click → **Waits for...** opens a
  picker: all quests grouped by chapter, with a search box. Quests that would create a loop are
  greyed out. It also works on several selected quests at once.
- **Right-click → "Make others wait for this..."** for the opposite direction.
- **On the map:** a card waiting for a quest in another chapter shows a small link badge on its
  edge ("⛓ 1"), with the chapter and title in the tooltip. Clicking the badge jumps there.
  Arrows are still drawn only inside one chapter, so the map stays tidy.
- **Edge cases to handle:** deleting a quest that others in other chapters wait for (they are
  released, as today); moving a quest to another chapter keeps its links; copy/paste keeps links
  only within what was copied (as today); the chapter list and mini window show "locked" quests
  correctly; undo covers all of it.
- **Tests:** cross-chapter lock and unlock, loop refusal across chapters, delete and move cases.

## Done: v0.12, Phase 10: Everyday editing

Built as planned below, with these details:
- **No data format change** (still v6). Chapter order is the order of the chapter list in
  quests.json; task order was already a list.
- **Title box:** `questline/editors.py` `TitleEdit`, a wrapping box with the same small API as
  the old one-line box. Pasted line breaks become spaces.
- **Tasks:** `TaskList` paints each task as a box (open = slate blue, done = dim green with a
  green tick). The tick only reacts to the small box, so clicking the text just selects it.
  Drag starts after 6 px of movement; a drag never ticks. Right-click: Mark done, Rename,
  Move up / down, Delete. The moved or renamed task stays selected.
- **Chapters:** `ChapterList` (same drag code as tasks, `ReorderList`). Inbox and Loose quests
  can't be dragged and nothing can be dropped above Inbox or below Loose. Store:
  `move_chapter`, `rename_chapter`, `move_task`.
- **Fold:** `«` next to CHAPTERS, `»` on the strip, Ctrl+B; `chapters_folded` in settings.json.
- **Mini:** the "Hide waiting" tick sits beside the quick-add box (the header had no room); the
  header count adds "· N hidden". `mini_hide_waiting` in settings.json.
- Tests: `tests/test_phase10.py` (22 tests, real mouse drags and keys offscreen).

(Original plan:)


**Bigger title box in the panel** (the quest name at the top of the right-hand panel)
- Today it is a single line that only shows about 25 characters of a title at a time.
- It becomes a **wrapping box that grows to fit the title: up to 3 lines** (then it scrolls),
  so an average title is fully visible, about twice as much text as now or more. Same font,
  same place. Enter saves (no line breaks in titles), Esc undoes the typing, as now.
- **The map cards stay exactly as they are.** No data format change.

**Tasks (the checklist under a quest), in their own boxes**
- Each task is a **small rounded box** with its own colour (a slate-blue fill, different from
  the quest cards and the panel), the tick on the left and the text wrapping inside.
- **Done tasks turn green and dim:** a dark green box with muted green text, so open tasks stand out.
- **Rename:** double-click the text (or select and press F2), type, Enter saves, Esc cancels.
  Also right-click → Rename.
- **Reorder by press, hold and drag:** a thin line shows where it will land; release to drop.
  Also **Alt+Up / Alt+Down** and right-click → Move up / Move down, for quick nudges.
- Each change is one undo step. No format change for this part (tasks are already an ordered list).

**Chapters: rename and reorder**
- Renaming is already in the chapter right-click menu; it also gets **double-click** and **F2**.
- **Reorder by dragging** a chapter up or down the list (same press, hold and drag as tasks),
  plus right-click → Move up / Move down. Inbox stays at the top and Loose quests at the bottom.
  The order is saved and undoable.

**Fold away the chapter list** (requested earlier, not built yet)
- A small `«` button at the top of the CHAPTERS column folds it to a thin strip so the map gets the
  width; `»` on the strip brings it back. Also Ctrl+B. Remembered in settings.json. While folded,
  the current chapter's name stays visible in the top bar.

**Mini window: hide quests waiting for someone else**
- A **"Hide waiting"** tick in the mini window header. When ticked, quests marked
  "Needs input from someone else" leave the to-do list; the header then says
  "N to do · M waiting hidden" so they're not forgotten. Remembered in settings.json.

**Tests:** the title box grows with the title and saves on Enter / leaving it, task rename / drag / keys
and undo, task colours by state, chapter drag order with Inbox/Loose fixed, folding remembered,
the mini tick filters and counts correctly.

## Done: v0.13, Phase 11: Daily focus and arrival time (format v7)

Built as planned below. Notes from building it:
- New modules: `questline/focus.py` (time rules and the 30 messages, no Qt) and
  `questline/focus_ui.py` (the morning window and Focus settings).
- `quests.json` gets `focus` (part of undo) and `daily` (what was asked today, kept out of undo,
  like `reminded`).
- The morning window is not modal: you can look at the map while it is open. It stays on top.
- The day only rolls forward: if the PC clock goes back, today's list is kept.
- The undo history starts fresh at midnight, so Ctrl+Z never brings back yesterday's list.
- Focus settings: right-click the 🎯 Focus button.
- 19 new tests (202 in total).


Each morning Questline greets you, asks when you arrived, and asks which open quests you want
to get done today. Your picks show on a new **Focus** tab in the mini window.

- **When the morning window opens:**
  - **at 08:30** if Questline is running;
  - if you start Questline **later, but before 10:00**, right after start;
  - after 10:00 it does not pop up by itself; use the **🎯 Focus** button instead;
  - **once a day**: after you press Done (or Later), it doesn't come back that day.
- **A welcome line at the top,** picked at random from 20 short messages (list below), never
  the same one two days in a row.
- **Arrival time:** two buttons, **08:00** (the default, already selected) and
  **Other time…**. Other time opens a small time box (it starts at the current time,
  rounded to 5 minutes). The arrival time goes into the day log (Phase 12).
- **Weekends:** if Questline runs on a Saturday or Sunday, the morning window still opens,
  but with one of 10 weekend messages (list below) instead of the welcome line, and it asks
  for your arrival time straight away (no 08:00 default; the time box starts at the current
  time).
- **The picker:** a list of all open quests with a tick box each, grouped by chapter, with a
  filter box at the top so long lists stay quick to use. Tick what you want, then press
  **Done**. **Later** closes it without changes (the arrival time is still saved).
  - **Yesterday's unfinished focus quests are already ticked** (marked "from yesterday"), so
    they carry over unless you untick them.
  - Locked quests are not listed (changed after v0.13: you can't work on them today).
    Quests waiting on someone can be picked, but are marked so.
- **Focus tab in the mini window:** the mini window gets two tabs, **All | Focus**.
  - Focus shows only today's picks, in the order you picked them, with the same tick, drag
    and click-to-select as the All tab. A count like "Focus 2 / 5" shows progress.
  - Ticking a quest done anywhere (map, panel, mini) ticks it on the Focus tab too; it stays
    listed, ticked and dimmed, so you see what you got through.
  - The tab you were on is remembered.
- **🎯 Focus button in the top bar** opens the same window at any time, to add or remove
  quests or fix the arrival time during the day.
- **Midnight reset:** at 00:00 (or on the first start of a new day) the Focus tab is
  cleared. Its unfinished quests are kept aside as "yesterday's", to be pre-ticked in the
  next morning's picker.
- **Data:** the focus list and arrival time are saved in `quests.json`
  (`focus: {date, ids, arrived}`), so they survive a restart and Ctrl+Z works on picker
  changes. Format v7, upgraded automatically with a `.v6.bak` copy.
- **Settings:** question time (08:30), "ask until" time (10:00), default arrival (08:00), and
  a switch to turn the morning window off.
- **Tests:** the 08:30 and 10:00 rules (with a fake clock), weekday vs weekend, the arrival
  time buttons, the carry-over of unfinished picks, the midnight reset, the messages never
  repeating two days in a row, and the picker and tab filtering.

**Welcome messages (weekdays, 20):**
1. Good morning! Nice to see you.
2. Morning! Let's make today a good one.
3. Hello again. One step at a time today.
4. Good morning. Coffee first, then quests.
5. Welcome back! Your quests missed you.
6. Morning! Small steps still move you forward.
7. Good to see you. Let's pick today's focus.
8. Hello! A fresh day, a fresh start.
9. Good morning. You've got this.
10. Morning! Pick a few, finish a few.
11. Welcome in. Let's keep it simple today.
12. Good morning! Ready when you are.
13. Hi there. What matters most today?
14. Morning! Yesterday is done, today is new.
15. Good morning. Take a breath and begin.
16. Welcome back. Steady wins the day.
17. Morning! Let's clear a few quests.
18. Hello! Glad you're here.
19. Good morning. Keep it light, keep it moving.
20. Morning! One good choice at a time.

**Weekend messages (10):**
1. Working on a weekend? Respect. When did you get in?
2. Weekend shift! Hope it's a short one. What time did you arrive?
3. Quests don't sleep, but you should. When did you start?
4. A weekend visit! Don't forget to rest later. Arrival time?
5. The office is quiet today. When did you get here?
6. Weekend mode: on. What time did you come in?
7. Bonus day! When did you arrive?
8. Hope there's good coffee today. When did you get in?
9. Weekend hero spotted. What time did you start?
10. Let's keep it short so you can enjoy the weekend. Arrival time?

## Done: v0.14, Phase 12: End of day and overtime

Built as planned below. Notes from building it:
- New modules: `questline/endday.py` (time rules and the log book, no Qt) and
  `questline/endday_ui.py` (the finish window and End of day settings).
- No data format change: what was asked and answered today goes in `daily` in quests.json
  (kept out of undo, so Ctrl+Z never brings back or removes an answer). Files from v0.13
  open as they are.
- **The overtime buttons save at once** and close the window (your answer so far is
  logged). When it comes back, the overtime you picked is greyed out, the later one can still
  be picked, and **No overtime** clears it if you leave on time after all.
- **Save needs an answer** (one of the four), unless you picked overtime.
- Closing the window with ✕ counts as **Later** (asks again in 30 minutes).
- **The day's entry is written one last time at midnight** (or on the first start of a later
  day), so quests you close after answering are still listed. Unanswered days say
  "(no answer)". Days Questline never ran on get no entry.
- The on/off switch only stops the pop-ups and the "no answer" entries; 🌙 End day still
  works and still writes the log.
- If the log was edited by hand into something that isn't UTF-8, it is kept aside as
  `questline_log.broken-<date>.txt` and a new one is started (git-ignored too).
- Right-click 🌙 End day: answer now, open the day log in Notepad, or End of day settings.
- The top bar needs about 1,510 px of width now (it was about 1,410 px).
- 22 new tests (226 in total).

At the end of the day Questline asks how the day went and writes a short entry to a log file.
If you're staying late, it asks again later instead.

- **The finish window: "How was your day?"** pops up **at 16:00**. Pick one:
  😴 **Relaxing** · ☕ **Chill** · 🙂 **Medium** · 🔥 **High productive**.
  An optional one-line note can be added. **Save** writes the log entry; **Later** asks again
  in 30 minutes.
- **Overtime section** at the bottom of the finish window, with two buttons:
  - **I'll leave at 19:30**: the finish window comes back **at 18:45**;
  - **I'll leave at 21:00**: the finish window comes back **at 20:30**.
  - Your answer so far is saved (and logged) either way, so nothing is lost if you forget to
    answer later. When the window comes back you can change it, or pick the later overtime
    (from 19:30 to 21:00).
  - The overtime is written to the day log: "Overtime: until 19:30".
- If Questline wasn't running at a pop-up time, it asks when you next open it **that same
  evening**. A day that never got an answer is still logged at midnight, as "no answer".
- **🌙 End day button in the top bar,** next to 🎯 Focus: ends the day early. It opens the
  finish window right away, and the pop-ups are skipped for the rest of that day (unless you
  pick overtime in it).
- **The log book:** `questline_log.txt`, next to `quests.json`. Plain text, so it opens in
  Notepad, with one entry per day, newest at the bottom. For example:

  ```
  2026-12-01 (Tue)   ☕ Chill   Focus: 3 of 5 done
    Arrived 08:00   Overtime: until 19:30
    Note: lots of meetings
    Closed today:
      [focus] Update the mounting bracket drawing
      [focus] Order bolts
      [focus] Send drawing to review
              Reply to supplier about tolerances
  ```

  - **Goal** = how many quests were on the day's focus list. **Done** = how many of those were
    closed that day.
  - **Arrived** comes from the morning window (Phase 11). **Overtime** shows only on days you
    picked it.
  - **Closed today** lists every quest closed that day; focus ones are marked.
  - If you answer more than once in a day (End day, overtime, or you keep working), the entry
    is updated, not duplicated.
- **Personal data:** the log is git-ignored, like `quests.json`.
- **Settings:** question time (16:00), the two overtime options (19:30 → ask at 18:45,
  21:00 → ask at 20:30), and a switch to turn it off.
- **Tests:** the 16:00, overtime and End day rules (with a fake clock), the "same evening"
  catch-up, the goal and done counts, the arrival and overtime lines, and that the log entry
  is rewritten rather than appended twice.

## Done: v0.14.1, small fixes and tweaks after Phase 12 (requested 2026-11-30)

Built as planned below. Notes from building it:
- The top bar now needs about 1,310 px (it was about 1,510).
- The log entry's first line is now the date and the focus count; the answer moved to its
  own "Productivity:" line. Entries written by v0.14 are left as they were.
- Days answered with a v0.14 answer (e.g. Chill) still log correctly, as "☕ Chill (2 of 4)".
- Arabic lines are shown right-aligned; the meanings are in the lists below.
- 10 new tests in `tests/test_phase12_1.py` (236 in total).

A patch, not a phase: everything here is small and touches the parts built in Phases 11-12.
Decided with the owner (2026-11-30): 5 steps + feeling, the 🎯 keeps its count, one patch.

**1. Time box up arrow (bug).** Found: a time box can't go from 23 to 00, so after 23:00 the
up arrow does nothing (the morning window starts its box at the current time, so trying it in
the evening hits this). Every other arrow, in every time box, works.
- Fix: every time box rolls over (23 → 00 for hours, 55 → 00 for minutes), in all six
  places: morning window, Focus settings, End of day settings, Reminders settings, deadline and
  reminder picker.
- New test: clicks ▲ and ▼ on every time box, including at 23:xx.

**2. Top bar: less crowded.**
- **Undo and Redo buttons removed.** Ctrl+Z / Ctrl+Y (and the right-click menu, if it has
  them) keep working; the F1 help already lists the keys.
- **🎯 Focus and 🌙 End day become icon-only buttons**, with their full name in the tooltip.
  The target keeps its count (`🎯 2/5`; plain `🎯` when nothing is picked).
- Together this frees about 200 px: the window fits in about 1,310 px (was about 1,510).

**3. Log book: the day's productivity, clearly labelled.** The answer is already in the
entry (`☕ Chill`), but not labelled. It becomes, for example:

  ```
  2026-12-01 (Tue)   Focus: 3 of 5 done
    Productivity: ☕ Chill (2 of 4)
    Arrived 08:00   Overtime: until 19:30
  ```

  (The "2 of 4" changes if the scale changes, see 4.)

**4. Better day answers.** Today's four mix "how tired" with "how much got done", so they
are split in two:
- **Productivity, 5 steps** (pick one): 😴 Very slow · ☕ Light · 🙂 Steady · 💪 Productive ·
  🔥 Very productive. A normal day sits in the middle;
- **How do you feel?** (optional, click again to clear): 😤 Stressed · 😩 Tired · 😐 Okay ·
  😊 Good, logged as "Feeling: 😩 Tired". (v0.14.3: order flipped, so both rows go from worst
  on the left to best on the right.)
- Old log entries stay as written; days answered with an old option still read correctly.

**5. Greetings in Arabic.**
- **Morning window (weekdays):** added to the 20 welcome messages, written in Arabic:
  - السلام عليكم  (As-salamu alaykum)
  - صباح الخير  (Good morning)
  - (v0.14.1 also had صباح النور, أهلاً وسهلاً and بالتوفيق اليوم; removed in v0.14.2.)
  - **v0.14.2:** plus "As-salāmu ʿalaykum" in Latin letters. So 23 messages: 20 English,
    2 Arabic, 1 Latin. The 5 Arabic farewell lines of the finish window are unchanged.
- **Finish window:** a new line under "How was your day?", picked at random like the morning
  one (same all day, never the same two days in a row). 10 English + 5 Arabic:
  - يعطيك العافية  (May God give you strength: said to someone finishing work)
  - مع السلامة  (Goodbye)
  - إلى اللقاء  (See you)
  - تصبح على خير  (Good night)
  - في أمان الله  (Go in God's safety)
  - English, e.g. "Well done today.", "See you tomorrow!", "The quests will wait. Go rest."
- Arabic uses the Segoe UI font that Windows already has: works offline, nothing to install.
  It is shown right-to-left, as Arabic should be.

**Size:** no effect on speed or file size; no data format change.
**Tests:** time box arrows (all boxes, 23:xx), top bar without Undo/Redo, the log line,
the new answer set (old answers still logged), message pools and no repeats.

**Small fixes after v0.14.1:**
- v0.14.2: Arabic morning greetings cut to 2, plus "As-salāmu ʿalaykum".
- v0.14.3: feelings run 😤 Stressed → 😊 Good, left to right.
- v0.14.4 (bug, found on the offline PC): the finish window popped up during the day.
  Opening 🌙 early and pressing Later (or ✕) asked again 30 minutes later, e.g. at 10:30,
  and every half hour after. Now Later never asks earlier than planned (16:00 or the
  overtime time), and closing it after the day was answered doesn't bring it back.

## Done: v0.15, Phase 13: Open quests report for your supervisor, as an Excel file

Built as planned below, plus the supervisor's columns (requested while building). Notes:
- **Written with openpyxl** (agreed 2026-12; the work PC has Excel, and the library is
  installed there by hand, see README.md "Installing openpyxl"). Questline still starts
  without it; only the export then says it needs openpyxl.
- New modules: `questline/report.py` (the numbers and the workbook, no Qt) and
  `questline/report_ui.py` (the export window).
- **For the supervisor (Open quests sheet):** a yellow **"Supervisor's priority ✎"** column
  next to Importance (a list: Low / Normal / High / Critical), a yellow **"Supervisor's
  comments ✎"** column at the end, and 10 empty yellow rows at the bottom for new quests.
  - Everything else is locked (Excel's sheet protection, **no password**: it stops accidental
    changes; anyone who really wants can still unprotect it from Excel's Review tab).
  - The filter arrows keep working; sorting doesn't (Excel can't sort locked cells).
  - It explains itself: a "How to use this file" box on the Summary, a one-line hint above
    the table, and a tip that pops up when she clicks a yellow cell.
  - Her changes stay in the file only; Questline doesn't read them back (could be a later
    idea: import her priorities and comments).
  - **It asks her to tell you** when she changes or adds something ("Please tell <your
    name>…, because nobody is notified automatically"): in bold in the "How to use" box, on
    the hint line above the table, and in the tip on every yellow cell.
- The file opens on the "Open quests" sheet. It is A4, landscape, one page wide.
- Saving never leaves a half-written file: it is written next to it first, then swapped in.
- Checked in LibreOffice here (this PC has no Excel); **to confirm in Excel at work.**
- 19 new tests in `tests/test_phase13.py` (254 in total).

(Plan, as agreed before building:)

Requested 2026-12. One click saves your open quests as a good-looking Excel file
(`.xlsx`) that your supervisor can open on her own computer, without you or Questline.
**The format is decided first** (sample file + questions), then it is built.

- **Why Excel:** she can open it anywhere (Excel, also on a phone or in a browser), and sort
  and filter it herself. Other formats considered: PDF looks fixed and tidy but can't be
  sorted; a web page (HTML) may be blocked by e-mail filters. A PDF version could be added
  later as a second choice if wanted.
- **How it is made:** an `.xlsx` file is a zip of small XML files, so Questline writes it
  with Python's own `zipfile` (the work PC has no Excel library and no pip). New module
  `questline/report.py` (no Qt), plus a small save dialog.
- **Cost:** none while you work: the file is only built when you ask, in well under a
  second for a few hundred quests. No data format change.
- **Format (proposal, to be confirmed with the sample file):**
  - **Sheet 1 "Summary":** title, date, your name; key numbers (open, overdue, due this
    week, waiting on others, done in the last 30 days); one row per chapter (project) with
    the same counts and a progress %.
  - **Sheet 2 "Open quests":** one row per open quest, grouped by chapter, most urgent first.
    Columns: Chapter · Quest · Category · Importance · Deadline · Days left · Status (ready /
    blocked / waiting for someone) · Tasks done · Jira (a link). **No notes column.**
  - **Look:** dark header row with filter arrows, header stays visible when scrolling,
    zebra rows, wrapped long titles, deadline colours like in Questline (red overdue,
    amber soon), category colours as small tags.
  - **Printing:** landscape, fits one page wide, the header repeats on every page, page
    numbers in the footer.
  - **Sheet 3 "Done (30 days)":** what you closed in the last 30 days, newest first.
- **Decided with the owner (2026-12):**
  - A sample file with made-up quests was made (`demo/`, not committed) and approved in shape.
  - **Notes are left out**, so private remarks never reach the supervisor.
  - **All three sheets.**
  - **Chapters are picked when saving:** a small window lists the chapters with tick boxes
    (all ticked at first; Inbox and Loose quests too), plus your name for the title (typed
    once, remembered in settings.json). The file name defaults to
    `Open quests YYYY-MM-DD.xlsx`; "Open the file now" afterwards.
  - **Export folder you choose (added 2026-12):** the window shows the folder the file goes
    to, with a **Change folder…** button (the normal Windows folder picker). The folder is
    remembered in settings.json, so next time it is already set. The first time it is your
    Documents folder.
    - If the folder no longer exists (a USB stick or network drive that isn't plugged in),
      Questline says so and asks for another folder; it never saves somewhere unexpected.
    - If a file with the same name is already there (exporting twice a day), it asks before
      replacing it.
    - After saving: **Open the file** or **Open the folder**.
  - **Opens with Ctrl+E and from the tray icon's menu**; no new top bar button.
  - **Your name and the date on every sheet (added 2026-12):** top right of each sheet
    ("Your Name · Tuesday 01 December 2026"), and in the printed page header.
  - **Export at the end of the day (added 2026-12):** the finish window ("How was your
    day?") gets a tick **"Also save the Excel report"**. When it is ticked, Save also writes
    the report, so you don't have to remember to export it yourself.
    - Same folder and same chapters as your last export from Ctrl+E (both remembered).
    - The tick is remembered too: tick it once and it stays on every day.
    - It replaces that day's file without asking (it's the same day's report, just newer),
      so answering again later (overtime) keeps one up-to-date file per day.
    - If the folder isn't there (USB stick or network drive not plugged in), the day is
      still saved; a message says the report couldn't be written and where to fix it.
    - If you never exported with Ctrl+E yet, the first time it asks for the folder once.
    - Not done by itself at midnight for unanswered days: only when you press Save.
  - Confirmed 2026-12-03: openpyxl is installed on the work PC and the report looks right in real Excel.
- **Tests:** the file opens as a valid workbook, every open quest is in it once, dates and
  colours are right, Turkish and Arabic characters survive, an empty list still works.

## Done: v0.16, Phase 14: Program icon, names for every part (name kept)

Requested 2026-12. Planned with the owner on 2026-12-03.

**Owner's choices (2026-12-04):** keep today's icon (amber square with a tick), but make the
taskbar show it instead of Python's; keep the name "Questline"; the part names below are
approved as proposed.

### 14.0 Two small additions first (requested 2026-12-04)

- **Excel report: how many quests are available.** Next to "Open quests", the Summary sheet
  gets an **"Available now"** box (open quests not blocked by other unfinished quests; waiting
  ones count too, they are shown in their own box) and an **"Available"** column in the
  "By chapter" table.
- **End-of-day window: your own leave time.** Next to "I'll leave at 19:30" and "... 21:00",
  an **"Other time…"** button shows a time box and a **"Leave then"** button. Like the other two,
  the window comes back 45 minutes before that time (if that's still ahead), and the day log
  shows "Overtime: until HH:MM".

### 14.1 Program icon (chosen: keep today's)

Drawn in code with QPainter (no image files), in the app's own colours. Used for the window,
the taskbar, the tray, and later the .exe (Phase 23 can save the same drawing as a .ico).
All were tried at 128, 64, 48, 32, 24 and 16 pixels, on a dark and a light taskbar.

| Design | What it shows |
| --- | --- |
| **A · Quest chain** | Three stops on a line: done (teal), now (amber), next (open ring). |
| **B · Goal flag** | An amber flag at the end of a dotted path. |
| **C · Two cards** | A done card with an arrow to the next card, like the map. No tile behind it. |
| **D · Quest marker** | An amber waypoint diamond with a tick, on a dark tile. |
| **E · Rising steps** | Three steps (two done, one now) climbing to a star. |
| *(keep)* | Today's icon: an amber square with a tick. |

Also in this step: **the taskbar shows Questline's own icon, not Python's.** Today Windows
groups the window under python / pythonw and shows their icon. One standard-library call
(`ctypes`, Windows only, skipped elsewhere) gives Questline its own taskbar entry.
Check on the work PC that it also works when started with `start_questline.bat`.

### 14.2 A name for every part (names approved)

The labelled pictures (main window, map and cards, quest panel, mini window, and 6 pop-up
windows) give each part a short name. The full list is in **"Parts of the window"** below.
Once the names are approved:
- **F1 help gets a "Parts" page** with a labelled picture. The picture is drawn live from the
  real window when the page opens (numbered badges on top of a screenshot), so it never goes
  out of date and needs no image file. Nothing is drawn until you open it.
- **Tooltips start with the part's name**, e.g. "Focus button: pick today's focus quests...".
- **The same names in the code:** one list in a new small module `questline/parts.py`
  (name, short description, where it is). Help, tooltips and tests all read from it.
- **This roadmap** keeps the list below, so a fix can say exactly where: "the Row deadline in
  the mini window", "the Status line on the card".

### 14.3 Maybe a new name (chosen: keep "Questline"; nothing to change)

| Name | Why |
| --- | --- |
| **Questline** (today) | Quests on a line that unlock each other; you already know it. |
| **Questboard** | The map is a board of quests; plain and easy to say. |
| **Questlog** | Like a game's quest log, and there is a day log book too. |
| **Waypoint** | Each quest is a stop on the way; fits icon D. |
| **Stepwise** | Steps that unlock the next step; sounds calm and professional on the report. |
| **Trailmap** | A map of the trail of your work; fits icon B. |
| **Unlocked** | The heart of the app: finishing one quest unlocks the next. |
| **Taskway** | Plain "tasks + way"; says what it is to someone who never saw it. |

**What a rename changes** (one name constant, `APP_NAME` in `config.py`, used everywhere):
- The **window titles**, the **top bar**, the **tray** tooltip and menu, notifications, the
  **F1 help** title, the start-up messages.
- The **Excel report**: "from Questline" in the header and the file's author. The supervisor
  sees this name.
- **README** and the comments at the top of `quest_tracker.py` and `start_questline.bat`.

**What stays the same, so nothing is lost:**
- Your data files keep their names and place: `quests.json` (and its `.bak` copies),
  `settings.json`, `questline_log.txt`, the `archive/` folder. They are read exactly as now.
- The code folder `questline/` and `quest_tracker.py` keep their names, so `start_questline.bat`
  and any shortcut you made still work. (Renaming them is possible later, but gains nothing.)
- The GitHub repository stays `task-manager`.

### What was built (2026-12-04)

- `questline/parts.py`: the list of part names. `questline/parts_ui.py`: puts the names on the
  widgets (tooltip first line, accessible name) and draws the Parts page pictures.
- **F1 help** has two tabs: "Shortcuts & controls" and **"Parts"** (main window, a card on
  the map, the quest panel and the mini window, labelled live; then the pop-up windows, the
  menus and the tray as lists). Open the mini window and select a quest first to see all four
  pictures.
- **Tooltips** start with the part's name on their own line (map, panel and top bar areas
  have none, so they don't pop up over the cards).
- **Pop-up window titles** use the names: "Questline - Morning window", "... End-of-day window",
  "... Report window", "... Reminders window", "Deadline picker", "Reminder picker",
  "Waits-for picker".
- **Taskbar:** Questline gets its own taskbar entry and icon (`app.use_own_taskbar_icon`).
  ❓ Still to confirm on the work PC, both from cmd and from `start_questline.bat`.

### Checks

- Tests (`tests/test_phase14.py`, 10 tests; 265 in all, passing): "Available now" counts
  and the Summary sheet; your own leave time (asks again 45 minutes before); the icon and the
  taskbar call; every part in `parts.py` is on a widget with its name; tooltips that change
  keep the name; the Parts page draws its four pictures; window titles.
- Speed (`tools/size_check.py`, 2,000 quests): all OK, same as before. Nothing new on the
  save / undo / redraw path; the Parts pictures are drawn only when that page is opened.
- The Summary sheet was checked in LibreOffice; please also look at it in real Excel.

### Parts of the window (approved 2026-12-04)

**Main window**
| # | Name | What it is |
| --- | --- | --- |
| 1 | Top bar | The strip across the top with the buttons. |
| 2 | Program name | "Questline", top left. |
| 3 | Chapter name | "Chapter: ...", which chapter the map shows. |
| 4 | Highlight box | "All quests": highlights matching quests, the rest fade. |
| 5 | Overall progress | "Overall 16%" and its bar: all chapters together. |
| 6 | Quick add button | Ctrl+N: an idea straight into the Inbox. |
| 7 | New quest button | "+ New quest". |
| 8 | Focus button | 🎯 Opens the Morning window. |
| 9 | End day button | 🌙 Opens the End-of-day window. |
| 10 | Mini button | Ctrl+M: shows / hides the Mini window. |
| 11 | Calm button | Turns the card animations off. |
| 12 | Bell button | Opens the Reminders window; shows how many wait. |
| 13 | Help button | "?" / F1: the Help window. |
| 14 | Chapter list | Left side. Ctrl+B folds it away. |
| 15 | Chapter row | One chapter: name, progress bar, "1 of 8 done · 1 overdue". |
| 16 | Fold button | « folds the chapter list, » brings it back. |
| 17 | + Chapter button | New chapter, or one from a template. |
| 18 | Quest map | The middle: quest cards joined by arrows. |
| 19 | Quest panel | Right side: the selected quest's details. |
| - | Message line | The short message that shows at the very bottom for a few seconds. |
| 21 | Calendar button | 📅 / Ctrl+K: the quests by date instead of the map (added in Phase 19). |

**Quest map and cards**
| # | Name | What it is |
| --- | --- | --- |
| 1 | Quest card | One quest on the map. |
| 2 | Card title | Up to 3 lines; the font shrinks to fit. |
| 3 | Category stripe | Coloured edge on the left: the category. |
| 4 | Status line | Bottom row: importance · status · category. |
| 5 | Importance mark | !! high, !!! critical, "low". |
| 6 | Task count | Tasks done / all tasks (1/3). |
| 7 | Jira tag | "\| J" after the title. |
| 8 | Deadline badge | The pill on the top edge: Today, Tomorrow, "2 days late". |
| 9 | Card bell | A reminder is set. |
| 10 | Link badge | Linked to a quest in another chapter. |
| 11 | Arrow | Main chain: the next quest waits for this one. |
| 12 | Side line | Dotted line down to a side quest. |
| 13 | Side quest card | Optional extra under its parent. |
| 14 | Locked card | Dashed: waits for unfinished quests. |
| 15 | Waiting card | Blue, with a clock: needs input from someone else. |
| 16 | Done card | Teal. |
| 17 | Overdue card | Red tint (amber = today, gold = soon). |
| 18 | Dots | Appear when you point at a card; drag them to link quests. |

**Quest panel**
| # | Name | What it is |
| --- | --- | --- |
| 1 | Status tag | AVAILABLE, LOCKED, DONE, WAITING... |
| 2 | Title box | The quest's name. |
| 3 | Deadline button | D on the map. |
| 4 | Importance box | Low / Normal / High / Critical. |
| 5 | Reminder button | R on the map. |
| 6 | Category box | |
| 7 | Waiting tick | "Needs input from someone else", with a Who box under it. |
| 8 | Jira tick | |
| 9 | Jira link box | The Jira web address. |
| 10 | Open button | Opens the Jira link. |
| 11 | Notes box | Goal / Done when. |
| 12 | Waits-for list | Quests this one waits for. |
| 13 | Waits for... button | L on the map. |
| 14 | Blocks list | Quests that wait for this one. |
| 15 | Task list | Each task in its own box. |
| 16 | Add-task box | |
| 17 | Complete button | |
| 18 | Delete button | The red bin. |
| 19 | Group panel | Replaces the quest panel when several quests are selected. |

**Mini window**
| # | Name | What it is |
| --- | --- | --- |
| 1 | Mini title bar | "Next quests"; drag to move. |
| 2 | Quest count | "6 to do · 1 overdue". |
| 3 | Main button | Brings back the main window. |
| 4 | Hide button | × hides the mini window. |
| 5 | All tab | Every quest you can do now. |
| 6 | Focus tab | Only today's focus quests. |
| 7 | Mini quick add | Type and Enter: goes to the Inbox. |
| 8 | Hide-waiting tick | |
| 9 | Quest row | One quest in the list. |
| 10 | Row tick | Completes the quest. |
| 11 | Row deadline | |
| 12 | Done today | The folding list of quests closed today. |
| 13 | Page arrows | ‹ › when the list is longer than a page. |

**Calendar** (Phase 19)
| # | Name | What it is |
| --- | --- | --- |
| 1 | Calendar arrows | ◀ ▶ earlier / later; Today goes back to today. |
| 2 | Calendar title | The month or week shown. |
| 3 | All-chapters tick | Every chapter's quests, not just this one. |
| 4 | Month / Week buttons | |
| 5 | Back-to-map button | Esc or Ctrl+K. |
| 6 | Calendar days | One square per day; today has an amber edge. |
| 7 | Quest chip | One quest on its day; drag it to move the deadline. |
| 8 | No-deadline list | Open quests without a deadline; drag them onto a day. |

**Pop-up windows**
| Window | How it opens | Its parts |
| --- | --- | --- |
| Morning window | 🎯, or by itself in the morning | Greeting, Arrival time, Focus filter box, Focus picker, Picked count, Later / Done buttons |
| End-of-day window | 🌙, or by itself at 16:00 | Question, Productivity buttons, Feeling buttons, Day note, Overtime buttons, Excel tick, Save button |
| Report window | Ctrl+E, or the tray menu | Your name box, Chapter picker, Folder button, File name line, Save report button |
| Deadline picker | D, or the Deadline button | Quick days, Calendar, Time tick and time box, Quick times, Remove deadline, Set deadline |
| Reminder picker | R, or the Reminder button | Looks like the Deadline picker |
| Reminders window | Bell button, or by itself | Reminder row, Open / Done / Snooze, Dismiss (×), Reminder settings button, Dismiss all |
| Waits-for picker | L, or "+ Waits for..." | Search box, Quest picker list, Add link button |
| Quick add box | Ctrl+N, or the Quick add button | One line: "What popped up?" |
| Help window | F1, or "?" | (gets the new Parts page) |
| Settings windows | Right-click 🎯 / 🌙, or Settings... in the Reminders window | Focus settings, End-of-day settings, Reminder settings |

**Menus and the tray** (names only): Quest menu (right-click a card), Group menu (right-click
one of several selected cards), Map menu (right-click empty map), Arrow menu (right-click an
arrow), Chapter menu (right-click a chapter row), + Chapter menu, Focus menu (right-click 🎯),
End-day menu (right-click 🌙), Mini menu (right-click the mini window), Tray icon and Tray menu.

## Done: v0.17: Comfort (Phase 15)

- A "Zoom to fit" command (the logic already exists for templates), and search (Ctrl+F).
- More keyboard shortcuts (Enter = next quest, F2 = rename the selected quest).
- Redraw only what changed instead of rebuilding the whole map on every change.
  This matters more once chapters get big.
- A one-click "Export backup" (a dated copy of quests.json).
- **Split `window.py`** (about 2,250 lines) by area: quest panel, chapter list, map handling,
  menus. It goes here because the redraw work touches the same code. The behaviour stays the
  same, and all tests must pass before and after.

**Chosen 2026-12-04:**
- **Enter on the map = add a next quest:** a new quest to the right of the selected one, waiting
  for it, with its name ready to type. **F2** renames the selected quest.
- **Search (Ctrl+F):** looks in every chapter (title, notes and tasks) and shows a jump list.
  Enter or a click jumps to the quest (switching chapter if needed).
- **Export backup:** saves a dated copy (`quests_backup_YYYY-MM-DD_HHMM.json`) into a folder you
  choose the first time; the folder is remembered. Ctrl+Shift+S, the empty-map right-click
  menu (also "Change backup folder...") and the tray menu, not a new top-bar button (the bar
  is nearly full).
- **Zoom to fit:** a shortcut (Ctrl+0) and in the empty-map right-click menu.

**What was built:**
- The map keeps the cards that did not change and rebuilds only changed, new or removed ones.
  Measured on 2,000 quests: redrawing after one card changed takes 17 ms instead of 41 ms for
  all cards; one whole change (save + undo + redraw) 234 ms, under the 300 ms limit.
- `window.py` (about 2,250 lines) split into six files by area, with no behaviour change.
- Fixed in passing: a Reminders window that opened by itself could take the keyboard away
  from what you were typing, and a late start-up reminder check could run after closing.
- Search finds quests where every typed word appears (title, notes or tasks, any case). Open
  quests come first, title hits before notes / task hits. A result shows its chapter and, for
  notes / task hits, the piece of text that matched.
- **Still to check on the work PC:** the shortcuts (Enter, F2, Ctrl+F, Ctrl+0,
  Ctrl+Shift+S) and that the backup folder picker opens.

## Done: v0.18: Cancel a quest, and task dates (format v8, Phase 16)

Some quests stop mattering: the project changed, someone else did it, it was dropped.
Today the only choices are "done" (not true) or delete (the history is lost).
A **cancelled** quest is kept, but it is out of the way.

**Approved 2026-12-06:**
- **How:** right-click a quest → **Cancel quest...** (also on several selected quests). A small
  box asks **why** (optional, one line, e.g. "Customer dropped the variant"). Ctrl+Z undoes it.
- **On the map:** the card turns grey, its title is struck through, and a small **Cancelled**
  label sits on it. The highlight box gets a **Cancelled** choice to find them.
- **Bring it back:** right-click → **Restore quest**. It returns as open, as it was.
- **Out of the way everywhere else:**
  - not in the Mini window, the Morning window's focus picker or the focus list;
  - never "overdue"; its reminder is switched off;
  - not counted in progress ("3 of 8 done" leaves it out), so cancelling doesn't lower your %.
  - Search still finds it, marked "cancelled".
- **Day log:** "Cancelled: <title> (<why>)".
- **Excel report:** not in the open quests. The Summary gets a "Cancelled (30 days)" count.
- **Data format v8:** each quest gets `cancelled` (the date, empty = not cancelled) and
  `cancel_note`. Your file is upgraded automatically, with a `.v7.bak` copy as before.
  (Milestones move to format v9.)
- **Cost:** small. No slowdown: one extra check per card.

- **Quests that wait for a cancelled one unlock** (what they waited for is no longer coming).
- **Side quests of a cancelled quest are cancelled with it**; Restore brings them back too.

**Task dates (added 2026-12-06, same format change):** today Questline remembers when a *quest*
was created and closed, but not a *task*. Each task gets `added` (date and time it was added)
and `done_at` (when it was ticked; cleared again when unticked). Tasks that already exist get
empty dates, so the task numbers in Phase 18 count from the upgrade day on. It goes in this
phase so the dates start being collected as early as possible.
- Shown as a tooltip on the task row ("Added 3 Dec, ticked 5 Dec 14:20").
- Copy, paste, duplicate and templates give the new tasks today's date, not ticked.

**What was built (2026-12-07):**
- Everything in the list above. Also: Space on a cancelled quest only says how to restore it;
  the quest panel's big button becomes **Restore quest**; the panel's top line shows
  "CANCELLED 07.12 · why" (full reason in its tooltip); links to a cancelled quest show ✗.
- A cancelled card keeps a grey outline even for side quests, and its category stripe is dimmed.
  The arrow leaving it is a faint dotted line (it no longer blocks anything).
- The day log lists a quest before its side quests under "Cancelled today".
- The Excel Summary's new "Cancelled, last 30 days" box is column H, next to "Done".
- F1 help: "Right-click → Cancel quest..." in the Map section; Parts page: "Cancelled card".
- Speed (2,000 quests): one whole change 242 ms, under the 300 ms limit.
- **Still to check on the work PC:** the upgrade of your real quests file (a `.v7.bak` copy is
  made first), and the new Summary box in real Excel.

## Done: v0.19: Tall layout for a vertical monitor (Phase 17)

The owner wants to use Questline on a 1920x1080 monitor turned on its side (1080 wide,
1920 tall). Measured today at that size: **the window can't get narrower than 1,285 px**
(the top bar's buttons force it), so it doesn't fit at all; and with the chapter list and the
quest panel at the sides, the map gets only about 60% of the width while the panel leaves half
its height empty.

**Proposal (to confirm before building):**
- **Top and bottom instead of left and right:**
  - the **top bar wraps onto two rows**, so the window fits down to about 800 px wide;
  - the **chapter list becomes one row of chapter buttons** under the top bar (name, a thin
    progress bar, overdue count), scrolling sideways when there are many; right-click, drag to
    reorder and "+ Chapter" still work;
  - the **quest panel moves to the bottom**, about 300 px high, in three columns side by side:
    details (name, deadline, importance, reminder, category, flags, notes) | waits for / blocks
    | tasks, with the Complete and Delete buttons. Drag its top edge to make it taller or
    shorter (remembered). The Group panel (several selected) gets the same treatment;
  - the **map gets the full width** and everything in between.
- **How it switches: Automatic** (default): taller than wide = top and bottom, wider than tall =
  today's layout. Dragging the window to the other monitor switches it. A choice to fix it to
  **Side by side** or **Top and bottom**: right-click the empty map → Layout, saved in
  settings.json.
- Nothing else changes: same widgets, same shortcuts, same data (no format change). The F1
  Parts pictures show whichever layout is in use.
- **Cost:** medium, mostly in `window.py` / `window_panel.py` / `window_chapters.py` (moving
  the same widgets into another arrangement). No slowdown.
- **Lighter options considered:** folding both side areas away (loses the quest panel, and the
  top bar still doesn't fit); letting you drag the panels anywhere (flexible but fiddly, and the
  panel would still need rearranging at the bottom).

**What was built (2026-12-09):**
- Everything in the proposal. At 1080 wide the window can now go down to about 720 px wide
  (it was 1,285).
- **Automatic** also looks at the monitor: on a monitor that is taller than wide it is always
  top and bottom, even if the window itself is a bit wider than tall. Switching only happens
  once the window is clearly taller or wider (5%), so it doesn't flicker near square.
- When the window switches to top and bottom and is wider than the screen, it is brought back
  inside the screen.
- The chapter row: buttons a little narrower (five fit at 1080 px); dragging shows a standing
  blue line between two buttons. Folding (Ctrl+B) leaves a thin "▾ Chapters" row.
- The quest panel at the bottom starts at 360 px high (or never smaller than it needs); its
  height is remembered after you drag its top edge.
- F1: "Right-click empty map → Layout" in the Map section. On the Parts page, the numbered
  badges move beside a button when the spot under it is taken.
- New file `questline/window_layout.py` (the switch and both arrangements). No data format
  change. Speed (2,000 quests): one whole change 245 ms, unchanged.
- **Still to check on the work PC:** turn the monitor, drag the window onto it, and see that
  it switches by itself.

## Done: v0.20: Day numbers in the day log and the Excel report (Phase 18)

How much came in and how much got finished each day.
- **Day log** (end of day): one more line, e.g.
  `Opened today: 3 quests, 5 tasks.  Closed today: 2 quests, 7 tasks.  Cancelled: 1 quest.`
- **Excel report:** a small "Today" box on the Summary sheet with the same numbers, and the same
  for the last 7 days next to it, so a supervisor sees the trend.
- Counted once when the log is written or the report is saved (never on every click), so
  nothing gets slower.
- Uses the quest dates that already exist and the task dates from Phase 16.

**What was built (2026-12-09):**
- **Day log:** a "Numbers today:" line above "Closed today", e.g.
  `Numbers today: opened 3 quests, 5 tasks · closed 2 quests, 7 tasks · cancelled 1 quest`
  (the cancelled part only when something was cancelled).
- **Excel Summary:** a "Day numbers" box under "By chapter": Quests and Tasks rows, with
  Opened / Closed / Cancelled for Today and for the Last 7 days (today and the 6 days before).
  Tasks can't be cancelled, so that cell shows "–". Chapters left out of the report are left
  out of these numbers too.
- "Closed" for tasks = ticked. Side quests count as quests. Deleted quests and tasks are gone,
  so they aren't counted; tasks from before v0.18 have no dates and aren't counted either.
- New file `questline/daycount.py` (the counting, no Qt). Nothing runs on clicks, so no slowdown.
- **Still to check on the work PC:** the new box in real Excel.

## Done: v0.21: Calendar view (Phase 19)

A second way to look at the same quests, by date instead of by dependency.

- **Opening it:** a **Map | Calendar** switch in the top bar (and a shortcut).
- **Month view and week view.** Each day shows its quests as small chips, coloured by deadline
  state and marked by importance, like the cards.
- **Drag a chip to another day** to move its deadline. Ctrl+Z undoes it, like everything else.
- **Click a chip** to select it and show its details in the panel. Double-click jumps to it on the map.
- **Today** is highlighted. A side list shows **quests without a deadline**, which you can drag onto a day to give them one.
- **Done today** quests appear ticked on today's date. The same chapter and category filters work here too.
- No data format change: it only uses the existing `due` / `due_time` / `done_at` fields.

**What was built (2026-12-09):**
- **Opening it:** a 📅 button next to 🌙, Ctrl+K, or right-click the empty map → Calendar.
  Esc, Ctrl+K or "Back to map" go back. The calendar takes the map's place; the chapter list
  and the quest panel stay (side by side and tall layout).
- **Bar:** ◀ Today ▶ (also Page Up / Home / Page Down), the month or week, an
  **All chapters** tick, **Month / Week** buttons. Month / Week and the tick are remembered
  (settings.json).
- **Chips:** coloured like the deadline badges (red late, amber today, gold soon, grey later),
  `!!` / `!!!` in front, the time if there is one, the category colour on the left edge.
  Done quests sit ticked and teal on the day they were finished (every day, not only today).
  Cancelled quests are left out. Week view has two lines per chip (time · chapter, then the
  title). A busy day in Month view shows "+3 more"; clicking it opens that week.
- **Drag a chip to another day:** the deadline moves, the time stays, Ctrl+Z undoes it.
  Done quests can't be dragged. **No-deadline list** on the right: drag a quest from it onto a
  day, or drag a chip onto it to remove the deadline.
- **Click** selects (panel shows it; Space, D and Delete work as on the map), **double-click**
  shows it on the map, **right-click** gives the quest menu. With All chapters, clicking a
  quest from another chapter switches the chapter list to it.
- The Highlight box fades non-matching chips, as on the map.
- F1: a Calendar section, Ctrl+K; Parts page: a Calendar picture (when it is open), and the
  Calendar button as part 21 of the main window (so the approved numbers didn't move).
- New files `questline/calview.py` (dates, no Qt), `calview_ui.py` (the calendar),
  `window_calendar.py` (wiring). No data format change.
- **Small fix (2026-12-09, after v0.21):** in the No-deadline list, the chapter name has its own
  smaller grey line under the title (All chapters), and a thin line separates the quests.
- **Speed:** nothing is worked out while the map shows. On 2,000 quests: one chapter 3 ms,
  All chapters 78 ms per refresh (only while the calendar shows). Size check: one change
  255 ms, unchanged.

## v0.22: Easter eggs - built 2026-12-11

A few hidden, harmless surprises (requested 2026-12-09, chosen 2026-12-09 / 12-10).
Rules: never in the way of work, never slow, never touch the data, and Calm mode turns off
anything animated. Each check runs only when its own trigger happens (never on every click);
nothing is written to quests.json. A pop-up never takes the keyboard away (not modal).

**Chosen 2026-12-09** (the "dragon quest" idea was left out):
1. **Secret code:** on the map, type ↑ ↑ ↓ ↓ ← → ← → B A. Every card does a short golden
   shimmer (Calm mode: no shimmer) and the message line says
   "Cheat mode on: +30 XP (not really)".
2. **Chapter cleared:** finishing the last open quest of a chapter shows a small
   "Chapter cleared!" banner with a little confetti for 2 seconds (Calm mode: banner only).
3. **Chatty title:** clicking "Questline" (top left) 5 times shows a random adventurer line
   in the message line, e.g. "The tavern can wait. One more quest." (lines written for
   Questline, not taken from games).
4. **Time traveller:** Ctrl+Z pressed 10 times in a row: "Achievement: Time traveller".
   At most once a day.
5. **Quest machine:** 10 quests finished in one day: "Achievement: Quest machine". Once a day.
6. **Night watch:** still working after 21:00: "The night watch salutes you. Go home soon."
   Once per evening.
7. **Weekend unlocked:** on Fridays the end-of-day window greets you with
   "Weekend unlocked! 🗝" above the usual question.
8. **"Bu gün Allah için ne yaptın?"** (owner's idea): once a week, on a weekday picked at
   random, right after the end-of-day window is closed, a small window asks in Turkish and
   Arabic:
   - Bu gün Allah için ne yaptın?
   - ماذا فعلتَ اليوم لله؟
   One button to close it. Nothing is saved. The day it falls on is picked fresh each week.
9. **"SM'nin haberi var mı?"** (owner's idea): when the 6th quest is deleted in one day
   (deleting several at once counts each one), a message window says in Turkish and Arabic:
   - Bu işlerin kaybolduğundan SM'nin haberi var mı?
   - هل يعلم SM باختفاء هذه الأعمال؟
   Once a day. The deletions are still done normally (and Ctrl+Z still brings them back).

**Still to check:** the two Arabic lines were translated by Claude; someone who reads Arabic
should look at them.

**What was built (2026-12-11):**
- All 9, as listed above. Hidden on purpose: not in F1 help.
- **Secret code:** works while the map has the keyboard (click the map first). The shimmer
  lasts **1 second by the clock**: on a slow PC it shows fewer frames instead of lasting longer.
  Measured on 200 cards: about 38 ms per frame on this PC (about 26 frames in that second);
  the work PC may show it choppier, still for 1 second only.
- **Chapter cleared:** only real chapters (not Inbox or Loose quests), only when the last open
  quest is finished (not when the chapter just has nothing left). Clicks go through the banner.
- **Ctrl+Z ×10 in a row:** any new change breaks the streak.
- **Quest machine:** counts quests finished today (one count at start-up, then a running count).
- **Night watch:** on the first change after 21:00 (until 04:00 it still counts as the evening).
- **"Bu gün Allah için ne yaptın?":** after the end-of-day window closes (Save or Later), on
  the week's day. Weekends never. Bigger text; the Arabic line reads right to left.
- **SM message:** deleting a whole chapter counts each of its quests.
- What already showed is kept in settings.json ("eggs"); nothing in quests.json.
- New files `questline/eggs.py` (rules, no Qt), `eggs_ui.py` (windows, banner, shimmer),
  `window_eggs.py` (wiring). Size check: one change 265 ms (OK), unchanged in practice.

Which ones fired today is kept in memory only, plus a small note in settings.json for the
"once a day / once a week" ones, so a restart doesn't repeat them.

**Speed (checked 2026-12-09):** nothing here runs on normal clicks. The secret code
shimmers **every card** in the chapter (owner's choice, 2026-12-10; the lighter "only the
cards on screen" was offered): it may stutter for about a second on a 200-card chapter on a
slow PC, only while it plays. The confetti costs a little for 2 seconds when a chapter is
cleared. "Quest machine" keeps a running count instead of looking through every quest.
The first Arabic text may take a blink to show (Windows loads the font), once a week.

## v0.23: Team - join the shared team folder, friends list (agreed 2026-12-10, built 2026-12-11)

The owner and the junior engineers each run Questline on their own PC. The team has a shared
network folder (the Excel report already goes there). No internet is needed: the shared folder
works as a mailbox. This first step only sets things up and shows **who uses Questline**;
sending quests comes in a later version (see "Team ideas waiting for review" below).

**First start after the update**
1. A small welcome window (not modal) asks for **your name**, pre-filled with the Windows user
   name.
2. Then the **shared folder location** to paste (the owner sends everyone the same one, e.g.
   `\\server\team\Questline`).
3. Questline checks it can reach the folder and write a file there; if not, it says so plainly.
4. **"Not now"** is allowed: Questline works alone as before; join later from the Team window.
5. Name and folder path are kept in **settings.json** on that PC (never in quests.json, never
   on GitHub).

**What it creates in the shared folder**
```
Questline\
  team_log.txt        "2027-01-05 09:12  Ahmet joined (PC-ENG-04)"  - one line per join, kept
  people\
    Berk\
      profile.txt     name, date first joined, PC name, Questline version, last seen
      inbox\          this person's mailbox (used from the next team version on)
```
- **Name already taken, or the same name on another PC:** profile.txt records the **PC name**.
  Starting as "Berk" on a different PC asks: "Berk is already used on PC-ENG-04. Is this you on
  a new PC, or are you someone else?" A new PC updates the profile (and adds a log line);
  someone else picks another name. This also catches a copied settings.json.
- Names become folder names, so characters Windows doesn't allow in folder names are removed.

**Friends list (Team window)**
- Opens from right-click empty map → **Team...**, or **Ctrl+T** (no new top-bar button).
- Shows everyone in `people\`: name, date joined, and **last seen** ("active now", "3 days
  ago"). Each Questline updates its own "last seen" every 10 minutes.
- Read only for now. It is the list you will later send quests to.
- Also shows your own name and the folder, with "Change..." to rejoin or fix the path.

**Speed (checked with the owner 2026-12-10)**
- The risk is not how often it checks but a slow or unreachable network folder: Windows can
  wait 20-60 s before giving up. So every shared-folder access runs in a **background helper**
  with a time limit, never in the window's own work; clicks never wait for the network.
- If the folder can't be reached: a quiet "Team: offline", tried again later.
- **Mailbox check every 30 seconds** (one small folder listing; starts in this version,
  although the mailbox stays empty until sending exists). **Friends list read only when the Team
  window opens.** One small "last seen" write every 10 minutes. Nothing added to quests.json or
  to the work done on every click.

**What was built (2026-12-11):**
- As planned above. The join window opens by itself about 2 s after the first start; "Not now"
  doesn't ask again (Ctrl+T > Join... any time). A settings.json from another PC asks again.
- **Team window (Ctrl+T, or right-click empty map > Team...):** you, your PC and the folder;
  everyone with the date they joined and when they were last seen ("active now" in teal = seen in
  the last 15 minutes); Refresh; Change... (or Join... before joining).
- **"Team: offline"** in red at the bottom right while the folder can't be reached; it goes away
  by itself at the next check that works.
- **Background helper:** one job at a time; a job taking over 10 s counts as offline and no new
  checks pile up behind it. Checked on this PC with an unreachable `\\no-such-server\...`
  path: the window waited 0.8 ms; the answer came back after 1.4 s.
- The mailbox is already looked at every 30 s (it stays empty until v0.23.1).
- If someone else later takes over your name from another PC (they answered "it's me on a new
  PC"), your Questline stops writing "last seen" and the Team window says so.
- Settings.json keeps `team_name`, `team_folder`, `team_pc`, `team_asked`.
- New files: `team.py` (folder rules, no Qt), `team_link.py` (background helper), `team_ui.py`
  (the two windows), `window_team.py` (wiring). Size check unchanged (one change 259 ms, OK).
- **To check on the work PC:** joining the real shared folder; a junior joining from their PC;
  the Team window showing both; "Team: offline" when the network cable is out.

**Updating stays the same:** copy `quest_tracker.py` and `questline\` only. quests.json,
settings.json and questline_log.txt stay on each PC. Give juniors only the program files,
never your own folder (your settings.json would make their Questline think it is you; the
PC-name check catches it).

**Team ideas** (brainstorm 2026-12-10). **Chosen 2026-12-11: 1-7; 8 left out.**
1. Send a quest to someone. **Chosen** (v0.23.1).
2. Status back: accepted / declined / done / cancelled come back to the sender. **Chosen**
   (v0.23.1).
3. Your quest waits for the one you sent; it unlocks when they finish. **Chosen** (v0.23.3).
4. Team overview: each person publishes a small read-only summary (chapters they choose).
   **Chosen** (v0.23.4).
5. One combined team Excel report for the supervisor. **Chosen** (v0.23.6; the admin password
   and encrypted shared files it needs come first, in v0.23.5).
6. Send back / ask for help, with a note. **Chosen** (v0.23.7).
7. One-line team message to everyone. **Chosen** (v0.23.8).
8. Shared quest templates in the team folder. Left out (2026-12-11).
Notes from the brainstorm: anyone with access to the folder can read the files (work quests
only); everyone should update together (messages carry a version number).

## v0.23.1: Send a quest; accept or decline (owner's rules, 2026-12-11; built 2026-12-12)

- **Inbox = the team mailbox.** The **Inbox** chapter becomes the place where quests from
  others arrive. Your own quick ideas go elsewhere:
  - **Ctrl+N**, the Quick add button and the mini window's quick-add box now put new quests in
    **Loose quests**, not the Inbox.
  - Quests already in your Inbox **stay there** until you move them yourself (owner's choice,
    2026-12-11); nothing is moved automatically.
- **Sending:** right-click a quest (or several) > **Send to...** > pick a friend from the
  friends list. A copy goes to their mailbox: title, notes, tasks, deadline, importance,
  category name, and who sent it.
- **Receiving:** within about 30 seconds the quest appears in their **Inbox**, marked
  **"New from Berk"**, with a Windows notification and the bell. It waits there for an answer:
  - **Accept**: it becomes a normal quest of theirs (they can move it to any chapter).
  - **Decline**: with an optional short note ("not my area", "no time this week"); it leaves
    their Inbox.
  - Accept / Decline are buttons in the quest panel and in the right-click menu.
  - Until answered, it is not in their mini window "next quests" or the focus picker.
- **Answers go back at once:** accept, decline, and later done or cancelled each send a short
  note to the sender's mailbox. The sender gets a Windows notification within about
  30 seconds (the mailbox check), e.g. "Ahmet accepted: Check weld drawing" or
  "Ahmet declined: Check weld drawing - no time this week". If the sender's Questline is
  closed, the note waits in the mailbox and shows at the next start.
- **When they finish it,** your copy ticks itself (status back, idea 2); if they cancel it, you
  are told and decide yourself.
- **Data format v9:** each quest remembers who sent it / who it went to and the answer so far.
  The old file is kept as `quests.json.v8.bak`. (Milestones then become format v10.)

**What was built (2026-12-12):**
- As above. Right-click > **Send to** (one quest or several); the quest panel shows
  "Sent to Ahmet · waiting / accepted / ..." on my copy, and "New from Berk" with **Accept /
  Decline...** on theirs. The received card has an amber edge and "New from Berk" on its
  bottom line until answered (the sent-quest look on the map comes in v0.23.2).
- **One background job every 30 s** sends my outbox and reads my inbox; sending and answering
  also start it right away. Checked with the real background thread: the Send click took 5.5 ms.
- **Outbox in settings.json:** if the folder is offline, messages wait there (also over a
  restart) and go out at the next check that works.
- **Ctrl+Z never takes back what the team was told** (found while building): without this, Ctrl+Z
  right after a quest arrived would have made it vanish, with its message already deleted from
  the folder. Now a quest that arrived stays, sending and accepting stay, a declined quest stays
  gone. Everything else undoes as before.
- Declining is not counted as deleting (the "SM" easter egg doesn't fire for it).
- Message files are named so they always sort in the order written, and a late "accepted" can
  never overwrite "done" (found by a test that failed only sometimes).
- A name that left the team folder: "Couldn't send to Ahmet", and the quest is unmarked.
- Messages from a newer Questline of a kind this one doesn't know are left in the inbox; damaged
  ones are renamed `.bad`.
- **Fixed on the way:** every settings.json shared one empty list / dict in memory (easter egg
  memory, outbox). Harmless with one Questline running, but wrong; each now has its own.
- **Size check:** quests.json is about 13% bigger at 2,000 quests (6 new fields per quest):
  save 139 ms (limit 150), one change 276 ms (limit 300). Still OK; the owner has far fewer
  quests. If it ever gets close: write compact JSON (see "What to do when a limit is reached").
- New file `window_team_mail.py` (sending, answers, undo rule).

## v0.23.2: Sent quests on the map, hiding them, and the no-answer list (2026-12-11; built 2026-12-12)

- **Sent quests look different, without crowding the map:** your copy of a sent quest gets a
  thin outline in a "sent" colour (one not used yet, e.g. violet-blue) and a short note in the
  card's bottom line: "→ Ahmet · waiting", "→ Ahmet · accepted", "→ Ahmet · declined".
  Done by them = the normal teal done card. No new badges or pills on the card.
- **Hide them where they distract:**
  - mini window: a **"Hide sent"** tick, next to "Hide waiting";
  - focus picker (morning window): sent quests are left out unless "Show sent" is ticked.
- **No answer by midnight:** a quest sent today that is neither accepted nor declined by 00:00
  counts as **"no answer"**. The sender is not disturbed at night: the list waits for the
  morning.
- **Morning list:** right after the morning (focus) window closes (or at the first start of the
  day if that window is turned off), a small window shows **"No answer yet"**: each quest, who
  it went to, and when. Tick one or more and press **Send again**: the same quest goes to the
  same person again (it replaces the old one in their Inbox, so it never shows twice), and the
  clock starts again. Quests can also be taken back ("Cancel sending").
- Not modal, never in the way; closing it without choosing keeps the quests in the list for
  the next morning.

**Speed:** all of this runs on the 30-second mailbox check and the existing midnight check,
in the background. The "sent" outline is part of the card's normal drawing; nothing is added
to the work done on every click.

**What was built (2026-12-12):**
- As above. The sent colour is a periwinkle blue (`SENT` in theme.py), different from side
  quests (violet) and "waiting" (blue). The card shows "→ Ahmet · waiting / accepted /
  declined / cancelled"; once they finish it, it is a normal done card.
- **Mini window:** "Hide waiting" and the new "Hide sent" moved to their own small row under the
  quick-add box (with both next to it, the box was squeezed to "Quick add to Loos...").
- **Morning window:** "Show sent" only appears when you have sent quests.
- **"No answer yet":** opens once a day, after the Morning window closes (Done or Later); if
  that window is off, or it is already past its "ask until" time (10:00), at the first check
  of the day. All rows start ticked. **Send again** keeps the same quest id, so it replaces
  the old copy in their Inbox (never doubled) and the clock starts again. **Cancel sending**
  sends a "take back" message: it leaves their Inbox (if they already accepted it, they keep
  it and are told). Neither can be undone with Ctrl+Z, like sending itself.
- Checked once a day (`team_noanswer_day` in settings.json): no quest scan every 30 s.

## v0.23.3: Your quest waits for the one you sent (idea 3; planned and built 2026-12-12)

**Already works since v0.23.1** (no new code): a sent quest stays on your map, so a quest of
yours can wait for it with an ordinary "Waits for" link. It stays locked while the teammate
works on it and unlocks by itself when they finish (their "done" ticks your copy).

**What v0.23.3 adds to make that useful:**
1. **"Ask a teammate first"** (right-click a quest > Ask a teammate first > name): type what
   they should do; it becomes a required quest in front of yours (like "Required sub-quest")
   and is sent to them in one step. Your quest waits for it.
2. **Locked by a teammate shows who:** the card's bottom line says "Waits for Ahmet" instead of
   "Locked"; the quest panel says "LOCKED · WAITS FOR AHMET"; "Waits for" rows and link menus
   add "· with Ahmet".
3. **The answer says what it means for you:** "Ahmet finished: Order bolts → unlocked: Update
   BOM". A decline or cancel says what is still waiting: "Ahmet declined: Order bolts (Update BOM
   waits for it)".
4. **Ticking a sent quest yourself** while the teammate still has it asks first: "Ahmet still
   has this quest. Mark it done here anyway?" (their copy stays with them).

**What was built (2026-12-12):** all four, as planned. Also: the right-click menu of such a
quest says "Locked: waits for Ahmet"; when several answers arrive together, the message line
shows the newest one. Speed: the "who holds it" check only looks at a locked quest's own links;
size check unchanged (one change 257 ms).

## v0.23.4: Team overview (idea 4; planned and built 2026-12-12)

1. **You choose what to share:** Team window (Ctrl+T) > **Share...**: tick chapters. Nothing is
   shared until you tick some (the Inbox is never offered). For each open quest in a shared
   chapter: title, locked / waiting, deadline, importance, and who sent it or who has it.
   Notes, tasks, closed quests and other chapters stay on your PC.
2. **Published in the background:** a small `people/<name>/overview.json` in the team folder,
   rewritten with the 10-minute "last seen" only when something changed, and at once after
   Share... is changed. Untick everything and it is emptied.
3. **Team window:** the people list gets **Open** and **Overdue** columns (blank for someone
   who shares nothing). "Joined" moves to the name's tooltip.
4. **Their quests** (double-click a person, or select and press the button): a read-only window
   with their shared chapters ("3 of 8 done"), the open quests under each (overdue in red), and
   "updated 10:20". Nothing in it can be changed.

**Speed:** building the summary looks at the shared chapters once every 10 minutes, not on
each click; the Team window reads the small files only when it opens or on Refresh.

**What was built (2026-12-12):** all four, as planned. Their quests shows "Updated today 11:00";
overdue deadlines are worked out with the reader's clock, so a quest that became late overnight
shows as late even before its owner's Questline writes again. A chapter lists at most 100 open
quests (then "... and N more"). Measured: building the summary for 2,000 quests takes 7 ms
(file 111 KB); the size check is unchanged (one change 260 ms). New files: `overview.py` (no Qt),
`overview_ui.py`. Before this version, a test fix: `tests/no_block.py` makes a test that opens a
blocking dialog fail at once instead of freezing the run.

## v0.23.5: Admin password and encrypted shared files (planned with the owner 2026-12-12)

**Why:** only the owner (the admin) makes the team report, and what people share for it should
not be readable by others who open the team folder. Quests sent between colleagues stay open, so
everyone can follow a handed-over quest. (This replaces the first idea for v0.23.5, a team report
built from the plain v0.23.4 files: not built.)

**1. Share... decides what is shared, for everything**
- Each person ticks chapters in **Share...** (as since v0.23.4; nothing is shared until they tick
  some; the Inbox is never offered).
- **Ctrl+E (your own Excel report) uses the Share... chapters**: its own chapter ticks go away.
  No password needed. The end-of-day "Also save the Excel report" uses them too.
  - The Inbox is no longer in the Ctrl+E report (it holds quests not yet sorted).
  - The Ctrl+E window gets a **Share...** button too, so it also works for someone who hasn't
    joined a team.

**2. The shared files are encrypted**
- The quests of the shared chapters go into an **encrypted file** in the team folder (instead of
  today's plain overview.json). Only the admin's password opens it; the other juniors can't, and
  the person who wrote it can't read it back from the folder either.
- **Quests sent between colleagues are not encrypted**: quests sent to you and quests you sent
  (that stay on your map). They stay readable in **Their quests** for the whole team.
  **Their quests** shows only these from now on.
- What is in the encrypted part is the same as in v0.23.4: title, locked / waiting, deadline,
  importance, who sent it or who has it. Notes and tasks stay on the PC.
- Each file starts with the line "Private team data. Do not try to decrypt." It only asks;
  the encryption is what protects the data.
- **Basic encryption, standard library only** (no new library): it keeps out anyone opening the
  files by hand. It is not bank-grade. The way it works is in the public code, so the key is
  never in the code: it comes from the admin's password.
- Before an admin exists, nothing personal is written at all (never plain while waiting).

**3. The admin password (the owner only)**
- Team window (Ctrl+T) > **Team report...**: the first time, it asks the owner to choose a
  password (typed twice). The team folder then records who the admin is (name and PC) and a
  "padlock" that everyone's Questline uses to lock their file. The password itself is never
  saved; only a scrambled check of it, and the admin's key locked with it. So the admin can
  open the files from any PC, but only with the password.
- On everyone else's PC the button is greyed out: "Only Berk makes team reports".
- **Change password...** (admin only) asks for the old one first.
- If someone else set it up first, the owner's Team window shows "Team report: set up by
  Ahmet".
- **Forgot the password** (written here only, not in the app): delete `report_lock.txt` in the
  team folder and set a new one. Files locked with the old one can't be opened; each Questline
  writes a new one within 10 minutes while it is running. A file that can't be opened yet shows
  as "can't be read yet, last updated 3 Dec".
- A new PC for the admin: the "is this you on a new PC?" question from joining carries it over.

**4. Updating**
- The new version removes the plain personal part from its own overview file at its first
  start.
- Everyone must update together: anyone still on v0.23.4 keeps writing plain files. The admin's
  Team window shows "old version" next to them.

**5. Quests on their way** sit unencrypted in the receiver's inbox until their Questline picks
them up (30 s, or longer when they're away). They are sent quests, so this fits the rule.

**Speed:** the encrypted file is written every 10 minutes (only when something changed), not on
clicks. Making the padlock takes about a second, once. Nothing changes in what a click does.

**What was built (2026-12-12):** all of the above, as planned. Details:
- **Team window:** a new row under Share...: **Team report...**, a note ("Team report: not set
  up yet" / "You are the admin" / "Only Berk makes team reports") and **Change password...**
  (admin only). In this version Team report... (admin, password) **checks** that everyone's
  file can be opened: "Password OK. Ready for the team report: Ahmet (1 chapter). Ayse: older
  Questline (0.23.4): update it. Berk: shares nothing." The Excel file comes in v0.23.6.
- **Setting the password:** at least 6 characters, typed twice. Changing it keeps the same
  padlock, so the shared files stay readable (only a forgotten password needs the reset).
- **Their quests** shows the open quests sent to or from that person ("Write report (with
  Ahmet)"); the Open / Overdue columns count those. Someone on v0.23.4 shows "uses an older
  Questline"; their old plain file is not shown any more.
- **Old version** is marked in red after the name, in the admin's Team window only.
- **Ctrl+E:** the chapter ticks are replaced by the list of shared chapters and a **Share...**
  button (works without joining a team). With nothing shared, Save is off and says "Press
  Share... and tick the chapters for the report"; the end-of-day report says "no chapters
  shared yet". **After the update, tick your chapters once in Share...**: the old Ctrl+E
  choice is not carried over, because ticking in Share... also shares them (locked) with the
  admin, and that is each person's own choice.
- **Encryption:** RSA 2048-bit padlock + a SHA-256 key stream with an HMAC check, password
  check with PBKDF2 (200,000 rounds); all from Python's own `hashlib`, `hmac`, `secrets`.
  Measured: making the padlock 0.3-0.7 s; checking the password 0.04 s; locking and writing
  the shared file for 2,000 quests 45 ms in the background (file 186 KB). Size check unchanged
  (one change 277 ms, OK; nothing new runs on clicks).
- New files: `teamlock.py` (no Qt), `admin_ui.py`, `window_admin.py`; 18 new tests in
  `tests/test_v0_23_5.py` (471 in total). The v0.23.4 tests now open the locked part.
- **To check on the work PC:** set the admin password on your PC; a junior's Team window
  shows "Only Berk makes team reports"; after a junior ticks Share... and waits up to
  10 minutes, Team report... says they are ready; Ctrl+E after ticking Share....

**v0.23.5.1 (fix, 2026-12-12):** at their normal size the admin password windows cut off most
of their explanation (Qt guessed the height of wrapped text too small). They now size
themselves to their text, also after the longer answer of Check; a test checks it. Found
because the first v0.23.5 screenshots were taken without the app's dark style and at a
larger size, which hid it.

## v0.23.6: One combined team Excel report (idea 5; planned with the owner 2026-12-12)

**No Excel files are merged.** Each person's Questline keeps its encrypted file in the team
folder (v0.23.5). When the admin presses **Team report...** and types the password, Questline
reads those files and writes **one new Excel file**. The juniors export or send nothing.

1. **Team window (Ctrl+T) > Team report...** (admin only, password every time). Saved in the
   same folder as the Ctrl+E report, as `Team report YYYY-MM-DD.xlsx`; then "Open the file" /
   "Open the folder". Same name the same day: asks before replacing.
2. **Summary sheet:** one row per person: open, overdue, waiting, locked, when their file was
   last updated. People who share nothing: "shares nothing"; a file that can't be opened yet:
   "can't be read yet"; on v0.23.4 still: "old version".
3. **Open quests sheet:** Person · Chapter · Quest · Importance · Deadline · Days left ·
   Status · From / With; grouped by person, most urgent first. All shared quests plus the
   sent ones, **each listed once**, under the person who has it ("From Berk"). The supervisor's
   yellow priority and comment columns, the locked look and the printing as in Ctrl+E.
4. The admin's own quests are read fresh when the button is pressed; the others' can be up to
   10 minutes old.
5. **Speed:** the team folder is read and the file written by the background helper (10 s
   limit), so a slow network never freezes the window. A chapter with over 100 open quests shows
   the first 100 and "... and N more".

**What was built (2026-12-12):** all five, as planned. Details:
- **Team report...** (admin): the password, then **Make report**. The window shows where the
  file goes ("Saved in ... as Team report 2026-12-12.xlsx") with **Change folder…** (that is also
  the Ctrl+E folder). Afterwards: "Saved: ..., Shared chapters in it: Berk (1 chapter), Ahmet
  (2 chapters)", anyone who couldn't be read with the reason, and **Open the file** / **Open the
  folder**. Wrong password, a missing folder, the file open in Excel, and openpyxl missing each
  get a plain message; the same day's file asks before it is replaced.
- **Summary sheet:** four boxes (people sharing "2 of 4", open, overdue, waiting) and "By
  person": Shared ("2 chapters", "Shares nothing", "Can't be read yet", "Old version (0.23.4)"),
  Open, Overdue, Waiting, Locked, Updated. The "How to use" box and "Please tell Berk" as in
  Ctrl+E.
- **Open quests sheet:** the admin first, then the others by name; most urgent first; "... and
  N more" rows last for that person (not for her to fill in). Each sent quest once, under the
  one who has it ("From Berk"); under the sender ("With Ayşe") only when the receiver's file
  doesn't show it (an older Questline). Checked in LibreOffice here; **to confirm in real
  Excel at work.**
- **Speed:** opening everyone's file is fast (0.3 s for 6 people); writing the Excel file takes
  about 1 ms per quest row (a normal team: well under a second; 4,000 rows: 4 s on this PC). So
  the team report job alone gets a **60 s** limit instead of 10 s, so a big team on a slow PC
  isn't mistaken for "offline". Nothing runs on clicks; size check unchanged (one change
  274 ms, OK).
- **Also fixed:** the report window cut off its text before the dark style set the final font
  sizes; all admin windows now re-measure themselves when they appear (a test checks it with
  a long folder path).
- The Excel look is now shared by both reports (`report.Kit`, `report.supervisor_cells`); the
  Ctrl+E file was compared before and after and is identical.
- New: `teamreport.py`; 15 new tests in `tests/test_v0_23_6.py` (487 in total).
- **To check on the work PC:** with a junior sharing a chapter, Team report... makes the file;
  open it in Excel: both sheets, the yellow columns work, the rest is locked.

## v0.23.7: Send back / ask for help (idea 6; agreed with the owner 2026-12-12)

Notes go only between the two people on a quest: the one who sent it and the one who has it.
(Asking anyone else in the team, or passing a quest on to a third person, was left out: bigger.)

1. **Send back...** (a quest you received and accepted; right-click and the quest panel): type
   a note; the quest leaves your map. The sender's copy becomes theirs again, marked
   "↩ sent back by Ahmet" on the card and in the quest panel, and they are told: "Ahmet sent
   back: Check weld drawing - supplier hasn't replied". A quest of theirs that waits for it
   stays locked, and the message says so. They can send it again (to anyone).
2. **Ask Berk for help...** (a quest you received, accepted or not): the quest stays with you,
   only the note goes. Berk is told: "Ahmet asks: Check weld drawing - which revision?".
3. **Reply to Ahmet...** (Berk, on a quest Ahmet has): a note back; Ahmet is told "Berk
   replied: ...".
4. **The conversation stays with the quest:** every note is added at the bottom of the quest's
   own notes, on both copies ("12 Dec 10:20, Ahmet: which revision?"). Nothing new in
   quests.json (no format change).
5. Like sending, none of this can be taken back with Ctrl+Z.

**Speed:** notes travel on the 30-second mailbox check; nothing is added to a click.
Everyone updates together: an older Questline leaves the new notes in its mailbox until it is
updated.

**What was built (2026-12-12):** all five, as agreed. Details:
- Quest panel: under "From Berk" two buttons, **Ask for help...** and **Send back...**; on the
  sender's copy **Reply...** (the names are in the tooltips; "Ask Berk for help..." did not fit
  the panel). Right-click shows "Ask Berk for help...", "Send back to Berk...", "Reply to
  Ahmet...".
- Ask for help also works on a quest not accepted yet ("What's this for?"); Send back only after
  accepting (before that, Decline does it).
- The sender's card shows "↩ sent back by Ahmet" (still with the sent outline); the panel says
  "↩ Sent back by Ahmet (see the notes)". It is an ordinary quest of theirs again: it shows in
  the mini window and the Morning window, and can be sent again.
- When a note arrives, the notes box scrolls to it.
- Ctrl+Z keeps the team notes in the notes (unless you deleted the line yourself before) and
  never brings a sent-back quest back.
- An older Questline (0.23.6) can't read "sent back" and sets that one message aside as `.bad`:
  everyone should update together.
- 15 new tests in `tests/test_v0_23_7.py` (502 in total). Size check: the same as v0.23.6
  measured the same day (one change 298-304 ms at 2,000 quests, right at the 300 ms line on
  this PC today; nothing new runs on clicks).
- **To check on the work PC:** a junior accepts a quest from you, presses Ask for help...; you
  get the notification and Reply...; they Send back... and it is yours again.

## v0.23.8: Team message (idea 7; agreed with the owner 2026-12-13)

1. **Anyone in the team can send** (owner's choice): Team window (Ctrl+T) > **Message
   everyone...**, one line (up to 200 characters). It goes to everyone except the sender.
2. **Receiving:** within about 30 seconds (the mailbox check) a Windows notification
   ("Team, Berk: Meeting moved to 14:00"), a line in the bell list and the bottom message line.
   A closed Questline sees it at its next start.
3. **Read again later:** the Team window shows the **last 10 team messages** with who and when
   ("Today 09:12, Berk: ..."), your own included. Kept in settings.json on each PC, never in
   quests.json.
4. No new top-bar button, nothing on the map, nothing to undo.

**Speed:** one small file per person in the team folder, written by the background helper; the
list of people is read at the moment of sending, so newcomers get it too. Nothing on clicks.

**What was built (2026-12-13):** all four, as agreed. Details:
- Team window: a **TEAM MESSAGES** row with **Message everyone...** (off until you join) and the
  list under it, newest first ("Today 10:12, Berk: ...", "Yesterday 16:00, ...", "11 Dec ...";
  your own say "You"). The window is taller (540 instead of 420) so the people list still has
  room.
- Bell list: a team message has only ✕ (there is no quest to open).
- Longer than 200 characters: cut at 200. Line breaks become spaces.
- Offline: it waits in the outbox like quests do and goes out at the next check that works.
- An older Questline (0.23.7 or before) leaves team messages in its mailbox and shows them
  after it is updated (they may be old news by then).
- 8 new tests in `tests/test_v0_23_8.py` (510 in total). Size check OK (one change 269 ms).
- **To check on the work PC:** Message everyone... on your PC; a junior's PC shows the
  notification within 30 s and the message in their Team window.

## v0.23.9: Broad check and test of the whole program (requested 2026-12-12)

Once the team steps (v0.23 - v0.23.8) are done, and before the progress page, go through
**all of Questline**, not only the newest parts. No new features in this version: only checking
and fixing what the check finds.

**What gets checked**
1. **Every automatic check:** all tests, the code check (pyflakes), Python 3.10 syntax, and the
   size check at 2,000 and also 5,000 quests.
2. **A read-through of every module** looking for bugs: things that can break, data that can be
   lost, timers that keep running, windows that can get stuck. Also files near the
   2,500-line limit, and code that is no longer used.
3. **Your data is safe:** opening files from every older format (v1 to today's), a damaged or
   half-written quests.json, a locked file (Excel or a backup tool holding it), settings.json
   and the day log damaged or missing, backups and the `.bak` copies.
4. **A whole simulated week** on a fake clock: start-up, the morning window, reminders,
   deadlines going overdue, end of day, overtime, midnight, Friday, the weekly question, a
   restart in the middle of the day.
5. **The team, with two Questlines on one shared folder** and the real background helper:
   sending and answering, the folder offline or very slow, a restart with messages waiting,
   two PCs answering at the same moment.
6. **Every window and shortcut** in the F1 list: opened, used and closed, with screenshots in
   both layouts (side by side and tall), so you can look through them.
7. **Speed on a slow PC:** the size check numbers compared with the limits, allowing for the
   work PC being 2-3x slower.

**What you get**
- A short report in plain words: what was checked, what was found, what was fixed.
- Small fixes are done in this version (and pushed as v0.23.9). Anything bigger goes into the
  roadmap first and is shown to you, as usual.
- **One combined list for the work PC:** every "to check on the work PC" item from earlier
  versions that is still open, in one place, so you can tick them off in one go.

**What was done (2026-12-13):** all seven parts. The read-through was split among five helpers
(about 3,000 lines each, by area); every finding was checked against the code before fixing.

**1. Automatic checks:** all tests pass (535 now, 25 new in `tests/test_v0_23_9.py`), the code
check is clean, Python 3.10 is fine. Speed: see 7.

**Fixed: could lose your quests**
- **quests.json held by another program at start-up** (antivirus, a backup or sync tool):
  Questline thought the file was damaged, started with the sample quests and, two starts later,
  had saved them over both quests.json and quests.json.bak. Proven with a test before fixing.
  Now it waits a moment, and if the file is still held it says so and doesn't start ("close
  that program and start Questline again"); the file is not touched.
- **A damaged quests.json:** it was kept aside, but the good quests.json.bak was replaced by the
  sample at the next start. Now your quests come back from quests.json.bak at once (the message
  says from when); only if that is damaged too do the sample quests appear, and both bad copies
  are kept. Two damaged copies in the same second no longer replace each other.
- A backup copy that can't be written (e.g. a read-only .bak) no longer makes a good file count
  as damaged.

**Fixed: other bugs**
- Typing in the quest panel (title, "waiting for", Jira link, renaming a task) was wiped when a
  team message arrived at that moment.
- A right-click menu left open while a sender took the quest back could act on the vanished
  quest (error). Same in the link picker's search.
- The morning window left open overnight put yesterday's answer into today and opened again.
- Pressing 🎯 or 🌙 right after midnight (before the 30-second check) let Ctrl+Z bring back
  yesterday's focus list.
- A reminder you set on a quest that stayed open came back every 45 days.
- A plain click on a card could move it slightly (and add an undo step).
- Space on a quest a teammate still has, answered No: the bar said "Reopened".
- Switching chapters right after typing a title: the mini window kept the old title.
- **Excel report:** a title starting with "=" became a broken formula (Excel "repaired" the
  file); a hidden control character (from pasting) made the report fail silently; a failed save
  left a ".tmp" file in the folder; the report window left open past midnight used yesterday's
  file name. Same fixes in the team report.
- A new reminder picked between 23:00 and 23:59 defaulted to 00:00 *today* (already past).
- Calendar: Esc, Space, D, PgUp/PgDn... stopped working after clicking the No-deadline list.
- **Team:** a message could be applied twice (sent again after a time-out, or read again after
  a quick restart; a declined quest could come back). Every message now has its own number and
  is applied once. One unreadable file in the inbox stopped all team mail; a damaged message
  added an empty quest every 30 s; a damaged teammate file broke the Team list and the team
  report; two PCs setting the admin password at the same moment could both be told "ok"; after
  your name moved to another PC, the old one kept emptying that inbox.
- The "Could not save" warning no longer blocks Questline while it waits for an answer.
- The card animation no longer runs while the window is hidden in the tray, minimised or
  showing the calendar (it used the processor all day).
- settings.json held for a moment is waited for (the team outbox lives there).
- Easter eggs: cutting quests (Ctrl+X to move them) counted as deleting them; pressing Space
  10 times on one quest counted as 10 quests done.
- The Team settings window still said sending quests "comes in the next versions".
- Unused code removed (four small functions).

**4. A whole simulated week** (Monday 06:00 to the next Monday, the clock moving 15 minutes at a
time, a restart on Wednesday noon): every day one morning window at 08:30 and one finish window
at 16:00 (weekends too, as planned in v0.17), reminders at their times, the overdue list, a day
log line for every day, no errors.

**5. The team with the real background helper:** Send click 3 ms; arrives in 0.2 s; both sides
answering at once all arrive once; folder offline: the message waits (also over a restart) and
goes out when the folder is back; a folder taking 12 s: clicks still 0.1 ms, "Team: offline"
after 10 s, back by itself.

**6. Every window:** 27 screenshots (both layouts for the main window, the calendar and the
mini window) in `demo/shots/v0_23_9/`. All open at their normal size with the dark style;
nothing cut off.

**7. Speed:** at 2,000 quests one change takes 282-293 ms on this PC (limit 300), the same
before and after these fixes; saving 149-157 ms (limit 150). At 5,000 quests: one change
600 ms, save 371 ms, quests.json 5.8 MB (SLOW). On a work PC 2-3x slower, about 1,000 quests is
where clicks would start to feel slow. You have far fewer, so nothing to do now; see "Left for
you to decide".

**Left for you to decide** (not fixed: each is a choice or bigger than a small fix)
1. **Speed for big quest files:** the chapter list counts every chapter's quests on each click.
   Counting them in one go would make a change at 5,000 quests roughly a third faster. Only
   worth it if your file grows past about 1,000 quests.
2. **Deleting or cutting a quest you received** doesn't tell the sender; their copy stays
   "accepted". Choice: tell them "cancelled", or ask first.
3. **Changing your team name** leaves the old name in the team folder; teammates' answers to
   quests sent under the old name go there.
4. **Whoever deletes report_lock.txt** in the team folder (the "forgot the password" step) can
   become admin, and nobody is warned. Choice: warn everyone when the admin changes.
5. **"Before the due time" reminders** that fall outside your working hours (e.g. due 18:30,
   working hours end 18:00) never come; the overdue list catches the quest the next morning.
6. Small: while quests.json is held by another program, each click can pause for up to 1 s
   (saving tries again); Ctrl+N inside the mini window isn't listed in F1.

**One combined list for the work PC** (every check still open from earlier versions)
- [ ] Start Questline once with your real quests.json: it upgrades by itself (copies like
      `quests.json.v7.bak` are made first). Everything is there.
- [ ] Shortcuts: Enter, F2, Ctrl+F, Ctrl+0, Ctrl+Shift+S; the backup folder picker opens.
- [ ] Turn the vertical monitor, drag the window onto it: it switches to the tall layout by
      itself.
- [ ] **In real Excel:** the Ctrl+E report (Summary box, day numbers box, the yellow columns
      can be typed in, the rest is locked), and the team report (both sheets).
- [ ] **Team, with a junior:** join the real shared folder from both PCs; the Team window shows
      both; "Team: offline" when the network cable is out.
- [ ] Send a quest; they accept; they Ask for help...; you Reply...; they Send back....
- [ ] Message everyone...: their PC shows it within 30 s and in their Team window.
- [ ] Set the admin password on your PC; the junior's Team window says "Only Berk makes team
      reports"; after they tick Share... and wait up to 10 minutes, Team report... makes the
      file with their chapter in it.

## v0.23.10: Demo team to try everything out (requested 2026-12-12)

**When:** after the whole team feature is built (v0.23 - v0.23.9), so the demo shows all of it.
**Why:** so you can try the team on one PC (sending, answering, Share..., the admin password,
the team report) without real colleagues and without touching your own quests.

**Plan (confirmed by the owner 2026-12-13):**
- **A separate demo folder** (`demo_team\`, never committed, like `demo\`). Your own
  quests.json, settings.json and day log are never read or changed.
- **Fake people**, each with their own Questline data in their own folder: you plus 3-4
  made-up juniors with ordinary made-up names. Each one has a few chapters of believable
  made-up engineering quests: deadlines (some overdue, some soon), importance, locked
  quests, tasks, waiting ones, some done and cancelled.
- **A fake team folder** in the demo: everyone joined, some quests already sent between
  people (waiting, accepted, declined, done), some chapters shared, one person on "an older
  Questline", one who shares nothing, and the admin password set to a demo password that is
  written in the demo's read-me (only for the demo).
- **How to open it:** one start file per person (e.g. `Start Ahmet.bat`), so you can open two
  or three Questline windows at once and play each person. A small `tools` script makes the
  demo, and makes it again from scratch whenever you want a fresh start.
- **A short read-me** in the demo folder: who is who, the demo password, and things to try.
- Nothing in the program changes for it; it is made only from the outside.

**Built 2026-12-13 and kept on this PC only (the owner's choice):** it lives on the local git
branch `demo-team` (tools/make_demo_team.py, tools/demo_team_open.py, tests/test_v0_23_10.py),
which is never pushed. `main` goes on from v0.23.9. To use the
demo: `git switch demo-team`, then `python tools\make_demo_team.py`; back with `git switch main`.

## v0.23.9.1: Fix - the Team report... button did nothing (found 2026-12-14)

Found while trying the demo team. Clicking **Team report...** in the Team window (Ctrl+T) did
nothing: no window, no message. Qt passes the button's on/off state (False) to the function
it calls, and the function took that False as the kind of window to open, then stopped with
an error that nobody saw. So the admin password could not be set up from the button either,
and no team report could be made (since v0.23.5). The tests had called the function directly,
never clicked the button.

- The fix: the button calls the function without passing anything along (one line in
  `window_team.py`). No other button in the program had the same problem (all checked).
- 2 new tests in `tests/test_v0_23_9_1.py` click the real buttons: Team report... before an
  admin exists (password setup), and as the admin (the report, and Change password...).
  They fail without the fix. 537 tests in total.

## v0.23.11: Smaller, quicker tests - requested 2026-12-14 (small update)

The owner: "lets make our tests more compact. They became really much." The tests have grown
to 34 files, about 8,950 lines and about 537 tests, and a full run takes about 3 minutes.
Every time Claude reads or runs them it costs tokens. The program itself doesn't change.

**Plan (confirmed by the owner 2026-12-14):**
1. **One shared start for every test file.** Each file repeats about 20 lines (Qt offscreen,
   fonts, paths, the QApplication, no_block). Move them into one `tests/base.py`; each file
   then starts with one import line. About 600-700 lines less, nothing lost.
2. **Drop repeats.** Many early phase tests check the same thing as later, fuller tests, or
   only check the exact wording of a label. Remove those; merge small tests that build the
   same window to check one thing each. **Never dropped:** a test that guards a bug that was
   fixed (v0.23.9, v0.23.9.1 and every "Fix:" version), and the data / migration tests.
3. **Quicker.** Tests that only read a window share one window per file instead of building a
   new one for each test, where that is safe. Stray print-outs in the test output go.
4. **A quiet runner**, `python tests/run.py`: prints only failures and one summary line
   (less to read after each run). `--only v0_24` runs just one version's tests while building;
   the full run stays before every commit.
5. **A rule for the future** in CLAUDE.md: one test per behaviour, no tests of label wording,
   new tests reuse `tests/base.py`.

**Aim:** about a third fewer lines (to about 6,000) and the full run under 2 minutes, with
every behaviour still checked. Measured before and after, and reported.

**Built 2026-12-14. Measured:**

| | Before | After |
| --- | --- | --- |
| Full run | 184 s | **69 s** |
| Tests | 537 | 537 (all pass) |
| Lines in tests/ | about 9,010 | about 8,560 (with the new base.py and run.py) |
| One version's tests | (no way to run them alone) | `--only`: a few seconds |
| Output of a run | a dot per test and long tracebacks | one line (failures only when there are any) |

- **Most of the time went to three tests** (116 of 184 s): they set the app's style again in
  the middle of the run, which made Qt restyle every window earlier tests had left behind. The
  style is now set once in `tests/base.py`; those three take under a second each.
- **`tests/base.py`**: the ~20-line start of every file (Qt offscreen, fonts, paths, the
  QApplication, the style, no_block) is now one import line. `tmp_dir(self)` replaces the
  temporary-folder code and about 30 tearDown functions that only deleted a folder.
- **`tests/run.py`**: the quiet runner (`--only`, `--slow`).
  `python -m unittest discover -s tests` still works the same.
- **Fewer lines than hoped, on purpose:** after reading the tests that looked like repeats
  (same names in two files, near-twins in one file), they turned out to check different things
  (the task list vs. the chapter list, the rule vs. the window, the mini window vs. the data).
  Dropping them would have lost real checks, so none were dropped; the plan said every
  behaviour stays checked. The savings in tokens come mainly from the one-line output and from
  running only the version's tests while building.
- CLAUDE.md has the rule for new tests (start with `from base import ...`, `tmp_dir`, one test
  per behaviour, no `app.setStyleSheet` inside a test).

## Dropped: select several quests by holding the right mouse button - requested and dropped 2026-12-14

**Dropped 2026-12-14:** the owner tried Ctrl + left drag (the selection box that already exists) and
finds it is enough: "ctrl left click and swing is fine". Nothing was built. The plan is kept below
in case it comes back.

The owner: "I want to be able to select multiple quests by simply holding the right click and
hovering around."

**Today:** Ctrl+click adds one quest, Ctrl+drag on empty map draws a box, Ctrl+A selects the
whole chapter. A right-click opens the menu; a plain left drag moves the map.

**Proposal (to confirm before building):**
- **Hold the right mouse button and move:** every quest card the pointer passes over is
  selected, and lights up at once, so you can see what you have. A thin line follows the
  pointer while you hold, so it is clear you are selecting, not opening a menu.
- **A short right-click still opens the menu**, as now. Only a hold that moves more than a few
  pixels selects instead, so the menu never opens by itself after a sweep.
- **Starting a sweep replaces the old selection**; with **Ctrl** held it adds to it.
  Passing over a card again doesn't unselect it.
- **When you let go:** the quests stay selected and the panel shows the "several quests"
  tools (Deadline..., Complete all, Delete these quests). A right-click on any of them opens the menu
  for all of them, as now.
  - **To decide with the owner:** should letting go open that menu right away
    (sweep, then pick an action in one move)? Proposed: no, it only selects.
- **Esc** while holding cancels the sweep (the old selection comes back).
- Works on the map in any chapter; side quests and locked quests too. Not in the calendar
  view, the mini window or the Inbox list.
- **F1 help** gets a line; the trail line gets a name on the F1 "Parts" page.
- **Cost:** nothing is saved and no data changes, so saving, undo and the size limits are not
  touched. Each mouse move checks only the card under the pointer: no slower with 2,000
  quests.
- Tests in their own file (they send fake mouse events: press, move over cards,
  release, a short click still opening the menu, Ctrl adding, Esc).

## v0.24: Livelier interface - requested 2026-12-14

Built as planned below (2026-12-14), in `questline/motion.py`:
- Buttons: a faint light layer fades in on hover and out on leave (0.16 s); a click shows a
  short dark press-in (0.22 s). Text-like buttons (links, "Done" header) are left alone.
- Ticks: the box pops in slightly too big, then settles; a line draws across the text and
  fades away (0.45 s), so a done task at rest looks as before.
- Cards: a quest just done gets a teal flash, one just unlocked an amber ring growing out (0.6 s).
- Pop-up windows fade in (0.15 s); the quest panel fades in when another quest is shown; a
  new status line message slides in from the left.
- Chapter bars and the Overall bar fill smoothly (0.35 s); Zoom to fit glides (0.28 s).
- Calm mode turns all of it off (tooltip and F1 say so). One shared frame timer, stopped
  when nothing moves. The app-wide button hook costs about 1.5 microseconds per event.
- **Owner 2026-12-16:** the animations look fine; more can be added later (keep Calm mode
  covering every new one, and add them through `motion.py`).
- Size check after building: all OK; "one change" 281 ms against 270 ms before (normal
  variation), but note it is already close to the 300 ms limit at 2,000 quests.

The owner: "can we make the interface feel more interactive, like by adding small animations
on buttons etc." Today buttons change colour at once on hover and click (the style sheet can't
animate); only the quest cards move (they grow on hover and pulse, and Calm turns that off).

**Chosen 2026-12-14 (all four groups):**
1. **Buttons and ticks:** a button's hover colour fades in and out instead of jumping, and a
   click gives a short press-in. A task's tick pops in and a line draws across its text.
2. **Completing quests:** the card flashes briefly; a quest that has just unlocked pulses once.
3. **Windows and panels:** pop-up windows and the quest panel fade in when they open; the
   message at the bottom of the window slides in.
4. **Bars and zoom:** the chapter progress bars fill smoothly; Zoom to fit (Ctrl+0) glides
   to the new view instead of jumping.

**How (proposal):**
- Everything lives in its own module (`motion.py`): one small helper that runs a short
  animation (0.1-0.3 s) and stops. The buttons get it through one app-wide hook, so the many
  button lines in other files don't change.
- **Calm mode switches every animation off** (today it covers only the cards); its tooltip and
  the F1 help say so.
- The look stays the same at rest: same colours, same sizes. Only the moment of change moves.

**Cost (warned 2026-12-14):** nothing runs at rest; an animation only runs while something
moves and redraws only the small part that changes. Saving, undo and the size limits aren't
touched. On a slow PC or over remote desktop, many at once (e.g. completing 20 quests together)
could feel choppy: then Calm mode turns them all off. `tools/size_check.py` is run after
building, as the map is touched.

- Tests in `tests/test_v0_24.py` (fake clock: each animation starts, ends in the right state,
  and does nothing in Calm mode). Screenshots of the in-between moments.

## v0.24.1 - v0.24.3: Owner feedback after v0.24 (requested 2026-12-16)

Order chosen 2026-12-16: the small, safe one first (hide waiting), then take back, then the
biggest (Done when / Result, which changes the data format). Version numbers only go up.

Six points from the owner, checked against what Questline already does:

**Already there (reminded 2026-12-16):**
- **"When they finish a quest I sent, it must be finished at my end too"** (point 2): works
  since v0.23.1. When the teammate ticks it done (map, panel, mini window or reminder), a
  "done" answer goes back, and at your next team check (about every 30 s) your copy is ticked
  and quests waiting for it unlock. No new code; v0.24.3 adds their Result to that answer.
- **Taking back a sent quest** (point 1) exists, but only in the morning "No answer yet"
  list, and only while it has no answer. v0.24.2 makes it available at any time.

### v0.24.1: Hide waiting in the Focus list and the Morning window (points 5 and 6)

Built as planned below (2026-12-16). The Morning window's choice sits on one row with
"Show sent"; the count reads e.g. "4 picked, 2 not shown". On the Focus tab, a quest that is
already done stays listed even if it was waiting. Setting: `focus_waiting` in settings.json.

- **Mini window, Focus tab:** the "Hide waiting" tick (today only on the All tab) shows on
  the Focus tab too, with the same setting, and the count says how many are hidden.
- **Morning window** (picking today's focus): a small **Show: Both / Not waiting / Waiting**
  choice above the list, remembered in settings.json. Default Both (as today). Quests you
  already ticked stay ticked when the filter hides them, and the counter still counts them.
- No new data; only filters what is shown. Tests in `tests/test_v0_24_1.py`.

### v0.24.2: Take back a sent quest at any time (point 1)

Built as planned below (2026-12-16). Their cancelled copy also gets a note line
("16 Dec 09:00, Berk: took it back") and is unlinked from you, so cancelling it sends
nothing back; Ctrl+Z on their side keeps it cancelled. Quests they already finished,
cancelled, declined or sent back can't be taken back (nothing left to take).

- Right-click a quest you sent > **Take back...**, and a **Take back** button in the panel's
  team box. Asks first: "Take back 'X' from Ahmet? It leaves their list."
- **While they haven't answered:** as today, it leaves their Inbox and is a normal quest of
  yours again.
- **After they accepted:** today they keep it and are only told. **Owner 2026-12-16:** their
  copy is marked cancelled with the note "Taken back by <you>" (it leaves their to-do list but
  stays readable), and yours is a normal quest again.
- Not undone by Ctrl+Z, like sending. Several selected sent quests: taken back together.
- Tests in `tests/test_v0_24_2.py`.

### v0.24.3: "Done when" and "Result" boxes, and finishing a teammate's quest safely (points 3 and 4)

Built 2026-12-16, as planned below, with these details:
- One tick, "Done when / Result", opens both boxes (in the notes column, under the notes).
  Fields `done_when_on`, `done_when`, `result`; format v10 (`quests.json.v9.bak` kept).
- On the card: a small ring in the bottom row, amber while the Result is empty, teal once
  written or done.
- On a quest from a teammate, Done when is read-only ("asked by Berk") and "RESULT · needed
  to finish" shows in amber while it is empty. Finishing is refused with a short message,
  and the panel opens on the Result box.
- The Result comes back into the sender's Result box, plus a notes line ("Ahmet: result:
  ...", first 160 characters). Excel: a Result column on the "Done (30 days)" sheet only (the
  Open quests sheet with its supervisor columns stays as it was).
- **Size check:** about +10 ms to save and per change at 2,000 quests (quests.json 6%
  bigger). "One change" was already at 297 ms, so it now reads about 300-320 ms (SLOW) on
  this PC at 2,000 quests. With the owner's real number of quests this can't be felt.
  The lighter way, if it is ever needed: write compact JSON (about half the size).

**The boxes** (data format v10, filled with empty text for old quests):
- **Done when** (what is required to finish the quest) and **Result** (what was found /
  delivered). Folded away by default, like "Waiting" and "Jira": a **"Done when"** tick in the
  panel opens both boxes. A card with a "Done when" shows a small mark, so you can see it.
- **Sending:** "Done when" travels with the quest, so the teammate sees exactly what is
  asked. They fill in **Result**; it travels back with their "done" answer and lands in your
  copy's Result box (and a note line, "Ahmet's result: ...").
- Included in search (Ctrl+F) and the Excel report (one more column).

**Finishing a quest a teammate sent you (point 4):**
- Ticking it done asks **"Finish 'X'? This tells Ahmet it's done and sends your Result."**
  (Yes / No). This covers the map, panel, mini window and the reminder, so it is never sent
  back by mistake.
- **If it has a "Done when" and the Result box is empty, it can't be finished:** the window
  says so and opens the Result box. Cancelling still works (with a note), and "Send back /
  ask for help" (v0.23.7) still works, so nobody is stuck.
- Your own quests are not asked (no extra click for everyday work).

**Teammates on an older version:** they simply don't see "Done when" and send no Result;
nothing breaks. Best when everyone updates together.

**Cost:** two short text fields per quest; quests.json grows only by what you type. Nothing
added to saving, undo or the map beyond that. The milestones version (v0.27) then becomes
format v11. Tests in `tests/test_v0_24_3.py`.

## v0.24.4: Compact save - requested 2026-12-16

**Why:** at 2,000 test quests, saving and "one change" now just touch the SLOW line
(`tools/size_check.py`), and v0.27 adds another field. Not felt with the owner's real number of
quests yet; this keeps it that way.

**What changes:**
- quests.json is written without indents: about **half the size**.
- It is written in one go (`json.dumps`, then one write) instead of piece by piece
  (`json.dump` with indents, `store.py` save). That lets Python use its fast built-in
  writer, often 2-4x faster on big files.
- What the file holds does not change, only its spacing: **no new data format** (stays v10),
  no `.bak` copy, older versions read it fine, teammates don't need to update together.

**Owner's choice (2026-12-16): the whole file on one long line** (smallest, simplest).
Not chosen: one quest per line.

**Checks:** a saved file loads back exactly the same (both an old indented file and a new
compact one); run `tools/size_check.py` before and after and report the times.
Tests in `tests/test_v0_24_4.py`.

**Result (built 2026-12-16), `tools/size_check.py` at 2,000 quests:**

| | Before | After |
| --- | --- | --- |
| save | 147 ms | 14 ms |
| one change (all) | 310 ms (SLOW) | 166 ms |
| quests.json | 2,477 KB | 1,492 KB |

## v0.25: Progress page - requested 2026-12-12

A page to keep an eye on your own progress over time, with charts. The owner's example: a dark
card "Task Chart" with **Daily / Weekly / Monthly / Yearly** tabs, **‹ ›** arrows to go back and
forth, a line "Top: 0 Tasks  Average: 0 Tasks", and bars over the days (28 Nov ... Today).

**Opening it:** **Ctrl+P** (P for Progress; free), right-click empty map > **Progress...**,
and the tray menu. Its own window, not modal, so the top bar gets no new button.

**What it shows in v0.25**
1. **Quests closed** (the example): bars per day / week / month / year. Top and Average on top;
   today's bar in amber. Hover a bar: the date and the number.
2. **Productivity** per day: the end-of-day answer (Very slow ... Very productive) as a line
   with dots, 1-5. Days with no answer leave a gap; they don't count as zero.
3. **Feeling (stress)** per day: Stressed / Tired / Okay / Good as a second line, 1-4, so a
   stressful stretch shows at a glance. In Weekly / Monthly / Yearly both show the average.
- **Summary cards** at the top for the chosen period: quests closed (and ± against the period
  before), average productivity, most common feeling, days answered.
- The tabs and arrows work for every chart together: one period at a time.

**Where the numbers come from (no new data to type in)**
- Quests closed: the "done" time every quest already records in quests.json (`done_at`).
  A quest deleted later drops out of the count. **Owner 2026-12-12: leave it so**; don't keep
  extra records of deleted quests just for the charts.
- Productivity and feeling: the end-of-day answers in the day log `questline_log.txt`.
  Days before the end-of-day window existed simply have no answer.

**Speed:** worked out **only while the page is open** (and when you switch tab or period): one
pass over the quests and one read of the day log. A year of logs is a few hundred KB.
Nothing is added to saving, undo or the map. Drawn by hand like the calendar (no new library;
PySide6's QtCharts would work too, but a hand-drawn chart matches the dark look and stays light).

**Built 2026-12-16** (`progress.py` numbers, `progress_ui.py` window, tests in `tests/test_v0_25.py`):
- One page = 14 days, 12 weeks (Monday to Sunday), 12 months or 5 years; ‹ › move a whole page
  (Left / Right keys, Home = today). It opens on today every time.
- "Quests closed" is counted like the day log and the Excel report (finished, by their done time).
- The numbers are worked out again when the window opens, comes back to the front, or the tab /
  page changes. The day log is read again only when it changed.
- Feeling "most often": a tie shows the worse feeling.

## v0.25.1: Progress page - more tracks (owner: "add other useful track options too")

Proposed by Claude 2026-12-12. **Owner 2026-12-12: keep all of them (4-11).**
4. **Focus hits:** how much of the morning focus list got done each day (e.g. "3 of 4", as %).
5. **Opened vs closed:** new quests against closed ones per period, so you see whether the pile
   is growing or shrinking. (The day numbers from v0.20 already count both.)
6. **On time vs late:** closed quests with a deadline, split into on time / late.
7. **By chapter:** quests closed per chapter in the period (horizontal bars), and the same
   **by category**.
8. **Streak:** days in a row with at least one quest closed (weekends don't break it), and your
   best streak.
9. **Busiest weekday:** which weekday you close the most quests.
10. **Working hours:** arrival time and overtime ("until 19:30") per day, from the day log; how
    many overtime days this month.
11. **Cancelled:** how many quests were cancelled per period.
- **Left out (owner 2026-12-12):** "how many quests were overdue each day". It would need one
  extra line written every day; not wanted.
- **Later idea:** put these numbers in the Excel report (Ctrl+E) as one more sheet.

**Layout (owner 2026-12-17: use the chooser):** eight more charts would make the page long and
crowded, so the tracks share **one extra chart** under the three from v0.25, with a
**"Show:"** chooser above it (Focus hits, Opened vs closed, On time vs late, By chapter,
By category, Streak, Busiest weekday, Working hours, Cancelled).
- The page keeps its size; the tabs and ‹ › arrows still move every chart together.
- Only the chosen track is worked out, so switching stays quick; the choice is remembered
  in settings.json.
- One step (v0.25.1), not split.

**Built 2026-12-17** (`progress_tracks.py` numbers, chart and chooser in `progress_ui.py`, tests in
`tests/test_v0_25_1.py`):
- Focus hits: % of the focus list done (from the day log; today from the live focus list).
  A list with none done shows a small grey stub, unlike a day with no list.
- On time: finished by the deadline (no time = end of that day).
- Streak: a weekend day never breaks it; today doesn't break it before it is over.
- Working hours: arrival time as a line (earlier higher up), an amber mark on overtime days.
- By chapter / category / weekday count the whole page's dates; long lists end with "+ N more".
- The page grew to 760 x 860 for the fourth chart.

## v0.26: Light theme - requested 2026-12-09, details to talk through first (moved after the team steps 2026-12-11, and after the progress page 2026-12-12)

A light version of the whole program (map, cards, panels, mini window,
pop-up windows, help pictures), with a switch between dark and light (and maybe "follow
Windows"). Today's colours live mostly in `theme.py`, but some are written straight into
other files (the map cards especially); those move into `theme.py` first, so both themes
come from one place. The Excel report keeps its own (light) look.

**Owner's choices (2026-12-17):**
- The change shows **after a restart**: colours are picked once when Questline starts.
  (Switching at once would have meant rewriting how ~26 files get their colours.)
- **Dark and Light only** (no "follow Windows").
- The switch: right-click the empty map > **Theme**, and the same in the tray menu.

**Built 2026-12-17:**
- `theme.py` holds both colour sets (DARK, LIGHT) with the same names; the dark one is exactly
  the old look (checked: the stylesheet is identical). `themepick.py` reads "theme" from
  settings.json, and `quest_tracker.py` calls it before anything else is loaded.
- About 45 colours written straight into other files (map arrows and badges, calendar, task
  boxes, error lines, hover glows) moved into `theme.py`. Left as they were on purpose: the
  easter-egg sparkles and the yellow labels on the help pictures (fine on both).
- The light colours pass a readability test (text against its background) in
  `tests/test_v0_26.py`; the whole test set also passes with Light switched on.

## v0.27: Milestones and a milestone timeline

- **Milestone tick** on each quest (panel and right-click, and on several at once). Milestone
  cards get a small diamond mark on the map. Data format v11 (`milestone: false`; v10 is taken
  by the Done when / Result boxes in v0.24.3), upgraded automatically like before, with a `.v10.bak` copy.
- **Chart: a milestone timeline (chosen 2026-11-29).** One horizontal date line with a
  **today** marker; each milestone is a diamond at its deadline with its title next to it,
  labels placed above and below the line so they don't collide.
  - Colours as everywhere else: teal = done, red = overdue, amber = due soon, grey = later;
    a dashed outline when it is still locked by unfinished quests.
  - Hover shows the chapter, the date and what it still waits for; double-click jumps to the
    quest on the map.
  - Milestones without a deadline wait in a small list at the side.
  - Zoom the date range with the mouse wheel; a chapter filter shows one project at a time.
- Opens from a small menu on the 📅 button (Calendar / Timeline), so the top bar gets no new
  button (changed 2026-12-10; the calendar used a button instead of a Map | Calendar switch).
- Only milestones are shown, so it never gets crowded. No start dates are needed.
- Export the chart as a PNG (Qt can render it to an image; nothing extra to install).

**Built 2026-12-23:**
- `timeline.py` (working-out, no Qt) and `timeline_ui.py` (the page). It takes the map's place
  like the calendar, and is only worked out while it shows. Shortcut: Ctrl+L.
- The 📅 button now opens a menu (Quest map / Calendar / Milestone timeline); Ctrl+K still goes
  straight to the calendar.
- A milestone that is done but had no deadline sits on the day it was finished. Cancelled
  milestones are left out.
- **Teammates on older versions are not affected:** the milestone tick is not sent with a quest,
  so the team messages did not change. Only your own `quests.json` is upgraded (an older
  Questline refuses to open it afterwards; the `.v10.bak` copy is the way back).

## v0.28: Notes area - requested 2026-12-06, design talk first

The notes box on a quest isn't enough: the owner wants one place to write notes during the
day and link them to quests and tasks. Before building, a short talk about how the owner
takes notes today (meetings, phone calls, shop days) and what a good notes area would look
like. Rule from the guardrails: notes only grow, so they go in **their own file**, not
quests.json. A possible later step: the AI tidies the notes (see "Ideas parked").

**Moved here 2026-12-09:** the design talk was started after Phase 18, then the owner chose to
do it after the milestones. What was found so far: Search (Ctrl+F) would need to look in the
notes file too; notes stay out of the Excel report, like quest notes; the day log is an example
of a growing text file. First question still open: on a recent day with a meeting, a call or a
shop day, what was written down, where, and what went wrong when it was needed later?

## v1.0 (final): Standalone .exe

Optional now: the work PC already runs Questline from cmd / `start_questline.bat`
(Python 3.10 + PySide6). This would let a PC **without Python** run it (useful for the team).

- **Built on the personal PC** with PyInstaller, a one-time `pip install pyinstaller` there.
  The work PC needs nothing installed.
- **One-folder build (recommended):** `Questline\Questline.exe` plus support files, about 100–150 MB.
  It starts fast.
  A one-file `Questline.exe` (about 50–70 MB) is possible too, but it starts slower and antivirus
  flags it more often.
- **Data-location fix (required):** when running as an exe, `quests.json` and `settings.json`
  are kept **next to the .exe**, not in PyInstaller's temporary unpack folder (which is deleted on exit).
  The `.py` way (cmd / `start_questline.bat`) keeps saving next to `quest_tracker.py` as now.
- `--windowed`, so no black console window appears, plus an app icon and version info in the file properties.
- **`build_exe.ps1`:** one command that cleans, runs the tests, builds, and puts a ZIP
  `Questline-vX.Y-win.zip` in `dist/`. The `build/` and `dist/` folders are git-ignored.
- **Updating the work PC:** replace the program files with the new build; your `quests.json`
  and `settings.json` next to it stay untouched. A version tag on GitHub (`vX.Y`) matches each build.
- **Tests:** the built exe starts, creates its data next to itself, reopens it on the next start,
  and works when copied to another folder.
- **Check first (on the work PC):** company IT/antivirus may block unsigned .exe files.
  Try a small test build early. If it's blocked, the cmd / `start_questline.bat` way remains the fallback.
- Needs Windows 10 or 11 on the work PC (because of the Python version it bundles).

## Later (idea, lowest priority): Questline on the iPhone (requested 2026-11-30)

**⚠ Needs internet or a network**, which the offline work PC doesn't have. It would only work on
the other work PC that has internet (it has Python + PySide6). The offline PC can't take part:
nothing can travel between the two except by hand (USB stick).

**Owner's answers (2026-11-30):** only **looking** at quests on the phone is needed. The phone
can't join the work Wi-Fi, and the internet PC has no OneDrive or iCloud. So the Wi-Fi page and
the cloud folder are out.

**Options left** (nothing to install on the PC or the iPhone; standard library + PySide6):
1. **QR code on screen (recommended to try first).** Questline shows a QR code holding today's
   focus list and next quests as plain text; the iPhone camera reads it, and the text can be
   copied into Notes.
   - **No network at all**, so it also works on the offline PC, with no accounts and nothing
     for IT to allow.
   - It's a snapshot: scan again to refresh. One code holds about 1-2 KB of text (focus list +
     about 20 next quests).
   - Needs a small QR maker written in plain Python (`qr.py`, a few hundred lines; Qt has none).
   - **Check first:** how the iPhone camera shows a long text QR (it may show only a preview
     with "Copy"). A quick test code tells us before building the rest.
   - Opens from a menu (the 🎯 right-click menu or the tray), not a new top bar button.
2. **E-mail to yourself through Outlook** (internet PC only). If work e-mail is on the iPhone,
   Questline asks Outlook to send "Today's quests" to your own address, on a click or at a set
   time. It uses Outlook through a PowerShell command, so nothing is installed. The data stays
   in your company mail. Check first: Outlook is on that PC and work mail is on the phone.
3. **Not recommended:** a push service or chat bot (ntfy, Telegram) puts work data on someone
   else's server, and joining the PC to the phone's hotspot usually breaks company IT rules.

**Cost:** a small module (`phone.py`, plus `qr.py` for option 1), less than a full phase. No
slowdown: it only runs when you ask for it. No data format change.

## Ideas parked

### Hand quests to the work PC's AI (talked about 2026-12-06, parked by the owner)

The offline work PC has two AIs: a chat AI (text in, text out) and "AI code", a VS Code
extension that can read and write files in a folder you give it. Questline can't talk to
either directly; the link would go through files or copy and paste.

What the owner would hand over: tidying BOMs and bolt lists, checking whether items are
published / ready to order, pointing out likely mistakes and tests that should change, and
filling blank cells with suggestions.

Ideas so far:
- **Test the AI first, before building anything:** a ready-to-paste instruction for AI code,
  tried on a *copy* of one bolt list.
- The AI never changes the original file: it saves a copy and colours what it changed
  (e.g. yellow = filled in, red = looks wrong).
- Later, in Questline: "Hand to AI" on a quest writes a work order (title, notes, tasks, files,
  what should come back) into a folder AI code can see; the result is linked back to the quest.
- Related wish from the same talk: **a better place for notes**. Now Phase 22.

## Size and speed precautions (added 2026-11-29)

Questline is plain Python + PySide6, which can handle far more than a personal task list needs.
The limits come from how Questline works: **every change** rewrites the whole `quests.json`,
takes a full undo snapshot, and redraws the map and the mini window.

**Measured** with `python tools/size_check.py` (fake data in a temp folder; your file is never
touched). Fast home PC; the work PC may be 2-3x slower:

| Quests (per chapter) | One change | Save | quests.json | Verdict |
| --- | --- | --- | --- | --- |
| 55 (14), your data at the time | - | - | 39 KB | far below the limits |
| 500 (100) | 72 ms | 40 ms | 0.5 MB | OK |
| 2,000 (200) | 187 ms | 118 ms | 2 MB | OK, near the limit on a slow PC |
| 5,000 (300) | 362 ms | 296 ms | 4.9 MB | sluggish |

**Precautions already taken:**
- **Undo memory is capped at 40 MB.** Before this, 100 undo steps of 2,000 quests could use
  about 125 MB. The newest 10 steps are always kept. With your data, all 100 steps still fit.
- **`tools/size_check.py`** can be run any time to see where things stand.
- **Rules for building new features** (in `CLAUDE.md`):
  - growing data such as logs goes in its own file;
  - new features go in their own module;
  - a file is split once it passes about 2,500 lines;
  - adding top-bar buttons needs care;
  - you are warned before anything that costs speed, size or needs internet.

**Planned, only when needed:**

| If this happens | Then |
| --- | --- |
| Saving gets slow (about 1,500+ quests) | Save compact JSON (about half the size), or move quests done long ago into a yearly archive file |
| Big chapters feel slow | Redraw only what changed (Phase 15) |
| `window.py` keeps growing | Split it by area (Phase 15) |
| The top bar gets crowded | Group the less-used buttons in a menu |

**Not possible offline with only Python + PySide6:** syncing between PCs, sharing with
colleagues, live Jira/email/calendar connections, a phone version.

## Deploying to the work PC

1. Copy the folder: `quest_tracker.py`, `questline/` and optionally `tests/`.
   Don't copy your personal `quests.json` unless you mean to. When updating, your
   `quests.json`, `settings.json` and `questline_log.txt` stay where they are; move all three
   together only when moving Questline to a new folder or PC. Never give your own files to
   a colleague (from v0.23 settings.json holds your team name).
2. Double-click `start_questline.bat`, or in cmd: `python quest_tracker.py`.
3. Work PC (checked): Python 3.10 with PySide6 Essentials + Addons. To re-check:
   in cmd: `python -c "import sys, PySide6; print(sys.version, PySide6.__version__)"`.
4. Optional: run `python -m unittest discover -s tests` from the folder.
