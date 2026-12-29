#!/usr/bin/python3
"""Prints the files selected in the front Files window as JSON: {"paths": [...], "missing": n}. Reads only; changes nothing."""
import json, os, re, sys, time
import gi; gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, Gio, GLib
from urllib.parse import unquote, urlsplit
S, END = Atspi.StateType, time.time() + 2.5

def kids(o): return [c for c in (o.get_child_at_index(i) for i in range(o.get_child_count())) if c]

def scan(o, names, labels, depth=0):
    if depth > 40 or time.time() > END: return
    role, st = o.get_role_name(), o.get_state_set()
    # "list item" is left out on purpose: the sidebar's open folder always counts as selected
    if role in ("table cell", "table row", "tree item") and st.contains(S.SELECTED) and st.contains(S.SHOWING):
        n = o.get_name() or first_name(o)
        if n and "/" not in n and n not in names: names.append(n)
        return
    if role == "label" and o.get_name(): labels.append(o.get_name())
    for c in kids(o): scan(c, names, labels, depth + 1)

def first_name(o, depth=0):
    for c in kids(o):
        n = c.get_name() or (first_name(c, depth + 1) if depth < 6 else "")
        if n: return n
    return ""

def folders():
    v = Gio.bus_get_sync(Gio.BusType.SESSION).call_sync("org.freedesktop.FileManager1", "/org/freedesktop/FileManager1", "org.freedesktop.DBus.Properties", "Get",
        GLib.Variant("(ss)", ("org.freedesktop.FileManager1", "OpenWindowsWithLocations")), None, Gio.DBusCallFlags.NO_AUTO_START, 1000, None).unpack()[0]
    return [unquote(urlsplit(u).path) for us in v.values() for u in us if u.startswith("file://")]

def count(label):
    """How many items the Files window says are selected, e.g. '2 folders selected (containing 9 items), 3 other items selected'."""
    return sum(int(n.replace(",", "")) for n in re.findall(r"([\d,]+) (?:other )?(?:items?|files?|folders?) selected", label)) + len(re.findall(r"\u201d selected", label))

def main(title):
    desk = Atspi.get_desktop(0)
    frames = [f for a in kids(desk) if "nautilus" in (a.get_name() or "").lower() for f in kids(a)]
    front = [f for f in frames if f.get_state_set().contains(S.ACTIVE)] or [f for f in frames if f.get_name() == title]
    names, labels = [], []
    if front: scan(front[0], names, labels)
    if not names: here = [d for d in dict.fromkeys(folders()) if os.path.basename(d.rstrip("/")) == title]; return {"paths": [], "missing": max([count(l) for l in labels] + [0]), "folder": here[0] if len(here) == 1 else None}
    # the open folder that holds every selected name; the one named in the title wins
    hold = [d for d in dict.fromkeys(folders()) if all(os.path.lexists(os.path.join(d, n)) for n in names)]
    hold.sort(key=lambda d: (os.path.basename(d.rstrip("/")) or "/") != title)
    total = max([count(l) for l in labels] + [len(names)])
    if not hold: return {"paths": [], "missing": len(names)}
    return {"paths": [os.path.join(hold[0], n) for n in names], "missing": max(0, total - len(names))}

if __name__ == "__main__": print(json.dumps(main(sys.argv[1] if len(sys.argv) > 1 else "")))
