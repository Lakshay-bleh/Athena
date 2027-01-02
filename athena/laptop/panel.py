"""Athena's own window: Connect a device, the settings and the check. Names, not explanations."""

import subprocess
import threading
import tkinter as tk
from tkinter import ttk

from athena.laptop import fit
from athena.laptop import commands, connect, desk, names, setup, shortcut, win

PAPER, INK, SOFT, HOT, CARD = "#FFF6F1", "#1A1614", "#7A6A63", "#F4401F", "#FFFFFF"
STATES = {"ok": ("✓", "#1E8E5A"), "fixed": ("✓", "#1E8E5A"), "you": ("!", HOT), "tip": ("·", SOFT)}


SHOW, SCAN = "#FFE9AE", "#CDEBD8"  # the two halves, as in the window on Linux
OLD = {"pair": "connect", "computers": "connect"}  # how these pages were called before


def photo(data, size, sharp=False):
    """A picture for the window, at most this wide. sharp: a code, whose squares have to stay equal;
    meet.py draws each 8 dots wide."""
    import io

    from PIL import Image, ImageTk

    im = Image.open(io.BytesIO(data))
    if sharp:
        im = im.resize((im.width // 8, im.height // 8), Image.Resampling.NEAREST)
        k = max(1, size // im.width)
        im = im.resize((im.width * k, im.height * k), Image.Resampling.NEAREST)
    else:
        im.thumbnail((size, size))
    return ImageTk.PhotoImage(im)


class Panel(tk.Tk):
    def __init__(self, page):
        win.sharp()
        super().__init__(className="Athena")
        self.title("Athena")
        self.k = k = max(1, self.winfo_fpixels("1i") / 96)
        self.geometry(f"{round(620 * k)}x{round(700 * k)}")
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
            ("connect", "Connect a device"),
            ("settings", "Settings"),
            ("check", "Check"),
            *([("allow", "Permissions")] if page == "allow" else []),
        ):
            self.tabs[name] = b = ttk.Button(
                top, text=text, style="Tab.TButton", command=lambda n=name: self.go(n)
            )
            b.pack(side="left")
        self.body, self.meeting = None, None
        self.bind("<Unmap>", lambda e: e.widget is self and self.meeting and self.meeting.shut())
        self.bind("<Map>", lambda e: e.widget is self and self.back())
        self.go(page)

    def back(self):
        """The window is to be seen again. Its code ended when it was put away."""
        if self.meeting and self.meeting.over.is_set():
            self.go("connect")

    def go(self, page):
        if self.meeting:
            self.meeting.shut()  # a code that nobody sees is good for nobody
            self.meeting = None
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
            wraplength=round(540 * self.k),
            justify="left",
        )
        l.pack(**{"anchor": "w", "pady": 4, **pack})
        return l

    # ---- connect a device

    def connect(self):
        keys = shortcut.word(setup.settings().get("shortcut") or shortcut.FIRST)
        m = self.meeting = connect.Connect(lambda: desk.ask(do="reload"), keys)
        box, wide = self.scrolled(), round(232 * self.k)
        self.says = self.label(box, m.says, width=540)
        self.says.pack(anchor="w", pady=(0, 10))
        both = tk.Frame(box, bg=PAPER)
        both.pack(fill="x")
        mine, theirs = (
            self.half(both, title, color, n)
            for n, (title, color) in enumerate((("Show my code", SHOW), ("Scan a code", SCAN)))
        )
        self.square = self.picture(mine, wide)
        self.label(mine, "Scan it with Athena on the phone. On another computer, type this:", 10).pack(pady=6)
        # two lines that can be copied
        self.letters = tk.Text(
            mine, height=2, width=16, font=(names.BOLD, 13), bg="white", fg=INK, relief="flat"
        )
        self.letters.tag_configure("middle", justify="center")
        self.letters.pack(pady=(0, 4))
        self.eye = self.picture(theirs, wide)
        self.camera = ttk.Button(theirs, command=lambda: (m.look(), self.fill({"says", "sees"})))
        self.camera.pack(pady=6)
        self.label(theirs, "No good camera? Type the letters below its picture:", 10).pack()
        self.typed = ttk.Entry(theirs, font=(names.FONT, 12))
        self.typed.pack(fill="x", pady=6, ipady=4)
        self.join = ttk.Button(theirs, text="Connect", style="Hot.TButton", command=self.joins)
        self.join.pack()
        self.typed.bind("<Return>", self.joins)
        self.rows = tk.Frame(box, bg=PAPER)
        self.rows.pack(fill="x", pady=(14, 0))
        self.label(box, names.PAIR_HELP, 10, SOFT, 540).pack(anchor="w", pady=8)
        self.fill({"code", "says", "sees"})
        m.begin()
        self.listen(m)

    def scrolled(self):
        """A page that can be longer than the window."""
        c = tk.Canvas(self.body, bg=PAPER, highlightthickness=0)
        bar = ttk.Scrollbar(self.body, command=c.yview)
        c.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        c.pack(side="left", fill="both", expand=True)
        box = tk.Frame(c, bg=PAPER)
        inside = c.create_window(0, 0, window=box, anchor="nw")
        c.bind("<Configure>", lambda e: c.itemconfigure(inside, width=e.width - 8))
        box.bind("<Configure>", lambda _: c.configure(scrollregion=c.bbox("all")))

        def wheel(e):
            if c.winfo_exists() and box.winfo_height() > c.winfo_height():
                c.yview_scroll(-round(e.delta / names.WHEEL) or (-1 if e.delta > 0 else 1), "units")

        self.bind("<MouseWheel>", wheel)
        return box

    def label(self, where, text, size=11, color=INK, width=232, bold=False):
        return tk.Label(
            where,
            text=text,
            bg=where["bg"],
            fg=color,
            font=(names.BOLD if bold else names.FONT, size),
            wraplength=round(width * self.k),
            justify="left",
        )

    def half(self, both, title, color, n):
        f = tk.Frame(both, bg=color, padx=14, pady=12)
        f.grid(row=0, column=n, sticky="nsew", padx=(0, 10) if not n else 0)
        both.columnconfigure(n, weight=1, uniform="half")
        self.label(f, title, 15, bold=True).pack(pady=(0, 8))
        return f

    def picture(self, where, wide):
        """A white square that keeps its size, with or without a picture in it."""
        f = tk.Frame(where, bg="white", width=wide, height=wide)
        f.pack_propagate(False)
        f.pack()
        l = tk.Label(f, bg="white", bd=0)
        l.pack(expand=True)
        return l

    def joins(self, _=None):
        self.meeting.join(self.typed.get())
        self.fill({"says"})

    def listen(self, m):
        """Looks a few times a second whether something happened, as long as the page is open."""
        if m is self.meeting:
            self.fill(m.step())
            self.after(60, self.listen, m)

    def fill(self, new):
        m = self.meeting
        if "says" in new:
            self.says.configure(text=m.says)
            self.join.state(["disabled" if m.busy else "!disabled"])
        if "done" in new:
            self.typed.delete(0, "end")
        if "code" in new:
            self.show(self.square, m.picture, True)
            self.letters.configure(state="normal")
            self.letters.delete("1.0", "end")
            self.letters.insert("1.0", m.letters[:14] + "\n" + m.letters[15:], "middle")
            self.letters.configure(state="disabled")
        if "sees" in new:
            self.camera.configure(text="Stop the camera" if m.looking else "Use the camera")
            self.show(self.eye, m.sees)
        if "list" in new:
            self.listed(m)

    def show(self, label, data, sharp=False):
        label.im = photo(data, round(228 * self.k), sharp) if data else ""  # kept, or Tk loses it
        label.configure(image=label.im)

    def listed(self, m):
        all_ = m.rows()
        if all_ == getattr(self.rows, "all", None):
            return  # or "Really?" would be gone after some seconds
        self.rows.all = all_
        for w in self.rows.winfo_children():
            w.destroy()
        if all_:
            self.label(self.rows, "Connected", 15, bold=True).pack(anchor="w", pady=(0, 4))
        for one in all_:
            self.one(m, one)
        if m.limit():
            self.label(self.rows, m.limit(), 10, SOFT, 540).pack(anchor="w", pady=4)

    def one(self, m, one):
        r = tk.Frame(self.rows, bg=CARD, padx=12, pady=8)
        r.pack(fill="x", pady=4)
        text = tk.Frame(r, bg=CARD)
        text.pack(side="left")
        self.label(text, one["name"], 12, bold=True).pack(anchor="w")
        self.label(text, one["state"], 10, SOFT).pack(anchor="w")
        gone = ttk.Button(r, text="Remove")
        gone.pack(side="right", padx=(8, 0))

        def remove():
            """The second press does it, so that nothing is lost by a slip."""
            if str(gone["text"]) == "Remove":
                gone.configure(text="Really?")
            else:
                gone.state(["disabled"])
                m.remove(one["id"])

        gone.configure(command=remove)
        if one.get("throws"):
            ttk.Button(r, text="Throw", command=self.throw).pack(side="right")
        elif one["kind"] == "phone":
            ttk.Button(r, text="Throw to this one", command=lambda: m.use(one["id"])).pack(
                side="right"
            )
        elif one["kind"] == "computer":
            ask = tk.BooleanVar(self, not one["free"])
            tk.Checkbutton(
                r,
                text="Ask me",
                variable=ask,
                bg=CARD,
                activebackground=CARD,
                font=(names.FONT, 11),
                command=lambda: m.free(one["id"], not ask.get()),
            ).pack(side="right")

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
                self.after(1500, lambda: body is self.body and self.go("connect"))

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
    Panel(OLD.get(page, page) or "connect").mainloop()
