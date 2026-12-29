// The carried window: shrinks to a card, follows the hand, grows back. throw.py drives it over a private socket.
// When that connection ends for any reason, the window goes back to its place, so nothing can stay small.
import Clutter from 'gi://Clutter';
import Cogl from 'gi://Cogl';
import GdkPixbuf from 'gi://GdkPixbuf';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import Meta from 'gi://Meta';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const WIDTH = 0.30, GROW = 420, PULL = 30, GHOSTS = 3;   // share of the screen; ms; how tightly it follows; shadows of itself trailing behind
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

const real = (w) => w && !w.minimized && !w.is_skip_taskbar() && [Meta.WindowType.NORMAL, Meta.WindowType.DIALOG, Meta.WindowType.MODAL_DIALOG].includes(w.get_window_type());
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
    this._conn?.close(null); this._conn = null; this._finish(); this.sign('');
  }

  _serve(conn) {
    let taken = false;   // a line that only shows a sign never takes the window from another
    const input = new Gio.DataInputStream({base_stream: conn.get_input_stream()});
    const next = () => input.read_line_async(GLib.PRIORITY_DEFAULT, null, (s, r) => {
      let line = null;
      try { [line] = s.read_line_finish_utf8(r); } catch { /* closed */ }
      if (line === null) { if (this._conn === conn) { this._conn = null; this.back(); } return; }
      let ok = false, m = {};
      try { m = JSON.parse(line); } catch { /* answered with false */ }
      if (m.do === 'sign') ok = this.sign(m.text);
      else {
        if (!taken) { taken = true; this._conn?.close(null); this._conn = conn; }
        if (this._conn !== conn) return;
        try { ok = this._do(m); } catch (e) { logError(e, 'grab-throw card'); }
      }
      if (ok !== undefined) try { conn.get_output_stream().write(`${JSON.stringify({ok, motion: this._motion()})}\n`, null); } catch { /* gone */ }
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
      case 'back': return this.back();
      case 'land': return this.land();
      case 'gone': this._finish(); return true;
      case 'close': return this.close(m.window, m.key);
    }
    return false;
  }

  /** With the sounds off, this shows that the camera is on. No text takes it away; so does the end of the throw, see start.js. */
  sign(text) {
    if (!text) { this._sign?.destroy(); this._sign = null; return true; }
    if (!this._sign) {
      this._sign = new St.BoxLayout({style: 'background-color: rgba(28,26,23,.92); border-radius: 20px; padding: 9px 18px; spacing: 10px;'});
      this._sign.add_child(new St.Widget({style: 'background-color: #ff5a4d; border-radius: 5px; width: 10px; height: 10px;', y_align: Clutter.ActorAlign.CENTER}));
      this._sign._words = new St.Label({style: 'color: white; font-size: 14px;', y_align: Clutter.ActorAlign.CENTER}); this._sign.add_child(this._sign._words);
      Main.layoutManager.addTopChrome(this._sign, {affectsInputRegion: false});
    }
    this._sign._words.text = text; const m = Main.layoutManager.primaryMonitor, [, w] = this._sign.get_preferred_width(-1);
    this._sign.set_position(Math.round(m.x + (m.width - w) / 2), m.y + Main.panel.height + 14); return true;
  }

  _motion() {   // how evenly it was drawn, for the diary: pictures, the middle and the slowest gap between them, in ms
    const g = [...(this._gaps ?? [])].sort((a, b) => a - b); return g.length < 20 ? null : [g.length, Math.round(g[g.length >> 1] * 10) / 10, Math.round(g[Math.floor(g.length * 0.98)]), Math.round(g.at(-1))];
  }

  grab(m) {
    this._gaps = [];
    if (this._box) this._finish();
    if (m.title) this._win = visible().find((w) => w.get_title() === m.title) ?? visible().find((w) => w.get_title()?.startsWith(m.title)) ?? this._win;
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
    content.set_bytes(pic.read_pixel_bytes(), pic.get_has_alpha() ? Cogl.PixelFormat.RGBA_8888 : Cogl.PixelFormat.RGB_888, pic.get_width(), pic.get_height(), pic.get_rowstride());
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
    const b = new St.BoxLayout({vertical: true, width: w, height: h, style: 'background-color: #f7f5f0; border-radius: 18px; padding: 22px; spacing: 14px;'});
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
      const k = Math.exp(-dt * PULL), off = n[i] - g[i], push = (v[i] + PULL * off) * dt;
      v[i] = (v[i] - PULL * push) * k; n[i] = g[i] + (off + push) * k;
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

  off(side) {   // the S26 has it now: it flies off this edge and arrives there
    if (!this._box) return false;
    this._mode = 'off'; this._from = null; const a = this._area, half = this._box.width * this._small / 2 + 260;
    this._goal.x = side === 'left' ? a.x - half : a.x + a.width + half; this._dim?.ease({opacity: 0, duration: 300}); return true;
  }

  land() {   // it opens here: the card waits in the middle and turns into its new window. No other window is touched.
    if (!this._box) return false;
    const a = this._area, before = global.display.focus_window; this._mode = 'land'; this._from = null;
    Object.assign(this._goal, {x: a.x + a.width / 2, y: a.y + a.height / 2, scale: 1});
    const take = (w, front) => { if (this._mode === 'land' && real(w) && w.get_compositor_private()?.width > 0) { if (front) w.activate(global.get_current_time()); this._become(w.get_compositor_private()); } };
    this._watch = [[global.window_manager, global.window_manager.connect('map', (_m, actor) => take(actor.meta_window, true))],
      [global.display, global.display.connect('window-demands-attention', (_d, w) => take(w, true))],   // it was open already
      [global.display, global.display.connect('notify::focus-window', () => { const w = global.display.focus_window; if (w && w !== before) take(w); })]];
    this._late = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 8000, () => { this._late = 0; const b = this._box; this._unwatch(); b?.ease({opacity: 0, duration: 250, onStopped: () => { if (this._box === b) this._finish(); }}); return GLib.SOURCE_REMOVE; });
    return true;
  }

  _unwatch() { this._watch?.forEach(([o, id]) => o.disconnect(id)); this._watch = null; if (this._late) GLib.source_remove(this._late); this._late = 0; }

  _become(actor) {   // both have the same shape and place all the way, while one melts into the other
    this._unwatch(); this._mode = 'become'; this._clock?.stop(); this._clock = null; this._ghosts.forEach((g) => { g.opacity = 0; });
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
    const b = this._box; if (!b) return false;
    if (this._guest) { if (!['land', 'become'].includes(this._mode)) this._finish(); return true; }
    b.show();
    this._clock?.stop(); this._clock = null; this._mode = 'back';
    this._ghosts.forEach((g) => { g.opacity = 0; }); this._dim?.ease({opacity: 0, duration: GROW});
    const h = this._home, item = !this._actor && !this._lifted;
    b.ease({x: h.x, y: h.y, scale_x: item ? 0.6 : 1, scale_y: item ? 0.6 : 1, rotation_angle_x: 0, rotation_angle_y: 0, rotation_angle_z: 0, opacity: item ? 0 : 255, duration: GROW,
      mode: item ? Clutter.AnimationMode.EASE_OUT_CUBIC : Clutter.AnimationMode.EASE_OUT_EXPO, onStopped: () => { if (this._box === b) this._finish(); }});
    return true;
  }

  // Chrome's add-on is silent, so the tab is closed the way a person would. Only if it still shows the very page that was thrown.
  _closeTab(win, title) {
    if (!win || !(win.get_title() ?? '').replace(/^\(\d+\+?\)\s*/, '').startsWith(title)) return;
    Main.activateWindow(win);   // leaves the overview too, or its search box would get the keys
    this._keys ??= Clutter.get_default_backend().get_default_seat().create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
    let tries = 0, ready = 0;
    GLib.timeout_add(GLib.PRIORITY_DEFAULT, 60, () => {
      ready = global.display.focus_window === win && !Main.overview.visible ? ready + 1 : 0;
      if (ready < 2) return ++tries < 12 ? GLib.SOURCE_CONTINUE : GLib.SOURCE_REMOVE;
      const press = (k, on) => this._keys.notify_keyval(GLib.get_monotonic_time(), k, on ? Clutter.KeyState.PRESSED : Clutter.KeyState.RELEASED);
      press(Clutter.KEY_Control_L, true); press(Clutter.KEY_w, true); press(Clutter.KEY_w, false); press(Clutter.KEY_Control_L, false);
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
    this._unwatch(); this._clock?.stop(); this._clock = null;
    if (this._actor) { this._actor.disconnect(this._goneId); if (!hidden) this._actor.opacity = 255; this._actor = null; }
    const b = this._box; this._box = null; this._mode = null;
    this._ghosts?.forEach((g) => g.destroy()); this._ghosts = []; b?.destroy(); const d = this._dim; this._dim = null;
    d?.ease({opacity: 0, duration: 200, onStopped: () => d.destroy()});
  }
}
