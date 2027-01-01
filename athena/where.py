"""Where the phone is when it isn't where it was: on a second Wi-Fi, on its own hotspot, on the
laptop's, or at home with a new address.
The few likely places are asked over Athena's own line, all at once, and only the paired phone has
the key to answer. Nothing leaves the network the laptop is in."""

import ipaddress, json, os, queue, re, socket, subprocess, threading, time
from pathlib import Path
from athena import HERE

SEEN = Path.home() / ".cache/grab-throw/phone-places"  # where it was before, the newest first
KNOCKED = Path.home() / ".cache/grab-throw/phone-at"  # see asone.here
# networks that only this laptop is in, or that lead far away
INSIDE = re.compile(r"docker|br-|virbr|veth|tun|tap|wg|tailscale|zt|ppp")


def ip(*a):
    try:
        return subprocess.run(
            ["ip", "-4", *a], capture_output=True, text=True, timeout=3
        ).stdout.splitlines()
    except (OSError, subprocess.TimeoutExpired):
        return []


def nets():
    """[(interface, the laptop's address there with its network)]"""
    found = (
        re.match(r"\d+: (\S+)\s+inet (\d+\.\d+\.\d+\.\d+/\d+)", l)
        for l in ip("-o", "addr", "show", "scope", "global")
    )
    return [(m[1], ipaddress.ip_interface(m[2])) for m in found if m and not INSIDE.match(m[1])]


def gates():
    """Whoever gives the laptop its network. On the phone's hotspot that is the phone."""
    found = (
        re.match(r"default via (\d+\.\d+\.\d+\.\d+) dev (\S+)", l)
        for l in ip("route", "show", "default")
    )
    return [
        m[1]
        for m in found
        if m and not INSIDE.match(m[2]) and ipaddress.ip_address(m[1]).is_private
    ]


def guests(all_nets):
    """Whoever is on the laptop's own hotspot, where it has the first address. In other people's
    networks nobody is asked just for being there."""
    mine = [
        name
        for name, a in all_nets
        if a.network.prefixlen < 31 and a.ip == a.network.network_address + 1
    ]
    return [
        m[1]
        for name in mine
        for l in ip("neigh", "show", "dev", name)
        if (m := re.match(r"(\d+\.\d+\.\d+\.\d+) .*lladdr", l))
    ]


def shown(wait=1.2):
    """[(address, port)] of the Athena apps that announce themselves, see Near.java. They say only a
    made-up number."""
    try:
        out = subprocess.run(
            [
                "/usr/bin/python3",
                str(HERE),
                "direct.py",
                "seen",
                "athena",
                str(wait),
            ],
            capture_output=True,
            text=True,
            timeout=wait + 2,
        ).stdout
        found = json.loads(out or "{}").values()
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    return [
        (a, int(p))
        for a, p in (f.rsplit(":", 1) for f in found)
        if re.fullmatch(r"\d+(\.\d+){3}", a) and p.isdigit()
    ]


def line():
    """The port of the app on the phone, or 0."""
    from athena import door

    try:
        return int(door.LINE.read_text())
    except (OSError, ValueError):
        return 0


def before():
    try:
        was = [str(ipaddress.IPv4Address(a)) for a in json.loads(SEEN.read_text())][:5]
    except (OSError, ValueError, TypeError):
        was = []
    try:
        # it knocked from there itself
        return list(dict.fromkeys([str(ipaddress.IPv4Address(KNOCKED.read_text().strip())), *was]))
    except (OSError, ValueError):
        return was


def keep(a, port=0):
    from athena import door

    was = before()
    now = [a, *(b for b in was if b != a)][:5]
    try:
        if port and port != line():
            door.LINE.parent.mkdir(parents=True, exist_ok=True)
            door.LINE.write_text(str(port))
        if now != was:
            SEEN.parent.mkdir(parents=True, exist_ok=True)
            with open(os.open(SEEN, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
                json.dump(now, f)
    except OSError:
        pass  # then it is looked for again next time


def knock(a, port, patience=0.7):
    try:
        socket.create_connection((a, port), patience).close()
        return True
    except OSError:
        return False


def find(patience=2.5):
    """Its address now, or None. The first right answer counts."""
    from athena import door

    if not door.NOTE.exists():
        return None
    here, port, got, asked, open_, end = (
        nets(),
        line(),
        queue.Queue(),
        set(),
        1,
        time.time() + patience,
    )

    def one(a, p):
        try:
            right = door.ask(a, "awake", 1.5, port=p).get("t") == "awake"
        except Exception:
            right = False
        got.put((a, p) if right else None)

    def go(places):
        nonlocal open_
        for a, p in places[:24]:
            if p and (a, p) not in asked:
                asked.add((a, p))
                open_ += 1
                threading.Thread(target=one, args=(a, p), daemon=True).start()

    threading.Thread(target=lambda: got.put(shown()), daemon=True).start()
    go(
        [
            (a, port)
            for a in [
                *(
                    b
                    for b in before()
                    if any(ipaddress.ip_address(b) in n.network for _, n in here)
                ),
                *gates(),
                *guests(here),
            ]
        ]
    )
    while open_ and (left := end - time.time()) > 0:
        try:
            a = got.get(timeout=left)
        except queue.Empty:
            break
        open_ -= 1
        if isinstance(a, list):
            go(a)
        elif a:
            keep(*a)
            print("phone found again", flush=True)
            return a[0]


def phone(linked):
    """linked: where it was the last time. A short knock shows whether that is still true."""
    port = line()
    if linked and (not port or knock(linked, port)):
        keep(linked)
        return linked
    return find() or linked
