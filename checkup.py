"""Check & fix as a page of Athena's window: what heal.py finds and repairs, line by line."""

import json, os, subprocess, threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
MARKS = {"ok": "✓", "fixed": "✓", "you": "!", "tip": "•"}
STYLE = """.checkup { background: #FFF6F1; color: #3B1F33; }
.checkup .big { font-family: "Patrick Hand", "Noto Sans"; font-size: 24pt; }
.checkup .row { background: white; border-radius: 16px; padding: 10px 16px; font-size: 12pt; }
.checkup .row.you { background: #FFE08A; color: #3B1F33; } .checkup .row.fixed { background: #BFE6CF; color: #3B1F33; }
.checkup .mark { font-family: "Patrick Hand", "Noto Sans"; font-size: 16pt; color: #A82A1D; min-width: 18px; }
.checkup button.go { background: #FF9DB5; color: #3B1F33; font-family: "Patrick Hand", "Noto Sans"; font-size: 14.25pt; border-radius: 16px; padding: 3px 20px; }
.checkup.dark { background: #2A2028; color: #FBEDE8; } .checkup.dark .row.ok, .checkup.dark .row.tip { background: #3D2937; } .checkup.dark .row.ok .mark, .checkup.dark .row.tip .mark { color: #FF9DB5; }"""


def steps(lines):
    """Each thing heal.py --lines says: (state, words). Anything else in between is left out."""
    for l in lines:
        try:
            m = json.loads(l)
        except ValueError:
            continue
        if isinstance(m, dict) and m.get("t") == "step" and m.get("state") in MARKS:
            yield m["state"], str(m.get("text") or "")


def summary(states, whole=True):
    """whole: it got to its end."""
    yours = states.count("you")
    if yours:
        return "One thing is for you" if yours == 1 else f"{yours} things are for you"
    if not whole or not states:
        return "The check didn't finish"
    return "Repaired" if "fixed" in states else "Everything works" if "ok" in states else "Not now"


def window(Page):
    """Fills a page of Athena's window, see frame.py."""
    from gi.repository import GLib, Gtk

    page = Page("Check & fix", STYLE, ["checkup"])
    big = Gtk.Label(css_classes=["big"], wrap=True, justify=Gtk.Justification.CENTER)
    rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    again = Gtk.Button(label="Check again", css_classes=["go"], halign=Gtk.Align.CENTER)
    box = Gtk.Box(
        orientation=Gtk.Orientation.VERTICAL,
        spacing=16,
        margin_start=28,
        margin_end=28,
        margin_bottom=28,
    )
    for x in (big, rows, again):
        box.append(x)
    page.fill(box)
    states = []

    def found(state, words):
        states.append(state)
        row = Gtk.Box(spacing=12, css_classes=["row", state])
        row.append(Gtk.Label(label=MARKS[state], css_classes=["mark"], valign=Gtk.Align.START))
        row.append(Gtk.Label(label=words, xalign=0, hexpand=True, wrap=True))
        # what is for you stands above the rest
        rows.prepend(row) if state == "you" else rows.append(row)
        return False

    def over(good):
        big.set_label(summary(states, good))
        again.set_visible(True)
        return False

    def look():
        """It goes on when somebody leaves the page: a repair is never cut off in the middle."""
        try:
            p = subprocess.Popen(
                [
                    os.environ.get("ATHENA_PYTHON") or str(HERE / ".venv/bin/python"),
                    str(HERE / "heal.py"),
                    "--lines",
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                text=True,
            )
        except OSError:
            GLib.idle_add(over, False)
            return
        for state, words in steps(p.stdout):
            GLib.idle_add(found, state, words)
        GLib.idle_add(over, p.wait() == 0)

    def start(*_):
        states.clear()
        while r := rows.get_first_child():
            rows.remove(r)
        big.set_label("Having a look…")
        again.set_visible(False)
        threading.Thread(target=look, daemon=True).start()

    again.connect("clicked", start)
    start()
    page.present()
