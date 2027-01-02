// Loads the real code fresh each time it is switched on, so an update needs no log out: ./shell-ext/update.sh
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

export default class Loader extends Extension {
  enable() {
    const turn = this._turn = {}, dir = GLib.build_filenamev([GLib.get_user_runtime_dir(), 'grab-throw', `code-${GLib.get_real_time()}`]);   // GNOME never reads the same path twice
    GLib.mkdir_with_parents(dir, 0o700);
    const load = (f) => { const copy = Gio.File.new_for_path(`${dir}/${f}`); Gio.File.new_for_path(`${this.path}/${f}`).copy(copy, 0, null, null); return import(copy.get_uri()).finally(() => copy.delete(null)); };
    Promise.all([load('start.js'), load('card.js'), load('undo.js'), load('board.js'), load('away.js'), load('keys.js'), load('shown.js')]).finally(() => GLib.rmdir(dir)).then(([start, card, undo, board, away, keys, shown]) => {
      if (this._turn !== turn) return;   // switched off meanwhile
      this._real = new start.default(this, card, undo, board, away, keys, shown); this._real.enable();
    }).catch((e) => logError(e, 'grab-throw'));
  }
  disable() { this._turn = null; this._real?.disable(); this._real = null; }
}
