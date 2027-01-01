"""The whole program on a real desktop of Windows or the Mac, with a film in the place of the webcam
and pretend.py in the place of the phone.
python -m athena.laptop.proof <folder with the hand photos> <folder for screenshots> [the program]. Only for a computer
that is there for tests: it opens and closes windows."""

import http.server
import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
PHOTOS, SHOTS = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
SHOTS.mkdir(parents=True, exist_ok=True)
os.environ.update(ATHENA_LOG=str(SHOTS), PYTHONUTF8="1")

from athena.laptop import film, fit
import cv2, numpy as np
from athena.laptop import commands, desk, pretend, rig, setup, win

EXE = [str(Path(sys.argv[3]).resolve())] if len(sys.argv) > 3 else commands.athena()
win.sharp()
results, phone = [], pretend.Phone("Test phone")


def shot(name):
    im = rig.screen(SHOTS / f"{name}.png")
    return im


def until(f, wait=15, step=0.05):
    end = time.time() + wait
    while time.time() < end:
        if got := f():
            return got
        time.sleep(step)
    return None


def need(good, why):
    if not good:
        raise AssertionError(why)
    return good


def step(f):
    began = time.time()
    try:
        more, good = f(), True
    except Exception as e:
        more, good = f"{type(e).__name__}: {e}", False
        traceback.print_exc()
        shot(f"failed-{f.__name__}")
    results.append((good, f.__name__, more or "", round(time.time() - began, 1)))
    print("PASS" if good else "FAIL", *results[-1][1:], flush=True)
    if not good:
        desk.ask(do="state").get("busy") and desk.ask(do="press")
        until(lambda: not desk.ask(do="state").get("busy"), 6)


def find(part, exe=None):
    return next(
        (
            h
            for h in win.windows()
            if part in win.title(h) and (not exe or exe in win.process(h)[1].lower())
        ),
        None,
    )


def ready():
    return need(until(lambda: desk.ask(do="state").get("warm"), 90), "no throw is ready")


def throws(n):
    return until(lambda: len(phone.throws) > n and phone.throws[n], 20)


def camera(name):
    setup.change(camera=str(SHOTS / name) if name else None)
    desk.ask(do="reload")
    time.sleep(1.5)


def editor(text="Hello from here"):
    f = Path.home() / "Documents" / f"shopping list {len(phone.throws)}.txt"
    f.parent.mkdir(exist_ok=True)
    f.write_text(text)
    rig.edit(f)
    h = need(until(lambda: find(f.stem)), "no editor")
    win.activate(h)
    time.sleep(1)
    return f, h


def browser(path="page"):
    url = f"http://localhost:{web.server_port}/{path}"
    rig.browse(url)
    h = need(until(lambda: find("A page to throw"), 40), "no browser")
    win.activate(h)
    time.sleep(3)
    return url, h


# ---- what is tried


def allowed():
    """Nothing works without what the system has to allow, so it is said first."""
    left = [name for _, name in setup.missing()]
    need(not left, f"not allowed yet: {', '.join(left)}")


def starts():
    subprocess.Popen([*EXE, "quiet"], creationflags=commands.NO_WINDOW)
    a = need(until(lambda: desk.ask(do="state"), 60), "it doesn't start")
    need(not a["shortcut_taken"], "the shortcut is taken")
    return a["shortcut"]


def pairs():
    """The real window with the real code, read off the screen the way a camera would."""
    subprocess.Popen([*EXE, "panel", "pair"], creationflags=commands.NO_WINDOW)
    need(until(lambda: find("Athena"), 40), "no window")
    time.sleep(1.5)
    text = need(
        until(lambda: cv2.QRCodeDetector().detectAndDecode(shot("1-pairing"))[0], 10, 0.5),
        "the code can't be read",
    )
    need(phone.scan(text), "the phone wasn't heard")
    time.sleep(1.5)
    shot("2-paired")
    from athena.laptop import phones

    need(phones.load().get("name") == "Test phone", "not written down")
    win.close(find("Athena"))
    return text.split()[0]


def looks():
    subprocess.Popen([*EXE, "panel", "settings"], creationflags=commands.NO_WINDOW)
    h = need(until(lambda: find("Athena"), 40), "no window")
    time.sleep(2)
    shot("3-settings")
    win.close(h)
    p = subprocess.run(
        [*EXE, "check", "--lines"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=90,
        env={k: v for k, v in os.environ.items() if k != "ATHENA_LOG"},
    )
    said = [json.loads(l) for l in p.stdout.splitlines() if l.startswith("{")]
    need(any("answers" in s["text"] for s in said), f"check said {said}")
    return "; ".join(f"{s['state']}: {s['text']}" for s in said)


def file_by_key():
    """The shortcut for sending without a hand. The real keys are pressed, so the real shortcut is
    tried."""
    setup.change(shortcut_send=rig.SEND[0])
    desk.ask(do="reload")
    time.sleep(1)
    f, h = editor()
    ready()
    n = len(phone.throws)
    win.activate(h)
    time.sleep(0.3)
    phone.plan = {"slow": 0.8}
    win.keys(*rig.SEND[1:])
    t = need(throws(n), "the phone was not called")
    until(lambda: "item" in t, 8)
    time.sleep(0.25)
    shot("4-by-key")
    need(win.exists(h), "the window closed before the phone had it")
    need(
        until(lambda: t["over"] or "opened" in t["said"] or not win.exists(h), 15), "it never ended"
    )
    need(
        until(lambda: not win.exists(h), 8),
        f"the file is still open; {desk.ask(do='state').get('said')}",
    )
    need(
        list(t["files"].values()) == [b"Hello from here"] and list(t["files"]) == [f.name],
        f"the phone got {t['files']}",
    )
    need(t.get("card"), "no picture for the card")
    return f"{t['more']} {f.name}"


def by_hand():
    """A film of a hand: open, fist, carried out of the picture. Then the phone sees it and it opens
    there."""
    camera("go.avi")
    f, h = editor("Carried by a hand")
    ready()
    n = len(phone.throws)
    win.activate(h)
    time.sleep(0.3)
    phone.plan = {"slow": 0.3, "hand": 2.4}
    whole = shot("5-before")
    win.keys(*rig.THROW)
    t = need(throws(n), "the phone was not called")
    need(
        until(lambda: not rig.seen(h), 15),
        f"nothing was lifted; {desk.ask(do='state').get('said')}",
    )
    for i in range(6):
        time.sleep(0.22)
        shot(f"5-carried-{i}")
    need(
        until(lambda: "hold" in t["said"], 10),
        f"it never went over: {t['said']}; {desk.ask(do='state').get('said')}",
    )
    shot("5-gone")
    need(
        until(lambda: not win.exists(h), 15),
        f"the file is still open; {desk.ask(do='state').get('said')}",
    )
    need(list(t["files"].values()) == [b"Carried by a hand"], "another file came")
    log = (Path.home() / ".cache/grab-throw/diary.log").read_text().splitlines()
    return next(
        (
            re.sub(r'.*?"motion": (\[[^]]*\]).*', r"pictures, middle, slow, slowest ms: \1", l)
            for l in reversed(log)
            if '"motion": [' in l
        ),
        "no measure",
    )


def comes_back():
    """The hand opens where it began, so nothing is sent and the window is as it was."""
    camera("stay.avi")
    f, h = editor("Stays")
    at = win.rect(h)
    ready()
    n = len(phone.throws)
    win.activate(h)
    time.sleep(0.3)
    phone.plan = {}
    win.keys(*rig.THROW)
    t = need(throws(n), "the phone was not called")
    need(
        until(lambda: not rig.seen(h), 15),
        f"nothing was lifted; {desk.ask(do='state').get('said')}",
    )
    need(until(lambda: rig.seen(h), 12), "it never came back")
    time.sleep(0.6)
    shot("6-back")
    need(
        win.exists(h) and win.rect(h) == at and "open" not in t["said"],
        f"{win.rect(h)} {at} {t['said']}",
    )
    win.close(h)


def cancels():
    camera("go.avi")
    f, h = editor("Cancelled")
    ready()
    win.activate(h)
    time.sleep(0.3)
    phone.plan = {}
    win.keys(*rig.THROW)
    need(until(lambda: not rig.seen(h), 25), "nothing was lifted")
    win.keys(*rig.THROW)
    began = time.time()
    need(until(lambda: rig.seen(h), 5), "it stays see-through")
    took = time.time() - began
    need(until(lambda: not desk.ask(do="state").get("busy"), 8), "it goes on")
    win.close(h)
    return f"{took:.1f}s"


def page():
    """A real page in a real browser: its address goes over, and its tab closes."""
    camera("go.avi")
    url, h = browser("page?x=1")
    ready()
    n = len(phone.throws)
    win.activate(h)
    time.sleep(0.3)
    phone.plan = {"hand": 2.4}
    win.keys(*rig.THROW)
    t = need(throws(n), "the phone was not called")
    need(
        until(lambda: not rig.seen(h), 15),
        f"nothing was lifted; {desk.ask(do='state').get('said')}",
    )
    time.sleep(0.5)
    shot("7-page")
    need(until(lambda: "item" in t, 5), "nothing came")
    need(
        t["item"].get("url", "").endswith("/page?x=1") and "localhost" not in t["item"]["url"],
        f"the phone got {t['item']}",
    )
    need(
        until(lambda: "A page to throw" not in (win.title(h) if win.exists(h) else ""), 15),
        f"the page is still open; {desk.ask(do='state').get('said')}",
    )
    return t["item"]["url"].split(":")[0]


def fetches():
    """The other way: the phone shows a page, and it opens here."""
    setup.change(shortcut_fetch=rig.FETCH[0])
    desk.ask(do="reload")
    time.sleep(1)
    ready()
    im = np.full((1600, 740, 3), 235, np.uint8)
    cv2.putText(im, "On the phone", (60, 700), 0, 2.4, (40, 30, 200), 6)
    phone.plan = {
        "picture": cv2.imencode(".jpg", im)[1].tobytes(),
        "what": {
            "t": "what",
            "app": "com.android.chrome",
            "label": "Chrome",
            "url": f"http://localhost:{web.server_port}/from-the-phone",
            "title": "From the phone",
        },
    }
    n = len(phone.throws)
    win.keys(*rig.FETCH[1:])
    t = need(throws(n), "the phone was not called")
    for i in range(4):
        time.sleep(0.35)
        shot(f"8-fetched-{i}")
    h = need(
        until(lambda: find("From the phone"), 30),
        f"no page opened; {t['said']} {desk.ask(do='state').get('said')}",
    )
    shot("8-opened")
    need(until(lambda: "landed" in t["said"], 8), t["said"])
    win.close(h)


def fetches_file():
    ready()
    im = np.full((1600, 740, 3), 250, np.uint8)
    body = os.urandom(300_000)
    phone.plan = {
        "picture": cv2.imencode(".jpg", im)[1].tobytes(),
        "file": [body[:200_000], body[200_000:]],
        "what": {
            "t": "what",
            "app": "com.example.files",
            "label": "Files",
            "file": "from: the phone?.bin",
            "size": len(body),
        },
    }
    n = len(phone.throws)
    win.keys(*rig.FETCH[1:])
    t = need(throws(n), "the phone was not called")
    need(
        until(lambda: "landed" in t["said"], 20), f"{t['said']} {desk.ask(do='state').get('said')}"
    )
    f = next((Path.home() / "Downloads/Athena").glob("from*.bin"))
    need(f.read_bytes() == body, "another file")
    time.sleep(1)
    shot("8-file")
    h = find("Athena", rig.FILES)
    h and win.close(h)
    return f.name


def notebook():
    """Pages from the phone's own button, through the door. The notebook opens and turns."""
    book = os.urandom(8).hex()
    for n, color in ((1, (200, 230, 255)), (2, (210, 255, 220))):
        im = np.full((1400, 1000, 3), color, np.uint8)
        cv2.putText(im, f"Page {n}", (260, 700), 0, 4, (60, 30, 20), 10)
        said = phone.visit(
            {"t": "sheet", "book": book, "page": n, "paper": "picture"},
            cv2.imencode(".jpg", im)[1].tobytes(),
        )
        need(said.get("t") == "kept" and said["pages"] == n, said)
        time.sleep(4 if n == 1 else 1)
    h = need(until(lambda: find("Notes"), 20), "no notebook opened")
    time.sleep(1)
    shot("9-notebook")
    win.close(h)
    a = phone.visit({"t": "throw"})
    need(a.get("ok"), a)
    time.sleep(1)
    desk.ask(do="press")
    until(lambda: not desk.ask(do="state").get("busy"), 10)
    checked = phone.visit({"t": "check"}, wait=60)
    need("state" in checked, checked)
    return "throw and check from the phone too"


def survives():
    """The part with the card is ended while it holds a window. The window must not stay
    see-through."""
    camera("go.avi")
    f, h = editor("Survives")
    ready()
    win.activate(h)
    time.sleep(0.3)
    phone.plan = {}
    win.keys(*rig.THROW)
    need(until(lambda: not rig.seen(h), 25), "nothing was lifted")
    rig.end(desk.ask(do="state")["pid"])
    need(until(lambda: rig.seen(h), 5), "it stays see-through")
    shot("10-survived")
    win.close(h)
    time.sleep(1)
    starts()
    ready()


def stranger():
    """Somebody on the Wi-Fi without the key gets nothing."""
    import socket

    n = len(phone.throws)
    with socket.create_connection((phone.host, phone.door["port"]), 4) as s:
        s.settimeout(5)
        pretend.exact(s, 16)
        s.sendall(os.urandom(16) + (64).to_bytes(4, "big") + os.urandom(64))
        need(s.recv(100) == b"", "it was answered")
    need(len(phone.throws) == n, "it threw")


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        name = "From the phone" if "phone" in self.path else "A page to throw"
        b = f"<!doctype html><title>{name}</title><body style='font:60px sans-serif;background:#2546E8;color:white;padding:80px'>{name}".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


web = http.server.ThreadingHTTPServer(("", 0), Pages)
threading.Thread(target=web.serve_forever, daemon=True).start()
film.film(PHOTOS, SHOTS / "go.avi")
film.film(PHOTOS, SHOTS / "stay.avi", stay=True)
parts = [
    allowed,
    starts,
    pairs,
    looks,
    file_by_key,
    by_hand,
    comes_back,
    cancels,
    page,
    fetches,
    fetches_file,
    notebook,
    stranger,
    survives,
]
only = os.environ.get("ATHENA_ONLY", "").split()
for f in parts:
    if not only or f.__name__ in only or f in parts[:3]:
        step(f)
desk.ask(do="quit")
(SHOTS / "results.txt").write_text(
    "\n".join(f"{'PASS' if g else 'FAIL'} {n} {t}s {m}" for g, n, m, t in results), encoding="utf-8"
)
sys.stdout.flush()
os._exit(0 if all(r[0] for r in results) else 1)
