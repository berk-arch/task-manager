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

## Installing openpyxl (for the Excel report, Ctrl+E)

The Excel export needs one small library, **openpyxl** (it needs **et_xmlfile**). Everything
else in Questline works without it. On a PC without internet, install it like this:

1. **On a PC with internet**, in a terminal (any Python 3):

   ```
   python -m pip download openpyxl==3.1.5 --only-binary=:all: -d openpyxl_files
   ```

   This puts two files in the folder `openpyxl_files`:
   `openpyxl-3.1.5-py2.py3-none-any.whl` and `et_xmlfile-2.0.0-py3-none-any.whl`.
   (Or download the same two files by hand from pypi.org/project/openpyxl and
   pypi.org/project/et-xmlfile, "Download files".)
2. **Copy the folder** to the offline PC with a USB stick, e.g. to `C:\openpyxl_files`.
3. **In Spyder's console** on the offline PC, type:

   ```
   %pip install --no-index --find-links C:\openpyxl_files openpyxl
   ```

4. **Restart Spyder's console** (Consoles → Restart kernel), then check:
   `import openpyxl; print(openpyxl.__version__)` should print `3.1.5`.

If `%pip` is blocked by your company's IT rules, ask IT to install these two files.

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
| `questline/focus.py`, `focus_ui.py` | Daily focus and the morning window |
| `questline/endday.py`, `endday_ui.py` | End of day and the day log |
| `questline/report.py`, `report_ui.py` | The Excel report for your supervisor (Ctrl+E) |
| `tests/` | Unit and UI tests |
| `archive/` | Earlier single-file versions |
| `ROADMAP.md` | What's done and what's next |
