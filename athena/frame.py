"""A page of Athena's one window, see home.py. A module fills it as it would fill a window of its
own: a title, a content, close(), and "close-request" for what has to end with it."""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GObject, Gtk

worn = set()
STYLE = """.athena-page headerbar .title { font-family: "Patrick Hand", "Noto Sans"; font-size: 16pt; font-weight: normal; }"""
WIDE = 560  # the widest a column of text and cards gets


def dress(style):
    """Each style once, however often its page is opened."""
    if style in worn:
        return
    worn.add(style)
    css = Gtk.CssProvider()
    css.load_from_data(style, -1)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 600)


class Page(Adw.NavigationPage):
    # "seen": somebody is back in the window while this page is open
    __gsignals__ = {
        "close-request": (GObject.SignalFlags.RUN_LAST, None, ()),
        "seen": (GObject.SignalFlags.RUN_LAST, None, ()),
    }
    pages = None  # the Adw.NavigationView all of them are in
    called = None  # its name in home.py; the first page has none

    def __init__(self, title, style, css_classes):
        super().__init__(title=title, css_classes=["athena-page", *css_classes])
        dress(STYLE)
        dress(style)
        self.over = False
        self.look = Adw.StyleManager.get_default()
        self.shades = self.look.connect("notify::dark", lambda *_: self.shade())
        self.shade()

    def shade(self):
        (self.add_css_class if self.look.get_dark() else self.remove_css_class)("dark")

    def fill(self, inside, wide=WIDE):
        """For a page without a title above it: only the way back, and it scrolls when it must."""
        whole = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        whole.append(Adw.HeaderBar(css_classes=["flat"], show_title=False))
        whole.append(
            Gtk.ScrolledWindow(
                child=Adw.Clamp(
                    child=inside, maximum_size=wide, tightening_threshold=wide
                ),
                vexpand=True,
                hscrollbar_policy=Gtk.PolicyType.NEVER,
            )
        )
        self.set_child(Gtk.WindowHandle(child=whole))

    def present(self):
        self.pages.push(self)

    def close(self):
        """Back to the page before. Nothing when somebody went back already."""
        if before := self.pages.get_previous_page(self):
            self.pages.pop_to_page(before)

    def end(self):
        """It was left, or the whole window goes. Once."""
        if self.over:
            return
        self.over = True
        self.look.disconnect(self.shades)
        self.emit("close-request")
