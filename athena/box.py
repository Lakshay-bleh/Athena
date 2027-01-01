#!/usr/bin/python3
"""Is somebody typing in a text box of the window in front? Copied text from the phone then goes
right in there. Prints JSON; reads only, and never what stands in the box.
Usage: box.py PID TITLE [wake]. wake: also ask apps made with Chromium, which answer a little
later."""

import json, re, subprocess, sys, threading, time
from athena import HERE

WEB = r"(?i)chrom|webkit|gecko|firefox"
SECRET = re.compile(
    r"(?i)pass(word|code|phrase|wort)|\bpin\b|\bcvv|\bcvc|\botp\b|one.time|security code|verification code|card number|पासवर्ड"
)
FIELDS = (
    "text",
    "entry",
    "paragraph",
    "section",
    "document text",
    "document web",
    "document frame",
    "combo box",
    "editable combo box",
    "search box",
    "spin button",
    "text box",
)


def good(role, states, name, page, web):
    """states: names of its states. page: it is part of a web page. web: the app shows web pages, so
    what lies outside of one is an address or search bar of its own."""
    return (
        role in FIELDS
        and {"focused", "editable", "showing"} <= states
        and "read-only" not in states
        and not SECRET.search(name or "")
        and (page or not web)
    )


def look(top, web, end):
    from gi.repository import Atspi

    names = {
        s: s.value_nick
        for s in (
            Atspi.StateType.FOCUSED,
            Atspi.StateType.EDITABLE,
            Atspi.StateType.SHOWING,
            Atspi.StateType.READ_ONLY,
            Atspi.StateType.MULTI_LINE,
        )
    }
    line, best = [(top, False, 0)], None
    while line and time.time() < end:
        o, page, deep = line.pop()
        try:
            role, st = o.get_role_name(), o.get_state_set()
        except Exception:
            continue
        if deep and not st.contains(Atspi.StateType.SHOWING):
            continue
        page = page or role.startswith("document")
        states = {n for s, n in names.items() if st.contains(s)}
        if "focused" in states:
            if role in ("password text", "terminal"):
                return None  # the keys go there, whatever else says so too
            if role in FIELDS:
                if not good(
                    role,
                    states,
                    (o.get_name() or "") + " " + (o.get_description() or ""),
                    page,
                    web,
                ):
                    return None
                try:
                    n = o.get_character_count()
                except Exception:
                    n = -1
                # a box inside this one, as in web pages, is the better answer
                best = {
                    "many": "multi-line" in states,
                    "count": n,
                    **(
                        {"plain": True}
                        if web and (o.get_attributes() or {}).get("tag") == "textarea"
                        else {}
                    ),
                }
        try:
            kids = (
                [o.get_child_at_index(i) for i in range(min(o.get_child_count(), 300))]
                if deep < 40
                else []
            )
        except Exception:
            kids = []
        line += [(k, page, deep + 1) for k in reversed(kids) if k]
    return best


def main(pid, title, wake=False, patience=1.6):
    import gi

    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi

    end = time.time() + patience
    desk = Atspi.get_desktop(0)
    tops = []
    for i in range(desk.get_child_count()):
        try:
            a = desk.get_child_at_index(i)
            if a.get_process_id() == pid or not pid:
                tops += [(a, a.get_child_at_index(k)) for k in range(a.get_child_count())]
        except Exception:
            continue
    on = [(a, f) for a, f in tops if f and f.get_state_set().contains(Atspi.StateType.ACTIVE)]
    if len(on) != 1:
        on = (
            [(a, f) for a, f in on or tops if f and (f.get_name() or "").startswith(title)]
            if title
            else []
        )
    if len(on) != 1:
        return None
    app, top = on[0]
    web = bool(re.search(WEB, app.get_toolkit_name() or ""))
    # Chromium keeps its pages to itself until somebody asks for the details of its window
    if web and wake:
        top.get_attributes()
        while time.time() < end - 0.3:
            got = look(top, web, end)
            if got:
                return got
            time.sleep(0.12)
    return look(top, web, end)


LONGEST = 20_000


def asked(front, wake=False):
    """What look() finds in that window, asked in a small program of its own: an app that hangs must
    not stop a throw."""
    try:
        return json.loads(
            subprocess.run(
                [
                    "/usr/bin/python3",
                    str(HERE),
                    "box.py",
                    str(int(front.get("pid") or 0)),
                    front.get("title") or "",
                    *(["wake"] if wake else []),
                ],
                capture_output=True,
                text=True,
                timeout=3,
            ).stdout
            or "null"
        )
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


class Typing:
    """Looks for the box while the copy is still in the hand, and once more when it lands: only when
    both times the same window has one does the text go in."""

    def __init__(self, text):
        self.text, self.front, self.found = text, {}, None
        self.ready = threading.Thread(target=self._look, daemon=True)
        self.ready.start()

    def _look(self):
        from athena import door, pick

        line, a = door.tell("card.sock", 1, do="front")
        line and line.close()
        cls = (a.get("wm_class") or "").lower()
        if (
            not a.get("ok")
            or len(self.text) > LONGEST
            or re.search(pick.SECRETS, cls)
            or re.search(pick.EDITORS, a.get("title") or "")
            or (pick.phone_app(cls) or {}).get("private")
        ):
            return  # a code editor would ask whether you use a screen reader
        self.front = a
        self.found = asked(a, True)

    def into(self):
        """The text is on the clipboard now. True when it went into the box."""
        from athena import door

        self.ready.join(2.5)
        if not self.found:
            return False
        now = asked(self.front)
        if not now or "\n" in self.text.strip("\n") and not now["many"]:
            return False  # in a box of one line, a new line could send it
        line, a = door.tell("card.sock", 1, do="paste", id=self.front.get("id"))
        line and line.close()
        if not a.get("ok"):
            return False
        if now["count"] < 0:
            return True
        for _ in range(8):
            time.sleep(0.12)
            then = asked(self.front)
            if then and then["count"] != now["count"]:
                return True
        return False


if __name__ == "__main__":
    try:
        print(json.dumps(main(int(sys.argv[1] or 0), sys.argv[2], "wake" in sys.argv[3:])))
    except Exception as e:
        print("null")
        print(repr(e), file=sys.stderr)
