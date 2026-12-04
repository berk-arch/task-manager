"""Export backup (Phase 15): a dated copy of quests.json in a folder you choose.
No Qt here; the main window asks for the folder (window_day.export_backup)."""
import os
import shutil


def backup_name(now):
    return "quests_backup_%s.json" % now.strftime("%Y-%m-%d_%H%M")


def export(src, folder, now):
    """Copy the saved quests file `src` into `folder`. A second backup in the same minute
    gets _2, _3 ... so nothing is overwritten. Returns the new file's path."""
    name = backup_name(now)
    path = os.path.join(folder, name)
    n = 2
    while os.path.exists(path):
        path = os.path.join(folder, name.replace(".json", "_%d.json" % n))
        n += 1
    shutil.copyfile(src, path)
    return path
