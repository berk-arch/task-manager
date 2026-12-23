# Questline: notes for Claude

Questline is an offline, quest-style task tracker (PySide6). The owner is new to Claude Code and
prefers plain language: explain what changed and why, without jargon.

## Hard rules

- **It runs on an offline work PC**: Python **3.10**, PySide6 Essentials + Addons,
  no internet, no pip. The owner starts it from **cmd** (`python quest_tracker.py`) or with
  `start_questline.bat` (pythonw, no console window). Spyder is not used (2026-12-10): don't
  mention it in guides or plans.
  - Use only the **standard library + PySide6 + openpyxl** (openpyxl only for the Excel report,
    imported when exporting; the app must still start without it).
  - **Before using any other library, ask the owner** and say whether it makes the code
    simpler; the owner decides and installs it on the offline PC by hand.
  - The work PC has Excel (Microsoft Office). This dev PC has only LibreOffice: check Excel
    files there, and ask the owner to confirm in real Excel.
  - Keep the code Python 3.10 compatible.
  - Reuse an existing QApplication (the tests make one), and never call
    `sys.exit`.
- **The GitHub repo is public** (berk-arch/task-manager, branch `main`).
  - **Never commit personal data:** `quests.json*`, `settings.json`, `questline_log.txt`,
    `archive/*.json`. They are git-ignored; keep it that way.
  - `demo/` stays uncommitted.
  - The local branch `demo-team` (v0.23.10, the demo team) is **never pushed**; `demo_team/` is
    git-ignored. Push only `main` and the version tag.
  - Commit messages end with the Co-Authored-By line from the session's attribution note.
  - **Push only when the owner says so**, with a version tag (`git tag -a vX.Y`). Push in a
    visible terminal tab, because Git Credential Manager may need a browser sign-in. Then
    check with `git ls-remote`.
- **Work version by version from ROADMAP.md** ("Versions: what's done and what's next").
  The owner found phases and versions hard to keep apart, so since 2026-12-10 the plan uses
  **version numbers only**. Don't say "Phase N" for new work; old phase numbers appear only
  in brackets as history.
  - One version = one step: build it, bump `config.VERSION`, commit locally, show the result,
    and ask before pushing it with its tag. Small fixes after a push: `vX.Y.Z`.
  - A big feature keeps one version and numbers its steps with the third number: the team
    feature is v0.23, then v0.23.1, v0.23.2... (each step built, shown and pushed on its own).
  - Don't start the next version unasked.
  - New requests go into the roadmap first, as a new or existing version; show it to the
    owner before building.
  - New test files are named after the version: `tests/test_v0_22.py`.

## Code map

- `quest_tracker.py`: the file you run.
- `questline/` modules:
  - `store.py`: data, rules, file format and migration. No Qt.
  - `window.py`: the main window's core (start-up, save / undo, building the window, refresh).
    Split by area in v0.17; each part is a mixin class that `MainWindow` inherits:
    `window_panel.py` (quest panel), `window_chapters.py` (chapter list), `window_map.py`
    (map drawing, selection, keys like Enter / F2), `window_menus.py` (right-click menus),
    `window_day.py` (tray, reminders, focus, end of day, report, backup),
    `window_layout.py` (side by side / tall layout for a vertical monitor, v0.19),
    `window_calendar.py` (switching map / calendar, what the chips do, v0.21),
    `window_eggs.py` (easter eggs, v0.22),
    `window_team.py` (the team: joining, Team window Ctrl+T, regular checks, v0.23),
    `window_team_mail.py` (sending quests, answers, the outbox, what undo keeps, v0.23.1;
    send back / ask for help notes, v0.23.7),
    `window_admin.py` (the admin password windows, v0.23.5).
  - `mini.py`: the always-on-top mini window.
  - `motion.py`: small animations (v0.24): one shared frame timer, the app-wide button /
    window hook, the sliding status line. `motion.run` jumps to the end in Calm mode, and the
    tests switch animations off (`tests/base.py`); `test_v0_24` turns them on with a fake clock.
  - `donewhen_ui.py`: the Done when / Result boxes in the quest panel (v0.24.3).
  - `calview.py` + `calview_ui.py`: the calendar view (Ctrl+K). Only worked out while it shows.
  - `timeline.py` + `timeline_ui.py`: the milestone timeline (Ctrl+L, v0.27), same rule. The 📅
    button's menu and `show_page("map" / "cal" / "time")` are in `window_calendar.py`.
  - `progress.py` + `progress_ui.py`: the Progress page (Ctrl+P, v0.25): quests closed,
    productivity and feeling over time. Only worked out while it is open. `progress_tracks.py`:
    the nine extra tracks of the "Show:" chart (v0.25.1); only the chosen one is worked out.
  - `eggs.py` + `eggs_ui.py`: easter eggs. Hidden on purpose: keep them out of F1 help.
  - `overview.py` + `overview_ui.py`: the team overview (v0.23.4): Share... and Their quests.
  - `teamlock.py` + `admin_ui.py`: the admin password and the locked shared files (v0.23.5),
    standard library only. The password is never saved; sent quests stay unlocked.
  - `teamreport.py`: the admin's team Excel report (v0.23.6); the Excel look shared with the
    Ctrl+E report is `report.Kit` and `report.supervisor_cells`.
  - `team.py` + `team_ui.py` + `team_link.py`: the shared team folder (v0.23). **Every access to
    the team folder goes through `TeamLink.run` (background thread, 10 s time limit)**, never
    directly from the window: a slow network folder must never make a click wait.
  - `map_items.py`: the quest map.
  - `editors.py`: the title box and the task / chapter lists.
  - `focus.py` + `focus_ui.py`: daily focus.
  - `endday.py` + `endday_ui.py`: end of day and the day log (`questline_log.txt`).
  - `report.py` + `report_ui.py`: the Excel report (Ctrl+E), written with openpyxl.
  - `daycount.py`: day numbers (opened / closed / cancelled) for the day log and the report.
  - `reminders.py` + `reminders_ui.py`: reminders.
  - `settings.py`: settings.json.
  - `search.py` + `search_ui.py`: search all chapters (Ctrl+F).
  - `backup.py`: Export backup (Ctrl+Shift+S), a dated copy of quests.json.
  - `help.py`: the F1 window. Add new shortcuts there.
  - `parts.py` + `parts_ui.py`: the name of every part (tooltips, the F1 "Parts" page).
    New widgets that are a visible part get a name there (`parts.label`).
- `theme.py` + `themepick.py`: colours (v0.26: a dark and a light set with the same names).
  `quest_tracker.py` calls `themepick.pick()` before importing the rest, so a new choice shows
  after a restart. New colours go in **both** sets in `theme.py`, never straight into a file.
- `tools/size_check.py`: times saving, undo and redraw on fake data (2,000 quests by default).
- **Data format:** `config.SCHEMA_VERSION`. When the layout of quests.json changes:
  - bump it;
  - fill defaults in `store.migrate`;
  - the old file is kept as `quests.json.vN.bak` automatically.
- **Undo:** whole-state JSON snapshots.
  - Call `schedule_refresh()` (or `commit()`) after every data change.
  - Things that must never be undone (`reminded`, `daily`) are left out of `Store.snapshot()`.

## Size and speed guardrails

The owner asked to be warned **before** building anything that would make Questline slow, heavy,
crowded, or need internet. Say what it would cost and when it would be felt, offer a lighter way,
and let them decide.

**Where the limits are.** Measured with `tools/size_check.py` (2026-11-29, fast home PC; the work
PC may be 2-3x slower):

| Quests (per chapter) | One change | Save | quests.json |
| --- | --- | --- | --- |
| 500 (100) | 72 ms | 40 ms | 0.5 MB |
| 2,000 (200) | 187 ms | 118 ms | 2 MB |
| 5,000 (300) | 362 ms (SLOW) | 296 ms | 4.9 MB |

The owner had 55 quests (39 KB) at that time. Above about 300 ms per change, clicks feel sluggish.

**Rules that keep it fast:**
- **Every change** rewrites the whole quests.json, takes an undo snapshot, and redraws the map
  and mini window. Never add work that grows with the number of quests to that path, such as
  scanning all quests twice or extra full rewrites.
- **Data that only grows goes in its own file, not quests.json.** That means logs, history and
  statistics, like the day log `questline_log.txt`.
- **Undo memory is capped:** `UNDO_MAX_MB` (40 MB), always keeping `UNDO_MIN_STEPS` (10).
  Don't raise it without measuring.
- **New features go in their own module** (like `focus.py` + `focus_ui.py`); `window.py` only
  wires them in.
  - When a file passes about **2,500 lines**, propose splitting it before adding more.
  - After the v0.17 split the biggest window file is `window_panel.py`, about 680
    lines; `window.py` is about 520.
- **Top bar is nearly full.** Before adding another button, consider a menu or the right-click menu.
- **Run `python tools/size_check.py`** after a version that touches saving, undo, the map or the
  mini window, and report any SLOW line.

**What to do when a limit is reached** (do these only when needed; ask first):
- **Saving slow:** write compact JSON (no indent, about half the size), or move quests done long
  ago into a yearly archive file.
- **Map slow:** the map already redraws only the cards that changed (v0.17, `card_key` in
  `map_items.py`); arrows are always redrawn. Next step would be redrawing only changed arrows.
- **A file too big:** split it by area, the way `window.py` was split in v0.17.

## Checking work

Use `D:\Anaconda\python.exe` (it has PySide6). Run with `QT_QPA_PLATFORM=offscreen`,
`QT_QPA_FONTDIR=C:\Windows\Fonts` and `PYTHONIOENCODING=utf-8`, and run the tests with a timeout.

- Tests: `python tests/run.py` (quiet: only failures and one summary line; about 70 s).
  While building, run only that version's tests: `python tests/run.py --only v0_24` (seconds);
  run the full set once before each commit. `--slow 15` lists the slowest tests.
- **Keep the tests compact** (v0.23.11, the owner asked for fewer tokens):
  - a new file is `tests/test_vX_Y.py` (older ones are `test_phaseN.py`) and starts with
    `from base import app, pump, tmp_dir` (`tests/base.py`: Qt offscreen, paths, the style,
    no_block). Don't copy the old ~20-line start into a file again.
  - temporary folders: `tmp_dir(self)` (removed by itself), no tearDown just for that.
  - one test per behaviour; reuse a window's helper class (e.g. `WindowCase`, `TwoCase`)
    instead of building the setup again; don't test the exact wording of a label.
  - never call `app.setStyleSheet` inside a test: it restyles every window made so far
    (one test took 75 s because of it). `tests/base.py` sets the style once.
- Lint: `python -m pyflakes questline tests`
- 3.10 syntax: `ast.parse(source, feature_version=(3, 10))` on every `.py` file.
- **Screenshots:** for UI changes, render offscreen with `widget.grab()`, look at them, and send
  them to the owner.
- **Time-based features:** pass a fake `now` and keep them testable.
- **Dialogs:** a dialog that opens by itself must not be modal (`exec()` blocks the tests).
  `tests/base.py` calls `no_block.install()` (`tests/no_block.py`): a blocking dialog in a test
  answers "cancel" at once and the test fails with its title, instead of hanging the run. A test
  that needs an answer replaces the function (e.g. `w.ask = lambda *a, **k: "Title"`).
