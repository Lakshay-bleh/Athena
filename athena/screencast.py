"""Where the picture of this screen comes from. Every desktop on Wayland gives it out over PipeWire,
after one of two questions: GNOME's Mutter is asked directly, all others through the desktop portal
(org.freedesktop.portal.ScreenCast), which shows a question of its own the first time and gives a
token, so that it asks once only. Runs in the system's Python."""

import os, secrets, sys

CAST = "org.gnome.Mutter.ScreenCast"
DISPLAYS = "org.gnome.Mutter.DisplayConfig"
PORTAL = "org.freedesktop.portal.Desktop"
PATIENCE = 60  # seconds the portal's question may stay
NO = "This desktop doesn't give its screen to other programs. GNOME, Plasma 6, Sway and Hyprland do."


class No(Exception):
    """Why there is no picture, for a person."""


class Cast:
    """node: the number of the picture in PipeWire. fd: the portal's own way to PipeWire. As long as
    this is kept the desktop goes on, and shows its own sign that the screen is shared."""

    def __init__(self, bus, session, node, fd=None):
        self.bus, self.session, self.node, self.fd = bus, session, node, fd

    def line(self):
        """It as the beginning of a GStreamer line. The buffers are the desktop's own and few, so
        each is copied and given back at once."""
        way = f"fd={self.fd} " if self.fd is not None else ""
        # without saying which pictures, PipeWire finds no way between the two
        return (
            f"pipewiresrc {way}path={self.node} always-copy=true do-timestamp=true "
            "! video/x-raw,max-framerate=60/1"
        )


def place(path):
    """Where the portal's token lies. Without it the portal asks again."""
    from athena import door

    return door.NOTE.with_name(path)


def has(bus, name):
    from gi.repository import GLib

    try:
        ask = bus.call_sync(
            "org.freedesktop.DBus",
            "/org/freedesktop/DBus",
            "org.freedesktop.DBus",
            "NameHasOwner",
            GLib.Variant("(s)", (name,)),
            None,
            0,
            3000,
            None,
        )
        return ask.unpack()[0]
    except GLib.Error:
        return False


def main_screen(state):
    """The connector of the screen with the panel, from what Mutter says about all of them. It is
    the one the pointer is moved on, see _touch in shell-ext/start.js."""
    all_ = state[2]
    one = next((m for m in all_ if m[4]), all_[0] if all_ else None)
    if not one or not one[5]:
        raise No("There is no screen here.")
    return one[5][0][0]


def mutter(bus):
    from gi.repository import Gio, GLib

    def call(name, path, face, what, args=None):
        return bus.call_sync(name, path, face, what, args, None, 0, 8000, None).unpack()

    state = call(DISPLAYS, "/org/gnome/Mutter/DisplayConfig", DISPLAYS, "GetCurrentState")
    session = call(
        CAST,
        "/org/gnome/Mutter/ScreenCast",
        CAST,
        "CreateSession",
        GLib.Variant("(a{sv})", ({},)),
    )[0]
    about = {"cursor-mode": GLib.Variant("u", 1)}  # the pointer is in the picture
    stream = call(
        CAST,
        session,
        CAST + ".Session",
        "RecordMonitor",
        GLib.Variant("(sa{sv})", (main_screen(state), about)),
    )[0]
    nodes, loop = [], GLib.MainLoop()

    def added(*a):
        nodes.append(a[5].unpack()[0])
        loop.quit()

    bus.signal_subscribe(
        CAST, CAST + ".Stream", "PipeWireStreamAdded", stream, None, Gio.DBusSignalFlags.NONE, added
    )
    late = GLib.timeout_add(8000, loop.quit)
    call(CAST, session, CAST + ".Session", "Start")
    if not nodes:
        loop.run()
    if not nodes:
        raise No("The desktop didn't give its picture. Try again.")
    GLib.source_remove(late)
    return Cast(bus, session, nodes[0])


def portal(bus):
    from gi.repository import Gio, GLib

    face, path = "org.freedesktop.portal.ScreenCast", "/org/freedesktop/portal/desktop"
    token = place("screencast-token")

    def ask(what, *args, **more):
        """One question to the portal; its answer comes as a signal of its own."""
        word, got, loop = "athena" + secrets.token_hex(6), [], GLib.MainLoop()
        me = bus.get_unique_name()[1:].replace(".", "_")
        where = f"{path}/request/{me}/{word}"

        def said(*a):
            got.append(a[5].unpack())
            loop.quit()

        n = bus.signal_subscribe(
            PORTAL, "org.freedesktop.portal.Request", "Response", where, None, 0, said
        )
        more["handle_token"] = GLib.Variant("s", word)
        kinds = "".join(a.get_type_string() for a in args)
        whole = GLib.Variant.new_tuple(*args, GLib.Variant("a{sv}", more))
        assert whole.get_type_string() == f"({kinds}a{{sv}})"
        bus.call_sync(PORTAL, path, face, what, whole, None, 0, 8000, None)
        late = GLib.timeout_add_seconds(PATIENCE, loop.quit)
        if not got:
            loop.run()
        bus.signal_unsubscribe(n)
        if not got:
            raise No("Nobody answered the desktop's question about the screen.")
        GLib.source_remove(late)
        if got[0][0]:
            raise No("The desktop was told not to share its screen.")
        return got[0][1]

    v = GLib.Variant
    made = ask("CreateSession", session_handle_token=v("s", "athena" + secrets.token_hex(6)))
    session = v("o", made["session_handle"])
    more = {"types": v("u", 1), "cursor_mode": v("u", 2), "persist_mode": v("u", 2)}
    try:
        more["restore_token"] = v("s", token.read_text().strip())
    except OSError:
        pass
    ask("SelectSources", session, **more)
    got = ask("Start", session, v("s", ""))
    if not got.get("streams"):
        raise No("The desktop didn't give its picture. Try again.")
    if got.get("restore_token"):
        token.parent.mkdir(parents=True, exist_ok=True)
        with open(os.open(token, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(got["restore_token"])
    _, fds = bus.call_with_unix_fd_list_sync(
        PORTAL,
        path,
        face,
        "OpenPipeWireRemote",
        GLib.Variant("(oa{sv})", (made["session_handle"], {})),
        None,
        0,
        8000,
        None,
        None,
    )
    return Cast(bus, made["session_handle"], got["streams"][0][0], fds.get(0))


def way(bus):
    """Who is asked on this desktop: mutter, portal, or None."""
    if has(bus, CAST):
        return mutter
    if not os.environ.get("WAYLAND_DISPLAY"):
        return None  # on X11 no portal gives a picture, but some say that they would
    from gi.repository import Gio, GLib

    try:
        kinds = Gio.DBusProxy.new_sync(
            bus,
            0,
            None,
            PORTAL,
            "/org/freedesktop/portal/desktop",
            "org.freedesktop.portal.ScreenCast",
            None,
        ).get_cached_property("AvailableSourceTypes")
    except GLib.Error:
        return None
    return portal if kinds and kinds.unpack() & 1 else None


def begin():
    """The picture of this screen. Raises No."""
    from gi.repository import Gio, GLib

    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        how = way(bus)
        if not how:
            raise No(NO)
        return how(bus)
    except GLib.Error as e:
        print("no screen", e.message, file=sys.stderr, flush=True)
        raise No("The desktop didn't give its picture. Try again.") from e
