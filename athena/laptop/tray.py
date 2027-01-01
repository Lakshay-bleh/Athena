"""The part of Athena that is always there: the shortcut, the icon beside the clock, the card, and
the door the phone knocks at.
Every throw is a program of its own, as on Linux, so a throw that fails can't take this one with it.
The icon and the shortcut themselves are in bar.py, because no two systems do them the same way."""

import json
import os
import subprocess
import threading
import time

from athena.laptop import fit
from athena import later, locked, mates
from athena.laptop import cards, commands, front, local, mirror, phones, setup, shortcut, win

WAYS = {
    "shortcut": [],
    "shortcut_send": ["send"],
    "shortcut_fetch": ["fetch"],
    "shortcut_keys": ["keys"],
    "shortcut_mirror": ["mirror"],
}


class Throw:
    """A program that waits to throw, or is throwing."""

    def __init__(self, line):
        self.line, self.busy, self.warm, self.lock = line, False, False, threading.Lock()

    def say(self, **m):
        with self.lock:
            try:
                self.line.sendall((json.dumps(m) + "\n").encode())
            except OSError:
                pass


class Tray:
    def __init__(self):
        self.next = self.now = self.child = self.big = None
        self.came = threading.Condition()
        self.copied_at, self.taken, self.last, self.going = None, False, "", True
        self.settings = setup.settings()
        self.mine, self.front_is, self.front_at = None, None, time.monotonic()
        self.cards = cards.Cards(
            fit.RUN / "hidden.json",
            {
                "press": lambda m: {"ok": self.press(m.get("way") or [])},
                "play": self.play,
                "notify": self.notify,
                "state": self.state,
                "copy": self.copy,
                "awake": lambda m: {"ok": not locked.now()},
                "again": lambda m: {"ok": bool(hasattr(self, "again") and self.later(self.again))},
                "reload": lambda m: {"ok": bool(self.later(self.reload))},
                "quit": lambda m: {"ok": bool(self.later(self.quit))},
            },
        )
        self.cards.waiting = self.waits
        self.typing, self.mirror = None, mirror.Mirror(lambda text: self.notify({"text": text}))

    # ---- what others ask

    def play(self, m):
        self.sound(m["path"])
        self.last_sound = os.path.basename(m["path"])
        return {"ok": True}

    def notify(self, m):
        """Every message goes through here, so this is where the shortcut gets its name on this
        laptop."""
        text = (
            str(m.get("text") or "").replace("Super+G", self.keys()).replace("Win+G", self.keys())
        )
        self.last = text
        self.tell(str(m.get("title") or "Athena"), text)
        return {"ok": True}

    def copy(self, m):
        """What was copied on the phone is ready to paste. It is no copy of this laptop's, so it is
        not thrown next."""
        good = isinstance(m.get("text"), str) and win.copy(m["text"])
        if good:
            self.mine = win.copies()
            self.copied_at = None
        return {"ok": bool(good)}

    def state(self, m):
        return {
            "ok": True,
            "shortcut": self.keys(),
            "shortcut_taken": self.taken,
            "warm": bool(self.next and self.next.warm),
            "busy": bool(self.now),
            "said": self.last,
            "sound": getattr(self, "last_sound", ""),
            "pid": os.getpid(),
        }

    def keys(self):
        return shortcut.word(self.settings.get("shortcut") or shortcut.FIRST)

    # ---- a throw

    def warm_up(self):
        """Has the next one ready. On a small laptop it only starts when it is needed."""
        if self.child and self.child.poll() is None or not self.going:
            return
        self.child = win.start(commands.athena("throw"))

    def waits(self, c, f):
        t = Throw(c)
        with self.came:
            self.next = t
            self.came.notify_all()
        try:
            for l in f:
                m = json.loads(l)
                if m.get("do") == "warm":
                    t.warm = True
        except (OSError, ValueError):
            pass
        with self.came:
            if self.next is t:
                self.next = None
            if self.now is t:
                self.now = None
        self.cards.ask(None, {"do": "sign", "text": ""})
        if self.going:
            time.sleep(0.5)
            self.warm_up()

    def press(self, way=()):
        """The shortcut. A second press stops a throw that runs."""
        if list(way) == ["mirror"]:
            threading.Thread(target=self.mirror.toggle, daemon=True).start()
            return True
        now = self.now
        if list(way) == ["keys"]:
            if not now and not (self.typing and self.typing.poll() is None):
                self.typing = subprocess.Popen(
                    commands.athena("keys"),
                    **({"creationflags": commands.NO_WINDOW} if commands.NO_WINDOW else {}),
                )
            return not now
        if now:
            now.say(cancel=True)
            threading.Thread(target=self.stop_it, args=(now, self.child), daemon=True).start()
            return True
        if not phones.load() and not mates.all_():
            self.open("panel", "pair")
            return True
        self.now = Throw(None)  # a third press while it starts does nothing
        threading.Thread(target=self.begin, args=(list(way),), daemon=True).start()
        return True

    def stop_it(self, t, child):
        end = time.time() + 2.5
        while self.now is t and time.time() < end:
            time.sleep(0.05)
        if self.now is t and child:
            child.kill()  # it hangs; the card then puts the window back by itself

    def begin(self, way):
        self.look()
        h, stamp, pressed, at = win.front(), time.time_ns(), time.monotonic(), self.copied_at
        try:
            first = (
                {
                    **front.about(h),
                    "windows": [win.title(x) for x in win.windows()],
                    "fresh": True,
                    **self.notebook(h),
                }
                if h
                else {"windows": [], "fresh": True}
            )
        except Exception as e:
            print("front", repr(e), flush=True)
            first = {"fresh": False}
        self.cards.target = h
        with self.came:
            if not self.next:
                self.warm_up()
            if not self.came.wait_for(lambda: self.next, 25):
                self.now = None
                self.notify({"text": "Athena could not start the throw. Try again."})
                return
            self.now, self.next = self.next, None
        now = self.now
        if self.child:
            win.first(self.child)  # what is in the hand goes before background jobs
        now.say(begin=way)
        now.say(**first)
        shot = [{}]

        def picture():
            try:
                im = win.picture(h) if h else None
            except Exception as e:
                print("no picture", repr(e), flush=True)
                im = None
            if im is not None:
                to = str(fit.RUN / f"screen-{stamp}.png")
                cards.keep(im, to)
                if os.path.exists(to):
                    shot[0] = {"shot": to}

        t = threading.Thread(target=picture)
        t.start()
        try:
            copied = (
                win.copied(str(fit.RUN), stamp)
                if win.CHEAP_TO_READ or at and pressed - at < 25
                else {}
            )
        except Exception as e:
            print("clipboard", repr(e), flush=True)
            copied = {}
        if copied and at:
            copied.update(
                clip_age=pressed - at,
                copy_id=str(at),
                front_age=pressed - (self.front_at if h == self.front_is else pressed),
            )
        now.say(**copied, told=True)
        t.join(4)
        now.say(**shot[0])
        now.say(over=True)
        self.sweep()

    @staticmethod
    def notebook(h):
        """An open notebook goes over as a notebook."""
        from athena import booklet

        return (
            {"wm_class": "in.grabthrow.book"}
            if win.kind(h) == win.OURS
            and (booklet.say(1, do="where") or {}).get("window") == win.title(h)
            else {}
        )

    def sweep(self):
        """Pictures of an earlier throw stay three minutes at most, in case the Wi-Fi dropped."""
        for f in [
            *fit.RUN.glob("screen-*.png"),
            *fit.RUN.glob("copied-*.png"),
            *fit.RUN.glob("grab-*.png"),
        ]:
            try:
                if time.time() - f.stat().st_mtime > 180:
                    f.unlink()
            except OSError:
                pass

    def watch(self):
        """When something was copied, and since when the window in front is there. Two small
        questions a second."""
        while self.going:
            self.look()
            time.sleep(0.5)

    def look(self):
        n, h = win.copies(), win.front()
        if n != self.mine:
            self.mine, self.copied_at = n, time.monotonic() if self.mine is not None else None
        if h and h != self.front_is:
            self.front_is, self.front_at = h, time.monotonic()

    # ---- the phone's own way in

    def door(self):
        import socket
        from athena import door

        book = fit.booklets()
        import functools

        book.clean()
        note, busy = phones.door_note(), threading.Semaphore(8)
        srv = socket.create_server(("", note["port"]))
        add = functools.partial(book.add, turn=False)
        # only the phone with the key gets this far
        kept = lambda *a: (phones.met(host=at.host), add(*a))[1]
        at = threading.local()
        there = lambda plane, x: door.arrive(plane, x, book.show_page, book.load)

        def one(c, host):
            try:
                if phones.home(host) or host == "127.0.0.1":
                    at.host = host
                    if (
                        door.visit(c, bytes.fromhex(phones.door_note()["key"]), kept, there)
                        != "computer"
                    ):
                        phones.met(host=host)
            except Exception as e:
                print("visitor left", type(e).__name__, flush=True)
            finally:
                c.close()
                busy.release()

        while True:
            c, (host, _) = srv.accept()
            if busy.acquire(blocking=False):
                threading.Thread(target=one, args=(c, host), daemon=True).start()
            else:
                c.close()

    @staticmethod
    def safely(name, job):
        try:
            job()
        except Exception as e:
            print(name, repr(e), flush=True)

    # ---- starting and ending

    def open(self, *words):
        subprocess.Popen(
            commands.athena(*words),
            **({"creationflags": commands.NO_WINDOW} if commands.NO_WINDOW else {}),
        )

    def begin_all(self, quiet):
        """Everything that is the same on every system, once the icon is there."""
        from athena.laptop import waiting

        waiting.put_back()
        listener = local.listen(fit.RUN / "card.sock")
        self.cards.start()
        threading.Thread(target=self.cards.serve, args=(listener,), daemon=True).start()
        self.shortcuts()
        if self.taken:
            self.notify(
                {
                    "text": f"Another program uses {self.keys()}. Choose another shortcut in the settings."
                }
            )
        for name, job in (
            ("door", self.door),
            ("browsers", setup.browsers),
            ("warm", self.warm_up),
            ("watch", self.watch),
            ("later", lambda: later.FILE.exists() and later.start()),
        ):
            threading.Thread(target=self.safely, args=(name, job), daemon=True).start()
        threading.Thread(
            target=self.safely, args=("welcome", self.welcome), daemon=True
        ).start() if not quiet else None

    def welcome(self):
        """The first page is only there while something is missing."""
        left = setup.missing()
        if left or not phones.load():
            self.open("panel", "allow" if left else "pair")

    def reload(self):
        """The settings were changed, so the program that waits has the old ones."""
        self.settings = setup.settings()
        self.shortcuts()
        if not self.now and self.child:
            self.child.kill()
        self.named()

    def end_all(self):
        self.going = False
        self.mirror.end()
        if self.typing and self.typing.poll() is None:
            self.typing.kill()
        self.cards.ask(self.cards.owner, {"do": "gone"})
        if self.child and self.child.poll() is None:
            self.child.kill()
        os._exit(0)


def first(quiet):
    """False when Athena is there already; then a click on it means: show me."""
    global one
    import fcntl  # on Windows fit.py has put its own there

    fit.RUN.mkdir(parents=True, exist_ok=True)
    one = open(fit.RUN / "athena.lock", "a+")
    try:
        fcntl.flock(one, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        if not quiet:
            subprocess.Popen(
                commands.athena("panel"),
                **({"creationflags": commands.NO_WINDOW} if commands.NO_WINDOW else {}),
            )
        return False
    return True
