"""Athena's own window: pairing, the settings and the check. Names, not explanations."""
import subprocess
import threading
import tkinter as tk
from tkinter import ttk

from windows import fit
import own
from windows import commands, desk, phones, setup, shortcut, win

PAPER, INK, SOFT, HOT, CARD = "#FFF6F1", "#1A1614", "#7A6A63", "#F4401F", "#FFFFFF"
STATES = {"ok": ("✓", "#1E8E5A"), "fixed": ("✓", "#1E8E5A"), "you": ("!", HOT), "tip": ("·", SOFT)}


def codes(text, size=300):
    """The code for the phone's camera."""
    import cv2
    q = cv2.QRCodeEncoder_create().encode(text)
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
        self.k = k = self.winfo_fpixels("1i") / 96
        self.geometry(f"{round(460 * k)}x{round(620 * k)}")
        self.configure(bg=PAPER)
        try: self.iconbitmap(str(fit.HERE / "windows/athena.ico"))
        except tk.TclError: pass
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", background=PAPER, foreground=INK, font=("Segoe UI", 11))
        s.configure("Hot.TButton", background=HOT, foreground="white", borderwidth=0, padding=(18, 9), font=("Segoe UI Semibold", 11))
        s.map("Hot.TButton", background=[("active", "#D93414")])
        s.configure("TButton", background=CARD, borderwidth=1, padding=(14, 7))
        s.configure("Tab.TButton", background=PAPER, borderwidth=0, padding=(10, 8), foreground=SOFT)
        s.configure("On.Tab.TButton", foreground=HOT, font=("Segoe UI Semibold", 11))
        top = ttk.Frame(self)
        top.pack(fill="x", padx=18, pady=(14, 0))
        self.tabs = {}
        for name, text in (("pair", "Phone"), ("settings", "Settings"), ("check", "Check")):
            self.tabs[name] = b = ttk.Button(top, text=text, style="Tab.TButton", command=lambda n=name: self.go(n))
            b.pack(side="left")
        self.body, self.pairing = None, None
        self.go(page)

    def go(self, page):
        if self.pairing: self.pairing.close(); self.pairing = None
        if self.body: self.body.destroy()
        for n, b in self.tabs.items(): b.configure(style="On.Tab.TButton" if n == page else "Tab.TButton")
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True, padx=28, pady=14)
        getattr(self, page)()

    def words(self, text, size=11, color=INK, bold=False, **pack):
        l = tk.Label(self.body, text=text, bg=PAPER, fg=color, font=("Segoe UI Semibold" if bold else "Segoe UI", size), wraplength=round(400 * self.k), justify="left")
        l.pack(**{"anchor": "w", "pady": 4, **pack})
        return l

    # ---- the phone

    def pair(self, again=False):
        p = phones.load()
        if p and not again:
            self.words(p.get("name") or "Your phone", 22, bold=True)
            self.words(f"{shortcut.word(setup.settings().get('shortcut') or shortcut.FIRST)}, open hand, fist, carry, open.", color=SOFT)
            ttk.Button(self.body, text="Throw", style="Hot.TButton", command=self.throw).pack(anchor="w", pady=(18, 6))
            ttk.Button(self.body, text="Another phone", command=lambda: self.again(True)).pack(anchor="w", pady=4)
            ttk.Button(self.body, text="Forget this phone", command=lambda: (phones.forget(), self.again())).pack(anchor="w", pady=4)
            return
        self.words("Pair your phone", 22, bold=True)
        if not phones.addresses(): self.words("Join your Wi-Fi first, the same one as the phone.", color=HOT); ttk.Button(self.body, text="Try again", command=lambda: self.go("pair")).pack(anchor="w"); return
        self.words("In Athena on the phone: Phone to phone, then Scan.", color=SOFT)
        self.pairing = phones.Pairing(lambda name: self.after(0, self.friends, name))
        self.pairing.start()
        self.code = photo(codes(self.pairing.text(), round(330 * self.k)))
        tk.Label(self.body, image=self.code, bg="white", bd=0, padx=12, pady=12).pack(pady=12)
        self.words("If Windows asks, allow Athena on private networks.", 10, SOFT)

    def again(self, again=False): self.go("pair") if not again else (self.body.destroy(), self.fresh(), self.pair(True))
    def fresh(self): self.body = ttk.Frame(self); self.body.pack(fill="both", expand=True, padx=28, pady=14)

    def friends(self, name):
        self.pairing = None
        setup.change(phone_name=None)
        desk.ask(do="reload")
        self.go("pair")

    def throw(self): self.iconify(); self.after(400, lambda: desk.ask(do="press"))

    # ---- the settings

    def settings(self):
        s = setup.settings()
        rows = ttk.Frame(self.body)
        rows.pack(fill="x")
        rows.columnconfigure(1, weight=1)
        self.row = 0

        def row(name, widget):
            tk.Label(rows, text=name, bg=PAPER, fg=INK, font=("Segoe UI", 11)).grid(row=self.row, column=0, sticky="w", pady=9, padx=(0, 18))
            widget.grid(row=self.row, column=1, sticky="ew", pady=9)
            self.row += 1
            return widget

        def save(**new): setup.change(**new); desk.ask(do="reload")

        for key, name in (("shortcut", "Shortcut"), ("shortcut_send", "Send without a hand"), ("shortcut_fetch", "Fetch without a hand")):
            e = row(name, ttk.Entry(rows, justify="center"))
            e.insert(0, s.get(key) or (shortcut.FIRST if key == "shortcut" else "None"))
            e.configure(state="readonly")
            e.bind("<KeyPress>", lambda ev, e=e, key=key: self.press(ev, e, key, save))
        eyes = row("Camera", ttk.Combobox(rows, state="readonly"))
        eyes["values"] = [f"Camera {s.get('camera') or 0}"]
        eyes.current(0)

        def cameras():
            from windows import camera
            all = camera.names()
            if all: self.after(0, lambda: (eyes.configure(values=all), eyes.current(min(int(s.get("camera") or 0), len(all) - 1))))
        if str(s.get("camera") or "0").isdigit(): threading.Thread(target=cameras, daemon=True).start()
        eyes.bind("<<ComboboxSelected>>", lambda _: save(camera=str(eyes.current())))
        grab = row("Grab", ttk.Combobox(rows, state="readonly", values=("Fist", "Pinch")))
        grab.current(s.get("grab") == "pinch")
        grab.bind("<<ComboboxSelected>>", lambda _: save(grab="pinch" if grab.current() else None))
        for name, on, do in (("Sounds", s.get("sounds", True), lambda v: save(sounds=None if v else False)), ("Start with Windows", setup.starts(), setup.start)):
            v = tk.BooleanVar(value=bool(on))
            box = tk.Checkbutton(rows, variable=v, bg=PAPER, activebackground=PAPER, anchor="w", command=lambda v=v, do=do: do(v.get()))
            box.v = v
            row(name, box)
        ttk.Button(self.body, text="Browser add-on", command=self.addon).pack(anchor="w", pady=(18, 4))

    def press(self, ev, e, key, save):
        if ev.keysym in ("Escape", "BackSpace", "Delete") and key != "shortcut": text = "None"
        else:
            held = [n for n, codes in (("Win", (0x5B, 0x5C)), ("Ctrl", (0x11,)), ("Alt", (0x12,)), ("Shift", (0x10,))) if win.held(*codes)]
            name = chr(ev.keycode) if 0x30 <= ev.keycode <= 0x5A else ev.keysym.capitalize()
            text = "+".join([*held, name])
            if not shortcut.read(text): return "break"
        e.configure(state="normal")
        e.delete(0, "end")
        e.insert(0, text)
        e.configure(state="readonly")
        save(**{key: None if text == "None" else text})
        return "break"

    def addon(self):
        """Browsers let you load it from its folder, so both are shown side by side."""
        subprocess.Popen(["explorer", str(fit.HERE / "chrome-addon")])
        browser = desk.standard()
        if browser: subprocess.Popen([browser, "edge://extensions" if "msedge" in browser else "chrome://extensions"])

    # ---- the check

    def check(self):
        self.words("Check", 22, bold=True)
        p = subprocess.Popen(commands.athena("check", "--lines"), stdout=subprocess.PIPE, creationflags=commands.NO_WINDOW, encoding="utf-8")
        body = self.body

        def read():
            import json
            for l in p.stdout:
                try: m = json.loads(l)
                except ValueError: continue
                self.after(0, lambda m=m: body is self.body and self.line(m))
            self.after(0, lambda: body is self.body and self.words("Done", color=SOFT))
        threading.Thread(target=read, daemon=True).start()

    def line(self, m):
        mark, color = STATES.get(m["state"], STATES["tip"])
        r = tk.Frame(self.body, bg=PAPER)
        r.pack(fill="x", pady=5)
        tk.Label(r, text=mark, bg=PAPER, fg=color, font=("Segoe UI Semibold", 14), width=2).pack(side="left", anchor="n")
        tk.Label(r, text=m["text"], bg=PAPER, fg=INK, font=("Segoe UI", 11), wraplength=round(340 * self.k), justify="left").pack(side="left", anchor="w")


def main(page="", *_):
    Panel(page or "pair").mainloop()
