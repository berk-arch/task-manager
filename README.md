# task-manager

Simple python based program which helps monitor, manage and follow your work or everyday tasks.

**Questline** shows your tasks as a quest map. Quests unlock each other, side quests hang below
them, and each quest can have a deadline, an importance level, a category and a checklist.
It runs fully offline and needs only Python and PySide6.

## Run

```
pip install PySide6        # once (or use an Anaconda / Spyder install that already has it)
python quest_tracker.py
```

In Spyder, open `quest_tracker.py` and press **F5**. Press **F1** in the app for all shortcuts.

Your data is saved next to the program in `quests.json`, with a backup in `quests.json.bak`.
These files are personal and are not part of this repository (see `.gitignore`).

## Tests

```
python -m unittest discover -s tests
```

## Layout

| Path | What |
| --- | --- |
| `quest_tracker.py` | Start here (run this file) |
| `questline/store.py` | Data, rules, saving, undo history (no Qt) |
| `questline/window.py` | Main window |
| `questline/map_items.py` | Quest cards, links, map view |
| `questline/dialogs.py` | Deadline picker |
| `questline/textfit.py` | Fitting long titles (wrap, shrink, "…") |
| `questline/templates.py` | Ready-made questlines (+ Chapter → From a template) |
| `questline/mini.py` | Always-on-top mini window (Ctrl+M) |
| `questline/settings.py` | Window positions & options (`settings.json`) |
| `questline/help.py` | Shortcuts window (F1) |
| `tests/` | Unit and UI tests |
| `archive/` | Earlier single-file versions |
| `ROADMAP.md` | What's done and what's next |
