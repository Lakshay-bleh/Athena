#!/usr/bin/python3
"""For the tests only: a made-up BlueZ with one paired phone, on a D-Bus of its own. PipeWire's own
Bluetooth part talks to it as to a real one, up to the sound itself, which needs a radio.
It plays the phone's side of the hands-free line and writes down what was asked. Commands come on
stdin: talk, drop, off, on, unpair, pairs."""

import os, socket, sys, threading
from gi.repository import Gio, GLib

PHONE, BUDS, HCI = "00:11:22:33:44:55", "00:11:22:33:44:66", "/org/bluez/hci0"
AG, HF, MUSIC = (
    "0000111f-0000-1000-8000-00805f9b34fb",
    "0000111e-0000-1000-8000-00805f9b34fb",
    "0000110a-0000-1000-8000-00805f9b34fb",
)
XML = """<node>
<interface name="org.freedesktop.DBus.ObjectManager"><method name="GetManagedObjects"><arg direction="out" type="a{oa{sa{sv}}}"/></method>
<signal name="InterfacesAdded"><arg type="o"/><arg type="a{sa{sv}}"/></signal><signal name="InterfacesRemoved"><arg type="o"/><arg type="as"/></signal></interface>
<interface name="org.freedesktop.DBus.Properties"><method name="Get"><arg direction="in" type="s"/><arg direction="in" type="s"/><arg direction="out" type="v"/></method><method name="GetAll"><arg direction="in" type="s"/><arg direction="out" type="a{sv}"/></method><method name="Set"><arg direction="in" type="s"/><arg direction="in" type="s"/><arg direction="in" type="v"/></method></interface>
<interface name="org.bluez.ProfileManager1"><method name="RegisterProfile"><arg direction="in" type="o"/><arg direction="in" type="s"/><arg direction="in" type="a{sv}"/></method><method name="UnregisterProfile"><arg direction="in" type="o"/></method></interface>
<interface name="org.bluez.AgentManager1"><method name="RegisterAgent"><arg direction="in" type="o"/><arg direction="in" type="s"/></method><method name="RequestDefaultAgent"><arg direction="in" type="o"/></method><method name="UnregisterAgent"><arg direction="in" type="o"/></method></interface>
<interface name="org.bluez.Adapter1"><method name="RemoveDevice"><arg direction="in" type="o"/></method></interface>
<interface name="org.bluez.Media1"><method name="RegisterApplication"><arg direction="in" type="o"/><arg direction="in" type="a{sv}"/></method><method name="UnregisterApplication"><arg direction="in" type="o"/></method></interface>
<interface name="org.bluez.Device1"><method name="Connect"/><method name="Disconnect"/><method name="ConnectProfile"><arg direction="in" type="s"/></method><method name="DisconnectProfile"><arg direction="in" type="s"/></method></interface>
</node>"""
say = lambda *a: print(*a, flush=True)
path = lambda mac: HCI + "/dev_" + mac.replace(":", "_")
V = GLib.Variant
adapter = {
    "Address": V("s", "00:11:22:33:44:77"),
    "AddressType": V("s", "public"),
    "Name": V("s", "test"),
    "Alias": V("s", "test"),
    "Class": V("u", 0x6C010C),
    "Powered": V("b", True),
    "Discoverable": V("b", False),
    "Pairable": V("b", False),
    "DiscoverableTimeout": V("u", 180),
    "Discovering": V("b", False),
    "UUIDs": V("as", [HF, AG, MUSIC]),
    "Modalias": V("s", "usb:v1D6Bp0246d0548"),
}


def device(mac, name, icon, uuids, cls):
    return {
        "Address": V("s", mac),
        "AddressType": V("s", "public"),
        "Name": V("s", name),
        "Alias": V("s", name),
        "Class": V("u", cls),
        "Icon": V("s", icon),
        "Paired": V("b", True),
        "Bonded": V("b", True),
        "Trusted": V("b", False),
        "Blocked": V("b", False),
        "LegacyPairing": V("b", False),
        "Connected": V("b", False),
        "UUIDs": V("as", uuids),
        "Adapter": V("o", HCI),
        "ServicesResolved": V("b", False),
    }


objects = {
    "/org/bluez": {"org.bluez.ProfileManager1": {}, "org.bluez.AgentManager1": {}},
    HCI: {"org.bluez.Adapter1": adapter, "org.bluez.Media1": {}},
    path(PHONE): {"org.bluez.Device1": device(PHONE, "Test phone", "phone", [AG, MUSIC], 0x5A020C)},
    path(BUDS): {"org.bluez.Device1": device(BUDS, "Test buds", "audio-headset", [HF], 0x240404)},
}
if "unpaired" in sys.argv:
    del objects[path(PHONE)]
profiles, line, range_, agent = {}, [None], [True], [None]
bus = Gio.DBusConnection.new_for_address_sync(
    os.environ["DBUS_SYSTEM_BUS_ADDRESS"],
    Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
    None,
    None,
)


def change(p, iface, **props):
    objects[p][iface].update(props)
    bus.emit_signal(
        None,
        p,
        "org.freedesktop.DBus.Properties",
        "PropertiesChanged",
        V("(sa{sv}as)", (iface, props, [])),
    )


def phone(s):
    """The phone's half of the hands-free line, as in the HFP 1.7 description: what it can do, then
    its state."""
    rest = b""
    ok = lambda *lines: s.sendall("".join(f"\r\n{l}\r\n" for l in (*lines, "OK")).encode())
    try:
        while True:
            b = s.recv(512)
            if not b:
                break
            rest += b
            while b"\r" in rest:
                l, rest = rest.split(b"\r", 1)
                l = l.decode(errors="replace").strip()
                say("AT", l)
                if l.startswith("AT+BRSF"):
                    ok("+BRSF: 871")
                elif l == "AT+CIND=?":
                    ok(
                        '+CIND: ("call",(0,1)),("callsetup",(0-3)),("service",(0-1)),("signal",(0-5)),("roam",(0,1)),("battchg",(0-5)),("callheld",(0-2))'
                    )
                elif l == "AT+CIND?":
                    ok("+CIND: 1,0,1,5,0,4,0")
                elif l == "AT+CHLD=?":
                    ok("+CHLD: (0,1,2,3)")
                elif l.startswith("AT+CMER"):
                    ok()
                    "quiet" in sys.argv or threading.Timer(
                        0.3, lambda: talk(s)
                    ).start()  # a call is on, so it wants to send its sound at once
                else:
                    ok()
    except OSError:
        pass
    say("LINE closed")
    GLib.idle_add(lambda: gone(s))


def talk(s):
    try:
        s.sendall(b"\r\n+BCS: 2\r\n")
    except OSError:
        pass


def gone(s):
    if line[0] is s:
        line[0] = None
        path(PHONE) in objects and change(path(PHONE), "org.bluez.Device1", Connected=V("b", False))


def open_line(call):
    p = profiles.get(HF)
    if not p:
        return call.return_dbus_error(
            "org.bluez.Error.NotAvailable", "br-connection-profile-unavailable"
        )
    if not range_[0]:
        return (
            GLib.timeout_add(
                600,
                lambda: call.return_dbus_error(
                    "org.bluez.Error.Failed", "br-connection-page-timeout"
                ),
            )
            and None
        )
    mine, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    fds = Gio.UnixFDList()
    n = fds.append(theirs.fileno())
    theirs.close()
    line[0] = mine
    change(path(PHONE), "org.bluez.Device1", Connected=V("b", True), ServicesResolved=V("b", True))
    threading.Thread(target=phone, args=(mine,), daemon=True).start()

    def done(b, r):
        try:
            b.call_with_unix_fd_list_finish(r)
            call.return_value(None)
        except GLib.Error as e:
            say("REFUSED", e.message)
            call.return_dbus_error("org.bluez.Error.Failed", "refused")

    bus.call_with_unix_fd_list(
        p[0],
        p[1],
        "org.bluez.Profile1",
        "NewConnection",
        V("(oha{sv})", (path(PHONE), n, {"Version": V("q", 0x107), "Features": V("q", 0x3F)})),
        None,
        0,
        5000,
        fds,
        None,
        done,
    )


def close_line():
    s, line[0] = line[0], None
    if s:
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        s.close()
        change(path(PHONE), "org.bluez.Device1", Connected=V("b", False))


def asked(_b, sender, p, iface, method, args, call):
    a = args.unpack()
    o = objects.get(p, {})
    if method == "GetManagedObjects":
        return call.return_value(V("(a{oa{sa{sv}}})", (objects,)))
    if method == "GetAll":
        return call.return_value(V("(a{sv})", (o.get(a[0], {}),)))
    if method == "Get":
        v = o.get(a[0], {}).get(a[1])
        return (
            call.return_value(V("(v)", (v,)))
            if v is not None
            else call.return_dbus_error(
                "org.freedesktop.DBus.Error.InvalidArgs", "no such property"
            )
        )
    say(
        "CALL",
        iface.rsplit(".", 1)[-1],
        method,
        *([a[0]] if method in ("RegisterProfile", "ConnectProfile", "DisconnectProfile") else []),
        *(
            [a[1], a[2]]
            if method in ("Set", "RegisterProfile") and method == "Set"
            else [a[1]]
            if method == "RegisterProfile"
            else []
        ),
    )
    if method == "RegisterAgent":
        agent[0] = (sender, a[0])
    if method == "Set":
        call.return_value(None)
        return change(p, a[0], **{a[1]: args.get_child_value(2).get_variant()})
    if method == "RegisterProfile":
        profiles[a[1]] = (sender, a[0])
        return call.return_value(None)
    if method == "ConnectProfile":
        if line[0]:
            return call.return_dbus_error("org.bluez.Error.AlreadyConnected", "Already Connected")
        return (
            open_line(call)
            if a[0] == AG
            else call.return_dbus_error("org.bluez.Error.Failed", "not in this test")
        )
    if method in ("DisconnectProfile", "Disconnect"):
        close_line()
        return call.return_value(None)
    if method == "RemoveDevice":
        objects.pop(a[0], None)
        bus.emit_signal(
            None,
            "/",
            "org.freedesktop.DBus.ObjectManager",
            "InterfacesRemoved",
            V("(oas)", (a[0], ["org.bluez.Device1"])),
        )
        return call.return_value(None)
    call.return_value(None)


def pairs():
    """The phone asks to pair, and once it is allowed it tries to bring its music along."""
    if not agent[0]:
        return say("NO AGENT")
    p, tell = (
        path(PHONE),
        lambda m, v, then: bus.call(*agent[0], "org.bluez.Agent1", m, v, None, 0, 5000, None, then),
    )

    def answered(b, r):
        try:
            b.call_finish(r)
        except GLib.Error:
            return say("PAIR refused")
        fresh = p not in objects
        objects[p] = {
            "org.bluez.Device1": device(PHONE, "Test phone", "phone", [AG, MUSIC], 0x5A020C)
        }
        say("PAIR done")
        if fresh:
            for i in info.interfaces:
                if i.name in (
                    "org.freedesktop.DBus.Properties",
                    "org.bluez.Device1",
                ) and not shown.get((p, i.name)):
                    shown[(p, i.name)] = bus.register_object(p, i, asked, None, None)
        bus.emit_signal(
            None,
            "/",
            "org.freedesktop.DBus.ObjectManager",
            "InterfacesAdded",
            V("(oa{sa{sv}})", (p, objects[p])),
        )
        tell("AuthorizeService", V("(os)", (p, MUSIC.replace("110a", "110d"))), music)

    def music(b, r):
        try:
            b.call_finish(r)
            say("MUSIC allowed")
        except GLib.Error:
            say("MUSIC refused")

    tell("RequestConfirmation", V("(ou)", (p, 4711)), answered)


shown = {}
info = Gio.DBusNodeInfo.new_for_xml(XML)


def show(p):
    for i in info.interfaces:
        if (
            i.name == "org.freedesktop.DBus.ObjectManager"
            and p != "/"
            or i.name.startswith("org.bluez")
            and i.name not in objects.get(p, {})
        ):
            continue
        shown[(p, i.name)] = bus.register_object(p, i, asked, None, None)


for p in ("/", *objects):
    show(p)


def heard():
    for l in sys.stdin:
        w = l.strip()

        def do(w=w):
            if w == "drop":
                close_line()
            elif w == "talk" and line[0]:
                talk(line[0])
            elif w == "pairs":
                pairs()
            elif w == "off":
                range_[0] = False
                close_line()
            elif w == "on":
                range_[0] = True
            elif w == "unpair" and path(PHONE) in objects:
                close_line()
                del objects[path(PHONE)]
                bus.emit_signal(
                    None,
                    "/",
                    "org.freedesktop.DBus.ObjectManager",
                    "InterfacesRemoved",
                    V("(oas)", (path(PHONE), ["org.bluez.Device1"])),
                )

        GLib.idle_add(do)


threading.Thread(target=heard, daemon=True).start()
Gio.bus_own_name_on_connection(bus, "org.bluez", 0, lambda *_: say("READY"), None)
GLib.MainLoop().run()
