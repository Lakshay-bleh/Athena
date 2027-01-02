"""A look at everything a throw needs, in words for a person. --lines: for the phone, one line for
each thing. --show: in a window."""

import json
import sys

from athena.laptop import fit
from athena import own
from athena.laptop import desk, names, phones, setup

OK, YOU, TIP = "ok", "you", "tip"


def helper():
    a = desk.ask(do="state")
    if not a.get("ok"):
        return YOU, "Start Athena on the laptop"
    if a.get("shortcut_taken"):
        return (
            YOU,
            f"Another program uses {a['shortcut']}. Choose another shortcut in Athena's settings",
        )
    return OK, f"{a.get('shortcut')} is ready"


def camera():
    from athena.laptop import camera as c

    if not c.there():
        return YOU, "Choose your webcam in Athena's settings"
    cap = c.open()
    try:
        for _ in range(20):
            good, im = cap.read()
            if good and im is not None and cap.light:
                return OK, "The webcam sees"
        return (
            YOU,
            "The webcam gives no picture. Close other programs that use it, and "
            + names.CAMERA_HELP,
        )
    finally:
        cap.release()


def friend():
    if not phones.load():
        return YOU, f"Connect your phone: choose Connect a device in Athena {names.SHORTCUT_PLACE}"
    said = phones.health()
    if said is None:
        return YOU, own.words(
            "{phone} doesn't answer. Open Athena there, and check that both are on the same Wi-Fi"
        )
    return [(OK, own.words("{phone} answers")), *said]


def screen():
    from athena.laptop import mirror

    return (
        (TIP, mirror.missing())
        if mirror.missing()
        else (OK, "The phone's screen can be shown here, while Wireless debugging is on there")
    )


def addon():
    from athena import pick

    return (
        (OK, "The browser add-on is there")
        if list(pick.RUN.glob("chrome-*.sock"))
        else (TIP, "With the add-on in Chrome or Edge, only the tab you threw closes")
    )


def all():
    for f in (helper, *setup.CHECKS, camera, friend, screen, addon):
        try:
            said = f()
        except Exception as e:
            said = YOU, f"{f.__name__} could not be checked: {type(e).__name__}"
        for one in said if isinstance(said, list) else [said] if said else []:
            yield one


def main(args):
    for state, text in all():
        print(
            json.dumps({"state": state, "text": text})
            if "--lines" in args
            else f"{'+' if state == OK else '!' if state == YOU else '-'} {text}",
            flush=True,
        )
