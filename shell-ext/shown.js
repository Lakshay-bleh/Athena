// The sign that another device sees this screen, with "Stop". show.py holds a line open as long as somebody looks; the sign lives as long as that line.
import Clutter from 'gi://Clutter';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const all = new Set();   // one below the other, when several devices look

export class Shown {
  constructor(text, stopped) {
    const words = 'color: #3B1F33; font-family: "Patrick Hand", sans-serif;';
    const box = this._box = new St.BoxLayout({reactive: true, style: 'background-color: #FFE08A; border: 2px solid #3B1F33; border-radius: 17px; padding: 5px 7px 5px 15px; spacing: 10px;'});
    box.add_child(new St.Widget({style: 'background-color: #CF3826; border-radius: 6px; width: 12px; height: 12px;', y_align: Clutter.ActorAlign.CENTER}));
    box.add_child(new St.Label({text, style: `${words} font-size: 17px;`, y_align: Clutter.ActorAlign.CENTER}));
    const stop = new St.Button({label: 'Stop', accessible_name: `Stop. ${text}`, can_focus: true, reactive: true, style: `${words} font-size: 17px; background-color: #FFFFFF; border: 2px solid #3B1F33; border-radius: 13px; padding: 1px 13px;`});
    stop.connect('clicked', () => stopped()); box.add_child(stop);
    Main.layoutManager.addTopChrome(box);   // also over a film that fills the screen
    all.add(this); for (const s of all) s._put();
  }

  _put() {
    const m = Main.layoutManager.primaryMonitor, n = [...all].indexOf(this); if (!m) return;
    this._box.set_position(m.x + 14, m.y + Main.panel.height + 14 + n * 50);
  }

  end() { if (!all.delete(this)) return; this._box.destroy(); this._box = null; for (const s of all) s._put(); }
}
