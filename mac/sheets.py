"""The window over everything and the sheets in it, made of what the Mac has for that. All of it on
the main thread, see mainly.py."""

from contextlib import contextmanager

import Quartz as q
from AppKit import (
    NSBackingStoreBuffered,
    NSColor,
    NSMakeRect,
    NSPanel,
    NSScreen,
    NSScreenSaverWindowLevel,
    NSView,
)
from Foundation import NSData

# on every desktop, also beside an app that fills the screen; it doesn't move with them and Cmd+`
# leaves it out
EVERYWHERE = 1 << 0 | 1 << 4 | 1 << 6 | 1 << 8


def image(im):
    """BGRA, multiplied by its alpha, as the Mac wants it."""
    high, wide = im.shape[:2]
    b = im.tobytes()
    return q.CGImageCreate(
        wide,
        high,
        8,
        32,
        wide * 4,
        q.CGColorSpaceCreateWithName(q.kCGColorSpaceSRGB),
        q.kCGImageAlphaPremultipliedFirst | q.kCGBitmapByteOrder32Little,
        q.CGDataProviderCreateWithCFData(NSData.dataWithBytes_length_(b, len(b))),
        None,
        True,
        q.kCGRenderingIntentDefault,
    )


class Sheet:
    def __init__(self, on):
        self.layer = l = q.CALayer.layer()
        l.setAnchorPoint_((0, 0))
        l.setPosition_((0, 0))
        l.setHidden_(True)
        l.setMinificationFilter_("trilinear")
        l.setAllowsEdgeAntialiasing_(True)
        on.addSublayer_(l)

    def picture(self, im, size):
        self.layer.setTransform_(q.CATransform3DIdentity)
        self.layer.setBounds_(NSMakeRect(0, 0, *size))
        self.layer.setContents_(image(im))

    def place(self, numbers, seen):
        self.layer.setTransform_(q.CATransform3D(*numbers))
        self.layer.setOpacity_(seen)
        self.layer.setHidden_(seen < 0.02)

    def hide(self):
        self.layer.setHidden_(True)


class Over:
    def __init__(self, name):
        # it never takes the keyboard
        self.w = w = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, 10, 10), 1 << 7, NSBackingStoreBuffered, False
        )
        w.setTitle_(name)
        w.setOpaque_(False)
        w.setBackgroundColor_(NSColor.clearColor())
        w.setHasShadow_(False)
        w.setIgnoresMouseEvents_(True)
        w.setLevel_(NSScreenSaverWindowLevel)
        w.setCollectionBehavior_(EVERYWHERE)
        w.setReleasedWhenClosed_(False)
        w.setHidesOnDeactivate_(False)
        v = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, 10, 10))
        self.root = q.CALayer.layer()
        v.setLayer_(self.root)
        v.setWantsLayer_(True)
        w.setContentView_(v)
        self.dark = q.CALayer.layer()
        self.dark.setBackgroundColor_(q.CGColorCreateGenericRGB(0, 0, 0, 1))
        self.dark.setOpacity_(0)
        self.dark.setAnchorPoint_((0, 0))
        self.root.addSublayer_(self.dark)
        self.on, self.single = False, None

    @contextmanager
    def at_once(self):
        """Without the slow changes the Mac would make of it."""
        q.CATransaction.begin()
        q.CATransaction.setDisableActions_(True)
        try:
            yield
        finally:
            q.CATransaction.commit()

    def sheet(self):
        return Sheet(self.root)

    def cover(self, area):
        """area counts from the top left of the first screen, the Mac's windows from its lower
        left."""
        x, y, wide, high = area
        top = NSScreen.screens()[0].frame().size.height
        self.w.setFrame_display_(NSMakeRect(x, top - y - high, wide, high), False)
        with self.at_once():
            self.dark.setBounds_(NSMakeRect(0, 0, wide, high))
            self.dark.setPosition_((0, 0))
            self.dark.setOpacity_(0)

    def show(self):
        if not self.on:
            self.on = True
            self.w.orderFrontRegardless()

    def show_picture(self, im, area):
        self.cover(area)
        self.single = self.single or self.sheet()
        with self.at_once():
            self.single.picture(im, area[2:])
            self.single.place((1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1), 1)
        self.show()

    def dim(self, much):
        with self.at_once():
            self.dark.setOpacity_(much)

    def hide(self):
        if self.on:
            self.on = False
            self.w.orderOut_(None)
        with self.at_once():
            self.dark.setOpacity_(0)
            for l in self.root.sublayers() or ():
                if l is not self.dark:
                    l.setHidden_(True)
