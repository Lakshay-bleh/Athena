import json, time, unittest
from pathlib import Path
from unittest import mock
import call, direct

LIST = """RootTask id=940 bounds=[0,0][1080,2340] displayId=0 userId=0
 configuration={1.0 winConfig={ mBounds=Rect(0, 0 - 1080, 2340)}}
  taskId=940: com.whatsapp/t.A bounds=[0,0][1080,2340] userId=0 visible=true topActivity=ComponentInfo{com.whatsapp/t.A}

RootTask id=50 bounds=[0,0][1080,2340] displayId=0 userId=0
  taskId=51: com.maps/x.A bounds=[0,0][1080,1100] userId=0 visible=true
  taskId=52: com.notes/x.B bounds=[0,1200][1080,2340] userId=0 visible=true

RootTask id=70 bounds=[0,0][1080,2340] displayId=3 userId=0
  taskId=70: com.elsewhere/x.C bounds=[0,0][1080,2340] userId=0 visible=true
"""
class Direct(unittest.TestCase):
    def test_only_the_thrown_app_closes(self):
        """Never one that shares the screen, is on another screen, or Athena itself."""
        did, gone = [], [False]
        def sh(s, c, t=6):
            if "remove" in c: did.append(c); gone[0] = True
            return LIST.replace("taskId=940", "taskId=1") if gone[0] else LIST
        with mock.patch.object(direct, "sh", sh), mock.patch.object(direct, "serial", lambda wake=False: "x"):
            for app in ("com.maps", "com.elsewhere", "com.gone", direct.APP, "", None, "a; reboot"): self.assertFalse(direct.close(app))
            self.assertEqual(did, []); self.assertTrue(direct.close("com.whatsapp")); self.assertEqual(did, ["am stack remove 940"])
        with mock.patch.object(direct, "serial", lambda wake=False: None): self.assertFalse(direct.close("com.whatsapp"))
    def test_pairing(self):
        """Only a phone that read this very picture is let in."""
        name, word, text = direct.code(); self.assertEqual(text, f"WIFI:T:ADB;S:{name};P:{word};;"); self.assertNotEqual(direct.code()[1], word)
        seen = f"List of discovered mdns services\nathena-other\t_adb-tls-pairing._tcp\t10.0.0.9:4000\n"; self.assertIsNone(direct.waiting(name, seen)); self.assertEqual(direct.waiting(name, seen + f"{name}\t_adb-tls-pairing._tcp.\t10.0.0.7:4001\n"), "10.0.0.7:4001")
    def test_not_allowed_yet(self):
        """The first time the picture code opens and the call stays where it is."""
        with mock.patch.object(direct, "serial", lambda wake=False: None), mock.patch.object(direct, "begin") as begin: good, said = call.move({"app": "com.whatsapp"}); self.assertFalse(good); self.assertIn("picture code", said); begin.assert_called_once()
        with mock.patch.object(direct, "serial") as serial: self.assertFalse(call.move({"app": "dialer", "sim": True})[0]); serial.assert_not_called()
