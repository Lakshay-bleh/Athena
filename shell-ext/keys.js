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
const EDIT = {a: 'all', c: 'copy', v: 'paste', x: 'cut', z: 'undo'};

// does the grab have the keyboard? Since GNOME 51 it has all or nothing, and GrabState is gone
const holds = (grab) => Clutter.GrabState ? (grab.get_seat_state?.() & Clutter.GrabState.KEYBOARD) !== 0 : !grab.is_revoked?.();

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

  /** The whole screen dims, with the phone's shape in the middle. The pointer in it is the pointer there. */
  _take(m) {
    const a = Main.layoutManager.primaryMonitor, high = Math.round(a.height * .62), ratio = Math.min(2, Math.max(.3, m.ratio || .46)), wide = Math.round(high * ratio);
    const all = this._all = new St.Widget({reactive: true, can_focus: true, x: 0, y: 0, width: global.stage.width, height: global.stage.height, style: 'background-color: rgba(28,20,25,.72);', accessible_name: 'Keyboard and mouse are on the phone'});
    const words = (text, size) => new St.Label({text, style: `color: #FFF6F1; font-family: "Patrick Hand", sans-serif; font-size: ${size}px; text-align: center;`});
    this._how = 'Hold Esc to leave. Esc is back, the middle button goes home.';
    const top = words(m.text, 30), low = this._hint = words(this._how, 20);
    this._phone = new St.Widget({width: wide, height: high, x: Math.round(a.x + (a.width - wide) / 2), y: Math.round(a.y + (a.height - high) / 2), style: 'background-color: rgba(255,246,241,.10); border: 4px solid #FF9DB5; border-radius: 30px;'});
    [this._phone, top, low].forEach((c) => all.add_child(c)); Main.uiGroup.add_child(all);
    for (const [l, y] of [[top, this._phone.y - 62], [low, this._phone.y + high + 22]]) { const put = () => l.set_position(Math.round(a.x + (a.width - l.width) / 2), y); l.connect('notify::width', put); put(); }
    this._grab = Main.pushModal(all, {actionMode: Shell.ActionMode.POPUP});
    if (!this._grab || !holds(this._grab)) return false;
    all.grab_key_focus(); all.connect('event', (_a, e) => this._event(e));
    global.stage.set_key_focus(all); this.on = true; return true;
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
    this._all?.destroy(); this._all = this._phone = this._hint = null;
    try { this._in?.close(null); } catch { /* it ended first */ } this._in = null;
    if (!p) return;
    this._sign(''); if (why) this._later(() => { this._sign(why); this._later(() => this._sign('')); }, 400);   // after the program is gone, which clears the sign too
  }

  destroy() { this.end(); if (this._wait) GLib.source_remove(this._wait); this._wait = 0; }
}
