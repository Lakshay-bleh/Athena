// Notes only WHEN something was copied. Clipboard and window are read only when the shortcut is pressed.
import Gio from 'gi://Gio';
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as Photo from 'resource:///org/gnome/shell/ui/screenshot.js';

const CLIP = St.ClipboardType.CLIPBOARD;
const backend = () => Clutter.get_default_backend?.() ?? global.stage.context.get_backend();   // the first is gone since GNOME 51
const now = () => GLib.get_monotonic_time() / 1e6;

/** What a sign in hand mode presses. Page Up and Page Down are what a presenter's clicker sends, so every slide show knows them. */
const PRESS = {next: Clutter.KEY_Page_Down, previous: Clutter.KEY_Page_Up, louder: Clutter.KEY_AudioRaiseVolume, quieter: Clutter.KEY_AudioLowerVolume, play: Clutter.KEY_AudioPlay};

const soon = (p, ms) => Promise.race([p, new Promise((ok) => GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => { ok(null); return GLib.SOURCE_REMOVE; }))]);

export default class GrabThrow {
  constructor(base, card, undo, board, away, keys, shown) { this._showns = shown; this._typings = keys; this._undos = undo; this._boards = board; this._aways = away; this.getSettings = () => base.getSettings(); this._cards = card; }
  enable() {
    this._settings = this.getSettings();
    try { // drop the temporary shortcut used before the first login
      const keys = new Gio.Settings({schema_id: 'org.gnome.settings-daemon.plugins.media-keys'});
      const list = keys.get_strv('custom-keybindings');
      if (list.some((k) => /\/grab-throw(-temp)?\/$/.test(k))) keys.set_strv('custom-keybindings', list.filter((k) => !/\/grab-throw(-temp)?\/$/.test(k)));
    } catch (e) { logError(e, 'grab-throw'); }
    this._card = new this._cards.Card(GLib.build_filenamev([GLib.get_user_runtime_dir(), 'grab-throw', 'card.sock']));
    this._typing = this._typings ? new this._typings.Keys((flags) => this._spawn(flags, 'keys.py'), (text) => this._card?.sign(text)) : null;
    this._card.press = (way) => this._press(way === 'keys' ? way : null).catch((e) => logError(e, 'grab-throw'));
    this._card.copy = (text) => { const set = () => St.Clipboard.get_default().set_text(CLIP, text); if (this._board) this._board.quietly(set, text); else set(); this._copiedAt = null; return true; };   // it came from the phone, so it is no copy of the laptop's to throw next
    this._card.hand = (act) => this._hand(act);
    this._card.touch = (m) => this._touch(m);
    this._card.shown = this._showns ? (text, stopped) => new this._showns.Shown(text, stopped) : null;
    try { this._wait(); } catch (e) { logError(e, 'grab-throw'); }
    this._card.fill = (set) => { if (this._board) this._board.quietly(set, this._board._last); else set(); this._copiedAt = null; };
    this._board = this._boards ? new this._boards.Board() : null; this._away = this._aways ? new this._aways.Away(this._boards) : null;
    this._undo = this._undos ? new this._undos.Undo(this._settings) : null; this._card.undo = (conn, m) => this._undo?.ask(conn, m) ?? (this._undo ? undefined : false);
    this._selection = global.display.get_selection();
    // Its own place in the queue for the processor, before background jobs. Only while a throw runs, and only where systemd is there.
    this._first = [];
    const first = ['systemd-run', '--user', '--scope', '--quiet', '--collect', '--slice=athena.slice'], quiet = Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE;
    try {
      Gio.Subprocess.new([...first, 'systemctl', '--user', 'set-property', '--runtime', 'athena.slice', 'CPUWeight=10000'], quiet)
        .wait_check_async(null, (p, r) => { try { if (p.wait_check_finish(r) && this._settings) this._first = first; } catch { /* then it waits its turn like the rest */ } });
    } catch { /* no systemd here */ }
    this._ownerId = this._selection.connect('owner-changed', (_s, type) => {
      if (type === Meta.SelectionType.SELECTION_CLIPBOARD) this._copiedAt = now();
    });
    this._front_ = global.display.focus_window; this._frontAt = now();
    this._focusId = global.display.connect('notify::focus-window', () => {   // nothing in focus is only a moment between two windows
      const w = global.display.focus_window; if (w && w !== this._front_) { this._front_ = w; this._frontAt = now(); }
    });
    // the name must be unique: Ubuntu's dock also has one called 'shortcut'
    this._keys = Object.entries({'grab-throw-start': null, 'grab-throw-all': 'all', 'grab-throw-send': 'send', 'grab-throw-fetch': 'fetch', 'grab-throw-hands': 'hands', 'grab-throw-keys': 'keys', 'grab-throw-mirror': 'mirror'}).filter(([k]) => this._settings.settings_schema.has_key(k));   // GNOME stops altogether on a key it doesn't know
    for (const [k, way] of this._keys) Main.wm.addKeybinding(k, this._settings, Meta.KeyBindingFlags.IGNORE_AUTOREPEAT,
      Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW | (way === 'keys' ? Shell.ActionMode.POPUP : 0), () => this._press(way).catch((e) => logError(e, 'grab-throw')));
  }

  /** Throws that still wait for the phone go on waiting after a restart. */
  _wait() {
    if (!GLib.file_test(`${GLib.get_user_data_dir()}/athena/waiting.json`, GLib.FileTest.EXISTS)) return;
    let home = `${GLib.get_home_dir()}/code/grab-throw`;
    try { home = new TextDecoder().decode(GLib.file_get_contents(`${GLib.get_user_config_dir()}/grab-throw/folder`)[1]).trim() || home; } catch { /* installed before the folder was noted */ }
    if (GLib.file_test(`${home}/athena/later.py`, GLib.FileTest.EXISTS)) Gio.Subprocess.new([`${home}/.venv/bin/python`, `${home}/athena`, 'later.py'], Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE);
  }

  disable() {
    this._typing?.destroy(); this._typing = null; this._undo?.destroy(); this._board?.destroy(); this._away?.destroy(); this._undo = this._board = this._away = null; this._card.destroy(); this._card = this._keyboard = this._wheel = null; this._holds = null;
    this._keys.forEach(([k]) => Main.wm.removeKeybinding(k));
    this._selection.disconnect(this._ownerId); global.display.disconnect(this._focusId); this._front_ = null;
    this._selection = this._settings = null;
  }

  _text() {
    return new Promise((ok) => St.Clipboard.get_default().get_text(CLIP, (_c, t) => ok(t)));
  }

  _bytes(mime) {
    return new Promise((ok) => St.Clipboard.get_default().get_content(CLIP, mime, (_c, b) => ok(b?.get_data() ?? null)));
  }

  _spawn(flags, file, ...args) {
    let home = `${GLib.get_home_dir()}/code/grab-throw`;
    try { home = new TextDecoder().decode(GLib.file_get_contents(`${GLib.get_user_config_dir()}/grab-throw/folder`)[1]).trim() || home; } catch { /* installed before the folder was noted */ }
    const p = Gio.Subprocess.new([...this._first, `${home}/.venv/bin/python`, `${home}/athena`, file, ...args],
      flags);
    if (file === 'mirror.py') return p;   // it stays as long as its window, and has no camera
    this._running = (this._running ?? 0) + 1; p.wait_async(null, () => { if (--this._running === 0) this._card?.sign(''); });   // no program, no camera, no sign
    return p;
  }

  _run(...what) { return this._spawn(Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE, ...what); }

  /** One sign in hand mode. False when nothing in front could take it. */
  _hand(act) {
    if (Main.actionMode !== Shell.ActionMode.NORMAL) return false;
    const seat = backend().get_default_seat(), time = GLib.get_monotonic_time();
    if (act in PRESS) {
      this._keyboard ??= seat.create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
      this._keyboard.notify_keyval(time, PRESS[act], Clutter.KeyState.PRESSED); this._keyboard.notify_keyval(time + 1000, PRESS[act], Clutter.KeyState.RELEASED); return true;
    }
    if (act === 'scroll up' || act === 'scroll down') {
      const f = this._cards.front()?.get_frame_rect(), [x, y] = global.get_pointer(); if (!f) return false;
      this._wheel ??= seat.create_virtual_device(Clutter.InputDeviceType.POINTER_DEVICE);
      if (x < f.x || y < f.y || x >= f.x + f.width || y >= f.y + f.height) this._wheel.notify_absolute_motion(time, f.x + f.width / 2, f.y + f.height / 2);   // the wheel turns whatever is under the pointer
      this._wheel.notify_discrete_scroll(time + 1000, act === 'scroll up' ? Clutter.ScrollDirection.UP : Clutter.ScrollDirection.DOWN, Clutter.ScrollSource.WHEEL); return true;
    }
    if (act === 'mirror') { this._run('mirror.py'); return true; }
    if (act === 'screenshot') { this._photo().catch((e) => logError(e, 'grab-throw')); return true; }
    return false;
  }

  /** The phone's finger and its keys, already looked through by remote.py. False when nothing could take it. */
  _touch(m) {
    const seat = backend().get_default_seat(), time = GLib.get_monotonic_time(), {PRESSED, RELEASED} = Clutter.KeyState;
    this._wheel ??= seat.create_virtual_device(Clutter.InputDeviceType.POINTER_DEVICE);
    this._keyboard ??= seat.create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
    const button = (which, down) => { this._wheel.notify_button(time, which, down ? Clutter.ButtonState.PRESSED : Clutter.ButtonState.RELEASED); this._holds = down ? which : null; };
    const key = (k) => { this._keyboard.notify_keyval(time, k, PRESSED); this._keyboard.notify_keyval(time + 1000, k, RELEASED); };
    if (m.end) { if (this._holds) button(this._holds, false); }   // the phone went away while it dragged something
    else if (m.at) { const a = Main.layoutManager.primaryMonitor; if (!a) return false; this._wheel.notify_absolute_motion(time, a.x + m.at[0] * (a.width - 1), a.y + m.at[1] * (a.height - 1)); }   // the screen that screencast.py shows
    else if (m.move) this._wheel.notify_relative_motion(time, ...m.move);
    else if (m.scroll) this._wheel.notify_scroll_continuous(time, ...m.scroll, Clutter.ScrollSource.FINGER, Clutter.ScrollFinishFlags.NONE);
    else if (m.button) {
      const which = {left: Clutter.BUTTON_PRIMARY, right: Clutter.BUTTON_SECONDARY, middle: Clutter.BUTTON_MIDDLE}[m.button];
      if (m.is !== 'up') button(which, true);
      if (m.is !== 'down') button(which, false);
    } else if (m.key) key(Clutter[`KEY_${m.key}`]);
    else if (m.text) {
      if (Main.inputMethod?.currentFocus) Main.inputMethod.commit(m.text);   // also letters that this keyboard doesn't have
      else for (const c of m.text) key(Clutter.unicode_to_keysym(c.codePointAt(0)));
    }
    return true;
  }

  /** The same screenshot the keyboard's key takes, without the small card in it. */
  async _photo() {
    const sign = this._card?._sign; sign?.hide();
    try { const [content, scale] = await new Shell.Screenshot().screenshot_stage_to_content(); await Photo.captureScreenshot(content.get_texture(), null, scale, null); }
    finally { if (this._card?._sign === sign) sign?.show(); }
  }

  /** way: send or fetch without a hand; else the camera watches for one. */
  async _press(way) {
    if (way === 'keys') { this._typing?.toggle(); return; }
    if (way === 'mirror') { this._run('mirror.py'); return; }
    this._typing?.end();   // a throw needs the screen
    if (way === 'hands') { this._run('control.py'); return; }   // it needs neither the window nor the clipboard
    const win = this._cards.front(); this._card?.target(win);
    const p = this._run('throw.py', ...way ? [way] : []);
    // In three parts, so a slow clipboard or a failed picture never hides what is in front.
    const tell = (m) => { try { p.get_stdin_pipe().write_all(`${JSON.stringify(m)}\n`, null); } catch { /* it was cancelled */ } };
    let bad = null; const all = async (f) => { try { return await f(); } catch (e) { logError(e, 'grab-throw'); bad = String(e); return {}; } };
    const dir = this._dir(), stamp = Date.now();
    tell(await all(async () => this._front(win)));
    const shot = all(() => this._shot(win, dir, stamp));
    const copied = {...await all(() => this._copied(dir, stamp)), told: true};
    if (copied.clip_text?.length > 20000) { const {clip_text: text, ...rest} = copied; tell({...rest, told: false}); p.communicate_utf8_async(`${JSON.stringify({clip_text: text, told: true})}\n${JSON.stringify({...await shot, bad})}\n`, null, null); return; }
    tell(copied); tell({...await shot, bad});
    p.get_stdin_pipe().close(null);
  }

  _dir() { const dir = GLib.build_filenamev([GLib.get_user_runtime_dir(), 'grab-throw']); GLib.mkdir_with_parents(dir, 0o700); return dir; }

  /** Everything at once; the tests use this. */
  async _look(win) { const dir = this._dir(), stamp = Date.now(); return {...this._front(win), ...await this._copied(dir, stamp), ...await this._shot(win, dir, stamp)}; }

  _front(win) {
    const app = win ? Shell.WindowTracker.get_default().get_window_app(win) : null;
    return {wm_class: win?.get_wm_class() || win?.get_gtk_application_id() || app?.get_id()?.replace(/\.desktop$/, '') || '', title: win?.get_title() ?? '', pid: win?.get_pid() ?? 0, num: Number(win?.get_id() ?? 0), app: app?.get_name() ?? '', app_id: app?.get_id() ?? '',
      windows: this._cards.visible().map((w) => w.get_title() ?? ''), fresh: true};
  }

  async _shot(win, dir, stamp) {
    if (!win) return {};
    const f = `${dir}/screen-${stamp}.png`; return await this._card._picture(win, f) ? {shot: f} : {};
  }

  async _copied(dir, stamp) {
    const ctx = {};
    const types = St.Clipboard.get_default().get_mimetypes(CLIP);
    if (types.length && !types.includes('x-kde-passwordManagerHint')) {
      if (this._copiedAt) { ctx.clip_age = now() - this._copiedAt; ctx.copy_id = String(this._copiedAt); ctx.front_age = now() - this._frontAt; }
      if (types.includes('text/uri-list')) {
        const b = await soon(this._bytes('text/uri-list'), 700);
        ctx.clip_uris = b ? new TextDecoder().decode(b).split(/\r?\n/).filter((l) => l && !l.startsWith('#')) : [];
      } else if (types.includes('image/png')) {
        const b = await soon(this._bytes('image/png'), 700);
        if (b) { ctx.clip_image = `${dir}/copied-${stamp}.png`; GLib.file_set_contents_full(ctx.clip_image, b, GLib.FileSetContentsFlags.NONE, 0o600); }
      } else ctx.clip_text = await soon(this._text(), 700);   // some apps never answer
    }
    return ctx;
  }
}
