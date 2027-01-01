"""The command athena: its window, or one word for each thing somebody starts by hand or the desktop
starts.
python3 athena post.py FILE runs a part as a program of its own; Athena does that itself, always in
the Python that it chose."""

import os
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if sys.path and Path(sys.path[0] or ".").resolve() == HERE:
    # started as a folder; the parts are found by "from athena import ...", not by their bare names
    sys.path[0] = str(HERE.parent)

WINDOW = "/usr/bin/python3"  # the system's own, which has GTK
# word: (the part, what it is told, in which Python, what it does)
WORDS = {
    "scan": (
        "home.py",
        ("--page", "android"),
        WINDOW,
        "set up a phone or another computer: one picture code to scan",
    ),
    "connect": ("home.py", ("--page", "connect"), WINDOW, "connect a device: which one?"),
    "wireless": (
        "direct.py",
        ("pair",),
        WINDOW,
        "allow the phone's screen here, once; thrown apps close there then",
    ),
    "check": (
        "home.py",
        ("--page", "check"),
        WINDOW,
        "check the laptop and the phones, and repair what it can",
    ),
    "phone": (
        "remote.py",
        (),
        WINDOW,
        "the phone's battery and music, files for it, and ringing it",
    ),
    "find": ("asone.py", ("find",), None, "ring the phone, also when it is silent"),
    "send": ("post.py", (), None, "send files, a link or words: send FILE..."),
    "throw": ("desks/ask.py", ("press",), WINDOW, "throw what is in front, like the shortcut"),
    "hands": ("control.py", (), None, "hand control, on and off"),
    "signs": ("mine.py", (), WINDOW, "teach hand control a sign of your own"),
    "teach": (
        "teach.py",
        (),
        None,
        "show your open hand once, if it isn't seen well: teach laptop",
    ),
    "keys": ("desks/ask.py", ("press", "keys"), WINDOW, "type on the phone with this keyboard"),
    "mirror": ("mirror.py", (), WINDOW, "the phone's screen in a window here, on and off"),
    "notes": ("booklet.py", (), WINDOW, "the pages you captured"),
    "recent": ("recent.py", (), WINDOW, "what you threw, which way and when"),
    "cameras": ("lens.py", (), WINDOW, "the cameras here, and which one is used: cameras use 2"),
    "webcam": ("webcam.py", (), WINDOW, "the phone as this laptop's webcam: webcam check"),
    "computers": ("mates.py", (), None, "your other computers: computers list"),
    "iphone": ("iphone.py", (), WINDOW, "a page for an iPhone or iPad, without an app"),
    "update": ("update.py", (), None, "a newer version: update, or update back for the one before"),
    "desk": (
        "desks/__main__.py",
        (),
        WINDOW,
        "the helper on desktops other than GNOME: desk check",
    ),
}


def run(part, *more):
    """Runs a file of the package as the program."""
    sys.argv = [str(HERE / part), *more]
    runpy.run_module(
        "athena." + part.removesuffix(".py").replace("/", "."), run_name="__main__", alter_sys=True
    )


def usage():
    print("athena opens the window. One word more says what to do:\n")
    for word, (_, _, _, what) in WORDS.items():
        print(f"  athena {word:10} {what}")
    print("\nathena WORD --help says more about one of them.")


def explain(word):
    import ast

    part, _, _, what = WORDS[word]
    print(f"athena {word}: {what}\n")
    print(ast.get_docstring(ast.parse((HERE / part).read_text(encoding="utf-8"))))


def main():
    if sys.platform in ("win32", "darwin"):  # these have words of their own
        from athena.laptop import start

        return start.main()
    if not sys.argv[1:]:
        os.execv(WINDOW, [WINDOW, str(HERE), "home.py"])
    word, *more = sys.argv[1:]
    if word.endswith(".py") and (HERE / word).is_file():
        return run(word, *more)
    if word in ("--help", "-h", "help"):
        return usage()
    if word == "setup":
        word = "scan"  # its name for a few days; an entry among the apps may still say it
    if word not in WORDS:
        sys.exit(f"Athena doesn't know the word {word}. athena --help lists them.")
    if more[:1] in (["--help"], ["-h"]):
        return explain(word)
    part, told, which, _ = WORDS[word]
    if word == "update" and not more:
        more = ["now"]
    if not which:
        from athena import python

        which = python()
    # a program of its own under the part's name, which is how the parts recognise each other
    os.execv(which, [which, str(HERE), part, *told, *more])


if __name__ == "__main__":
    main()
