#!/usr/bin/python3
"""Prints the files selected in the front window of a file manager as JSON: {"paths": [...],
"missing": n, "folder": ...}. Reads only; changes nothing.
Usage: selected.py TITLE [PID WM_CLASS]. Files (Nautilus) says itself which folders are open; the
others don't, so there the folder has to fit everything the window shows."""

import json, os, re, sys, time
import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, Gio, GLib
from urllib.parse import unquote, urlsplit

S, END = Atspi.StateType, time.time() + 2.5


def kids(o):
    return [c for c in (o.get_child_at_index(i) for i in range(o.get_child_count())) if c]


def scan(o, names, labels, depth=0):
    if depth > 40 or time.time() > END:
        return
    role, st = o.get_role_name(), o.get_state_set()
    # "list item" is left out on purpose: the sidebar's open folder always counts as selected
    if (
        role in ("table cell", "table row", "tree item")
        and st.contains(S.SELECTED)
        and st.contains(S.SHOWING)
    ):
        n = o.get_name() or first_name(o)
        if n and "/" not in n and n not in names:
            names.append(n)
        return
    if role == "label" and o.get_name():
        labels.append(o.get_name())
    for c in kids(o):
        scan(c, names, labels, depth + 1)


def first_name(o, depth=0):
    for c in kids(o):
        n = c.get_name() or (first_name(c, depth + 1) if depth < 6 else "")
        if n:
            return n
    return ""


def folders():
    v = (
        Gio.bus_get_sync(Gio.BusType.SESSION)
        .call_sync(
            "org.freedesktop.FileManager1",
            "/org/freedesktop/FileManager1",
            "org.freedesktop.DBus.Properties",
            "Get",
            GLib.Variant("(ss)", ("org.freedesktop.FileManager1", "OpenWindowsWithLocations")),
            None,
            Gio.DBusCallFlags.NO_AUTO_START,
            1000,
            None,
        )
        .unpack()[0]
    )
    return [unquote(urlsplit(u).path) for us in v.values() for u in us if u.startswith("file://")]


def count(label):
    """How many items the Files window says are selected, e.g. '2 folders selected (containing 9
    items), 3 other items selected'."""
    return sum(
        int(n.replace(",", ""))
        for n in re.findall(r"([\d,]+) (?:other )?(?:items?|files?|folders?) selected", label)
    ) + len(re.findall(r"\u201d selected", label))


# what a file is in Nemo, Caja, Thunar and Dolphin
ITEMS = (
    "icon",
    "table cell",
    "table row",
    "tree item",
    "list item",
    "canvas",
)


def shown(frame):
    """([(how large, [([names in one row], is it picked)])] for every list in the window, the
    largest first, and whether all of it was read). The bar at the side is a list too, but a small
    one."""
    lists, line = {}, [(frame, None, 0)]
    while line and time.time() < END - 0.9:
        o, above, deep = line.pop(0)
        try:
            role, st = o.get_role_name(), o.get_state_set()
            if role in ITEMS and above is not None:
                box, cells = lists.setdefault(id(above), (above, []))
                n = o.get_name() or first_name(o)
                # also what is scrolled out of sight: a selection goes as a whole
                cells.append((o.get_index_in_parent(), n, st.contains(S.SELECTED)))
                continue
            if deep and not st.contains(S.SHOWING):
                continue
            if deep < 40:
                line += [(c, o, deep + 1) for c in kids(o)]
        except GLib.Error:
            continue  # it went away meanwhile
    out = []
    for box, cells in lists.values():
        try:
            a = box.get_extents(Atspi.CoordType.WINDOW)
            size = a.width * a.height
        except GLib.Error:
            size = 0
        try:
            wide = (
                max(1, Atspi.Table.get_n_columns(box))
                if box.get_role_name() in ("table", "tree table")
                else 1
            )
        except GLib.Error:
            wide = 1
        rows = {}
        for i, n, on in cells:
            r = rows.setdefault(i // wide if wide > 1 else i, ([], []))
            n and r[0].append(n)
            r[1].append(on)
        out.append((size, [(names, any(on)) for names, on in rows.values() if names]))
    return sorted(out, key=lambda l: -l[0]), not line


def fitting(rows, folder):
    """[(file name, is it picked)] when every row the window shows is in this folder, else None. The
    other columns of a row, such as the size, are no names."""
    try:
        have = set(os.listdir(folder))
    except OSError:
        return None
    out = [(next((n for n in names if n in have), None), on) for names, on in rows]
    return out if out and all(n for n, _ in out) else None


BEHIND = r" [-\u2013\u2014] (Thunar|Dolphin|Nemo|Caja|PCManFM(-Qt)?|File Manager|File Browser)$"


def places(title, pid=0, home=None):
    """(folders the window or its program names itself, what the open folder is called)."""
    home = home or os.path.expanduser("~")
    name = re.sub(BEHIND, "", title).strip()
    full = re.search(r"(?:^| - )(~?/.*)$", name)
    if full:
        return [os.path.expanduser(full[1])], os.path.basename(full[1].rstrip("/"))
    said = [home] if name in ("Home", os.path.basename(home), "Home Folder") else []
    try:
        for a in open(f"/proc/{int(pid)}/cmdline", "rb").read().split(b"\0")[1:]:
            a = a.decode(errors="ignore")
            a = unquote(urlsplit(a).path) if a.startswith("file://") else a
            if a.startswith("/") and os.path.basename(a.rstrip("/")) == name:
                said.append(a)
    except (OSError, ValueError):
        pass
    return said, name


def called(name, tops, end):
    """(every folder with this name, whether all places were looked at)."""
    out, line = [], list(tops)
    while line:
        if time.time() > end:
            return out, False
        d = line.pop(0)
        try:
            with os.scandir(d) as all:
                for e in all:
                    if e.name in ("node_modules", "snap") or not e.is_dir(follow_symlinks=False):
                        continue
                    if e.name == name:
                        out.append(e.path)
                    if not e.name.startswith("."):
                        line.append(e.path)
        except OSError:
            pass
    return out, True


def elsewhere(frame, title, pid=0, home=None):
    """Nemo, Caja, Thunar, Dolphin: the one folder that holds all the window shows. When two do, or
    not everything could be looked at, nothing is guessed."""
    all, read = shown(frame)
    lists = [rows for _, rows in all if rows]
    said, name = places(title, pid, home)
    home = home or os.path.expanduser("~")
    me = os.path.basename(home)

    def among(folders):
        for rows in lists:
            hit = {os.path.realpath(d): (d, f) for d in folders if (f := fitting(rows, d))}
            if hit:
                return list(hit.values())
        return []

    hit = among(said)
    if not hit and name:
        found, whole = called(name, [home, f"/media/{me}", f"/run/media/{me}", "/mnt"], END)
        hit = among(found) if whole else []
    if read and len(hit) == 1:
        folder, files = hit[0]
        picked = [n for n, on in files if on]
        return {
            "paths": [os.path.join(folder, n) for n in picked],
            "missing": 0,
            "folder": None if picked else folder,
        }
    return {"paths": [], "missing": sum(on for _, on in lists[0]) if lists else 0, "folder": None}


def window(title, pid):
    """The window of this program that is in front."""
    all = []
    for a in kids(Atspi.get_desktop(0)):
        try:
            if a.get_process_id() == pid:
                all += kids(a)
        except GLib.Error:
            continue
    return next((f for f in all if f.get_state_set().contains(S.ACTIVE)), None) or next(
        (f for f in all if f.get_name() == title), None
    )


def main(title, pid=0, cls="nautilus"):
    if "nautilus" not in cls.lower():
        f = window(title, pid)
        return elsewhere(f, title, pid) if f else {"paths": [], "missing": 0, "folder": None}
    desk = Atspi.get_desktop(0)
    frames = [f for a in kids(desk) if "nautilus" in (a.get_name() or "").lower() for f in kids(a)]
    front = [f for f in frames if f.get_state_set().contains(S.ACTIVE)] or [
        f for f in frames if f.get_name() == title
    ]
    names, labels = [], []
    if front:
        scan(front[0], names, labels)
    if not names:
        here = [d for d in dict.fromkeys(folders()) if os.path.basename(d.rstrip("/")) == title]
        return {
            "paths": [],
            "missing": max([count(l) for l in labels] + [0]),
            "folder": here[0] if len(here) == 1 else None,
        }
    # the open folder that holds every selected name; the one named in the title wins
    hold = [
        d
        for d in dict.fromkeys(folders())
        if all(os.path.lexists(os.path.join(d, n)) for n in names)
    ]
    hold.sort(key=lambda d: (os.path.basename(d.rstrip("/")) or "/") != title)
    total = max([count(l) for l in labels] + [len(names)])
    if not hold:
        return {"paths": [], "missing": len(names)}
    return {
        "paths": [os.path.join(hold[0], n) for n in names],
        "missing": max(0, total - len(names)),
    }


if __name__ == "__main__":
    print(
        json.dumps(
            main(
                sys.argv[1] if len(sys.argv) > 1 else "",
                *([int(sys.argv[2] or 0), sys.argv[3]] if len(sys.argv) > 3 else []),
            )
        )
    )
