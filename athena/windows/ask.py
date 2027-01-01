"""What Office, OneNote and Outlook on Windows say about what is open in them: the page, the slide
or the sheet, the address of a note, the subject of a mail.
Written from Microsoft's description of their objects and not tried on Windows yet. Only a program
that already runs is asked, and nothing in it is changed."""

import os
import re

from athena import pick

PROGRAMS = {
    "winword": "Word.Application",
    "excel": "Excel.Application",
    "powerpnt": "PowerPoint.Application",
    "outlook": "Outlook.Application",
    "onenote": "OneNote.Application",
}
PAGE = 3  # wdActiveEndPageNumber
EXPLORER, INSPECTOR = 34, 35  # Outlook's list of mails, and a mail in a window of its own


def running(name):
    import comtypes.client

    # it doesn't put itself on the list of running ones; asking for a new one gives the one that
    # runs
    if name == "OneNote.Application":
        return comtypes.client.CreateObject(name)
    return comtypes.client.GetActiveObject(name, dynamic=True)


def about(cls, title="", get=running):
    """What this program adds to what its window shows, or {}."""
    if cls not in PROGRAMS:
        return {}
    return HOW[cls](get(PROGRAMS[cls]), title)


def same(path, title):
    """With two of them running, the wrong one may answer."""
    return bool(path) and os.path.splitext(re.split(r"[/\\]", path)[-1])[0] in title


def cloud(path):
    """A file that lies on a company's server has an address, and the phone opens it there. The one
    of a private OneDrive only means something to Office."""
    return (
        {"url": path.replace(" ", "%20")}
        if re.match(r"https://", path)
        and "docs.live.net" not in path
        and pick.web(path.replace(" ", "%20"))
        else {}
    )


def word(app, title):
    d = app.ActiveDocument
    return (
        {"page": int(app.Selection.Information(PAGE)), **cloud(d.FullName)}
        if same(d.FullName, title)
        else {}
    )


def excel(app, title):
    d = app.ActiveWorkbook
    return (
        {"sheet": str(app.ActiveSheet.Name), **cloud(d.FullName)} if same(d.FullName, title) else {}
    )


def powerpoint(app, title):
    d = app.ActivePresentation
    if not same(d.FullName, title):
        return {}
    try:
        n = int(app.ActiveWindow.View.Slide.SlideIndex)
    except Exception:
        n = 0  # the overview of all slides has no slide of its own
    return {**({"page": n} if n else {}), **cloud(d.FullName)}


def onenote(app, title):
    """The page's address for the browser. A notebook that lies only on this computer has none."""
    url = app.GetWebHyperlinkToObject(app.Windows.CurrentWindow.CurrentPageId, "")
    return {"url": url} if pick.web(url or "") else {}


def outlook(app, title):
    """Only the subject. Outlook may ask the person before it lets another program read the mail
    itself, so the text comes from the window."""
    w = app.ActiveWindow()
    kind = w.Class if w else 0
    if kind == INSPECTOR:
        subject = w.CurrentItem.Subject
    elif kind == EXPLORER and w.Selection.Count == 1:
        subject = w.Selection.Item(1).Subject
    else:
        return {}
    return {"subject": str(subject), "mail": True} if subject else {}


HOW = {
    "winword": word,
    "excel": excel,
    "powerpnt": powerpoint,
    "outlook": outlook,
    "onenote": onenote,
}
