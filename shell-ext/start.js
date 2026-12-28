// Notes only WHEN something was copied. Clipboard and window are read only when the shortcut is pressed.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const CLIP = St.ClipboardType.CLIPBOARD;
const now = () => GLib.get_monotonic_time() / 1e6;

const soon = (p, ms) => Promise.race([p, new Promise((ok) => GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => { ok(null); return GLib.SOURCE_REMOVE; }))]);

export default class GrabThrow {
  constructor(base, card) { this.getSettings = () => base.getSettings(); this._cards = card; }
  enable() {
    this._settings = this.getSettings();
    try { // drop the temporary shortcut used before the first login
      const keys = new Gio.Settings({schema_id: 'org.gnome.settings-daemon.plugins.media-keys'});
      const list = keys.get_strv('custom-keybindings');
      if (list.some((k) => /\/grab-throw(-temp)?\/$/.test(k))) keys.set_strv('custom-keybindings', list.filter((k) => !/\/grab-throw(-temp)?\/$/.test(k)));
    } catch (e) { logError(e, 'grab-throw'); }
    this._card = new this._cards.Card(GLib.build_filenamev([GLib.get_user_runtime_dir(), 'grab-throw', 'card.sock']));
    this._selection = global.display.get_selection();
    this._ownerId = this._selection.connect('owner-changed', (_s, type) => {
      if (type === Meta.SelectionType.SELECTION_CLIPBOARD) this._copiedAt = now();
    });
    // the name must be unique: Ubuntu's dock also has one called 'shortcut'
    Main.wm.addKeybinding('grab-throw-start', this._settings, Meta.KeyBindingFlags.IGNORE_AUTOREPEAT,
      Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW, () => this._press().catch((e) => logError(e, 'grab-throw')));
  }

  disable() {
    this._card.destroy(); this._card = null;
    Main.wm.removeKeybinding('grab-throw-start');
    this._selection.disconnect(this._ownerId);
    this._selection = this._settings = null;
  }

  _text() {
    return new Promise((ok) => St.Clipboard.get_default().get_text(CLIP, (_c, t) => ok(t)));
  }

  _bytes(mime) {
    return new Promise((ok) => St.Clipboard.get_default().get_content(CLIP, mime, (_c, b) => ok(b?.get_data() ?? null)));
  }

  async _press() {
    const win = this._cards.front(); this._card?.target(win);
    let home = `${GLib.get_home_dir()}/code/grab-throw`;
    try { home = new TextDecoder().decode(GLib.file_get_contents(`${GLib.get_user_config_dir()}/grab-throw/folder`)[1]).trim() || home; } catch { /* installed before the folder was noted */ }
    const p = Gio.Subprocess.new([`${home}/.venv/bin/python`, `${home}/throw.py`],
      Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE);
    let ctx = {};
    try { ctx = await this._look(win); } catch (e) { logError(e, 'grab-throw'); }
    p.communicate_utf8_async(JSON.stringify(ctx), null, null);
  }

  async _look(win) {
    const dir = GLib.build_filenamev([GLib.get_user_runtime_dir(), 'grab-throw']);
    GLib.mkdir_with_parents(dir, 0o700);
    const stamp = Date.now();
    const ctx = {wm_class: win?.get_wm_class() ?? '', title: win?.get_title() ?? '', pid: win?.get_pid() ?? 0,
      windows: this._cards.visible().map((w) => w.get_title() ?? ''), fresh: true};
    const shot = win ? this._card._picture(win, `${dir}/screen-${stamp}.png`).catch((e) => { logError(e, 'grab-throw screenshot'); return false; }) : null;
    const types = St.Clipboard.get_default().get_mimetypes(CLIP);
    if (types.length && !types.includes('x-kde-passwordManagerHint')) {
      if (this._copiedAt) { ctx.clip_age = now() - this._copiedAt; ctx.copy_id = String(this._copiedAt); }
      if (types.includes('text/uri-list')) {
        const b = await soon(this._bytes('text/uri-list'), 700);
        ctx.clip_uris = b ? new TextDecoder().decode(b).split(/\r?\n/).filter((l) => l && !l.startsWith('#')) : [];
      } else if (types.includes('image/png')) {
        const b = await soon(this._bytes('image/png'), 700);
        if (b) { ctx.clip_image = `${dir}/copied-${stamp}.png`; GLib.file_set_contents_full(ctx.clip_image, b, GLib.FileSetContentsFlags.NONE, 0o600); }
      } else ctx.clip_text = await soon(this._text(), 700);   // some apps never answer
    }
    if (await shot) ctx.shot = `${dir}/screen-${stamp}.png`;
    return ctx;
  }
}
