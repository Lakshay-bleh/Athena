"""What things are called and how they look on the Mac."""

import os
import sys

THIS, SYSTEM, SHORTCUT_PLACE = "a Mac", "the Mac", "in the menu bar"
FONT, BOLD, DRAWN = (
    "Helvetica Neue",
    "Helvetica Neue Medium",
    ("/System/Library/Fonts/HelveticaNeue.ttc", "/System/Library/Fonts/Helvetica.ttc"),
)
FOLDERS, WHEEL = "/usr/bin/open", 1
CTRL, NOT_TEXT = 4 | 8, 0  # what Tk calls Ctrl and Cmd; Option types letters
SWAPPED = True  # until Tk 8.7 the right button was the second one here
CAMERA_HELP = "look under System Settings > Privacy & Security > Camera"
PAIR_HELP = "If the Mac asks, let Athena find devices on your network."


def icon(window, here):
    """A window belongs to the program, whose icon the Dock already shows. It comes to the front by
    itself, because Athena has no icon in the Dock."""
    try:
        from AppKit import NSApplication

        app = NSApplication.sharedApplication()
        app.setActivationPolicy_(0)
        window.after(50, lambda: app.activateIgnoringOtherApps_(True))
    except ImportError:
        pass


def output():
    return open(os.devnull, "w")


def pipes():
    return sys.stdin.buffer, sys.stdout.buffer
