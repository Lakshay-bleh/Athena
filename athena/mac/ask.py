"""What the programs of a Mac say about what is open in them: the page, the slide or the sheet, a
note, a mail, the picture in Photoshop.
Written from their scripting dictionaries and not tried on a Mac yet. Each is asked one short
question, and only when the person allowed it."""

from athena.mac import allow, browser

WORD, EXCEL, POWERPOINT = "com.microsoft.Word", "com.microsoft.Excel", "com.microsoft.Powerpoint"
PAGES, NUMBERS, KEYNOTE = (
    "com.apple.iWork.Pages",
    "com.apple.iWork.Numbers",
    "com.apple.iWork.Keynote",
)
NOTES, MAIL, PHOTOSHOP = "com.apple.Notes", "com.apple.mail", "com.adobe.Photoshop"
NAMES = {
    WORD: "Word",
    EXCEL: "Excel",
    POWERPOINT: "PowerPoint",
    PAGES: "Pages",
    NUMBERS: "Numbers",
    KEYNOTE: "Keynote",
    NOTES: "Notes",
    MAIL: "Mail",
    PHOTOSHOP: "Photoshop",
}
# and the folder where each keeps its own notes
CODE = {
    "com.microsoft.VSCode": "Code",
    "com.microsoft.VSCodeInsiders": "Code - Insiders",
    "com.vscodium": "VSCodium",
}

# {the program: (what its answer means, the question)}. Every answer begins with a line that says
# whether something is not saved.
QUESTIONS = {
    WORD: (
        "page",
        "(not (saved of active document)) as text) & linefeed & ((get selection information selection information type (active end page number)) as text",
    ),
    EXCEL: (
        "sheet",
        "(not (saved of active workbook)) as text) & linefeed & (name of active sheet",
    ),
    POWERPOINT: (
        "page",
        "(not (saved of active presentation)) as text) & linefeed & ((slide index of slide of view of active window) as text",
    ),
    KEYNOTE: (
        "page",
        "(modified of front document) as text) & linefeed & ((slide number of current slide of front document) as text",
    ),
    NUMBERS: (
        "sheet",
        "(modified of front document) as text) & linefeed & (name of active sheet of front document",
    ),
    PAGES: ("", '(modified of front document) as text) & linefeed & (""'),
    PHOTOSHOP: (
        "file",
        "(modified of current document) as text) & linefeed & (POSIX path of (file path of current document as alias)",
    ),
}
NOTE = """tell application id "com.apple.Notes"
set some to selection
if (count of some) is not 1 then return ""
set n to item 1 of some
if password protected of n then return "locked"
return (name of n) & linefeed & (plaintext of n)
end tell"""
# The window has to be the one the message is picked in. A message in a window of its own has its
# subject as the title.
LETTER = """tell application id "com.apple.mail"
set some to selection
if (count of some) is not 1 then return ""
set m to item 1 of some
set w to ""
try
set w to name of window of front message viewer
end try
return w & linefeed & (subject of m) & linefeed & (content of m)
end tell"""


def question(app):
    return f'tell application id "{app}" to return (({QUESTIONS[app][1]}))'


def about(app, title=""):
    """What this program adds to what its window shows, or {}."""
    if app not in (*QUESTIONS, NOTES, MAIL) or not allow.may_ask(app):
        return {}
    said = browser.script({NOTES: NOTE, MAIL: LETTER}.get(app) or question(app), wait=1.2)
    if not said:
        return {}
    return (
        note(said)
        if app == NOTES
        else letter(said, title)
        if app == MAIL
        else told(QUESTIONS[app][0], said)
    )


def told(what, said):
    changed, _, rest = said.partition("\n")
    out, rest = {"undo": True} if changed == "true" else {}, rest.strip()
    if what == "page" and rest.isdigit() and int(rest):
        out["page"] = int(rest)
    elif what in ("sheet", "file") and rest:
        out[what] = rest
    return out


def note(said):
    if said == "locked":
        return {"locked": True}
    name, _, text = said.partition("\n")
    return {"subject": name, "text": text.strip() or name} if name else {}


def letter(said, title):
    window, subject, text = (said.split("\n", 2) + ["", ""])[:3]
    return (
        {"subject": subject, "mail": True, "text": text.strip()}
        if text.strip() and title and title in (window, subject)
        else {}
    )


def ask_all():
    """The Mac's own question, for each of these programs that runs right now. From the menu, never
    in a throw."""
    return [app for app in (*QUESTIONS, NOTES, MAIL) if allow.may_ask(app, True)]
