"""Search (Phase 15, Ctrl+F): find quests in every chapter by title, notes and tasks.
No Qt here, so it is easy to test. The window is in search_ui.py."""

LIMIT = 200          # more hits than this are not shown (type more words to narrow it down)


def _snippet(text, word, width=60):
    """A short piece of text around the first place `word` appears."""
    i = text.lower().find(word)
    if i < 0:
        return ""
    start = max(0, i - width // 3)
    piece = " ".join(text[start:start + width].split())
    return ("…" if start else "") + piece + ("…" if start + width < len(text) else "")


def find(store, text, limit=LIMIT):
    """Quests where every typed word appears in the title, the notes or a task (any case).
    Returns [{"id", "title", "chapter", "where", "snippet", "done"}], open quests first and
    title hits before notes / task hits, in chapter order."""
    words = text.lower().split()
    if not words:
        return []
    order = {c["id"]: i for i, c in enumerate(store.chapters)}
    names = {c["id"]: c["name"] for c in store.chapters}
    hits = []
    for q in store.quests.values():
        title = q["title"]
        notes = q.get("desc") or ""
        extra = [q.get("done_when") or "", q.get("result") or ""]     # v0.24.3
        tasks = [t["text"] for t in q.get("subtasks", [])]
        alltext = " ".join([title, notes] + tasks + extra).lower()
        if not all(w in alltext for w in words):
            continue
        first = words[0]
        if all(w in title.lower() for w in words):
            where, snip = "title", ""
        elif first in notes.lower():
            where, snip = "notes", _snippet(notes, first)
        else:
            task = next((t for t in tasks if first in t.lower()), None)
            box = next((b for b in extra if first in b.lower()), None)
            if task:
                where, snip = "task", _snippet(task, first)
            elif box:
                where, snip = "notes", _snippet(box, first)
            else:
                where, snip = "notes", ""
        hits.append({"id": q["id"], "title": title, "chapter": names.get(q["chapter"], ""),
                     "where": where, "snippet": snip, "done": q["done"],
                     "cancelled": bool(q.get("cancelled")),
                     "_sort": (bool(q["done"] or q.get("cancelled")), where != "title", order.get(q["chapter"], 99),
                               q["y"], q["x"])})
    hits.sort(key=lambda h: h["_sort"])
    for h in hits:
        del h["_sort"]
    return hits[:limit]
