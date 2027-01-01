"""KDE Connect is only the way for a phone app from before Athena had its own, and all of it lives
in one file."""

import hashlib, hmac, json, os, re, socket, struct, subprocess, tempfile, threading, unittest
from pathlib import Path
from unittest import mock
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from athena import HERE, ROOT, carry, door, old_way, post, throw

# this; what was; the names of apps
KNOWN = {
    "athena/old_way.py",  # the fallback itself
    "athena/pick.py",
    "tests/test_recent.py",  # leave its players alone: they are the phone's own videos
    "tests/test_old_way.py",
    "CHANGELOG.md",
    # these explain the way for older phone apps
    "docs/how-it-works.md",
    "docs/guide/code-tour.md",
    "docs/guide/protocol.md",
    "docs/guide/faq.md",
    "phone-app/app/src/main/assets/apps.json",
}


class OnePlace(unittest.TestCase):
    def test_nothing_else_needs_it(self):
        files = [
            f
            for f in ROOT.rglob("*")
            if f.suffix in (".py", ".js", ".sh", ".md", ".java", ".xml", ".json", ".yml")
            and not {".git", ".venv", "node_modules", "build"} & set(f.relative_to(ROOT).parts)
        ]
        self.assertGreater(len(files), 100)
        # the phone's half has its own test and its own branch
        self.assertEqual(
            [
                str(f.relative_to(ROOT))
                for f in files
                if str(f.relative_to(ROOT)) not in KNOWN
                and "phone-app" not in f.parts
                and re.search("kde.?connect", f.read_text(errors="ignore"), re.I)
            ],
            [],
        )


class Fallback(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.ran = []
        self.note = Path(d.name) / "door.json"
        self.note.write_text(json.dumps({"key": "ab" * 32, "port": 1}))
        for o, k, v in (
            (door, "NOTE", self.note),
            (old_way.own, "PHONE", "id1"),
            (old_way.shutil, "which", lambda n: "/usr/bin/" + n),
            (old_way.subprocess, "run", self.ask),
            (old_way.sys, "argv", ["throw.py"]),
        ):
            p = mock.patch.object(o, k, v)
            p.start()
            self.addCleanup(p.stop)

    def ask(self, cmd, **k):
        self.ran.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "id1\n", "")

    def test_only_until_the_app_says_it_can(self):
        self.assertTrue(old_way.may())
        door.keep(post=True)
        self.assertFalse(old_way.may())
        old_way.ping("GT1")
        self.assertFalse(old_way.deliver("link", "https://example.org"))
        self.assertIsNone(old_way.link())
        self.assertEqual(self.ran, [])

    def test_a_link_for_an_old_app(self):
        with mock.patch.object(post, "there", lambda: ("10.0.0.2", False)):
            self.assertTrue(throw.deliver({"send": "link", "value": "https://example.org"}))
        self.assertEqual(
            self.ran, [["kdeconnect-cli", "-d", "id1", "--share", "https://example.org"]]
        )
        self.assertTrue(old_way.linked())

    def test_a_file_for_an_old_app(self):
        with (
            mock.patch.object(post, "there", lambda: ("10.0.0.2", False)),
            mock.patch.object(old_way, "send", return_value=True) as send,
            mock.patch.object(old_way.subprocess, "Popen") as follows,
        ):
            self.assertTrue(throw.deliver({"send": "files", "value": ["/a.pdf"]}))
        send.assert_called_once_with("id1", ["/a.pdf"])
        self.assertEqual(follows.call_args[0][0][1:], [str(HERE), "old_way.py", "id1", "/a.pdf"])

    def test_an_old_app_says_what_it_is(self):
        """A real line on this computer: the app from before answers "awake" without the new word,
        so the old way stays; after its update it goes."""
        key, says, srv = (
            bytes.fromhex("ab" * 32),
            {"t": "awake", "ok": True},
            socket.create_server(("127.0.0.1", 0)),
        )
        self.addCleanup(srv.close)

        def app():
            while True:
                try:
                    c, _ = srv.accept()
                except OSError:
                    return
                with c:
                    mine = os.urandom(16)
                    c.sendall(mine)
                    box = AESGCM(
                        hmac.new(
                            key, b"athena line" + mine + door.exact(c, 16), hashlib.sha256
                        ).digest()
                    )
                    (n,) = struct.unpack(">I", door.exact(c, 4))
                    asks = json.loads(
                        box.decrypt(struct.pack(">IQ", 0, 0), door.exact(c, n), None)[1:]
                    )
                    self.assertEqual(asks["ask"], "awake")
                    a = box.encrypt(
                        struct.pack(">IQ", 1, 0), b"\0" + json.dumps(says).encode(), None
                    )
                    c.sendall(struct.pack(">I", len(a)) + a)

        threading.Thread(target=app, daemon=True).start()
        with (
            mock.patch.object(post, "port", lambda: srv.getsockname()[1]),
            mock.patch("athena.phone.address", lambda: "127.0.0.1"),
        ):
            self.assertEqual(post.there(), ("127.0.0.1", False))
            self.assertTrue(throw.deliver({"send": "text", "value": "milk"}))
            self.assertEqual(self.ran, [["kdeconnect-cli", "-d", "id1", "--share-text", "milk"]])
            self.assertIn("Update Athena", post.go({"text": "milk"}, patience=1))
            says["post"] = 1
            self.assertEqual(post.there(), ("127.0.0.1", True))
            self.assertFalse(old_way.may())

    def test_its_list_still_gets_an_answer(self):
        from athena import asone

        self.assertIs(asone.visit({"t": "linked"})["linked"], True)

    def test_a_new_app_never_needs_it(self):
        with (
            mock.patch.object(post, "there", lambda: ("10.0.0.2", True)),
            mock.patch.object(post, "go", lambda what, **k: None) as go,
        ):
            self.assertTrue(throw.deliver({"send": "text", "value": "milk"}))
        self.assertEqual(self.ran, [])

    def test_never_in_a_test(self):
        with mock.patch.object(old_way.sys, "argv", ["/usr/lib/python3/unittest/__main__.py"]):
            self.assertFalse(old_way.may())


class LeftAlone(unittest.TestCase):
    def test_never_stopped_or_started(self):
        """It belongs to its person."""
        said = (HERE / "old_way.py").read_text()
        self.assertNotRegex(said, r"pkill|killall|os\.kill|systemctl|--pair|--unpair")


class Calling(unittest.TestCase):
    """The call for a throw goes on until the phone hears it, wherever it is by now."""

    def test_again_and_somewhere_else(self):
        from athena import where

        calls, old = [], mock.Mock()

        def ring(ip, text, heard, *a):
            calls.append((ip, text))
            if len(calls) < 3:
                return None
            heard()
            return "up"

        with (
            mock.patch.object(door, "ring", ring),
            mock.patch.object(where, "find", lambda *a: "127.0.0.2"),
            mock.patch.object(old_way, "ping", old),
            mock.patch.object(carry, "my_address", lambda peer: peer),
            mock.patch.object(carry.time, "sleep", lambda s: None),
        ):
            p = carry.Phone("", "127.0.0.1")
            p.invite(p.call)
        self.assertEqual([c[0] for c in calls], ["127.0.0.1", "127.0.0.2", "127.0.0.2"])
        self.assertIn("127.0.0.2", calls[-1][1])
        self.assertEqual(p.srv.getsockname()[0], "127.0.0.2")
        old.assert_called_once()
        p.srv.close()


if __name__ == "__main__":
    unittest.main()
