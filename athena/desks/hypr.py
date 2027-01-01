"""Hyprland, through hyprctl and its line of events: see its wiki under "Using hyprctl" and "IPC",
and /usr/share/hypr/stubs.
Since its settings are written in Lua, orders are Lua too. Older ones, with hyprland.conf, are asked
in their own words."""

import json
import os
import socket
import threading
from pathlib import Path

from athena.desks.base import Desk, Guard, grim, run, said

MODS = {
    "<super>": "SUPER",
    "<ctrl>": "CTRL",
    "<control>": "CTRL",
    "<alt>": "ALT",
    "<shift>": "SHIFT",
}


class Hypr(Desk):
    name = "Hyprland"

    def __init__(self):
        super().__init__()
        self.bound, self.guard, self.was = [], None, {}
        self.lua = (said("hyprctl", "-j", "status") or {}).get("configProvider") == "lua"
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        path = (
            Path(os.environ.get("XDG_RUNTIME_DIR", ""))
            / "hypr"
            / os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "")
            / ".socket2.sock"
        )
        try:
            with socket.socket(socket.AF_UNIX) as s:
                s.connect(str(path))
                for line in s.makefile("r", errors="replace"):
                    name, _, rest = line.strip().partition(">>")
                    if name == "activewindowv2" and rest:
                        self.changed("0x" + rest)
        except OSError as e:
            print("no events from Hyprland", e, flush=True)

    @staticmethod
    def win(c):
        return {
            "key": c["address"],
            "title": c.get("title") or "",
            "cls": c.get("class") or "",
            "id": c.get("class") or "",
            "pid": c.get("pid") or 0,
            "rect": (*c["at"], *c["size"]),
        }

    def windows(self):
        here = {m["activeWorkspace"]["id"] for m in said("hyprctl", "-j", "monitors") or []}
        all = [
            c
            for c in said("hyprctl", "-j", "clients") or []
            if c.get("mapped") and not c.get("hidden") and c["workspace"]["id"] in here
        ]
        return [
            {**self.win(c), "front": c.get("focusHistoryID") == 0}
            for c in sorted(all, key=lambda c: c.get("focusHistoryID", 99))
        ]

    def front(self):
        c = said("hyprctl", "-j", "activewindow")
        return self.win(c) if c and c.get("address") else None

    def picture(self, win, path):
        return grim(win, path)

    @staticmethod
    def do(*order):
        ok, out = run("hyprctl", *order)
        return ok and out.strip() == "ok"

    def tell(self, lua, *old):
        return self.do("dispatch", f"hl.dsp.{lua}") if self.lua else self.do("dispatch", *old)

    def opacity(self, win, name, value):
        """The order that sets it."""
        at = f"address:{win['key']}"
        return (
            (
                "dispatch",
                f'hl.dsp.window.set_prop({{window="{at}", prop="{name}", value="{value}"}})',
            )
            if self.lua
            else ("setprop", at, name, str(value))
        )

    def see_through(self, win, on):
        both = ("opacity", "opacity_inactive")
        if on:
            for n in both:  # you may have set your own
                said = run("hyprctl", "getprop", f"address:{win['key']}", n)[1].strip()
                self.was[n] = said if said.replace(".", "", 1).isdigit() else "1"
            self.guard = Guard(
                "sh",
                "-c",
                'hyprctl "$1" "$2" "$3" "$4"; hyprctl "$5" "$6" "$7" "$8"',
                "sh",
                *(w for n in both for w in (*self.opacity(win, n, self.was[n]), "", "")[:4]),
            )
        ok = all([self.do(*self.opacity(win, n, 0 if on else self.was.get(n, 1))) for n in both])
        if not on and self.guard:
            self.guard.let_go()
            self.guard = None
        return ok

    def close(self, win):
        return self.tell(
            f'window.close({{window="address:{win["key"]}"}})',
            "closewindow",
            f"address:{win['key']}",
        )

    def activate(self, win):
        return self.tell(
            f'focus({{window="address:{win["key"]}"}})', "focuswindow", f"address:{win['key']}"
        )

    def bind(self, all, call):
        from athena.desks import ask

        good = True
        for which, short in all.items():
            if not short:
                continue
            mods, key = [], short
            for name, own in MODS.items():
                i = key.lower().find(name)
                if i >= 0:
                    mods.append(own)
                    key = key[:i] + key[i + len(name) :]
            if self.lua:
                ok, off = (
                    self.do(
                        "eval",
                        f"hl.bind({json.dumps(' + '.join([*mods, key]))}, hl.dsp.exec_cmd({json.dumps(ask.order(which))}))",
                    ),
                    ("eval", f"hl.unbind({json.dumps(' + '.join([*mods, key]))})"),
                )
            else:
                ok, off = (
                    self.do("keyword", "bind", f"{' '.join(mods)},{key},exec,{ask.order(which)}"),
                    ("keyword", "unbind", f"{' '.join(mods)},{key}"),
                )
            if ok:
                self.bound.append(off)
            good &= ok
        return good

    def close_tab(self, win):
        self.activate(win)
        return run("wtype", "-M", "ctrl", "w", "-m", "ctrl")[0]

    def stop(self):
        for off in self.bound:
            self.do(*off)
