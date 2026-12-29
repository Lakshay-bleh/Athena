"""Athena on Windows. Without a word it sits beside the clock and waits for the shortcut. The other words are for itself:
throw, check, panel, notes, host, and the names of the parts that run on their own."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
if not getattr(sys, "frozen", False): sys.path.insert(0, str(HERE))


def voices():
    """A program without a black window has nowhere to print, unless somebody listens."""
    log = os.environ.get("ATHENA_LOG")
    if log: sys.stdout = sys.stderr = open(os.path.join(log, f"{(sys.argv[1:] or ['athena'])[0].split('.')[0]}.log"), "a", buffering=1, encoding="utf-8")
    elif sys.stdout is None:
        import ctypes
        import msvcrt
        get = ctypes.windll.kernel32.GetStdHandle
        get.restype = ctypes.c_void_p
        try: sys.stdout = open(msvcrt.open_osfhandle(get(-11), 0), "w", buffering=1, encoding="utf-8")
        except (OSError, TypeError, OverflowError): sys.stdout = open(os.devnull, "w")
    sys.stderr = sys.stderr or sys.stdout


def main():
    word, *more = sys.argv[1:] or [""]
    if word == "host" or word.startswith("chrome-extension://"):
        from windows import host
        run = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or os.path.join(os.environ.get("ATHENA_HOME") or Path.home(), ".cache", "athena-run"), "grab-throw")
        return host.main(*host.pipes(), run)
    voices()
    if word.endswith(".py"):
        import runpy
        from windows import commands, fit
        fit.booklets()
        sys.modules["subprocess"] = commands   # a part that runs on its own is a fresh copy, so it has to find ours by its name
        sys.argv = [str(HERE / word), *more]
        if word in commands.OWN: runpy.run_module(word[:-3], run_name="__main__", alter_sys=False)
        return
    if word == "throw":
        from windows import waiting
        return waiting.main()
    if word == "check":
        from windows import check
        return check.main(more)
    if word in ("panel", "notes"):
        from importlib import import_module
        return import_module("windows." + word).main(*more)
    from windows import tray
    tray.main(quiet=word == "quiet")


if __name__ == "__main__": main()
