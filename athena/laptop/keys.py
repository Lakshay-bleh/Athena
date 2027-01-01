"""This keyboard and mouse on the phone, on Windows and the Mac: a window over the whole screen
takes them for as long as it is in front.
The keys that belong to the system, such as Alt+Tab, the Windows key and Cmd, stay with it; when
they bring something else to the front, it is over."""

import queue
import threading
import tkinter as tk
from tkinter import font

from athena.laptop import fit
from athena import door
from athena import keyed
from athena import keys
from athena import locked
from athena import own
from athena.laptop import desk, names, phones, win


class Line:
    """The phone's line as keys.py wants it. Only the laptop's own phone takes a keyboard, so it is
    always the key of the door."""

    def __init__(self):
        p = phones.load()
        self.s, self.wire = phones.dial(
            bytes.fromhex(phones.door_note()["key"]), p["host"], p["line"], 2
        )
        try:
            self.s.settimeout(4)
            self.lock = threading.Lock()
            self.say(ask="keys")
            self.hello = self.hear()
        except BaseException:
            self.s.close()
            raise

    def say(self, **m):
        with self.lock:
            self.wire.say(**m)

    def hear(self):
        return self.wire.hear(1 << 16)

    close = keys.Far.close


def call(patience=8):
    """The phone, or None. It naps while its screen is dark, so it is called a few times."""
    import time

    end = time.monotonic() + patience
    while True:
        try:
            return Line()
        except Exception as e:
            print("not there", type(e).__name__, flush=True)
        if time.monotonic() > end:
            return None
        p = phones.load()
        found = phones.find(p.get("id") or "", 1)
        if found:
            phones.met(*found)
        time.sleep(0.4)


class Window(tk.Tk):
    def __init__(self):
        win.sharp()
        super().__init__(className="Athena")
        self.withdraw()
        self.title("Athena")
        names.icon(self, fit.HERE)
        self.lines, self.said, self.why, self.on = queue.Queue(), queue.Queue(), "", False
        self.hand = keyed.Keyed(self.lines.put, self.end)
        threading.Thread(target=self.run, daemon=True).start()
        locked.watch(
            lambda: self.said.put(
                {
                    "t": "over",
                    "text": "This computer was locked, so the phone doesn't have the keyboard any more.",
                }
            ),
            over=lambda: self.lines is None,
        )
        self.after(20, self.look)

    def run(self):
        import json

        keys.call, keys.ready = call, lambda: bool(phones.load())
        keys.main(self.said.put, iter(lambda: (m := self.lines.get()) and json.dumps(m), None))

    def look(self):
        while not self.said.empty():
            m = self.said.get()
            if m["t"] == "on":
                self.take(m)
            elif m["t"] == "why":
                self.words(m["text"])
            elif m["t"] == "over":
                self.end(m.get("text") or "")
                return
        if self.on and self.hand.tick():
            return
        self.after(20, self.look)

    def take(self, m):
        self.configure(bg="#1C1419")
        self.attributes("-fullscreen", True)
        self.attributes("-topmost", True)
        try:
            self.attributes("-alpha", 0.9)
        except tk.TclError:
            pass
        self.deiconify()
        self.update_idletasks()
        W, H = self.winfo_screenwidth(), self.winfo_screenheight()
        c = self.c = tk.Canvas(self, bg="#1C1419", highlightthickness=0)
        c.pack(fill="both", expand=True)
        self.hand.box = x, y, wide, high = keyed.shape(W, H, m.get("ratio"))
        c.create_rectangle(x, y, x + wide, y + high, outline="#FF9DB5", width=4, fill="#33292E")
        c.create_text(
            W / 2,
            y - 40,
            text=m["text"],
            fill="#FFF6F1",
            font=font.Font(family=names.FONT, size=20),
        )
        self.how = c.create_text(
            W / 2,
            y + high + 34,
            text=keyed.HOW,
            fill="#FFF6F1",
            font=font.Font(family=names.FONT, size=13),
        )
        for name, do in (
            ("<KeyPress>", self.key),
            ("<KeyRelease>", lambda e: self.hand.up(e.keysym)),
            ("<Motion>", lambda e: self.hand.move(e.x, e.y)),
            ("<ButtonPress>", lambda e: self.button(e, True)),
            ("<ButtonRelease>", lambda e: self.button(e, False)),
            ("<MouseWheel>", self.wheel),
        ):
            self.bind(name, do)
        self.protocol("WM_DELETE_WINDOW", self.end)
        self.lift()
        self.focus_force()
        self.on = True
        # not while the window is still coming up
        self.after(700, lambda: self.bind("<FocusOut>", lambda e: e.widget is self and self.end()))

    def key(self, e):
        ctrl, alt = bool(e.state & names.CTRL), bool(e.state & names.NOT_TEXT)
        if ctrl and alt and e.char.isprintable():
            ctrl = alt = False  # AltGr says it is both of them
        self.hand.key(e.keysym, e.char, ctrl, alt)

    def button(self, e, down):
        self.hand.button(
            {2: 3, 3: 2}.get(e.num, e.num) if names.SWAPPED and tk.TkVersion < 8.7 else e.num,
            down,
            e.x,
            e.y,
        )

    def wheel(self, e):
        turn = -e.delta / names.WHEEL
        self.hand.wheel(e.x, e.y, *((turn, 0) if e.state & 1 else (0, turn)))

    def words(self, text):
        if not self.on:
            return
        self.c.itemconfigure(self.how, text=text)
        self.after(4000, lambda: self.c.itemconfigure(self.how, text=keyed.HOW))

    def end(self, why=""):
        if self.lines is None:
            return
        lines, self.lines, self.why = self.lines, None, why
        lines.put(None)  # the phone hears that it is over
        self.withdraw()
        self.after(300, self.destroy)


def main():
    if locked.now():
        return
    w = Window()
    w.mainloop()
    if w.why:
        desk.notify(w.why)
