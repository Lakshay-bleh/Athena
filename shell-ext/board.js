// One clipboard, when switched on: text copied here can be pasted on the phone. What a password manager marks as private stays here.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import St from 'gi://St';

const CLIP = St.ClipboardType.CLIPBOARD, SECRET = 'x-kde-passwordManagerHint', LONGEST = 30000;

/** Athena's settings, read again each time: a copy is rare. */
export const conf = () => {
  try { return JSON.parse(new TextDecoder().decode(GLib.file_get_contents(GLib.build_filenamev([GLib.get_user_config_dir(), 'grab-throw', 'config.json']))[1])); } catch { return {}; }
};
export const home = () => {
  try { return new TextDecoder().decode(GLib.file_get_contents(`${GLib.get_user_config_dir()}/grab-throw/folder`)[1]).trim(); } catch { return `${GLib.get_home_dir()}/code/grab-throw`; }
};

export class Board {
  constructor() {
    this._quiet = false; this._last = null;
    this._selection = global.display.get_selection();
    this._id = this._selection.connect('owner-changed', (_s, type) => { if (type === Meta.SelectionType.SELECTION_CLIPBOARD && !this._quiet) this._soon(); });
  }

  destroy() { this._selection.disconnect(this._id); if (this._wait) GLib.source_remove(this._wait); this._wait = 0; this._last = null; }

  /** What comes from the phone is not sent back to it. */
  quietly(set, text) { this._quiet = true; this._last = text; try { set(); } finally { this._quiet = false; } }

  _soon() {   // some programs copy the same thing several times in a row
    if (this._wait) GLib.source_remove(this._wait);
    this._wait = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 250, () => { this._wait = 0; this._look(); return GLib.SOURCE_REMOVE; });
  }

  _look() {
    if (conf().one_clipboard !== true) return;
    const board = St.Clipboard.get_default(), types = board.get_mimetypes(CLIP);
    if (types.includes(SECRET) || types.includes('text/uri-list') || !types.some((t) => t.startsWith('text/plain') || t === 'UTF8_STRING')) return;
    board.get_text(CLIP, (_b, text) => {
      if (!text?.trim() || text.length > LONGEST || text === this._last || board.get_mimetypes(CLIP).includes(SECRET)) return;
      this._last = text;
      const p = Gio.Subprocess.new([`${home()}/.venv/bin/python`, `${home()}/athena`, 'asone.py', 'clip'], Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE);
      p.communicate_utf8_async(text, null, (q, r) => { try { q.communicate_utf8_finish(r); } catch { /* it ended early */ } });
    });
  }
}
