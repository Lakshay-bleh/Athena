package in.grabthrow.helper;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BlendMode;
import android.graphics.Canvas;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PointF;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.view.View;
import java.io.ByteArrayOutputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

/** A page to draw on: a pen, a marker and an eraser, with undo. One finger draws, two fingers zoom and move. Nothing is kept before you save. */
final class Sketch extends View {
    enum Tool { PEN, MARKER, ERASER }

    /** Points and width in parts of the page's height, so they fit the page at any size. */
    static final class Stroke {
        final List<PointF> at = new ArrayList<>();
        int color;
        float wide;
        boolean marker;
    }

    /** One step: a stroke that came, or those the eraser took, with their places. */
    private record Step(Stroke came, TreeMap<Integer, Stroke> went) {}

    Tool tool = Tool.PEN;
    int color = 0xFF28305E;
    float wide = .0055f;
    private final List<Stroke> all = new ArrayList<>();
    private final List<Step> done = new ArrayList<>(), undone = new ArrayList<>();
    private final Bitmap page;
    private final Runnable changed;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
    private final Matrix to = new Matrix(), back = new Matrix();
    private final ScaleGestureDetector pinch;
    private Stroke line;
    private float close = 1, x, y, lastX, lastY;
    private boolean two;

    Sketch(Context c, Bitmap page, Runnable changed) {
        super(c);
        this.page = page;
        this.changed = changed;
        pinch = new ScaleGestureDetector(c, new ScaleGestureDetector.SimpleOnScaleGestureListener() {
            @Override public boolean onScale(ScaleGestureDetector g) {
                float before = close, px = g.getFocusX() - getWidth() / 2f, py = g.getFocusY() - getHeight() / 2f;
                close = Math.max(1, Math.min(6, close * g.getScaleFactor()));
                x = px - (px - x) * close / before;
                y = py - (py - y) * close / before;
                return true;
            }
        });
    }

    boolean empty() { return all.isEmpty(); }
    boolean canUndo() { return !done.isEmpty(); }
    boolean canRedo() { return !undone.isEmpty(); }

    void undo() {
        if (done.isEmpty()) return;
        Step s = done.remove(done.size() - 1);
        undone.add(s);
        if (s.came != null) all.remove(s.came); else for (Map.Entry<Integer, Stroke> e : s.went.entrySet()) all.add(e.getKey(), e.getValue());
        now();
    }

    void redo() {
        if (undone.isEmpty()) return;
        Step s = undone.remove(undone.size() - 1);
        done.add(s);
        if (s.came != null) all.add(s.came); else all.removeAll(s.went.values());
        now();
    }

    private void did(Step s) { done.add(s); undone.clear(); now(); }
    private void now() { invalidate(); changed.run(); }

    private void rub(PointF p) {
        TreeMap<Integer, Stroke> gone = new TreeMap<>();
        for (int i = 0; i < all.size(); i++) if (touches(all.get(i), p, .014f / close)) gone.put(i, all.get(i));
        if (gone.isEmpty()) return;
        all.removeAll(gone.values());
        did(new Step(null, gone));
    }

    private static boolean touches(Stroke s, PointF p, float near) {
        near += s.wide / 2;
        PointF a = s.at.get(0);
        if (Math.hypot(a.x - p.x, a.y - p.y) <= near) return true;
        for (PointF b : s.at) {
            float dx = b.x - a.x, dy = b.y - a.y, l = dx * dx + dy * dy, t = l == 0 ? 0 : Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / l));
            if (Math.hypot(a.x + t * dx - p.x, a.y + t * dy - p.y) <= near) return true;
            a = b;
        }
        return false;
    }

    private PointF spot(float px, float py) {
        float[] p = {px, py};
        to.invert(back);
        back.mapPoints(p);
        return new PointF(p[0] / page.getHeight(), p[1] / page.getHeight());
    }

    @Override public boolean onTouchEvent(MotionEvent e) {
        pinch.onTouchEvent(e);
        float mx = 0, my = 0;
        for (int i = 0; i < e.getPointerCount(); i++) { mx += e.getX(i) / e.getPointerCount(); my += e.getY(i) / e.getPointerCount(); }
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN -> {
                two = false;
                if (tool == Tool.ERASER) { rub(spot(mx, my)); break; }
                line = new Stroke();
                line.marker = tool == Tool.MARKER;
                line.color = color;
                line.wide = wide * (line.marker ? 5 : 1);
                line.at.add(spot(mx, my));
            }
            case MotionEvent.ACTION_POINTER_DOWN -> { two = true; line = null; }   // this was no drawing
            case MotionEvent.ACTION_MOVE -> {
                if (two) {
                    if (e.getPointerCount() > 1) { x += mx - lastX; y += my - lastY; hold(); }
                } else {
                    for (int h = 0; h <= e.getHistorySize(); h++) {
                        PointF p = h < e.getHistorySize() ? spot(e.getHistoricalX(h), e.getHistoricalY(h)) : spot(e.getX(), e.getY());
                        if (tool == Tool.ERASER) { rub(p); continue; }
                        if (line == null) break;
                        PointF l = line.at.get(line.at.size() - 1);
                        if (Math.hypot(p.x - l.x, p.y - l.y) > .0012f / close) line.at.add(p);
                    }
                }
            }
            case MotionEvent.ACTION_UP -> {
                if (line != null) { Stroke s = line; line = null; all.add(s); did(new Step(s, null)); }
                performClick();
            }
            case MotionEvent.ACTION_CANCEL -> line = null;
            default -> { }
        }
        if (e.getActionMasked() == MotionEvent.ACTION_POINTER_UP) {   // the middle jumps when a finger leaves
            int gone = e.getActionIndex(), n = e.getPointerCount() - 1;
            mx = (mx * (n + 1) - e.getX(gone)) / n;
            my = (my * (n + 1) - e.getY(gone)) / n;
        }
        lastX = mx;
        lastY = my;
        invalidate();
        return true;
    }

    @Override public boolean performClick() { return super.performClick(); }

    private void hold() {
        float w = getWidth() * (close - 1) / 2 + 40, h = getHeight() * (close - 1) / 2 + 40;
        x = Math.max(-w, Math.min(w, x));
        y = Math.max(-h, Math.min(h, y));
    }

    @Override protected void onDraw(Canvas c) {
        float k = Math.min((getWidth() - 24f) / page.getWidth(), (getHeight() - 24f) / page.getHeight());
        if (close <= 1.001f) x = y = 0;
        to.setScale(k * close, k * close);
        to.postTranslate((getWidth() - page.getWidth() * k * close) / 2 + x, (getHeight() - page.getHeight() * k * close) / 2 + y);
        c.save();
        c.concat(to);
        paint(c);
        if (line != null) stroke(c, line);
        c.restore();
    }

    private void paint(Canvas c) {
        paint.setBlendMode(null);
        paint.setColor(0xFF000000);
        c.clipRect(0, 0, page.getWidth(), page.getHeight());
        c.drawBitmap(page, 0, 0, paint);
        for (Stroke s : all) stroke(c, s);
    }

    private void stroke(Canvas c, Stroke s) {
        float h = page.getHeight();
        Path p = new Path();
        PointF a = s.at.get(0);
        p.moveTo(a.x * h, a.y * h);
        if (s.at.size() == 1) p.lineTo(a.x * h + .1f, a.y * h);
        for (int i = 1; i < s.at.size(); i++) {
            PointF b = s.at.get(i);
            p.quadTo(a.x * h, a.y * h, (a.x + b.x) / 2 * h, (a.y + b.y) / 2 * h);   // through the middles, so that corners become curves
            a = b;
        }
        p.lineTo(a.x * h, a.y * h);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeCap(Paint.Cap.ROUND);
        paint.setStrokeJoin(Paint.Join.ROUND);
        paint.setStrokeWidth(s.wide * h);
        paint.setColor(s.marker ? s.color & 0xFFFFFF | 0x73000000 : s.color);
        paint.setBlendMode(s.marker ? BlendMode.MULTIPLY : null);
        c.drawPath(p, paint);
        paint.setBlendMode(null);
    }

    private static byte[] jpeg(Bitmap b) {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        b.compress(Bitmap.CompressFormat.JPEG, 92, out);
        return out.toByteArray();
    }

    /** The page with the drawing on it, as large as the page itself. */
    byte[] picture() {
        Bitmap b = Bitmap.createBitmap(page.getWidth(), page.getHeight(), Bitmap.Config.ARGB_8888);
        paint(new Canvas(b));
        return jpeg(b);
    }

    /** An empty lined page. */
    static byte[] blank() {
        int w = 1500, h = 2100;
        Bitmap b = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(b);
        c.drawColor(0xFFFFFEF7);
        Paint p = new Paint();
        p.setStrokeWidth(2.4f);
        p.setColor(0xFFCCDBF2);
        for (float y = h * .1f; y < h * .96f; y += h * .035f) c.drawLine(0, y, w, y, p);
        p.setColor(0xFFF7B8C2);
        c.drawLine(w * .11f, 0, w * .11f, h, p);
        return jpeg(b);
    }
}
