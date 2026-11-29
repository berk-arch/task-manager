# Questline: notes for Claude

Questline is an offline, quest-style task tracker (PySide6). The owner is new to Claude Code and
prefers plain language: explain what changed and why, without jargon.

## Hard rules

- **It runs on an offline work PC**: Spyder, Python **3.10**, PySide6 Essentials + Addons,
  no internet, no pip.
  - Use only the **standard library + PySide6**.
  - Keep the code Python 3.10 compatible.
  - The app must still start with F5 in Spyder: reuse an existing QApplication, and never call
    `sys.exit`.
- **The GitHub repo is public** (berk-arch/task-manager, branch `main`).
  - **Never commit personal data:** `quests.json*`, `settings.json`, `questline_log.txt`,
    `archive/*.json`. They are git-ignored; keep it that way.
  - `demo/` stays uncommitted.
  - Commit messages end with the Co-Authored-By line from the session's attribution note.
  - **Push only when the owner says so**, with a version tag (`git tag -a vX.Y`). Push in a
    visible terminal tab, because Git Credential Manager may need a browser sign-in. Then
    check with `git ls-remote`.
- **Work phase by phase from ROADMAP.md** ("Order of the remaining phases").
  - Build one phase, commit it locally, then show the result and ask before pushing.
  - Don't start the next phase unasked.
  - New requests go into the roadmap first; show it to the owner before building.

## Code map

- `quest_tracker.py`: the file you run.
- `questline/` modules:
  - `store.py`: data, rules, file format and migration. No Qt.
  - `window.py`: the main window.
  - `mini.py`: the always-on-top mini window.
  - `map_items.py`: the quest map.
  - `editors.py`: the title box and the task / chapter lists.
  - `focus.py` + `focus_ui.py`: daily focus.
  - `reminders.py` + `reminders_ui.py`: reminders.
  - `settings.py`: settings.json.
  - `help.py`: the F1 window. Add new shortcuts there.
- **Data format:** `config.SCHEMA_VERSION`. When the layout of quests.json changes:
  - bump it;
  - fill defaults in `store.migrate`;
  - the old file is kept as `quests.json.vN.bak` automatically.
- **Undo:** whole-state JSON snapshots.
  - Call `schedule_refresh()` (or `commit()`) after every data change.
  - Things that must never be undone (`reminded`, `daily`) are left out of `Store.snapshot()`.

## Checking work

Use `D:\Anaconda\python.exe` (it has PySide6). Run with `QT_QPA_PLATFORM=offscreen`,
`QT_QPA_FONTDIR=C:\Windows\Fonts` and `PYTHONIOENCODING=utf-8`, and run the tests with a timeout.

- Tests: `python -m unittest discover -s tests` (about 20 s; add a `tests/test_phaseN.py` per phase).
- Lint: `python -m pyflakes questline tests`
- 3.10 syntax: `ast.parse(source, feature_version=(3, 10))` on every `.py` file.
- **Screenshots:** for UI changes, render offscreen with `widget.grab()`, look at them, and send
  them to the owner.
- **Time-based features:** pass a fake `now` and keep them testable.
- **Dialogs:** a dialog that opens by itself must not be modal (`exec()` blocks the tests).
