package in.grabthrow.helper;
import android.content.Context;
import android.graphics.*;
import android.view.Choreographer;
import android.view.View;

/** The small window hanging on the phone. It swings from its top edge as the hand moves, and grows to fill the screen when it opens. */
final class CardView extends View implements Choreographer.FrameCallback {
    private Bitmap pic; private String label = ""; private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG), text = new Paint(Paint.ANTI_ALIAS_FLAG), shade = new Paint(Paint.ANTI_ALIAS_FLAG);
    private float x = .5f, y = .42f, vx, vy, gx = .5f, gy = .42f, tx = .5f, ty = .42f, hx = .5f, hy = .42f, turn, spin, round, whirl, nod, dip, show, grow, rush, bar = -1; private final java.util.ArrayDeque<float[]> trail = new java.util.ArrayDeque<>(); private final Camera lens = new Camera(); private final Matrix bend = new Matrix(); private BitmapShader paper; private boolean mine, leaving, shown, opening, running; private long last; private Runnable after;
    CardView(Context c) { super(c); text.setTextAlign(Paint.Align.CENTER); text.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL)); shade.setColor(Color.WHITE); }
    void set(Bitmap b, String l) { if (b != pic) paper = b == null ? null : new BitmapShader(b, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP); pic = b; label = l == null ? "" : l; invalidate(); }
    private long held;   // when the hand was last seen here; 0: it never was
    void hold(float px, float py) { held = System.nanoTime(); leaving = false; if (!shown) { x = gx = px; y = gy = -.2f; vx = vy = 0; } shown = true; tx = .12f + .76f * px; ty = .12f + .76f * py; go(); }
    /** Comes in from the side facing the laptop, still moving, as if it never stopped. right: the hand left the laptop to its right. */
    void enter(boolean right) { held = 0; leaving = false; if (!shown && show < .3f) { x = right ? -.55f : 1.55f; y = .35f; vx = right ? 3.5f : -3.5f; vy = 0; show = 1; hx = .5f; hy = .42f; trail.clear(); } shown = true; go(); }
    private String[] names = {}; private int chosen;
    /** The devices without a camera, below the card, and the one the hand is on. */
    void names(String[] all, int on) { names = all; chosen = on; invalidate(); }
    private void row(Canvas c) {
        if (names.length == 0 || grow > 0 || !shown || leaving) return;
        float d = getResources().getDisplayMetrics().density, size = 17 * d, gap = 6 * d, high = 40 * d, wide = gap; text.setTextSize(size); float[] each = new float[names.length];
        for (int i = 0; i < names.length; i++) { each[i] = text.measureText(names[i]) + 30 * d; wide += each[i] + gap; }
        float at = 0; for (int i = 0; i < chosen; i++) at += each[i] + gap;   // more names than fit: the row slides so that the marked one is in sight
        float x = wide <= getWidth() - 16 * d ? (getWidth() - wide) / 2 : Math.max(getWidth() - 8 * d - wide, Math.min(8 * d, getWidth() / 2f - at - each[chosen] / 2)), y = getHeight() * .86f;
        shade.setColor(0xEB1C1A17); c.drawRoundRect(x, y - gap, x + wide, y + high + gap, high / 2 + gap, high / 2 + gap, shade); x += gap;
        for (int i = 0; i < names.length; i++) {
            if (i == chosen) { shade.setColor(0xFFFF9DB5); c.drawRoundRect(x, y, x + each[i], y + high, high / 2, high / 2, shade); }
            text.setColor(i == chosen ? 0xFF3B1F33 : Color.WHITE); text.setAlpha(255); c.drawText(names[i], x + each[i] / 2, y + high / 2 + size * .35f, text); x += each[i] + gap;
        }
    }
    void leave(boolean right) { names = new String[0]; leaving = true; gx = right ? -.7f : 1.7f; go(); }
    void hide() { shown = false; go(); }
    /** This phone's own screen comes off: from full size down into the hand. */
    void lift(Bitmap own, Runnable covered) { cover = 0; onCover = covered; set(own, ""); x = y = gx = gy = .5f; vx = vy = 0; show = grow = 1; mine = shown = true; opening = leaving = false; trail.clear(); go(); }
    /** home: the real home screen is behind the card now, else its own screen still is and gets covered. */
    void bare(boolean home) { clear = home; }
    private int cover; private Runnable onCover; private boolean clear;
    private float glow; private boolean bright; private final Paint lamp = new Paint();
    /** A bright frame around the screen, for a dark room. It fades in, and out again as the card opens. */
    void glow() { bright = true; invalidate(); }
    private void frame(Canvas c) {
        if (!bright) return; glow = Math.min(1, glow + .05f); float d = getResources().getDisplayMetrics().density, w = 34 * d, see = glow * (1 - grow); if (see <= 0) return;
        for (int i = 0; i < 4; i++) { boolean flat = i > 1; float far = i % 2 == 0 ? 0 : flat ? getHeight() : getWidth(), in = i % 2 == 0 ? w : far - w; int on = Color.argb((int) (255 * see), 255, 250, 240);
            lamp.setShader(new LinearGradient(flat ? 0 : far, flat ? far : 0, flat ? 0 : in, flat ? in : 0, new int[]{on, on, 0x00FFFAF0}, new float[]{0, .55f, 1}, Shader.TileMode.CLAMP));
            c.drawRect(flat ? 0 : Math.min(far, in), flat ? Math.min(far, in) : 0, flat ? getWidth() : Math.max(far, in), flat ? Math.max(far, in) : getHeight(), lamp); }
        if (glow < 1) postInvalidateOnAnimation();
    }
    private final Parcel parcel = new Parcel();
    void progress(float v) { if (bar < 0) parcel.reset(); bar = v; invalidate(); }
    void open(Runnable then) { if (mine && !shown) { x = y = gx = gy = .5f; grow = .4f; } shown = true; show = 1; leaving = false; opening = true; after = then; go(); }
    void calm() { opening = false; grow = 0; go(); }
    private void go() { if (!running) { running = true; last = System.nanoTime(); Choreographer.getInstance().postFrameCallback(this); } }
    @Override public void doFrame(long t) {
        float left = Math.min(.4f, Math.max(.001f, (t - last) / 1e9f)); last = t;
        if (onCover != null) { if (++cover == 3) { Runnable r = onCover; onCover = null; r.run(); } left = 0; }   // first it covers the screen completely, then what is behind it changes
        else if (cover > 0 && cover < 9) { cover++; left = 0; }
        while (left > 0) { step(Math.min(.012f, left)); left -= .012f; }   // small steps, so it keeps real time even when the phone draws slowly
        if (leaving && (x < -.6f || x > 1.6f)) { shown = false; show = 0; leaving = false; }
        if (mine && !shown && !opening) { show = 0; invalidate(); }
        trail.addLast(new float[]{t / 1e9f, x, y, turn, round, nod}); while (trail.size() > 2 && t / 1e9f - trail.peekFirst()[0] > .2f) trail.pollFirst();
        if (grow >= 1 && after != null) { Runnable r = after; after = null; r.run(); }
        invalidate();
        if (shown || show > .01f || (opening && grow < 1)) Choreographer.getInstance().postFrameCallback(this); else running = false;
    }
    /** Nobody holds it any more: it drifts to the nearer edge and waits there, a strip of it still in sight, until the hand is back. */
    private boolean rests() { return shown && !leaving && !opening && held > 0 && last - held > (hx < .3f || hx > .7f ? 1_200_000_000L : 2_500_000_000L); }
    private void step(float dt) {
        boolean rest = rests(); float pull = rest ? 8 : 52, k = (float) Math.exp(-dt * pull), ox = x - gx, oy = y - gy, ax = (vx + pull * ox) * dt, ay = (vy + pull * oy) * dt;   // a spring without bounce
        vx = (vx - pull * ax) * k; x = gx + (ox + ax) * k; vy = (vy - pull * ay) * k; y = gy + (oy + ay) * k; show += ((shown ? 1 : 0) - show) * (1 - (float) Math.exp(-dt * 16));
        spin += (150 * (Math.max(-5, Math.min(5, vx * 2.5f)) - turn) - 13 * spin) * dt; turn += spin * dt;   // swings round with its speed and settles with a wobble
        whirl += (150 * (Math.max(-16, Math.min(16, vx * 7)) - round) - 13 * whirl) * dt; round += whirl * dt; dip += (150 * (Math.max(-11, Math.min(11, -vy * 7)) - nod) - 13 * dip) * dt; nod += dip * dt;
        float to = opening ? 1 : 0, w = opening ? 24 : 15, q = (float) Math.exp(-dt * w), o = grow - to, a = (rush + w * o) * dt; rush = (rush - w * a) * q; grow = to + (o + a) * q; if (Math.abs(grow - to) < .003f) { grow = to; rush = 0; }   // leaves at once and settles softly, both ways
        hx += (tx - hx) * Math.min(1, dt / .03f); hy += (ty - hy) * Math.min(1, dt / .03f); if (shown && !leaving) { gx = rest ? hx < .5f ? -.14f : 1.14f : hx; gy = hy; }   // glides between two camera pictures
    }
    @Override protected void onDraw(Canvas c) {
        if (show < .01f) { frame(c); return; }
        float e = grow, fast = Math.max(0, Math.min(1, ((float) Math.hypot(vx, vy) - .7f) / 3));
        if (mine) { if (e < .98f || !clear) c.drawColor(clear ? Color.argb((int) (46 * show), 5, 6, 10) : Color.rgb(8, 9, 14)); } else c.drawColor(Color.argb((int) (110 * show + 90 * e), 5, 6, 10));   // its own screen has left, and the wallpaper shows behind the card
        frame(c);
        if (fast > 0 && e == 0 && pic != null) for (int i = 3; i > 0; i--) {   // where it was a moment ago, seen only while it moves fast
            float[] p = trail.peekFirst(); if (p == null) break; for (float[] q : trail) if (last / 1e9f - q[0] >= i * .034f) p = q;
            window(c, p[1], p[2], p[3], p[4], p[5], 0, fast * (i == 1 ? .38f : i == 2 ? .22f : .11f), false);
        }
        window(c, x, y, turn, round, nod, e, 1, true);
        row(c);
    }
    private void window(Canvas c, float x, float y, float turn, float round, float nod, float e, float see, boolean real) {
        float W = getWidth(), H = getHeight(), d = getResources().getDisplayMetrics().density;
        float ratio = pic == null ? 1.5f : pic.getWidth() / (float) pic.getHeight(), w = Math.min(Math.min(W * (ratio > 1 ? .8f : .54f), (ratio > 1 ? 460 : 300) * d), H * .5f * ratio), h = w / ratio;   // a card on a tablet too, never a wall
        w += (W - w) * e; h += (H - h) * e; float cx = x * W + (W / 2 - x * W) * e, cy = y * H + (H / 2 - y * H) * e, s = .6f + .4f * show, on = show * see, corner = 22 * d * (1 - e);
        float sx = 1 + Math.min(.1f, Math.abs(vx) * .02f) * (1 - e), sy = 1 + Math.min(.1f, Math.abs(vy) * .02f) * (1 - e);
        lens.save(); lens.setLocation(0, 0, -14 * d / 2.6f); lens.rotateX(-nod * (1 - e)); lens.rotateY(round * (1 - e)); lens.getMatrix(bend); lens.restore();
        c.save(); c.translate(cx, cy); c.rotate(turn * (1 - e)); c.concat(bend); c.scale(s * sx / sy, s * sy / sx);
        RectF r = new RectF(-w / 2, -h / 2, w / 2, h / 2);
        if (real) { if (e < .98f) for (int i = 7; i > 0; i--) { float g = i * 3.4f * d * (1 - e); shade.setAlpha((int) (15 * on)); shade.setColor(Color.argb((int) (15 * on), 0, 0, 0)); c.drawRoundRect(r.left - g, r.top - g + 7 * d, r.right + g, r.bottom + g + 9 * d, corner + g, corner + g, shade); }
            if (pic == null) { shade.setColor(tint()); shade.setAlpha((int) (255 * on)); c.drawRoundRect(r, corner, corner, shade); } }
        if (pic != null) {
            Matrix m = new Matrix(); float z = Math.max(w / pic.getWidth(), h / pic.getHeight()); m.setScale(z, z); m.postTranslate(-pic.getWidth() * z / 2, -pic.getHeight() * z / 2);
            paper.setLocalMatrix(m); p.setShader(paper); p.setAlpha((int) (255 * on)); c.drawRoundRect(r, corner, corner, p);
        } else if (!label.isEmpty()) {   // no picture: its first letter, large, and its name
            text.setColor(Color.WHITE); text.setAlpha((int) (255 * on)); text.setTextSize(84 * d); c.drawText(label.substring(0, label.offsetByCodePoints(0, 1)).toUpperCase(java.util.Locale.ROOT), 0, 18 * d, text);
            text.setTextSize(18 * d); c.drawText(fit(label, w - 32 * d), 0, 58 * d, text); }
        if (real && bar >= 0 && bar < 1) { parcel.draw(c, w, h, bar, d); postInvalidateOnAnimation(); }
        c.restore();
    }
    private static final int[] TINTS = {0xFF2546E8, 0xFFF4401F, 0xFF0E7C5A, 0xFF7A3FF2, 0xFFB8330F, 0xFF0B6E99};
    private int tint() { return TINTS[Math.floorMod(label.hashCode(), TINTS.length)]; }
    private String fit(String s, float w) { int n = text.breakText(s, true, w, null); return n >= s.length() ? s : s.substring(0, Math.max(0, n - 1)) + "\u2026"; }
}
