#!/usr/bin/python3
"""The window of a call that goes on at this laptop: who it is, how long, mute and hang up; for a
video call the call's own picture, where a click is a tap on the phone.
Started by headset.py, which writes what the phone says to stdin and reads what was pressed from
stdout. Closing the window gives the call back to the phone."""

import json, sys, threading, time

CSS = """window.call { background: #FFF8EF; color: #3A2430; }
.call .name { font-family: "Patrick Hand", "Noto Sans"; font-size: 34px; }
.call .clock { font-size: 17px; opacity: .75; font-feature-settings: "tnum"; }
.call avatar { background: #FFD3E1; color: #8A2F55; font-family: "Patrick Hand", "Noto Sans"; }
.call button.round { min-width: 64px; min-height: 64px; border-radius: 99px; padding: 0; background: #F1E4D6; color: #3A2430; }
.call button.round:checked { background: #3A2430; color: #FFF8EF; }
.call .why { font-size: 15px; }
.call button.again { background: #FFD3E1; color: #8A2F55; border-radius: 99px; padding: 10px 22px; }
.call levelbar trough { background: #F1E4D6; border-radius: 99px; min-height: 8px; }
.call levelbar block { min-height: 8px; border-radius: 99px; background: none; border: none; }
.call levelbar block.filled { background: #E27FA3; }
.call button.end { background: #D9304F; color: white; }"""


def clock(seconds):
    s = max(0, int(seconds))
    return (
        f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"
    )


def name_of(call, start):
    """The person, not the app; the app's name only when the phone doesn't know better."""
    return call.get("name") or start.get("title") or start.get("label") or "Call"


AWAY = {
    "line": "Your phone's Bluetooth went off. The call goes on there.",
    "chosen": "Your phone took the sound back. The call goes on there.",
}


def spot(x, y, wide, high, pw, ph):
    """Where in the picture a click was, 0 to 1, or None beside it. The picture is centred and keeps
    its shape."""
    k = min(wide / pw, high / ph)
    x, y = (x - (wide - pw * k) / 2) / (pw * k), (y - (high - ph * k) / 2) / (ph * k)
    return (round(x, 4), round(y, 4)) if 0 <= x <= 1 and 0 <= y <= 1 else None


def main(start):
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, Gio, GLib, Gtk

    say = lambda **m: print(json.dumps(m), flush=True)
    app = Adw.Application(application_id="in.grabthrow.Call", flags=Gio.ApplicationFlags.NON_UNIQUE)
    state = {"since": time.time(), "call": {}, "size": None, "ending": False}

    def show(app):
        css = Gtk.CssProvider()
        css.load_from_data(CSS, -1) if Gtk.check_version(4, 12, 0) else css.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 600)
        video = bool(start.get("video"))
        w = Adw.ApplicationWindow(
            application=app,
            title=name_of({}, start),
            default_width=380 if video else 340,
            default_height=760 if video else 430,
            css_classes=["call"],
        )
        face = Adw.Avatar(
            size=132, text=name_of({}, start), show_initials=True, halign=Gtk.Align.CENTER
        )
        name = Gtk.Label(
            label=name_of({}, start),
            css_classes=["name"],
            wrap=True,
            justify=Gtk.Justification.CENTER,
            max_width_chars=16,
            lines=2,
            ellipsize=3,
        )
        time_ = Gtk.Label(label="0:00", css_classes=["clock"])
        picture = Gtk.Picture(
            vexpand=True, can_shrink=True, content_fit=Gtk.ContentFit.CONTAIN, visible=False
        )
        picture.update_property([Gtk.AccessibleProperty.LABEL], ["The call's picture"])
        mute = Gtk.ToggleButton(
            icon_name="audio-input-microphone-symbolic", css_classes=["round"], tooltip_text="Mute"
        )
        end = Gtk.Button(
            icon_name="call-stop-symbolic", css_classes=["round", "end"], tooltip_text="Hang up"
        )
        for b, t in ((mute, "Mute"), (end, "Hang up")):
            b.update_property([Gtk.AccessibleProperty.LABEL], [t])
        mute.connect(
            "toggled",
            lambda b: (
                b.set_icon_name(
                    "microphone-sensitivity-muted-symbolic"
                    if b.get_active()
                    else "audio-input-microphone-symbolic"
                ),
                say(do="mute", on=b.get_active()),
            ),
        )

        def hang(_):
            state["ending"] = True
            time_.set_label("Hanging up…")
            end.set_sensitive(False)
            say(do="hangup")
            GLib.timeout_add(
                4000,
                lambda: (end.set_sensitive(True), state.__setitem__("ending", False)) and False,
            )

        end.connect("clicked", hang)
        click = Gtk.GestureClick()

        def tap(_g, _n, x, y):
            at = state["size"] and spot(
                x, y, picture.get_width(), picture.get_height(), *state["size"]
            )
            at and say(do="tap", x=at[0], y=at[1])

        click.connect("released", tap)
        picture.add_controller(click)
        row = Gtk.Box(spacing=26, halign=Gtk.Align.CENTER, margin_top=22)
        row.append(mute)
        row.append(end)
        who = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=10, valign=Gtk.Align.CENTER, vexpand=True
        )
        voice = Gtk.LevelBar(
            min_value=0,
            max_value=100,
            width_request=170,
            halign=Gtk.Align.CENTER,
            tooltip_text="The other person's voice",
        )
        voice.update_property([Gtk.AccessibleProperty.LABEL], ["The other person's voice"])
        for l in ("low", "high", "full"):
            voice.remove_offset_value(l)
        why = Gtk.Label(
            css_classes=["why"],
            wrap=True,
            justify=Gtk.Justification.CENTER,
            max_width_chars=26,
            visible=False,
        )
        again = Gtk.Button(
            label="Bring it back here",
            css_classes=["again"],
            halign=Gtk.Align.CENTER,
            visible=False,
        )
        again.connect(
            "clicked",
            lambda _: (
                say(do="again"),
                again.set_sensitive(False),
                GLib.timeout_add(7000, lambda: again.set_sensitive(True)) and None,
            ),
        )

        def away(m):
            """The window stays when the sound leaves, and says where the call is."""
            state["away"] = m["t"] == "away"
            why.set_label(AWAY.get(m.get("why"), ""))
            again.set_sensitive(True)
            for part in (why, again):
                part.set_visible(state["away"])
            voice.set_visible(not state["away"])
            mute.set_sensitive(not state["away"])
            tick()

        for part in (face, name, time_, voice, why, again):
            who.append(part)
        all = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            margin_start=20,
            margin_end=20,
            margin_bottom=26,
            vexpand=True,
        )
        for part in (who, picture, row):
            all.append(part)
        whole = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        whole.append(Adw.HeaderBar(css_classes=["flat"], show_title=False))
        whole.append(all)
        w.set_content(Gtk.WindowHandle(child=whole) if not video else whole)
        keys = Gtk.ShortcutController()
        keys.add_shortcut(
            Gtk.Shortcut.new(
                Gtk.ShortcutTrigger.parse_string("m"),
                Gtk.CallbackAction.new(lambda *_: mute.set_active(not mute.get_active()) or True),
            )
        )
        w.add_controller(keys)

        def tick():
            if not state["ending"]:
                time_.set_label(
                    "On your phone"
                    if state.get("away")
                    else "Reaching the phone again…"
                    if state.get("lost")
                    else clock(time.time() - state["since"])
                )
            return True

        def heard(m, data):
            if data is not None:
                try:
                    t = Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
                except GLib.Error:
                    return False
                if m["t"] == "face":
                    face.set_custom_image(t)
                else:
                    state["size"] = (t.get_width(), t.get_height())
                    picture.set_paintable(t)
                    picture.set_visible(True)
                    who.set_valign(Gtk.Align.START)
                    who.set_vexpand(False)
                    face.set_visible(False)
                return False
            if m["t"] == "level":
                voice.set_value(max(m["at"], voice.get_value() - 12))
                return False
            if m["t"] in ("away", "back"):
                away(m)
                return False
            state["lost"] = m["t"] == "lost"
            if m["t"] == "call":
                n = name_of(m, start)
                name.set_label(n)
                face.set_text(n)
                w.set_title(n)
                if m.get("video") and not state.get("video"):
                    state["video"] = True
                    w.set_default_size(380, 760)
                    say(do="watch", on=True)
                if m.get("for") is not None:
                    state["since"] = time.time() - m["for"] / 1000
            tick()
            return False

        def read():
            f = sys.stdin.buffer
            for l in f:
                try:
                    m = json.loads(l)
                except ValueError:
                    continue
                GLib.idle_add(heard, m, f.read(m["size"]) if "size" in m else None)
            GLib.idle_add(app.quit)

        GLib.timeout_add(500, tick)
        w.present()
        threading.Thread(target=read, daemon=True).start()

    app.connect("activate", show)
    app.run([])


if __name__ == "__main__":
    main(json.loads(sys.argv[1]))
