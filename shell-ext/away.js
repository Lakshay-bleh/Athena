// Locks the laptop when the phone has left, when switched on. It has to be sure: a phone's Wi-Fi naps, and nobody wants to be locked out by that.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const EVERY = 30, GRACE = 300;   // seconds: between two looks, and how long it must have been silent
const now = () => GLib.get_monotonic_time() / 1e6;

/** The rule alone. seen: when the phone last answered, 0 when never since the screen was unlocked. touched: when somebody last used this laptop. */
export const gone = (t, seen, touched, grace = GRACE) => seen > 0 && t - seen >= grace && t - touched >= grace && touched <= seen + EVERY * 2;

export class Away {
  constructor({conf, home}, grace = GRACE, every = EVERY) {
    this._conf = conf; this._home = home; this._grace = grace; this._seen = 0; this._busy = false;
    this._locks = Main.sessionMode.connect('updated', () => { if (Main.sessionMode.isLocked) this._seen = 0; });
    this._id = GLib.timeout_add_seconds(GLib.PRIORITY_LOW, every, () => { this._look().catch((e) => logError(e, 'athena away')); return GLib.SOURCE_CONTINUE; });
  }

  destroy() { GLib.source_remove(this._id); Main.sessionMode.disconnect(this._locks); this._id = 0; }

  _run(argv) {
    return new Promise((ok) => {
      const p = Gio.Subprocess.new(argv, Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE);
      p.wait_async(null, (q, r) => { try { q.wait_finish(r); ok(q.get_if_exited() ? q.get_exit_status() : 2); } catch { ok(2); } });
    });
  }

  _touched() { return now() - global.backend.get_core_idle_monitor().get_idletime() / 1000; }

  /** A film or a call keeps the screen on: somebody is there. */
  _watching() {
    return new Promise((ok) => Gio.DBus.session.call('org.gnome.SessionManager', '/org/gnome/SessionManager', 'org.gnome.SessionManager', 'IsInhibited', new GLib.Variant('(u)', [8]), null, 0, 3000, null,
      (b, r) => { try { ok(b.call_finish(r).deepUnpack()[0]); } catch { ok(false); } }));
  }

  async _look() {
    if (this._busy || this._conf().lock_when_away !== true || Main.sessionMode.isLocked) return;
    this._busy = true;
    try {
      let at = ''; try { at = new TextDecoder().decode(GLib.file_get_contents(`${GLib.get_home_dir()}/.cache/grab-throw/phone-at`)[1]).trim(); } catch { /* never seen */ }
      if (/^[\d.]+$/.test(at) && await this._run(['ping', '-c1', '-W3', at]) === 0) { this._seen = now(); return; }
      if (!gone(now(), this._seen, this._touched(), this._grace) || await this._watching()) return;
      const sure = await this._run([`${this._home()}/.venv/bin/python`, `${this._home()}/athena`, 'asone.py', 'away']);   // half a minute more, and every way there is
      if (sure === 0) { this._seen = now(); return; }
      if (sure === 1 && this._id && gone(now(), this._seen, this._touched(), this._grace)) { this._seen = 0; Main.screenShield?.lock(true); }
    } finally { this._busy = false; }
  }
}
