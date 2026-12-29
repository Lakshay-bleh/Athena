"""A look at everything a throw needs, in words for a person. --lines: for the phone, one line for each thing. --show: in a window."""
import json
import sys

from windows import fit
import own
from windows import desk, phones

OK, YOU, TIP = "ok", "you", "tip"


def helper():
    a = desk.ask(do="state")
    if not a.get("ok"): return YOU, "Start Athena on the laptop"
    if a.get("shortcut_taken"): return YOU, f"Another program uses {a['shortcut']}. Choose another shortcut in Athena's settings"
    return OK, f"{a.get('shortcut')} is ready"


def camera():
    from windows import camera as c
    if not c.there(): return YOU, "Choose your webcam in Athena's settings"
    cap = c.open()
    try:
        for _ in range(20):
            good, im = cap.read()
            if good and im is not None and im.max() > 10: return OK, "The webcam sees"
        return YOU, "The webcam gives no picture. Close other programs that use it, and look under Settings > Privacy > Camera"
    finally: cap.release()


def rules():
    """What Windows' firewall holds for this very program: (allowed, blocked). It is only read here."""
    import comtypes
    import comtypes.client
    comtypes.CoInitialize()
    f = comtypes.client.CreateObject("HNetCfg.FwPolicy2", dynamic=True)
    now, good, bad = f.CurrentProfileTypes, 0, 0
    for r in f.Rules:
        if r.Enabled and r.Direction == 1 and (r.ApplicationName or "").lower() == sys.executable.lower() and r.Profiles & now:
            good, bad = good + (r.Action == 1), bad + (r.Action == 0)
    return good, bad, bool(now & 4)


def firewall():
    try: good, bad, public = rules()
    except Exception as e: print("firewall", repr(e), file=sys.stderr); return None
    if good and not bad: return OK, "Windows lets your phone reach Athena"
    where = " This Wi-Fi counts as public; if it is yours, make it private under Settings > Network" if public else ""
    if bad: return YOU, "Windows Firewall keeps your phone out. Allow Athena under Windows Security > Firewall > Allow an app" + ("." + where if where else "")
    return TIP, "When Windows asks, allow Athena on your private network." + where


def friend():
    if not phones.load(): return YOU, "Pair your phone: open Athena beside the clock"
    said = phones.health()
    if said is None: return YOU, own.words("{phone} doesn't answer. Open Athena there, and check that both are on the same Wi-Fi")
    return [(OK, own.words("{phone} answers")), *said]


def addon():
    import pick
    return (OK, "The browser add-on is there") if list(pick.RUN.glob("chrome-*.sock")) else (TIP, "With the add-on in Chrome or Edge, only the tab you threw closes")


def all():
    for f in (helper, camera, firewall, friend, addon):
        try: said = f()
        except Exception as e: said = YOU, f"{f.__name__} could not be checked: {type(e).__name__}"
        for one in said if isinstance(said, list) else [said] if said else []: yield one


def main(args):
    for state, text in all():
        print(json.dumps({"state": state, "text": text}) if "--lines" in args else f"{'+' if state == OK else '!' if state == YOU else '-'} {text}", flush=True)
