"""What programs say about the place somebody is at in a file, and what the phone can do with it.
The same on Linux, Windows and the Mac; how each program is asked is in front.py, windows/ask.py and
mac/ask.py."""

import json, os, re, sqlite3
from pathlib import Path
from urllib.parse import unquote, urlsplit

FAR = 40  # lines: nearer to the beginning it is on the first screen anyway


def place(item, said):
    """The file with the page it was on. The phone goes to the page of a PDF by itself; no other
    kind of file can be opened in the middle there, so then the person hears where it was."""
    if not item or item.get("send") != "files" or len(item["value"]) != 1:
        return item
    page, line, sheet = said.get("page") or 0, said.get("line") or 0, said.get("sheet") or ""
    path = item["value"][0].lower()
    if path.endswith(".pdf"):
        return dict(item, page=page or item.get("page"))
    kind = (
        "slide"
        if path.endswith((".odp", ".ppt", ".pptx", ".key", ".pps", ".ppsx"))
        else "sheet"
        if path.endswith((".ods", ".xls", ".xlsx", ".xlsm", ".numbers", ".csv"))
        else "page"
    )
    at = (
        f"on the sheet “{plain(sheet)}”"
        if sheet
        else f"on {kind} {page}"
        if page > 1
        else f"at line {line}"
        if line > FAR
        else ""
    )
    if not at:
        return item
    there = f"You were {at}. {{phone}} opens this file at its beginning."
    return dict(item, page=page or None, say=" ".join(filter(None, (item.get("say"), there))))


def plain(name):
    # what is said is filled in with names afterwards
    return str(name)[:40].replace("{", "{{").replace("}", "}}")


def drawing(title):
    """GIMP's title as the name of the file: "*cat.xcf-1.0 (RGB color ...) 640x400 – GIMP". A photo
    stands there without its ending: "[cat] (imported)-1.0 (...)"."""
    m = re.match(
        r"(?:\([^()]*\) ?)?(\*?)(.+)-\d+\.\d+ \(.*\) \d+x\d+(?: [-\u2013\u2014] .*)?$", title
    )
    if not m:
        return title
    name = re.sub(r"^\[(.+)\] \([^()]*\)$", r"\1", m[2])
    return f"{m[1]}{name} - GIMP"


def line(own, path, to_path=lambda u: unquote(urlsplit(u).path)):
    """The line VS Code last wrote down for this file. It does that once a minute and when its
    window closes, so it is near the place, not always the very line. None when two halves of the
    window show different ones."""
    seen = set()
    for w in Path(own).glob("User/workspaceStorage/*/workspace.json"):
        try:
            folder = to_path(json.loads(w.read_text()).get("folder") or "")
            if not folder or not str(path).startswith(
                folder.rstrip("/\\") + ("\\" if "\\" in folder else "/")
            ):
                continue
            db = sqlite3.connect(f"file:{w.with_name('state.vscdb').as_posix()}?mode=ro", uri=True)
            try:
                r = db.execute(
                    "select value from ItemTable where key='memento/workbench.editors.files.textFileEditor'"
                ).fetchone()
            finally:
                db.close()
            for name, groups in (json.loads(r[0]).get("textEditorViewState") or ()) if r else ():
                if to_path(name) == str(path):
                    seen |= {g["cursorState"][0]["position"]["lineNumber"] for g in groups.values()}
        except (
            OSError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            AttributeError,
            sqlite3.Error,
        ):
            continue
    return seen.pop() if len(seen) == 1 else None


def chat_left(app):
    """A chat program that doesn't tell which chat is open. Its name in the title could be somebody
    else's too, so nobody goes looking for it."""
    return (
        f"{app['name']} doesn't tell which chat was open, so only the app opened on {{phone}}."
        if app.get("chat") or app.get("name") == "Signal"
        else None
    )
