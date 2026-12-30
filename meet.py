#!/usr/bin/python3
"""Sets up the phone with one picture code. The Athena app scans it, and the two know each other: the phone gets the key of door.py, the laptop the phone's name and where to call it.
The code works once and only while its window is open. The same phone may scan again at any time; another phone takes the place of the first only when you say so here.
meet.py: the window. meet.py serve: what is behind it, one line of JSON for each thing that happens."""
import ast, base64, hashlib, hmac, json, os, re, secrets, select, socket, struct, subprocess, sys, threading, time, urllib.parse
from pathlib import Path
import asone, door, mates, own

HERE = Path(__file__).resolve().parent
GET = "github.com/Lakshay-bleh/Athena/releases"
INSIDE = re.compile(r"lo$|docker|virbr|veth|br-|vnet|lxc|tun|tap|wg|tailscale|zt")   # networks no phone is on


# the code, see Invite.java there

def home(a):
    """Only addresses of a home network, the same rule as on the phone."""
    p = [int(n) for n in a.split(".")]
    return p[0] == 10 or p[0] == 172 and 15 < p[1] < 32 or p[:2] in ([192, 168], [169, 254])


def hosts():
    """Where the phone can reach this laptop, the way to the router first."""
    try: all_ = json.loads(asone.run("ip", "-j", "-4", "addr", "show", "up") or "[]")
    except ValueError: all_ = []
    main = asone.run("ip", "-4", "route", "show", "default").split()
    main = main[main.index("dev") + 1] if "dev" in main[:-1] else ""
    found = [(i.get("ifname") != main, a["local"]) for i in all_ if not INSIDE.match(i.get("ifname", "")) for a in i.get("addr_info", []) if a.get("local") and home(a["local"])]
    return [a for _, a in sorted(found, key=lambda x: x[0])][:6]


def me():
    """This laptop's made-up number. It says nothing about the laptop."""
    d = door.note()
    return hashlib.sha256(b"athena laptop" + bytes.fromhex(d["key"])).hexdigest()[:16] if d else secrets.token_hex(8)


def code(where, port, secret):
    name = urllib.parse.quote_plus(socket.gethostname().split(".")[0][:40] or "Laptop")
    return " ".join(("ATHENA1", ",".join(where), str(port), base64.urlsafe_b64encode(secret).decode().rstrip("="), me(), name))


def drawn(text):
    """The code as a PNG."""
    import cv2
    q = cv2.copyMakeBorder(cv2.QRCodeEncoder.create().encode(text), 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=255)
    return cv2.imencode(".png", cv2.resize(q, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST))[1].tobytes()


# the meeting

def proof(secret):
    """What only a phone can say that has this laptop's key already."""
    d = door.note()
    return hmac.new(bytes.fromhex(d["key"]), b"athena again" + secret, hashlib.sha256).hexdigest() if d else ""


def others(asks, secret):
    """The name of the phone this laptop belongs to, when it isn't the one that asks. Else None."""
    d = door.note()
    if not d or not (d.get("phone") or door.LINE.exists()): return None
    if d.get("phone") == asks["pair"] or hmac.compare_digest(proof(secret), str(asks.get("again") or "")): return None
    return own.fresh("phone_name") or "another phone"


def settle(**change):
    """False when the settings file has a mistake in it; then it stays as you typed it."""
    try: asone.settle(**change); return True
    except ValueError: return False


def greet(asks, secret, ip, replace=False):
    """A phone has read the code. Returns (the answer for it, what happened for the window)."""
    id_, port = str(asks.get("pair") or ""), asks.get("line")
    name = " ".join("".join(c for c in str(asks.get("name") or "") if c.isprintable()).split())[:40] or "Your phone"
    if not re.fullmatch(r"[0-9a-f]{16}", id_) or not isinstance(port, int) or not 1023 < port < 65536: raise ValueError("not a phone")
    was = others(dict(asks, pair=id_), secret)
    if was and not replace: return {"t": "other", "why": f"This laptop throws to {was}. Choose on the laptop if it should be this phone."}, {"t": "other", "name": name, "now": was}
    if was: door.renew()   # the old phone doesn't get in any more
    try:
        if was or not door.known() or not (door.UNITS / "athena-door.socket").exists(): door.setup()
        works = True
    except (OSError, subprocess.SubprocessError): works = False   # without systemd only "Send to laptop" is missing
    door.keep(phone=id_)
    asone.here(ip)
    door.LINE.parent.mkdir(parents=True, exist_ok=True); door.LINE.write_text(str(port))
    settle(**({"phone_name": name, "phone": None} if was else {} if own.fresh("phone_name") else {"phone_name": name}))   # a name you gave it yourself stays
    return {"t": "paired", **door.known()}, {"t": "met", "name": name, "door": works}


def meet(c, secret, replace=False, typed=None):
    """One visitor. Without the secret of the picture, or the key of the short code for typing, it fails at the first message. The short one is only for computers."""
    with c:
        which, wire, asks = mates.heard(c, [secret, *([typed] if typed else [])]); ip = c.getpeername()[0].removeprefix("::ffff:")
        if asks.get("mate"): answer, event = mates.greet(asks, (secret, typed)[which], ip)
        elif which: raise ValueError("not a computer")
        else: answer, event = greet(asks, secret, ip, replace)
        wire.say(**answer); return event


def known(): return {"t": "computers", "all": [{"id": m["id"], "name": m["name"]} for m in mates.all_()]}


# KDE Connect: throwing calls the phone with it when Athena's own line sleeps, and big files go over it

def bus(path, method, *a):
    return asone.run("gdbus", "call", "--session", "--timeout", "4", "--dest", "org.kde.kdeconnect", "--object-path", path, "--method", method, *a)


def names(seen, paired):
    """{id: name}. None when KDE Connect isn't there."""
    out = bus("/modules/kdeconnect", "org.kde.kdeconnect.daemon.deviceNames", str(seen).lower(), str(paired).lower())
    if not out: return None
    try: return dict(ast.literal_eval(out.replace("@a{ss} ", "", 1).strip())[0])
    except (ValueError, SyntaxError, IndexError): return {}


def link(name):
    """How far KDE Connect is with this phone. It is recognised by its name; when that fits none, you choose."""
    mine = names(False, True)
    if mine is None: return {"state": "none"}
    if own.fresh("phone") in mine: return {"state": "ready"}
    same = [i for i, n in mine.items() if n.strip().casefold() == name.strip().casefold()]
    if len(same) == 1: return {"state": "ready" if settle(phone=same[0]) else "mistake"}
    new = {i: n for i, n in (names(True, False) or {}).items() if i not in mine}
    same = [i for i, n in new.items() if n.strip().casefold() == name.strip().casefold()]
    if len(same) == 1: return {"state": "pair", "id": same[0]}
    return {"state": "which" if mine or new else "wait", "paired": mine, "new": new}


def linked():
    """For the list on the phone."""
    return bool(own.fresh("phone")) and own.fresh("phone") in (names(False, True) or {})


def ask_pair(id_):
    """The phone asks its owner now. Older versions called it differently."""
    if re.fullmatch(r"\w[\w-]*", id_): bus(f"/modules/kdeconnect/devices/{id_}", "org.kde.kdeconnect.device.requestPairing") or bus(f"/modules/kdeconnect/devices/{id_}", "org.kde.kdeconnect.device.requestPair")


# what is behind the window

def serve(say, orders, where=hosts, every=1.5):
    """orders: a file with one word a line, "replace", "pair ID", "use ID", "join CODE", "forget ID". Ends with it."""
    srv = socket.create_server(("", 0)); srv.settimeout(.2); replace, met, shown, state, next_ = False, None, None, None, 0
    secret, typed = secrets.token_bytes(32), None; over = threading.Event(); todo = []
    threading.Thread(target=lambda: ([todo.append(l.strip()) for l in orders], over.set()), daemon=True).start()
    say(known())
    with srv:
        while not over.is_set():
            while todo:
                what, _, id_ = todo.pop(0).partition(" ")
                if what == "replace": replace, shown = True, None; secret = secrets.token_bytes(32)
                elif what == "pair": ask_pair(id_)
                elif what == "use" and re.fullmatch(r"\w[\w-]*", id_): settle(phone=id_)
                elif what == "forget": mates.forget(id_); say(known())
                elif what == "join":
                    try: m = mates.join(id_); say({"t": "mate", "name": m["name"], "catches": bool(mates.opened()), "there": bool(m["port"])}); say(known())
                    except mates.No as e: say({"t": "not", "why": str(e)})
                next_ = 0
            if time.monotonic() >= next_:
                next_ = time.monotonic() + every; now = where()
                if now != shown and not met:
                    shown = now; port = srv.getsockname()[1]; words, typed = mates.short(now[0], port) if now else ("", None)
                    say({"t": "code", "png": base64.b64encode(drawn(code(now, port, secret))).decode(), "type": words} if now else {"t": "no wifi"})
                if met and (is_ := link(met)) != state: state = is_; say({"t": "kde", **is_})
            try: c, _ = srv.accept()
            except TimeoutError: continue
            try: event = meet(c, secret, replace, typed)
            except Exception as e: print("not met", type(e).__name__, file=sys.stderr, flush=True); continue
            secret = secrets.token_bytes(32); next_ = 0; shown = None   # each code is good for one phone
            if event["t"] == "met": met, replace = event["name"], False
            say(event)
            if event["t"] == "mate": say(known())


# the window

STYLE = """window.meet { background: #FFF6F1; color: #3B1F33; }
.meet .big { font-family: "Patrick Hand", "Noto Sans"; font-size: 32px; } .meet .say { font-size: 16px; }
.meet picture { background: white; border-radius: 18px; padding: 12px; }
.meet .code { font-family: monospace; font-size: 19px; }
.meet .row { background: white; border-radius: 16px; padding: 12px 18px; font-size: 16px; } .meet .tick { font-size: 22px; color: #CF3826; }
.meet button.go { background: #FF9DB5; color: #3B1F33; font-family: "Patrick Hand", "Noto Sans"; font-size: 19px; border-radius: 16px; padding: 3px 20px; }"""


def window():
    import gi
    gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, GLib, Gtk
    app = Adw.Application(application_id="in.grabthrow.Meet")

    def show(app):
        if app.get_active_window(): app.get_active_window().present(); return
        css = Gtk.CssProvider(); css.load_from_data(STYLE, -1); Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 600)
        w = Adw.ApplicationWindow(application=app, title="Set up your phone", default_width=480, default_height=660, css_classes=["meet"])
        text = lambda cls: Gtk.Label(css_classes=[cls], wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=44)
        big, say, picture = text("big"), text("say"), Gtk.Picture(halign=Gtk.Align.CENTER, visible=False); picture.set_size_request(300, 300)
        rows, button = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10), Gtk.Button(css_classes=["go"], halign=Gtk.Align.CENTER, visible=False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, valign=Gtk.Align.CENTER, vexpand=True, margin_start=28, margin_end=28, margin_bottom=28)
        code = Gtk.Label(css_classes=["code"], selectable=True, visible=False); code.update_property([Gtk.AccessibleProperty.LABEL], ["Code to type on another computer"])
        entry, go = Gtk.Entry(placeholder_text="Another computer's code", hexpand=True, max_length=400), Gtk.Button(label="Connect", css_classes=["go"])
        typing, computers = Gtk.Box(spacing=10), Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10); typing.append(entry); typing.append(go)
        for x in (big, say, picture, code, rows, button, typing, computers): box.append(x)
        whole = Gtk.Box(orientation=Gtk.Orientation.VERTICAL); whole.append(Adw.HeaderBar(css_classes=["flat"], show_title=False)); whole.append(box); w.set_content(Gtk.ScrolledWindow(child=Gtk.WindowHandle(child=whole), hscrollbar_policy=Gtk.PolicyType.NEVER))
        p = subprocess.Popen([os.environ.get("ATHENA_PYTHON") or str(HERE / ".venv/bin/python"), str(HERE / "meet.py"), "serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        does = [None]; button.connect("clicked", lambda _: does[0] and does[0]())
        def order(words):
            try: p.stdin.write(words + "\n"); p.stdin.flush()
            except (OSError, ValueError): pass
        def press(name, do): does[0] = do; button.set_label(name or ""); button.set_visible(bool(name))
        def row(name, done, go=None, do=None):
            r = Gtk.Box(spacing=12, css_classes=["row"]); r.append(Gtk.Label(label="✓" if done else "○", css_classes=["tick"])); r.append(Gtk.Label(label=name, xalign=0, hexpand=True, wrap=True))
            if go: b = Gtk.Button(label=go, css_classes=["go"], valign=Gtk.Align.CENTER); b.connect("clicked", lambda b: (b.set_sensitive(False), do())); r.append(b)
            rows.append(r)
        def join(_):
            if entry.get_text().strip(): go.set_sensitive(False); order("join " + " ".join(entry.get_text().split()))
        entry.connect("activate", join); go.connect("clicked", join)
        def fresh():
            while (r := rows.get_first_child()): rows.remove(r)
        def run(*cmd):
            try: subprocess.Popen(cmd, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError: pass
        who = [""]
        def heard(m):
            t = m["t"]
            if t == "code":
                picture.set_paintable(Gdk.Texture.new_from_bytes(GLib.Bytes.new(base64.b64decode(m["png"])))); picture.set_visible(True); picture.update_property([Gtk.AccessibleProperty.LABEL], ["Code for the phone"])
                if not who[0]: big.set_label("Set up your phone"); say.set_label(f"Get Athena on the phone from {GET}\nOpen it, tap “Scan the laptop's code” and point it here.\nOn another computer, type the code below."); press(None, None)
                else: say.set_label("Hold the phone over the code once more.")
                code.set_label(m.get("type") or ""); code.set_visible(bool(m.get("type")))
            elif t == "computers":
                while (r := computers.get_first_child()): computers.remove(r)
                for c in m["all"]:
                    r = Gtk.Box(spacing=12, css_classes=["row"]); r.append(Gtk.Label(label=c["name"], xalign=0, hexpand=True, wrap=True)); b = Gtk.Button(label="Forget", valign=Gtk.Align.CENTER)
                    b.connect("clicked", lambda _, i=c["id"]: order("forget " + i)); r.append(b); computers.append(r)
            elif t == "mate":
                go.set_sensitive(True); entry.set_text(""); big.set_label(f"{m['name']} is connected")
                say.set_label("Throw to it as you throw to the phone." if m["catches"] and m["there"] else f"{m['name']} can throw here. It can't catch: it has no systemd." if m["catches"] else "This computer can throw there. It can't catch: it has no systemd.")
            elif t == "not": go.set_sensitive(True); say.set_label(m["why"])
            elif t == "no wifi": picture.set_visible(False); code.set_visible(False); big.set_label("Join a Wi-Fi first"); say.set_label("The same one as your phone."); press(None, None)
            elif t == "other":
                who[0] = m["name"]; big.set_label(f"{m['name']} is here"); say.set_label(f"This laptop throws to {m['now']}. Only one phone can be the laptop's own.")
                press(f"Use {m['name']} from now on", lambda: order("replace"))
            elif t == "met":
                who[0] = m["name"]; picture.set_visible(False); code.set_visible(False); press(None, None); fresh(); big.set_label(f"{m['name']} is connected"); say.set_label("It now shows the few switches Android wants from you, each with its button."); row(f"Athena on {m['name']}", True)
                if not m["door"]: row("“Send to laptop” needs systemd, which isn't here. Throwing works.", False)
            elif t == "kde":
                fresh(); row(f"Athena on {who[0]}", True); s = m["state"]
                if s == "ready": row("KDE Connect", True); say.set_label("When the phone's list is ticked too, press Super+G and throw."); press("Done", w.close)
                elif s == "none": row("KDE Connect isn't on this laptop. Run install.sh again.", False)
                elif s == "mistake": row(f"The settings file has a mistake in it: {asone.config()}", False)
                elif s == "pair": row(f"KDE Connect sees {who[0]}. Pair them, then tap Accept on the phone.", False, "Pair", lambda: order("pair " + m["id"]))
                elif s == "wait": row(f"Open KDE Connect on {who[0]}. It is found by itself.", False)
                else:
                    row(f"Which of these is {who[0]} in KDE Connect? If it is none, open KDE Connect there.", False)
                    for i, n in m["paired"].items(): row(n, False, "This one", lambda i=i: order("use " + i))
                    for i, n in m["new"].items(): row(n, False, "Pair", lambda i=i: order("pair " + i))
            return False
        def read():
            for l in p.stdout:
                try: GLib.idle_add(heard, json.loads(l))
                except ValueError: pass
        def shut(*_):
            try: p.stdin.close()
            except OSError: pass
            return False
        big.set_label("One moment"); w.connect("close-request", shut); w.present(); threading.Thread(target=read, daemon=True).start()
    app.connect("activate", show); app.run([])


if __name__ == "__main__":
    if sys.argv[1:] == ["serve"]: serve(lambda m: print(json.dumps(m), flush=True), sys.stdin)
    else: window()
