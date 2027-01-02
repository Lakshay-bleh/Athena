"""The icon in the menu bar, its menu, the messages and the shortcut, the way the Mac wants them.
The rest is in laptop/tray.py."""

import ctypes
import struct
import subprocess
import threading

from AppKit import NSApplication, NSImage, NSMenu, NSMenuItem, NSSound, NSStatusBar
from Foundation import NSNetService, NSObject
from PyObjCTools import AppHelper

from athena.laptop import commands, fit, phones, tray
from athena.mac import ask, shortcut


def code(four):
    return struct.unpack(">I", four.encode())[0]


class Kind(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_uint32), ("what", ctypes.c_uint32)]


class Id(ctypes.Structure):
    _fields_ = [("mark", ctypes.c_uint32), ("n", ctypes.c_uint32)]


class HotKeys:
    """Keys that are heard whatever app is in front. This needs no permission."""

    Heard = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)

    def __init__(self, pressed):
        c = self.c = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
        p = ctypes.c_void_p
        c.GetApplicationEventTarget.restype = p
        c.InstallEventHandler.argtypes = [
            p,
            self.Heard,
            ctypes.c_ulong,
            ctypes.POINTER(Kind),
            p,
            ctypes.POINTER(p),
        ]
        c.RegisterEventHotKey.argtypes = [
            ctypes.c_uint32,
            ctypes.c_uint32,
            Id,
            p,
            ctypes.c_uint32,
            ctypes.POINTER(p),
        ]
        c.UnregisterEventHotKey.argtypes = [p]
        c.GetEventParameter.argtypes = [
            p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            p,
            ctypes.c_ulong,
            p,
            p,
        ]
        self.held = {}

        def heard(_, event, __):
            i = Id()
            if not c.GetEventParameter(
                event, code("----"), code("hkid"), None, ctypes.sizeof(i), None, ctypes.byref(i)
            ):
                pressed(i.n)
            return 0

        self.heard = self.Heard(heard)  # kept, or the Mac would call something that is gone
        c.InstallEventHandler(
            c.GetApplicationEventTarget(),
            self.heard,
            1,
            ctypes.byref(Kind(code("keyb"), 5)),
            None,
            None,
        )

    def set(self, n, keys):
        """keys: what shortcut.read says. False when they can't be had."""
        if n in self.held:
            self.c.UnregisterEventHotKey(self.held.pop(n))
        if not keys:
            return False
        ref = ctypes.c_void_p()
        if self.c.RegisterEventHotKey(
            keys[1],
            keys[0],
            Id(code("Athn"), n),
            self.c.GetApplicationEventTarget(),
            0,
            ctypes.byref(ref),
        ):
            return False
        self.held[n] = ref
        return True


class Ear(NSObject):
    """Hears the menu, a click on the program's own icon, and its end."""

    def throw_(self, _):
        self.tray.wait_and_press()

    def connect_(self, _):
        self.tray.open("panel", "connect")

    def settings_(self, _):
        self.tray.open("panel", "settings")

    def notes_(self, _):
        self.tray.open("notes")

    def keys_(self, _):
        self.tray.wait_and_press(["keys"])

    def mirror_(self, _):
        self.tray.press(["mirror"])

    def check_(self, _):
        self.tray.open("panel", "check")

    def programs_(self, _):
        self.tray.programs()

    def quit_(self, _):
        self.tray.quit()

    def applicationShouldHandleReopen_hasVisibleWindows_(self, app, seen):
        self.tray.open("panel")
        return False


class Tray(tray.Tray):
    def later(self, job):
        AppHelper.callAfter(job)
        return True

    def quit(self):
        threading.Thread(
            target=self.end_all, daemon=True
        ).start()  # the card still needs the main thread to put a window back

    def again(self):
        """A new permission is only heard by a program that starts."""
        # its line breaks when this program is gone, and only then the new one starts
        self.line = subprocess.Popen(
            [
                "/bin/sh",
                "-c",
                'cat >/dev/null; exec "$@" </dev/null',
                "_",
                *commands.athena("quiet"),
            ],
            start_new_session=True,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.quit()

    def programs(self):
        """Word, Notes and the like tell their page only when you allow it. The Mac asks once for
        each that is open."""

        def go():
            said = [ask.NAMES[a] for a in ask.ask_all()]
            self.later(
                lambda: self.tell(
                    "Athena",
                    "These tell Athena what is open: " + ", ".join(said)
                    if said
                    else "Open Word, Notes or another program first, then choose this again.",
                )
            )

        threading.Thread(target=go, daemon=True).start()

    def wait_and_press(self, way=()):
        """Not before the menu is gone, or it would be in front."""
        AppHelper.callLater(0.25, self.press, way)

    def sound(self, path):
        self.playing = NSSound.alloc().initWithContentsOfFile_byReference_(path, True)
        if self.playing:
            self.playing.play()

    def tell(self, title, text):
        self.cards.on_screen.say(text)

    def named(self):
        self.item.button().setToolTip_(f"Athena  {self.keys()}")
        self.menu.itemAtIndex_(0).setTitle_(f"Throw   {self.keys()}")

    def shortcuts(self):
        for i, name in enumerate(tray.WAYS):
            got = self.hot.set(
                i + 1, shortcut.read(self.settings.get(name) or (shortcut.FIRST if not i else ""))
            )
            if not i:
                self.taken = not got

    def announce(self):
        """The door by its name on the Wi-Fi, so the phone finds this Mac again when the router gave
        it another address."""
        self.service = NSNetService.alloc().initWithDomain_type_name_port_(
            "local.", "_athena._tcp.", phones.me(), phones.door_note()["port"]
        )
        self.service.publish()

    def run(self, quiet):
        app = NSApplication.sharedApplication()
        app.setActivationPolicy_(1)  # no icon in the Dock
        self.ear = Ear.alloc().init()
        self.ear.tray = self
        app.setDelegate_(self.ear)
        self.item = NSStatusBar.systemStatusBar().statusItemWithLength_(-1)
        im = NSImage.alloc().initWithContentsOfFile_(str(fit.HERE / "data/bar.png"))
        im.setSize_((18, 18))
        im.setTemplate_(True)  # black in a light bar, white in a dark one
        self.item.button().setImage_(im)
        self.menu = NSMenu.alloc().init()
        for text, do in (
            ("Throw", "throw:"),
            ("Connect a device", "connect:"),
            ("Settings", "settings:"),
            ("Notebooks", "notes:"),
            ("Type on the phone", "keys:"),
            ("Phone's screen", "mirror:"),
            ("Check", "check:"),
            ("Ask open programs", "programs:"),
            (None, None),
            ("Quit", "quit:"),
        ):
            i = (
                NSMenuItem.separatorItem()
                if text is None
                else NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(text, do, "")
            )
            if text:
                i.setTarget_(self.ear)
            self.menu.addItem_(i)
        self.item.setMenu_(self.menu)
        self.hot = HotKeys(lambda n: self.press(list(tray.WAYS.values())[n - 1]))
        self.named()
        self.safely("announce", self.announce)
        AppHelper.callLater(0, lambda: self.begin_all(quiet))
        AppHelper.runEventLoop(installInterrupt=False)


def main(quiet=False):
    if tray.first(quiet):
        Tray().run(quiet)
