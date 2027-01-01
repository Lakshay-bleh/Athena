import unittest
from unittest import mock
from athena import box, door


class Box(unittest.TestCase):
    ON = {"focused", "editable", "showing"}

    def test_which_boxes_count(self):
        self.assertTrue(box.good("text", self.ON, "Message", False, False))
        self.assertTrue(box.good("entry", self.ON | {"multi-line"}, "", True, True))
        # a browser's own
        self.assertFalse(box.good("entry", self.ON, "Address and search bar", False, True))
        for role, states, name in (
            ("password text", self.ON, ""),
            ("terminal", self.ON, ""),
            ("text", self.ON - {"editable"}, ""),
            ("text", self.ON - {"focused"}, ""),
            ("text", self.ON | {"read-only"}, ""),
            ("text", self.ON, "Confirm password"),
            ("entry", self.ON, "CVV"),
            ("entry", self.ON, "One-time code"),
            ("push button", self.ON, ""),
        ):
            self.assertFalse(box.good(role, states, name, True, True), (role, name))
        self.assertTrue(box.good("text", self.ON, "Shipping", False, False))

    def put(self, text, looks, front=None, paste=True):
        front = front or {
            "ok": True,
            "pid": 7,
            "title": "Notes",
            "wm_class": "org.gnome.Notes",
            "id": 3,
        }
        did = []

        def tell(sock, wait, **m):
            did.append(m)
            return None, front if m["do"] == "front" else {"ok": paste}

        with (
            mock.patch.object(door, "tell", tell),
            mock.patch.object(box, "asked", side_effect=looks) as asked,
            mock.patch.object(box.time, "sleep"),
        ):
            how = box.Typing(text).into()
        return how, [m for m in did if m["do"] == "paste"]

    def test_into(self):
        one, many = {"many": False, "count": 4}, {"many": True, "count": 4}
        self.assertEqual(
            self.put("milk", [one, one, {"many": False, "count": 8}]),
            (True, [{"do": "paste", "id": 3}]),
        )
        self.assertEqual(self.put("milk\neggs", [one, one]), (False, []))
        self.assertTrue(self.put("milk\neggs", [many, many, {"many": True, "count": 9}])[0])
        self.assertEqual(self.put("milk", [None]), (False, []))
        # it was clicked away meanwhile
        self.assertEqual(self.put("milk", [one, None]), (False, []))
        self.assertFalse(self.put("milk", [one, one], paste=False)[0])
        self.assertFalse(self.put("milk", [one] * 12)[0])  # nothing came in, so it says "copied"

    def test_never_there(self):
        for f in (
            {"title": "Passwords", "wm_class": "org.gnome.seahorse.Application"},
            {"title": "a.py - x - Visual Studio Code", "wm_class": "code"},
        ):
            self.assertEqual(
                self.put("milk", [], {"ok": True, "pid": 7, "id": 3, **f}), (False, [])
            )
        self.assertEqual(self.put("x" * 30000, []), (False, []))


if __name__ == "__main__":
    unittest.main()
