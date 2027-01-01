"""Another computer wants to throw something here: one question, three answers. How the program ends
is the answer: 10 yes, 11 always, 0 no."""

import sys
import tkinter as tk
from tkinter import ttk

from athena.laptop import fit
from athena import mates
from athena.laptop import names, win
from athena.laptop.panel import HOT, INK, PAPER


def main(text=""):
    win.sharp()
    w = tk.Tk(className="Athena")
    k = max(1, w.winfo_fpixels("1i") / 96)
    w.title("Athena")
    w.configure(bg=PAPER, padx=round(22 * k), pady=round(18 * k))
    names.icon(w, fit.HERE)
    s = ttk.Style(w)
    s.theme_use("clam")
    s.configure(
        "TButton", background="#FFFFFF", foreground=INK, padding=(14, 7), font=(names.FONT, 11)
    )
    s.configure("Hot.TButton", background=HOT, foreground="white", font=(names.BOLD, 11))
    tk.Label(
        w,
        text=text,
        bg=PAPER,
        fg=INK,
        font=(names.BOLD, 13),
        wraplength=round(380 * k),
        justify="left",
    ).pack(anchor="w", pady=(0, 14))
    row, said = ttk.Frame(w), [0]

    def end(how):
        said[0] = how
        w.destroy()

    row.pack(anchor="e")
    for n, how, look in (
        ("Not now", 0, "TButton"),
        ("Always", 11, "TButton"),
        ("Let it in", 10, "Hot.TButton"),
    ):
        ttk.Button(row, text=n, style=look, takefocus=False, command=lambda h=how: end(h)).pack(
            side="left", padx=4
        )
    # no key says yes, so that somebody who is typing lets nothing in by accident
    w.bind("<Escape>", lambda _: end(0))
    w.attributes("-topmost", True)
    w.after(mates.PATIENCE * 1000, lambda: end(0))
    w.mainloop()
    sys.exit(said[0])
