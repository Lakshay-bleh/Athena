import base64, hashlib, http.client, json, os, shutil, socket, struct, subprocess, tempfile, threading, time, unittest, urllib.error, urllib.request
from pathlib import Path
from unittest import mock
from athena import bring, carry, door, iphone, meet, parcel

NODE = shutil.which("node")
SCREEN = """
const {readFileSync} = require('fs'), dir = process.argv[2], base = process.argv[3], hash = process.argv[4];
const kept = {}; globalThis.localStorage = {getItem: k => kept[k] ?? null, setItem: (k, v) => { kept[k] = v; }, removeItem: k => { delete kept[k]; }};
class El { constructor(t) { this.tag = t; this.children = []; this.textContent = ''; this.value = ''; this.files = []; } append(...c) { for (const x of c) { x.up = this; this.children.push(x); } } prepend(c) { c.up = this; this.children.unshift(c); } remove() { this.up.children = this.up.children.filter(c => c !== this); } select() {} setSelectionRange() {} }
const by = new Proxy({}, {get: (o, k) => o[k] ??= new El(k)}); globalThis.document = {hidden: false, body: new El('body'), getElementById: i => by[i], createElement: t => new El(t), addEventListener() {}, execCommand: () => true};
globalThis.location = {hash, origin: base}; const went = []; globalThis.history = {replaceState: (a, b, u) => went.push(u)};
Object.defineProperty(globalThis, 'navigator', {value: {userAgent: 'iPhone', maxTouchPoints: 5}});
const blobs = []; URL.createObjectURL = b => { blobs.push(b); return 'blob:' + blobs.length; }; const real = fetch; globalThis.fetch = (p, o) => real(base + p, o);
for (const f of ['seal.js', 'line.js', 'page.js']) (0, eval)(readFileSync(dir + '/' + f, 'utf8'));
globalThis.page = {by, kept, went, blobs, El, out: x => require('fs').writeSync(1, JSON.stringify(x) + '\\n'), till: async f => { for (let i = 0; i < 400 && !f(); i++) await new Promise(r => setTimeout(r, 25)); if (!f()) throw new Error('never: ' + f + ' ' + by.say?.textContent + by.why?.textContent); }};
"""


class Home(unittest.TestCase):
    """The real server on this computer only, with files of its own."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.opened, self.unlocked = [], True

        def show(found, what, shot):
            self.opened.append(found)
            return True, False

        def tell(sock, wait, **m):
            a, b = socket.socketpair()
            b.close()
            self.asked.append(m)
            return a, {"ok": self.unlocked}

        self.asked = []
        for o, k, v in (
            (iphone, "NOTE", self.dir / "iphone.json"),
            (iphone, "HOME", self.dir / "box"),
            (iphone, "CODES", self.dir / "codes"),
            (iphone, "SEEN", self.dir / "seen"),
            (parcel, "BOX", self.dir / "Athena"),
            (iphone, "near", lambda ip: True),
            (iphone, "ours", lambda h: h.startswith("127.0.0.1")),
            (bring, "show", show),
            (door, "tell", tell),
            (iphone.asone, "say", lambda *a, **k: ""),
            (iphone.pick, "RUN", self.dir / "run"),
            (iphone.Page, "WAIT", 0.3),
        ):
            p = mock.patch.object(o, k, v)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch("athena.recent.received")
        p.start()
        self.addCleanup(p.stop)
        self.srv = iphone.Server(socket.create_server(("127.0.0.1", 0)))
        self.port = self.srv.server_address[1]
        self.at = f"http://127.0.0.1:{self.port}"
        threading.Thread(
            target=self.srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        ).start()
        self.addCleanup(lambda: (self.srv.shutdown(), self.srv.server_close()))

    def ask(self, path, body=None, **head):
        r = urllib.request.Request(
            self.at + path,
            body if body is None or isinstance(body, bytes) else json.dumps(body).encode(),
            head,
        )
        try:
            with urllib.request.urlopen(r, timeout=10) as a:
                return a.status, a.read(), a.headers
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read(), e.headers

    def pair(self, code, name="iPhone"):
        n = os.urandom(16)
        key = iphone.mac(code.encode(), b"athena page pair", n)
        s, b, _ = self.ask(
            "/pair",
            {
                "n": n.hex(),
                "box": base64.b64encode(
                    iphone.box(key).encrypt(
                        iphone.nonce(1, 0), json.dumps({"name": name}).encode(), None
                    )
                ).decode(),
            },
        )
        return (
            json.loads(
                iphone.box(key).decrypt(
                    iphone.nonce(0, 0), base64.b64decode(json.loads(b)["box"]), None
                )
            )
            if s == 200
            else None
        )


class Talk:
    """The page's side, in Python."""

    def __init__(self, home, me):
        self.home, mine = home, os.urandom(16)
        s, b, _ = home.ask("/hello", {"id": me["id"], "n": mine.hex()})
        assert s == 200, s
        a = json.loads(b)
        self.s, self.box, self.n = (
            bytes.fromhex(a["s"]),
            iphone.box(
                iphone.mac(bytes.fromhex(me["key"]), b"athena page", mine, bytes.fromhex(a["n"]))
            ),
            0,
        )

    def raw(self, m, n=None):
        n = self.n if n is None else n
        self.n = max(self.n, n + 1)
        p = b"\2" + m if isinstance(m, bytes) else b"\0" + json.dumps(m).encode()
        return self.s + struct.pack(">Q", n) + self.box.encrypt(iphone.nonce(1, n), p, None), n

    def __call__(self, m):
        b, n = self.raw(m)
        s, a, _ = self.home.ask("/talk", b)
        if s != 200:
            return s
        a = self.box.decrypt(iphone.nonce(0, n), a, None)
        return a[1:] if a[0] == 2 else json.loads(a[1:])


class Codes(Home):
    def test_a_code_is_good_for_one_device(self):
        c = iphone.code()
        self.assertRegex(c, "^[A-HJ-NP-Z2-9]{20}$")
        me = self.pair(c)
        self.assertRegex(me["key"], "^[0-9a-f]{64}$")
        self.assertIsNone(self.pair(c))
        self.assertEqual([d["name"] for d in iphone.devices().values()], ["iPhone"])
        for f in (iphone.NOTE,):
            self.assertEqual(f.stat().st_mode & 0o777, 0o600)

    def test_no_guessing(self):
        """After ten wrong tries the code itself is worth nothing any more."""
        c = iphone.code()
        for _ in range(iphone.TRIES):
            self.assertIsNone(self.pair("A" * 20))
        self.assertIsNone(self.pair(c))
        self.assertEqual(iphone.devices(), {})

    def test_an_old_code(self):
        c = iphone.code()
        with mock.patch.object(iphone.time, "time", lambda t=time.time(): t + iphone.LASTS + 1):
            self.assertIsNone(self.pair(c))

    def test_moving_to_the_home_screen(self):
        """The new place takes over from the old one, which is outside then."""
        me = self.pair(iphone.code())
        t = Talk(self, me)
        c = t({"t": "move"})["code"]
        new = self.pair(c)
        self.assertEqual(list(iphone.devices()), [new["id"]])
        self.assertEqual(t({"t": "next", "wait": 0}), 401)
        self.assertEqual(self.ask("/hello", {"id": me["id"], "n": "0" * 32})[0], 403)


class Door(Home):
    def test_only_these_files(self):
        for p in iphone.FILES:
            self.assertEqual(self.ask(p)[0], 200, p)
        s, b, h = self.ask("/")
        self.assertIn("default-src 'none'", h["Content-Security-Policy"])
        self.assertEqual(h["Cache-Control"], "no-store")
        for p in (
            "/iphone.py",
            "/../iphone.py",
            "/%2e%2e/iphone.py",
            "/files",
            "/talk",
            "/index.html",
            "//etc/passwd",
        ):
            self.assertEqual(self.ask(p)[0], 404, p)
        for p in ("/other", "/"):
            self.assertEqual(self.ask(p, {"a": 1})[0], 404)
        self.assertEqual(self.ask("/pair", b"x" * 9000)[0], 413)
        self.assertEqual(self.ask("/pair", b"{oops")[0], 400)
        self.assertEqual(self.ask("/hello", b"[]")[0], 400)

    def test_strangers_hear_nothing(self):
        for o, v in (("near", lambda ip: False), ("ours", lambda h: False)):
            with (
                mock.patch.object(iphone, o, v),
                self.assertRaises((OSError, http.client.HTTPException)),
            ):
                self.ask("/")
        with self.assertRaises((OSError, http.client.HTTPException)):
            self.ask("/pair", {"n": ""}, Origin="http://elsewhere.example")
        self.assertEqual(self.ask("/pair", {"n": ""}, Origin=self.at)[0], 403)

    def test_every_message_counts_once(self):
        me = self.pair(iphone.code())
        t = Talk(self, me)
        b, _ = t.raw({"t": "text", "text": "hello"})
        self.assertEqual(self.ask("/talk", b)[0], 200)
        self.assertEqual(self.ask("/talk", b)[0], 400)
        self.assertEqual(sum(m["do"] == "copy" for m in self.asked), 1)
        b, _ = t.raw({"t": "text", "text": "changed"})
        self.assertEqual(self.ask("/talk", b[:-1] + bytes([b[-1] ^ 1]))[0], 400)
        self.assertEqual(sum(m["do"] == "copy" for m in self.asked), 1)
        self.assertEqual(self.ask("/talk", os.urandom(80))[0], 401)
        for n in range(5, 900):
            t.n = n
            self.srv.page.sessions[t.s.hex()].read(n, t.raw({})[0][16:])
        s = self.srv.page.sessions[t.s.hex()]
        self.assertLess(len(s.used), 600)
        with self.assertRaises(ValueError):
            s.read(6, t.raw({}, 6)[0][16:])


class Things(Home):
    def setUp(self):
        super().setUp()
        self.me = self.pair(iphone.code())
        self.talk = Talk(self, self.me)

    def test_from_the_laptop(self):
        f = self.dir / "My plan.pdf"
        f.write_bytes(os.urandom(iphone.PIECE + 77))
        ids = iphone.put(
            [{"kind": "file", "path": str(f)}, {"kind": "link", "url": "https://example.org/a"}],
            "A page",
        )
        a = self.talk({"t": "next", "have": []})["items"]
        self.assertEqual([i["kind"] for i in a], ["file", "link"])
        self.assertNotIn("path", a[0])
        self.assertEqual((a[0]["name"], a[0]["type"]), ("My plan.pdf", "application/pdf"))
        self.assertEqual(
            self.talk({"t": "piece", "id": ids[0], "n": 0})
            + self.talk({"t": "piece", "id": ids[0], "n": 1}),
            f.read_bytes(),
        )
        self.assertIs(iphone.got(ids[0]), False)
        self.talk({"t": "got", "id": ids[0]})
        self.assertIs(iphone.got(ids[0]), True)
        # a page that was reloaded gets it again
        self.assertEqual(len(self.talk({"t": "next", "have": [], "wait": 0})["items"]), 2)
        other = Talk(self, self.pair(iphone.code(), "iPad"))
        self.assertEqual(other({"t": "next", "wait": 0})["items"], [])
        self.assertFalse(other({"t": "piece", "id": ids[0], "n": 0})["ok"])
        other({"t": "gone", "id": ids[0]})
        self.assertIsNotNone(iphone.got(ids[0]))
        self.talk({"t": "gone", "id": ids[0]})
        self.assertIsNone(iphone.got(ids[0]))
        self.assertTrue(f.exists())  # the person's own file stays
        self.assertFalse(self.talk({"t": "piece", "id": "../../x", "n": 0})["ok"])

    def test_a_thrown_picture_is_copied_and_cleared(self):
        self.dir.joinpath("run").mkdir()
        f = self.dir / "run/shot.png"
        f.write_bytes(b"x")
        (i,) = iphone.put([{"kind": "file", "path": str(f)}])
        f.unlink()
        self.talk({"t": "next", "wait": 0})
        self.assertEqual(self.talk({"t": "piece", "id": i, "n": 0}), b"x")
        self.talk({"t": "gone", "id": i})
        self.assertEqual(list((iphone.HOME / "files").iterdir()), [])

    def send(self, b, name="IMG 1.jpg", size=None, **more):
        up = self.talk({"t": "begin", "name": name, "size": len(b) if size is None else size})["up"]
        said = [
            self.talk(up.encode() + struct.pack(">I", n) + b[at : at + iphone.PIECE])
            for n, at in enumerate(range(0, len(b), iphone.PIECE))
        ]
        return said, self.talk({"t": "end", "up": up, **more})

    def test_files_to_the_laptop(self):
        b = os.urandom(iphone.PIECE * 2 + 5)
        said, end = self.send(b, "../../IMG 1.jpg")
        self.assertTrue(end["ok"])
        (f,) = parcel.BOX.iterdir()
        self.assertEqual(
            (f.read_bytes(), f.parent, self.opened), (b, parcel.BOX, [("file", str(f))])
        )
        self.send(b"two")
        self.assertEqual(f.read_bytes(), b)
        self.assertEqual(len(list(parcel.BOX.iterdir())), 2)  # nothing is replaced
        self.opened.clear()
        self.send(b"a", "a.jpg", more=True, many=True)
        self.assertEqual(self.opened, [])
        self.send(b"b", "b.jpg", many=True)
        self.assertEqual(self.opened, [("file", str(parcel.BOX))])
        self.assertTrue(self.send(b"", "empty.txt")[1]["ok"])

    def test_not_all_of_it(self):
        """Half a file, or more than it said, leaves nothing behind."""
        self.assertFalse(self.send(b"abc", size=9)[1]["ok"])
        said, end = self.send(b"abcdef", size=3)
        self.assertFalse(said[0]["ok"] or end["ok"])
        self.assertEqual(list(parcel.BOX.iterdir()), [])
        up = self.talk({"t": "begin", "name": "x", "size": 2})["up"].encode()
        self.assertFalse(self.talk(up + struct.pack(">I", 1) + b"b")["ok"])
        self.assertTrue(self.talk(up + struct.pack(">I", 0) + b"a")["ok"])
        self.assertTrue(self.talk(up + struct.pack(">I", 0) + b"a")["ok"])
        # said twice, kept once
        self.assertEqual(self.srv.page.sessions[self.talk.s.hex()].up[up.decode()][0].size, 1)

    def test_links_and_text(self):
        self.assertTrue(self.talk({"t": "text", "text": " https://example.org/x "})["ok"])
        self.assertEqual(self.opened, [("page", "https://example.org/x")])
        self.talk({"t": "text", "text": "javascript:alert(1)"})
        self.assertEqual((len(self.opened), self.asked[-1]["do"]), (1, "copy"))
        self.assertFalse(self.talk({"t": "text", "text": "  "})["ok"])
        self.unlocked = False
        self.assertIn("locked", self.talk({"t": "text", "text": "https://example.org/y"})["why"])
        self.assertEqual(len(self.opened), 1)

    def test_a_shortcut(self):
        a = self.talk({"t": "shortcut"})
        self.assertNotEqual(a["key"], self.me["key"])

        def share(name, b, key=a["key"], number=None):
            n = number or self.ask("/number")[1].decode()
            d = base64.b64encode(b).decode()
            w = {
                "id": a["id"],
                "number": n,
                "name": name,
                "data": d,
                "sign": hashlib.sha256("\n".join((key, n, name, d, key)).encode())
                .hexdigest()
                .upper(),
            }
            return self.ask("/share", w), w

        (s, said, _), w = share("IMG.jpg", b"\xff\xd8photo")
        self.assertEqual(s, 200)
        self.assertIn("laptop", said.decode())
        self.assertEqual((parcel.BOX / "IMG.jpg").read_bytes(), b"\xff\xd8photo")
        share("IMG_2", b"\0\0\0\x18ftypheic\xff\xff")
        self.assertTrue((parcel.BOX / "IMG_2.heic").exists())
        self.assertEqual(self.ask("/share", w)[0], 403)
        self.assertEqual(share("a.jpg", b"x", "0" * 64)[0][0], 403)
        self.assertEqual(share("a.jpg", b"x", number="1" * 32)[0][0], 403)
        n = self.ask("/number")[1].decode()
        # a new number needs a new signature
        self.assertEqual(self.ask("/share", {**w, "number": n})[0], 403)
        self.assertEqual(share("example.org.txt", b"https://example.org/z")[0][0], 200)
        self.assertEqual(self.opened[-1], ("page", "https://example.org/z"))


class Throw(Home):
    def carry(self, item, takes=True):
        from tests.test_judge import FakeCard

        me = self.pair(iphone.code())
        stop = threading.Event()

        def page():
            t = Talk(self, me)
            have = []
            while not stop.is_set():
                for i in t({"t": "next", "have": have, "wait": 0.1})["items"]:
                    have.append(i["id"])
                    self.came.append(i)
                    takes and t({"t": "got", "id": i["id"]})

        self.came = []
        th = threading.Thread(target=page, daemon=True)
        th.start()
        self.addCleanup(lambda: (stop.set(), th.join(3)))
        with (
            mock.patch.object(iphone.Line, "TAKES", 0.6),
            mock.patch.object(carry.pick, "chrome_ask", lambda *a, **k: {}),
            mock.patch.object(carry, "wrapped"),
            mock.patch.object(carry.Held, "way"),
        ):
            line = iphone.Line()
            line.start()
            c = carry.Carry(item, {}, 0.5, 0.5, line, carry.Judge(), FakeCard())
            c.side = "right"
            return c.by_itself()

    def test_a_link_lands_and_stays_until_it_is_opened(self):
        self.assertEqual(
            self.carry(
                {"kind": "file", "send": "files", "value": [__file__], "label": "x", "stay": True}
            ),
            "opened",
        )
        self.assertEqual(self.came[0]["name"], "test_iphone.py")

    def test_nobody_took_it(self):
        self.assertIn(
            "didn't take it",
            self.carry({"kind": "file", "send": "files", "value": [__file__], "stay": True}, False),
        )
        self.assertEqual(json.loads((iphone.HOME / "waiting.json").read_text()), {})

    def test_what_cannot_go(self):
        for item in (
            {"kind": "call", "send": "link", "value": "athena:call/x"},
            {"kind": "notebook", "send": "link", "value": "athena:notes/x"},
            {"kind": "app", "send": "app", "value": "x"},
        ):
            all_, why = iphone.things(item)
            self.assertEqual(all_, [])
            self.assertIn("iPhone", why)
        self.assertIn(
            "screen",
            (l := iphone.Line(), l.start(), l.event(), l.say(t="grab"), l.event())[-1]["why"],
        )

    def test_whether_a_page_is_open(self):
        self.assertFalse(iphone.here())
        Talk(self, self.pair(iphone.code()))({"t": "next", "wait": 0})
        self.assertTrue(iphone.here())


class Network(unittest.TestCase):
    def test_only_the_home_network(self):
        nets = [
            {"ifname": "wlan0", "addr_info": [{"local": "192.168.7.5", "prefixlen": 24}]},
            {"ifname": "docker0", "addr_info": [{"local": "172.17.0.1", "prefixlen": 16}]},
            {"ifname": "wwan0", "addr_info": [{"local": "93.184.1.1", "prefixlen": 24}]},
        ]
        with mock.patch.object(iphone.asone, "run", lambda *a: json.dumps(nets)):
            n = iphone.Near()
            for ip, good in (
                ("192.168.7.9", True),
                ("::ffff:192.168.7.9", True),
                ("192.168.8.9", False),
                ("172.17.0.2", False),
                ("93.184.1.9", False),
                ("fe80::1", False),
                ("x", False),
            ):
                self.assertEqual(n(ip), good, ip)

    def test_only_our_name(self):
        with mock.patch.object(iphone.socket, "gethostname", lambda: "Desk"):
            for h, good in (
                ("desk.local:80", True),
                ("DESK.local", True),
                ("192.168.1.4:80", True),
                ("evil.example:80", False),
                ("93.184.1.1", False),
                ("", False),
                ("desk.local.evil.example", False),
                ("999.1.1.1", False),
            ):
                self.assertEqual(iphone.ours(h), good, h)


@unittest.skipUnless(NODE, "needs node")
class Script(Home):
    """The page's own script, in node, with a stand-in for the browser's window. No browser has been
    started for this, and no iPhone."""

    def play(self, code, hash_=""):
        f = self.dir / "play.js"
        f.write_text(
            # every browser has this; Node only since version 19, and Ubuntu 24.04 brings 18
            "globalThis.crypto ??= require('crypto').webcrypto;\n"
            + SCREEN
            + "(async () => { const {by, kept, went, blobs, El, out, till} = page;\n"
            + code
            + "\nprocess.exit(0); })().catch(e => { console.error(e); process.exit(1); });"
        )
        r = subprocess.run(
            [NODE, str(f), str(iphone.data("iphone")), self.at, hash_],
            capture_output=True,
            text=True,
            timeout=40,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        return [json.loads(l) for l in r.stdout.splitlines()]

    def test_the_seal(self):
        """Against the library that the laptop uses."""
        cases = [
            (os.urandom(32), n, os.urandom(size))
            for n, size in enumerate((0, 1, 15, 16, 17, 63, 64, 65, 255, 1000, 70001))
        ] + [(b"\xff" * 32, 2**40, b"\xff" * 500)]
        out = self.play(
            "const S = Seal; for (const [k, n, m] of "
            + json.dumps([[k.hex(), n, m.hex()] for k, n, m in cases])
            + ") { const c = S.seal(S.bytes(k), 1, n, S.bytes(m)); let bad = false; const x = c.slice(); x[x.length - 1] ^= 1; try { S.open(S.bytes(k), 1, n, x); } catch (e) { bad = true; } out([S.hex(c), S.hex(S.open(S.bytes(k), 1, n, c)), bad, S.hex(S.hmac(S.bytes(k), S.bytes(m)))]); }"
        )
        for (k, n, m), (sealed, back, bad, sign) in zip(cases, out, strict=True):
            self.assertEqual(
                (sealed, back, bad, sign),
                (
                    iphone.box(k).encrypt(iphone.nonce(1, n), m, None).hex(),
                    m.hex(),
                    True,
                    iphone.mac(k, m).hex(),
                ),
            )

    def test_scan_receive_and_send(self):
        self.dir.joinpath("a.pdf").write_bytes(b"%PDF" + os.urandom(iphone.PIECE))
        self.dir.joinpath("a.html").write_text("<script>1</script>")
        ids = iphone.put(
            [
                {"kind": "link", "url": "https://example.org/p", "name": "Bees"},
                {"kind": "link", "url": "javascript:alert(1)"},
                {"kind": "text", "text": "<b>hi</b>"},
                {"kind": "file", "path": str(self.dir / "a.pdf")},
                {"kind": "file", "path": str(self.dir / "a.html")},
            ]
        )
        big = "const all = (e, t) => [...(e.tag === t ? [e] : []), ...e.children.flatMap(c => all(c, t))];"
        out = self.play(
            big
            + """
            await till(() => by.came && by.came.children.length === 5 && all(by.came, 'progress').length === 0 && all(by.came, 'button').length === 6);
            out({went, me: !!JSON.parse(kept.athena).key, links: all(by.came, 'a').map(a => [a.textContent, a.href, a.download || '']), types: blobs.map(b => [b.type, b.size]), text: all(by.came, 'p').map(p => p.textContent).includes('<b>hi</b>')});
            const bees = by.came.children.find(c => c.children[0].textContent === 'Bees'); all(bees, 'button')[0].onclick();
            by.words.value = 'https://example.org/back'; const f = new File([new Uint8Array(600000).fill(7)], 'IMG 9.jpg'); by.files.files = [f]; await by.throw.onclick(); out(by.said.textContent);
            await by.shortcut.onclick(); await by.move.onclick(); out([by.key.textContent.length, went.at(-1), by.moving.textContent]);""",
            "#" + iphone.code(),
        )
        self.assertEqual(out[0]["went"][0], "/")
        self.assertTrue(out[0]["me"] and out[0]["text"])
        links = out[0]["links"]
        self.assertIn(["Open", "https://example.org/p", ""], links)
        self.assertFalse([l for l in links if l[1].startswith("javascript")])
        self.assertEqual(
            sorted(out[0]["types"]),
            [["application/octet-stream", 18], ["application/pdf", iphone.PIECE + 4]],
        )
        self.assertEqual(
            [l[0] for l in links if l[2] == "a.html" or l[2] == "a.pdf"], ["Save", "Save"]
        )
        # a page from outside is saved, never opened inside this one
        self.assertEqual(sum(l[0] == "Open" for l in links), 2)
        self.assertIn("on the laptop", out[1])
        self.assertEqual((parcel.BOX / "IMG 9.jpg").read_bytes(), b"\7" * 600000)
        self.assertIn(("page", "https://example.org/back"), self.opened)
        self.assertEqual(out[2][0], 64)
        self.assertRegex(out[2][1], "^/#[A-Z2-9]{20}$")
        self.assertIs(iphone.got(ids[2]), True)
        self.assertIsNone(iphone.got(ids[0]))

    def test_a_wrong_code(self):
        self.assertIn(
            "doesn’t work",
            self.play(
                "await till(() => by.why && by.why.textContent.includes('any more')); out([by.why.textContent, by.meet.hidden, kept]);",
                "#" + "A" * 20,
            )[0][0],
        )

    def test_the_laptop_started_again(self):
        """Its memory of open pages is gone, the key isn't: the page makes a new line by itself."""
        out = self.play(
            "await Athena.Line.prototype.pair.call(globalThis.l = new Athena.Line(localStorage, fetch), '"
            + iphone.code()
            + "', 'x'); await l.next([]); l.now.id = l.now.id.map(() => 9); out(await l.ask({t: 'text', text: 'hello'}));"
        )
        self.assertTrue(out[0]["ok"])


class Together(unittest.TestCase):
    """The phone, other computers and the page beside each other: who gets a throw."""

    def line(self, ip=None, page=False, mates=(), phone=False, **more):
        from athena import throw

        with (
            mock.patch.object(throw.phone, "address", return_value=ip),
            mock.patch.object(iphone, "here", return_value=page),
            mock.patch.object(throw.mates, "all_", return_value=list(mates)),
            mock.patch.object(throw.mates, "phone_there", return_value=phone),
            mock.patch.object(carry, "Phone", return_value="phone"),
        ):
            return throw.line_to(**more)

    def test_who_gets_it(self):
        pc = {"id": "a" * 16, "name": "Desk"}
        self.assertEqual(self.line(ip="10.0.0.2", page=True, mates=[pc]), "phone")
        self.assertIsInstance(self.line(page=True), iphone.Line)
        self.assertIsInstance(self.line(page=True, mates=[pc]), iphone.Line)
        self.assertIsNone(self.line(mates=[pc]))
        self.assertEqual(self.line(mates=[pc], phone=True), "phone")
        self.assertEqual(self.line(), "phone")

    def test_only_linux_has_the_page(self):
        with mock.patch("sys.platform", "win32"):
            self.assertEqual(self.line(page=True, phone=True), "phone")

    def test_the_port_closes_without_a_device(self):
        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.object(door, "UNITS", Path(d)),
            mock.patch.object(iphone.subprocess, "run") as run,
        ):
            for u in iphone.UNITS:
                (Path(d) / u).touch()
            with mock.patch.object(iphone, "devices", return_value={"a": {}}):
                iphone.rest()
            run.assert_not_called()
            self.assertEqual(len(list(Path(d).iterdir())), 2)
            with mock.patch.object(iphone, "devices", return_value={}):
                iphone.rest()
            self.assertIn(
                ["systemctl", "--user", "disable", "-q", "--now", "athena-iphone.socket"],
                [c.args[0] for c in run.call_args_list],
            )
            self.assertEqual(list(Path(d).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
