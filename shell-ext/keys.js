// This keyboard and mouse on the phone. While it is on, nothing here gets a key or a click: they all go to keys.py, which passes them on. Nothing is kept.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const HOLD = 700;   // ms Escape is held to leave; a short one is "back" on the phone
const {CONTROL_MASK, MOD1_MASK, SUPER_MASK, MOD4_MASK} = Clutter.ModifierType;
/** Keys that aren't text, by the name the phone knows. */
const NAMED = Object.fromEntries(['BackSpace', 'Delete', 'Return', 'Left', 'Right', 'Up', 'Down', 'Home', 'End', 'Tab', 'Page_Up', 'Page_Down'].map((k) => [Clutter[`KEY_${k}`], k]));
NAMED[Clutter.KEY_KP_Enter] = 'Return'; NAMED[Clutter.KEY_ISO_Left_Tab] = 'Tab';
const SCREEN = 'Your phone';   // the window of mirror.py
const EDIT = {a: 'all', c: 'copy', v: 'paste', x: 'cut', z: 'undo'};

// does the grab have the keyboard? Since GNOME 51 it has all or nothing, and GrabState is gone
const holds = (grab) => Clutter.GrabState ? (grab.get_seat_state?.() & Clutter.GrabState.KEYBOARD) !== 0 : !grab.is_revoked?.();

/** The phone's picture in a window of this size: it fills it below the title bar, and turned phones turn the picture. bar: the height of that bar, or null when nobody says. last: what it was when the picture filled the window. */
export function fit(f, bar, ratio, last = 37) {
  const tall = (r) => f.height - f.width / r, likely = (h) => h > 20 && h < 64;   // a title bar
  const r = !likely(tall(ratio)) && (likely(tall(1 / ratio)) || bar === 0 && Math.abs(tall(1 / ratio)) < 3) ? 1 / ratio : ratio;   // a turned phone gives its window the other shape
  const top = bar ?? (likely(tall(r)) ? tall(r) : Math.min(last, Math.max(0, f.height - 40))), high = f.height - top;
  const w = Math.min(f.width, high * r), h = Math.min(high, f.width / r);
  return {x: Math.round(f.x + (f.width - w) / 2), y: Math.round(f.y + top + (high - h) / 2), width: Math.round(w), height: Math.round(h), top: bar === null && likely(tall(r)) ? top : 0};
}

export class Keys {
  /** start: runs keys.py with these flags; sign: the small line at the top. */
  constructor(start, sign) { this._start = start; this._sign = sign; this.on = false; }

  toggle() { if (this._p) this.end(); else this._begin(); }

  _begin() {
    if (Main.sessionMode.isLocked || Main.modalCount > 0) return;
    const p = this._p = this._start(Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE);
    this._in = p.get_stdin_pipe(); this._sign('Calling the phone');
    const out = new Gio.DataInputStream({base_stream: p.get_stdout_pipe()});
    const next = () => out.read_line_async(GLib.PRIORITY_DEFAULT, null, (s, r) => {
      let line = null; try { [line] = s.read_line_finish_utf8(r); } catch { /* it ended */ }
      if (this._p !== p) return;
      if (line === null) { this.end(); return; }
      try { this._hear(JSON.parse(line)); } catch (e) { logError(e, 'athena keys'); }
      next();
    });
    next();
  }

  _hear(m) {
    if (m.t === 'on') { this._sign(''); if (!this._take(m)) this.end('Something else has the keyboard. Close it and try again.'); }
    else if (m.t === 'why' && this._hint) { this._hint.text = m.text; this._later(() => { if (this._hint) this._hint.text = this._how; }); }
    else if (m.t === 'over') this.end(m.text);
  }

  _later(f, ms = 4000) { if (this._wait) GLib.source_remove(this._wait); this._wait = GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => { this._wait = 0; f(); return GLib.SOURCE_REMOVE; }); }

  /** The screen dims around the phone. Where the phone's screen is already in a window here, the frame lies exactly on its picture and goes along with it;
   *  else there is the phone's shape in the middle. The pointer in it is the pointer there. */
  _take(m) {
    const all = this._all = new St.Widget({reactive: true, can_focus: true, x: 0, y: 0, width: global.stage.width, height: global.stage.height, accessible_name: 'Keyboard and mouse are on the phone'});
    const words = (text, size) => { const l = new St.Label({text, style: `color: #FFF6F1; font-family: "Patrick Hand", sans-serif; font-size: ${size}px; text-align: center;`}); l.clutter_text.line_wrap = true; return l; };
    this._how = 'Hold Esc to leave. Esc is back, the middle button goes home.'; this._ratio = Math.min(3, Math.max(.3, m.ratio || .46));
    this._dark = [0, 1, 2, 3].map(() => new St.Widget({style: 'background-color: rgba(28,20,25,.72);'}));
    this._top = words(m.text, 30); this._hint = words(this._how, 20); this._edge = new St.Widget();
    [...this._dark, this._edge, this._top, this._hint].forEach((c) => all.add_child(c)); Main.uiGroup.add_child(all);
    const win = this._win = global.get_window_actors().map((w) => w.meta_window).find((w) => w.title === SCREEN && /scrcpy/i.test(`${w.get_wm_class()} ${w.get_sandboxed_app_id?.() ?? ''}`) && !w.minimized) ?? null;
    if (win) { win.activate(global.get_current_time()); this._follows = [win.connect('position-changed', () => this._lay()), win.connect('size-changed', () => this._lay()), win.connect('unmanaged', () => { this._win = null; this._follows = []; this._lay(); })]; }
    this._lay(); [this._top, this._hint].forEach((l) => l.connect('notify::height', () => this._lay()));
    this._grab = Main.pushModal(all, {actionMode: Shell.ActionMode.POPUP});
    if (!this._grab || !holds(this._grab)) return false;
    all.grab_key_focus(); all.connect('event', (_a, e) => this._event(e));
    global.stage.set_key_focus(all); this.on = true; return true;
  }

  /** Where the phone's picture is: in its window without the title bar, or the middle of the screen. */
  _place() {
    if (!this._win) { const a = Main.layoutManager.primaryMonitor, high = Math.round(a.height * .62), wide = Math.round(high * Math.min(2, this._ratio)); return {x: Math.round(a.x + (a.width - wide) / 2), y: Math.round(a.y + (a.height - high) / 2), width: wide, height: high}; }
    const f = this._win.get_frame_rect(), inner = this._win.frame_rect_to_client_rect(f), bar = f.height - inner.height;   // the desktop's own title bar is known, one the window draws itself is not
    const at = fit(f, this._win.fullscreen ? 0 : bar > 0 && bar < 90 ? bar : null, this._ratio, this._bar);
    if (at.top) this._bar = at.top;
    return at;
  }

  _lay() {
    if (!this._all || this._laying) return;
    this._laying = true;
    try {
      const f = this._phone = this._place(), W = global.stage.width, H = global.stage.height, put = (c, x, y, w, h) => { c.set_position(x, y); c.set_size(Math.max(0, w), Math.max(0, h)); };
      put(this._dark[0], 0, 0, W, f.y); put(this._dark[1], 0, f.y + f.height, W, H - f.y - f.height); put(this._dark[2], 0, f.y, f.x, f.height); put(this._dark[3], f.x + f.width, f.y, W - f.x - f.width, f.height);
      const b = 4; put(this._edge, f.x - b, f.y - b, f.width + 2 * b, f.height + 2 * b);   // around the picture, never on it
      this._edge.style = this._win ? `border: ${b}px solid #FF9DB5;` : `background-color: rgba(255,246,241,.10); border: ${b}px solid #FF9DB5; border-radius: 30px;`;
      const a = Main.layoutManager.monitors.find((n) => f.x + f.width / 2 >= n.x && f.x + f.width / 2 < n.x + n.width && f.y + f.height / 2 >= n.y && f.y + f.height / 2 < n.y + n.height) ?? Main.layoutManager.primaryMonitor;
      const up = f.y - a.y > 130 && a.y + a.height - f.y - f.height > 70, left = f.x - a.x, right = a.x + a.width - f.x - f.width, side = Math.max(left, right);
      const wide = up || side < 220 ? Math.min(a.width - 40, 620) : Math.min(side - 60, 420), x = up || side < 220 ? Math.round(Math.min(a.x + a.width - wide - 20, Math.max(a.x + 20, f.x + (f.width - wide) / 2))) : Math.round(right >= left ? f.x + f.width + (right - wide) / 2 : a.x + (left - wide) / 2);
      for (const l of [this._top, this._hint]) l.width = wide;
      const th = this._top.get_preferred_height(wide)[1], mid = Math.round(a.y + a.height / 2);
      if (up) { this._top.set_position(x, f.y - (this._win ? 64 : 22) - th); this._hint.set_position(x, f.y + f.height + 22); } else { this._top.set_position(x, mid - th - 8); this._hint.set_position(x, mid + 8); }
    } finally { this._laying = false; }
  }

  _say(m) { try { this._in.write_all(`${JSON.stringify(m)}\n`, null); } catch { this.end(); } }

  _at(e) {
    const [x, y] = e.get_coords(), f = this._phone, in_ = (v) => Math.round(Math.min(1, Math.max(0, v)) * 1e4) / 1e4;
    return [in_((x - f.x) / f.width), in_((y - f.y) / f.height)];
  }

  _event(e) {
    const T = Clutter.EventType, type = e.type();
    if (type === T.KEY_PRESS) this._key(e);
    else if (type === T.KEY_RELEASE) { if (e.get_key_symbol() === Clutter.KEY_Escape && this._esc) { GLib.source_remove(this._esc); this._esc = 0; this._say({do: 'back'}); } }
    else if (type === T.MOTION) this._say({m: this._at(e)});
    else if (type === T.BUTTON_PRESS || type === T.BUTTON_RELEASE) {
      const down = type === T.BUTTON_PRESS, b = e.get_button();
      if (b === 1) this._say({[down ? 'down' : 'up']: this._at(e)}); else if (down) this._say({do: b === 3 ? 'back' : 'home'});
    } else if (type === T.SCROLL) {
      if (e.get_flags() & Clutter.EventFlags.FLAG_POINTER_EMULATED) return Clutter.EVENT_STOP;   // a wheel says each turn twice
      const D = Clutter.ScrollDirection, d = e.get_scroll_direction();
      const [x, y] = d === D.SMOOTH ? e.get_scroll_delta() : [d === D.RIGHT ? 1 : d === D.LEFT ? -1 : 0, d === D.DOWN ? 1 : d === D.UP ? -1 : 0];
      if (x || y) this._say({scroll: [...this._at(e), x, y]});
    } else return Clutter.EVENT_PROPAGATE;
    return Clutter.EVENT_STOP;
  }

  _key(e) {
    const k = e.get_key_symbol(), s = e.get_state();
    if (k === Clutter.KEY_Escape) {   // while it is held it repeats; only the first counts
      this._esc ||= GLib.timeout_add(GLib.PRIORITY_DEFAULT, HOLD, () => { this._esc = 0; this.end(); return GLib.SOURCE_REMOVE; }); return;
    }
    if (s & (MOD1_MASK | SUPER_MASK | MOD4_MASK)) return;
    if (s & CONTROL_MASK) { const what = EDIT[String.fromCodePoint(Clutter.keysym_to_unicode(k) || 32).toLowerCase()]; if (what) this._say({edit: what}); return; }
    if (NAMED[k]) { this._say({key: NAMED[k]}); return; }
    const c = Clutter.keysym_to_unicode(k); if (c >= 32 && c !== 127) this._say({text: String.fromCodePoint(c)});
  }

  /** The keyboard is the laptop's again at once, whatever the program or the phone are doing. */
  end(why = '') {
    const p = this._p; this._p = null; this.on = false;
    for (const k of ['_esc', '_wait']) { if (this[k]) GLib.source_remove(this[k]); this[k] = 0; }
    if (this._grab) { try { Main.popModal(this._grab); } catch (e) { logError(e, 'athena keys'); } } this._grab = null;
    for (const id of this._follows ?? []) this._win?.disconnect(id); this._follows = []; this._win = null;
    const all = this._all; this._all = this._phone = this._hint = this._top = this._edge = this._dark = null; all?.destroy();
    try { this._in?.close(null); } catch { /* it ended first */ } this._in = null;
    if (!p) return;
    this._sign(''); if (why) this._later(() => { this._sign(why); this._later(() => this._sign('')); }, 400);   // after the program is gone, which clears the sign too
  }

  destroy() { this.end(); if (this._wait) GLib.source_remove(this._wait); this._wait = 0; }
}
