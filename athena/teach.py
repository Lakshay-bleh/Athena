"""Teaches Athena when your hand is open and when it is closed. About half a minute for each camera,
a few poses, numbers only: how far each finger is out.
Half of what it sees finds two limits, the other half checks them. They are kept only when they do
better there than the ones that are built in.
teach.py laptop: this laptop's camera. teach.py phone: the phone's own. teach.py forget: both go
back to the built-in limits."""

import json, os, signal, subprocess, sys, threading, time
from pathlib import Path
from athena import carry, own, phone, pick, throw

STEPS = (
    ("open", "Show your open hand"),
    ("fist", "Make a fist"),
    ("open", "Open hand, turned a little to the side"),
    ("fist", "Fist, turned a little to the side"),
    ("open", "Open hand, quite relaxed"),
    ("fist", "A loose fist"),
    ("slowly", "Now open that fist slowly"),
)
# seconds for each; until the hand is there; pictures that are needed of each
LONG, SETTLE, ENOUGH = (
    4.2,
    1.2,
    8,
)
BUILT_IN = 1.15, 1.15


def parts(rows):
    """Two halves that never share a moment: each pose is cut into four pieces of time. rows: (which
    pose, seconds since it began, how far each finger is out)."""
    learn, check = [], []
    for step, t, f in rows:
        want = STEPS[step][0]
        share = (t - SETTLE) / (LONG - SETTLE)
        if want == "slowly":
            # in between nobody can say what it is
            want = "fist" if t < 0.5 else "open" if share > 0.85 else None
        elif share < 0:
            want = None
        if want:
            (check if int(min(0.99, max(0, share)) * 4) % 2 else learn).append((want, f))
    return learn, check


def right(rows, limits):
    return sum(throw.shape(f, *limits) == want for want, f in rows)


def dropped(rows, limits):
    # the worst mistake: it would fall out of the hand
    return sum(want == "fist" and throw.shape(f, *limits) == "open" for want, f in rows)


def fit(rows):
    """Returns (the limits to use, how many of the checked pictures they get right, of how many), or
    None when too little was seen."""
    learn, check = parts(rows)
    if (
        any(sum(r[0] == i for r in rows) < ENOUGH for i in range(len(STEPS) - 1))
        or not learn
        or not check
    ):
        return None
    grid = [round(0.95 + 0.025 * i, 3) for i in range(21)]
    best = max(
        ((up, down) for up in grid for down in grid if down <= up),
        key=lambda l: (
            right(learn, l) - 3 * dropped(learn, l),
            -abs(l[0] - 1.15) - abs(l[1] - 1.15),
        ),
    )
    # limits that are still often wrong would only trade one mistake for another
    better = (
        right(check, best) - right(check, BUILT_IN) >= max(3, 0.02 * len(check))
        and right(check, best) >= 0.9 * len(check)
        and dropped(check, best) <= dropped(check, BUILT_IN)
    )
    use = best if better else BUILT_IN
    return use, right(check, use), len(check)


def keep(limits):
    f = own.MY_HAND
    f.parent.mkdir(parents=True, exist_ok=True)
    new = f.with_suffix(f".{os.getpid()}")
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as h:
        json.dump({"up": limits[0], "down": limits[1]}, h)
    os.replace(new, f)


def forget():
    own.MY_HAND.unlink(missing_ok=True)


def said(found, where):
    if not found:
        return f"{where} didn't see your hand well enough. Try again with more light, about an arm's length away."
    limits, good, all = found
    return f"{good} of {all} right. " + (
        "The usual limits already suit your hand, so nothing was changed."
        if limits == BUILT_IN
        else f"{where} knows your hand now."
    )


def guide(look, show, clock=time.time, wait=lambda: None):
    """look: how far the fingers are out right now, or None. Goes through the poses and returns the
    rows."""
    rows = []
    for i, (_, text) in enumerate(STEPS):
        show(f"{i + 1} of {len(STEPS)}: {text}")
        began = clock()
        while (t := clock() - began) < LONG:
            if f := look():
                rows.append((i, t, f))
            wait()
    return rows


def laptop():
    from athena import control

    os.environ["OPENCV_LOG_LEVEL"] = "OFF"
    import cv2

    camera = control.Camera()
    began = time.time()
    # a throw needs the camera
    signal.signal(signal.SIGUSR1, lambda *_: (camera.stop_phone(), carry.sign(""), os._exit(0)))
    dog = threading.Timer(throw.HARD_LIMIT, lambda: (camera.stop_phone(), os._exit(3)))
    dog.daemon = True
    dog.start()
    try:
        carry.sign("Starting the camera")
        if wrong := camera.start(cv2):
            return wrong
        sight = control.finder(cv2)

        def look():
            frame = camera.read()
            seen = (
                sight.look(frame, int((time.time() - began) * 1000))
                if frame is not None
                else time.sleep(0.02)
            )
            return throw.fingers(seen[1]) if seen else None

        found = fit(guide(look, carry.sign))
        if found:
            forget() if found[0] == BUILT_IN else keep(found[0])
        return said(found, "The laptop")
    finally:
        camera.stop()
        dog.cancel()


def line():
    """The phone, with its camera, but nothing is thrown."""
    p = carry.Phone(throw.S26, phone.address())
    p.teach = True
    p.start()
    end = time.time() + 12
    while not p.state and time.time() < end:
        time.sleep(0.05)
    return p


def there():
    p = line()
    try:
        if p.state != "ready":
            return own.words(
                "{phone} is locked. Unlock it, then try again."
                if p.state == "locked"
                else "{phone} didn't answer. Unlock it and check its Wi-Fi."
            )

        def look():
            while e := p.event():
                if e.get("t") == "see":
                    old[0] = "fingers" not in e
                    f = e.get("fingers")
                    return (
                        [float(v) for v in f]
                        if isinstance(f, list)
                        and len(f) == 4
                        and all(isinstance(v, (int, float)) for v in f)
                        else None
                    )

        old = [False]
        found = fit(
            guide(
                look,
                lambda text: (carry.sign(text), p.say(t="words", text=text)),
                wait=lambda: time.sleep(0.01),
            )
        )
        if not found and old[0]:
            return own.words("The Athena app on {phone} is too old for this.")
        if found:
            p.say(
                t="hand",
                **({} if found[0] == BUILT_IN else {"up": found[0][0], "down": found[0][1]}),
            )
            time.sleep(0.3)
        return own.words(said(found, "{phone}"))
    finally:
        p.stop(cancel=True)


def main(way):
    if way == "forget":
        forget()
        p = line()
        good = p.state == "ready"
        p.say(t="hand")
        time.sleep(0.3)
        p.stop(cancel=True)
        return own.words(
            "Forgotten here and on {phone}."
            if good
            else "Forgotten here. {phone} didn't answer, so what it knows is still there."
        )
    import fcntl

    pick.RUN.mkdir(mode=0o700, exist_ok=True)
    lock = open(pick.RUN / "lock", "a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return "The camera is busy with a throw or hand control. End that first."
    lock.truncate(0)
    lock.write(f"{os.getpid()} hands")
    lock.flush()
    try:
        return laptop() if way == "laptop" else there()
    finally:
        carry.sign("")
        lock.truncate(0)


if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    text = main((sys.argv[1:] or ["laptop"])[0])
    print(text, flush=True)
    subprocess.run(["notify-send", "-a", "Athena", "Athena", text])
    os._exit(0)
