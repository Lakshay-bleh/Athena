#!/usr/bin/python3
"""Asks the app in front, whatever it is, what it shows: a page or file address, else its text.
Prints JSON: also the page, slide, sheet or line somebody is at. Reads only; changes nothing.
Usage: front.py PID TITLE WM_CLASS [name|wake [APP_ID]]. name: only what the window is called. wake:
also ask apps made with Chromium, which answer a little later."""

import json, os, re, sys, time
import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, Gio

S, END = Atspi.StateType, time.time() + 2.2


def kids(o):
    try:
        n = min(o.get_child_count(), 400)
    except Exception:
        return []
    out = []
    for i in range(n):
        try:
            c = o.get_child_at_index(i)
        except Exception:
            continue
        if c:
            out.append(c)
    return out


def address(o):
    for name in ("DocURL", "URI", "DocURI"):
        try:
            u = o.get_document_attribute_value(name)
        except Exception:
            return None
        if u and u.startswith(("http://", "https://", "file://")):
            return u
    return None


MAIL = ("mailbox:", "imap:", "imaps:", "news:", "nntp:", "ews:", "owl:")
# the page of a document, as its viewer counts; and the rest of what is found
PAGE, SAID = (
    [None],
    {},
)


def words(o, deep=0):
    """The text of a page, in reading order. An inner element shows as one odd sign in the text
    around it."""
    out, part = [], 0
    try:
        t = Atspi.Text.get_text(o, 0, min(Atspi.Text.get_character_count(o), 100000))
    except Exception:
        t = ""
    inner = kids(o) if deep < 25 and time.time() < END else []
    if "\ufffc" not in t:
        return (
            t
            if t.strip()
            else "\n".join(w for w in (words(c, deep + 1) for c in inner) if w.strip())
        )
    for piece in re.split("(\ufffc)", t):
        out.append(
            words(inner[part], deep + 1) + "\n"
            if part < len(inner) and piece == "\ufffc"
            else piece
            if piece != "\ufffc"
            else ""
        )
        part += piece == "\ufffc"
    return "".join(out)


def share(o, whole):
    """How much of the window it fills. A chat's little writing box is not what the window shows."""
    try:
        a, b = o.get_extents(Atspi.CoordType.WINDOW), whole.get_extents(Atspi.CoordType.WINDOW)
        return a.width * a.height / (b.width * b.height)
    except Exception:
        return 0


# "Page 3 of 10", in any language that counts in this order; "12 words, 80 characters" isn't it
COUNT = re.compile(r"\D+(\d+)\b\D+(\d+)\b")


def counted(bar):
    """LibreOffice writes where you are as the first thing in its status bar."""
    t = next(
        (t for c in kids(bar) for t in (c.get_name(), *(k.get_name() for k in kids(c)[:3])) if t),
        "",
    )
    m = COUNT.match(t)
    return int(m[1]) if m and 0 < int(m[1]) <= int(m[2]) else None


def marked(page):
    """The words somebody has picked on a web page. Only a moment is spent on it."""
    line, end = [page], min(END, time.time() + 0.4)
    while line and time.time() < end:
        o = line.pop(0)
        try:
            if not o.get_state_set().contains(S.SHOWING):
                continue
            if Atspi.Text.get_n_selections(o):
                a = Atspi.Text.get_selection(o, 0)
                t = Atspi.Text.get_text(o, a.start_offset, min(a.end_offset, a.start_offset + 2000))
                if t.strip() and "\ufffc" not in t:
                    return t  # that sign stands for a part inside, which is asked by itself
        except Exception:
            pass  # this part has no text
        line += kids(o)
    return None


OFFICE = False


def look(top):
    """Breadth first, so the page itself comes before frames and adverts inside it."""
    line, url, texts, tabs = [(top, 0)], None, [], []
    while line and time.time() < END:
        o, deep = line.pop(0)
        try:
            role, st = o.get_role_name(), o.get_state_set()
        except Exception:
            continue
        if deep and not st.contains(S.SHOWING):
            continue
        if role.startswith("document"):
            SAID["document"] = True
            u = address(o)
            if u:
                url = u
                SAID["marked"] = marked(o)
                break
            try:
                u = o.get_document_attribute_value("DocURL") or ""
            except Exception:
                u = ""
            if u.startswith(MAIL):
                SAID.update(mail=True, text=words(o).strip())
                break
        if role == "page tab":
            tabs.append(o)
        if (
            role == "push button"
            and st.contains(S.SENSITIVE)
            and (o.get_name() or "").startswith("Undo")
        ):
            SAID["undo"] = True  # changed since it was opened, though perhaps saved since
        if OFFICE and role == "status bar" and not PAGE[0]:
            PAGE[0] = counted(o)
        # Evince: "3", and beside it "of 5" or "(7 of 9)" when pages have other names
        if o.get_name() == "page-label-entry":
            try:
                p = o.get_parent()
                near = [
                    Atspi.Text.get_text(p.get_child_at_index(i), 0, 30)
                    for i in range(p.get_child_count())
                ]
                n = next(
                    (re.search(r"\((\d+) ", t) for t in near if re.search(r"\((\d+) ", t)), None
                ) or re.fullmatch(r"\d+", near[0].strip())
                PAGE[0] = int(n[n.re.groups]) if n else None
            except Exception:
                pass
        if (
            role == "terminal"
            or role in ("text", "document text")
            and st.contains(S.MULTI_LINE)
            and share(o, top) > 0.25
        ):
            texts.append((role == "terminal", st.contains(S.FOCUSED), o))
        if deep < 30:
            line += [(c, deep + 1) for c in kids(o)]
    SAID["tabs"] = len(tabs)
    # an open file's tab often tells its whole path
    here = [t for t in tabs if t.get_state_set().contains(S.SELECTED)]
    SAID["file"] = next(
        (
            os.path.expanduser(d)
            for d in ((t.get_description() or "").strip() for t in here)
            if re.match(r"~?/", d) and os.path.isfile(os.path.expanduser(d))
        ),
        None,
    )
    # where you are typing; the other tabs' texts are in the tree too
    now = [t for t in texts if t[1]] or (
        [texts[tabs.index(here[0])]] if len(here) == 1 and len(texts) == len(tabs) else texts
    )
    if len(now) == 1:
        try:
            many = Atspi.Text.get_character_count(now[0][2])
            SAID.update(terminal=now[0][0], cut=many > 200000)
            SAID["text"] = Atspi.Text.get_text(now[0][2], 0, min(many, 200000))
            at = Atspi.Text.get_caret_offset(now[0][2])
            SAID["line"] = (
                None if now[0][0] or at < 0 or at > 200000 else SAID["text"].count("\n", 0, at) + 1
            )
            picked = (
                Atspi.Text.get_selection(now[0][2], 0)
                if Atspi.Text.get_n_selections(now[0][2])
                else None
            )
            if picked and picked.end_offset - picked.start_offset > 1:
                SAID["selected"] = Atspi.Text.get_text(
                    now[0][2],
                    picked.start_offset,
                    min(picked.end_offset, picked.start_offset + 200000),
                )
        except Exception:
            pass
    return url


TOOLS = {"GNOME", "System", "Settings", "HardwareSettings", "PackageManager", "Security", "Monitor"}


def app_name(cls, id=""):
    """The name in the app menu, e.g. 'Signal' for signal-desktop. A tool that only makes sense on
    this computer is noted too."""
    c = cls.lower()
    for a in Gio.AppInfo.get_all():
        i = (a.get_id() or "").lower().removesuffix(".desktop")
        if (
            id
            and i == id.lower().removesuffix(".desktop")
            or c
            and c
            in (i, (a.get_startup_wm_class() or "").lower(), i.split(".")[-1], i.split("_")[-1])
        ):
            SAID["tool"] = bool(TOOLS & set((a.get_categories() or "").split(";")))
            return a.get_name()
    return ""


def main(pid, title, cls, wake, id):
    global OFFICE
    OFFICE = bool(re.match("libreoffice|soffice", cls, re.I))
    desk, frames = Atspi.get_desktop(0), []
    for a in kids(desk):
        try:
            same = a.get_process_id() == pid
        except Exception:
            continue
        frames += [(same, f) for f in kids(a) if same or (title and f.get_name() == title)]
    on = lambda f: f.get_state_set().contains(S.ACTIVE)
    # A browser adds "(Incognito)" to the name here, not to its title. Two windows can show the same
    # page, so the one in use comes first, and if none says so, the private one.
    hit = (
        sorted(
            [
                f
                for _, f in frames
                if title
                and (f.get_name() == title or f.get_name().startswith((title + " (", title + " [")))
            ],
            key=lambda f: (not on(f), f.get_name() == title),
        )
        or [f for s, f in frames if s and on(f)]
        or ([f for s, f in frames if s] if len([1 for s, _ in frames if s]) == 1 else [])
    )
    url = None
    if hit and wake != "name":
        url = look(hit[0])
        # Chromium, and every app made with it, keeps its pages to itself until somebody asks for
        # the details of its window.
        if wake and not url and not SAID.get("document"):
            try:
                chromium = "chrom" in (hit[0].get_toolkit_name() or "").lower()
                hit[0].get_attributes()
            except Exception:
                chromium = False
            while chromium and not url and time.time() < END - 0.3:
                time.sleep(0.1)
                url = look(hit[0])
    known = app_name(cls, id)
    return {
        **SAID,
        "url": url,
        "text": SAID.get("text") or "",
        "app": known,
        "page": PAGE[0],
        "seen": bool(hit),
        "name": hit[0].get_name() if hit else "",
    }


if __name__ == "__main__":
    print(
        json.dumps(
            main(int(sys.argv[1] or 0), sys.argv[2], sys.argv[3], *(sys.argv + ["", ""])[4:6])
        )
    )
