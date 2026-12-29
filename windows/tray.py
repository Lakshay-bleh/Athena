"""The part of Athena that is always there: the shortcut, the icon beside the clock, the card, and the door the phone knocks at.
Every throw is a program of its own, as on Linux, so a throw that fails can't take this one with it."""
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes as w

from windows import fit
import own, pick
from windows import card, commands, desk, front, local, lock, phones, setup, shortcut, waiting, win

HOTKEY, TRAY, CLIP, LATER = 0x0312, 0x8001, 0x031D, 0x8002
WAYS = {"shortcut": [], "shortcut_send": ["send"], "shortcut_fetch": ["fetch"]}


class NOTIFY(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("hWnd", w.HWND), ("uID", w.UINT), ("uFlags", w.UINT), ("uCallbackMessage", w.UINT), ("hIcon", w.HANDLE), ("szTip", w.WCHAR * 128),
                ("dwState", w.DWORD), ("dwStateMask", w.DWORD), ("szInfo", w.WCHAR * 256), ("uVersion", w.UINT), ("szInfoTitle", w.WCHAR * 64), ("dwInfoFlags", w.DWORD),
                ("guidItem", ctypes.c_ubyte * 16), ("hBalloonIcon", w.HANDLE)]


notify_icon = win.ask(win.shell, "Shell_NotifyIconW", w.BOOL, w.DWORD, ctypes.POINTER(NOTIFY))
load_image = win.ask(win.user, "LoadImageW", w.HANDLE, w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT)
hot = win.ask(win.user, "RegisterHotKey", w.BOOL, w.HWND, ctypes.c_int, w.UINT, w.UINT)
cold = win.ask(win.user, "UnregisterHotKey", w.BOOL, w.HWND, ctypes.c_int)
add_item = win.ask(win.user, "AppendMenuW", w.BOOL, w.HMENU, w.UINT, ctypes.c_size_t, w.LPCWSTR)
make_menu = win.ask(win.user, "CreatePopupMenu", w.HMENU)
track = win.ask(win.user, "TrackPopupMenu", w.UINT, w.HMENU, w.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, win.PTR)


class Throw:
    """A program that waits to throw, or is throwing."""

    def __init__(self, line): self.line, self.busy, self.warm, self.lock = line, False, False, threading.Lock()

    def say(self, **m):
        with self.lock:
            try: self.line.sendall((json.dumps(m) + "\n").encode())
            except OSError: pass


class Tray:
    def __init__(self):
        self.next = self.now = self.child = None
        self.came = threading.Condition()
        self.copied_at, self.taken, self.last, self.going = None, False, "", True
        self.settings = setup.settings()
        self.icon = NOTIFY(cbSize=ctypes.sizeof(NOTIFY))
        self.cards = card.Cards(fit.RUN / "hidden.json", {
            "press": lambda m: {"ok": self.press(m.get("way") or [])}, "play": self.play, "notify": self.notify, "state": self.state,
            "reload": lambda m: {"ok": bool(win.post(self.window, LATER, 1, 0))}, "quit": lambda m: {"ok": bool(win.post(self.window, 0x0010, 0, 0))}})
        self.cards.waiting = self.waits

    # ---- what others ask

    def play(self, m):
        import winsound
        winsound.PlaySound(m["path"], winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        self.last_sound = os.path.basename(m["path"])
        return {"ok": True}

    def notify(self, m):
        """Every message goes through here, so this is where the shortcut gets its name on this laptop."""
        text = str(m.get("text") or "").replace("Super+G", self.keys()).replace("Win+G", self.keys())
        self.last = text
        self.show(0x10, szInfo=text[:255], szInfoTitle=str(m.get("title") or "Athena")[:63], dwInfoFlags=4, hBalloonIcon=self.big)
        return {"ok": True}

    def state(self, m):
        return {"ok": True, "shortcut": self.keys(), "shortcut_taken": self.taken, "warm": bool(self.next and self.next.warm), "busy": bool(self.now), "said": self.last, "sound": getattr(self, "last_sound", ""),
                "pid": os.getpid()}

    def keys(self): return shortcut.word(self.settings.get("shortcut") or shortcut.FIRST)

    # ---- a throw

    def warm_up(self):
        """Has the next one ready. On a small laptop it only starts when it is needed."""
        if self.child and self.child.poll() is None or not self.going: return
        flags = commands.NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
        self.child = subprocess.Popen(commands.athena("throw"), creationflags=flags, stdin=subprocess.DEVNULL)

    def waits(self, c, f):
        t = Throw(c)
        with self.came:
            self.next = t
            self.came.notify_all()
        try:
            for l in f:
                m = json.loads(l)
                if m.get("do") == "warm": t.warm = True
        except (OSError, ValueError): pass
        with self.came:
            if self.next is t: self.next = None
            if self.now is t: self.now = None
        self.cards.ask(None, {"do": "sign", "text": ""})
        if self.going:
            time.sleep(.5)
            self.warm_up()

    def press(self, way=()):
        """The shortcut. A second press stops a throw that runs."""
        now = self.now
        if now:
            now.say(cancel=True)
            threading.Thread(target=self.stop_it, args=(now, self.child), daemon=True).start()
            return True
        if not phones.load(): self.open("panel", "pair"); return True
        self.now = Throw(None)   # a third press while it starts does nothing
        threading.Thread(target=self.begin, args=(list(way),), daemon=True).start()
        return True

    def stop_it(self, t, child):
        end = time.time() + 2.5
        while self.now is t and time.time() < end: time.sleep(.05)
        if self.now is t and child: child.kill()   # it hangs; the card then puts the window back by itself

    def begin(self, way):
        h, stamp = win.front(), time.time_ns()
        try: first = {**front.about(h), "windows": [win.title(x) for x in win.windows()], "fresh": True, **self.notebook(h)} if h else {"windows": [], "fresh": True}
        except Exception as e: print("front", repr(e), flush=True); first = {"fresh": False}
        self.cards.target = h
        with self.came:
            if not self.next: self.warm_up()
            if not self.came.wait_for(lambda: self.next, 25): self.now = None; self.notify({"text": "Athena could not start the throw. Try again."}); return
            self.now, self.next = self.next, None
        now = self.now
        if self.child: win.kernel.SetPriorityClass(w.HANDLE(int(self.child._handle)), 0x8000)   # what is in the hand goes before background jobs
        now.say(begin=way)
        now.say(**first)
        shot = [{}]

        def picture():
            try: im = win.picture(h) if h else None
            except Exception as e: print("no picture", repr(e), flush=True); im = None
            if im is not None:
                to = str(fit.RUN / f"screen-{stamp}.png")
                card.keep(im, to)
                if os.path.exists(to): shot[0] = {"shot": to}
        t = threading.Thread(target=picture)
        t.start()
        try: copied = win.copied(str(fit.RUN), stamp)
        except Exception as e: print("clipboard", repr(e), flush=True); copied = {}
        if copied and self.copied_at: copied.update(clip_age=time.monotonic() - self.copied_at, copy_id=str(self.copied_at))
        now.say(**copied, told=True)
        t.join(4)
        now.say(**shot[0])
        now.say(over=True)
        self.sweep()

    @staticmethod
    def notebook(h):
        """An open notebook goes over as a notebook."""
        import booklet
        return {"wm_class": "in.grabthrow.book"} if win.kind(h) == "TkTopLevel" and (booklet.say(1, do="where") or {}).get("window") == win.title(h) else {}

    def sweep(self):
        """Pictures of an earlier throw stay three minutes at most, in case the Wi-Fi dropped."""
        for f in [*fit.RUN.glob("screen-*.png"), *fit.RUN.glob("copied-*.png"), *fit.RUN.glob("grab-*.png")]:
            try:
                if time.time() - f.stat().st_mtime > 180: f.unlink()
            except OSError: pass

    # ---- the phone's own way in

    def door(self):
        import socket
        import door
        book = fit.booklets()
        import functools
        book.clean()
        note, busy = phones.door_note(), threading.Semaphore(8)
        srv = socket.create_server(("", note["port"]))
        add = functools.partial(book.add, turn=False)
        kept = lambda *a: (phones.met(host=at.host), add(*a))[1]   # only the phone with the key gets this far
        at = threading.local()
        there = lambda plane, x: door.arrive(plane, x, book.show_page, book.load)

        def one(c, host):
            try:
                if phones.home(host) or host == "127.0.0.1":
                    at.host = host
                    door.visit(c, bytes.fromhex(phones.door_note()["key"]), kept, there)
                    phones.met(host=host)
            except Exception as e: print("visitor left", type(e).__name__, flush=True)
            finally: c.close(); busy.release()
        while True:
            c, (host, _) = srv.accept()
            if busy.acquire(blocking=False): threading.Thread(target=one, args=(c, host), daemon=True).start()
            else: c.close()

    # ---- the icon and the shortcut

    def show(self, flags, **what):
        n = NOTIFY.from_buffer_copy(self.icon)
        n.uFlags = flags
        for k, v in what.items(): setattr(n, k, v)
        return notify_icon(1, ctypes.byref(n))

    def open(self, *words): subprocess.Popen(commands.athena(*words), creationflags=commands.NO_WINDOW)

    def shortcuts(self):
        """Asks Windows for the keys. Another program may have them already."""
        for i, name in enumerate(WAYS):
            cold(self.window, i + 1)
            keys = shortcut.read(self.settings.get(name) or (shortcut.FIRST if not i else ""))
            got = bool(keys) and bool(hot(self.window, i + 1, keys[0] | 0x4000, keys[1]))
            if not i: self.taken = not got

    def proc(self, h, m, a, b):
        try:
            if m == HOTKEY: self.press(list(WAYS.values())[a - 1])
            elif m == CLIP: self.copied_at = time.monotonic()
            elif m == TRAY and b in (0x0205, 0x007B): self.menu()
            elif m == TRAY and b in (0x0202, 0x0405): self.open("panel")
            elif m == LATER: self.reload()
            elif m == self.again: notify_icon(0, ctypes.byref(self.icon))   # the taskbar was started afresh
            elif m in (0x0010, 0x0016): win.user.PostQuitMessage(0)
        except Exception as e: print("tray", repr(e), flush=True)
        return card.def_proc(h, m, a, b)

    def reload(self):
        """The settings were changed, so the program that waits has the old ones."""
        self.settings = setup.settings()
        self.shortcuts()
        if not self.now and self.child: self.child.kill()
        self.show(4, szTip=f"Athena  {self.keys()}")

    def menu(self):
        m = make_menu()
        for n, text in ((1, f"Throw\t{self.keys()}"), (2, "Settings"), (3, "Notebooks"), (4, "Check"), (0, None), (9, "Quit")): add_item(m, 0x800 if text is None else 0, n, text)
        p = w.POINT()
        win.user.GetCursorPos(ctypes.byref(p))
        win.set_front(self.window)
        n = track(m, 0x0100 | 0x0020, p.x, p.y, 0, self.window, None)
        if n == 1: time.sleep(.2); self.press()
        elif n in (2, 3, 4): self.open(*{2: ("panel",), 3: ("notes",), 4: ("panel", "check")}[n])
        elif n == 9: win.user.PostQuitMessage(0)

    def run(self, quiet):
        waiting.put_back()
        listener = local.listen(fit.RUN / "card.sock")
        self.cards.start()
        threading.Thread(target=self.cards.serve, args=(listener,), daemon=True).start()
        self.kept = card.Proc(self.proc)
        c = card.WNDCLASS(proc=self.kept, instance=card.module(None), name="Athena")
        win.user.RegisterClassW(ctypes.byref(c))
        self.window = card.create(0, "Athena", "Athena", 0, 0, 0, 0, 0, None, None, card.module(None), None)
        self.again = win.user.RegisterWindowMessageW("TaskbarCreated")
        ico = str(fit.HERE / "windows/athena.ico")
        self.big, small = (load_image(None, ico, 1, n, n, 0x10) for n in (48, 0))
        self.icon.hWnd, self.icon.uID, self.icon.uFlags, self.icon.uCallbackMessage, self.icon.hIcon, self.icon.szTip = self.window, 1, 7, TRAY, small or self.big, f"Athena  {self.keys()}"
        notify_icon(0, ctypes.byref(self.icon))
        win.user.AddClipboardFormatListener(w.HWND(self.window))
        self.shortcuts()
        if self.taken: self.notify({"text": f"Another program uses {self.keys()}. Choose another shortcut in the settings."})
        for name, job in (("door", self.door), ("browsers", setup.browsers), ("warm", self.warm_up)): threading.Thread(target=self.safely, args=(name, job), daemon=True).start()
        if not quiet and not phones.load(): self.open("panel", "pair")
        msg = w.MSG()
        while win.user.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0: win.user.DispatchMessageW(ctypes.byref(msg))
        self.going = False
        notify_icon(2, ctypes.byref(self.icon))
        self.cards.ask(self.cards.owner, {"do": "gone"})
        if self.child and self.child.poll() is None: self.child.kill()
        os._exit(0)

    @staticmethod
    def safely(name, job):
        try: job()
        except Exception as e: print(name, repr(e), flush=True)


def main(quiet=False):
    win.sharp()
    fit.RUN.mkdir(parents=True, exist_ok=True)
    one = open(fit.RUN / "athena.lock", "a+")
    try: lock.flock(one, lock.LOCK_EX | lock.LOCK_NB)
    except BlockingIOError:   # it is there already, so a click on it means: show me
        if not quiet: subprocess.Popen(commands.athena("panel"), creationflags=commands.NO_WINDOW)
        return
    Tray().run(quiet)
