"""Updates, with two small folders in place of GitHub and of Athena. Nothing here reaches the
network or the real installation."""

import hashlib, hmac, io, json, os, socket, struct, subprocess, tempfile, threading, unittest
from pathlib import Path
from unittest import mock
from athena import door, own, update

GRADLE = 'defaultConfig {{ versionCode {}; versionName "{}"; }}\n'


class Update(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        d = Path(box.name).resolve()
        self.hub, self.home, self.said = d / "hub", d / "home", []
        env = {
            "ATHENA_CONFIG": str(d / "config.json"),
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_SYSTEM": "/dev/null",
            "XDG_CURRENT_DESKTOP": "ubuntu:GNOME",
            **{
                f"GIT_{w}_{k}": v
                for w in ("AUTHOR", "COMMITTER")
                for k, v in (("NAME", "A"), ("EMAIL", "a@example.com"))
            },
        }
        self.hub.mkdir()
        for p in (
            mock.patch.dict(os.environ, env),
            mock.patch.multiple(
                update,
                HERE=self.home,
                HOME=self.hub.as_uri(),
                CACHE=d / "cache",
                NOTE=d / "cache/update.json",
                STARTS="import sys, good; sys.exit(good.how)",
                tell=lambda t, **m: self.said.append(own.words(t, **m)),
                quiet=lambda: True,
            ),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.at(self.hub, "init", "-q", "-b", "main")
        (self.hub / "shell-ext").mkdir()
        (self.hub / "phone-app/app").mkdir(parents=True)
        (self.hub / ".gitignore").write_text("installed\n__pycache__/\n")
        self.release("v0.1.0", app=(8, "3.2"))
        self.at(d, "clone", "-q", str(self.hub), str(self.home))

    def at(self, folder, *a):
        return subprocess.run(
            ["git", "-C", str(folder), *a], check=True, capture_output=True, text=True
        ).stdout.strip()

    def release(self, tag, how="0", missing="", app=(9, "3.3")):
        for f, text in (
            ("good.py", f"how = {how}\n"),
            (
                "install.sh",
                f'if [ "$1" = --check ]; then echo "{missing or "Everything is there."}"; else echo {tag} >> installed; fi\n',
            ),
            ("shell-ext/update.sh", "echo add-on >> installed\n"),
            ("phone-app/app/build.gradle", GRADLE.format(*app)),
            ("version", tag),
        ):
            (self.hub / f).write_text(text)
        self.at(self.hub, "add", "-A")
        self.at(self.hub, "commit", "-qm", tag)
        self.at(self.hub, "tag", tag)

    def version(self):
        return (self.home / "version").read_text()

    def look(self, day="2027-01-01", tap=False):
        offered = []
        with (
            mock.patch.object(update, "datetime") as t,
            mock.patch.object(update, "offer", lambda v: (offered.append(v), tap and update.now())),
        ):
            t.date.today().isoformat.return_value = day
            update.look()
        return offered

    def test_once_a_day_and_one_notice(self):
        self.assertEqual(self.look(), [])
        self.release("v0.2.0")
        self.release("v0.10.0")
        self.assertEqual(self.look(), [])
        self.assertEqual(self.look("2027-01-02"), ["v0.10.0"])
        self.assertEqual(self.look("2027-01-03"), [])
        # nothing changes by itself
        self.assertEqual((self.version(), update.read()["new"]), ("v0.1.0", "v0.10.0"))
        self.release("v0.11.0")
        self.assertEqual(self.look("2027-01-04"), ["v0.11.0"])

    def test_switched_off_asks_nobody(self):
        self.release("v0.2.0")
        Path(os.environ["ATHENA_CONFIG"]).write_text('{"updates": false}')
        with mock.patch.object(update, "git") as git:
            self.assertEqual(self.look(), [])
            git.assert_not_called()
        self.assertEqual(update.known(), {})

    def test_one_tap(self):
        self.release("v0.2.0")
        self.assertEqual(self.look(tap=True), ["v0.2.0"])
        self.assertEqual(
            (self.version(), (self.home / "installed").read_text().split(), self.said),
            ("v0.2.0", ["v0.2.0", "add-on"], ["Athena 0.2.0 is in place."]),
        )
        self.assertEqual(self.at(self.home, "symbolic-ref", "--short", "HEAD"), "main")
        self.assertEqual(update.known(), {"app": {"code": 9, "name": "3.3"}})
        self.assertNotIn("new", update.read())
        self.assertTrue(update.back())
        self.assertEqual(self.version(), "v0.1.0")
        self.assertEqual(self.look("2027-01-05"), [], "what you went back from is offered again")

    def test_the_way_back(self):
        """A version that doesn't start is taken out again, and isn't offered a second time."""
        self.release("v0.2.0", how="1")
        self.look(tap=True)
        self.assertEqual(
            (self.version(), self.said),
            ("v0.1.0", ["Athena 0.2.0 didn't start here, so the version before is back."]),
        )
        self.assertEqual(
            (self.home / "installed").read_text().split(), ["v0.2.0", "add-on", "v0.1.0", "add-on"]
        )
        self.assertEqual(self.look("2027-01-02"), [])
        self.release("v0.3.0")
        self.assertEqual(self.look("2027-01-03", tap=True), ["v0.3.0"])
        self.assertEqual(self.version(), "v0.3.0")

    def test_window_helper(self):
        """If it didn't run before either, as before the first login, that is no fault of the new
        version."""
        self.release("v0.2.0", how="3")
        self.assertFalse(update.now())
        self.assertEqual(self.version(), "v0.1.0")
        self.release("v0.3.0", how="3")
        with mock.patch.object(update, "starts", lambda: 3):
            self.assertTrue(update.now())

    def test_needs_a_password(self):
        self.release("v0.2.0", missing="Missing: something")
        self.assertFalse(update.now())
        self.assertEqual(self.version(), "v0.1.0")

    def test_your_own_changes(self):
        """A folder somebody works in is never offered anything and never touched."""
        self.release("v0.2.0")
        mine = self.home / "good.py"
        mine.write_text("how = 0   # mine\n")
        self.assertEqual(self.look(), [])
        self.assertFalse(update.now())
        self.assertIn("mine", mine.read_text())
        self.assertEqual(self.version(), "v0.1.0")
        self.at(self.home, "commit", "-qam", "mine")
        self.assertEqual(self.look("2027-01-02"), [])
        self.assertFalse(update.now())
        self.assertEqual(self.version(), "v0.1.0")  # and nothing is ever merged
        self.at(self.home, "checkout", "-qb", "other", "v0.1.0")
        self.assertFalse(update.now())
        self.assertEqual(
            self.at(self.home, "rev-parse", "HEAD"), self.at(self.home, "rev-parse", "v0.1.0")
        )
        self.assertEqual(
            [s.split(",")[0] for s in self.said],
            [
                "You changed something in Athena's folder",
                "The new version doesn't fit this folder",
                "Athena's folder is on a branch of your own",
            ],
        )

    def test_a_file_in_the_way(self):
        """An untracked file of yours that the new version would write over stops it."""
        (self.hub / "extra.txt").write_text("theirs")
        self.release("v0.2.0")
        (self.home / "extra.txt").write_text("mine")
        self.assertFalse(update.now())
        self.assertEqual(
            ((self.home / "extra.txt").read_text(), self.version()), ("mine", "v0.1.0")
        )

    def test_no_network(self):
        with mock.patch.object(update, "HOME", str(self.hub / "nowhere")):
            self.assertEqual(self.look(), [])
            self.assertFalse(update.now())
        self.assertEqual(self.said, ["The new version couldn't be fetched. Try again later."])
        self.assertEqual(self.version(), "v0.1.0")

    def ask(self, app):
        """The phone's question through the real door."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        key = os.urandom(32)
        a, b = socket.socketpair()
        a.settimeout(5)
        update.app()
        got = []

        def serve():
            try:
                door.visit(b, key, None)
            except OSError:
                pass

        with mock.patch.object(
            update.urllib.request,
            "urlopen",
            lambda r, timeout: (
                self.assertEqual(
                    r.full_url, f"{self.hub.as_uri()}/releases/download/v0.1.0/athena.apk"
                )
                or io.BytesIO(app)
            ),
        ):
            t = threading.Thread(target=serve)
            t.start()
            theirs, mine = door.exact(a, 16), os.urandom(16)
            box = AESGCM(hmac.new(key, b"athena door" + theirs + mine, hashlib.sha256).digest())
            c = box.encrypt(struct.pack(">IQ", 1, 0), b"\0" + b'{"t":"app"}', None)
            a.sendall(mine + struct.pack(">I", len(c)) + c)
            while not got or got[-1] != {"t": "done"}:
                p = box.decrypt(
                    struct.pack(">IQ", 0, len(got)),
                    door.exact(a, struct.unpack(">I", door.exact(a, 4))[0]),
                    None,
                )
                got.append(json.loads(p[1:]) if p[0] == 0 else p)
            t.join(3)
            a.close()
            return got

    def test_app_for_the_phone(self):
        app = b"PK" + os.urandom(600_000)
        got = self.ask(app)
        self.assertEqual(got[0], {"t": "app", "size": len(app)})
        self.assertEqual({p[0] for p in got[1:-1]}, {2})
        self.assertEqual(b"".join(p[1:] for p in got[1:-1]), app)
        self.assertLess(max(map(len, got[1:-1])), 1 << 19)
        with mock.patch.object(update, "fetch") as f:
            self.assertEqual(self.ask(b"")[0]["size"], len(app))
            f.assert_not_called()  # the second time it is there already

    def test_something_else_than_an_app(self):
        self.assertEqual(
            self.ask(b"<html>"),
            [{"t": "no", "why": "The laptop couldn't fetch the app. Is it online?"}, {"t": "done"}],
        )
        self.assertEqual(list(update.CACHE.glob("*.apk")), [])


if __name__ == "__main__":
    unittest.main()
