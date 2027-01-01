"""Without a word Athena sits beside the clock and waits for the shortcut. The other words are for
itself:
throw, check, panel, notes, host, and the names of the parts that run on their own."""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def voices():
    """A program without a black window has nowhere to print, unless somebody listens."""
    log = os.environ.get("ATHENA_LOG")
    if log:
        sys.stdout = sys.stderr = open(
            os.path.join(log, f"{(sys.argv[1:] or ['athena'])[0].split('.')[0]}.log"),
            "a",
            buffering=1,
            encoding="utf-8",
        )
    elif sys.stdout is None:
        from athena.laptop import names

        sys.stdout = names.output()
    sys.stderr = sys.stderr or sys.stdout


def main():
    word, *more = sys.argv[1:] or [""]
    if word.startswith("-psn"):
        word = ""  # how an old Finder starts a program
    if word == "host" or word.startswith("chrome-extension://"):
        from athena.laptop import host

        run = os.path.join(
            os.environ.get("XDG_RUNTIME_DIR")
            or os.path.join(os.environ.get("ATHENA_HOME") or Path.home(), ".cache", "athena-run"),
            "grab-throw",
        )
        return host.main(*host.pipes(), run)
    voices()
    # asked in a program of its own, because the Mac tells a program only once what it may do
    if word == "allowed":
        from athena.laptop import allow

        return allow.main()
    if word.endswith(".py"):
        import runpy
        from athena.laptop import commands, fit

        fit.booklets()
        sys.modules["subprocess"] = (
            # a part that runs on its own is a fresh copy, so it has to find ours by its name
            commands
        )
        sys.argv = [str(HERE / word), *more]
        if word in commands.OWN:
            runpy.run_module("athena." + word[:-3], run_name="__main__", alter_sys=False)
        return
    if word == "throw":
        from athena.laptop import waiting

        return waiting.main()
    if word == "check":
        from athena.laptop import check

        return check.main(more)
    if word in ("panel", "notes", "ask", "keys"):
        from importlib import import_module

        return import_module("athena.laptop." + word).main(*more)
    from athena.laptop import bar

    bar.main(quiet=word == "quiet")
