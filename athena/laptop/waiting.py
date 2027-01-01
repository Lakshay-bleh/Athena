"""The program that does the next throw. It starts early and has everything loaded, so that the
camera is on a moment after the shortcut.
The same throw.py as on Linux; what the desktop there writes into its input comes over a line from
tray.py here."""

import _thread
import json
import os
import queue
import signal
import sys
import threading
import time

from athena.laptop import fit
from athena.laptop import local, win


def stop():
    """throw.py hears it as its signal, whatever it is waiting for. On Windows there is only the one
    of Ctrl+C."""
    if hasattr(os, "killpg") and callable(signal.getsignal(signal.SIGUSR1)):
        os.kill(os.getpid(), signal.SIGUSR1)
    else:
        _thread.interrupt_main()


class Told:
    """Stands in for the input of throw.py."""

    def __init__(self):
        self.parts = queue.Queue()

    def __iter__(self):
        while (p := self.parts.get()) is not None:
            yield p


def main():
    line = local.Socket(local.LOCAL)
    line.connect(str(fit.RUN / "card.sock"))
    line.sendall(b'{"do": "waiting"}\n')
    told, begin, way = Told(), threading.Event(), []

    def hear():
        for l in line.makefile("r", encoding="utf-8"):
            m = json.loads(l)
            if "begin" in m:
                way.extend(m["begin"])
                begin.set()
            elif m.get("cancel"):
                stop()
            elif m.get("over"):
                told.parts.put(None)
            else:
                told.parts.put(l)
        put_back()  # the program beside the clock is gone, and it held the window
        os._exit(1)

    threading.Thread(target=hear, daemon=True).start()
    throw = fit.throwing()
    if fit.own.CAMERA:
        import cv2, mediapipe  # noqa: these take the longest to load
        from mediapipe.tasks.python import vision  # noqa
    line.sendall(b'{"do": "warm"}\n')
    begin.wait()
    sys.stdin, sys.argv, throw.T0 = told, ["throw.py", *way], time.time()
    how = "crash"
    try:
        how = throw.main()
    except KeyboardInterrupt:
        how = "cancelled"
    except Exception as e:
        import traceback

        traceback.print_exc()
        throw.note("crash", why=repr(e))
        throw.problem("Something went wrong, so it stays here. Try again.")
    throw.note("end", how=how)
    print(how, flush=True)
    try:
        line.sendall((json.dumps({"do": "end", "how": how}) + "\n").encode())
    except OSError:
        pass
    os._exit(0)


def put_back():
    """A window that was see-through when Athena ended is shown again."""
    f = fit.RUN / "hidden.json"
    try:
        was = json.loads(f.read_text())
    except (OSError, ValueError):
        return
    win.appear(was)
    f.unlink(missing_ok=True)
