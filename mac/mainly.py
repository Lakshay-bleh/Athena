"""Windows and menus of the Mac may only be touched on the main thread."""

import objc
from Foundation import NSObject, NSRunLoopCommonModes, NSThread


class Job(NSObject):
    def run_(self, _):
        try:
            self.got = self.f()
        except Exception as e:
            self.wrong = e


def now(f, wait=True):
    """Runs f there and gives back what it said."""
    if NSThread.isMainThread():
        return f()
    with objc.autorelease_pool():
        j = Job.alloc().init()
        j.f, j.got, j.wrong = f, None, None
        j.performSelectorOnMainThread_withObject_waitUntilDone_modes_(
            "run:", None, wait, [NSRunLoopCommonModes]
        )
        if wait and j.wrong:
            raise j.wrong
        return j.got if wait else None
