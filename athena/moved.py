"""For the small files that still stand where the parts were before this package: throw.py and its
like beside README.md, and a few in desks/, windows/ and mac/. Each passes on what it is asked.

Somebody who updates has an installation that still asks there, until install.sh has run:
  the add-on in GNOME and its settings   asone control keys later lens meet mine mirror teach throw
                                         update
  the browsers                           host
  systemd                                door iphone update
  the entries among the apps             asone booklet direct heal iphone meet mine mirror news
                                         recent remote desks/ask
  the helper on other desktops           desks, and while it runs desks/ask desks/keys desks/kwin
                                         later mirror throw
  the older update.py, which imports     carry door heal later ready throw
  Windows and the Mac from the source    windows mac, in what starts with the computer
An update runs install.sh, so all but two can go one release after the first with this package.
desks/__main__.py and desks/ask.py have to stay longer: people wrote them into their own settings
of Sway and Hyprland."""

import sys
from importlib import import_module
from pathlib import Path

from athena import ROOT


def on(name, file):
    part = Path(file).resolve().relative_to(ROOT).as_posix()
    if name == "__main__":
        from athena.__main__ import run

        run(part, *sys.argv[1:])
    else:
        sys.modules[name] = import_module("athena." + part.removesuffix(".py").replace("/", "."))
