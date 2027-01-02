"""The page "Connect a device" on Windows and the Mac, without its window: what it shows, and what
a click does. The window itself is in panel.py.
The work is done by meet.py, the same as on Linux. There it is a program of its own; here it runs
beside the window and the two talk through two queues."""

import base64
import queue
import threading

from athena import mates, meet
from athena.laptop import phones

HELLO = "One device shows its code. The other one scans it, or takes the letters below it."
NO_WIFI = "Join a Wi-Fi first, the same one as the other device."


def webcam(_=None):
    """The camera from the settings. They may have changed while this window was open."""
    from athena import own
    from athena.laptop import camera, names

    own.CAMERA = str(own.fresh("camera") or "0").replace("auto", "0")
    cam = camera.open()
    cam.why = lambda: (
        "The webcam gives no picture. Type the letters instead. Or close other programs that use it, and "
        + names.CAMERA_HELP
        + "."
    )
    return cam


class Connect:
    """changed: is called after something was connected, removed or chosen. where: this computer's
    addresses."""

    def __init__(self, changed=lambda: None, keys="Super+G", where=None, camera=webcam):
        self.changed, self.keys, self.camera = changed, keys, camera
        self.where = where or phones.addresses
        self.says, self.picture, self.letters = HELLO, None, ""
        self.looking, self.sees, self.busy = False, None, False
        self.all, self.states = None, {}
        self.heard, self.orders, self.over = queue.Queue(), queue.Queue(), threading.Event()

    def begin(self):
        """From here on a code is good. Only while the page is to be seen."""
        threading.Thread(target=self.run, daemon=True).start()

    def shut(self):
        self.over.set()
        self.orders.put(None)

    def run(self):
        at = [self.places()]

        def again():
            while not self.over.wait(3):
                at[0] = self.places()

        # asking for a name can take seconds, and the other device must not wait for that
        threading.Thread(target=again, daemon=True).start()
        meet.serve(
            self.heard.put,
            iter(self.orders.get, None),
            where=lambda: at[0],
            camera=self.camera,
            lets=phones.home,
        )

    def places(self):
        """The likeliest first, the others always in the same order: a new order is a new code."""
        all_ = self.where()
        return all_[:1] + sorted(all_[1:])

    # ---- what a click does

    def look(self):
        self.orders.put("stop" if self.looking else "look")
        self.looking, self.sees = not self.looking, None

    def join(self, text):
        words = " ".join(str(text).split())
        if words and not self.busy:
            self.busy, self.says = True, "Connecting…"
            self.orders.put("join " + words)

    def use(self, id):
        self.orders.put("use " + id)

    def remove(self, id):
        self.orders.put("forget " + id)

    @staticmethod
    def free(id, yes):
        """Whether this computer may bring something without a question."""
        mates.alter(id, free=yes)

    # ---- what the page shows

    def rows(self):
        """Everything that is connected, each with its state in words."""
        return [
            {
                **one,
                "state": meet.state(one, self.states),
                **(
                    {"free": bool((mates.get(one["id"]) or {}).get("free"))}
                    if one["kind"] == "computer"
                    else {}
                ),
            }
            for one in self.all or []
        ]

    def limit(self):
        """What only one phone at a time can have, once there are two."""
        return meet.ONE if sum(o["kind"] == "phone" for o in self.all or []) > 1 else ""

    def step(self):
        """Takes in what has happened since the last time. Returns the parts of the page that are
        new: "code", "sees", "list", "says", and "done" when something was connected."""
        new = set()
        while True:
            try:
                m = self.heard.get_nowait()
            except queue.Empty:
                return new
            new |= self.hear(m)

    def hear(self, m):
        t = m["t"]
        if t == "code":
            self.picture, self.letters = base64.b64decode(m["png"]), m.get("type") or ""
            if self.says == NO_WIFI:
                self.says = HELLO
            return {"code", "says"}
        if t == "no wifi":
            self.picture, self.letters, self.says = None, "", NO_WIFI
            return {"code", "says"}
        if t == "connected":
            first, self.all = self.all is None, m["all"]
            if not first:
                self.changed()
            return {"list"}
        if t == "states":
            self.states = m["all"]
            return {"list"}
        if t == "sees":
            if not self.looking:
                return set()  # one that was still on its way
            self.sees = base64.b64decode(m["jpg"])
            return {"sees"}
        if t == "read":
            self.looking, self.sees, self.busy, self.says = False, None, True, "Connecting…"
        elif t == "no camera":
            self.looking, self.sees, self.says = False, None, m["why"]
        elif t == "not":
            self.busy, self.says = False, m["why"]
        elif t in ("met", "mate"):
            self.busy, self.says = False, meet.told(m, self.keys)
            return {"says", "done"}
        return {"says", "sees"}
