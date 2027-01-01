"""Sway, through swaymsg: see sway-ipc(7) and sway(5)."""

import json
import subprocess
import threading

from athena.desks.base import Desk, Guard, grim, run, said

MODS = {
    "<Super>": "Mod4",
    "<Ctrl>": "Control",
    "<Control>": "Control",
    "<Alt>": "Mod1",
    "<Shift>": "Shift",
}


def keys(short):
    """ "<Super>g" as "Mod4+g"."""
    out = []
    for name, own in MODS.items():
        if name.lower() in short.lower():
            i = short.lower().index(name.lower())
            short = short[:i] + short[i + len(name) :]
            out.append(own)
    return "+".join([*out, short])


def leaves(node, seen=True):
    """All windows below this node. seen: on a workspace that is on a screen now."""
    if node.get("type") == "workspace":
        seen = not node.get("name", "").startswith("__")
    below = node.get("nodes", []) + node.get("floating_nodes", [])
    if node.get("pid") and not below and node.get("type") in ("con", "floating_con"):
        if seen and node.get("visible", True):
            yield node
    for n in below:
        yield from leaves(n, seen)


class Sway(Desk):
    name = "Sway"

    def __init__(self):
        super().__init__()
        self.listener = subprocess.Popen(
            ["swaymsg", "-m", "-r", "-t", "subscribe", '["window"]'],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )

        def listen():
            for line in self.listener.stdout:
                try:
                    m = json.loads(line)
                except ValueError:
                    continue
                if m.get("change") == "focus":
                    self.changed(m["container"]["id"])

        threading.Thread(target=listen, daemon=True).start()
        self.bound, self.guard = [], None

    def win(self, n):
        r, props = n["rect"], n.get("window_properties") or {}
        bar = n.get("deco_rect", {}).get("height", 0)
        return {
            "key": n["id"],
            "title": n.get("name") or "",
            "cls": n.get("app_id") or props.get("class") or "",
            "id": n.get("app_id") or "",
            "pid": n["pid"],
            "rect": (r["x"], r["y"], r["width"], r["height"]),
            "bar": bar,
            "front": n.get("focused", False),
        }

    def windows(self):
        all = [self.win(n) for n in leaves(said("swaymsg", "-r", "-t", "get_tree") or {})]
        return sorted(all, key=lambda w: not w["front"])

    def front(self):
        return next((w for w in self.windows() if w["front"]), None)

    def picture(self, win, path):
        return grim(win, path)

    def tell(self, win, order):
        return run("swaymsg", f"[con_id={int(win['key'])}] {order}")[0]

    def see_through(self, win, on):
        if on:
            self.guard = Guard("swaymsg", f"[con_id={int(win['key'])}] opacity set 1")
        ok = self.tell(win, f"opacity set {0 if on else 1}")
        if not on and self.guard:
            self.guard.let_go()
            self.guard = None
        return ok

    def close(self, win):
        return self.tell(win, "kill")

    def activate(self, win):
        return self.tell(win, "focus")

    def bind(self, all, call):
        from athena.desks import ask

        good = True
        for which, short in all.items():
            if not short:
                continue
            ok = run("swaymsg", f"bindsym --no-repeat {keys(short)} exec {ask.order(which)}")[0]
            if ok:
                self.bound.append(keys(short))
            good &= ok
        return good

    def close_tab(self, win):
        self.activate(win)
        return run("wtype", "-M", "ctrl", "w", "-m", "ctrl")[0]

    def stop(self):
        for k in self.bound:
            run("swaymsg", f"unbindsym {k}")
        self.listener.terminate()
