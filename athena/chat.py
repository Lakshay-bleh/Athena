"""Opens the same chat on the laptop that was open on the phone. The website itself opens like any
app; then the add-on in Chrome looks for the chat, step by step, while the page is still loading.
The name comes from the top of the phone's screen. Of the messages only fingerprints come along:
they tell two people of the same name apart. Nothing of it is written down."""

import json, re, socket, subprocess, sys, time
from pathlib import Path
from athena import diary, own, pick, spot


def of(w):
    """The chat from the phone's words, or None."""
    c = w.get("chat")
    site = next(
        (a["chat"] for a in pick.KNOWN if w.get("app") in a["android"] and a.get("chat")), None
    )
    if (
        not site
        or not isinstance(c, dict)
        or not isinstance(c.get("name"), str)
        or not 0 < len(c["name"].strip()) <= 200
    ):
        return None
    if w["app"] in NUMBERED | UNSAID:
        number = w["app"] in NUMBERED and re.fullmatch(r"\+?\d{5,15}", str(c.get("id") or ""))
        return {
            "site": site,
            "app": str(w.get("label") or ""),
            "name": c["name"].strip(),
            "seen": [],
            **({"id": number[0]} if number else {"unsaid": True}),
        }
    return {
        "site": site,
        "app": str(w.get("label") or ""),
        "name": c["name"].strip(),
        "seen": marks(c.get("seen")),
        **(
            {"user": c["user"]}
            if re.fullmatch(r"[A-Za-z0-9._]{1,30}", str(c.get("user") or ""))
            else {}
        ),
        **({"text": t} if (t := spot.typed(w.get("typed"))) else {}),
    }


# the phone may show the number itself, which leads to one chat only
NUMBERED = {"com.google.android.apps.messaging"}
# these show only a name on the phone. Several can have it, so nobody goes looking for it
UNSAID = {
    "com.discord",
    "com.Slack",
    "com.microsoft.teams",
    "com.facebook.orca",
}


def marks(l):
    return (
        [m for m in l if isinstance(m, str) and re.fullmatch("[0-9a-f]{16}", m)][:14]
        if isinstance(l, list)
        else []
    )


def step(order):
    """What the browsers say: open, many, none or wait."""
    said = []
    for s in pick.RUN.glob("chrome-*.sock"):
        try:
            with socket.socket(socket.AF_UNIX) as c:
                c.settimeout(6)
                c.connect(str(s))
                c.sendall(json.dumps(order).encode())
                a = json.loads(c.recv(65536) or b"{}")
                said.append(a.get("state") if isinstance(a, dict) else None)
        except (OSError, ValueError):
            pass
    return next((x for x in ("open", "some", "full", "many", "none") if x in said), "wait")


def follow(c, most=40, pause=0.35):
    if c.get("unsaid"):
        return "unsaid"
    order, end = (
        {
            "do": "chat",
            "site": c["site"],
            "name": c["name"],
            "seen": c["seen"],
            **{k: c[k] for k in ("user", "id") if c.get(k)},
        },
        time.time() + most,
    )
    while time.time() < end:
        s = step(order)
        if s != "wait":
            return s
        time.sleep(pause)
    return "late"


def write(c, most=25, pause=0.35):
    """Puts what is half written into the chat or mail that is open now. It is never sent, and never
    written over something."""
    order, end = (
        {
            "do": "write",
            **(
                {"mail": c["mail"]}
                if c.get("mail")
                else {"site": c["site"], "name": c["name"], "text": c["text"]}
            ),
        },
        time.time() + most,
    )
    while time.time() < end:
        s = step(order)
        if s != "wait":
            return s
        time.sleep(pause)
    return "late"


# an empty mail in a window of its own. What goes into it is never part of the address, which the
# browser would remember
COMPOSE = "https://mail.google.com/mail/?view=cm&fs=1&tf=1"


def letter(w):
    """The mail that is being written on the phone, or None."""
    d = (
        w.get("app") == "com.google.android.gm"
        and not w.get("private")
        and spot.mail(w.get("mail"))
    )
    return {"mail": d} if d else None


def begin(c):
    """On its own, because the page may need longer than the throw."""
    p = subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve())],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        text=True,
    )
    p.stdin.write(json.dumps(c))
    p.stdin.close()


WHY = {
    "unsaid": "{1} is open, but the phone doesn't show which chat it was exactly, so none was opened.",
    "many": "{1} has several chats called {0}, so none was opened.",
    "none": "{1} on the laptop doesn't have the chat with {0}.",
    "late": "{1} is open, but it didn't show its chats in time. Tap {0} there.",
}
LEFT = {
    "full": "Something is already written there, so it was left alone. What you wrote is still on {phone}.",
    "late": "What you wrote couldn't be put in here. It is still on {phone}.",
    "some": "The mail is here, but add the people who get a copy yourself.",
}
if __name__ == "__main__":
    c = json.load(sys.stdin)
    t = time.time()
    say = lambda text: subprocess.run(["notify-send", "-e", "-a", "Athena", "Athena", text])
    s = "open"
    if not c.get("mail"):
        s = follow(c)
        diary.note("chat", how=s, after=round(time.time() - t, 1), seen=len(c["seen"]))
        if s in WHY:
            say(WHY[s].format(c["name"], c["app"] or "The app"))
    if s == "open" and (c.get("mail") or c.get("text")):
        s = write(c)
        diary.note("half written", how=s)
        if s in LEFT:
            say(own.words(LEFT[s]))
