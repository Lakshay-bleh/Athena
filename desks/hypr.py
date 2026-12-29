"""Hyprland, through hyprctl and its line of events: see its wiki under "Using hyprctl" and "IPC"."""
import os
import socket
import threading
from pathlib import Path

from desks.base import Desk, grim, run, said

MODS = {"<super>": "SUPER", "<ctrl>": "CTRL", "<control>": "CTRL", "<alt>": "ALT", "<shift>": "SHIFT"}


class Hypr(Desk):
    name = "Hyprland"

    def __init__(self):
        super().__init__()
        self.bound = []
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        path = Path(os.environ.get("XDG_RUNTIME_DIR", "")) / "hypr" / os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "") / ".socket2.sock"
        try:
            with socket.socket(socket.AF_UNIX) as s:
                s.connect(str(path))
                for line in s.makefile("r", errors="replace"):
                    name, _, rest = line.strip().partition(">>")
                    if name == "activewindowv2" and rest: self.changed("0x" + rest)
        except OSError as e: print("no events from Hyprland", e, flush=True)

    @staticmethod
    def win(c): return {"key": c["address"], "title": c.get("title") or "", "cls": c.get("class") or "", "id": c.get("class") or "", "pid": c.get("pid") or 0, "rect": (*c["at"], *c["size"])}

    def windows(self):
        here = {m["activeWorkspace"]["id"] for m in said("hyprctl", "-j", "monitors") or []}
        all = [c for c in said("hyprctl", "-j", "clients") or [] if c.get("mapped") and not c.get("hidden") and c["workspace"]["id"] in here]
        return [{**self.win(c), "front": c.get("focusHistoryID") == 0} for c in sorted(all, key=lambda c: c.get("focusHistoryID", 99))]

    def front(self):
        c = said("hyprctl", "-j", "activewindow")
        return self.win(c) if c and c.get("address") else None

    def picture(self, win, path): return grim(win, path)

    @staticmethod
    def do(*order):
        ok, out = run("hyprctl", *order)
        return ok and out.strip() == "ok"

    def see_through(self, win, on):
        return False

    def close(self, win): return self.do("dispatch", "closewindow", f"address:{win['key']}")
    def activate(self, win): return self.do("dispatch", "focuswindow", f"address:{win['key']}")
