// Athena's settings window. The devices are kept in ~/.config/grab-throw/config.json, the shortcut in GNOME's own settings.
import Adw from 'gi://Adw';
import Gdk from 'gi://Gdk';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk';
import {ExtensionPreferences} from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';

const FILE = Gio.File.new_for_path(GLib.build_filenamev([GLib.get_user_config_dir(), 'grab-throw', 'config.json']));
const read = () => { try { return JSON.parse(new TextDecoder().decode(FILE.load_contents(null)[1])); } catch (e) { if (e.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.NOT_FOUND)) return {}; throw e; } };
/** Changes only these keys. undefined takes one out. The file stays readable only by you. */
const save = (change) => {
  const all = {...read(), ...change}; GLib.mkdir_with_parents(FILE.get_parent().get_path(), 0o700);
  FILE.replace_contents(new TextEncoder().encode(`${JSON.stringify(all, null, 2)}\n`), null, false, Gio.FileCreateFlags.PRIVATE | Gio.FileCreateFlags.REPLACE_DESTINATION, null);
};

/** Whether a phone was set up. Its key stays in that file. */
const paired = () => { try { return /"phone": "[0-9a-f]/.test(new TextDecoder().decode(GLib.file_get_contents(GLib.build_filenamev([GLib.get_user_config_dir(), 'grab-throw', 'door.json']))[1])) || GLib.file_test(`${GLib.get_home_dir()}/.cache/grab-throw/phone-line`, GLib.FileTest.EXISTS); } catch { return false; } };

/** The cameras that can see a hand, as [what to keep, name, path now]. lens.py knows infrared ones and entries without pictures; it switches nothing on. */
const webcams = (home) => {
  try { return JSON.parse(new TextDecoder().decode(GLib.spawn_sync(null, ['/usr/bin/python3', `${home}/athena`, 'lens.py', 'list', '--json'], null, GLib.SpawnFlags.DEFAULT, null)[1])).map((c) => [c.keep, c.name, c.path]); } catch { return []; }
};
/** The address of a network camera can hold a password, so it is never shown. */
const known = (c) => (/^[a-z][a-z0-9+.-]*:\/\//i.test(c) ? 'A network camera' : c);

export default class Settings extends ExtensionPreferences {
  fillPreferencesWindow(window) {
    const page = new Adw.PreferencesPage(); window.add(page); window.set_default_size(620, 720);
    let conf; try { conf = read(); } catch (e) {
      const g = new Adw.PreferencesGroup({title: 'The settings file has a mistake in it', description: `${FILE.get_path()}\n${GLib.markup_escape_text(e.message, -1)}`}); page.add(g); return;   // never write over what someone typed
    }
    const settings = this.getSettings('org.gnome.shell.extensions.grab-throw');
    const keep = (change) => { try { save(change); Object.assign(conf, change); } catch (e) { window.add_toast(new Adw.Toast({title: `Not saved: ${e.message}`})); } };
    const entry = (title, key) => { const r = new Adw.EntryRow({title, text: conf[key] ?? '', show_apply_button: true}); r.connect('apply', () => keep({[key]: r.text.trim() || undefined})); return r; };

    const phone = new Adw.PreferencesGroup({title: 'Phone'}); page.add(phone);
    phone.add(new Adw.ActionRow({title: 'Throw to', subtitle: paired() ? GLib.markup_escape_text(conf.phone_name ?? 'Your phone', -1) : 'No phone yet'})); phone.add(entry('Its name in messages, like “the Pixel”', 'phone_name'));
    const fill = (row, list, now, changed) => {   // the list first, then listen, so opening the window changes nothing
      row.model = Gtk.StringList.new(list.map((x) => x[1])); row.selected = Math.max(0, list.findIndex((x) => x[0] === now));
      if (row._id) row.disconnect(row._id); row._id = row.connect('notify::selected', () => list[row.selected] && changed(list[row.selected][0]));
    };
    let home = `${GLib.get_home_dir()}/code/grab-throw`; try { home = new TextDecoder().decode(GLib.file_get_contents(`${GLib.get_user_config_dir()}/grab-throw/folder`)[1]).trim() || home; } catch { /* installed long ago */ }
    const opens = (group, title, file, ...args) => { const r = new Adw.ActionRow({title, activatable: true}); r.add_suffix(new Gtk.Image({icon_name: 'go-next-symbolic'})); r.connect('activated', () => { try { Gio.Subprocess.new(['/usr/bin/python3', `${home}/athena`, file, ...args], Gio.SubprocessFlags.NONE); } catch (e) { window.add_toast(new Adw.Toast({title: e.message})); } }); group.add(r); };
    opens(phone, 'Set up a phone with a code', 'meet.py');
    for (const [title, key, name] of [['One clipboard', 'one_clipboard', 'clip'], ['Lock when my phone leaves', 'lock_when_away', 'leave']]) {
      const r = new Adw.SwitchRow({title, active: conf[key] === true}); phone.add(r);
      r.connect('notify::active', () => { keep({[key]: r.active}); try { Gio.Subprocess.new([`${home}/.venv/bin/python`, `${home}/athena`, 'asone.py', 'switch', name, r.active ? 'on' : 'off'], Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE); } catch { /* the phone hears it later */ } });
    }

    const finger = new Adw.SwitchRow({title: 'Phone as touchpad and keyboard', subtitle: 'A sign stays on the screen while it is in use', active: conf.phone_mouse === true});
    finger.connect('notify::active', () => keep({phone_mouse: finger.active || undefined})); phone.add(finger);

    const camera = new Adw.PreferencesGroup({title: 'Camera'}); page.add(camera);
    const eye = new Adw.ComboRow({title: 'Watch with'}), other = [entry('The camera phone’s address', 'camera_ip'), entry('Its Wi-Fi MAC address', 'camera_mac'), entry('Its name in messages', 'camera_name')];
    const show = () => { other.forEach((r) => { r.visible = !conf.camera; }); turn.visible = !!conf.camera; };
    const seen = webcams(home), eyes = [['auto', 'Any webcam'], ...seen, ['', 'Another phone']], chosen = seen.find((x) => x[2] === conf.camera)?.[0] ?? conf.camera ?? '';
    if (chosen && !eyes.some((x) => x[0] === chosen)) eyes.unshift([chosen, known(chosen)]);
    const turn = new Adw.ComboRow({title: 'Turn its picture'}), glass = new Adw.SwitchRow({title: 'It shows me like a mirror', active: conf.mirrored === true});
    fill(turn, [[0, 'Not at all'], [90, 'To the right'], [180, 'Upside down'], [270, 'To the left']], conf.camera_turn ?? 0, (t) => keep({camera_turn: t || undefined}));
    glass.connect('notify::active', () => keep({mirrored: glass.active || undefined}));
    fill(eye, eyes, chosen, (c) => { keep({camera: c || undefined}); show(); }); camera.add(eye); camera.add(turn); camera.add(glass); other.forEach((r) => camera.add(r)); show();

    const more = new Adw.PreferencesGroup({title: 'Start and sound'}); page.add(more);
    more.add(this._shortcut(window, settings, 'grab-throw-start', 'Shortcut', 'Press it again to cancel'));
    const how = new Adw.ComboRow({title: 'Grab with'}); more.add(how);
    fill(how, [['', 'A fist'], ['pinch', 'A pinch']], conf.grab === 'pinch' ? 'pinch' : '', (g) => keep({grab: g || undefined}));
    const keys = new Adw.PreferencesGroup({title: 'Without a hand', description: 'One press does the whole throw. No camera is used.'}); page.add(keys);
    keys.add(this._shortcut(window, settings, 'grab-throw-send', 'Throw to the phone', '')); keys.add(this._shortcut(window, settings, 'grab-throw-fetch', 'Fetch from the phone', ''));
    const hands = new Adw.PreferencesGroup({title: 'Hand control'}); page.add(hands); hands.add(this._shortcut(window, settings, 'grab-throw-hands', 'Shortcut', '')); opens(hands, 'My own signs', 'mine.py');
    if (settings.settings_schema.has_key('grab-throw-keys')) { const typing = new Adw.PreferencesGroup({title: 'This keyboard and mouse on the phone', description: 'Hold Esc to leave'}); page.add(typing); typing.add(this._shortcut(window, settings, 'grab-throw-keys', 'Shortcut', '')); }
    if (settings.settings_schema.has_key('grab-throw-mirror')) { const screen = new Adw.PreferencesGroup({title: 'The phone’s screen here', description: 'Needs scrcpy, and Wireless debugging on the phone'}); page.add(screen); screen.add(this._shortcut(window, settings, 'grab-throw-mirror', 'Shortcut', '')); }
    const whose = new Adw.PreferencesGroup({title: 'Whose hand', description: 'A camera can tell hands apart, not prove who somebody is'}); page.add(whose);
    const same = new Adw.SwitchRow({title: 'Only the hand that grabbed can put it down', subtitle: 'Or the hand it was given to with a fist bump', active: conf.same_hand !== false});
    same.connect('notify::active', () => { keep({same_hand: same.active ? undefined : false}); }); whose.add(same);
    for (const [title, subtitle, way] of [['Teach the laptop my hand', 'Half a minute. Only numbers are kept', 'laptop'], ['Teach the phone my hand', '', 'phone'], ['Forget my hand', '', 'forget']]) {
      const r = new Adw.ActionRow({title, subtitle, activatable: true}); whose.add(r); r.connect('activated', () => { try { Gio.Subprocess.new([`${home}/.venv/bin/python`, `${home}/athena`, 'teach.py', way], Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE); } catch (e) { window.add_toast(new Adw.Toast({title: e.message})); } });
    }
    const beep = new Adw.SwitchRow({title: 'Sounds', subtitle: 'When off, a small sign shows that the camera is on', active: conf.sounds !== false});
    beep.connect('notify::active', () => keep({sounds: beep.active ? undefined : false})); more.add(beep);
    const light = new Adw.SwitchRow({title: 'Light in the dark', subtitle: 'The flash of the camera phone and the screen of the other phone', active: conf.light !== false});
    light.connect('notify::active', () => keep({light: light.active ? undefined : false})); more.add(light);

    const fresh = new Adw.SwitchRow({title: 'Look for updates', subtitle: 'Asks GitHub once a day. Nothing about you is sent', active: conf.updates !== false});
    fresh.connect('notify::active', () => keep({updates: fresh.active ? undefined : false})); more.add(fresh); this._ready(more, home);
  }

  /** A row with a button while a newer version waits, for whoever missed the notice. */
  _ready(group, home) {
    let v = ''; try { v = JSON.parse(new TextDecoder().decode(GLib.file_get_contents(GLib.build_filenamev([GLib.get_home_dir(), '.cache', 'grab-throw', 'update.json']))[1])).new ?? ''; } catch { /* never looked */ }
    if (!v) return;
    const row = new Adw.ActionRow({title: `Athena ${v.slice(1)} is there`}), go = new Gtk.Button({label: 'Update', valign: Gtk.Align.CENTER, css_classes: ['suggested-action']});
    go.connect('clicked', () => { go.sensitive = false; row.subtitle = 'A notice tells you when it is done'; Gio.Subprocess.new([`${home}/.venv/bin/python`, `${home}/athena`, 'update.py', 'now'], Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE); });
    row.add_suffix(go); group.add(row);
  }

  _shortcut(window, settings, KEY, title, subtitle) {
    const row = new Adw.ActionRow({title, subtitle, activatable: true});
    const label = new Gtk.ShortcutLabel({valign: Gtk.Align.CENTER, disabled_text: 'Not set'}), reset = new Gtk.Button({icon_name: 'edit-undo-symbolic', tooltip_text: 'As it was', valign: Gtk.Align.CENTER, css_classes: ['flat']});
    const draw = () => { label.accelerator = settings.get_strv(KEY)[0] ?? ''; reset.visible = settings.get_user_value(KEY) !== null; };
    settings.connect(`changed::${KEY}`, draw); draw(); reset.connect('clicked', () => settings.reset(KEY)); row.add_suffix(label); row.add_suffix(reset);
    row.connect('activated', () => {
      const ask = new Adw.Window({modal: true, transient_for: window, default_width: 380, default_height: 200, title: 'Shortcut', resizable: false});
      const box = new Adw.ToolbarView(); box.add_top_bar(new Adw.HeaderBar()); box.content = new Adw.StatusPage({title: 'Press the new keys', description: 'Esc leaves it as it is', css_classes: ['compact']}); ask.content = box;
      const keys = new Gtk.EventControllerKey({propagation_phase: Gtk.PropagationPhase.CAPTURE}); ask.add_controller(keys);
      keys.connect('key-pressed', (_k, val, code, state) => {
        const mask = state & Gtk.accelerator_get_default_mod_mask() & ~Gdk.ModifierType.LOCK_MASK;
        if (!mask && val === Gdk.KEY_Escape) { ask.close(); return Gdk.EVENT_STOP; }
        const alone = !(mask & (Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK)) && !(val >= Gdk.KEY_F1 && val <= Gdk.KEY_F35);   // a bare letter would be lost for typing
        if (alone || !Gtk.accelerator_valid(val, mask)) return Gdk.EVENT_STOP;
        settings.set_strv(KEY, [Gtk.accelerator_name_with_keycode(null, val, code, mask)]); ask.close(); return Gdk.EVENT_STOP;
      });
      ask.connect('map', () => ask.get_surface().inhibit_system_shortcuts?.(null)); ask.present();
    });
    return row;
  }
}
