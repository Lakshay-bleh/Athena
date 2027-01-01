"""The notebooks in a plain window: a shelf, and one page after the other with the arrow keys. New
pages from the phone turn up while it is open."""

import json
import threading
import tkinter as tk
from pathlib import Path

from athena.laptop import fit
from athena import booklet, shelf
from athena.laptop import desk, local, names, win

PAPER, INK, SOFT, HOT = "#FFF6F1", "#3B1F33", "#8A6F7F", "#FF8FB3"
NAMES = {"Photo": "Photo", "Clean": "Clean", "Cute": "Cute notes"}


class Notes(tk.Tk):
    def __init__(self, folder=None, n=1):
        win.sharp()
        super().__init__(className="Athena")
        self.title("Athena Notes")
        k = max(1, self.winfo_fpixels("1i") / 96)
        self.geometry(f"{round(900 * k)}x{round(820 * k)}")
        self.configure(bg=PAPER)
        names.icon(self, fit.HERE)
        self.k, self.folder, self.n, self.kind, self.kept = k, None, 1, "Photo", []
        self.bar = tk.Frame(self, bg=PAPER)
        self.bar.pack(fill="x", padx=14, pady=10)
        self.space = tk.Canvas(self, bg=PAPER, highlightthickness=0)
        self.space.pack(fill="both", expand=True)
        self.space.bind("<Configure>", lambda _: self.draw())
        for keys, step in (
            (("<Left>", "<Up>", "<Prior>"), -1),
            (("<Right>", "<Down>", "<Next>", "<space>"), 1),
        ):
            for key in keys:
                self.bind(key, lambda _, s=step: self.turn(s))
        self.bind(
            "<MouseWheel>",
            lambda e: (
                self.turn(-1 if e.delta > 0 else 1)
                if self.folder
                else self.space.yview_scroll(-e.delta // names.WHEEL, "units")
            ),
        )
        self.bind("<Escape>", lambda _: self.shelf())
        threading.Thread(target=self.listen, daemon=True).start()
        self.open(folder, n) if folder else self.shelf()

    # ---- what is shown

    def buttons(self, *all):
        for c in self.bar.winfo_children():
            c.destroy()
        for text, do, on in all:
            tk.Button(
                self.bar,
                text=text,
                command=do,
                bg=HOT if on else "white",
                fg=INK,
                relief="flat",
                padx=14,
                pady=5,
                font=(names.FONT, 11),
            ).pack(side="left", padx=4)

    def shelf(self):
        self.folder = None
        self.title("Athena Notes")
        self.buttons(
            (
                "Folder",
                lambda: (shelf.HOME.mkdir(parents=True, exist_ok=True), desk.open(str(shelf.HOME))),
                False,
            )
        )
        self.draw()

    def open(self, folder, n=1):
        self.folder, self.n = Path(folder), int(n)
        self.top()
        self.lift()
        self.focus_force()
        self.draw()

    def top(self):
        """The buttons depend on what there is of this notebook."""

        def show(kind):
            self.kind = kind
            self.top()
            self.draw()

        self.title(shelf.name(self.folder)[0])
        there = shelf.kinds(self.folder)
        if self.kind not in there:
            self.kind = "Photo"
        self.buttons(
            ("All notebooks", self.shelf, False),
            *((NAMES[k], lambda k=k: show(k), k == self.kind) for k in there),
            ("PDF", self.pdf, False),
        )

    def pdf(self):
        name = self.folder.name + ("" if self.kind == "Photo" else f" ({self.kind.lower()})")
        f = self.folder / f"{name}.pdf"
        f = f if f.exists() else next(iter(self.folder.glob("*.pdf")), None)
        if f:
            desk.open(str(f))

    def turn(self, step):
        if not self.folder:
            return
        have = sorted(shelf.pages(self.folder))
        if not have:
            return
        i = min(range(len(have)), key=lambda i: abs(have[i] - self.n))
        self.n = have[max(0, min(len(have) - 1, i + step))]
        self.draw()

    def draw(self):
        from PIL import Image, ImageOps, ImageTk

        c = self.space
        c.delete("all")
        self.kept = []
        wide, high = c.winfo_width(), c.winfo_height()
        if wide < 50:
            return

        def picture(path, w, h):
            im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
            im.thumbnail((max(20, int(w)), max(20, int(h))), Image.LANCZOS)
            self.kept.append(ImageTk.PhotoImage(im))
            return self.kept[-1], im.size

        if self.folder:
            have = shelf.pages(self.folder, self.kind)
            if not have:
                return
            n = self.n if self.n in have else min(have, key=lambda x: abs(x - self.n))
            im, (w, h) = picture(have[n], wide - 60, high - 60)
            c.create_rectangle(
                wide / 2 - w / 2 + 5,
                10 + 6,
                wide / 2 + w / 2 + 5,
                10 + h + 6,
                fill="#E9D9D3",
                width=0,
            )
            c.create_image(wide / 2, 10, image=im, anchor="n")
            c.create_text(
                wide / 2,
                high - 18,
                text=f"{sorted(have).index(n) + 1} / {len(have)}",
                fill=SOFT,
                font=(names.FONT, 11),
            )
            c.configure(scrollregion=(0, 0, wide, high))
            return
        k, books = self.k, shelf.booklets()
        if not books:
            c.create_text(
                wide / 2, high / 2, text="No notebooks yet", fill=SOFT, font=(names.FONT, 16)
            )
            return
        cell, tall = 210 * k, 290 * k
        many = max(1, int(wide // cell))
        for i, f in enumerate(books):
            x, y = (i % many + 0.5) * wide / many, 14 + i // many * tall
            pages = shelf.pages(f)
            im, (w, h) = picture(pages[min(pages)], 170 * k, 215 * k)
            tag = f"book{i}"
            c.create_rectangle(
                x - w / 2 + 3, y + 4, x + w / 2 + 3, y + h + 4, fill="#E9D9D3", width=0, tags=tag
            )
            c.create_image(x, y, image=im, anchor="n", tags=tag)
            name, when = shelf.name(f)
            c.create_text(
                x,
                y + 222 * k,
                text=name[:26],
                fill=INK,
                font=(names.BOLD, 12),
                anchor="n",
                tags=tag,
            )
            c.create_text(
                x, y + 246 * k, text=when, fill=SOFT, font=(names.FONT, 10), anchor="n", tags=tag
            )
            c.tag_bind(
                tag, "<Button-1>", lambda _, f=f: self.open(f, min(shelf.pages(f), default=1))
            )
        c.configure(scrollregion=(0, 0, wide, 14 + (len(books) + many - 1) // many * tall))

    # ---- what the rest of Athena says to an open notebook, see booklet.say

    def listen(self):
        srv = local.listen(booklet.sock())
        while True:
            c, _ = srv.accept()
            try:
                with c:
                    c.settimeout(2)
                    m = json.loads(c.makefile("r", encoding="utf-8").readline() or "{}")
                    got, done = {}, threading.Event()
                    self.after(0, lambda: (got.update(self.said(m)), done.set()))
                    done.wait(2)
                    c.sendall((json.dumps(got) + "\n").encode())
            except (OSError, ValueError):
                pass

    def said(self, m):
        folder, do = m.get("folder"), m.get("do")
        here = self.folder and (not folder or Path(folder) == self.folder)
        if do == "page":
            self.open(folder, m.get("page") or 1)
            return {"ok": True, "window": self.title()}
        if do == "look" and here:
            self.top()
            self.draw()
        if do == "gone" and here:
            self.shelf()
        return {
            "ok": True,
            "open": bool(here),
            "folder": str(self.folder or ""),
            "shown": [0, self.n],
            "kind": self.kind,
            "window": self.title(),
        }


def main(folder=None, n="1", *_):
    fit.booklets()
    if not folder:
        a = booklet.say(do="where")
        if a:
            return win.activate(
                next((h for h in win.windows() if win.title(h) == a.get("window")), 0)
            )
    Notes(folder, int(n)).mainloop()
