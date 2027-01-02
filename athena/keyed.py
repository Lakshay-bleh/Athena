"""What the keys and the mouse mean while the phone has them, the same on every desktop (GNOME has
it in shell-ext/keys.js). The windows are in desks/keys.py and laptop/keys.py;
here is no window, so it can be tested. Nothing typed is kept."""

import time

HOLD = 0.7  # seconds Escape is held to leave; a short one is "back" on the phone
HOW = "Hold Esc to leave. Esc is back, the middle button goes home."
# the last two are how Tk calls them
NAMED = {
    **{
        k: k
        for k in (
            "BackSpace",
            "Delete",
            "Return",
            "Left",
            "Right",
            "Up",
            "Down",
            "Home",
            "End",
            "Tab",
            "Page_Up",
            "Page_Down",
        )
    },
    "KP_Enter": "Return",
    "ISO_Left_Tab": "Tab",
    "Prior": "Page_Up",
    "Next": "Page_Down",
}
EDIT = {"a": "all", "c": "copy", "v": "paste", "x": "cut", "z": "undo"}


def shape(wide, high, ratio):
    """Where the phone's shape is on a screen of this size: (x, y, wide, high)."""
    h = round(high * 0.62)
    w = round(h * min(2, max(0.3, ratio or 0.46)))
    return round((wide - w) / 2), round((high - h) / 2), w, h


def fit(rect, ratio, last=37):
    """The phone's picture in its window: below the title bar, as large as it fits. last: how high
    that bar is when the window's shape doesn't tell."""
    x, y, w, h = rect
    ratio = min(3, max(0.3, ratio or 0.46))
    bar = lambda r: h - w / r
    like = lambda b: abs(b) < 3 or 20 < b < 64
    turned = not like(bar(ratio)) and like(bar(1 / ratio))
    r = 1 / ratio if turned else ratio
    top = max(0, bar(r)) if like(bar(r)) else min(last, max(0, h - 40))
    wide, high = min(w, (h - top) * r), min(h - top, w / r)
    return tuple(
        round(v) for v in (x + (w - wide) / 2, y + top + (h - top - high) / 2, wide, high)
    )


class Keyed:
    def __init__(self, say, leave, box=(0, 0, 1, 1)):
        self.say, self.leave, self.box, self.esc = say, leave, box, None

    def at(self, x, y):
        a, b, w, h = self.box
        inside = lambda v: round(min(1, max(0, v)), 4)
        return [inside((x - a) / w), inside((y - b) / h)]

    def key(self, name, char="", ctrl=False, other=False):
        """name: as X11 and Tk call it. char: what it types. other: Alt or Super is held, so it is
        for this computer."""
        if name == "Escape":
            if self.esc is None:
                self.esc = time.monotonic()  # while it is held it repeats; only the first counts
            return
        if other:
            return
        if ctrl:
            if what := EDIT.get(name.lower()):
                self.say({"edit": what})
        elif name in NAMED:
            self.say({"key": NAMED[name]})
        elif char and len(char) == 1 and char.isprintable():
            self.say({"text": char})

    def up(self, name):
        if name == "Escape" and self.esc is not None:
            if not self.tick():
                self.say({"do": "back"})
            self.esc = None

    def tick(self):
        """Asked often. True when Escape was held long enough, and then it is over."""
        if self.esc is None or time.monotonic() - self.esc < HOLD:
            return False
        self.leave()
        return True

    def move(self, x, y):
        self.say({"m": self.at(x, y)})

    def button(self, n, down, x, y):
        """1 left, 2 middle, 3 right."""
        if n == 1:
            self.say({"down" if down else "up": self.at(x, y)})
        elif down and n in (2, 3):
            self.say({"do": "back" if n == 3 else "home"})

    def wheel(self, x, y, right, down):
        if right or down:
            self.say({"scroll": [*self.at(x, y), right, down]})
