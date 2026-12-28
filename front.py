#!/usr/bin/python3
"""Asks the app in front, whatever it is, what it shows: a page or file address, else its text. Prints JSON. Reads only; changes nothing.
Usage: front.py PID TITLE WM_CLASS"""
import json, os, re, sys, time
import gi; gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, Gio
S, END = Atspi.StateType, time.time() + 2.2
TEXTS = ("terminal", "text", "document text", "entry", "paragraph")

def kids(o):
    try: n = min(o.get_child_count(), 400)
    except Exception: return []
    out = []
    for i in range(n):
        try: c = o.get_child_at_index(i)
        except Exception: continue
        if c: out.append(c)
    return out

def address(o):
    for name in ("DocURL", "URI", "DocURI"):
        try: u = o.get_document_attribute_value(name)
        except Exception: return None
        if u and u.startswith(("http://", "https://", "file://")): return u
    return None

PAGE = [None]   # of a document, as its viewer counts
def look(top):
    """Breadth first, so the page itself comes before frames and adverts inside it."""
    line, url, best = [(top, 0)], None, (0, "")
    while line and time.time() < END:
        o, deep = line.pop(0)
        try: role, st = o.get_role_name(), o.get_state_set()
        except Exception: continue
        if deep and not st.contains(S.SHOWING): continue
        if role.startswith("document"):
            u = address(o)
            if u: return u, ""
        if o.get_name() == "page-label-entry":   # Evince: "3", and beside it "of 5" or "(7 of 9)" when pages have other names
            try:
                p = o.get_parent(); near = [Atspi.Text.get_text(p.get_child_at_index(i), 0, 30) for i in range(p.get_child_count())]
                n = next((re.search(r"\((\d+) ", t) for t in near if re.search(r"\((\d+) ", t)), None) or re.fullmatch(r"\d+", near[0].strip()); PAGE[0] = int(n[n.re.groups]) if n else None
            except Exception: pass
        if role in ("terminal", "text", "document text") and st.contains(S.MULTI_LINE) or role == "terminal":
            try:
                t = Atspi.Text.get_text(o, 0, min(Atspi.Text.get_character_count(o), 200000)).strip("\n ")
                if len(t) > best[0]: best = (len(t), t)
            except Exception: pass
        if deep < 30: line += [(c, deep + 1) for c in kids(o)]
    return url, best[1]

def app_name(cls):
    """The name in the app menu, e.g. 'Signal' for signal-desktop."""
    c = cls.lower()
    for a in Gio.AppInfo.get_all():
        i = (a.get_id() or "").lower().removesuffix(".desktop")
        if c and c in (i, (a.get_startup_wm_class() or "").lower(), i.split(".")[-1], i.split("_")[-1]): return a.get_name()
    return ""

def main(pid, title, cls):
    desk, frames = Atspi.get_desktop(0), []
    for a in kids(desk):
        try: same = a.get_process_id() == pid
        except Exception: continue
        frames += [(same, f) for f in kids(a) if same or (title and f.get_name() == title)]
    hit = [f for _, f in frames if title and f.get_name() == title] or [f for s, f in frames if s and f.get_state_set().contains(S.ACTIVE)] or ([f for s, f in frames if s] if len([1 for s, _ in frames if s]) == 1 else [])
    url, text = look(hit[0]) if hit else (None, "")
    return {"url": url, "text": text, "app": app_name(cls), "page": PAGE[0], "seen": bool(hit)}

if __name__ == "__main__": print(json.dumps(main(int(sys.argv[1] or 0), sys.argv[2], sys.argv[3])))
