#!/usr/bin/python3
"""Every screen on every device: who may look at this one, and the page that shows the others.
Nobody may until somebody here said so, once for each device. It is written beside the door's key
and goes by the key of that device: one that was connected anew is asked about anew.

athena screens           the page in Athena's window.
athena screens list      who may look at this screen.
athena screens stop NAME    takes it back. Whoever looks right now sees nothing more."""

import hashlib, json, subprocess, sys, threading, time
from athena import asone, door, own

PATIENCE = 30  # seconds the question stays
QUIET = 60  # after a no, the same device can't ask again for so long
NEVER = "This laptop's desktop doesn't let another device be its mouse. After an update, log out and back in once."
asking, refused = threading.Lock(), {}


# who may look


def mark(key):
    """A number for the device that has this key. It doesn't tell the key."""
    return hashlib.sha256(b"athena screen" + bytes.fromhex(key)).hexdigest()[:16]


def who(key, name, kind):
    """kind: phone or computer."""
    return {"mark": mark(key), "name": str(name or "Another device")[:40], "kind": kind}


def file():
    return door.NOTE.with_name("screens.json")


def all_():
    """{mark: {"name", "kind", "steer"}}"""
    try:
        d = json.loads(file().read_text())["may"]
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    return {k: v for k, v in d.items() if isinstance(v, dict)} if isinstance(d, dict) else {}


changing = threading.Lock()


def change(how):
    from athena import mates

    with changing:
        d = all_()
        how(d)
        mates.write(file(), json.dumps({"may": d}))


def may(m):
    return m in all_()


def steers(w):
    """Whether its finger counts here. The switch "Phone as touchpad" says yes for every phone."""
    from athena import remote

    one = all_().get(w["mark"])
    return bool(one and (one.get("steer") or w["kind"] == "phone" and remote.allowed()))


def let(w, steer=False):
    change(lambda d: d.update({w["mark"]: {"name": w["name"], "kind": w["kind"], "steer": steer}}))


def take(m):
    change(lambda d: d.pop(m, None))


# the question


def question(text, *answers):
    """answers: (word, what its button says). The word, or "" when nobody was there."""
    buttons = [f"--action={k}={v}" for k, v in answers]
    order = ["notify-send", "-a", "Athena", "-u", "critical", "-t", str(PATIENCE * 1000), *buttons]
    try:
        return subprocess.run(
            [*order, "Athena", own.words(text)], capture_output=True, text=True, timeout=PATIENCE
        ).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def let_in(w, still):
    """None when it may look, else why not. still(): tells the other one every second that the
    question is open, and raises when it has gone."""
    if may(w["mark"]):
        return None
    if time.monotonic() - refused.get(w["mark"], -QUIET) < QUIET:
        return "The laptop said no. Ask again in a minute."
    if not asking.acquire(blocking=False):
        return "The laptop is being asked about another device."
    said = []
    try:
        t = threading.Thread(
            target=lambda: said.append(
                question(
                    f"{w['name']} wants to see this screen",
                    ("look", "Let it look"),
                    ("steer", "Look and touch"),
                    ("no", "Not now"),
                )
            ),
            daemon=True,
        )
        t.start()
        while t.is_alive():
            still()
            t.join(1)
    finally:
        asking.release()
    if said and said[0] in ("look", "steer"):
        let(w, said[0] == "steer")
        return None
    refused[w["mark"]] = time.monotonic()
    return "The laptop said no." if said and said[0] == "no" else "Nobody answered on the laptop."


def hand_over(w):
    """It may look already and would like to touch too."""
    if question(f"Let {w['name']} touch and type here?", ("yes", "Allow"), ("no", "Not now")) != "yes":
        return False
    let(w, True)
    return True


if __name__ == "__main__":
    what, rest = sys.argv[1:2], " ".join(sys.argv[2:])
    if what == ["list"]:
        for one in all_().values():
            print(one["name"] + (", and touch" if one.get("steer") else ""))
    elif what == ["stop"] and rest:
        for m, one in all_().items():
            if one["name"].casefold() == rest.casefold():
                take(m)
    else:
        print(__doc__)
        sys.exit(2)
