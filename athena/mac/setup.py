"""What Athena writes down on the Mac: which program the browser's add-on may talk to, and whether
it starts when you log in. Only for you, never for the whole computer."""

import json
import os
import plistlib
import subprocess
import sys
from pathlib import Path

from athena.laptop import commands, fit
from athena.laptop.keep import change, settings  # noqa: the same everywhere
from athena.mac import allow

HOST, ADDON, LABEL = "in.grabthrow.host", "gijkipkbeieijmnijkgiompmekbjgidg", "in.grabthrow.athena"
SUPPORT = Path.home() / "Library/Application Support"
BROWSERS = (
    "Google/Chrome",
    "Google/Chrome Beta",
    "Chromium",
    "Microsoft Edge",
    "BraveSoftware/Brave-Browser",
    "Vivaldi",
    "com.operasoftware.Opera",
)
AGENT = Path.home() / f"Library/LaunchAgents/{LABEL}.plist"


def loose():
    """Started from the disk image or the downloads, where the Mac runs a copy that is gone
    afterwards."""
    return commands.FROZEN and (
        "/AppTranslocation/" in sys.executable or sys.executable.startswith("/Volumes/")
    )


def browsers():
    """Lets the add-on in Chrome, Edge and the like find Athena."""
    if loose():
        return
    path = sys.executable
    if not commands.FROZEN:  # run from its folder: a small file that starts it
        import shlex

        fit.SETTINGS.mkdir(parents=True, exist_ok=True)
        f = fit.SETTINGS / "athena-host.sh"
        f.write_text("#!/bin/sh\nexec " + shlex.join(commands.athena("host")) + "\n")
        f.chmod(0o755)
        path = str(f)
    note = json.dumps(
        {
            "name": HOST,
            "description": "Athena",
            "path": path,
            "type": "stdio",
            "allowed_origins": [f"chrome-extension://{ADDON}/"],
        }
    )
    for b in BROWSERS:
        if not (SUPPORT / b).is_dir():
            continue
        to = SUPPORT / b / "NativeMessagingHosts" / f"{HOST}.json"
        to.parent.mkdir(exist_ok=True)
        if not to.exists() or to.read_text() != note:
            to.write_text(note)


def starts():
    return AGENT.exists()


def start(on):
    """Your choice in the settings; off until you want it."""
    if on:
        AGENT.parent.mkdir(parents=True, exist_ok=True)
        AGENT.write_bytes(
            plistlib.dumps(
                {
                    "Label": LABEL,
                    "ProgramArguments": commands.athena("quiet"),
                    "RunAtLoad": True,
                    "ProcessType": "Interactive",
                    "AssociatedBundleIdentifiers": [LABEL],
                }
            )
        )
    else:
        AGENT.unlink(missing_ok=True)


def remove():
    """Takes back everything above."""
    start(False)
    for b in BROWSERS:
        (SUPPORT / b / "NativeMessagingHosts" / f"{HOST}.json").unlink(missing_ok=True)


# ---- what the Mac has to allow


def missing():
    """[(key, name)] of what is not allowed yet. A fresh program looks, because this one would not
    hear of a change."""
    try:
        said = subprocess.run(
            commands.athena("allowed"),
            capture_output=True,
            text=True,
            timeout=20,
            env={k: v for k, v in os.environ.items() if k != "ATHENA_LOG"},
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    line = next((l for l in reversed(said.splitlines()) if l.startswith("[")), "[]")
    return [(k, allow.NAMES[k]) for k in json.loads(line)]


def ask_for(what):
    allow.ask_for(what)


def place():
    return (
        ("you", "Drag Athena into the Applications folder and start it from there")
        if loose()
        else None
    )


def permissions():
    left = missing()
    return [
        ("you", f"Allow {name} for Athena under System Settings > Privacy & Security")
        for _, name in left
    ] or ("ok", "The Mac lets Athena work")


CHECKS = (place, permissions)
