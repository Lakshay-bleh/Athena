"""What Athena on Windows and on the Mac have in common. What only one of them can do is in the
folders windows and mac, under the same names in both:
"from laptop import win" is windows/win.py there and mac/win.py here."""

import importlib
import os
import sys

SYSTEM = os.environ.get("ATHENA_SYSTEM") or ("mac" if sys.platform == "darwin" else "windows")
THEIRS = {
    "allow",
    "bar",
    "desk",
    "eyes",
    "fix",
    "front",
    "local",
    "names",
    "rig",
    "setup",
    "shortcut",
    "surface",
    "win",
}


def __getattr__(name):
    if name not in THEIRS:
        raise AttributeError(name)
    return importlib.import_module(f"athena.{SYSTEM}.{name}")
