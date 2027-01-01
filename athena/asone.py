"""Phone and laptop as one: each finds the other. Everything goes over the lines they already have,
see door.py here, Line.java and Door.java there.

asone.py find     rings the phone, also when it is silent. "Stop" in the message, or a touch on the
phone, ends it.
asone.py sound    rings this laptop until somebody touches it. The phone asks for this.
asone.py switch clip|leave on|off    one clipboard; lock when the phone leaves. Both are off until
you switch them on.

The desktop add-on uses these: clip (copied text on stdin goes to the phone), away (is the phone
gone?), reply (see news.py)."""

import fcntl, hashlib, hmac, json, os, signal, socket, struct, subprocess, sys, time
from pathlib import Path
from athena import door, own, phone

HERE = Path(__file__).resolve().parent
AT = Path.home() / ".cache/grab-throw/phone-at"  # where the phone was last seen, see where.py


def here(address):
    """The phone was let in from this address."""
    try:
        if address and AT.read_text() == address:
            return
    except OSError:
        pass
    try:
        AT.parent.mkdir(parents=True, exist_ok=True)
        AT.write_text(address)
    except OSError as e:
        print("address not kept", type(e).__name__, flush=True)


def places():
    """Where the phone may be, the likeliest first."""
    try:
        last = AT.read_text().strip()
    except OSError:
        last = ""
    try:
        linked = phone.address()
    except OSError:
        linked = ""
    return list(dict.fromkeys(a for a in (linked, last) if a))


def once(ip, question, wait):
    """One question over the phone's own line, one answer. Raises OSError when the phone isn't
    there."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    key, port = bytes.fromhex(json.loads(door.NOTE.read_text())["key"]), int(door.LINE.read_text())
    with socket.create_connection((ip, port), 2) as s:
        s.settimeout(wait)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        theirs, mine = door.exact(s, 16), os.urandom(16)
        box = AESGCM(hmac.new(key, b"athena line" + theirs + mine, hashlib.sha256).digest())
        c = box.encrypt(struct.pack(">IQ", 0, 0), b"\0" + json.dumps(question).encode(), None)
        s.sendall(mine + struct.pack(">I", len(c)) + c)
        (size,) = struct.unpack(">I", door.exact(s, 4))
        if not 17 < size < 1 << 16:
            raise OSError("bad size")
        return json.loads(box.decrypt(struct.pack(">IQ", 1, 0), door.exact(s, size), None)[1:])


def ask(question, patience=10, wait=4):
    """Asks until the phone answers: its Wi-Fi naps while the screen is dark. None when it doesn't
    within the patience."""
    end = time.monotonic() + patience
    while True:
        for ip in places():
            try:
                a = once(ip, question, wait)
                here(ip)
                return a
            except (OSError, ValueError, KeyError) as e:
                print("not there", type(e).__name__, flush=True)
            except Exception as e:
                print("not understood", type(e).__name__, flush=True)
        if time.monotonic() > end:
            return None
        time.sleep(0.4)


def say(text, *buttons, wait=False):
    """A message on the screen. Returns the button that was pressed, when waited for."""
    cmd = [
        "notify-send",
        "-e",
        "-a",
        "Athena",
        *(f"--action={b}={b}" for b in buttons),
        "Athena",
        own.words(text),
    ]
    try:
        return subprocess.run(
            cmd, capture_output=True, text=True, timeout=130 if wait else 10
        ).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def find():
    a = ask({"ask": "ring"})
    if a is None:
        say("{phone} didn't answer. It is off, or on another Wi-Fi.")
        return 1
    if a.get("t") == "talking":
        say("{phone} is in a call right now.")
        return 1
    if a.get("t") != "ringing":
        say("Update Athena on {phone}, then it can ring.")
        return 1
    if say("{phone} is ringing. Touch it to stop.", "Stop", wait=True) == "Stop":
        ask({"ask": "hush"})
    return 0


# this laptop


def run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def speaker():
    """The laptop's own speaker, never the headphones lying next to it: (name, port, volume, muted,
    port now), or None."""
    try:
        all_ = json.loads(run("pactl", "-f", "json", "list", "sinks") or "[]")
    except ValueError:
        return None
    best = None
    for s in all_:
        if not str(s.get("name", "")).startswith("alsa_") or "hdmi" in s["name"]:
            continue
        port = next(
            (p["name"] for p in s.get("ports") or [] if "speaker" in p["name"].lower()), None
        )
        volume = max((v.get("value", 0) for v in (s.get("volume") or {}).values()), default=0)
        one = (s["name"], port, volume, bool(s.get("mute")), s.get("active_port"))
        if port:
            return one
        best = best or one
    return best


def idle():
    """Milliseconds since somebody touched the keyboard, the mouse or the screen. None when the
    desktop doesn't tell."""
    out = run(
        "gdbus",
        "call",
        "--session",
        "--timeout",
        "2",
        "--dest",
        "org.gnome.Mutter.IdleMonitor",
        "--object-path",
        "/org/gnome/Mutter/IdleMonitor/Core",
        "--method",
        "org.gnome.Mutter.IdleMonitor.GetIdletime",
    )
    digits = "".join(c for c in out.replace("uint64", "") if c.isdigit())
    return int(digits) if digits else None


def sound(most=60):
    """Rings as loud as the speaker goes, also when the sound is off. Afterwards the sound is as it
    was."""
    door.RUN.mkdir(parents=True, exist_ok=True)
    lock = open(door.RUN / "ring.lock", "a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return  # it rings already
    lock.seek(0)
    lock.truncate()
    lock.write(str(os.getpid()))
    lock.flush()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    s, begun = speaker(), time.monotonic()
    try:
        if s:
            if s[1] and s[1] != s[4]:
                run("pactl", "set-sink-port", s[0], s[1])
            run("pactl", "set-sink-mute", s[0], "0")
            run("pactl", "set-sink-volume", s[0], "100%")
        while time.monotonic() - begun < most:
            p = subprocess.Popen(
                ["pw-play", *(["--target", s[0]] if s else []), str(HERE / "sounds/here.wav")],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                while p.poll() is None:
                    time.sleep(0.2)
                    quiet = idle()
                    if quiet is not None and quiet < (time.monotonic() - begun) * 1000 - 300:
                        return
            finally:
                if p.poll() is None:
                    p.terminate()
                    p.wait()
            if p.returncode:
                time.sleep(1)
    finally:
        if s:
            run("pactl", "set-sink-volume", s[0], str(s[2]))
            run("pactl", "set-sink-mute", s[0], "1" if s[3] else "0")
            if s[1] and s[4] and s[1] != s[4]:
                run("pactl", "set-sink-port", s[0], s[4])
        lock.seek(0)
        lock.truncate()


def ringing():
    """The program that rings now, or None. Only whoever holds the lock counts: its number may
    belong to somebody else by now."""
    try:
        with open(door.RUN / "ring.lock") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
                return None
            except OSError:
                return int(f.read() or 0) or None
    except (OSError, ValueError):
        return None


# the switches, the same on both sides: this laptop's settings file has the last word

SWITCHES = {"clip": "one_clipboard", "leave": "lock_when_away"}


def config():
    return Path(
        os.environ.get("ATHENA_CONFIG")
        or Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        / "grab-throw/config.json"
    )


def switches():
    try:
        c = json.loads(config().read_text())
    except (OSError, ValueError):
        c = {}
    return {k: c.get(name) is True for k, name in SWITCHES.items()}


def settle(**change):
    """Changes only these settings; None takes one out. A settings file with a mistake in it is left
    alone."""
    if not change:
        return
    f = config()
    try:
        c = json.loads(f.read_text())
    except FileNotFoundError:
        c = {}
    c = {k: v for k, v in {**c, **change}.items() if v is not None}
    f.parent.mkdir(parents=True, exist_ok=True)
    new = f.with_suffix(f".{os.getpid()}")
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as o:
        json.dump(c, o, indent=2)
        o.write("\n")
    os.replace(new, f)


def switch(**change):
    settle(**{SWITCHES[k]: bool(on) for k, on in change.items() if k in SWITCHES})
    return switches()


# one clipboard: plain text only

LONGEST = 30_000


def clip(text):
    """Copied here, so it can be pasted there."""
    if not text.strip() or len(text) > LONGEST or not switches()["clip"]:
        return None
    return ask({"ask": "clip", "text": text}, 3)


def pasted(w):
    """Copied there. The desktop takes it without calling it a fresh copy of its own, so the next
    throw doesn't take it."""
    if not switches()["clip"]:
        return {"ok": False, "off": True, "why": "One clipboard is off on the laptop."}
    text = str(w.get("text") or "")
    if not text.strip() or len(text) > LONGEST:
        return {"ok": False}
    s, a = door.tell("card.sock", 3, do="copy", text=text)
    if s:
        s.close()
    return {"ok": bool(a.get("ok"))}


# has the phone left?


def away(patience=25):
    """0: it is here. 1: it is gone. 2: nobody can tell, because this laptop has no network itself
    or never saw it."""
    ips = places()
    if not ips:
        return 2
    end = time.monotonic() + patience
    while True:
        for ip in ips:
            if "bytes from" in run("ping", "-c2", "-i0.3", "-W2", ip):
                return 0
            try:
                socket.create_connection((ip, int(door.LINE.read_text())), 2).close()
                return 0
            except (OSError, ValueError):
                pass
        if time.monotonic() > end:
            break
        time.sleep(2)
    way = json.loads(run("ip", "-j", "route", "get", ips[0]) or "[]")
    gate = (json.loads(run("ip", "-j", "route", "show", "default") or "[]") or [{}])[0].get(
        "gateway"
    )
    return 1 if way and gate and "bytes from" in run("ping", "-c3", "-i0.3", "-W2", gate) else 2


# what the phone asks at the door


def ring(w):
    if ringing() is None:
        subprocess.Popen(
            [sys.executable, str(HERE / "asone.py"), "sound"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    return {"ok": True, "ringing": True}


def hush(w):
    pid = ringing()
    if pid:
        os.kill(pid, signal.SIGTERM)
    return {"ok": True, "ringing": False}


def undo(w):
    """The same as a press on the laptop's own "Undo"."""
    s, a = door.tell("card.sock", 3, do="undo-press")
    if s:
        s.close()
    return {"ok": bool(a.get("ok")), "why": "" if a.get("ok") else "That's too late now."}


def switched(w):
    """Tells how the switches are, after changing those it names."""
    change = (
        {k: v for k, v in (w.get("set") or {}).items() if k in SWITCHES and isinstance(v, bool)}
        if isinstance(w.get("set"), dict)
        else {}
    )
    return {"ok": True, **(switch(**change) if change else switches())}


def told(w):
    from athena import news

    return news.visit(w)


def linked(w):
    """For the phone's list of what is still to do."""
    from athena import old_way

    return {"ok": True, "post": 1, "linked": old_way.linked()}


def from_afar(w):
    from athena import remote

    return remote.DOES[w["t"]](w)


DOES = {
    "commands": from_afar,
    "run": from_afar,
    "media": from_afar,
    "pointer": from_afar,
    "linked": linked,
    "ring": ring,
    "hush": hush,
    "undo": undo,
    "switches": switched,
    "clip": pasted,
    "news": told,
    "newsgone": told,
}


def visit(w):
    """The answer for the phone, as door.py sends it."""
    try:
        return {"t": "begun", **DOES[w["t"]](w)}
    except Exception as e:
        print("not done", type(e).__name__, flush=True)
        return {"t": "begun", "ok": False, "why": "The laptop couldn't do that."}


if __name__ == "__main__":
    what = sys.argv[1] if sys.argv[1:] else ""
    if what == "find":
        sys.exit(find())
    elif what == "sound":
        sound()
    elif what == "clip":
        clip(sys.stdin.read(LONGEST + 1))
    elif what == "away":
        sys.exit(away())
    elif what == "dismiss" and sys.argv[2:]:
        ask({"ask": "dismiss", "id": sys.argv[2]}, 4)
    elif (
        what == "switch"
        and sys.argv[2:3]
        and sys.argv[2] in SWITCHES
        and sys.argv[3:] in (["on"], ["off"])
    ):
        now = switch(**{sys.argv[2]: sys.argv[3] == "on"})
        print(now)
        ask({"ask": "switches", **now}, 4)
    elif what == "reply":
        print((ask({"ask": "reply", **json.loads(sys.stdin.read())}, 8, 8) or {}).get("t"))
    else:
        print(__doc__)
        sys.exit(2)
