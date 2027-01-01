"""WhatsApp's own button for moving a group's call, pressed in a small stand-in for its page.
Whether WhatsApp shows the button in a real call can only be seen in one."""

import json, shutil, subprocess, unittest
from pathlib import Path

PAGE = """
const later = [];
class E { constructor(text, on) { this.t = text; this.on = on; this.clicks = 0; } getAttribute() { return this.t; } get innerText() { return this.t; } getClientRects() { return this.hidden ? [] : [1]; } click() { this.clicks++; this.on?.(); } querySelectorAll() { return this.inside ?? []; } }
let buttons = [], dialogs = [];
globalThis.document = { querySelectorAll: (q) => q.includes("dialog") ? dialogs : buttons };
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class Join(unittest.TestCase):
    def js(self, body):
        r = subprocess.run(
            [
                "node",
                "-e",
                PAGE
                + (Path(__file__).parents[1] / "chrome-addon/whatsapp.js").read_text()
                + "\n(async () => {"
                + body
                + "})().then((x) => console.log(JSON.stringify(x)))",
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_looks_without_pressing(self):
        self.assertEqual(
            self.js(
                'const b = new E("Join here"); buttons = [new E("Search"), b]; return [await joinHere(false), b.clicks];'
            ),
            ["ready", 0],
        )

    def test_presses_and_confirms(self):
        self.assertEqual(
            self.js(
                'const sure = new E("Join", () => { dialogs = []; buttons = [new E("Leave call")]; }), b = new E("Join voice call on this device", () => { const d = new E(""); d.inside = [new E("Cancel"), sure]; dialogs = [d]; }); buttons = [b];'
                "const first = await joinHere(true); await new Promise((r) => setTimeout(r, 300)); return [first, b.clicks, sure.clicks, await joinHere(false)];"
            ),
            ["asked", 1, 1, "here"],
        )

    def test_leaves_other_buttons_alone(self):
        self.assertEqual(
            self.js(
                'const l = ["Voice call", "Video call", "Join group", "Start call"].map((t) => new E(t)), h = new E("Join here"); h.hidden = true; buttons = [...l, h]; return [await joinHere(true), l.reduce((n, e) => n + e.clicks, h.clicks)];'
            ),
            ["none", 0],
        )

    def test_only_groups(self):
        """A call between two people can't be moved this way, and its chat isn't opened for
        nothing."""
        self.assertEqual(
            self.js(
                'let opened = 0; const chat = (n, server) => ({ formattedTitle: n, id: { server, user: "1" } }), all = [chat("Asha", "c.us"), chat("Family", "g.us")];'
                'globalThis.window = { require: (n) => n === "WAWebCollections" ? { Chat: { getModelsArray: () => all, getActive: () => null } } : n === "WAWebCmd" ? { Cmd: { openChatBottom: async () => { opened++; } } } : null };'
                'return [await whatsapp("Asha", [], true), opened, await whatsapp("Family", [], true), opened, await whatsapp("Nobody", [], true)];'
            ),
            ["one", 0, "open", 1, "none"],
        )


if __name__ == "__main__":
    unittest.main()
