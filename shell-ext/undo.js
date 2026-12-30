// "Undo" for a moment after a throw: on the screen, and as Super+Shift+G. undo.py asks for it and does the rest.
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const KEY = 'grab-throw-undo', REMEMBER = 120e6;   // microseconds a new window is remembered

export class Undo {
  constructor(settings) {
    this._settings = settings; this._new = [];
    this._id = global.display.connect('window-created', (_d, w) => {
      const now = GLib.get_monotonic_time(); this._new = this._new.filter((n) => now - n.at < REMEMBER); this._new.push({w, at: now});
      w.connect('unmanaged', () => { this._new = this._new.filter((n) => n.w !== w); });
    });
  }

  destroy() { this._over(false); global.display.disconnect(this._id); this._new = []; }

  /** undo-offer: shows it, and answers once, when it was pressed or nobody wanted it. opened: so many seconds ago something began to open here; undo closes its window. */
  ask(conn, m) {
    if (m.do === 'undo-press') { const on = !!this._chip; if (on) this._over(true); return on; }
    if (m.do !== 'undo-offer' || Main.sessionMode.isLocked) return false;
    this._over(false);
    this._since = m.opened === undefined ? 0 : GLib.get_monotonic_time() - m.opened * 1e6;
    this._tell = (pressed, closed) => { try { conn.get_output_stream().write(`${JSON.stringify({ok: pressed, closed})}\n`, null); } catch { /* gone */ } };

    const b = this._chip = new St.Button({label: 'Undo', reactive: true, can_focus: true, track_hover: true, accessible_name: 'Undo the throw',
      style: 'background-color: #FFE08A; color: #3B1F33; border: 2px solid #3B1F33; border-radius: 22px; padding: 9px 26px; font-family: "Patrick Hand", sans-serif; font-size: 20px;'});
    b.connect('clicked', () => this._over(true));
    Main.layoutManager.addTopChrome(b);
    const a = Main.layoutManager.getWorkAreaForMonitor(Main.layoutManager.primaryIndex), [, w] = b.get_preferred_width(-1), [, h] = b.get_preferred_height(-1);
    b.set_position(Math.round(a.x + (a.width - w) / 2), Math.round(a.y + a.height - h - 42));
    b.opacity = 0; b.ease({opacity: 255, duration: 180, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
    if (this._settings.settings_schema.has_key(KEY)) this._key = Main.wm.addKeybinding(KEY, this._settings, Meta.KeyBindingFlags.IGNORE_AUTOREPEAT, Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW, () => this._over(true)) !== Meta.KeyBindingAction.NONE;
    this._late = GLib.timeout_add(GLib.PRIORITY_DEFAULT, (m.seconds ?? 10) * 1000, () => { this._late = 0; this._over(false); return GLib.SOURCE_REMOVE; });
    return undefined;
  }

  _over(pressed) {
    if (!this._chip) return;
    if (this._late) GLib.source_remove(this._late); this._late = 0;
    if (this._key) Main.wm.removeKeybinding(KEY); this._key = false;
    this._chip.destroy(); this._chip = null;
    const w = pressed && this._since ? this._new.filter((n) => n.at >= this._since).map((n) => n.w).find((x) => x.get_window_type() === Meta.WindowType.NORMAL && !x.is_skip_taskbar()) : null;   // the first one since, never one that was there before
    w?.delete(global.get_current_time());   // politely, so a program can still ask about unsaved work
    this._tell(pressed, !!w); this._tell = null;
  }
}
