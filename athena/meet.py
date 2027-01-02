#!/usr/bin/python3
"""Connects this laptop with a phone or another computer. It shows a code, and it reads the one
another device shows: with the camera, or typed. Either way both sides have to do something, and
each pair gets a key of its own.
A code is good for one device, for some minutes, and only while its page is open. The first phone is
the one this laptop throws to; more of them can be connected, see others.py.
athena scan: its page in Athena's window. meet.py serve: what is behind it, one line of
JSON for each thing that happens."""

import base64, hashlib, hmac, json, os, re, secrets, socket, subprocess, sys, threading, time
import urllib.parse
from athena import HERE, asone, data, door, mates, others, own, python

GET = "github.com/Lakshay-bleh/Athena/releases"
# networks no phone is on
INSIDE = re.compile(r"lo$|docker|virbr|veth|br-|vnet|lxc|tun|tap|wg|tailscale|zt")
LIFE = 300  # seconds until a code is replaced by a new one
TRIES = 5  # so many wrong secrets, and it is replaced at once


# the code, see Invite.java there


def home(a):
    """Only addresses of a home network, the same rule as on the phone."""
    p = [int(n) for n in a.split(".")]
    return p[0] == 10 or p[0] == 172 and 15 < p[1] < 32 or p[:2] in ([192, 168], [169, 254])


def hosts():
    """Where the phone can reach this laptop, the way to the router first."""
    try:
        all_ = json.loads(asone.run("ip", "-j", "-4", "addr", "show", "up") or "[]")
    except ValueError:
        all_ = []
    main = asone.run("ip", "-4", "route", "show", "default").split()
    main = main[main.index("dev") + 1] if "dev" in main[:-1] else ""
    found = [
        (i.get("ifname") != main, a["local"])
        for i in all_
        if not INSIDE.match(i.get("ifname", ""))
        for a in i.get("addr_info", [])
        if a.get("local") and home(a["local"])
    ]
    return [a for _, a in sorted(found, key=lambda x: x[0])][:6]


def me():
    """This laptop's made-up number. It says nothing about the laptop."""
    d = door.note()
    return (
        hashlib.sha256(b"athena laptop" + bytes.fromhex(d["key"])).hexdigest()[:16]
        if d
        else secrets.token_hex(8)
    )


def code(where, port, secret):
    name = urllib.parse.quote_plus(socket.gethostname().split(".")[0][:40] or "Laptop")
    return " ".join(
        (
            "ATHENA1",
            ",".join(("laptop", *where)),  # an older Athena skips what isn't an address
            str(port),
            base64.urlsafe_b64encode(secret).decode().rstrip("="),
            me(),
            name,
        )
    )


def drawn(text):
    """The code as a PNG."""
    import cv2

    q = cv2.copyMakeBorder(
        cv2.QRCodeEncoder.create().encode(text), 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=255
    )
    return cv2.imencode(".png", cv2.resize(q, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST))[
        1
    ].tobytes()


# the meeting


def settle(**change):
    """False when the settings file has a mistake in it; then it stays as you typed it."""
    try:
        asone.settle(**change)
        return True
    except ValueError:
        return False


def proves(asks, key, secret):
    """Whether this phone has that key already."""
    return hmac.compare_digest(
        hmac.new(bytes.fromhex(key), b"athena again" + secret, hashlib.sha256).hexdigest(),
        str(asks.get("again") or ""),
    )


def greet(asks, secret, ip):
    """A phone has read the code, or showed its own. Returns (the answer for it, what happened for
    the window). The first one is thrown to. Any other gets a key of its own beside it."""
    id_, port = str(asks.get("pair") or ""), asks.get("line")
    name = (
        " ".join("".join(c for c in str(asks.get("name") or "") if c.isprintable()).split())[:40]
        or "Your phone"
    )
    if (
        not re.fullmatch(r"[0-9a-f]{16}", id_)
        or not isinstance(port, int)
        or not 1023 < port < 65536
    ):
        raise ValueError("not a phone")
    now = others.main()
    first = not now or now["id"] == id_ or proves(asks, now["key"], secret)
    try:
        if not door.known() or not (door.UNITS / "athena-door.socket").exists():
            door.setup()
        works = True
    except (OSError, subprocess.SubprocessError):
        works = False  # without systemd only "Send to laptop" is missing
    if not first:
        was = others.get(id_)
        # its number is no secret, so only the old key itself is worth the old key
        same = was and proves(asks, was["key"], secret)
        key = was["key"] if same else secrets.token_hex(32)
        others.keep({"id": id_, "name": name, "key": key, "line": port, "at": ip})
        return {
            "t": "paired",
            "id": mates.me(),
            "door": {**door.known()["door"], "key": key},
            "throws": now["name"],
        }, {"t": "met", "id": id_, "name": name, "door": works, "now": now["name"]}
    door.keep(phone=id_)
    others.drop(id_)
    asone.here(ip)
    door.LINE.parent.mkdir(parents=True, exist_ok=True)
    door.LINE.write_text(str(port))
    # a name you gave it yourself stays
    kept = settle(**({} if own.fresh("phone_name") else {"phone_name": name}))
    return {"t": "paired", "id": mates.me(), **door.known()}, {
        "t": "met",
        "id": id_,
        "name": name,
        "door": works,
        **({} if kept else {"mistake": True}),
    }


class Stranger(OSError):
    """Somebody came with a wrong secret."""


def meet(c, secret, typed=None):
    """One visitor. Without the secret of the picture, or the key of the short code for typing, it
    fails at the first message. The short one is only for computers."""
    with c:
        try:
            which, wire, asks = mates.heard(c, [secret, *([typed] if typed else [])])
        except OSError as e:
            raise Stranger() if str(e) == "a stranger" else e
        ip = c.getpeername()[0].removeprefix("::ffff:")
        if asks.get("mate"):
            answer, event = mates.greet(asks, (secret, typed)[which], ip)
        elif which:
            raise ValueError("not a computer")
        else:
            answer, event = greet(asks, secret, ip)
        wire.say(**answer)
        return event


# the other way round: a code that another device shows


def wrong(text):
    """What is wrong with a code that can't be used, for a person. Its words are never repeated."""
    text = str(text or "").strip()
    if text.startswith("WIFI:"):
        return "That's a code for a Wi-Fi, not one of Athena's."
    if re.match(r"https?://", text):
        return "That's a web address. An iPhone's code belongs in front of the iPhone's camera."
    if m := re.match(r"ATHENA(\d+)\b", text):
        return (
            "That code is from a newer Athena. Update this one."
            if int(m[1]) > 1
            else "That code isn't whole. Take the one the other device shows now."
        )
    if re.fullmatch(r"[0-9A-Za-z\s-]{1,60}", text):
        return "That isn't the whole code. Compare it once more."
    return "That isn't a code from Athena."


def connect(text):
    """This laptop reads the code of a phone or a computer. Returns what happened for the window.
    Raises mates.No."""
    got = mates.read(text)
    if not got:
        raise mates.No(wrong(text))
    kind = mates.kind(text)
    if kind == "laptop":
        return joined(text)
    hosts, port, key = got
    mates.opened()  # the phone waits for the next answer, and this may take a moment
    reached = old = False
    for host in hosts:
        try:
            with socket.create_connection((host, port), 3) as s:
                reached = True
                s.settimeout(8)
                theirs, mine = door.exact(s, 16), os.urandom(16)
                s.sendall(mine)
                w = mates.Wire(s, mates.fresh(key, b"athena line", theirs, mine), 0)
                w.say(pair=me(), laptop=mates.name())
                said = w.hear()
                if said.get("t") != "phone":
                    old = True
                    continue
                answer, event = greet(said, key, host)
                w.say(**answer)
                if w.hear().get("t") == "ready":
                    return event
        except Exception as e:
            print("not met", type(e).__name__, file=sys.stderr, flush=True)
    if kind == "" and not old:
        try:
            return joined(text)  # a computer with an older Athena doesn't say that it is one
        except mates.No:
            pass
    raise mates.No(
        "It didn't take this code. Each one works once and for five minutes. If a new one doesn't work either, update Athena there, or let it scan this laptop's code."
        if reached
        else "It can't be reached. Both must be on the same Wi-Fi, with the code still on its screen."
    )


def joined(text):
    m = mates.join(text)
    return {
        "t": "mate",
        "name": m["name"],
        "catches": bool(mates.opened()),
        "there": bool(m["port"]),
    }


def look(say, over, opened=None, patience=60):
    """Reads a code with this laptop's camera. Returns its text, or None. say: gets the picture,
    small and turned like a mirror, so that you see where you hold it."""
    import cv2
    from athena import lens

    if not opened and (why := lens.trouble()):
        say({"t": "no camera", "why": why + "."})
        return None
    cam = (opened or lens.open)(cv2)
    # one of the two misses a code in thirty however long it looks; then the other reads it
    eyes = [cv2.QRCodeDetector()]
    if hasattr(cv2, "QRCodeDetectorAruco"):
        eyes.append(cv2.QRCodeDetectorAruco())
    end, told, bad = time.monotonic() + patience, "", 0
    try:
        while not over.is_set() and time.monotonic() < end:
            ok, im = cam.read()
            if not ok or im is None:
                bad += 1
                if bad > 20:
                    say({"t": "no camera", "why": lens.why()})
                    return None
                over.wait(0.1)
                continue
            bad = 0
            k = 360 / im.shape[1]
            small = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
            jpg = cv2.imencode(".jpg", cv2.flip(small, 1), [cv2.IMWRITE_JPEG_QUALITY, 70])[1]
            say({"t": "sees", "jpg": base64.b64encode(jpg.tobytes()).decode()})
            try:
                eyes.reverse()
                text = eyes[0].detectAndDecode(im)[0]
            except (cv2.error, UnicodeDecodeError):
                text = ""
            if text and mates.read(text):
                return text
            if text and text != told:
                told = text
                say({"t": "not", "why": wrong(text)})
            over.wait(0.06)
    finally:
        cam.release()
    if not over.is_set():
        say({"t": "no camera", "why": "No code was seen. Hold it closer, or type it."})


# what is connected


def known():
    """Everything that is connected, for the list. "throws": the phone this laptop throws to."""
    from athena import iphone

    now = others.main()
    return {
        "t": "connected",
        "all": [
            *(
                [{"id": now["id"], "name": now["name"], "kind": "phone", "throws": True}]
                if now
                else []
            ),
            *(
                {"id": p["id"], "name": str(p.get("name") or "Another phone"), "kind": "phone"}
                for p in others.all_()
            ),
            *({"id": m["id"], "name": m["name"], "kind": "computer"} for m in mates.all_()),
            *(
                {"id": i, "name": d.get("name") or "iPhone", "kind": "page"}
                for i, d in iphone.devices().items()
            ),
        ],
    }


def states():
    """{id: whether it answers now}. A page of an iPhone can't be asked."""

    def computer(m):
        try:
            s, w = mates.dial(m, 2)
            with s:
                w.say(t="hello")
                return w.hear().get("t") == "hello"
        except Exception:
            return False

    now, out, asked = others.main(), {}, []
    for ask, one in (
        *([(others.here, now)] if now else []),
        *((others.here, p) for p in others.all_()),
        *((computer, m) for m in mates.all_() if m["port"]),
    ):
        t = threading.Thread(
            target=lambda ask=ask, one=one: out.update({one["id"]: ask(one)}), daemon=True
        )
        t.start()
        asked.append(t)
    for t in asked:
        t.join(6)
    return out


def remove(id_):
    from athena import iphone

    mates.forget(id_)
    others.forget(id_)
    iphone.forget(id_)


# what is behind the window


def serve(say, orders, where=hosts, every=1.5, life=LIFE, camera=None, asks=8):
    """orders: a file with one word a line: "join CODE", "look", "stop", "use ID", "forget ID". Ends
    with it. asks: seconds between two looks at who is there, 0 for none."""
    srv = socket.create_server(("", 0))
    srv.settimeout(0.2)
    shown, next_, born, bad = None, 0, 0, 0
    secret, typed = secrets.token_bytes(32), None
    over, eyes = threading.Event(), [None]
    todo, lock = [], threading.Lock()
    tell, say = say, lambda m: one(m)

    def one(m):
        with lock:  # several threads speak
            tell(m)

    def done(text):
        try:
            say(connect(text))
        except mates.No as e:
            say({"t": "not", "why": str(e), "typed": True})
        except Exception as e:
            print("not connected", type(e).__name__, file=sys.stderr, flush=True)
            say({"t": "not", "why": "That didn't work. Try it once more.", "typed": True})
        say(known())

    def watch(stop):
        try:
            text = look(say, stop, camera)
            if text and not stop.is_set():
                say({"t": "read"})
                done(text)
        except Exception as e:
            print("camera", type(e).__name__, file=sys.stderr, flush=True)
            say({"t": "no camera", "why": "The camera didn't work. Type the code."})
        finally:
            stop.set()

    def asking():
        while not over.is_set():
            say({"t": "states", "all": states()})
            over.wait(asks)

    def listen():
        for l in orders:
            todo.append(l.strip())
        over.set()

    threading.Thread(target=listen, daemon=True).start()
    say(known())
    if asks:
        threading.Thread(target=asking, daemon=True).start()
    with srv:
        while not over.is_set():
            while todo:
                what, _, rest = todo.pop(0).partition(" ")
                if what == "forget":
                    try:
                        remove(rest)
                    except ValueError:
                        say(
                            {
                                "t": "not",
                                "why": f"The settings file has a mistake in it: {asone.config()}",
                            }
                        )
                    say(known())
                elif what == "use":
                    try:
                        others.use(rest)
                    except ValueError:
                        say(
                            {
                                "t": "not",
                                "why": f"The settings file has a mistake in it: {asone.config()}",
                            }
                        )
                    say(known())
                elif what == "join":
                    threading.Thread(target=done, args=(rest,), daemon=True).start()
                elif what == "stop" and eyes[0]:
                    eyes[0].set()
                elif what == "look" and (not eyes[0] or eyes[0].is_set()):
                    eyes[0] = threading.Event()
                    threading.Thread(target=watch, args=(eyes[0],), daemon=True).start()
            if time.monotonic() - born > life or bad >= TRIES:
                secret, shown, next_ = secrets.token_bytes(32), None, 0
            if time.monotonic() >= next_:
                next_ = time.monotonic() + every
                now = where()
                if now != shown:
                    shown, born, bad = now, time.monotonic(), 0
                    port = srv.getsockname()[1]
                    words, typed = mates.short(now[0], port) if now else ("", None)
                    say(
                        {
                            "t": "code",
                            "png": base64.b64encode(drawn(code(now, port, secret))).decode(),
                            "type": words,
                        }
                        if now
                        else {"t": "no wifi"}
                    )
            try:
                c, _ = srv.accept()
            except TimeoutError:
                continue
            try:
                event = meet(c, secret, typed)
            except Exception as e:
                bad += isinstance(e, Stranger)
                print("not met", type(e).__name__, file=sys.stderr, flush=True)
                continue
            secret, shown, next_ = secrets.token_bytes(32), None, 0  # each code is good for one
            say(event)
            say(known())
    if eyes[0]:
        eyes[0].set()
        time.sleep(0.3)  # the camera is let go


# the window

STYLE = """.meet { background: #FFF6F1; color: #3B1F33; }
.meet .big { font-family: "Patrick Hand", "Noto Sans"; font-size: 24pt; } .meet .say { font-size: 12pt; }
.meet picture { background: white; border-radius: 18px; padding: 12px; }
.meet .code { font-family: monospace; font-size: 14.25pt; }
.meet .row { background: white; border-radius: 16px; padding: 12px 18px; font-size: 12pt; } .meet .tick { font-size: 16.5pt; color: #CF3826; }
.meet button.go { background: #FF9DB5; color: #3B1F33; font-family: "Patrick Hand", "Noto Sans"; font-size: 14.25pt; border-radius: 16px; padding: 3px 20px; }
.meet.dark { background: #2A2028; color: #FBEDE8; } .meet.dark .row { background: #3D2937; } .meet.dark .tick { color: #FF9DB5; }"""
HALVES = """.meet .half { color: #3B1F33; border: 2.5px solid #3B1F33; border-radius: 22px 18px 24px 17px; padding: 12px 14px 16px 14px; }
.meet .show { background: #FFE9AE; } .meet .scan { background: #CDEBD8; }
.meet .square { background: white; border-radius: 18px; padding: 8px; }
.meet .half .code { font-size: 11.5pt; } .meet .head { font-family: "Patrick Hand", "Noto Sans"; font-size: 18pt; }
.meet .also { font-size: 12pt; padding: 3px 12px; }
.meet .row button.go { font-size: 12pt; padding: 1px 12px; margin-top: 4px; }
.meet .soft { opacity: .8; font-size: 11pt; }
.meet .half entry { background: white; color: #3B1F33; }
.meet button:focus-visible, .meet .half entry:focus-within { outline: 3px solid #7B5BD6; outline-offset: 1px; }"""
KINDS = {"phone": "phone.svg", "computer": "laptop.png", "page": "tablet.svg"}


def window(Page, open_):
    """Connect a device: this laptop's code on one side, somebody else's on the other, and below
    them what is connected."""
    from gi.repository import Gdk, GLib, Gtk
    from athena import frame, home

    Box, up = Gtk.Box, Gtk.Orientation.VERTICAL
    w = Page("Connect a device", STYLE, ["meet"])
    frame.dress(HALVES)

    def text(words, *cls, **more):
        return Gtk.Label(
            label=words,
            css_classes=[*cls],
            wrap=True,
            justify=Gtk.Justification.CENTER,
            max_width_chars=24,
            **more,
        )

    def half(title, color):
        b = Box(orientation=up, spacing=10, css_classes=["half", color])
        head = Gtk.Label(
            label=title, css_classes=["head"], accessible_role=Gtk.AccessibleRole.HEADING
        )
        b.append(head)
        return b

    def picture(name):
        p = Gtk.Image(halign=Gtk.Align.CENTER, pixel_size=205, css_classes=["square"])
        p.update_property([Gtk.AccessibleProperty.LABEL], [name])
        return p

    say = Gtk.Label(
        label="One device shows its code, the other one scans it.",
        css_classes=["say"],
        wrap=True,
        max_width_chars=50,
        justify=Gtk.Justification.CENTER,
    )
    mine, theirs = half("Show my code", "show"), half("Scan a code", "scan")
    square = picture("This laptop's code")
    letters = text("", "code", selectable=True)
    letters.update_property([Gtk.AccessibleProperty.LABEL], ["Code to type on another computer"])
    for x in (
        square,
        text("Scan it with Athena on the phone. On another computer, type this:", "soft"),
        letters,
    ):
        mine.append(x)
    eye = picture("What the camera sees")
    camera = Gtk.Button(label="Use the camera", css_classes=["go"], halign=Gtk.Align.CENTER)
    entry = Gtk.Entry(placeholder_text="Or type the code", max_length=400)
    entry.update_property([Gtk.AccessibleProperty.LABEL], ["The other device's code"])
    go = Gtk.Button(label="Connect", css_classes=["go"], halign=Gtk.Align.CENTER)
    for x in (eye, camera, entry, go):
        theirs.append(x)
    pair = lambda **more: Gtk.FlowBox(  # beside each other when there is room
        selection_mode=Gtk.SelectionMode.NONE,
        homogeneous=True,
        min_children_per_line=1,
        max_children_per_line=2,
        **more,
    )
    both = pair(column_spacing=14, row_spacing=14)
    for x in (mine, theirs):
        child = Gtk.FlowBoxChild(child=x, focusable=False)
        both.append(child)
    title = Gtk.Label(
        label="Connected",
        css_classes=["head"],
        xalign=0,
        visible=False,
        accessible_role=Gtk.AccessibleRole.HEADING,
    )
    rows, limit = Box(orientation=up, spacing=8), text("", "soft")
    limit.set_visible(False)
    also = pair(column_spacing=10, row_spacing=10)
    for name in ("iphone", "wireless"):
        b = home.button(home.PAGES[name][0], lambda n=name: open_(n))
        b.add_css_class("also")
        also.append(Gtk.FlowBoxChild(child=b, focusable=False))
    box = Box(
        orientation=up, spacing=14, margin_start=14, margin_end=14, margin_top=4, margin_bottom=24
    )
    for x in (say, both, title, rows, limit, also):
        box.append(x)
    w.fill(box, 660)
    p, states, looking = [None], {}, [False]

    def told(words):
        """Said aloud too, for somebody who doesn't see the page."""
        say.set_label(words)
        if hasattr(say, "announce"):
            say.announce(words, Gtk.AccessibleAnnouncementPriority.MEDIUM)

    def order(words):
        try:
            p[0].stdin.write(words + "\n")
            p[0].stdin.flush()
        except (OSError, ValueError, AttributeError):
            pass

    def sees(on):
        looking[0] = on
        camera.set_label("Stop the camera" if on else "Use the camera")
        if not on:
            eye.set_from_file(str(data("stickers/phone.svg")))

    def look(_):
        order("stop" if looking[0] else "look")
        sees(not looking[0])

    def join(_):
        if words := " ".join(entry.get_text().split()):
            go.set_sensitive(False)
            told("Connecting…")
            order("join " + words)

    camera.connect("clicked", look)
    entry.connect("activate", join)
    go.connect("clicked", join)

    def image(sent):
        return Gdk.Texture.new_from_bytes(GLib.Bytes.new(base64.b64decode(sent)))

    def remove(b, one):
        """The second press does it, so that nothing is lost by a slip."""
        if b.get_label() == "Remove":
            b.set_label("Really?")
            b.update_property([Gtk.AccessibleProperty.LABEL], [f"Really remove {one['name']}"])
        else:
            b.set_sensitive(False)
            order("forget " + one["id"])

    def line(one):
        r = Box(spacing=8, css_classes=["row"])
        r.append(home.sticker(KINDS[one["kind"]], 32))
        names = Box(orientation=up, hexpand=True, valign=Gtk.Align.CENTER)
        names.append(Gtk.Label(label=one["name"], xalign=0, wrap=True))
        r.state = Gtk.Label(xalign=0, css_classes=["soft"])
        names.append(r.state)
        r.append(names)
        r.one = one
        if one["kind"] == "phone" and not one.get("throws"):
            use = home.button("Throw to this one", lambda: order("use " + one["id"]))
            use.set_halign(Gtk.Align.START)
            names.append(use)
        b = Gtk.Button(label="Remove", valign=Gtk.Align.CENTER)
        b.update_property([Gtk.AccessibleProperty.LABEL], [f"Remove {one['name']}"])
        b.connect("clicked", remove, one)
        r.append(b)
        return r

    def drawn_states():
        r = rows.get_first_child()
        while r:
            is_ = states.get(r.one["id"])
            words = (
                "Opens in its browser"
                if r.one["kind"] == "page"
                else "Here now"
                if is_
                else "Looking…"
                if is_ is None and not states
                else "Not reached"
            )
            r.state.set_label(words + (" · throws go here" if r.one.get("throws") else ""))
            r = r.get_next_sibling()

    def listed(all_):
        while r := rows.get_first_child():
            rows.remove(r)
        for one in all_:
            rows.append(line(one))
        title.set_visible(bool(all_))
        phones = [o for o in all_ if o["kind"] == "phone"]
        limit.set_visible(len(phones) > 1)
        limit.set_label(
            "Throws, calls and the phone's screen belong to one phone at a time. The others can send things here."
        )
        drawn_states()

    def heard(m):
        t = m["t"]
        if t == "code":
            square.set_from_paintable(image(m["png"]))
            two = m.get("type") or ""
            letters.set_label(two[:14] + "\n" + two[15:])  # two short lines
        elif t == "no wifi":
            square.clear()
            letters.set_label("")
            told("Join a Wi-Fi first, the same one as the other device.")
        elif t == "connected":
            listed(m["all"])
        elif t == "states":
            states.clear()
            states.update(m["all"])
            drawn_states()
        elif t == "sees":
            if looking[0]:
                eye.set_from_paintable(image(m["jpg"]))
        elif t == "read":
            sees(False)
            told("Connecting…")
        elif t == "no camera":
            sees(False)
            told(m["why"])
            entry.grab_focus()
        elif t == "not":
            go.set_sensitive(True)
            told(m["why"])
        elif t == "mate":
            go.set_sensitive(True)
            entry.set_text("")
            told(
                f"{m['name']} is connected. "
                + (
                    "Throw to it as you throw to a phone."
                    if m["catches"] and m["there"]
                    else "It can throw here. It can't catch: it has no systemd."
                    if m["catches"]
                    else "This computer can throw there. It can't catch: it has no systemd."
                )
            )
        elif t == "met":
            go.set_sensitive(True)
            entry.set_text("")
            told(
                f"{m['name']} is connected. "
                + (
                    f"It can send things here. Throws still go to {m['now']}."
                    if m.get("now")
                    else "It shows the switches Android still wants. Then press Super+G and throw."
                )
                + ("" if m["door"] else " “Send to laptop” needs systemd, which isn't here.")
                + (
                    f" The settings file has a mistake in it: {asone.config()}"
                    if m.get("mistake")
                    else ""
                )
            )
        return False

    def begin(*_):
        """Only while the page is to be seen: nobody can use a code that nobody sees."""
        if p[0]:
            return
        p[0] = subprocess.Popen(
            [os.environ.get("ATHENA_PYTHON") or python(), str(HERE), "meet.py", "serve"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )

        def read(one):
            for l in one.stdout:
                try:
                    m = json.loads(l)
                except ValueError:
                    continue
                GLib.idle_add(lambda m=m: p[0] is one and heard(m) and False)
            one.wait()

        threading.Thread(target=read, args=(p[0],), daemon=True).start()

    def shut(*_):
        one, p[0] = p[0], None
        sees(False)
        if one:
            try:
                one.stdin.close()
            except OSError:
                pass

    sees(False)
    w.connect("showing", begin)
    w.connect("shown", lambda _: camera.grab_focus())
    w.connect("hidden", shut)
    w.connect("close-request", shut)
    w.present()


if __name__ == "__main__":
    if sys.argv[1:] == ["serve"]:
        serve(lambda m: print(json.dumps(m), flush=True), sys.stdin)
    else:
        from athena import home

        sys.exit(home.main(["--page", "connect"]))
