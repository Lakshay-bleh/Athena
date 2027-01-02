"""Files, links and words both ways over real sockets on this computer. The phone is a stand-in that
follows Post.java; the laptop's half is the real one."""

import contextlib, hashlib, hmac, json, os, random, socket, struct, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
from athena import asone, door, later, parcel, phone, post, recent, where

KEY = "ab" * 32


class Wire:
    """Wire.java. side: 1 for the phone at the laptop's door and on its own line."""

    def __init__(self, s, word, key, first):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        self.s, self.sent, self.got = s, 0, 0
        if first:
            mine = os.urandom(16)
            s.sendall(mine)
            both = mine + door.exact(s, 16)
        else:
            theirs, mine = door.exact(s, 16), os.urandom(16)
            s.sendall(mine)
            both = theirs + mine
        self.box = AESGCM(hmac.new(bytes.fromhex(key), word + both, hashlib.sha256).digest())

    def seal(self, body, kind=0):
        c = self.box.encrypt(
            struct.pack(">IQ", 1, self.sent),
            bytes([kind]) + (body if kind else json.dumps(body).encode()),
            None,
        )
        self.sent += 1
        return struct.pack(">I", len(c)) + c

    def send(self, body, kind=0):
        self.s.sendall(self.seal(body, kind))

    def read(self):
        (n,) = struct.unpack(">I", door.exact(self.s, 4))
        p = self.box.decrypt(struct.pack(">IQ", 0, self.got), door.exact(self.s, n), None)
        self.got += 1
        return p

    def hear(self):
        return json.loads(self.read()[1:])


class Phone:
    """The app's line: takes what the laptop sends. drop: how many bytes until its Wi-Fi goes, each
    number once."""

    def __init__(self, key=KEY, new=True, drop=()):
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.port = self.srv.getsockname()[1]
        (
            self.key,
            self.new,
            self.drop,
            self.files,
            self.list,
            self.asked,
            self.starts,
            self.said,
            self.spoil,
        ) = key, new, list(drop), {}, None, [], [], [], 0
        self.hang, self.no, self.trial, self.back = False, None, True, ""
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            with c:
                try:
                    c.settimeout(5)
                    self.one(c)
                except Exception:
                    pass  # a knock, a stranger, or the Wi-Fi

    def one(self, c):
        w = Wire(c, b"athena line", self.key, True)
        m = w.hear()
        self.asked.append(m)
        if m["ask"] == "awake":
            can = {**({"post": 1} if self.new else {}), **({"trial": 1} if self.trial else {})}
            return w.send({"t": "awake", "ok": False, **can})
        if m["ask"] == "trial":
            return w.send({"t": "trial", "why": self.back})
        if m["ask"] != "post" or not self.new:
            return  # an old app hangs up
        if "link" in m or "text" in m:
            self.said.append(m.get("link") or m.get("text"))
            return w.send({"t": "kept"})
        self.list, got = m, 0
        w.send({"t": "wait"})
        if self.hang:
            return  # the app stumbled and said nothing
        if self.no:
            return w.send({"t": "no", "why": self.no})
        for n, f in enumerate(m["files"]):
            while hashlib.sha256(self.files.get(n, b"")).hexdigest() != self.files.get((n, "sha")):
                have = bytearray(self.files.get(n, b""))
                self.starts.append((n, len(have)))
                w.send({"t": "from", "n": n, "at": len(have)})
                while (p := w.read())[0] == post.DATA:
                    have += p[1:]
                    got += len(p) - 1
                    self.files[n] = bytes(have)
                    if self.drop and got >= self.drop[0]:
                        self.drop.pop(0)
                        raise OSError("Wi-Fi")
                if json.loads(p[1:])["t"] != "end":
                    continue
                sha = json.loads(p[1:])["sha"]
                if self.spoil:
                    self.spoil -= 1
                    self.files.pop(n)
                    continue
                if hashlib.sha256(have).hexdigest() != sha:
                    self.files.pop(n, None)
                    continue
                self.files[n], self.files[(n, "sha")] = bytes(have), sha
        w.send({"t": "kept"})


class Post(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.box = self.dir / "Athena"
        self.told, self.cards, self.open = [], [], True
        (self.dir / "door.json").write_text(json.dumps({"key": KEY, "port": 1}))
        for o, k, v in (
            (parcel, "BOX", self.box),
            (later, "HOME", self.dir / "data"),
            (door, "NOTE", self.dir / "door.json"),
            (door, "LINE", self.dir / "line"),
            (door, "tell", self.tell),
            (asone, "here", lambda ip: None),
            (asone, "say", lambda *a, **k: ""),
            (post, "start", self.told.append),
            (post, "show", lambda *a: None),
            (recent, "received", lambda *a: None),
            (where, "find", lambda *a: "127.0.0.1"),
            (phone, "address", lambda: "127.0.0.1"),
            ("builtins", "print", lambda *a, **k: None),
        ):
            p = mock.patch("builtins.print", v) if o == "builtins" else mock.patch.object(o, k, v)
            p.start()
            self.addCleanup(p.stop)
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.port = self.srv.getsockname()[1]

        def serve():
            with contextlib.suppress(OSError, ValueError):
                door.serve(self.srv, bytes.fromhex(KEY), None)

        t = threading.Thread(target=serve, daemon=True)
        t.start()
        self.addCleanup(lambda: (self.srv.close(), t.join(4)))

    def tell(self, sock, wait, **m):
        self.cards.append(m)
        return mock.Mock(), {"ok": self.open}

    def data(self, n, seed=1):
        return random.Random(seed).randbytes(n)

    # from the phone

    def visit(self, key=KEY):
        s = socket.create_connection(("127.0.0.1", self.port), 5)
        s.settimeout(5)
        self.addCleanup(s.close)
        return Wire(s, b"athena door", key, False)

    def bring(self, files, id_="1" * 32, folder="", cut=None, listed=None, spoil=0):
        """What Post.java does as the sender. cut: hangs up after so many bytes."""
        w = self.visit()
        w.send(
            {
                "t": "post",
                "id": id_,
                "folder": folder,
                "files": listed or [{"name": n, "size": len(b), "in": at} for n, b, at in files],
            }
        )
        self.froms, went = [], 0
        while True:
            m = w.hear()
            if m["t"] in ("kept", "no"):
                return m
            if m["t"] != "from":
                continue
            self.froms.append((m["n"], m["at"]))
            b = files[m["n"]][1]
            for i in range(m["at"], len(b), 100_000):
                w.send(b[i : i + 100_000], post.DATA)
                went += 100_000
                if cut and went >= cut:
                    w.s.close()
                    return None
            w.send({"t": "end", "sha": hashlib.sha256(b).hexdigest() if not spoil else "0" * 64})
            spoil = max(0, spoil - 1)

    def here(self):
        return sorted(str(p.relative_to(self.box)) for p in self.box.rglob("*") if p.is_file())

    def test_a_big_file_goes_on_where_it_stopped(self):
        b = self.data(9_000_000)
        self.assertIsNone(self.bring([("film.mp4", b, "")], cut=4_000_000))
        time.sleep(0.2)
        self.assertTrue(
            all(f.startswith(".on-its-way-") for f in self.here()), "half a file has a real name"
        )
        self.assertEqual(self.bring([("film.mp4", b, "")]), {"t": "kept"})
        self.assertGreater(self.froms[0][1], 1_000_000)
        self.assertEqual(self.here(), ["film.mp4"])
        self.assertEqual((self.box / "film.mp4").read_bytes(), b)
        self.assertEqual((self.box / "film.mp4").stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.bring([("film.mp4", b, "")]), {"t": "kept"})
        self.assertEqual(self.froms, [])
        self.assertEqual(len(self.told), 1, "told twice")

    def test_never_over_another_file(self):
        self.box.mkdir()
        (self.box / "a.txt").write_bytes(b"mine")
        self.bring([("a.txt", b"new!", "")])
        self.assertEqual(
            ((self.box / "a.txt").read_bytes(), (self.box / "a (2).txt").read_bytes()),
            (b"mine", b"new!"),
        )
        self.bring([("a.txt", b"new!", "")], id_="2" * 32)
        self.assertEqual(self.here(), ["a (2).txt", "a.txt"])  # the very same one stays one

    def test_folders_and_several(self):
        self.box.mkdir()
        (self.box / "Trip").mkdir()
        (self.box / "Trip/keep").write_text("mine")
        self.assertEqual(
            self.bring(
                [("a", b"1", "x/y"), ("a", b"2", ""), ("a", b"3", ""), ("empty", b"", "")],
                folder="Trip",
            )["t"],
            "kept",
        )
        self.assertEqual(
            self.here(),
            ["Trip (2)/a", "Trip (2)/a (2)", "Trip (2)/empty", "Trip (2)/x/y/a", "Trip/keep"],
        )
        self.bring([("a", b"1", ""), ("b", b"2", "")], id_="2" * 32)
        self.assertRegex(" ".join(self.here()), r"2 files [^/]+/a")

    def test_damaged_on_the_way(self):
        self.assertEqual(self.bring([("a", b"abc", "")], spoil=1), {"t": "kept"})
        self.assertEqual(self.froms, [(0, 0), (0, 0)])
        m = self.bring([("b", b"abc", "")], id_="2" * 32, spoil=9)
        self.assertEqual(m["t"], "no")
        self.assertIn("changed on the way", m["why"])
        self.assertEqual(self.here(), ["a"])

    def test_names_lead_nowhere(self):
        self.assertEqual(
            self.bring(
                [("../../x", b"1", ""), ("/etc/passwd", b"2", "a//./b"), (".bashrc", b"3", "")],
                folder="../../up",
            )["t"],
            "kept",
        )
        self.assertEqual(
            sorted(p.name for p in self.dir.iterdir()), ["Athena", "data", "door.json"]
        )
        self.assertEqual(self.here(), ["_.._up/_.._x", "_.._up/a/b/_etc_passwd", "_.._up/bashrc"])
        for bad in (
            [{"name": "a", "size": 1, "in": "../.."}],
            [{"name": "a", "size": -1}],
            [{"name": "a", "size": True}],
            [{"name": "a", "size": "9"}],
            [{"name": "a", "size": 1 << 50}],
            ["a"],
            [],
            "a",
            [{"name": "a", "size": 1}] * 1001,
        ):
            self.assertEqual(self.bring([], id_="3" * 32, listed=bad or [None])["t"], "no", bad)
        for bad in ("", "../" * 8, "A" * 32, None, 7):
            self.assertEqual(
                self.bring([], id_=bad, listed=[{"name": "a", "size": 1}])["t"], "no", bad
            )

    def test_more_than_it_said(self):
        w = self.visit()
        w.send({"t": "post", "id": "1" * 32, "files": [{"name": "a", "size": 3}]})
        while w.hear()["t"] != "from":
            pass
        w.send(b"abcd", post.DATA)
        self.assertEqual(w.hear()["t"], "no")
        self.assertFalse((self.box / "a").exists())

    def test_other_files_under_the_same_number(self):
        self.bring([("a", self.data(900_000), "")], cut=300_000)
        time.sleep(0.2)
        self.assertIn("not the files", self.bring([("b", b"1", "")])["why"])

    def test_without_the_key(self):
        """Nothing is said to a stranger, and nothing comes of it. Neither does a visit that
        somebody recorded and plays again."""
        w = self.visit("cd" * 32)
        w.send({"t": "post", "id": "1" * 32, "link": "https://example.org"})
        with self.assertRaises(OSError):
            w.hear()
        s = socket.create_connection(("127.0.0.1", self.port), 5)
        s.settimeout(5)
        self.addCleanup(s.close)
        theirs, mine = door.exact(s, 16), os.urandom(16)
        w = Wire.__new__(Wire)
        w.s, w.sent, w.got = s, 0, 0
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        w.box = AESGCM(
            hmac.new(bytes.fromhex(KEY), b"athena door" + theirs + mine, hashlib.sha256).digest()
        )
        tape = mine + w.seal({"t": "post", "id": "2" * 32, "link": "https://example.org/once"})
        s.sendall(tape)
        self.assertEqual(w.hear(), {"t": "kept"})
        again = socket.create_connection(("127.0.0.1", self.port), 5)
        again.settimeout(5)
        self.addCleanup(again.close)
        door.exact(again, 16)
        again.sendall(tape)
        self.assertEqual(again.recv(9), b"")
        self.assertEqual(self.told, [["xdg-open", "https://example.org/once"]])

    def test_an_oversized_message(self):
        s = socket.create_connection(("127.0.0.1", self.port), 5)
        s.settimeout(5)
        self.addCleanup(s.close)
        door.exact(s, 16)
        s.sendall(b"x" * 16 + struct.pack(">I", 1 << 30))
        self.assertEqual(s.recv(9), b"")

    def word(self, id_="1" * 32, **m):
        w = self.visit()
        w.send({"t": "post", "id": id_, **m})
        return w.hear()

    def test_links(self):
        self.assertEqual(self.word(link="https://example.org/a?b=1"), {"t": "kept"})
        self.word(link="https://example.org/a?b=1")
        self.assertEqual(self.told, [["xdg-open", "https://example.org/a?b=1"]])
        for bad in (
            "file:///etc/passwd",
            "javascript:1",
            "-e x",
            "https://a b",
            "https://a\nb",
            "https://" + "a" * 9000,
            7,
            None,
        ):
            self.assertEqual(self.word(id_="2" * 32, link=bad)["t"], "no", bad)
        self.open = False
        self.assertEqual(
            self.word(id_="3" * 32, link="https://example.org")["why"], "Unlock the laptop first."
        )
        self.assertEqual(len(self.told), 1)

    def test_words(self):
        self.assertEqual(self.word(text="milk\neggs"), {"t": "kept"})
        self.assertEqual(self.cards[-1], {"do": "copy", "text": "milk\neggs"})
        self.assertEqual(self.told, [])
        for bad in ("", "  ", 7, "x" * 300_001):
            self.assertEqual(self.word(id_="2" * 32, text=bad)["t"], "no")
        self.open = False
        self.assertEqual(self.word(id_="3" * 32, text="a")["t"], "no")

    def test_a_received_file_is_only_shown(self):
        self.bring([("run.sh", b"#!/bin/sh", "")])
        end = time.monotonic() + 5
        while not self.told and time.monotonic() < end:
            time.sleep(0.01)  # the phone hears first
        self.assertEqual(self.told[0][3:], ["--told", str(self.box / "run.sh"), "1"])
        self.assertFalse(os.access(self.box / "run.sh", os.X_OK))
        self.told.clear()
        with mock.patch.object(asone, "say", lambda *a, **k: "Show"):
            post.main(["--told", str(self.box / "run.sh"), "1"])
        self.assertEqual(self.told, [["xdg-open", str(self.box)]])

    def test_half_things_go_after_some_days(self):
        self.box.mkdir()
        old, new, other = (
            self.box / n
            for n in (".on-its-way-" + "1" * 32, ".on-its-way-" + "2" * 32, ".on-its-way-mine")
        )
        for d in (old, new, other):
            d.mkdir()
        for d in (old, other):
            os.utime(d, (1, 1))
        post.tidy(self.box)
        self.assertEqual([d.exists() for d in (old, new, other)], [False, True, True])

    # to the phone

    def phone(self, **k):
        p = Phone(**k)
        self.addCleanup(p.srv.close)
        door.LINE.write_text(str(p.port))
        return p

    def file(self, name, b):
        f = self.dir / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b)
        return str(f)

    def test_to_the_phone_with_a_broken_line(self):
        b = self.data(8_000_000)
        p = self.phone(drop=[3_000_000, 2_000_000])
        seen = []
        folder, files = post.spread([self.file("film.mp4", b)])
        self.assertIsNone(post.go({}, files, folder, seen.append))
        self.assertEqual(p.files[0], b)
        self.assertEqual(len(p.starts), 3)
        self.assertGreater(p.starts[1][1], 2_900_000)
        self.assertGreater(p.starts[2][1], p.starts[1][1])
        self.assertEqual(seen[-1], 1)
        self.assertTrue(door.note()["post"])

    def test_it_answers_and_hangs_up(self):
        """Nobody is sent to look at the Wi-Fi when the phone was there all the time."""
        p = self.phone()
        p.hang, began = True, time.monotonic()
        said = post.go({}, [(self.file("a", b"1"), "a", "")])
        self.assertIn("answered, but", said)
        self.assertLess(time.monotonic() - began, 10)
        p.hang, p.no = False, "The phone is full."
        self.assertEqual(post.go({}, [(self.file("a", b"1"), "a", "")]), "The phone is full.")

    def test_check_and_fix_really_sends(self):
        p = self.phone()
        self.assertEqual(post.trial()[0], True)
        self.assertTrue(p.list["trial"])
        self.assertIn(b"Athena", p.files[0])
        p.back = "The laptop's disk is full."
        good, said = post.trial()
        self.assertFalse(good)
        self.assertIn("disk is full", said)
        p.no = "The phone is full."
        good, said = post.trial()
        self.assertFalse(good)
        self.assertIn("phone is full", said)
        p.trial = False
        self.assertIn("Update Athena", post.trial()[1])
        p.srv.close()
        with mock.patch.object(post, "there", lambda patience=0: (None, None)):
            self.assertIsNone(post.trial())

    def test_a_trial_from_the_phone_leaves_nothing(self):
        said = []
        b = b"Athena looks"
        heard = iter(
            [
                b"\2" + b,
                b"\0" + json.dumps({"t": "end", "sha": hashlib.sha256(b).hexdigest()}).encode(),
            ]
        )
        post.arrive(
            {
                "t": "post",
                "id": "7" * 32,
                "trial": True,
                "files": [{"name": "Athena test.txt", "size": len(b), "in": ""}],
            },
            lambda: next(heard),
            said.append,
        )
        self.assertEqual(said[-1], {"t": "kept"})
        self.assertEqual((self.here(), self.told), ([], []))

    def test_a_folder_to_the_phone(self):
        for n in ("Trip/a.txt", "Trip/day/b.txt"):
            self.file(n, n.encode())
        p = self.phone()
        p.spoil = 1
        folder, files = post.spread([str(self.dir / "Trip")])
        self.assertIsNone(post.go({}, files, folder))
        self.assertEqual(
            (p.list["folder"], [(f["name"], f["in"]) for f in p.list["files"]], p.files[1]),
            ("Trip", [("a.txt", ""), ("b.txt", "day")], b"Trip/day/b.txt"),
        )

    def test_links_and_words_to_the_phone(self):
        p = self.phone()
        self.assertIsNone(post.go({"link": "https://example.org"}))
        self.assertIsNone(post.go({"text": "milk"}))
        self.assertEqual(p.said, ["https://example.org", "milk"])

    def test_an_app_that_is_too_old(self):
        p = self.phone(new=False)
        self.assertIn("Update Athena", post.go({"text": "milk"}))
        self.assertEqual([a["ask"] for a in p.asked], ["awake"])

    def test_the_wrong_key_and_nobody(self):
        """Never "arrived" when it didn't."""
        p = self.phone(key="cd" * 32)
        with mock.patch.object(post.there, "__defaults__", (0.2,)):
            self.assertIn("didn't answer", post.go({"text": "milk"}, patience=0.5))
            p.srv.close()
            self.assertIn(
                "didn't answer", post.go({}, [(self.file("a", b"1"), "a", "")], patience=0.5)
            )
        self.assertEqual(p.said, [])

    def test_a_file_that_changes_or_goes(self):
        self.phone()
        f = self.file("a", b"1234")
        real = os.path.getsize
        sizes = iter([4, 3])
        with mock.patch.object(
            post.os.path, "getsize", lambda p: next(sizes) if str(p) == f else real(p)
        ):
            self.assertIn("changed", post.go({}, [(f, "a", "")]))
        self.assertIn("not there any more", post.go({}, [(str(self.dir / "none"), "none", "")]))


if __name__ == "__main__":
    unittest.main()
