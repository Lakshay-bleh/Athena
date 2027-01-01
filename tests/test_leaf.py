import os, shutil, subprocess, tempfile, unittest
from pathlib import Path
from unittest import mock

import cv2, numpy as np
from athena import bring, leaf, pick

LINES = [
    "threads share memory",
    "a lock has one owner",
    "queues pass the work on",
    "the pool reuses workers",
    "futures hold a result",
    "races come and go",
    "atomic steps never split",
    "monitors guard a state",
    "deadlock needs a circle",
    "sleep keeps the lock",
    "wait gives it back",
    "notify wakes one of them",
    "daemons end with the rest",
    "barriers meet and go on",
    "volatile is seen at once",
]


@unittest.skipUnless(
    shutil.which("pdftoppm") and shutil.which("ps2pdf"), "needs poppler and ghostscript"
)
class Leaf(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        d = Path(cls.dir.name)
        cls.pdf = str(d / "notes.pdf")
        rnd = np.random.default_rng(3)
        ps = "%!PS\n"
        for n in range(5):  # every page with the same head, as lecture notes have
            ps += "/Helvetica findfont 14 scalefont setfont 60 740 moveto (Lecture notes in Java, unit three) show /Helvetica findfont 17 scalefont setfont\n"
            for k in range(26):
                ps += f"60 {700 - 24 * k} moveto ({n * 31 + k} {LINES[rnd.integers(15)]}, {LINES[rnd.integers(15)]}) show\n"
            ps += "showpage\n"
        (d / "n.ps").write_text(ps)
        subprocess.run(["ps2pdf", str(d / "n.ps"), cls.pdf], check=True)
        subprocess.run(["pdftoppm", "-r", "150", "-png", cls.pdf, str(d / "p")], check=True)
        cls.pages = [cv2.imread(str(f)) for f in sorted(d.glob("p*.png"))]

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def screen(self, n, zoom=1.0, down=0.1, dark=False):
        """A phone that shows page n, with grey around it and the next page below."""
        w = int(720 * zoom)
        s = np.full((1560, 720, 3), 200, np.uint8)
        y = 140 - int(down * 900 * zoom)
        for p in self.pages[n - 1 : n + 1]:
            p = cv2.resize(p, (w, w * p.shape[0] // p.shape[1]), interpolation=cv2.INTER_AREA)
            x = (720 - w) // 2
            a, b = max(0, -x), max(0, x)
            part = p[:, a : a + 720]
            top, end = max(0, y), min(1560, y + len(p))
            s[top:end, b : b + part.shape[1]] = part[top - y : end - y]
            y += len(p) + 16
        s[:140] = 255
        f = Path(self.dir.name) / "s.jpg"
        cv2.imwrite(str(f), 255 - s if dark else s)
        return f

    def test_the_page_on_the_screen(self):
        for n, zoom, down, dark in (
            (1, 1, 0, False),
            (3, 0.9, 0.1, False),
            (4, 1.8, 0.3, False),
            (2, 1, 0.2, True),
        ):
            with self.subTest(page=n, zoom=zoom, dark=dark):
                self.assertEqual(leaf.page(self.pdf, self.screen(n, zoom, down, dark), 60), n)

    def test_no_guess(self):
        blank = Path(self.dir.name) / "blank.jpg"
        cv2.imwrite(str(blank), np.full((1560, 720), 255, np.uint8))
        self.assertEqual(leaf.page(self.pdf, blank, 60), 0)
        self.assertEqual(leaf.page(self.pdf, "/nowhere.jpg"), 0)
        self.assertEqual(leaf.page(str(blank), self.screen(1)), 0)

    def test_what_the_viewer_says_comes_first(self):
        with mock.patch.object(leaf, "page", return_value=7) as look:
            self.assertEqual(bring.leafed("/x/a.pdf", "/s.jpg", 3), 3)
            self.assertEqual(bring.leafed("/x/a.docx", "/s.jpg"), 0)
            look.assert_not_called()
            self.assertEqual(bring.leafed("/x/a.pdf", "/s.jpg"), 7)
            i = pick.page({"url": "file://" + self.pdf, "title": "notes.pdf"}, (), "/s.jpg")
            self.assertEqual(i["page"], 7)


@unittest.skipUnless(
    all(map(shutil.which, ("pdftoppm", "pdftotext", "ps2pdf"))), "needs poppler and ghostscript"
)
class ThickBook(unittest.TestCase):
    """A made-up book of 320 pages, two of them the same. Drawing them all would take half a minute;
    a throw waits two and a half seconds."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        d = Path(cls.dir.name)
        cls.pdf = str(d / "book.pdf")
        rnd = np.random.default_rng(5)
        some = ["".join(rnd.choice(list("aeinorstlmcdu"), rnd.integers(3, 11))) for _ in range(900)]
        ps = "%!PS\n/Times-Roman findfont 11 scalefont setfont\n"
        cls.text = {}
        for n in range(1, 321):
            cls.text[n] = (
                cls.text[200]
                if n == 300
                else [" ".join(some[i] for i in rnd.integers(0, 900, 12)) for _ in range(46)]
            )
            ps += (
                "60 765 moveto (A made-up handbook) show\n"
                + "".join(
                    f"60 {735 - 14 * k} moveto ({l}) show\n" for k, l in enumerate(cls.text[n])
                )
                + "showpage\n"
            )
        (d / "b.ps").write_text(ps)
        subprocess.run(["ps2pdf", str(d / "b.ps"), cls.pdf], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def screen(self, n, dark=False):
        d = Path(self.dir.name)
        subprocess.run(
            [
                "pdftoppm",
                "-r",
                "130",
                "-f",
                str(n),
                "-l",
                str(n),
                "-singlefile",
                "-png",
                self.pdf,
                str(d / "p"),
            ],
            check=True,
        )
        p = cv2.imread(str(d / "p.png"))
        s = np.full((1560, 720, 3), 200, np.uint8)
        p = cv2.resize(p, (720, 720 * p.shape[0] // p.shape[1]), interpolation=cv2.INTER_AREA)
        s[150 : 150 + len(p)] = p
        f = d / "s.png"
        cv2.imwrite(str(f), 255 - s if dark else s)
        return f

    def test_without_reading(self):
        """Only the lengths of the words are looked at, and no page is drawn."""
        with mock.patch.object(leaf, "agree", side_effect=AssertionError("drawn")):
            for n, dark in ((3, False), (160, True), (319, False)):
                self.assertEqual(leaf.page(self.pdf, self.screen(n, dark), 20), n)

    def test_the_words_come_first(self):
        text = "\n".join(self.text[250]).replace("a", "o", 30)  # some letters were misread
        with mock.patch.object(leaf, "screen", side_effect=AssertionError("looked at the picture")):
            self.assertEqual(leaf.page(self.pdf, "/nowhere.png", 20, text), 250)

    def test_twins_are_no_guess(self):
        self.assertEqual(leaf.page(self.pdf, self.screen(200), 20), 0)
        self.assertEqual(leaf.page(self.pdf, "/nowhere.png", 20, "\n".join(self.text[200])), 0)
        self.assertEqual(leaf.surely({}), 0)
        self.assertEqual(leaf.surely({4: 9, 5: 8, 90: 2}), 4)
        self.assertEqual(leaf.surely({4: 9, 90: 8}), 0)


if __name__ == "__main__":
    unittest.main()
