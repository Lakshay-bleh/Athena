"""Athena: grab something on one screen with your hand, and it goes on at the other one.

Each part is a module: "from athena import eyes, hand". The parts also start each other as small
programs of their own, always the same way: python3 <this folder> post.py FILE, see __main__.py."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent  # the repository, or where pip put the package

# What the phone app, the page for the iPhone and the docs need as well stays with them. An
# installed package has a copy of it in data, see pyproject.toml
ELSEWHERE = {
    "apps": "phone-app/app/src/main/assets",
    "font": "phone-app/app/src/main/res/font",
    "iphone": "iphone",
    "stickers": "docs/stickers",
}


def data(name):
    """Where a file is that comes with Athena: a model, a sound, a picture."""
    folder, _, rest = name.partition("/")
    at = HERE / "data" / name
    return ROOT / ELSEWHERE[folder] / rest if folder in ELSEWHERE and not at.exists() else at


def python():
    """The Python that has the hand tracking and the encryption. The windows run in the system's
    own, because only that one has GTK."""
    for p in (ROOT / ".venv", *HERE.parents):
        if (p / "pyvenv.cfg").exists() and (p / "bin/python").exists():
            return str(p / "bin/python")
    return sys.executable
