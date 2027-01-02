// The carried window: shrinks to a card, follows the hand, grows back. throw.py drives it over a private socket.
// When that connection ends for any reason, the window goes back to its place, so nothing can stay small.
import Clutter from 'gi://Clutter';
import Cairo from 'gi://cairo';
import Cogl from 'gi://Cogl';
import GdkPixbuf from 'gi://GdkPixbuf';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Graphene from 'gi://Graphene';
import Shell from 'gi://Shell';
import Meta from 'gi://Meta';
import St from 'gi://St';
import * as Config from 'resource:///org/gnome/shell/misc/config.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const WIDTH = 0.30, GROW = 420, PULL = 55, DRIFT = 8, GHOSTS = 3;   // share of the screen; ms; how tightly it follows; shadows of itself trailing behind
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const backend = () => Clutter.get_default_backend?.() ?? global.stage.context.get_backend();   // the first is gone since GNOME 51
const FREE = parseInt(Config.PACKAGE_VERSION) < 50 ? {affectsInputRegion: false} : {};   // clicks go through; on Wayland they do anyway, so 50 no longer knows the word
const DOWN = () => ('orientation' in St.BoxLayout.prototype ? {orientation: Clutter.Orientation.VERTICAL} : {vertical: true});   // the first is new in 48, the second gone in 51

const real = (w) => w && !w.minimized && !w.is_skip_taskbar() && [Meta.WindowType.NORMAL, Meta.WindowType.DIALOG, Meta.WindowType.MODAL_DIALOG].includes(w.get_window_type());
/** How much of the largest screen a window has: the desktop's own picture of a window is always as large as that screen. */
const share = (w) => { const b = w.get_buffer_rect(), s = Array.from({length: global.display.get_n_monitors()}, (_, i) => global.display.get_monitor_geometry(i)).sort((x, y) => y.width * y.height - x.width * x.height)[0]; return [b.width / s.width, b.height / s.height]; };
/** Windows that can be seen, the most recently used first. The desktop with its icons does not count. */
export const visible = () => global.display.get_tab_list(Meta.TabList.NORMAL_ALL, global.workspace_manager.get_active_workspace()).filter(real);
/** The window in front. Clicking the desktop, a panel or a notification leaves no focused window, but there is still one in front of you. */
export const front = () => {
  const w = global.display.focus_window; let top = real(w) ? w : visible()[0] ?? null;
  for (let up = top?.get_transient_for(), n = 0; up && n < 5; up = up.get_transient_for(), n++) if (real(up)) top = up;   // a dialog, such as "Save as" or "Print", belongs to the window behind it
  return top;
};

/** The screen this window is on; without one, the screen you are working on. */
const screen = (win) => Main.layoutManager.monitors[win?.get_monitor() ?? global.display.get_current_monitor()] ?? Main.layoutManager.primaryMonitor;

export class Card {
  constructor(path) {
    this._path = path; this._win = null; this._box = null; this._conn = null;
    GLib.mkdir_with_parents(GLib.path_get_dirname(path), 0o700);
    GLib.unlink(path);
    this._service = new Gio.SocketService();
    this._service.add_address(Gio.UnixSocketAddress.new(path), Gio.SocketType.STREAM, Gio.SocketProtocol.DEFAULT, null);
    this._service.connect('incoming', (_s, c) => { this._serve(c); return true; });
    this._service.start();
  }

  target(win) { if (!this._box) this._win = win; }   // the window in front when the shortcut was pressed

  destroy() {
    this._service.stop(); this._service.close(); GLib.unlink(this._path);
    this._conn?.close(null); this._conn = null; this._unready(); this._finish(); this.sign(''); this._flying?.forEach((p) => p.end()); this._flying = null;
  }

  _serve(conn) {
    let points = false, taken = false;   // a line that only shows a sign never takes the window from another
    const input = new Gio.DataInputStream({base_stream: conn.get_input_stream()});
    const next = () => input.read_line_async(GLib.PRIORITY_DEFAULT, null, (s, r) => {
      let line = null;
      try { [line] = s.read_line_finish_utf8(r); } catch { /* closed */ }
      if (line === null) { if (points) { this.touch?.({end: true}); this.sign(''); } if (this._ready?.conn === conn) this._unready(); if (this._conn === conn) { this._conn = null; this.back(); } this._flying?.get(conn)?.leave(); this._flying?.delete(conn); return; }
      let ok = false, m = {};
      try { m = JSON.parse(line); } catch { /* answered with false */ }
      if (m.do === 'press') { ok = !!this.press && !Main.sessionMode.isLocked; if (ok) this.press(m.way); }   // the phone's own shortcut
      else if (m.do === 'raise') { const w = visible().find((x) => Number(x.get_id()) === m.num); ok = !!w && !Main.sessionMode.isLocked; if (ok && !m.look) { Main.overview.hide(); w.activate(global.get_current_time()); } if (ok) ok = share(w); }   // the phone taps in the window of its call
      else if (m.do === 'sign') ok = 'share' in m ? this.parcel(m.share) : this.sign(m.text);
      else if (m.do === 'ready') try { ok = this.ready(conn, m.title); } catch (e) { logError(e, 'athena ready'); }
      else if (m.do === 'hand') ok = !!this.hand && !Main.sessionMode.isLocked && this.hand(m.act);   // hand mode, see control.py
      else if (m.do === 'front') { const w = real(global.display.focus_window) ? global.display.focus_window : null; ok = !!w && !Main.sessionMode.isLocked; if (ok) this._keyboard(); if (ok) m.is = {pid: w.get_pid(), title: w.get_title() ?? '', wm_class: w.get_wm_class() ?? '', id: w.get_stable_sequence()}; }
      else if (m.do === 'touch' && m.able) ok = !!this.touch;   // only asks
      else if (m.do === 'touch') { ok = !!this.touch && !Main.sessionMode.isLocked && this.touch(m); if (ok && m.begin) { points = true; this.sign('Your phone is the mouse'); } }   // see remote.py
      else if (m.do === 'awake') ok = !Main.sessionMode.isLocked;
      else if (m.do === 'paste') ok = this.paste(m);
      else if (m.do === 'put' || m.do === 'putback') { ok = undefined; this._put(m, (yes) => { try { conn.get_output_stream().write(`${JSON.stringify({ok: yes})}\n`, null); } catch { /* gone */ } }); }
      else if (m.do === 'copy') ok = !!this.copy && typeof m.text === 'string' && this.copy(m.text);
      else if (m.do?.startsWith('undo')) try { ok = this.undo ? this.undo(conn, m) : false; } catch (e) { logError(e, 'athena undo'); }
      else if (m.do?.startsWith('plane')) try { ok = this._planes(conn, m); } catch (e) { logError(e, 'athena plane'); }   // beside a throw, never instead of it
      else {
        if (!taken) { taken = true; this._conn?.close(null); this._conn = conn; }
        if (this._conn !== conn) return;
        try { ok = this._do(m); } catch (e) { logError(e, 'grab-throw card'); }
      }
      if (ok !== undefined) try { conn.get_output_stream().write(`${JSON.stringify({ok, motion: this._motion(), ...m.is})}\n`, null); } catch { /* gone */ }
      next();
    });
    next();
  }

  _do(m) {
    switch (m.do) {
      case 'grab': return this.grab(m);
      case 'move': this._to(m.x, m.y); return undefined;
      case 'off': return this.off(m.side);
      case 'on': return this.on();
      case 'rest': return this.rest(m.side);
      case 'busy': this._waits = !!this._box; return this._waits;
      case 'names': return this._row(m.names, m.on);
      case 'back': return this.back();
      case 'land': return this.land();
      case 'gone': this._finish(); return true;
      case 'close': return this.close(m.window, m.key);
    }
    return false;
  }

  /** A page that the phone sent by its button comes in as a paper plane. Every plane has a line of its own; when that ends, the plane goes. */
  _planes(conn, m) {
    this._flying ??= new Map(); const p = this._flying.get(conn);
    if (m.do === 'plane') {
      if (p || this._flying.size >= 3 || Main.sessionMode.isLocked || !St.Settings.get().enable_animations || !backend()) return false;
      const plane = new Plane(m, () => { if (this._flying?.get(conn) === plane) this._flying.delete(conn); }); this._flying.set(conn, plane); return true;
    }
    if (m.do === 'planeland') { if (!p) return false; p.land(m.wait, (ok) => { try { conn.get_output_stream().write(`${JSON.stringify({ok})}\n`, null); } catch { /* gone */ } }); return undefined; }   // answered when it touches the page
    return false;
  }

  /** A file is on its way, in either direction: how much of it has arrived, from 0 to 1. null: it is over. */
  parcel(share) {
    if (typeof share !== 'number') { this._parcel?.leave(); this._parcel = null; return true; }
    if (Main.sessionMode.isLocked) return false;
    this._parcel ??= new Parcel(() => { this._parcel = null; }); this._parcel.done = clamp(share, 0, 1); return true;
  }

  /** With the sounds off, this shows that the camera is on. No text takes it away; so does the end of the throw, see start.js. */
  sign(text) {
    if (!text) { this._sign?.destroy(); this._sign = null; this.parcel(null); return true; }
    if (!this._sign) {
      this._sign = new St.BoxLayout({style: 'background-color: rgba(28,26,23,.92); border-radius: 20px; padding: 9px 18px; spacing: 10px;'});
      this._sign.add_child(new St.Widget({style: 'background-color: #ff5a4d; border-radius: 5px; width: 10px; height: 10px;', y_align: Clutter.ActorAlign.CENTER}));
      this._sign._words = new St.Label({style: 'color: white; font-size: 14px;', y_align: Clutter.ActorAlign.CENTER}); this._sign.add_child(this._sign._words);
      Main.layoutManager.addTopChrome(this._sign, FREE);
    }
    this._sign._words.text = text; const m = Main.layoutManager.primaryMonitor, [, w] = this._sign.get_preferred_width(-1);
    this._sign.set_position(Math.round(m.x + (m.width - w) / 2), m.y + Main.panel.height + 14); return true;
  }

  _motion() {   // how evenly it was drawn, for the diary: pictures, the middle and the slowest gap between them, in ms
    const g = [...(this._gaps ?? [])].sort((a, b) => a - b); return g.length < 20 ? null : [g.length, Math.round(g[g.length >> 1] * 10) / 10, Math.round(g[Math.floor(g.length * 0.98)]), Math.round(g.at(-1))];
  }

  /** The open palm is seen: a quiet line round the window that a fist would lift now. It goes with the line it was asked on, at the grab, and when the window itself changes. */
  ready(conn, title) {
    this._unready(); const all = visible(), win = this._named(title);
    if (this._box || !win || !all.includes(win) || Main.sessionMode.isLocked || Main.overview.visible) return false;
    const f = win.get_frame_rect(), ring = new St.Widget({x: f.x, y: f.y, width: f.width, height: f.height, reactive: false, opacity: 0, style: 'border: 4px solid #ff9db5; border-radius: 12px;'});
    Main.layoutManager.uiGroup.add_child(ring); ring.ease({opacity: 230, duration: 250, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
    const off = () => this._unready(), on = (o, ...names) => names.map((n) => [o, o.connect(n, off)]);
    this._ready = {conn, ring, ids: [...on(win, 'position-changed', 'size-changed', 'unmanaging', 'notify::minimized'), ...on(global.workspace_manager, 'active-workspace-changed'), ...on(Main.overview, 'showing')]};
    return true;
  }
  _unready() { const r = this._ready; this._ready = null; r?.ids.forEach(([o, id]) => o.disconnect(id)); r?.ring.destroy(); }
  _named(title) { return title && (visible().find((w) => w.get_title() === title) ?? visible().find((w) => w.get_title()?.startsWith(title))) || this._win; }

  grab(m) {
    this._gaps = []; this._unready();
    if (this._box) this._finish();
    this._win = this._named(m.title);
    if (m.shot && this._win) this._picture(this._win, m.shot);
    const area = screen(m.picture ? null : this._win), actor = m.item || m.tab || m.picture ? null : this._win?.get_compositor_private();
    let w, h, x, y, child;
    if (actor) {
      [x, y, w, h] = [actor.x, actor.y, actor.width, actor.height];
      child = new Clutter.Clone({source: actor, width: w, height: h});
    } else if (m.tab && this._win) {   // one browser tab: its page lifts out, the window with the other tabs stays
      ({child, x, y, w, h} = this._page(m.tab, this._win.get_frame_rect()));
    } else if (m.picture) {   // the S26's screen, coming in from its side
      const pic = GdkPixbuf.Pixbuf.new_from_file(m.picture); h = area.height * 0.62; w = h * pic.get_width() / pic.get_height();
      child = new Clutter.Actor({width: w, height: h, content: this._content(pic), content_gravity: Clutter.ContentGravity.RESIZE_FILL});
      x = m.side === 'left' ? area.x - w - 40 : area.x + area.width + 40; y = area.y + area.height * (typeof m.y === 'number' ? m.y : 0.5) - h / 2;
    } else {   // files, text and pictures have no window of their own
      [w, h] = [area.width * WIDTH, area.height * WIDTH]; [x, y] = [area.x + (area.width - w) / 2, area.y + (area.height - h) / 2];
      child = this._draw(m.item ?? {}, w, h);
    }
    this._lifted = !!m.tab; this._guest = !!m.picture; this._area = area; this._home = {x, y, scale: 1}; this._small = this._guest ? 0.86 : Math.min(1, area.width * WIDTH / w, area.height * 0.45 / h);
    const box = this._box = new St.Widget({x, y, width: w, height: h, reactive: false, style: 'border-radius: 18px; box-shadow: 0 18px 60px 6px rgba(0,0,0,0.55);'});
    this._dim = new St.Widget({x: area.x, y: area.y, width: area.width, height: area.height, reactive: false, opacity: 0, style: 'background-color: #05060a;'});
    Main.layoutManager.uiGroup.add_child(this._dim); this._dim.ease({opacity: 110, duration: 320, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
    box.add_child(child); Main.layoutManager.uiGroup.add_child(box);
    this._ghosts = []; this._track = [];
    for (let i = 0; i < GHOSTS; i++) {
      const g = new Clutter.Clone({source: box, width: w, height: h, opacity: 0, reactive: false}); g.set_pivot_point(0.5, 0.5);
      Main.layoutManager.uiGroup.insert_child_below(g, box); this._ghosts.push(g);
    }
    if (actor) {
      this._actor = actor; actor.opacity = 0;   // the clone still paints it
      this._goneId = actor.connect('destroy', () => { this._actor = null; this._finish(); });
    } else if (!this._lifted && !this._guest) { box.opacity = 0; box.ease({opacity: 255, duration: 160}); }
    this._speed = {x: 0, y: 0, scale: -1.2}; this._tilt = {x: 0, y: 0, z: 0}; this._spin = {x: 0, y: 0, z: 0};
    this._now = {x: x + w / 2, y: y + h / 2, scale: actor || this._lifted || this._guest ? 1 : 0.5}; this._goal = {x: area.x + area.width / 2, y: area.y + area.height / 2, scale: this._small};
    this._from = null; this._mode = 'carry'; if (typeof m.x === 'number') this._to(m.x, m.y);
    this._since = GLib.get_monotonic_time(); this._last = this._since;
    this._clock = new Clutter.Timeline({actor: box, duration: 1000, repeat_count: -1});
    this._clock.connect('new-frame', () => this._frame()); this._clock.start(); this._frame();
    return true;
  }

  // How the window looks at this moment, for the phone. Written beside the target first, so a half picture is never read.
  async _picture(win, path) {
    if (!win.get_compositor_private()) return false;
    try { if (await this._paint(win, path)) return true; } catch (e) { logError(e, 'grab-throw picture'); }
    return this._photo(win, path);
  }

  /** The other way: a photo of the screen where the window is. */
  _photo(win, path) {
    if (this._box) return Promise.resolve(false);   // the screen shows the card now, not the window
    const f = win.get_frame_rect(), a = screen(win), x = Math.max(a.x, f.x), y = Math.max(a.y, f.y), w = Math.min(a.x + a.width, f.x + f.width) - x, h = Math.min(a.y + a.height, f.y + f.height) - y;
    if (w < 1 || h < 1) return Promise.resolve(false);
    const part = Gio.File.new_for_path(`${path}.part`), out = part.replace(null, false, Gio.FileCreateFlags.PRIVATE, null), s = new Shell.Screenshot();
    return new Promise((done) => s.screenshot_area(x, y, w, h, out, (_o, r) => {
      try { s.screenshot_area_finish(r); out.close(null); part.move(Gio.File.new_for_path(path), Gio.FileCopyFlags.OVERWRITE, null, null); done(true); }
      catch (e) { logError(e, 'grab-throw photo'); done(false); }
    }));
  }

  _paint(win, path) {
    const actor = win.get_compositor_private();
    const f = win.get_frame_rect(), content = actor.paint_to_content(null), t = content?.get_texture(); if (!t || !(actor.width > 0)) return Promise.resolve(false);
    const k = t.get_width() / actor.width;
    const part = Gio.File.new_for_path(`${path}.part`), out = part.replace(null, false, Gio.FileCreateFlags.PRIVATE, null);
    return new Promise((done) => Shell.Screenshot.composite_to_stream(t, Math.round((f.x - actor.x) * k), Math.round((f.y - actor.y) * k), Math.round(f.width * k), Math.round(f.height * k), k,
      null, 0, 0, 1, out, (_o, r) => {
        try { Shell.Screenshot.composite_to_stream_finish(r); out.close(null); part.move(Gio.File.new_for_path(path), Gio.FileCopyFlags.OVERWRITE, null, null); done(true); }
        catch (e) { logError(e, 'grab-throw picture'); done(false); }
      }));
  }

  _content(pic) {
    const content = St.ImageContent.new_with_preferred_size(pic.get_width(), pic.get_height());
    const all = [pic.read_pixel_bytes(), pic.get_has_alpha() ? Cogl.PixelFormat.RGBA_8888 : Cogl.PixelFormat.RGB_888, pic.get_width(), pic.get_height(), pic.get_rowstride()];
    if (content.set_bytes.length > all.length) content.set_bytes(backend().get_cogl_context(), ...all); else content.set_bytes(...all);   // since GNOME 48 it also wants to know where to draw
    return content;
  }

  _page(tab, f) {   // the picture taken when the shortcut was pressed, without the tab strip and address bar
    const all = GdkPixbuf.Pixbuf.new_from_file(tab.shot), k = all.get_width() / f.width;
    const top = Math.max(0, Math.min(f.height / 2, tab.top)), cut = Math.round(top * k);
    const pic = all.new_subpixbuf(0, cut, all.get_width(), all.get_height() - cut).copy();
    const [w, h] = [f.width, f.height - top];
    return {child: new Clutter.Actor({width: w, height: h, content: this._content(pic), content_gravity: Clutter.ContentGravity.RESIZE_FILL}), x: f.x, y: f.y + top, w, h};
  }

  _draw(item, w, h) {
    const b = new St.BoxLayout({...DOWN(), width: w, height: h, style: 'background-color: #f7f5f0; border-radius: 18px; padding: 22px; spacing: 14px;'});
    const file = item.path ? Gio.File.new_for_path(item.path) : null;
    if (file) {
      let gicon = null, pic = null;
      try { const i = file.query_info('standard::icon,standard::content-type,thumbnail::path', 0, null);
        const thumb = i.get_attribute_byte_string('thumbnail::path');
        if (i.get_content_type()?.startsWith('image/')) pic = GdkPixbuf.Pixbuf.new_from_file_at_size(item.path, Math.round(w - 44), Math.round(h * 0.7));
        gicon = thumb ? new Gio.FileIcon({file: Gio.File.new_for_path(thumb)}) : i.get_icon();
      } catch { /* no preview */ }
      if (pic) b.add_child(new Clutter.Actor({content: this._content(pic), content_gravity: Clutter.ContentGravity.RESIZE_ASPECT, x_expand: true, y_expand: true}));
      else b.add_child(new St.Icon({gicon, icon_size: Math.round(h * 0.62), x_expand: true, y_expand: true, x_align: Clutter.ActorAlign.CENTER}));
    }
    const t = new St.Label({text: item.label ?? '', style: 'color: #23211d; font-size: 17px; font-weight: 600;', x_align: file ? Clutter.ActorAlign.CENTER : Clutter.ActorAlign.START});
    t.clutter_text.line_wrap = !file; b.add_child(t); return b;
  }

  _to(x, y) {   // where the hand is, 0..1 across the whole screen
    if (this._mode === 'rest') { this._mode = 'carry'; this._heard = 0; this._dim?.ease({opacity: 110, duration: 250}); }
    if (!this._box || this._mode !== 'carry') return;
    const a = this._area, w = this._box.width * this._small * 0.4, h = this._box.height * this._small * 0.4;   // at the very edge a little of it hangs over
    const to = {x: Number.isFinite(x) ? a.x + w + (a.width - 2 * w) * clamp(x, 0, 1) : this._goal.x, y: Number.isFinite(y) ? a.y + h + (a.height - 2 * h) * clamp(y, 0, 1) : this._goal.y};
    // The camera speaks 30 times a second, or 5 when the laptop is busy, and the screen draws 144: between two words the goal glides instead of jumping.
    const t = GLib.get_monotonic_time(), took = this._heard ? clamp((t - this._heard) / 1e6, 0.02, 0.25) : 0.033; this._heard = t;
    this._pace = 0.6 * (this._pace ?? 0.033) + 0.4 * took; this._from = {x: this._goal.x, y: this._goal.y, to, age: 0};
  }

  _frame() {
    const t = GLib.get_monotonic_time(); let left = Math.min(0.1, (t - this._last) / 1e6); this._last = t;
    if (left <= 0) return;
    if (this._gaps?.length < 4000) this._gaps.push(left * 1000);
    for (; left > 0; left -= 0.004) this._step(Math.min(0.004, left));   // tiny steps, so it moves the same at any screen speed
    if (this._mode === 'off' && this._box.visible) {   // out of sight means gone, so it is never on both screens
      const a = this._area, half = this._box.width * this._now.scale / 2;
      if (this._now.x + half < a.x || this._now.x - half > a.x + a.width) { this._box.hide(); this._ghosts.forEach((g) => { g.opacity = 0; g.hide(); }); }
    }
    if (!this._box.visible) return;
    this._place(this._box, this._now, this._tilt, this._speed);
    this._slow(t);
    // The trail: where it was a moment ago, seen only while it moves fast.
    this._track.push({t, ...this._now, tilt: {...this._tilt}}); while (this._track.length > 2 && t - this._track[0].t > 200000) this._track.shift();
    const fast = clamp((Math.hypot(this._speed.x, this._speed.y) - 500) / 2600, 0, 1);
    this._ghosts.forEach((g, i) => {
      const p = this._track.findLast((q) => t - q.t >= (i + 1) * 34000) ?? this._track[0];
      g.opacity = Math.round(fast * [95, 55, 28][i]); if (g.opacity) this._place(g, p, p.tilt, this._speed);
    });
  }

  _step(dt) {
    const n = this._now, g = this._goal, v = this._speed, f = this._from;
    if (f && this._mode === 'carry') { f.age = Math.min(this._pace, f.age + dt); const p = f.age / this._pace; g.x = f.x + (f.to.x - f.x) * p; g.y = f.y + (f.to.y - f.y) * p; }
    for (const i of ['x', 'y']) {   // a spring without bounce: speed never jumps, so the camera's 30 steps a second don't show
      const pull = this._mode === 'rest' ? DRIFT : PULL, k = Math.exp(-dt * pull), off = n[i] - g[i], push = (v[i] + pull * off) * dt;
      v[i] = (v[i] - pull * push) * k; n[i] = g[i] + (off + push) * k;
    }
    v.scale += (190 * (g.scale - n.scale) - 17 * v.scale) * dt; n.scale = Math.max(0.03, n.scale + v.scale * dt);   // this one bounces a little
    // It hangs from the hand like a sheet: speed swings it round, and it settles with a wobble.
    const aim = {y: clamp(v.x / 210, -13, 13), x: clamp(-v.y / 210, -9, 9), z: clamp(v.x / 700, -4, 4)};
    for (const i of ['x', 'y', 'z']) { this._spin[i] += (150 * (aim[i] - this._tilt[i]) - 13 * this._spin[i]) * dt; this._tilt[i] += this._spin[i] * dt; }
  }

  _place(b, n, tilt, v) {
    const sx = 1 + Math.min(0.10, Math.abs(v.x) / 30000), sy = 1 + Math.min(0.10, Math.abs(v.y) / 30000);   // stretches along the way it flies
    b.set_pivot_point(0.5, 0.5); b.set_scale(n.scale * sx / sy, n.scale * sy / sx);
    b.rotation_angle_x = tilt.x; b.rotation_angle_y = tilt.y; b.rotation_angle_z = tilt.z;
    b.set_position(n.x - b.width / 2, n.y - b.height / 2);
  }

  /** The hand has left the picture: the card drifts to the edge where that happened and waits there, a strip of it still in sight. The next word of the hand brings it back. */
  rest(side) {
    if (!this._box || this._mode !== 'carry') return false;
    this._unrow(); const a = this._area, w = this._box.width * this._small; this._mode = 'rest'; this._edge = side; this._from = null;
    this._goal.x = side === 'left' ? a.x - w * 0.32 : a.x + a.width + w * 0.32; this._dim?.ease({opacity: 45, duration: 600}); return true;
  }

  /** The devices without a camera, below the card. The hand goes from name to name; the pink one gets it when the hand opens. */
  _row(names, on) {
    if (!this._box || this._mode !== 'carry' || !Array.isArray(names) || !names.length) return false;
    if (!this._names) { this._names = new St.BoxLayout({reactive: false, style: 'background-color: rgba(28,26,23,.92); border-radius: 30px; padding: 8px; spacing: 8px;'}); Main.layoutManager.uiGroup.add_child(this._names); }
    this._names.remove_all_children(); names.forEach((n, i) => this._names.add_child(new St.Label({text: `${n}`.length < 23 ? `${n}` : `${`${n}`.slice(0, 21)}…`,
      style: `font-size: 17px; padding: 9px 18px; border-radius: 22px; ${i === on ? 'background-color: #ff9db5; color: #3b1f33;' : 'color: white;'}`})));
    const a = this._area, [, w] = this._names.get_preferred_width(-1), [, h] = this._names.get_preferred_height(-1);
    this._names.set_position(Math.round(a.x + (a.width - w) / 2), Math.round(a.y + a.height * 0.93 - h)); return true;
  }
  _unrow() { this._names?.destroy(); this._names = null; }

  /** Three dots under the card while the other side is slow. */
  _slow(t) {
    const on = this._waits || this._mode === 'land' && t - this._landed > 600000;
    if (!on || !this._box) { this._dots?.destroy(); this._dots = null; return; }
    if (!this._dots) {
      this._dots = new St.BoxLayout({style: 'spacing: 9px;', reactive: false});
      for (let i = 0; i < 3; i++) this._dots.add_child(new St.Widget({style: 'background-color: white; border-radius: 6px; width: 11px; height: 11px;'}));
      Main.layoutManager.uiGroup.add_child(this._dots);
    }
    const n = this._now, a = this._area, half = Math.min(this._box.height * n.scale / 2 + 22, a.y + a.height - n.y - 60);
    this._dots.set_position(Math.round(n.x - 25), Math.round(n.y + half));
    this._dots.get_children().forEach((d, i) => { d.opacity = Math.round(150 + 105 * Math.sin(t / 1e6 * 6 - i * 0.9)); });
  }

  off(side) {   // the S26 has it now: it flies off this edge and arrives there
    if (!this._box) return false;
    if (this._mode === 'rest') side = this._edge;   // it is half out there already
    this._waits = false; this._unrow();
    this._mode = 'off'; this._from = null; const a = this._area, half = this._box.width * this._small / 2 + 260;
    this._goal.x = side === 'left' ? a.x - half : a.x + a.width + half; this._dim?.ease({opacity: 0, duration: 300}); return true;
  }

  land() {   // it opens here: the card waits in the middle and turns into its new window. No other window is touched.
    if (!this._box) return false;
    const a = this._area, before = global.display.focus_window; this._mode = 'land'; this._landed = GLib.get_monotonic_time(); this._from = null;
    Object.assign(this._goal, {x: a.x + a.width / 2, y: a.y + a.height / 2, scale: 1});
    const take = (w, front) => { if (this._mode === 'land' && real(w) && w.get_compositor_private()?.width > 0) { if (front) w.activate(global.get_current_time()); this._become(w.get_compositor_private()); } };
    this._watch = [[global.window_manager, global.window_manager.connect('map', (_m, actor) => take(actor.meta_window, true))],
      [global.display, global.display.connect('window-demands-attention', (_d, w) => take(w, true))],   // it was open already
      [global.display, global.display.connect('notify::focus-window', () => { const w = global.display.focus_window; if (w && w !== before) take(w); })]];
    this._late = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 8000, () => { this._late = 0; const b = this._box; this._unwatch(); b?.ease({opacity: 0, duration: 250, onStopped: () => { if (this._box === b) this._finish(); }}); return GLib.SOURCE_REMOVE; });
    return true;
  }

  _undot() { this._waits = false; this._unrow(); this._dots?.destroy(); this._dots = null; }
  _unwatch() { this._watch?.forEach(([o, id]) => o.disconnect(id)); this._watch = null; if (this._late) GLib.source_remove(this._late); this._late = 0; }

  _become(actor) {   // both have the same shape and place all the way, while one melts into the other
    this._undot(); this._unwatch(); this._mode = 'become'; this._clock?.stop(); this._clock = null; this._ghosts.forEach((g) => { g.opacity = 0; });
    const b = this._box, n = this._now, w = b.width * n.scale, h = b.height * n.scale, how = {duration: 460, mode: Clutter.AnimationMode.EASE_OUT_EXPO};
    this._dim?.ease({opacity: 0, duration: 460});
    actor.remove_all_transitions(); actor.set_pivot_point(0, 0);
    actor.set({scale_x: w / actor.width, scale_y: h / actor.height, translation_x: n.x - w / 2 - actor.x, translation_y: n.y - h / 2 - actor.y, opacity: 0});
    actor.ease({scale_x: 1, scale_y: 1, translation_x: 0, translation_y: 0, opacity: 255, ...how});
    b.ease({x: actor.x + actor.width / 2 - b.width / 2, y: actor.y + actor.height / 2 - b.height / 2, scale_x: actor.width / b.width, scale_y: actor.height / b.height,
      rotation_angle_x: 0, rotation_angle_y: 0, rotation_angle_z: 0, opacity: 0, ...how});
    // By the clock: it stays until the window has taken its place.
    GLib.timeout_add(GLib.PRIORITY_DEFAULT, 480, () => { if (this._box === b) this._finish(); return GLib.SOURCE_REMOVE; });
  }

  on() {
    if (!this._box) return false; this._box.show(); this._ghosts.forEach((g) => g.show()); this._track = []; this._heard = 0; this._mode = 'carry'; this._dim?.ease({opacity: 110, duration: 250}); return true; }

  back() {
    this._unrow(); const b = this._box; if (!b) return false;
    if (this._mode === 'back') return true;   // the line ends while it is still on its way
    if (this._guest) { if (!['land', 'become'].includes(this._mode)) this._finish(); return true; }
    b.show(); this._undot();
    this._clock?.stop(); this._clock = null; this._mode = 'back';
    this._ghosts.forEach((g) => { g.opacity = 0; }); this._dim?.ease({opacity: 0, duration: GROW});
    const h = this._home, item = !this._actor && !this._lifted, far = Math.abs(b.x - h.x) > this._area.width * 0.3;   // a long way home is flown, not jumped
    b.ease({x: h.x, y: h.y, scale_x: item ? 0.6 : 1, scale_y: item ? 0.6 : 1, rotation_angle_x: 0, rotation_angle_y: 0, rotation_angle_z: 0, opacity: item ? 0 : 255, duration: far ? GROW * 1.4 : GROW,
      mode: item || far ? Clutter.AnimationMode.EASE_OUT_CUBIC : Clutter.AnimationMode.EASE_OUT_EXPO, onStopped: () => { if (this._box === b) this._finish(); }});
    return true;
  }

  /** Made a moment before it is needed: the first key of a brand-new keyboard gets lost. */
  _keyboard() { return this._keys ??= backend().get_default_seat().create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE); }
  _press(...keys) {
    this._keyboard();
    const one = (k, on) => this._keys.notify_keyval(GLib.get_monotonic_time(), k, on ? Clutter.KeyState.PRESSED : Clutter.KeyState.RELEASED);
    keys.forEach((k) => one(k, true)); keys.reverse().forEach((k) => one(k, false));
  }

  /** What was just copied goes into the box somebody is typing in. Only into the very window that was looked at, and not while a key is held down, or it would become another shortcut. */
  paste(m) {
    const w = global.display.focus_window, held = global.get_pointer()[2] & (Clutter.ModifierType.SHIFT_MASK | Clutter.ModifierType.CONTROL_MASK | Clutter.ModifierType.MOD1_MASK | Clutter.ModifierType.SUPER_MASK | Clutter.ModifierType.MOD4_MASK);
    if (!w || w.get_stable_sequence() !== m.id || Main.sessionMode.isLocked || Main.overview.visible || Main.modalCount > 0 || held) return false;
    this._press(Clutter.KEY_Control_L, Clutter.KEY_v); return true;
  }

  /** A scan from the phone goes in like something pasted (scan.py). What was on the clipboard is remembered at the first and comes back with "putback"; something a password manager put there isn't moved at all. */
  _put(m, say) {
    const board = St.Clipboard.get_default(), C = St.ClipboardType.CLIPBOARD, set = (type, bytes) => this.fill(() => board.set_content(C, type, bytes));
    if (m.do === 'putback') { const old = this._before; this._before = null; if (old?.text) this.fill(() => board.set_text(C, old.text)); else if (old?.data?.length) set(old.type, new GLib.Bytes(old.data)); say(true); return; }
    const go = () => {
      let data = null; try { [, data] = GLib.file_get_contents(m.file); } catch { /* gone */ }
      if (!data || typeof m.type !== 'string' || !this._mine(m.id)) { say(false); return; }
      this._keyboard(); set(m.type, new GLib.Bytes(data));
      GLib.timeout_add(GLib.PRIORITY_DEFAULT, 120, () => { say(this.paste(m)); return GLib.SOURCE_REMOVE; });   // the window hears of the new clipboard first
    };
    if (this._before && GLib.get_monotonic_time() - this._before.at < 60e6) { go(); return; }   // older: that scan ended halfway
    const types = board.get_mimetypes(C);
    if (!this.fill || types.includes('x-kde-passwordManagerHint')) { say(false); return; }
    const type = ['x-special/gnome-copied-files', 'image/png'].find((t) => types.includes(t)), before = this._before = {type, at: GLib.get_monotonic_time()}; if (!types.length) { go(); return; }
    let done = false; const once = (what) => { if (!done) { done = true; Object.assign(before, what); go(); } };
    GLib.timeout_add(GLib.PRIORITY_DEFAULT, 1500, () => { once(); return GLib.SOURCE_REMOVE; });   // its program hangs
    if (type) board.get_content(C, type, (_b, bytes) => once({data: bytes?.toArray().slice()}));   // a copy of its own: the shell frees these bytes, and using them later ends the whole desktop
    else board.get_text(C, (_b, text) => once({text}));
  }
  _mine(id) { return global.display.focus_window?.get_stable_sequence() === id && !Main.sessionMode.isLocked; }

  // Chrome's add-on is silent, so the tab is closed the way a person would. Only if it still shows the very page that was thrown.
  _closeTab(win, title) {
    if (!win || !(win.get_title() ?? '').replace(/^\(\d+\+?\)\s*/, '').startsWith(title)) return;
    Main.activateWindow(win);   // leaves the overview too, or its search box would get the keys
    let tries = 0, ready = 0;
    GLib.timeout_add(GLib.PRIORITY_DEFAULT, 60, () => {
      ready = global.display.focus_window === win && !Main.overview.visible ? ready + 1 : 0;
      if (ready < 2) return ++tries < 50 ? GLib.SOURCE_CONTINUE : GLib.SOURCE_REMOVE;
      this._press(Clutter.KEY_Control_L, Clutter.KEY_w);
      return GLib.SOURCE_REMOVE;
    });
  }

  close(window, key) {   // the phone has opened it. Asking politely lets an app offer to save first.
    const win = this._win, stays = window ? null : this._actor; this._finish(true);
    if (key && !window) this._closeTab(win, key);
    if (stays) stays.ease({opacity: 255, duration: 260, mode: Clutter.AnimationMode.EASE_OUT_QUAD});   // the window with the other tabs
    if (window && win) {
      let open = true; const id = win.connect('unmanaged', () => { open = false; });
      win.delete(global.get_current_time());
      GLib.timeout_add(GLib.PRIORITY_DEFAULT, 1200, () => {   // still there: it is asking about unsaved work, so show it
        if (open) { win.disconnect(id); const actor = win.get_compositor_private(); if (actor) actor.opacity = 255; }
        return GLib.SOURCE_REMOVE;
      });
    }
    return true;
  }

  _finish(hidden = false) {
    this._undot(); this._unwatch(); this._clock?.stop(); this._clock = null;
    if (this._actor) { this._actor.disconnect(this._goneId); if (!hidden) this._actor.opacity = 255; this._actor = null; }
    const b = this._box; this._box = null; this._mode = null;
    this._ghosts?.forEach((g) => g.destroy()); this._ghosts = []; b?.destroy(); const d = this._dim; this._dim = null;
    d?.ease({opacity: 0, duration: 200, onStopped: () => d.destroy()});
  }
}

const TAU = Math.PI * 2, R = Math.PI / 8, HALF = 76 * Math.PI / 180, WING = 68 * Math.PI / 180, FLIGHT = 1.35, OPEN = 0.55;
const part = (t, from, to) => { const p = clamp((t - from) / (to - from), 0, 1); return p * p * p * (p * (6 * p - 15) + 10); };
const mix = (a, b, p) => a + (b - a) * p;
/** Turns a point around a crease that runs out of the nose at this angle. */
const turn = (p, crease, by) => {
  const s = Math.sin(crease), k = Math.cos(crease), along = p[0] * s + p[1] * k, off = p[0] * k - p[1] * s, o = off * Math.cos(by) - p[2] * Math.sin(by);
  p[2] = off * Math.sin(by) + p[2] * Math.cos(by); p[0] = along * s + o * k; p[1] = along * k - o * s;
};
/** The part of the sheet on one side of a crease. */
const cut = (l, angle, keep) => {
  const c = Math.cos(angle), s = Math.sin(angle), out = [];
  l.forEach((a, i) => { const b = l[(i + 1) % l.length], p = keep * (a[0] * c - a[1] * s), q = keep * (b[0] * c - b[1] * s); if (p >= -1e-6) out.push(a); if ((p > 1e-6 && q < -1e-6) || (p < -1e-6 && q > 1e-6)) { const t = p / (p - q); out.push([mix(a[0], b[0], t), mix(a[1], b[1], t)]); } });
  return out;
};

/** The same paper plane as on the phone (Plane.java): the page itself, folded along eight creases on each half. It comes in from below, where the phone lies, circles over the windows and unfolds into the book. */
class Plane {
  constructor(m, gone) {
    this._gone = gone; this._left = !!m.left; const book = this._book(), area = screen(book), side = clamp(m.side || 0, -1, 1) || (Math.random() < 0.5 ? -0.25 : 0.25); this._area = area; this._side = side;
    const pic = Cairo.ImageSurface.createFromPNG(m.picture), pw = pic.getWidth(), ph = pic.getHeight();
    const H = this._H = Math.round(Math.min(area.height * 0.62, area.width * 0.5 * ph / pw)), W = this._W = Math.round(H * pw / ph); this._keel = Math.atan(0.12 * W / H);
    this._root = new Clutter.Actor({reactive: false, x: 0, y: 0}); Main.layoutManager.uiGroup.add_child(this._root);
    this._shadow = this._soft(); this._root.add_child(this._shadow);
    const k = this._keel, Q = Math.PI / 4, cuts = [0, k, R, Q - k, Q, Q + k, 3 * R, 2 * Q - k, 2 * Q], layers = [0, 0, 1, 1, 2, 2, 3, 3], wing = [0, 1, 1, 0, 0, 1, 1, 0]; this._pieces = [];
    for (const s of [-1, 1]) for (let i = 0; i < 8; i++) {
      const edge = cut(cut([[0, 0], [W / 2, 0], [W / 2, H], [0, H]], cuts[i], 1), cuts[i + 1], -1).map(([x, y]) => [x * s, y]); if (edge.length < 3) continue;
      const xs = edge.map((e) => e[0]), ys = edge.map((e) => e[1]), x = Math.floor(Math.min(...xs)) - 2, y = Math.floor(Math.min(...ys)) - 2, w = Math.ceil(Math.max(...xs)) + 2 - x, h = Math.ceil(Math.max(...ys)) + 2 - y;
      const p = {side: s, layer: layers[i], wing: wing[i], x, y}; p.actor = new Clutter.Actor({width: w, height: h, reactive: false}); p.actor.set_pivot_point(0, 0);
      const sheet = (draw) => { const a = new St.DrawingArea({width: w, height: h, reactive: false}); a.connect('repaint', () => { const cr = a.get_context(), [aw] = a.get_surface_size(); cr.scale(aw / w, aw / w); cr.translate(-x, -y); edge.forEach(([ex, ey], n) => (n ? cr.lineTo(ex, ey) : cr.moveTo(ex, ey))); cr.closePath(); draw(cr); cr.$dispose(); }); p.actor.add_child(a); return a; };
      const fill = (cr) => { cr.setLineWidth(2.6); cr.fillPreserve(); cr.stroke(); };   // the pieces overlap by a hair, so no gap shows between them
      const page = (cr, alpha) => { cr.save(); cr.clip(); cr.translate(-W / 2, 0); cr.scale(W / pw, H / ph); cr.setSourceSurface(pic, 0, 0); cr.getSource().setExtend(Cairo.Extend.PAD); cr.paintWithAlpha(alpha); cr.restore(); };
      p.front = sheet((cr) => { cr.translate(-W / 2, 0); cr.scale(W / pw, H / ph); cr.setSourceSurface(pic, 0, 0); cr.getSource().setExtend(Cairo.Extend.PAD); cr.scale(pw / W, ph / H); cr.translate(W / 2, 0); fill(cr); });
      p.back = sheet((cr) => { cr.setSourceRGB(0.965, 0.95, 0.915); fill(cr); edge.forEach(([ex, ey], n) => (n ? cr.lineTo(ex, ey) : cr.moveTo(ex, ey))); cr.closePath(); page(cr, 0.1); });
      p.dark = sheet((cr) => { cr.setSourceRGB(0.10, 0.09, 0.07); fill(cr); });
      p.creases = [0, 1].map((e) => { const n = i + e; if (n === 8) return null; const g = cuts[n], far = Math.min(W / 2 / Math.max(1e-9, Math.sin(g)), H / Math.max(1e-9, Math.cos(g))); const l = sheet((cr) => { cr.newPath(); cr.moveTo(0, 0); cr.lineTo(s * far * Math.sin(g), far * Math.cos(g)); cr.setSourceRGBA(0.27, 0.23, 0.18, 0.22); cr.setLineWidth(1.1); cr.stroke(); }); return [l, n === 4 ? 0 : n === 2 || n === 6 ? 1 : 2]; }).filter(Boolean);
      this._pieces.push(p); this._root.add_child(p.actor);
    }
    this._route(book); this._root.opacity = 0; this._speed = clamp(m.speed || 0, 0, 4); this._flight = FLIGHT - 0.07 * this._speed; this._wait = clamp(m.in || 0, 0, 3000) / 1000;
    this._start = GLib.get_monotonic_time(); this._pictures = []; this._clock = new Clutter.Timeline({actor: this._root, duration: 1000, repeat_count: -1}); this._clock.connect('new-frame', () => { try { this._frame(); } catch (e) { logError(e, 'athena plane'); this.end(); } }); this._clock.start(); this._frame();
    this._late = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 12000, () => { this._late = 0; this.end(); return GLib.SOURCE_REMOVE; });   // whatever happens, it never stays
    this._lock = Main.sessionMode.connect('updated', () => { if (Main.sessionMode.isLocked) this.end(); });
  }

  /** The open book, if there is one that can be seen. */
  _book() { return visible().find((w) => (w.get_title() ?? '').startsWith('Notes ')) ?? null; }

  _goal(book) {
    const a = this._area; if (!book) return {x: a.x + a.width / 2, y: a.y + a.height / 2, scale: 1};
    const f = book.get_frame_rect(); return {x: f.x + f.width * (this._left ? 0.30 : 0.70), y: f.y + f.height * 0.52, scale: Math.min(f.height * 0.80 / this._H, f.width * 0.44 / this._W)};
  }

  /** In from the bottom, up along one side, over the top, down the other side, and up into its place. */
  _route(book) {
    const a = this._area, s = Math.sign(this._side), g = this._to = this._goal(book), at = (x, y) => [a.x + a.width * (0.5 + s * x), a.y + a.height * y];
    const pts = [at(-0.10 - Math.abs(this._side) * 0.1, 1.42), at(-0.02, 0.98), at(0.27, 0.55), at(0.20, 0.17), at(-0.06, 0.13), at(-0.29, 0.42), [mix(at(-0.2, 0)[0], g.x, 0.35), a.y + a.height * 0.86], [g.x - s * a.width * 0.012, g.y + a.height * 0.20], [g.x, g.y]];
    const line = []; let long = 0; const q = (i) => pts[clamp(i, 0, pts.length - 1)];   // a smooth line through all of them, measured, so its speed can be chosen
    for (let i = 0; i < pts.length - 1; i++) for (let n = 0; n < 40; n++) { const t = n / 40, p = [0, 1].map((k) => 0.5 * (2 * q(i)[k] + (q(i + 1)[k] - q(i - 1)[k]) * t + (2 * q(i - 1)[k] - 5 * q(i)[k] + 4 * q(i + 1)[k] - q(i + 2)[k]) * t * t + (3 * q(i)[k] - q(i - 1)[k] - 3 * q(i + 1)[k] + q(i + 2)[k]) * t * t * t)); if (line.length) long += Math.hypot(p[0] - line.at(-1)[0], p[1] - line.at(-1)[1]); line.push([...p, long]); }
    line.push([...pts.at(-1), long + Math.hypot(pts.at(-1)[0] - line.at(-1)[0], pts.at(-1)[1] - line.at(-1)[1])]); this._line = line; this._long = line.at(-1)[2];
  }

  _along(d) { const l = this._line; let i = 1; while (i < l.length - 1 && l[i][2] < d) i++; const a = l[i - 1], b = l[i], p = clamp((d - a[2]) / (b[2] - a[2] || 1), 0, 1); return [mix(a[0], b[0], p), mix(a[1], b[1], p)]; }

  _soft() {   // drawn once: a blurred outline of the plane, and one of the open sheet
    const W = this._W, H = this._H, pad = 50, a = new St.Widget({reactive: false, width: W + 2 * pad, height: H + 2 * pad}); a.set_pivot_point(0.5, 0.5);
    const one = (pts) => { const d = new St.DrawingArea({width: W + 2 * pad, height: H + 2 * pad}); d.connect('repaint', () => { const cr = d.get_context(), [aw] = d.get_surface_size(); cr.scale(aw / (W + 2 * pad), aw / (W + 2 * pad)); cr.translate(pad, pad); cr.setLineJoin(Cairo.LineJoin.ROUND);
      cr.setOperator(Cairo.Operator.SOURCE); for (let i = 24; i >= 0; i--) { const p = 1 - i / 24; cr.setSourceRGBA(0, 0, 0, 0.40 * Math.pow(p, 1.7)); pts.forEach(([x, y], n) => (n ? cr.lineTo(x * W, y * H) : cr.moveTo(x * W, y * H))); cr.closePath(); cr.setLineWidth(Math.max(0.1, i * 3.8)); cr.fillPreserve(); cr.stroke(); } cr.$dispose(); }); a.add_child(d); return d; };
    a._plane = one([[0.5, 0.03], [0.87, 0.84], [0.87, 0.97], [0.13, 0.97], [0.13, 0.84]]); a._sheet = one([[0.03, 0.03], [0.97, 0.03], [0.97, 0.97], [0.03, 0.97]]); return a;
  }

  /** The page has arrived and is in the book. done(true) when the plane touches its place. */
  land(wait, done) { this._patience = clamp(wait || 1000, 0, 5000) / 1000; this._landed = GLib.get_monotonic_time(); this._done = done; }
  /** The page never came: the plane fades where it is. */
  leave() { if (this._landed || this._over || this._fading) return; this._fade(260); }
  _touch(ok) { const d = this._done; this._done = null; d?.(ok); }
  _fade(ms) { if (this._fading) return; this._fading = true; this._root.ease({opacity: 0, duration: ms, mode: Clutter.AnimationMode.EASE_OUT_QUAD, onStopped: () => this.end()}); }

  end() {
    if (this._over) return; this._over = true; this._clock?.stop(); this._clock = null; if (this._late) GLib.source_remove(this._late); this._late = 0; if (this._lock) Main.sessionMode.disconnect(this._lock); this._lock = 0;
    this._touch(false); const g = this._pictures.sort((a, b) => a - b); if (g.length > 20) globalThis.athenaPlane = [g.length, g[g.length >> 1], g[Math.floor(g.length * 0.98)], g.at(-1)];
    this._root.destroy(); this._gone();
  }

  _frame() {
    if (this._over) return; const now = GLib.get_monotonic_time(), t = (now - this._start) / 1e6 - this._wait; if (t < 0) return;
    if (this._seen) this._pictures.push((now - this._seen) / 1000); this._seen = now; if (!this._fading) this._root.opacity = 255;
    const a = this._area, f = this._flight, p = clamp(t / f, 0, 1), go = (q) => { return 1 - Math.pow(1 - q, 1.8); };   // fast in, slower and slower
    let [x, y] = this._along(this._long * go(p)); const d = this._long * go(p), [x1, y1] = this._along(Math.max(0, d - 26)), [x2, y2] = this._along(Math.min(this._long, d + 26));
    let to = Math.atan2(x2 - x1, y1 - y2); if (this._way !== undefined) while (Math.abs(to - this._way) > Math.PI) to -= Math.sign(to - this._way) * TAU;
    const dt = clamp((now - (this._was ?? now - 7000)) / 1e6, 0.001, 0.05); this._was = now; const rate = this._way === undefined ? 0 : (to - this._way) / dt; this._way = to; this._bank = mix(this._bank ?? 0, clamp(rate * 0.17, -0.95, 0.95), 1 - Math.exp(-dt * 11));   // it leans into the curve
    const straight = part(t, f - 0.24, f + 0.06), heading = mix(to, Math.round(to / TAU) * TAU, straight), open = t - (f - 0.16);
    const c = 1 - part(open, 0, OPEN * 0.42), b = 1 - part(open, OPEN * 0.26, OPEN * 0.72), k = 1 - part(open, OPEN * 0.58, OPEN);   // unfolds in the opposite order
    const g = this._goto; if (g) { const q = part((now - g.at) / 1e6, 0, 0.38); x = mix(x, g.to.x, q); y = mix(y, g.to.y, q); }
    const high = Math.sin(Math.PI * clamp(p * 1.06, 0, 1)), size = mix(0.46 + 0.13 * high, this._to.scale, part(open, 0, OPEN * 1.05)) * (g ? mix(1, g.to.scale / this._to.scale, part((now - g.at) / 1e6, 0, 0.38)) : 1), hover = open > OPEN ? Math.sin((open - OPEN) * 3) * 2 : 0;
    const pitch = -0.30 * (1 - part(open, -0.15, 0.2)) + 0.10 * Math.sin(t * 7) * (1 - straight), roll = this._bank * (1 - straight) + 0.05 * Math.sin(t * 9) * (1 - straight);
    this._draw({a: k, b, c, x, y: y - hover, heading, pitch, roll, size, air: mix(30 + 90 * high, 10, part(open, 0, OPEN))});
    if (this._left && this._landed && this._done && open > 0 && this._book()) { this._touch(true); this._turning = now; }   // a left page is the back of a leaf: the book turns it over below the plane while that unfolds
    if (open > OPEN + 0.03 && !this._fading && !(this._turning && now - this._turning < 1.1e6)) {
      const book = this._landed ? this._book() : null, long = (now - this._landed) / 1e6;
      if (book && !this._goto) { const to = this._goal(book); if (Math.hypot(to.x - x, to.y - y) > 30) this._goto = {to, at: now}; }   // the book opened somewhere else, or was moved: it glides over
      if (this._landed && (book ? !this._goto || now - this._goto.at > 4e5 : long > this._patience)) { this._touch(true); this._fade(book ? 240 : 380); }
      else if (open > 7) this._fade(400);
    }
  }

  _draw(q) {
    const W = this._W, H = this._H, s = this._shadow, far = 1 / (2.6 * H); s.set_position(q.x - s.width / 2 + q.air * 0.45, q.y - s.height / 2 + q.air); s.rotation_angle_z = q.heading * 180 / Math.PI; s.set_scale(q.size * mix(1, Math.cos(q.roll), 0.8), q.size * 0.98);
    s._plane.opacity = 255 * q.b; s._sheet.opacity = 255 * (1 - q.b);
    const order = q.b <= 0 ? [0, 1, 3, 2] : q.b < 0.5 ? [0, 3, 1, 2] : [0, 3, 2, 1], key = order.join('') ;
    if (key !== this._order) { this._order = key; for (const up of [0, 1]) for (const l of order) for (const p of this._pieces) if (p.layer === l && !!p.wing === !!up) this._root.set_child_above_sibling(p.actor, null); }
    const world = (p) => { const [cr, sr, cp, sp, ch, sh] = [Math.cos(q.roll), Math.sin(q.roll), Math.cos(q.pitch), Math.sin(q.pitch), Math.cos(q.heading), Math.sin(q.heading)], x = p[0] * cr + p[2] * sr, z = -p[0] * sr + p[2] * cr, y = p[1] * cp - z * sp; p[2] = p[1] * sp + z * cp; p[0] = x * ch - y * sh; p[1] = x * sh + y * ch; return p; };
    const o = world([0, -H * (0.5 + 0.06 * q.c), -0.06 * W * q.c]);
    for (const p of this._pieces) {
      const place = (x, y) => { const v = [x * p.side, y, 0]; if (p.layer > 1) turn(v, Math.PI / 4, q.a * Math.PI); if (p.layer === 1 || p.layer === 2) turn(v, R, q.b * Math.PI); if (p.wing) turn(v, this._keel, -q.c * WING); turn(v, 0, q.c * HALF); v[0] *= p.side; return world(v); };
      const u = place(1, 0), w = place(0, 1); let n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]]; const face = n[2] >= 0; if (!face) n = n.map((v) => -v);
      p.actor.visible = n[2] > 0.012; p.front.visible = face; p.back.visible = !face;
      let light = 1 + 0.5 * (-0.36 * n[0] - 0.48 * n[1] + 0.8 * n[2] - 0.8); if (p.layer < 2) light -= 0.07 * Math.sin(q.a * Math.PI); if (p.layer === 0 || p.layer === 3) light -= 0.07 * Math.sin(q.b * Math.PI); p.dark.opacity = clamp(1 - light, 0, 0.65) * 255;
      for (const [l, fold] of p.creases) l.opacity = 255 * Math.max(0.3, clamp(2 * [q.a, q.b, q.c][fold], 0, 1));
      // One matrix from the piece to the screen, with depth. Its own corner lies at (p.x, p.y) on the sheet.
      const m = [u, w, o].map((v, i) => { const deep = (i === 2 ? 1 : 0) - v[2] * far * q.size; return [v[0] * q.size + q.x * deep, v[1] * q.size + q.y * deep, deep]; }), e = [0, 1, 2].map((i) => m[0][i] * p.x + m[1][i] * p.y + m[2][i]);
      const g = new Graphene.Matrix(); g.init_from_float([m[0][0], m[0][1], 0, m[0][2], m[1][0], m[1][1], 0, m[1][2], 0, 0, 1, 0, e[0], e[1], 0, e[2]]); p.actor.set_transform(g);
    }
  }
}

const colour = (cr, hex, a = 1) => cr.setSourceRGBA(parseInt(hex.slice(0, 2), 16) / 255, parseInt(hex.slice(2, 4), 16) / 255, parseInt(hex.slice(4, 6), 16) / 255, a);

/** The small pink window that keeps you company while a file is on its way: the same one as on the phone, see Parcel.java. */
class Parcel {
  constructor(over) {
    this.done = 0; this._shown = 0; this._since = GLib.get_monotonic_time(); this._over = over; this._heard = this._since;
    const m = Main.layoutManager.primaryMonitor, u = this._u = clamp(m.height / 1080, 0.8, 2.5) * 1.25;
    this._moves = St.Settings.get().enable_animations;
    this._box = new St.DrawingArea({width: Math.round(290 * u), height: Math.round(200 * u), opacity: 0, accessible_name: 'A file is on its way'});
    this._box.set_pivot_point(0.5, 0.5); this._box.set_position(Math.round(m.x + (m.width - 290 * u) / 2), Math.round(m.y + m.height * 0.62 - 100 * u));
    this._box.connect('repaint', () => { const cr = this._box.get_context(); try { this._draw(cr); } finally { cr.$dispose(); } });
    Main.layoutManager.addTopChrome(this._box, {...FREE, trackFullscreen: false});
    if (this._moves) { this._box.set_scale(0.8, 0.8); this._box.ease({scale_x: 1, scale_y: 1, delay: 200, duration: 380, mode: Clutter.AnimationMode.EASE_OUT_BACK}); }
    this._box.ease({opacity: 255, delay: 200, duration: 180});   // most files are there sooner, and a flash of pink would only be noise
    this._tick = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 16, () => {
      const now = GLib.get_monotonic_time(); if (this.done !== this._last) { this._last = this.done; this._heard = now; }
      if (now - this._heard > 70e6) { this._tick = 0; this.leave(); this._over(); return GLib.SOURCE_REMOVE; }   // the program that sent it is gone
      this._shown += (this.done - this._shown) * 0.14; this._box.queue_repaint(); return GLib.SOURCE_CONTINUE;
    });
  }

  leave() {
    if (this._tick) GLib.source_remove(this._tick); this._tick = 0;
    const box = this._box; if (!box) return; this._box = null; box.remove_all_transitions();
    box.ease({opacity: 0, duration: 160, onStopped: () => box.destroy()});
  }

  _draw(cr) {
    const t = this._moves ? (GLib.get_monotonic_time() - this._since) / 1e6 : 0;
    cr.scale(this._u, this._u); cr.translate(145, 95);
    const round = (x, y, w, h, r) => { cr.newSubPath(); cr.arc(x + w - r, y + r, r, -Math.PI / 2, 0); cr.arc(x + w - r, y + h - r, r, 0, Math.PI / 2); cr.arc(x + r, y + h - r, r, Math.PI / 2, Math.PI); cr.arc(x + r, y + r, r, Math.PI, 1.5 * Math.PI); cr.closePath(); };
    const oval = (x, y, rx, ry) => { cr.save(); cr.translate(x, y); cr.scale(rx, ry); cr.newSubPath(); cr.arc(0, 0, 1, 0, TAU); cr.restore(); };
    for (let i = 9; i > 0; i--) { colour(cr, 'C2185B', 0.012); round(-118 - i, -72 - i + 5, 236 + 2 * i, 144 + 2 * i, 26 + i); cr.fill(); }
    colour(cr, 'FFE6EE'); round(-118, -72, 236, 144, 26); cr.fill();
    colour(cr, 'FFFFFF'); cr.setLineWidth(2.5); round(-114, -68, 228, 136, 23); cr.stroke();

    [[-84, -40, 5], [-62, -8, 3.5], [80, -44, 4], [60, -14, 5.5], [92, -2, 3]].forEach(([x, y, size], i) => {
      const glow = 0.35 + 0.65 * Math.sin(t * 2.1 + i * 1.7) ** 2, r = size * (0.7 + 0.5 * glow);
      cr.moveTo(x, y - r); for (const [a, b] of [[r, 0], [0, r], [-r, 0], [0, -r]]) cr.curveTo(x, y, x, y, x + a, y + b);
      colour(cr, i % 2 ? 'FFFFFF' : 'FF8FB3', glow); cr.fill();
    });

    const hop = Math.abs(Math.sin(t * 3.4)), squash = 1 - 0.07 * (1 - hop) * (t > 0 ? 1 : 0);
    colour(cr, 'B0305F', 0.15); oval(0, 7.5, 24 - 7 * hop, 2.5); cr.fill();
    cr.save(); cr.translate(0, 7 - 9 * hop); cr.rotate(3 * Math.PI / 180 * Math.sin(t * 3.4)); cr.scale(2 - squash, squash);
    colour(cr, 'FF8FB3'); round(-25, -40, 50, 40, 9); cr.fill();
    colour(cr, 'FFA9C4'); round(-28, -45, 56, 13, 6); cr.fill();
    colour(cr, 'FFF8FA'); cr.rectangle(-3.5, -45, 7, 13); cr.fill();
    for (const s of [-1, 1]) { cr.moveTo(0, -45); cr.curveTo(s * 6, -62, s * 24, -60, s * 19, -49); cr.curveTo(s * 16, -43, s * 7, -43, 0, -45); cr.fill(); }
    colour(cr, 'F2578A'); oval(0, -46, 4.2, 4.2); cr.fill();
    const blink = t % 2.8 > 2.65;
    for (const s of [-1, 1]) { colour(cr, '8A2F55'); oval(s * 9.5, -17.8, 2.6, blink ? 0.6 : 3.2); cr.fill(); colour(cr, 'F2578A', 0.4); oval(s * 16.2, -11.8, 3.8, 2.2); cr.fill(); }
    colour(cr, '8A2F55'); cr.setLineWidth(2); cr.setLineCap(Cairo.LineCap.ROUND); cr.arc(0, -13.2, 4.2, 0.45, Math.PI - 0.45); cr.stroke(); cr.restore();

    const end = -92 + 184 * Math.max(0.02, this._shown);
    colour(cr, 'FFFFFF'); round(-99, 20, 198, 14, 7); cr.fill();
    const g = new Cairo.LinearGradient(-92, 0, 92, 0); g.addColorStopRGBA(0, 1, 0.70, 0.80, 1); g.addColorStopRGBA(1, 0.95, 0.34, 0.54, 1);
    cr.setSource(g); round(-97, 22, Math.max(10, end + 97 + 5), 10, 5); cr.fill();
    const beat = 1 + 0.1 * Math.sin(t * 7); cr.save(); cr.translate(end, 27); cr.scale(beat, beat);
    for (const [r, c] of [[13.5, 'FFFFFF'], [10.5, 'F2578A']]) { cr.moveTo(0, r * 0.95); cr.curveTo(-r * 1.65, -r * 0.1, -r * 0.85, -r * 1.25, 0, -r * 0.42); cr.curveTo(r * 0.85, -r * 1.25, r * 1.65, -r * 0.1, 0, r * 0.95); colour(cr, c); cr.fill(); }
    cr.restore();

    const words = this.done <= 0 ? 'Packing it up…' : this.done < 0.9 ? `On its way… ${Math.round(this._shown * 100)}%` : 'Almost there!';
    cr.selectFontFace('Patrick Hand', Cairo.FontSlant.NORMAL, Cairo.FontWeight.NORMAL); cr.setFontSize(17); colour(cr, '8A2F55');
    const w = cr.textExtents(words).width; cr.moveTo(-w / 2, 57); cr.showText(words);
  }
}
