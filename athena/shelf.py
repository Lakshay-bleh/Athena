"""The home of the notes: every booklet with its cover, the newest first. A click opens it."""

import re, subprocess, threading
from pathlib import Path

HOME = Path.home() / "Athena/Notes"
OLD = Path.home() / "Pictures/Athena"  # where booklets were kept before
MADE = r"Notes (\d+) (\w+) (\d\d)\.(\d\d)\.\d\d"  # how a new notebook's folder is called
KINDS = ("Photo", "Clean", "Cute")
WIDE, TALL = 176, 226
SPINES = ("#F0503C", "#3558E6", "#F6B73C", "#FF7FA0", "#4FA97A")

STYLE = """
button.cute { background: #FF8FB3; color: #4A1430; font-family: "Patrick Hand", "Noto Sans"; font-size: 18px; border-radius: 16px; padding: 1px 16px; }
button.cute:hover { background: #FFA3C1; }
button.cute:checked { background: #FFE6EE; }
.shelf { background: #FFF6F1; }
.shelf .book { background: #FFFDF7; border-radius: 5px 14px 14px 5px; padding: 0; box-shadow: 0 2px 7px rgba(70, 30, 50, .22); }
.shelf .book:hover { box-shadow: 0 7px 16px rgba(70, 30, 50, .3); }
.shelf .name { font-family: "Patrick Hand", "Noto Sans"; font-size: 19px; color: #3B1F33; }
.shelf .when { font-size: 13px; color: #8A6F7F; }
.shelf .hello { font-family: "Patrick Hand", "Noto Sans"; font-size: 34px; color: #3B1F33; }
.dark .shelf, .shelf.dark { background: #2A2028; }
.shelf.dark .name, .shelf.dark .hello { color: #FBEDE8; }
.shelf.dark .when { color: #C6ABBA; }
""" + "".join(
    f".spine{i} {{ background: {c}; border-radius: 5px 0 0 5px; min-width: 15px; }}\n"
    for i, c in enumerate(SPINES)
)


def pages(folder, kind="Photo"):
    """{number: picture}. A page that has no version of this kind yet is shown the way it is there:
    cute, else clean, else the photo."""
    folder, out = Path(folder), {}
    for k in KINDS[: KINDS.index(kind) + 1]:
        for f in (folder if k == "Photo" else folder / k).glob("*.jpg"):
            if re.fullmatch(r"\d{2,3}", f.stem):
                out[int(f.stem)] = f
    return {n: f for n, f in out.items() if (folder / f.name).exists()}


def kinds(folder):
    return [k for k in KINDS if k == "Photo" or any((Path(folder) / k).glob("*.jpg"))]


def booklets():
    """All of them, the newest first."""
    found = [
        f
        for home in (HOME, OLD)
        if home.is_dir()
        for f in home.iterdir()
        if f.is_dir() and not f.is_symlink() and pages(f)
    ]
    return sorted(
        found, key=lambda f: max(p.stat().st_mtime for p in pages(f).values()), reverse=True
    )


def name(folder):
    """(what the notes are about, when they were made). Their first heading names them; a renamed
    folder keeps its own name."""
    folder = Path(folder)
    m = re.fullmatch(MADE, folder.name)
    try:
        own = (folder / ".name").read_text().strip()[:60]
    except OSError:
        own = ""
    try:
        about = (folder / ".about").read_text().strip()[:60]
    except OSError:
        about = ""
    if not m:
        return own or folder.name, ""
    return own or about or "Notes", f"{m[1]} {m[2]}, {m[3]}:{m[4]}"


def dress():
    from gi.repository import Gdk, Gtk

    css = Gtk.CssProvider()
    css.load_from_data(STYLE, -1)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 600)


def window(app, open_):
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Gtk

    class Shelf(Adw.ApplicationWindow):
        def __init__(self):
            super().__init__(
                application=app, title="Athena Notes", default_width=1080, default_height=760
            )
            bar = Adw.HeaderBar()
            fresh = Gtk.Button(label="New notebook", css_classes=["cute"])
            fresh.connect("clicked", lambda _: self.begin())
            bar.pack_start(fresh)
            files = Gtk.Button(icon_name="folder-symbolic", tooltip_text="Show the folder")
            files.connect(
                "clicked",
                lambda _: subprocess.Popen(["xdg-open", str(HOME)], start_new_session=True),
            )
            bar.pack_end(files)
            self.box = Gtk.FlowBox(
                selection_mode=Gtk.SelectionMode.NONE,
                column_spacing=26,
                row_spacing=26,
                min_children_per_line=1,
                max_children_per_line=6,
                halign=Gtk.Align.FILL,
                valign=Gtk.Align.START,
                homogeneous=True,
            )
            self.hello = Gtk.Label(xalign=0, wrap=True, css_classes=["hello"])
            inside = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL,
                spacing=22,
                margin_top=26,
                margin_bottom=40,
                margin_start=40,
                margin_end=40,
            )
            inside.append(self.hello)
            inside.append(self.box)
            self.view = Adw.ToolbarView(
                content=Gtk.ScrolledWindow(child=inside, vexpand=True), css_classes=["shelf"]
            )
            self.view.add_top_bar(bar)
            self.set_content(self.view)
            look = Adw.StyleManager.get_default()
            shade = lambda *_: (
                self.view.add_css_class("dark")
                if look.get_dark()
                else self.view.remove_css_class("dark")
            )
            look.connect("notify::dark", shade)
            shade()
            HOME.mkdir(parents=True, exist_ok=True)
            self.watch = Gio.File.new_for_path(str(HOME)).monitor_directory(
                Gio.FileMonitorFlags.WATCH_MOVES, None
            )
            self.watch.connect("changed", lambda *_: self.later())
            self.connect("notify::is-active", lambda *_: self.is_active() and self.later())
            self.wait, self.seen = 0, None
            self.fill()

        def begin(self):
            from athena import book, sketch

            open_(book.begin(sketch.blank(), title="New notebook"))

        def menu(self, folder, title):
            """Rename and delete, behind three dots."""
            from athena import book, sketch

            one, box = Gtk.Popover(), Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            for text, do in (
                (
                    "Rename…",
                    lambda: sketch.ask_name(
                        self, title, lambda name: (book.rename(folder, name), self.fill())
                    ),
                ),
                (
                    "Delete…",
                    lambda: sketch.ask_delete(
                        self, title, lambda: (book.trash(folder), self.fill())
                    ),
                ),
            ):
                b = Gtk.Button(label=text, css_classes=["flat"])
                b.connect("clicked", lambda _, do=do: (one.popdown(), do()))
                box.append(b)
            one.set_child(box)
            return Gtk.MenuButton(
                icon_name="view-more-symbolic",
                popover=one,
                css_classes=["flat"],
                valign=Gtk.Align.CENTER,
                tooltip_text=f"Rename or delete {title}",
            )

        def later(self):
            if not self.wait:
                self.wait = GLib.timeout_add(400, self.fill)

        def fill(self):
            self.wait = 0
            now = [(f, name(f), len(pages(f)), kinds(f)[-1]) for f in booklets()]
            if now == self.seen:
                return False
            self.seen = now
            self.box.remove_all()
            self.hello.set_text(
                "Your notes"
                if now
                else "No notes yet. On the phone, open Athena and tap Snap a page."
            )
            jobs = []
            for i, (folder, (title, when), count, kind) in enumerate(now):
                picture = Gtk.Picture(
                    content_fit=Gtk.ContentFit.COVER,
                    width_request=WIDE,
                    height_request=TALL,
                    can_shrink=True,
                )
                book = Gtk.Box(css_classes=["book"], overflow=Gtk.Overflow.HIDDEN)
                book.append(
                    Gtk.Box(css_classes=[f"spine{sum(map(ord, folder.name)) % len(SPINES)}"])
                )
                book.append(picture)
                button = Gtk.Button(child=book, css_classes=["flat"], tooltip_text=f"Open {title}")
                button.update_property(
                    [Gtk.AccessibleProperty.LABEL], [f"{title}, {when}, {count} pages"]
                )
                button.connect("clicked", lambda _, f=folder: open_(f))
                card = Gtk.Box(
                    orientation=Gtk.Orientation.VERTICAL, spacing=4, halign=Gtk.Align.START
                )
                card.append(button)
                line = Gtk.Box()
                line.append(
                    Gtk.Label(
                        label=title,
                        xalign=0,
                        hexpand=True,
                        margin_start=10,
                        ellipsize=3,
                        max_width_chars=18,
                        css_classes=["name"],
                    )
                )
                line.append(self.menu(folder, title))
                card.append(line)
                card.append(
                    Gtk.Label(
                        label=f"{when}{' · ' if when else ''}{count} page{'s' * (count != 1)}",
                        xalign=0,
                        margin_start=10,
                        css_classes=["when"],
                    )
                )
                self.box.append(card)
                shown = pages(folder, kind)
                jobs.append((shown[min(shown)], picture))
            threading.Thread(target=self.load, args=(jobs,), daemon=True).start()
            return False

        def load(self, jobs):
            for f, picture in jobs:
                try:
                    p = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(f), WIDE, -1, True)
                except GLib.Error:
                    continue
                p = p.new_subpixbuf(0, 0, p.get_width(), min(p.get_height(), TALL))
                GLib.idle_add(
                    lambda p=p, w=picture: w.set_paintable(Gdk.Texture.new_for_pixbuf(p)) and False
                )

    return Shelf()
