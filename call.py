"""A call from the phone goes on here: the laptop becomes the phone's hands-free set over Bluetooth, so any call can move, also a WhatsApp call between two people.
The call itself stays in its app on the phone. Its sound comes out here, and this microphone is heard. Closing the window gives it back."""
import json, subprocess, sys, threading, time
import own

GATEWAY = "0000111f-0000-1000-8000-00805f9b34fb"   # "I can hand my calls to a headset"
QUIET = 6   # seconds without the call's sound: it was hung up


def run(*order, wait=5):
    try: r = subprocess.run(order, capture_output=True, text=True, timeout=wait)
    except (OSError, subprocess.TimeoutExpired): return None
    return r.stdout if r.returncode == 0 else None


def phone():
    """(its place on the bus, its address) of the paired phone. None: not paired yet. With several phones, the one Athena knows."""
    try: things = json.loads(run("busctl", "--system", "--json=short", "call", "org.bluez", "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects") or "")["data"][0]
    except (ValueError, KeyError, IndexError): return None
    found = []
    for path, faces in things.items():
        d = {k: v.get("data") for k, v in faces.get("org.bluez.Device1", {}).items()}
        if d.get("Paired") and GATEWAY in (d.get("UUIDs") or []) and d.get("Icon") == "phone": found.append((own.NAMES["phone"].split()[-1].lower() in str(d.get("Alias")).lower(), path, d["Address"]))
    return max(found)[1:] if found else None


def possible():
    """This laptop has Bluetooth."""
    return "/hci" in (run("busctl", "--system", "--list", "tree", "org.bluez") or "")


def start():
    """The small window. Returns whether the phone is paired, so the call can really leave it."""
    subprocess.Popen(["/usr/bin/python3", __file__], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return phone() is not None


def connect(path):
    run("bluetoothctl", "power", "on")
    return run("busctl", "--system", "--timeout=15", "call", "org.bluez", path, "org.bluez.Device1", "ConnectProfile", "s", GATEWAY, wait=17) is not None


def disconnect(path):
    """The call goes back to the phone at once."""
    run("busctl", "--system", "call", "org.bluez", path, "org.bluez.Device1", "Disconnect")


def sounds(address):
    """Whether the call is heard here now."""
    try: nodes = json.loads(run("pw-dump") or "")
    except ValueError: return False
    for n in nodes:
        i = n.get("info") or {}; p = i.get("props") or {}
        if p.get("api.bluez5.address") == address and "audio-gateway" in str(p.get("api.bluez5.profile")) and i.get("state") == "running": return True
    return False


class Move:
    """Brings the call here and watches it. tell(state): pair, connect, pick (the phone must be told to use this laptop), here, over, failed."""
    def __init__(self, tell, clock=time.time, sleep=time.sleep):
        self.tell, self.clock, self.sleep, self.path, self.stop, self.state = tell, clock, sleep, None, False, None

    def say(self, state):
        if state != self.state: self.state = state; self.tell(state)

    def go(self):
        while not self.stop and not (found := phone()): self.say("pair"); self.sleep(1)
        if self.stop: return
        self.path, address = found; self.say("connect")
        if not (connect(self.path) or connect(self.path)): self.say("failed"); return
        began, heard = self.clock(), None
        while not self.stop:
            now = self.clock()
            if sounds(address): heard = now; self.say("here")
            elif heard and now - heard > QUIET: self.say("over"); break
            elif not heard and now - began > 90: self.say("failed"); break
            elif not heard and now - began > 5: self.say("pick")
            self.sleep(.5)
        disconnect(self.path)


WORDS = {"pair": ("One time only", "Pair {phone} with this laptop: on {phone} open Settings, Bluetooth, and tap this laptop's name."),
         "connect": ("Bringing your call…", ""), "pick": ("Almost there", "On {phone}, tap the speaker sign in the call and pick this laptop."),
         "here": ("Your call is here", "Talk to the laptop. The picture of a video call stays on {phone}."), "over": ("Call ended", ""), "failed": ("It stayed on {phone}", "The laptop couldn't take the sound. Turn Bluetooth on at {phone}, then throw it again.")}


def window():
    import gi
    gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, GLib, Gtk
    app = Adw.Application(application_id="in.grabthrow.Call")

    def begin(app):
        css = Gtk.CssProvider(); css.load_from_data("""
window.call { background: #FFE6EE; color: #8A2F55; }
.call .big { font-family: "Patrick Hand", "Noto Sans"; font-size: 32px; }
.call .time { font-family: "Patrick Hand", "Noto Sans"; font-size: 22px; color: #B03A68; }
.call .say { font-size: 15px; }
.call button.back { background: #F2578A; color: white; border-radius: 22px; padding: 10px 26px; font-size: 16px; }
""", -1)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 600)
        w = Adw.ApplicationWindow(application=app, title="Call", default_width=420, default_height=270, resizable=False, css_classes=["call"])
        big, clock, say = Gtk.Label(css_classes=["big"]), Gtk.Label(css_classes=["time"]), Gtk.Label(css_classes=["say"], wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=38)
        back = Gtk.Button(css_classes=["back"], halign=Gtk.Align.CENTER, margin_top=10); back.connect("clicked", lambda b: w.close())
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, valign=Gtk.Align.CENTER, vexpand=True, margin_start=26, margin_end=26, margin_bottom=22)
        for part in (big, clock, say, back): box.append(part)
        whole = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); whole.append(Adw.HeaderBar(css_classes=["flat"], show_title=False)); whole.append(box); w.set_content(Gtk.WindowHandle(child=whole))
        since, panel = [0], []

        def show(state):
            title, text = (own.words(t) for t in WORDS[state]); big.set_text(title); say.set_text(text); say.set_visible(bool(text))
            back.set_label(own.words("Back to {phone}") if state == "here" else "Close"); clock.set_visible(state == "here")
            if state == "here": since[0] = since[0] or time.time(); tick()
            if state == "pair" and not panel:   # while this page is open, phones can see the laptop
                try: panel.append(subprocess.Popen(["gnome-control-center", "bluetooth"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True))
                except OSError: panel.append(None)
            if state == "over": GLib.timeout_add(1800, lambda: w.close())
            return False

        def tick(): s = int(time.time() - since[0]); clock.set_text(f"{s // 60}:{s % 60:02}"); return move.state == "here"
        move = Move(lambda state: GLib.idle_add(show, state)); worker = threading.Thread(target=move.go)

        def closed(_w): move.stop = True; return False
        w.connect("close-request", closed); show("connect"); w.present(); worker.start(); GLib.timeout_add(500, lambda: (tick(), not move.stop)[1])

    app.connect("activate", lambda app: app.get_active_window().present() if app.get_active_window() else begin(app)); app.run([])


if __name__ == "__main__": window()
