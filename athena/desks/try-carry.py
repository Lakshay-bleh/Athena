"""For athena/desks/try-inside.sh: carries a window of its own by the line that throw.py uses. No camera, no hand and no phone.
/usr/bin/python3 athena/desks/try-carry.py SOCKET [gnome|kde]
KWin in a container gives no program its frames (a bare GTK window gets none either), so there nothing can be seen moving: only that it is taken, let go and closed."""

import json
import socket
import subprocess
import sys
import time

TITLE = "A window to carry"
WINDOW = """import sys, gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk
app = Gtk.Application()
app.connect('activate', lambda a: Gtk.ApplicationWindow(application=a, title=sys.argv[1], default_width=500, default_height=300).present())
app.run([])"""


def said(line, back, **m):
    line.sendall((json.dumps(m) + "\n").encode())
    return None if m["do"] == "move" else json.loads(back.readline())["ok"]


def main():
    window = subprocess.Popen(["/usr/bin/python3", "-c", WINDOW, TITLE])
    time.sleep(4)
    with socket.socket(socket.AF_UNIX) as line, line.makefile("r") as back:
        line.settimeout(10)
        line.connect(sys.argv[1])
        ask = lambda **m: said(line, back, **m)
        ask(do="hello")  # GNOME has no such word and doesn't need it
        if "gnome" in sys.argv:  # only there
            since = time.monotonic()
            while not ask(do="front"):
                assert time.monotonic() - since < 15, "it doesn't say what is in front"
                time.sleep(0.5)
            assert (
                ask(do="touch", move=[5, 5])
                and ask(do="touch", scroll=[0, 10])
                and ask(do="touch", text="a")
            ), "the phone can't be the touchpad"
            for act in ("next", "scroll down"):
                assert ask(do="hand", act=act), f"hand control: no {act}"
        for end in ("back", "close"):
            since = time.monotonic()
            while not ask(
                do="grab", title=TITLE, x=0.3, y=0.5
            ):  # the first window after a new installation takes its time
                assert time.monotonic() - since < 15, "it can't be grabbed"
                time.sleep(0.5)
            for i in range(20):
                ask(do="move", x=0.3 + i * 0.02, y=0.5)
                time.sleep(0.03)
            assert ask(do="busy"), "nothing is in the hand"
            if "kde" in sys.argv and end == "back":
                ask(do="gone")
                assert not ask(do="busy"), "it is still in the hand"
            elif end == "back":
                assert ask(do="back"), "it doesn't go back"
                since = time.monotonic()
                while ask(do="busy"):  # the way home is short, but without a graphics card slow
                    assert time.monotonic() - since < 15, "it is still in the hand"
                    time.sleep(0.2)
                print(f"back after {time.monotonic() - since:.1f} s")
                assert window.poll() is None, "the window is gone although it went back"
        assert ask(do="close", window=True) is not False, "it can't be closed"
        window.wait(5)


try:
    main()
except (AssertionError, OSError, ValueError, subprocess.TimeoutExpired) as e:
    sys.exit(f"{type(e).__name__}: {e}")
