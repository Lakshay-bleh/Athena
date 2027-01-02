"""Athena's own window: pairing, the settings and the check. Names, not explanations."""

import subprocess
import threading
import tkinter as tk
from tkinter import ttk

from athena.laptop import fit
from athena import mates
from athena import own
from athena.laptop import commands, desk, names, phones, setup, shortcut, win

PAPER, INK, SOFT, HOT, CARD = "#FFF6F1", "#1A1614", "#7A6A63", "#F4401F", "#FFFFFF"
STATES = {"ok": ("✓", "#1E8E5A"), "fixed": ("✓", "#1E8E5A"), "you": ("!", HOT), "tip": ("·", SOFT)}


def codes(text, size=300):
    """The code for the phone's camera."""
    import cv2

    q = cv2.QRCodeEncoder_create().encode(text)
    q = cv2.copyMakeBorder(q, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=255)  # scanners need it
    k = max(1, size // q.shape[0])
    return cv2.resize(q, None, fx=k, fy=k, interpolation=cv2.INTER_NEAREST)


def photo(im):
    from PIL import Image, ImageTk

    return ImageTk.PhotoImage(Image.fromarray(im))


class Panel(tk.Tk):
    def __init__(self, page):
        win.sharp()
        super().__init__(className="Athena")
        self.title("Athena")
        self.k = k = max(1, self.winfo_fpixels("1i") / 96)
        self.geometry(f"{round(460 * k)}x{round(620 * k)}")
        self.configure(bg=PAPER)
        names.icon(self, fit.HERE)
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", background=PAPER, foreground=INK, font=(names.FONT, 11))
        s.configure(
            "Hot.TButton",
            background=HOT,
            foreground="white",
            borderwidth=0,
            padding=(18, 9),
            font=(names.BOLD, 11),
        )
        s.map("Hot.TButton", background=[("active", "#D93414")])
        s.configure("TButton", background=CARD, borderwidth=1, padding=(14, 7))
        s.configure(
            "Tab.TButton", background=PAPER, borderwidth=0, padding=(10, 8), foreground=SOFT
        )
        s.configure("On.Tab.TButton", foreground=HOT, font=(names.BOLD, 11))
        top = ttk.Frame(self)
        top.pack(fill="x", padx=18, pady=(14, 0))
        self.tabs = {}
        for name, text in (
            ("pair", "Phone"),
            ("computers", "Computers"),
            ("settings", "Settings"),
            ("check", "Check"),
            *([("allow", "Permissions")] if page == "allow" else []),
        ):
            self.tabs[name] = b = ttk.Button(
                top, text=text, style="Tab.TButton", command=lambda n=name: self.go(n)
            )
            b.pack(side="left")
        self.body, self.pairing = None, None
        self.go(page)

    def go(self, page):
        if self.pairing:
            self.pairing.close()
            self.pairing = None
        if self.body:
            self.body.destroy()
        for n, b in self.tabs.items():
            b.configure(style="On.Tab.TButton" if n == page else "Tab.TButton")
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True, padx=28, pady=14)
        getattr(self, page)()

    def words(self, text, size=11, color=INK, bold=False, **pack):
        l = tk.Label(
            self.body,
            text=text,
            bg=PAPER,
            fg=color,
            font=(names.BOLD if bold else names.FONT, size),
            wraplength=round(400 * self.k),
            justify="left",
        )
        l.pack(**{"anchor": "w", "pady": 4, **pack})
        return l

    # ---- the phone

    def pair(self, again=False):
        p = phones.load()
        if p and not again:
            self.words(p.get("name") or "Your phone", 22, bold=True)
            self.words(
                f"{shortcut.word(setup.settings().get('shortcut') or shortcut.FIRST)}, open hand, fist, carry, open.",
                color=SOFT,
            )
            ttk.Button(self.body, text="Throw", style="Hot.TButton", command=self.throw).pack(
                anchor="w", pady=(18, 6)
            )
            ttk.Button(self.body, text="Another phone", command=lambda: self.again(True)).pack(
                anchor="w", pady=4
            )
            ttk.Button(
                self.body, text="Forget this phone", command=lambda: (phones.forget(), self.again())
            ).pack(anchor="w", pady=4)
            return
        self.words("Pair your phone", 22, bold=True)
        if not phones.addresses():
            self.words("Join your Wi-Fi first, the same one as the phone.", color=HOT)
            ttk.Button(self.body, text="Try again", command=lambda: self.go("pair")).pack(
                anchor="w"
            )
            return
        self.words("In Athena on the phone: Connect a device, then Scan a code.", color=SOFT)
        self.pairing = phones.Pairing(lambda name: self.after(0, self.friends, name))
        self.pairing.start()
        self.code = photo(codes(self.pairing.text(), round(330 * self.k)))
        tk.Label(self.body, image=self.code, bg="white", bd=0, padx=12, pady=12).pack(pady=12)
        self.words(names.PAIR_HELP, 10, SOFT)

    # ---- other computers

    def computers(self):
        for m in mates.all_():
            row = ttk.Frame(self.body)
            row.pack(fill="x", pady=4)
            tk.Label(row, text=m["name"], bg=PAPER, fg=INK, font=(names.BOLD, 13)).pack(side="left")
            ttk.Button(
                row,
                text="Forget",
                command=lambda i=m["id"]: (mates.forget(i), self.go("computers")),
            ).pack(side="right")
            ask = tk.BooleanVar(self, not m["free"])
            tk.Checkbutton(
                row,
                text="Ask me",
                variable=ask,
                bg=PAPER,
                activebackground=PAPER,
                font=(names.FONT, 11),
                command=lambda i=m["id"], a=ask: mates.alter(i, free=not a.get()),
            ).pack(side="right", padx=8)
        self.words("Pair a computer", 18, bold=True, pady=(16, 4))
        if not phones.addresses():
            self.words("Join your Wi-Fi first, the same one as the other computer.", color=HOT)
            return
        self.pairing = phones.Pairing(lambda name: self.after(0, self.paired))
        self.pairing.start()
        self.words("Type this on the other computer:", color=SOFT)
        code = tk.Entry(
            self.body,
            font=(names.BOLD, 14),
            justify="center",
            relief="flat",
            readonlybackground=CARD,
            fg=INK,
        )
        code.insert(0, self.pairing.typed)
        code.configure(state="readonly")
        code.pack(fill="x", ipady=8, pady=4)
        self.words("Or type its code here:", color=SOFT)
        there = ttk.Entry(self.body, font=(names.FONT, 13))
        there.pack(fill="x", ipady=6, pady=4)
        go = ttk.Button(self.body, text="Connect", style="Hot.TButton")
        go.pack(anchor="w", pady=8)
        said, body = self.words("", color=HOT), self.body

        def join(_=None):
            text = there.get()
            if not text.strip() or go.instate(["disabled"]):
                return
            go.state(["disabled"])

            def work():
                try:
                    mates.join(text)
                    why = ""
                except mates.No as e:
                    why = str(e)
                self.after(
                    0,
                    lambda: (
                        body is self.body and (said.configure(text=why), go.state(["!disabled"]))
                        if why
                        else self.paired()
                    ),
                )

            threading.Thread(target=work, daemon=True).start()

        go.configure(command=join)
        there.bind("<Return>", join)

    def paired(self):
        self.pairing = None
        desk.ask(do="reload")
        self.go("computers")

    def again(self, again=False):
        self.go("pair") if not again else (self.body.destroy(), self.fresh(), self.pair(True))

    def fresh(self):
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True, padx=28, pady=14)

    def friends(self, name):
        self.pairing = None
        setup.change(phone_name=None)
        desk.ask(do="reload")
        self.go("pair")

    def throw(self):
        self.iconify()
        self.after(400, lambda: desk.ask(do="press"))

    # ---- the settings

    def settings(self):
        s = setup.settings()
        rows = ttk.Frame(self.body)
        rows.pack(fill="x")
        rows.columnconfigure(1, weight=1)
        self.row = 0

        def row(name, widget):
            tk.Label(rows, text=name, bg=PAPER, fg=INK, font=(names.FONT, 11)).grid(
                row=self.row, column=0, sticky="w", pady=9, padx=(0, 18)
            )
            widget.grid(row=self.row, column=1, sticky="ew", pady=9)
            self.row += 1
            return widget

        def save(**new):
            setup.change(**new)
            desk.ask(do="reload")

        for key, name in (
            ("shortcut", "Shortcut"),
            ("shortcut_send", "Send without a hand"),
            ("shortcut_fetch", "Fetch without a hand"),
            ("shortcut_keys", "Type on the phone"),
            ("shortcut_mirror", "Phone's screen"),
        ):
            e = row(name, ttk.Entry(rows, justify="center"))
            e.insert(0, s.get(key) or (shortcut.FIRST if key == "shortcut" else "None"))
            e.configure(state="readonly")
            e.bind("<KeyPress>", lambda ev, e=e, key=key: self.press(ev, e, key, save))
        eyes = row("Camera", ttk.Combobox(rows, state="readonly"))
        eyes["values"] = [f"Camera {s.get('camera') or 0}"]
        eyes.current(0)

        def cameras():
            from athena.laptop import eyes as looks

            all = looks.names()
            if all:
                self.after(
                    0,
                    lambda: (
                        eyes.configure(values=all),
                        eyes.current(min(int(s.get("camera") or 0), len(all) - 1)),
                    ),
                )

        if str(s.get("camera") or "0").isdigit():
            threading.Thread(target=cameras, daemon=True).start()
        eyes.bind("<<ComboboxSelected>>", lambda _: save(camera=str(eyes.current())))
        grab = row("Grab", ttk.Combobox(rows, state="readonly", values=("Fist", "Pinch")))
        grab.current(s.get("grab") == "pinch")
        grab.bind("<<ComboboxSelected>>", lambda _: save(grab="pinch" if grab.current() else None))
        for name, on, do in (
            ("Sounds", s.get("sounds", True), lambda v: save(sounds=None if v else False)),
            (
                "Only the hand that grabbed",
                s.get("same_hand", True),
                lambda v: save(same_hand=None if v else False),
            ),
            (f"Start with {names.SYSTEM}", setup.starts(), setup.start),
        ):
            v = tk.BooleanVar(value=bool(on))
            box = tk.Checkbutton(
                rows,
                variable=v,
                bg=PAPER,
                activebackground=PAPER,
                anchor="w",
                command=lambda v=v, do=do: do(v.get()),
            )
            box.v = v
            row(name, box)
        ttk.Button(self.body, text="Browser add-on", command=self.addon).pack(
            anchor="w", pady=(18, 4)
        )

    def press(self, ev, e, key, save):
        if ev.keysym in ("Escape", "BackSpace", "Delete") and key != "shortcut":
            text = "None"
        else:
            held = shortcut.held(ev)
            name = shortcut.name(ev)
            text = "+".join([*held, name])
            if not shortcut.read(text):
                return "break"
        e.configure(state="normal")
        e.delete(0, "end")
        e.insert(0, text)
        e.configure(state="readonly")
        save(**{key: None if text == "None" else text})
        return "break"

    def addon(self):
        """Browsers let you load it from its folder, so both are shown side by side."""
        subprocess.Popen([names.FOLDERS, str(fit.HERE.parent / "chrome-addon")])
        desk.extensions()

    # ---- what the system still keeps from Athena

    def allow(self):
        """Only what is missing. It is looked at again while the page is open, so a line goes away
        once it is allowed."""
        self.words("Permissions", 22, bold=True)
        self.open_rows, body = {}, self.body

        def look():
            left = setup.missing()
            self.after(0, lambda: body is self.body and body.winfo_exists() and show(left))

        def show(left):
            for key in [k for k in self.open_rows if k not in {k for k, _ in left}]:
                self.open_rows.pop(key).destroy()
            for key, name in left:
                if key in self.open_rows:
                    continue
                self.open_rows[key] = r = tk.Frame(body, bg=PAPER)
                r.pack(fill="x", pady=7)
                tk.Label(r, text=name, bg=PAPER, fg=INK, font=(names.FONT, 12), anchor="w").pack(
                    side="left"
                )
                ttk.Button(
                    r,
                    text="Allow",
                    style="Hot.TButton",
                    command=lambda k=key: threading.Thread(
                        target=setup.ask_for, args=(k,), daemon=True
                    ).start(),
                ).pack(side="right")
            if left:
                self.after(1500, lambda: threading.Thread(target=look, daemon=True).start())
            else:
                desk.ask(do="again")
                self.after(1500, lambda: body is self.body and self.go("pair"))

        threading.Thread(target=look, daemon=True).start()

    # ---- the check

    def check(self):
        self.words("Check", 22, bold=True)
        p = subprocess.Popen(
            commands.athena("check", "--lines"),
            stdout=subprocess.PIPE,
            encoding="utf-8",
            **({"creationflags": commands.NO_WINDOW} if commands.NO_WINDOW else {}),
        )
        body = self.body

        def read():
            import json

            for l in p.stdout:
                try:
                    m = json.loads(l)
                except ValueError:
                    continue
                self.after(0, lambda m=m: body is self.body and self.line(m))
            self.after(0, lambda: body is self.body and self.words("Done", color=SOFT))

        threading.Thread(target=read, daemon=True).start()

    def line(self, m):
        mark, color = STATES.get(m["state"], STATES["tip"])
        r = tk.Frame(self.body, bg=PAPER)
        r.pack(fill="x", pady=5)
        tk.Label(r, text=mark, bg=PAPER, fg=color, font=(names.BOLD, 14), width=2).pack(
            side="left", anchor="n"
        )
        tk.Label(
            r,
            text=m["text"],
            bg=PAPER,
            fg=INK,
            font=(names.FONT, 11),
            wraplength=round(340 * self.k),
            justify="left",
        ).pack(side="left", anchor="w")


def main(page="", *_):
    Panel(page or "pair").mainloop()
