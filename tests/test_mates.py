"""Two copies of the laptop side against each other on 127.0.0.1, each with a home of its own and a
desktop that only writes down what it is told.
The hands are made up; nothing here opens a camera, a browser or a window.
Run: .venv/bin/python -m unittest test_mates"""

import base64, json, os, shutil, socket, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from athena import HERE, ROOT


# ---- what runs inside each copy


class Pictures:
    """The time for carry.py: picture after picture 1/30 s apart, however long the computer really
    took for one. In between it goes on, so nothing that waits for it waits for ever."""

    def __init__(self):
        self.start = time.time()
        self.at, self.real = self.start, time.monotonic()
        self.count = 0

    def next(self):
        self.at, self.real = self.start + self.count / 30, time.monotonic()
        self.count += 1

    def time(self):
        return self.at + time.monotonic() - self.real

    def __getattr__(self, name):
        return getattr(time, name)


def desktop():
    """In the place of the desktop's add-on: answers yes, and writes down every word."""
    from athena import door

    door.RUN.mkdir(parents=True, exist_ok=True)
    home = Path.home()
    path = door.RUN / "card.sock"
    path.unlink(missing_ok=True)
    srv = socket.socket(socket.AF_UNIX)
    srv.bind(str(path))
    srv.listen(8)

    def one(c):
        with c, c.makefile("r") as f:
            for l in f:
                m = json.loads(l)
                with open(home / "card", "a") as o:
                    o.write(json.dumps(m) + "\n")
                if m["do"] == "undo-offer":
                    end = time.time() + 6
                    while time.time() < end and not (home / "undo").exists():
                        time.sleep(0.05)
                    ok = (home / "undo").exists()
                    (home / "undo").unlink(missing_ok=True)
                elif m["do"] == "undo-press":
                    (home / "undo").touch()
                    ok = True
                elif m["do"] == "awake":
                    ok = not (home / "locked").exists()
                else:
                    ok = True
                if m["do"] != "move":
                    c.sendall((json.dumps({"ok": ok}) + "\n").encode())

    def chrome():
        """The browser's add-on: the video in the tab is at 1:23."""
        s = socket.socket(socket.AF_UNIX)
        s.bind(str(home / "chrome"))
        s.listen(2)
        while True:
            c, _ = s.accept()
            with c:
                c.recv(4096)
                c.sendall(b'{"ok": true, "spot": {"song": "A film", "at": 83, "runs": true}}\n')

    def all_():
        while True:
            threading.Thread(target=one, args=(srv.accept()[0],), daemon=True).start()

    threading.Thread(target=all_, daemon=True).start()
    threading.Thread(target=chrome, daemon=True).start()


def role(what, *more):
    from athena import door

    if what == "desk":
        desktop()
        print("up", flush=True)
        time.sleep(999)
    if what == "door":
        with socket.create_server(("127.0.0.1", door.known()["door"]["port"])) as s:
            print("up", flush=True)
            door.serve(s, bytes.fromhex(door.note()["key"]), None, quiet=999)
    if what == "meet":
        from athena import meet

        meet.serve(
            lambda m: print(json.dumps(m), flush=True),
            sys.stdin,
            where=lambda: ["127.0.0.1"],
            every=0.3,
        )
    if what == "panel":  # the page of Windows and the Mac. With a code it types that one
        from athena import mates, others
        from athena.laptop import connect, phones

        others.first = phones.First()
        page = connect.Connect(where=lambda: ["127.0.0.1"])
        page.begin()
        end, done = time.time() + 20, False
        while time.time() < end and not done:
            new = page.step()
            if "code" in new:
                print(page.letters, flush=True)
                for code in more:
                    page.join(code)
            done = "done" in new or bool(more) and not page.busy and page.says != connect.HELLO
            time.sleep(0.02)
        print(json.dumps(page.says), flush=True)
        page.shut()
    if what == "give":
        from athena import mates

        parts = []
        print(
            "\n"
            + json.dumps(
                [*mates.give(mates.all_()[0], json.loads(more[0]), parts.append), len(parts)]
            ),
            flush=True,
        )
    if what == "hands":  # item, then [shape, x, seconds] one after the other
        from athena import carry, mates

        item, card, phone = json.loads(more[0]), carry.Card(), mates.Nobody()
        # each picture comes 1/30 s after the one before, also on a computer that is busy
        carry.time = clock = Pictures()
        c = carry.Carry(item, {}, 0.5, 0.5, phone, carry.Judge(), card)
        end = None
        for shape, x, secs in json.loads(more[1]):
            for _ in range(int(secs * 30)):
                clock.next()
                if end := c.hand(shape, 0, x, 0.5, 0.3):
                    break
                time.sleep(1 / 30)
            if end:
                break
        print(
            "\n" + json.dumps([end, c.why if hasattr(c, "why") else None, item.get("to")]),
            flush=True,
        )
    if what == "later":
        from athena import later

        later.OFTEN = 0.5
        later.run()
    if what == "wait":
        from athena import later

        later.start = lambda: None
        print(later.put(json.loads(more[0]), {}))


# ---- the two of them

STAND_INS = {
    "xdg-open": 'echo "$1" >> "$HOME/opened"',
    "notify-send": 'echo "$@" >> "$HOME/said"; [ -f "$HOME/answer" ] && read a < "$HOME/answer" && echo "$a"; exit 0',
}


class Copy:
    def __init__(self, test, name):
        self.test, d = test, Path(tempfile.mkdtemp(prefix=f"athena-{name}-"))
        test.addCleanup(shutil.rmtree, d, True)
        self.home, self.on = d, {}
        (d / "bin").mkdir()
        (d / "run").mkdir(mode=0o700)
        (d / ".config/grab-throw").mkdir(parents=True)
        (d / ".config/systemd/user").mkdir(parents=True)
        (d / ".config/systemd/user/athena-door.socket").touch()
        for n, does in STAND_INS.items():
            f = d / "bin" / n
            f.write_text(f"#!/bin/sh\n{does}\n")
            f.chmod(0o755)
        with socket.create_server(("127.0.0.1", 0)) as s:
            self.port = s.getsockname()[1]
        (d / ".config/grab-throw/door.json").write_text(
            json.dumps({"key": os.urandom(32).hex(), "port": self.port})
        )
        (d / ".config/grab-throw/config.json").write_text(json.dumps({"name": name}))
        self.env = {
            "HOME": str(d),
            "PATH": str(d / "bin"),
            "XDG_RUNTIME_DIR": str(d / "run"),
            "XDG_CONFIG_HOME": str(d / ".config"),
            "XDG_DATA_HOME": str(d / ".local/share"),
            "ATHENA_ALONE": "1",
            "LANG": "C.UTF-8",
        }
        self.up("desk")

    def start(self, *a, **k):
        return subprocess.Popen(
            [sys.executable, "-m", "tests.test_mates", *a],
            env={**self.env, "PYTHONPATH": str(ROOT)},
            cwd=self.home,
            text=True,
            stdout=subprocess.PIPE,
            **k,
        )

    def up(self, what):
        p = self.on[what] = self.start(what)
        self.test.addCleanup(self.down, what)
        self.test.assertEqual(p.stdout.readline(), "up\n")

    def down(self, what):
        if p := self.on.pop(what, None):
            p.kill()
            p.wait()
            p.stdout.close()

    def run(self, *a):
        p = self.start(*a, stderr=subprocess.STDOUT)
        out = p.communicate(timeout=60)[0]
        self.out = out
        return out

    def do(self, *a):
        return json.loads(self.run(*a).strip().splitlines()[-1])

    def mates(self, *a):
        p = subprocess.run(
            [sys.executable, str(HERE), "mates.py", *a],
            env=self.env,
            cwd=self.home,
            text=True,
            capture_output=True,
            timeout=60,
        )
        return p.returncode, p.stdout.strip()

    def note(self):
        return json.loads((self.home / ".config/grab-throw/computers.json").read_text())

    def change(self, **m):
        d = self.note()
        d["all"][0].update(m)
        (self.home / ".config/grab-throw/computers.json").write_text(json.dumps(d))

    def lines(self, f):
        p = self.home / f
        return p.read_text().splitlines() if p.exists() else []

    def card(self):
        return [json.loads(l) for l in self.lines("card")]

    def answers(self, what):
        (self.home / "answer").write_text(what + "\n")


class Window:
    """The window with the code, without its picture."""

    def __init__(self, copy):
        self.p = copy.start("meet", stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
        copy.test.addCleanup(self.shut)

    def until(self, t):
        for l in self.p.stdout:
            if (m := json.loads(l))["t"] == t:
                return m
        raise AssertionError(t)

    def shut(self):
        if self.p.stdin.closed:
            return
        self.p.stdin.close()
        self.p.wait(9)
        self.p.stdout.close()


class Cut:
    """A Wi-Fi that ends after so many bytes, once for each number. In the way of the visitor."""

    def __init__(self, test, port, *after):
        self.srv, self.port, self.after, self.met = (
            socket.create_server(("127.0.0.1", 0)),
            port,
            list(after),
            0,
        )
        test.addCleanup(self.srv.close)
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            self.met += 1
            left = [self.after.pop(0) if self.after else 1 << 40]
            try:
                there = socket.create_connection(("127.0.0.1", self.port))
            except OSError:
                c.close()
                continue

            def pipe(a, b, counts):
                try:
                    while part := a.recv(1 << 16):
                        if counts:
                            left[0] -= len(part)
                        if left[0] < 0:
                            break
                        b.sendall(part)
                except OSError:
                    pass
                for s in (a, b):
                    try:
                        s.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass

            threading.Thread(target=pipe, args=(c, there, True), daemon=True).start()
            threading.Thread(target=pipe, args=(there, c, False), daemon=True).start()


LINK = {
    "kind": "page",
    "send": "link",
    "value": "https://example.com/a",
    "label": "A page",
    "title": "A page",
}


class Two(unittest.TestCase):
    def setUp(self):
        self.a, self.b = Copy(self, "Desk"), Copy(self, "Shelf")

    def pair(self, free=True):
        w = Window(self.b)
        code = w.until("code")["type"]
        self.assertEqual(self.a.mates("join", code)[0], 0)
        self.assertEqual(w.until("mate")["name"], "Desk")
        w.shut()
        self.b.up("door")
        if free:
            self.b.mates("always", "Desk")

    def file(self, name="notes.txt", size=3_000_000):
        f = self.a.home / name
        f.write_bytes(os.urandom(size))
        return f

    def files(self, f):
        return {"kind": "file", "send": "files", "value": [str(f)], "label": f.name}

    def there(self):
        d = self.b.home / "Downloads/Athena"
        return (
            sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file())
            if d.exists()
            else []
        )

    # the code

    def test_codes(self):
        w = Window(self.b)
        m = w.until("code")
        self.assertRegex(m["type"], r"^([0-9A-Z]{4}-){5}[0-9A-Z]{4}$")
        wrong = m["type"][:-1] + ("0" if m["type"][-1] != "0" else "1")
        how, said = self.a.mates("join", wrong)
        self.assertEqual(how, 1)
        self.assertIn("isn't the whole code", said)
        self.assertEqual(self.a.mates("join", m["type"].lower().replace("-", " "))[0], 0)
        self.assertEqual(w.until("mate")["name"], "Desk")
        how, said = self.a.mates("join", m["type"])
        self.assertEqual(how, 1)
        self.assertIn("works once", said)  # used up
        a, b = self.a.note()["all"][0], self.b.note()["all"][0]
        self.assertEqual((a["key"], a["name"], a["port"]), (b["key"], "Shelf", self.b.port))
        self.assertNotEqual(
            a["key"], json.loads((self.b.home / ".config/grab-throw/door.json").read_text())["key"]
        )
        self.assertEqual(
            (self.a.home / ".config/grab-throw/computers.json").stat().st_mode & 0o777, 0o600
        )
        w.shut()
        how, said = self.a.mates("join", w and m["type"])
        self.assertIn("can't be reached", said)

    def test_somebody_elses_code(self):
        """The right place and a whole code, but another secret."""
        from athena import mates

        w = Window(self.b)
        t = w.until("code")["type"]
        alone, mates.ALONE = mates.ALONE, True
        self.addCleanup(setattr, mates, "ALONE", alone)
        port = mates.read(t)[1]
        how, said = self.a.mates("join", mates.short("127.0.0.1", port)[0])
        self.assertEqual(how, 1)
        self.assertIn("didn't take", said)
        self.assertEqual(self.a.mates("list")[1], "")

    def test_the_pictures_text_works_too(self):
        import cv2, numpy

        w = Window(self.b)
        text = cv2.QRCodeDetector().detectAndDecode(
            cv2.imdecode(numpy.frombuffer(base64.b64decode(w.until("code")["png"]), numpy.uint8), 1)
        )[0]
        self.assertTrue(text.startswith("ATHENA1 laptop,127.0.0.1 "))
        w2 = Window(self.a)
        w2.until("code")
        w2.p.stdin.write(f"join {text}\n")
        w2.p.stdin.flush()
        self.assertEqual(w2.until("mate")["name"], "Shelf")
        self.assertEqual([c["name"] for c in w2.until("connected")["all"]], ["Shelf"])

    def test_the_window_of_windows_and_mac(self):
        p = self.b.start("panel")
        self.addCleanup(lambda: (p.kill(), p.wait(), p.stdout.close()))
        self.assertEqual(self.a.mates("join", p.stdout.readline().strip())[0], 0)
        self.assertIn("Desk is connected", json.loads(p.stdout.readline()))
        p.wait(9)
        self.b.up("door")
        self.b.mates("always", "Desk")
        self.assertEqual(self.a.do("give", json.dumps(LINK))[0], "opened")

    def test_windows_or_mac_types_the_code(self):
        w = Window(self.b)
        code = w.until("code")["type"]
        self.assertIn("Shelf is connected", self.a.do("panel", code))
        self.assertEqual(w.until("mate")["name"], "Desk")
        self.assertEqual(self.a.note()["all"][0]["key"], self.b.note()["all"][0]["key"])
        self.assertIn("works once", self.a.do("panel", code).replace("Each one works", "works"))

    # throwing

    def test_each_kind(self):
        self.pair()
        self.assertEqual(self.a.do("give", json.dumps(LINK))[:2], ["opened", ""])
        self.assertEqual(self.b.lines("opened"), ["https://example.com/a"])
        self.assertEqual(
            self.a.do(
                "give",
                json.dumps(
                    {
                        **LINK,
                        "value": "https://www.youtube.com/watch?v=abcdefghijk",
                        "tab": {"id": 4, "sock": str(self.a.home / "chrome")},
                    }
                ),
            )[0],
            "opened",
        )
        self.assertRegex(self.b.lines("opened")[-1], r"t=8[0-9]")
        self.assertEqual(
            self.a.do(
                "give",
                json.dumps(
                    {
                        "kind": "copied text",
                        "send": "text",
                        "value": "two words",
                        "label": "two words",
                    }
                ),
            )[0],
            "opened",
        )
        self.assertIn({"do": "copy", "text": "two words"}, self.b.card())
        self.assertEqual(
            self.a.do(
                "give",
                json.dumps(
                    {
                        "kind": "tabs",
                        "send": "tabs",
                        "value": ["https://example.com/1", "https://example.com/2"],
                        "label": "2 tabs",
                    }
                ),
            )[0],
            "opened",
        )
        f = self.file()
        how, why, parts = self.a.do("give", json.dumps(self.files(f)))
        self.assertEqual((how, why), ("opened", ""))
        self.assertGreater(parts, 1)
        self.assertEqual((self.b.home / "Downloads/Athena/notes.txt").read_bytes(), f.read_bytes())
        d = self.a.home / "Trip"
        (d / "in").mkdir(parents=True)
        (d / "one.txt").write_text("1")
        (d / "in/two.txt").write_text("2")
        self.assertEqual(
            self.a.do(
                "give",
                json.dumps({"kind": "folder", "send": "files", "value": [str(d)], "label": "Trip"}),
            )[0],
            "opened",
            self.a.out,
        )
        self.assertTrue({"Trip/one.txt", "Trip/in/two.txt"} <= set(self.there()), self.there())
        self.assertEqual(
            self.a.do(
                "give", json.dumps({"kind": "call", "send": "none", "value": "", "label": "Call"})
            )[:2],
            ["failed", "A call can't go to another computer."],
        )

    def test_asks_first(self):
        self.pair(free=False)
        self.b.answers("no")
        how, why, _ = self.a.do("give", json.dumps(LINK))
        self.assertEqual(
            (how, why, self.b.lines("opened")), ("failed", "Shelf didn't let it in.", [])
        )
        self.assertTrue(any("Desk wants to throw example.com" in l for l in self.b.lines("said")))
        n = len(self.b.lines("said"))
        self.assertEqual(self.a.do("give", json.dumps(LINK))[0], "failed")
        self.assertEqual(len(self.b.lines("said")), n)  # it isn't asked again right away
        self.b.down("door")
        self.b.up("door")
        self.b.answers("always")
        self.assertEqual(self.a.do("give", json.dumps(LINK))[0], "opened")
        self.assertTrue(self.b.note()["all"][0]["free"])

    def test_the_other_way_too(self):
        self.pair()
        self.a.mates("always", "Shelf")
        self.a.up("door")
        self.b.change(port=self.a.port, host="127.0.0.1")
        self.assertEqual(self.b.do("give", json.dumps(LINK))[0], "opened")
        self.assertEqual(self.a.lines("opened"), ["https://example.com/a"])

    def test_a_stranger_and_a_forgotten_one(self):
        self.pair()
        self.b.mates("forget", "Desk")
        how, why, _ = self.a.do("give", json.dumps(LINK))
        self.assertEqual((how, self.b.lines("opened")), ("failed", []))
        self.assertIn("Pair them again", why)

    # the line ends

    def test_lost_in_the_middle(self):
        self.pair()
        f = self.file()
        cut = Cut(self, self.b.port, 900_000)
        self.a.change(port=cut.srv.getsockname()[1])
        how = self.a.do("give", json.dumps(self.files(f)))
        self.assertEqual(how[0], "opened", self.a.out)
        self.assertEqual(
            (cut.met, self.there(), len(self.b.lines("opened"))), (2, ["notes.txt"], 1)
        )
        self.assertEqual((self.b.home / "Downloads/Athena/notes.txt").read_bytes(), f.read_bytes())

    def test_lost_for_good(self):
        self.pair()
        cut = Cut(self, self.b.port, *[900_000] * 99)
        self.a.change(port=cut.srv.getsockname()[1])
        f = self.file()
        how, why, _ = self.a.do("give", json.dumps(self.files(f)))
        self.assertEqual((how, self.there(), self.b.lines("opened")), ("later", [], []))
        self.assertTrue(f.exists())

    # asleep

    def test_asleep_then_lands(self):
        self.pair()
        self.b.down("door")
        how, why, _ = self.a.do("give", json.dumps(LINK))
        self.assertEqual(how, "later")
        self.assertIn("Shelf didn't answer", why)
        id = self.a.note()["all"][0]["id"]
        self.assertIn("True", self.a.run("wait", json.dumps({**LINK, "to": id})))
        p = self.a.start("later", stderr=subprocess.STDOUT)
        self.addCleanup(lambda: (p.kill(), p.wait(), p.stdout.close()))
        time.sleep(1)
        self.assertEqual(self.b.lines("opened"), [])
        (self.b.home / "locked").touch()
        self.b.up("door")
        time.sleep(3)
        self.assertEqual(self.b.lines("opened"), [])  # awake, but nobody could see it
        (self.b.home / "locked").unlink()
        p.wait(20)
        self.assertEqual(self.b.lines("opened"), ["https://example.com/a"])
        self.assertEqual(
            json.loads((self.a.home / ".local/share/athena/waiting.json").read_text()), []
        )

    # by hand

    def test_the_hand_chooses(self):
        self.pair()
        how = self.a.do(
            "hands",
            json.dumps(LINK),
            json.dumps([["fist", 0.5, 1], ["fist", 0.66, 0.4], ["open", 0.66, 4]]),
        )
        self.assertEqual(self.b.lines("opened"), ["https://example.com/a"], self.a.out)
        rows = [m for m in self.a.card() if m["do"] == "names"]
        self.assertEqual((rows[0]["names"], rows[-1]["on"]), (["Stay here", "Shelf"], 1))
        self.assertEqual(self.a.note()["aim"], self.a.note()["all"][0]["id"])

    def test_back_to_staying(self):
        self.pair()
        self.a.do(
            "hands",
            json.dumps(LINK),
            json.dumps([["fist", 0.5, 1], ["fist", 0.3, 0.4], ["open", 0.3, 3]]),
        )
        self.assertEqual(
            (
                self.b.lines("opened"),
                self.a.card()[-1]["do"] in ("back", "sign"),
                self.a.note()["aim"],
            ),
            ([], True, ""),
            self.a.out,
        )

    def test_a_quick_opening_stays(self):
        self.pair()
        # open for 0.2 s counts, and the names come after 0.5 s: 0.3 s of fist would be just at the edge
        self.a.do("hands", json.dumps(LINK), json.dumps([["fist", 0.5, 0.25], ["open", 0.5, 3]]))
        self.assertEqual(
            (self.b.lines("opened"), [m for m in self.a.card() if m["do"] == "names"]), ([], [])
        )

    # afterwards

    def test_recent_and_undo(self):
        self.pair()
        self.assertEqual(self.a.do("give", json.dumps({**LINK, "throw": "ab" * 16}))[0], "opened")
        time.sleep(1.2)
        kept = json.loads(next(self.b.home.rglob("recent.json")).read_text())
        kept = kept["items"]
        self.assertEqual((kept[0]["mate"], kept[0]["way"]), ("Desk", "received"))
        self.assertTrue(any(m["do"] == "undo-offer" for m in self.b.card()))
        s = "import json; from athena import mates; print(json.dumps(mates.undone(%r, mates.all_()[0]['id'])))"
        ask = lambda id: json.loads(
            subprocess.run(
                [sys.executable, "-c", s % id],
                env={**self.a.env, "PYTHONPATH": str(ROOT)},
                text=True,
                capture_output=True,
            ).stdout.splitlines()[-1]
        )
        self.assertFalse(ask("cd" * 16)["ok"])
        self.assertTrue(ask("ab" * 16)["ok"])
        self.assertTrue(any(m["do"] == "undo-press" for m in self.b.card()))
        time.sleep(0.5)
        self.assertFalse(ask("ab" * 16)["ok"])


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in (
        "desk",
        "door",
        "meet",
        "give",
        "hands",
        "later",
        "wait",
        "panel",
    ):
        role(*sys.argv[1:])
    else:
        unittest.main()
