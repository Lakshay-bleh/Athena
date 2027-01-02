"""Browsers that come as a Snap or a Flatpak live in a box: they can't start a program of the laptop
or reach Athena's own folder. So the add-on's helper, host.py, is copied into the browser's box and
runs in there. It listens in the one folder that the box and the desktop share anyway, and Athena
asks it from outside. No box gets a new permission for this.

Firefox as a Snap is the exception. It asks the desktop (the WebExtensions portal) to start host.py
outside, after the person said yes; install.sh writes what the portal looks for.

boxed.py setup, boxed.py remove: what install.sh runs."""

import json, sys
from pathlib import Path
from athena import HERE

NAME = "in.grabthrow.host"
CHROME = {"allowed_origins": ["chrome-extension://gijkipkbeieijmnijkgiompmekbjgidg/"]}
FIREFOX = {"allowed_extensions": ["grab-throw@athena"]}

# where each one looks for its helpers, seen from the home folder
SNAPS = {
    "chromium": "snap/chromium/common/chromium/NativeMessagingHosts",
    "brave": "snap/brave/current/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts",
    "vivaldi": "snap/vivaldi/current/.config/vivaldi/NativeMessagingHosts",
}
FLATPAKS = {
    "com.google.Chrome": "config/google-chrome/NativeMessagingHosts",
    "org.chromium.Chromium": "config/chromium/NativeMessagingHosts",
    "com.brave.Browser": "config/BraveSoftware/Brave-Browser/NativeMessagingHosts",
    "com.microsoft.Edge": "config/microsoft-edge/NativeMessagingHosts",
    "com.vivaldi.Vivaldi": "config/vivaldi/NativeMessagingHosts",
    "org.mozilla.firefox": ".mozilla/native-messaging-hosts",
    "io.gitlab.librewolf-community": ".librewolf/native-messaging-hosts",
}
SNAP_BIN = Path("/snap/bin")
FLATPAK_BIN = Path("/var/lib/flatpak/exports/bin")


def is_fox(folder):
    return folder.endswith("native-messaging-hosts")


def folders(home):
    """(where the helper goes, what has to be there already) for every browser in a box."""
    for where in SNAPS.values():
        # snap/NAME/common or snap/NAME/current: there once the browser has run
        yield home / where, home.joinpath(*Path(where).parts[:3])
    for app, where in FLATPAKS.items():
        box = home / ".var/app" / app
        # Firefox chooses its profile by the folders it finds, so none is made for it
        yield box / where, box / Path(where).parts[0] if is_fox(where) else box


def put(f, text, mode):
    """In one go, and never through a link that somebody left there."""
    new = f.with_name(f.name + ".new")
    new.unlink(missing_ok=True)
    new.write_text(text)
    new.chmod(mode)
    new.replace(f)


def helper():
    """host.py as it runs in a box, where Python may lie somewhere else than on the laptop."""
    return "#!/usr/bin/env -S python3 -IS\n" + (HERE / "host.py").read_text().split("\n", 1)[1]


def setup(home=None):
    """The helper for every boxed browser that is here. Returns where it was put."""
    done = []
    for to, needs in folders(home or Path.home()):
        if not needs.is_dir():
            continue
        program = to / f"{NAME}.py"
        note = {"name": NAME, "description": "Athena", "path": str(program), "type": "stdio"}
        try:
            to.mkdir(parents=True, exist_ok=True)
            put(program, helper(), 0o755)
            note |= FIREFOX if is_fox(to.name) else CHROME
            put(to / f"{NAME}.json", json.dumps(note), 0o644)
            done.append(to)
        except OSError as e:
            print(f"The browser add-on has no helper in {to}: {e}", file=sys.stderr)
    return done


def remove(home=None):
    for to, _ in folders(home or Path.home()):
        for f in (to / f"{NAME}.py", to / f"{NAME}.json"):
            f.unlink(missing_ok=True)


def sockets(run):
    """Where the helpers listen: in Athena's own folder, and in those of the browsers named above.
    Another boxed program could only pretend to be a browser, so it isn't asked."""
    boxes = [f"snap.{n}" for n in SNAPS] + [f"app/{n}" for n in FLATPAKS]
    for d in (run, *(run.parent / b / run.name for b in boxes)):
        yield from d.glob("chrome-*.sock")


def flatpak(desktop):
    return desktop.strip().lower().removesuffix(".desktop") in {n.lower() for n in FLATPAKS}


def command(desktop, home=None):
    """The command of the boxed browser behind this desktop entry, or None. The name alone isn't
    enough: Firefox can be here as a package and as a Flatpak, with other tabs in each."""
    name = desktop.strip().removesuffix(".desktop")
    if name in FLATPAKS:
        tops = FLATPAK_BIN, (home or Path.home()) / ".local/share/flatpak/exports/bin"
        return next((str(t / name) for t in tops if (t / name).exists()), None)
    snap, _, app = name.partition("_")
    if app and snap in (*SNAPS, "firefox"):
        f = SNAP_BIN / (snap if app == snap else f"{snap}.{app}")
        return str(f) if f.exists() else None
    return None


if __name__ == "__main__":
    {"setup": setup, "remove": remove}[sys.argv[1]]()
