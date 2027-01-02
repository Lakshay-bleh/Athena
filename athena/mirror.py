#!/usr/bin/python3
"""The phone's screen in a window here, with scrcpy over the line that direct.py opened once.
Started again, it ends the first one: so the sign and the shortcut both switch it on and off.
It never switches Wireless debugging on, wakes the phone or takes its sound; the clipboards stay
apart too."""

import fcntl, os, shutil, signal, subprocess, sys, time
from athena import direct, locked, own, pick

QUICK = 4  # seconds; a window that is gone sooner than this never opened


def tell(text):
    subprocess.run(["notify-send", "-a", "Athena", "Athena", text])
    return text


def command(s):
    return [
        str(own.SCRCPY),
        "-s",
        s,
        "--no-audio",
        "--no-power-on",
        "--no-clipboard-autosync",
        "--window-title=Your phone",
        "--window-height=820",
    ]


def end_other(lock):
    """The number in the file is true as long as somebody holds the lock."""
    lock.seek(0)
    pid = lock.read().strip()
    if pid.isdigit():
        try:
            os.kill(int(pid), signal.SIGTERM)
        except ProcessLookupError:
            pass


def main():
    pick.RUN.mkdir(mode=0o700, exist_ok=True)
    with open(pick.RUN / "mirror", "a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            end_other(lock)
            return "off"
        p = []

        def off(*_):
            for x in p:
                x.terminate()
            os._exit(0)

        signal.signal(signal.SIGTERM, off)
        lock.truncate(0)
        lock.write(str(os.getpid()))
        lock.flush()
        if not shutil.which(str(own.SCRCPY)):
            return tell("Showing the phone here needs scrcpy. Install it once.")
        if not direct.KNOWN.exists():
            return tell(
                "Open Athena > Connect a device > Allow the phone's screen once, then it can be shown here."
            )
        if locked.now():
            return "locked"
        s = direct.serial()  # without wake: only what is switched on already
        if not s:
            return tell(
                "Switch Wireless debugging on, on the phone. Then its screen can be shown here."
            )
        began = time.time()
        # so that it never ends between the start and the note of it
        signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGTERM])
        try:
            p.append(
                subprocess.Popen(
                    command(s),
                    env={**os.environ, "ADB": "/usr/bin/adb"},
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    preexec_fn=lambda: signal.pthread_sigmask(signal.SIG_UNBLOCK, [signal.SIGTERM]),
                )
            )
        finally:
            signal.pthread_sigmask(signal.SIG_UNBLOCK, [signal.SIGTERM])
        locked.watch(off, over=lambda: p[0].poll() is not None)  # nobody sits here any more
        if p[0].wait() and time.time() - began < QUICK:
            return tell("The phone's screen could not be shown.")
        return "closed"


if __name__ == "__main__":
    print(main(), flush=True)
