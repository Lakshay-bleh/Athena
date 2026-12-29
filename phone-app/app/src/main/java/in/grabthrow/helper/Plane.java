package in.grabthrow.helper;
import android.content.Context;
import android.graphics.*;
import android.os.*;
import android.os.Process;
import android.view.*;
import java.util.*;

/** The page itself folds into a paper plane and flies off the top of the screen. It is really folded: eight creases run out of the nose on each half, and every piece turns around its own crease with its part of the picture.
 *  The laptop's desktop add-on (shell-ext/card.js) folds the same sheet in the same way, so it is one plane on both screens.
 *  It is drawn by its own thread on its own surface: the camera starts for the next page at the same time, and that holds up everything else on the screen. */
final class Plane extends SurfaceView implements Choreographer.FrameCallback, SurfaceHolder.Callback {
    private static final double Q = Math.PI / 4, R = Math.PI / 8, HALF = Math.toRadians(76), WING = Math.toRadians(68);
    /** One piece of paper: its outline on the page, which folds move it, and whether it is part of a wing. */
    private static final class Piece { final Path edge = new Path(); final float[] crease = new float[4]; int layer, side, cut; boolean wing; }
    private final List<Piece> pieces = new ArrayList<>(); private final Paint front = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG), back = new Paint(front), line = new Paint(Paint.ANTI_ALIAS_FLAG), dark = new Paint(Paint.FILTER_BITMAP_FLAG);
    private final float W, H, x0, y0; private final double keel; private final Bitmap shadow; final Bitmap whole; private Bitmap desk; private RectF deskAt; private float[] from; private final Matrix m = new Matrix(); private final float[] v = new float[9];
    private final float vx, d; private final double fold, away; private Runnable then; private volatile long start; private volatile boolean home, gone = true; private boolean drawable, shown;
    private final Handler ui = new Handler(Looper.getMainLooper()), own; private final HandlerThread thread = new HandlerThread("plane", Process.THREAD_PRIORITY_DISPLAY); private final java.util.concurrent.CountDownLatch off = new java.util.concurrent.CountDownLatch(1);
    static double slow = 1;   // only test builds change it
    int frames; float slowest; private long last;

    /** at: where the page is on the screen. vx, vy: how it was flicked, in screen heights a second; 0 for a tap. */
    Plane(Context c, Bitmap page, RectF at, float vx, float vy) {
        super(c); W = at.width(); H = at.height(); x0 = at.centerX(); y0 = at.centerY(); this.vx = Math.max(-1.2f, Math.min(1.2f, vx)); d = getResources().getDisplayMetrics().density; float hard = Math.max(0, Math.min(1, (-vy - .6f) / 3)); fold = .70 - .16 * hard; away = .30 - .10 * hard; keel = Math.atan(.12 * W / H);
        Matrix fit = new Matrix(); fit.setScale(W / page.getWidth(), H / page.getHeight()); fit.postTranslate(-W / 2, 0); whole = page; front.setShader(shade(page, fit));
        Bitmap b = Bitmap.createBitmap(Math.max(1, Math.round(W / 2)), Math.max(1, Math.round(H / 2)), Bitmap.Config.ARGB_8888); Canvas k = new Canvas(b); k.drawColor(0xFFF6F2E9); Paint through = new Paint(Paint.FILTER_BITMAP_FLAG); through.setAlpha(26); k.drawBitmap(page, null, new RectF(0, 0, b.getWidth(), b.getHeight()), through);   // thin paper: the writing shines through a little
        fit = new Matrix(); fit.setScale(W / b.getWidth(), H / b.getHeight()); fit.postTranslate(-W / 2, 0); back.setShader(shade(b, fit)); line.setStyle(Paint.Style.STROKE); line.setStrokeWidth(1.1f * d);
        double[] cut = {0, keel, R, Q - keel, Q, Q + keel, 3 * R, 2 * Q - keel, 2 * Q}; int[] layer = {0, 0, 1, 1, 2, 2, 3, 3}; boolean[] wing = {false, true, true, false, false, true, true, false};
        for (int s = -1; s <= 1; s += 2) for (int i = 0; i < 8; i++) { Piece p = new Piece(); p.side = s; p.layer = layer[i]; p.wing = wing[i]; p.cut = i; for (int e = 0; e < 2; e++) { double g = cut[i + e], far = Math.min(W / 2 / Math.max(1e-9, Math.sin(g)), H / Math.max(1e-9, Math.cos(g))); p.crease[2 * e] = (float) (s * far * Math.sin(g)); p.crease[2 * e + 1] = (float) (far * Math.cos(g)); }
            if (wedge(p.edge, cut[i], cut[i + 1], s)) pieces.add(p); }
        for (Paint p : new Paint[]{front, back}) { p.setStyle(Paint.Style.FILL_AND_STROKE); p.setStrokeWidth(2.2f); p.setStrokeJoin(Paint.Join.BEVEL); }   // the pieces overlap by a hair, so no gap shows between them
        shadow = soft(); setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO); setZOrderOnTop(true); getHolder().setFormat(PixelFormat.TRANSLUCENT); getHolder().addCallback(this); thread.start(); own = new Handler(thread.getLooper());
    }
    /** The photo it lies on, and where its four corners are on the screen: it comes loose from there. */
    void lies(Bitmap photo, RectF at, float[] corners) { desk = photo; deskAt = at; from = corners; }
    /** Folded from the sheet alone, not from the table around it. */
    static Plane of(Context c, Bitmap page, RectF at, float vx, float vy) {
        float k = at.width() / page.getWidth(); float[] q = sheet(page); if (q == null) return new Plane(c, small(page, k), at, vx, vy); { float mx = (q[0] + q[2] + q[4] + q[6]) / 4, my = (q[1] + q[3] + q[5] + q[7]) / 4; for (int i = 0; i < 8; i++) q[i] += ((i % 2 == 0 ? mx : my) - q[i]) * .012f; }   // a little inside, so nothing of the table sticks to it
        for (int i = 0; i < 8; i++) q[i] *= k; float wide = (float) (Math.hypot(q[2] - q[0], q[3] - q[1]) + Math.hypot(q[4] - q[6], q[5] - q[7])) / 2, tall = (float) (Math.hypot(q[6] - q[0], q[7] - q[1]) + Math.hypot(q[4] - q[2], q[5] - q[3])) / 2, x = at.left + (q[0] + q[2] + q[4] + q[6]) / 4, y = at.top + (q[1] + q[3] + q[5] + q[7]) / 4;
        Bitmap photo = small(page, k), flat = flat(photo, q, Math.round(wide), Math.round(tall)); photo = photo.copy(Bitmap.Config.ARGB_8888, true); empty(photo, q); for (int i = 0; i < 8; i++) q[i] += i % 2 == 0 ? at.left : at.top;
        Plane p = new Plane(c, flat, new RectF(x - wide / 2, y - tall / 2, x + wide / 2, y + tall / 2), vx, vy); p.lies(photo, at, q); return p;
    }
    /** The place where the sheet lay, in the colour of the table around it. */
    private static void empty(Bitmap b, float[] q) {
        float mx = (q[0] + q[2] + q[4] + q[6]) / 4, my = (q[1] + q[3] + q[5] + q[7]) / 4; int red = 0, green = 0, blue = 0; Path p = new Path();
        for (int i = 0; i < 4; i++) { float x = q[2 * i] - mx, y = q[2 * i + 1] - my; int c = b.getPixel(Math.max(0, Math.min(b.getWidth() - 1, Math.round(mx + x * 1.06f))), Math.max(0, Math.min(b.getHeight() - 1, Math.round(my + y * 1.06f)))); red += Color.red(c); green += Color.green(c); blue += Color.blue(c); if (i == 0) p.moveTo(mx + x * 1.03f, my + y * 1.03f); else p.lineTo(mx + x * 1.03f, my + y * 1.03f); } p.close();
        Paint k = new Paint(Paint.ANTI_ALIAS_FLAG); k.setColor(Color.rgb(red * 23 / 100, green * 23 / 100, blue * 23 / 100)); new Canvas(b).drawPath(p, k);
    }
    static Bitmap small(Bitmap b, float k) { return k >= 1 ? b : Bitmap.createScaledBitmap(b, Math.max(1, Math.round(b.getWidth() * k)), Math.max(1, Math.round(b.getHeight() * k)), true); }
    /** The corners of the sheet in this photo, see Paper.corners. */
    static float[] sheet(Bitmap photo) {
        float k = 120f / Math.max(photo.getWidth(), photo.getHeight()); int w = Math.max(8, Math.round(photo.getWidth() * k)), h = Math.max(8, Math.round(photo.getHeight() * k));
        Bitmap s = Bitmap.createScaledBitmap(photo, w * 3, h * 3, true); s = Bitmap.createScaledBitmap(s, w, h, true).copy(Bitmap.Config.ARGB_8888, false); int[] c = new int[w * h]; s.getPixels(c, 0, w, 0, 0, w, h);
        float[] q = Paper.corners(c, w, h); if (q != null) for (int i = 0; i < 8; i++) q[i] *= i % 2 == 0 ? photo.getWidth() / (float) w : photo.getHeight() / (float) h; return q;
    }
    /** The sheet seen from straight above, small enough for the screen. */
    static Bitmap flat(Bitmap photo, float[] q, int wide, int tall) {
        Bitmap b = Bitmap.createBitmap(wide, tall, Bitmap.Config.ARGB_8888); Matrix m = new Matrix(); m.setPolyToPoly(q, 0, new float[]{0, 0, wide, 0, wide, tall, 0, tall}, 0, 4); new Canvas(b).drawBitmap(photo, m, new Paint(Paint.FILTER_BITMAP_FLAG)); return b;
    }
    private static BitmapShader shade(Bitmap b, Matrix fit) { BitmapShader s = new BitmapShader(b, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP); s.setLocalMatrix(fit); return s; }
    /** The part of the page between two angles from the middle line, seen from the nose. */
    private boolean wedge(Path p, double from, double to, int side) {
        List<double[]> l = new ArrayList<>(List.of(new double[]{0, 0}, new double[]{W / 2, 0}, new double[]{W / 2, H}, new double[]{0, H})); l = cut(l, from, 1); l = cut(l, to, -1); if (l.size() < 3) return false;
        for (int i = 0; i < l.size(); i++) { float x = (float) (l.get(i)[0] * side), y = (float) l.get(i)[1]; if (i == 0) p.moveTo(x, y); else p.lineTo(x, y); } p.close(); return true;
    }
    private static List<double[]> cut(List<double[]> l, double angle, int keep) {
        List<double[]> out = new ArrayList<>(); double c = Math.cos(angle), s = Math.sin(angle);
        for (int i = 0; i < l.size(); i++) { double[] a = l.get(i), b = l.get((i + 1) % l.size()); double p = keep * (a[0] * c - a[1] * s), q = keep * (b[0] * c - b[1] * s); if (p >= -1e-6) out.add(a); if (p > 1e-6 && q < -1e-6 || p < -1e-6 && q > 1e-6) { double t = p / (p - q); out.add(new double[]{a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t}); } }
        return out;
    }
    private Bitmap soft() {
        int w = 48, h = Math.max(8, Math.round(48 * H / W)); Bitmap b = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888); Canvas c = new Canvas(b); Paint p = new Paint(Paint.ANTI_ALIAS_FLAG); p.setMaskFilter(new BlurMaskFilter(5, BlurMaskFilter.Blur.NORMAL)); p.setColor(Color.BLACK);
        Path o = new Path(); o.moveTo(w / 2f, 6); o.lineTo(w - 7, h * .84f); o.lineTo(w - 7, h - 7); o.lineTo(7, h - 7); o.lineTo(7, h * .84f); o.close(); c.drawPath(o, p); return b;
    }

    /** Folds and flies. there: its first picture is on the screen; then: it has left. Both run on the screen's thread. */
    void fly(Runnable there, Runnable then) { this.there = there; this.then = then; home = false; ui.postDelayed(late, 500); synchronized (this) { if (drawable) begin(); } }
    /** Nobody took it: it comes in again from the top and unfolds where it was. */
    void comeBack(Runnable then) { this.then = then; home = true; begin(); }
    /** The moment it leaves the screen, by the phone's running clock. Waits until it has started. */
    long leaves() throws InterruptedException { off.await(800, java.util.concurrent.TimeUnit.MILLISECONDS); return (start == 0 ? SystemClock.uptimeMillis() : start) + (long) ((LOOSE + fold + .10 + away * .8) * 1000 * slow); }
    void stop() { gone = true; then = there = null; ui.removeCallbacks(late); thread.quitSafely(); if (getParent() instanceof ViewGroup g) g.removeView(this); }
    private Runnable there; private final Runnable late = this::begin;   // without a surface it flies unseen: the page still goes its way
    private synchronized void begin() { if (!gone) return; gone = false; last = 0; ui.removeCallbacks(late); own.post(() -> { start = SystemClock.uptimeMillis(); off.countDown(); Choreographer.getInstance().postFrameCallback(this); }); }
    @Override public void surfaceCreated(SurfaceHolder h) { synchronized (this) { drawable = true; if (then != null && !home && start == 0) begin(); } if (Build.VERSION.SDK_INT >= 30) try { h.getSurface().setFrameRate(getDisplay().getMode().getRefreshRate(), Surface.FRAME_RATE_COMPATIBILITY_DEFAULT); } catch (RuntimeException e) { /* only a wish */ } }
    @Override public void surfaceChanged(SurfaceHolder h, int f, int w, int t) { }
    @Override public void surfaceDestroyed(SurfaceHolder h) { synchronized (this) { drawable = false; } }
    @Override public void doFrame(long nanos) {
        if (gone) return; if (last != 0) { frames++; slowest = Math.max(slowest, (nanos - last) / 1e6f); } last = nanos; double t = (SystemClock.uptimeMillis() - start) / 1000. / slow; boolean over = t >= (home ? .95 : whole());
        synchronized (this) { if (drawable) { Canvas on = null; try { on = getHolder().getSurface().lockHardwareCanvas(); on.drawColor(0, PorterDuff.Mode.CLEAR); if (!over || home) paint(on, t); } catch (RuntimeException e) { android.util.Log.w(Catch.TAG, "plane", e); } finally { if (on != null) getHolder().getSurface().unlockCanvasAndPost(on); } } }
        if (!shown) { shown = true; Runnable r = there; if (r != null) ui.post(r); }
        if (over) { gone = true; ui.post(() -> { Runnable r = then; then = null; if (r != null) r.run(); }); return; }
        Choreographer.getInstance().postFrameCallback(this);
    }

    private static double part(double t, double from, double to) { double p = Math.max(0, Math.min(1, (t - from) / (to - from))); return p * p * p * (p * (6 * p - 15) + 10); }
    private double a, b, c;   // how far each fold is: the corners, the edges, the keel with the wings
    double whole() { return LOOSE + fold + .10 + away; }
    private static final double LOOSE = .10;   // the sheet comes off the desk and turns straight
    void paint(Canvas on, double t) {
        if (!home && desk != null) { int see = (int) (255 * (1 - part(t, 0, .26))); if (see > 0) { dark.setAlpha(see); on.drawBitmap(desk, null, deskAt, dark); } }
        if (!home && t < LOOSE && from != null) {
            float p = (float) part(t, 0, LOOSE); float[] to = {x0 - W / 2, y0 - H / 2, x0 + W / 2, y0 - H / 2, x0 + W / 2, y0 + H / 2, x0 - W / 2, y0 + H / 2}, q = new float[8]; for (int i = 0; i < 8; i++) q[i] = from[i] + (to[i] - from[i]) * p;
            m.setPolyToPoly(new float[]{0, 0, whole.getWidth(), 0, whole.getWidth(), whole.getHeight(), 0, whole.getHeight()}, 0, q, 0, 4); dark.setAlpha(255); on.drawBitmap(whole, m, dark); return;
        }
        if (!home) t -= LOOSE; double pitch, roll, heading, scale, x = x0, y = y0;
        if (!home) {
            a = part(t, .02, fold * .44); b = part(t, fold * .40, fold * .74); c = part(t, fold * .68, fold * 1.04); double wind = part(t, fold * .72, fold + .10), go = Math.max(0, (t - fold - .06) / (away + .04)); go = go * go * (1.35 - .35 * go);
            heading = vx * .45 * wind; pitch = -.5 * part(t, fold * .7, fold + .12); roll = .20 * Math.sin(part(t, 0, fold) * Math.PI) * (vx < 0 ? -1 : 1) + vx * .5 * go; scale = 1 - .24 * part(t, 0, fold * .9) - .16 * Math.min(1, go);
            double way = (y0 + H) * 1.12 * go; x += Math.sin(heading) * way; y += .045 * H * wind * (1 - Math.min(1, go * 3)) - Math.cos(heading) * way;
        } else {
            double in = part(t, 0, .48), p = 1 - Math.pow(1 - Math.min(1, t / .48), 3); a = 1 - part(t, .72, .95); b = 1 - part(t, .56, .80); c = 1 - part(t, .40, .64); heading = 0; pitch = .35 * (1 - in); roll = .4 * Math.sin(t * 5.2) * (1 - part(t, .3, .7)); scale = .70 + .30 * part(t, .3, .9); y -= (y0 + H) * (1 - p);
        }
        double lift = Math.min(1, a) * (1 - .2 * a); dark.setAlpha((int) (90 * Math.max(0, Math.min(1, a * 2)))); float gap = (float) (.05 * H * lift);
        on.save(); on.translate((float) x + gap * .4f, (float) y + gap); on.rotate((float) Math.toDegrees(heading)); on.scale((float) (scale * W / shadow.getWidth() * (1 - .1 * c)), (float) (scale * H / shadow.getHeight())); on.drawBitmap(shadow, -shadow.getWidth() / 2f, -shadow.getHeight() / 2f, dark); on.restore();
        int[] order = b <= 0 ? new int[]{0, 1, 3, 2} : b < .5 ? new int[]{0, 3, 1, 2} : new int[]{0, 3, 2, 1};
        for (int up = 0; up < 2; up++) for (int l : order) for (Piece p : pieces) if (p.layer == l && p.wing == (up == 1)) piece(on, p, x, y, heading, pitch, roll, scale);
    }
    private final double[] u = new double[3], w = new double[3];
    private static void turn(double[] p, double crease, double by) { double s = Math.sin(crease), k = Math.cos(crease), along = p[0] * s + p[1] * k, off = p[0] * k - p[1] * s, o = off * Math.cos(by) - p[2] * Math.sin(by); p[2] = off * Math.sin(by) + p[2] * Math.cos(by); p[0] = along * s + o * k; p[1] = along * k - o * s; }
    private void place(double[] p, Piece i, double x, double y, double heading, double pitch, double roll) {
        p[0] = x * i.side; p[1] = y; p[2] = 0; if (i.layer > 1) turn(p, Q, a * Math.PI); if (i.layer == 1 || i.layer == 2) turn(p, R, b * Math.PI); if (i.wing) turn(p, keel, -c * WING); turn(p, 0, c * HALF); p[0] *= i.side;
        world(p, heading, pitch, roll);
    }
    private static void world(double[] p, double heading, double pitch, double roll) {
        double x = p[0] * Math.cos(roll) + p[2] * Math.sin(roll), z = -p[0] * Math.sin(roll) + p[2] * Math.cos(roll), y = p[1] * Math.cos(pitch) - z * Math.sin(pitch); z = p[1] * Math.sin(pitch) + z * Math.cos(pitch); p[0] = x * Math.cos(heading) - y * Math.sin(heading); p[1] = x * Math.sin(heading) + y * Math.cos(heading); p[2] = z;
    }
    private final double[] o = new double[3];
    private void piece(Canvas on, Piece i, double x, double y, double heading, double pitch, double roll, double scale) {
        place(u, i, 1, 0, heading, pitch, roll); place(w, i, 0, 1, heading, pitch, roll); o[0] = 0; o[1] = -H * (.5 + .06 * c); o[2] = -.06 * W * c; world(o, heading, pitch, roll);
        double nx = u[1] * w[2] - u[2] * w[1], ny = u[2] * w[0] - u[0] * w[2], nz = u[0] * w[1] - u[1] * w[0]; boolean face = nz >= 0; if (Math.abs(nz) < .012) return; if (!face) { nx = -nx; ny = -ny; nz = -nz; }
        double light = 1 + .50 * (-.36 * nx - .48 * ny + .80 * nz - .80); if (i.layer < 2) light -= .07 * Math.sin(a * Math.PI); if (i.layer == 0 || i.layer == 3) light -= .07 * Math.sin(b * Math.PI); int g = (int) Math.max(90, Math.min(255, 255 * light));
        double far = 1 / (2.6 * H); double[][] q = {u, w, o};   // the whole way from the page to the screen is one matrix for each piece
        for (int k = 0; k < 3; k++) { double deep = (k == 2 ? 1 : 0) - q[k][2] * far * scale; v[k] = (float) (q[k][0] * scale + x * deep); v[3 + k] = (float) (q[k][1] * scale + y * deep); v[6 + k] = (float) deep; }
        m.setValues(v); Paint p = face ? front : back; p.setColorFilter(new LightingColorFilter(Color.rgb(g, g, g), 0)); on.save(); on.concat(m); on.drawPath(i.edge, p); for (int e = 0; e < 2; e++) { int n = i.cut + e; double much = n == 8 ? 0 : n == 4 ? a : n == 2 || n == 6 ? b : c; if (much > .02) { line.setColor(Color.argb((int) (52 * Math.min(1, much * 2)), 70, 60, 46)); on.drawLine(0, 0, i.crease[2 * e], i.crease[2 * e + 1], line); } } on.restore();
    }
}
