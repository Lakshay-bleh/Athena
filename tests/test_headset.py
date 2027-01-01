"""Calls over Bluetooth. The second half runs PipeWire's real Bluetooth part against a made-up BlueZ
and a made-up phone (fake_bluez.py), on a sound system of its own; only the radio is missing. It is
skipped where those programs are not installed."""

import hashlib, hmac, json, math, os, secrets, shutil, socket, struct, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
from athena import callcard as rules
from athena import carry, door, headset
from tests.test_judge import FakeCard, FakePhone

ADDRESS = "00:11:22:33:44:55"
HERE = Path(__file__).resolve().parent


class Rules(unittest.TestCase):
    def test_note(self):
        wave = lambda f, loud=8000: b"".join(
            struct.pack("<h", int(loud * math.sin(2 * math.pi * f * i / headset.RATE)))
            for i in range(headset.RATE)
        )
        self.assertGreater(headset.share(wave(880), 880), 0.9)
        self.assertLess(headset.share(wave(500), 880), 0.05)
        self.assertEqual(headset.share(wave(880, 3), 880), 0)
        self.assertEqual(headset.share(b"", 880), 0)

    def test_window(self):
        self.assertEqual(
            [rules.clock(s) for s in (0, 61, 3661, -4)], ["0:00", "1:01", "1:01:01", "0:00"]
        )
        self.assertEqual(rules.spot(200, 400, 400, 800, 1080, 2160), (0.5, 0.5))
        self.assertIsNone(rules.spot(5, 400, 800, 800, 1080, 2160))
        self.assertEqual(rules.name_of({"name": "Asha"}, {"label": "WhatsApp"}), "Asha")
        self.assertEqual(rules.name_of({}, {"label": "WhatsApp"}), "WhatsApp")

    def test_how_loud(self):
        wave = lambda loud: b"".join(
            struct.pack("<h", int(loud * math.sin(i / 3))) for i in range(800)
        )
        self.assertEqual((headset.level(b"\0" * 1600), headset.level(wave(40))), (0, 0))
        self.assertGreater(headset.level(wave(3000)), 40)
        self.assertGreater(headset.level(wave(30000)), headset.level(wave(3000)))

    def test_begins_on_the_way(self):
        """The line opens as soon as the hand is at the laptop, only for a call that can move, and
        goes back with the hand."""
        for w, begins in (
            ({"call": True, "app": "com.whatsapp"}, True),
            ({"call": True, "sim": True, "app": "dialer"}, False),
            ({"app": "com.whatsapp"}, False),
            ({"call": True, "app": carry.MEET[0]}, False),
            ({"call": True, "meeting": "https://zoom.us/j/1"}, False),
        ):
            with (
                mock.patch.object(headset, "Early") as early,
                mock.patch.object(headset, "noted", lambda: ADDRESS),
                mock.patch.object(carry.time, "sleep", lambda s: None),
            ):
                c = carry.Bring(FakePhone(), carry.Judge("phone"), FakeCard())
                c.what, c.card_pic = w, "x"
                c.arrive()
                c.arrive()
                self.assertEqual(early.call_count, int(begins), w)
                c.back()
                self.assertEqual(early.return_value.cancel.called, begins)


NEEDS = (
    "pipewire",
    "wireplumber",
    "pipewire-pulse",
    "pactl",
    "pacat",
    "parec",
    "busctl",
    "dbus-daemon",
)
FAKE_CARD = "import sys, time, os\nopen(os.environ['CARD_LOG'], 'a').write('open\\n')\nfor l in sys.stdin.buffer:\n    open(os.environ['CARD_LOG'], 'ab').write(l[:200])\n"


class App(threading.Thread):
    """The Athena app on the phone, as far as a call needs it."""

    def __init__(self, key):
        super().__init__(daemon=True)
        self.key, self.asked, self.srv, self.c, self.on = (
            key,
            [],
            socket.create_server(("127.0.0.1", 0)),
            None,
            True,
        )
        self.start()

    def run(self):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            try:
                self.c = c
                mine = os.urandom(16)
                c.sendall(mine)
                self.box = AESGCM(
                    hmac.new(
                        self.key, b"athena line" + mine + door.exact(c, 16), hashlib.sha256
                    ).digest()
                )
                self.sent = got = 0
                while True:
                    (n,) = struct.unpack(">I", door.exact(c, 4))
                    m = json.loads(
                        self.box.decrypt(struct.pack(">IQ", 0, got), door.exact(c, n), None)[1:]
                    )
                    got += 1
                    self.asked.append(m)
                    if m.get("ask") == "call":
                        self.say(t="call", on=self.on, name="Asha", **{"for": 65000})
                    if m.get("do") == "hangup":
                        self.say(t="call", on=False)
            except Exception:
                c.close()

    def say(self, **m):
        p = self.box.encrypt(struct.pack(">IQ", 1, self.sent), b"\0" + json.dumps(m).encode(), None)
        self.sent += 1
        self.c.sendall(struct.pack(">I", len(p)) + p)


@unittest.skipUnless(
    all(shutil.which(n) for n in NEEDS)
    and Path("/usr/bin/python3").exists()
    and subprocess.run(["/usr/bin/python3", "-c", "import gi"], capture_output=True).returncode
    == 0,
    "needs PipeWire",
)
class Whole(unittest.TestCase):
    """Wireless debugging is off in all of these; there is not even an adb."""

    @classmethod
    def setUpClass(k):
        k.box = tempfile.TemporaryDirectory(prefix="athena-call-", ignore_cleanup_errors=True)
        d = Path(k.box.name)
        k.d = d
        run = d / "run"
        run.mkdir(mode=0o700)
        (d / "bin").mkdir()
        k.all = []
        for a, b in (
            ("bluetooth", 'bluez_monitor.properties["with-logind"] = false\n'),
            (
                "main",
                "alsa_monitor.enabled = false\nv4l2_monitor.enabled = false\nlibcamera_monitor.enabled = false\n",
            ),
        ):
            p = d / f"cfg/wireplumber/{a}.lua.d"
            p.mkdir(parents=True)
            (p / "60-test.lua").write_text(b)
        key = secrets.token_bytes(32)
        k.app = App(key)
        (d / "door.json").write_text(json.dumps({"key": key.hex(), "port": 1}))
        line = d / ".cache/grab-throw/phone-line"
        line.parent.mkdir(parents=True)
        line.with_name("phone-at").write_text("127.0.0.1")
        line.write_text(str(k.app.srv.getsockname()[1]))
        for n, text in (("adb", f"#!/bin/sh\necho x >> {d}/adb-used\nexit 1\n"),):
            (d / "bin" / n).write_text(text)
            (d / "bin" / n).chmod(0o755)
        (d / "card.py").write_text(FAKE_CARD)
        bus = lambda: subprocess.run(
            ["dbus-daemon", "--session", "--fork", "--print-address=1", "--print-pid=1"],
            capture_output=True,
            text=True,
        ).stdout.split()
        (one, p1), (two, p2) = bus(), bus()
        k.buses = p1, p2
        k.env = {
            **{
                n: v
                for n, v in os.environ.items()
                if n not in ("DISPLAY", "WAYLAND_DISPLAY", "PULSE_SERVER")
            },
            "HOME": str(d),
            "XDG_RUNTIME_DIR": str(run),
            "PIPEWIRE_RUNTIME_DIR": str(run),
            "XDG_CONFIG_HOME": str(d / "cfg"),
            "XDG_STATE_HOME": str(d / "state"),
            "DBUS_SESSION_BUS_ADDRESS": one,
            "DBUS_SYSTEM_BUS_ADDRESS": two,
            "ATHENA_DOOR": str(d / "door.json"),
            "ATHENA_HEADSET": str(d / "headset.json"),
            "ATHENA_CALLCARD": str(d / "card.py"),
            "CARD_LOG": str(d / "card.log"),
            "ATHENA_WAKE": "3",
            "PATH": f"{d}/bin:" + os.environ["PATH"],
        }
        k.log = d / "bluez.log"
        k.blue = k.start(
            "/usr/bin/python3",
            str(HERE / "fake_bluez.py"),
            stdin=subprocess.PIPE,
            stdout=open(k.log, "w"),
        )
        k.until(lambda: "READY" in k.log.read_text(), 5)
        k.start("pipewire")
        k.until(lambda: (run / "pipewire-0").exists(), 5)
        k.start("wireplumber")
        k.start("pipewire-pulse")
        k.until(lambda: "RegisterProfile /Profile/HFPHF" in k.log.read_text(), 8)
        k.until(lambda: k.pactl("info"), 5)
        k.pactl("load-module", "module-null-sink", "sink_name=speaker")
        k.pactl("load-module", "module-null-sink", "sink_name=room")
        k.pactl("set-default-sink", "speaker")
        k.pactl("set-default-source", "room.monitor")

    @classmethod
    def tearDownClass(k):
        for p in reversed(k.all):
            p.poll() is None and p.terminate()
        for p in k.all:
            p.wait(5)
        for p in k.buses:
            os.kill(int(p), 15)
        k.app.srv.close()
        k.box.cleanup()

    @classmethod
    def start(k, *a, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL):
        p = subprocess.Popen(a, stdin=stdin, stdout=stdout, stderr=subprocess.DEVNULL, env=k.env)
        k.all.append(p)
        return p

    @classmethod
    def pactl(k, *a):
        return subprocess.run(
            ["pactl", *a], capture_output=True, text=True, env=k.env
        ).stdout.strip()

    @staticmethod
    def until(f, wait=4):
        end = time.time() + wait
        while time.time() < end:
            if f():
                return True
            time.sleep(0.05)
        return False

    def order(self, w):
        self.blue.stdin.write(w.encode() + b"\n")
        self.blue.stdin.flush()

    def setUp(self):
        self.log.write_text("")
        (self.d / "card.log").write_text("")
        (self.d / "headset.json").write_text(json.dumps({"address": ADDRESS}))
        self.app.on = True
        self.app.asked.clear()
        self.voice = []
        (self.d / "adb-used").unlink(missing_ok=True)

    def tearDown(self):
        self.quiet()
        self.assertFalse((self.d / "adb-used").exists(), "adb was used")
        self.assertTrue(
            self.until(lambda: "module-echo-cancel" not in self.pactl("list", "short", "modules"))
        )

    def talks(self, when="AT+BCS=2", wait=6):
        """Where PipeWire would now open the radio's sound: two streams with the same marks as its
        own."""
        self.assertTrue(
            self.until(lambda: when in self.log.read_text(), wait), self.log.read_text()
        )
        mark = f"--property=api.bluez5.address={ADDRESS}"
        self.voice = [
            self.start("pacat", "--playback", "--raw", mark, "--client-name=phone", "/dev/zero"),
            self.start("parec", "--raw", mark, "--client-name=phone"),
        ]

    def quiet(self):
        for p in self.voice:
            p.poll() is None and p.kill()
            p.wait()

    def call(self, cancel=False):
        p = subprocess.Popen(
            [
                sys.executable,
                str(HERE / "headset.py"),
                "keep",
                json.dumps({"app": "com.whatsapp", "label": "WhatsApp"}),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=self.env,
        )
        self.addCleanup(
            lambda: (
                p.poll() is None and p.kill(),
                p.wait(),
                [f.close() for f in (p.stdin, p.stdout, p.stderr) if not f.closed],
            )
        )
        return p

    def go(self, p):
        p.stdin.write("go\n")
        p.stdin.flush()
        return json.loads(p.stdout.readline() or "{}")

    def back(self):
        return self.until(lambda: "DisconnectProfile" in self.log.read_text(), 9)

    def moved(self):
        p = self.call()
        self.talks()
        self.assertEqual(self.go(p), {"here": True})
        return p

    def test_a_call_from_start_to_end(self):
        p = self.moved()
        log = self.log.read_text()
        self.assertIn("ConnectProfile " + headset.GATE, log)
        self.assertNotIn("Device1 Connect\n", log)  # never the whole phone, so no music
        ins, outs = (
            json.loads(self.pactl("-f", "json", "list", "sink-inputs")),
            json.loads(self.pactl("-f", "json", "list", "sinks")),
        )
        there = next(s for s in outs if s["name"] == "athena_out")["index"]
        self.assertTrue(
            self.until(
                lambda: (
                    next(
                        s
                        for s in json.loads(self.pactl("-f", "json", "list", "sink-inputs"))
                        if s["properties"].get("api.bluez5.address") == ADDRESS
                    )["sink"]
                    == there
                )
            ),
            "not through the echo canceller",
        )
        self.assertTrue(self.until(lambda: "Asha" in (self.d / "card.log").read_text()))
        self.app.say(t="call", on=False)
        self.assertTrue(self.back())
        p.wait(6)

    def test_the_window_is_closed(self):
        p = self.moved()
        subprocess.run(["pkill", "-f", str(self.d / "card.py")])
        self.assertTrue(self.back())
        p.wait(6)

    def test_the_program_is_killed(self):
        """Even then the call goes back to the phone."""
        p = self.moved()
        p.kill()
        self.assertTrue(self.back())
        for m in self.pactl("list", "short", "modules").splitlines():
            "module-echo-cancel" in m and self.pactl("unload-module", m.split()[0])
        subprocess.run(["pkill", "-f", str(self.d / "card.py")])

    def test_the_hand_goes_back(self):
        p = self.call()
        self.assertTrue(self.until(lambda: "ConnectProfile" in self.log.read_text()))
        p.stdin.close()
        self.assertTrue(self.back())
        p.wait(6)
        self.assertEqual((self.d / "card.log").read_text(), "")

    def card(self):
        return (self.d / "card.log").read_text()

    def test_the_link_breaks_and_comes_back(self):
        """Bluetooth goes off on the phone in the middle of a call: the window stays, says so, and
        the call is here again when the line is."""
        p = self.moved()
        self.order("off")
        self.order("drop")
        self.quiet()
        self.assertTrue(self.until(lambda: '"away", "why": "line"' in self.card(), 6), self.card())
        self.assertIsNone(p.poll())
        self.assertNotIn('"back"', self.card())
        self.log.write_text("")
        self.order("on")
        self.talks(wait=9)
        self.assertTrue(self.until(lambda: '"back"' in self.card(), 6), self.card())
        self.assertIsNone(p.poll())
        self.app.say(t="call", on=False)
        self.assertTrue(self.back())
        p.wait(6)

    def test_the_phone_takes_the_sound(self):
        """Somebody picks the phone's own loudspeaker there. That is respected: nothing is asked of
        the phone until the button here is pressed, and the window closes with the call."""
        p = self.moved()
        self.log.write_text("")
        self.app.asked.clear()
        self.quiet()
        self.assertTrue(
            self.until(lambda: '"away", "why": "chosen"' in self.card(), 6), self.card()
        )
        time.sleep(1)
        self.assertNotIn(
            "ConnectProfile " + headset.GATE, self.log.read_text().replace("DisconnectProfile", "")
        )
        self.assertNotIn("route", [m.get("do") for m in self.app.asked])
        self.app.say(t="call", on=False)
        self.assertTrue(self.back())
        p.wait(6)

    def test_the_voice_shows(self):
        """The bar in the window moves with the sound that really comes out here."""
        p = self.call()
        self.talks()
        tone = b"".join(
            struct.pack("<h", int(9000 * math.sin(2 * math.pi * 440 * i / 44100))) * 2
            for i in range(44100 * 8)
        )
        self.voice[0].kill()
        a = self.start(
            "pacat",
            "--playback",
            "--raw",
            f"--property=api.bluez5.address={ADDRESS}",
            stdin=subprocess.PIPE,
        )
        self.voice.append(a)
        threading.Thread(target=lambda: self.pour(a, tone), daemon=True).start()
        self.assertEqual(self.go(p), {"here": True})
        loud = lambda: max(
            [
                json.loads(l)["at"]
                for l in self.card().splitlines()
                if '"level"' in l and l.endswith("}")
            ]
            or [0]
        )
        self.assertTrue(self.until(lambda: loud() > 40, 6), loud())
        self.app.say(t="call", on=False)
        p.wait(9)

    @staticmethod
    def pour(p, b):
        try:
            p.stdin.write(b)
        except OSError:
            pass

    def test_a_group_goes_on_in_whatsapp(self):
        """WhatsApp moves a group's call itself, so no Bluetooth sound is waited for; the line goes
        and no window of ours opens."""
        run = self.d / "run/grab-throw"
        run.mkdir(exist_ok=True)
        at = run / "chrome-1.sock"
        srv = socket.socket(socket.AF_UNIX)
        srv.bind(str(at))
        srv.listen()
        heard = []

        def chrome():
            while True:
                try:
                    c, _ = srv.accept()
                except OSError:
                    return
                m = json.loads(c.recv(4096))
                heard.append(m)
                c.sendall(
                    json.dumps(
                        {
                            "ok": True,
                            "state": "asked"
                            if m.get("press")
                            else "here"
                            if len(heard) > 2
                            else "ready",
                        }
                    ).encode()
                )
                c.close()

        threading.Thread(target=chrome, daemon=True).start()
        try:
            p = self.call()
            self.assertTrue(self.until(lambda: heard))
            self.assertEqual(self.go(p), {"here": True})
            p.wait(9)
            self.assertEqual(
                heard[1:],
                [{"do": "join", "name": "Asha", "press": True}, {"do": "join", "name": "Asha"}],
            )
            self.assertEqual(self.card(), "")
            self.assertTrue(self.back())
        finally:
            srv.shutdown(socket.SHUT_RDWR)
            srv.close()
            at.unlink()

    def test_the_app_is_restarted(self):
        """The sound does not need the app, and the window finds it again."""
        p = self.moved()
        self.until(lambda: self.app.asked)
        n = len(self.app.asked)
        self.app.c.shutdown(socket.SHUT_RDWR)
        self.assertTrue(self.until(lambda: len(self.app.asked) > n, 5))
        self.assertIsNone(p.poll())
        self.assertIn("lost", (self.d / "card.log").read_text())
        self.app.say(t="call", on=False)
        p.wait(9)

    def test_the_phone_keeps_the_sound(self):
        """It is asked to pick this laptop in the call's sound menu; when nothing helps, the call
        stays there and the person hears why."""
        p = self.call()
        said = self.go(p)
        self.assertFalse(said["here"])
        self.assertIn("sound menu", said["why"])
        self.assertGreaterEqual([m.get("do") for m in self.app.asked].count("route"), 2)
        self.assertTrue(self.back())
        p.wait(6)

    def test_not_in_reach(self):
        self.order("off")
        p = self.call()
        said = self.go(p)
        self.order("on")
        self.assertFalse(said["here"])
        self.assertIn("Bluetooth", said["why"])
        p.wait(6)

    def test_bluetooth_comes_on_late(self):
        """It was off on the phone. The phone is asked for it, and the same throw still brings the
        call."""
        self.order("off")
        p = self.call()
        self.assertTrue(self.until(lambda: any(m.get("do") == "radio" for m in self.app.asked), 4))
        self.order("on")
        self.talks()
        self.assertEqual(self.go(p), {"here": True})
        self.app.say(t="call", on=False)
        self.assertTrue(self.back())
        p.wait(6)

    def test_forgotten(self):
        (self.d / "headset.json").write_text(json.dumps({"address": "00:11:22:33:44:99"}))
        p = self.call()
        said = self.go(p)
        self.assertIn("once more", said["why"])
        p.wait(6)
        self.assertNotIn("ConnectProfile", self.log.read_text())

    def test_no_call_any_more(self):
        self.app.on = False
        p = self.call()
        said = self.go(p)
        self.assertIn("no call", said["why"])
        self.assertTrue(self.back())
        p.wait(6)

    def test_set_up_once(self):
        """The phone pairs while the app asks for it. Its music is turned down, and the radio is as
        before afterwards."""
        (self.d / "headset.json").unlink()
        self.order("unpair")
        time.sleep(0.3)
        p = subprocess.Popen(
            [
                sys.executable,
                "-c",
                "import json; from athena import headset\nfor m in headset.pair(wait=15): print(json.dumps(m), flush=True)",
            ],
            stdout=subprocess.PIPE,
            text=True,
            env=self.env,
            cwd=HERE,
        )
        hello = json.loads(p.stdout.readline())
        try:
            self.assertEqual((hello["t"], hello["address"]), ("headset", "00:11:22:33:44:77"))
            self.order("pairs")
            rest = [json.loads(l) for l in p.stdout]
            self.assertIn({"t": "code", "code": "004711"}, rest)
            self.assertEqual(rest[-1], {"t": "begun", "ok": True})
            self.assertEqual(json.loads((self.d / "headset.json").read_text())["address"], ADDRESS)
            self.assertTrue(self.until(lambda: "MUSIC refused" in self.log.read_text()))
            self.assertTrue(
                self.until(lambda: "Set Pairable False" in self.log.read_text(), 6),
                self.log.read_text(),
            )
        finally:
            p.wait(9)
            p.stdout.close()
            "PAIR done" in self.log.read_text() or self.order("pairs")

    def test_tried_without_a_call(self):
        """The phone plays a note into the line and hears one from here; no microphone is listened
        to."""
        p = subprocess.Popen(
            [sys.executable, str(HERE / "headset.py"), "test"],
            stdout=subprocess.PIPE,
            text=True,
            env=self.env,
        )
        steps, mark, ear = [], f"--property=api.bluez5.address={ADDRESS}", []
        form = ["--raw", "--format=s16le", f"--rate={headset.RATE}", "--channels=1", mark]
        for l in p.stdout:
            m = json.loads(l)
            steps.append(m)
            if m["t"] == "tone":
                a = self.start("pacat", "--playback", *form, stdin=subprocess.PIPE)
                a.stdin.write(
                    b"".join(
                        struct.pack(
                            "<h", int(8000 * math.sin(2 * math.pi * m["note"] * i / headset.RATE))
                        )
                        for i in range(headset.RATE)
                    )
                )
                b = self.start("parec", *form, "--latency-msec=30", stdout=subprocess.PIPE)
                self.voice = [a, b]
                more = b"".join(
                    struct.pack(
                        "<h", int(8000 * math.sin(2 * math.pi * m["note"] * i / headset.RATE))
                    )
                    for i in range(headset.RATE * 6)
                )
                threading.Thread(target=lambda: a.stdin.write(more), daemon=True).start()
                threading.Thread(
                    target=lambda: ear.append(b.stdout.read(headset.RATE * 2 * 5)), daemon=True
                ).start()
        p.wait(9)
        p.stdout.close()
        self.quiet()
        time.sleep(0.2)
        self.assertEqual([s["state"] for s in steps if s["t"] == "step"], ["ok"] * 3, steps)
        self.assertIn("tried", json.loads((self.d / "headset.json").read_text()))
        part = headset.RATE * 2
        self.assertGreater(
            max(
                headset.share(ear[0][i : i + part], 1250)
                for i in range(0, len(ear[0]) - part, part // 2)
            ),
            0.8,
        )

    def test_tried_after_the_laptop_forgot(self):
        (self.d / "headset.json").unlink()
        out = subprocess.run(
            [sys.executable, str(HERE / "headset.py"), "test"],
            capture_output=True,
            text=True,
            env=self.env,
            timeout=25,
        ).stdout.splitlines()
        self.assertEqual(json.loads(out[0]), {"t": "again"})
        self.assertNotIn("ConnectProfile", self.log.read_text())
        out = subprocess.run(
            [
                sys.executable,
                "-c",
                "import json; from athena import headset\nfor m in headset.pair(True): print(json.dumps(m))",
            ],
            capture_output=True,
            text=True,
            env=self.env,
            cwd=HERE,
            timeout=25,
        ).stdout.splitlines()
        self.assertTrue(json.loads(out[0])["paired"])
        self.assertEqual(json.loads(out[1]), {"t": "begun", "ok": True})
        self.assertEqual(json.loads((self.d / "headset.json").read_text())["address"], ADDRESS)

    def test_tried_when_the_phone_sends_nothing(self):
        out = subprocess.run(
            [sys.executable, str(HERE / "headset.py"), "test"],
            capture_output=True,
            text=True,
            env=self.env,
            timeout=25,
        ).stdout.splitlines()
        self.assertEqual(json.loads(out[-1])["state"], "you")
        self.assertTrue(self.back())


if __name__ == "__main__":
    unittest.main()
