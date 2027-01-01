package in.grabthrow.helper;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Camera;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Shader;
import android.util.LruCache;
import android.view.GestureDetector;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.view.View;
import android.view.animation.DecelerateInterpolator;
import java.io.File;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.IntConsumer;

/** A notebook: the page turns over its left edge under the finger. Two fingers, or two taps, bring the writing closer. */
final class BookView extends View {
    private final List<File> pages = new ArrayList<>();
    private final LruCache<String, Bitmap> kept = new LruCache<>(5);
    private final ExecutorService load = Executors.newSingleThreadExecutor();
    private final Paint paint = new Paint(Paint.FILTER_BITMAP_FLAG | Paint.ANTI_ALIAS_FLAG), shade = new Paint(), edge = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Camera camera = new Camera();
    private final Matrix m = new Matrix();
    private final RectF at = new RectF();
    private final float d = getResources().getDisplayMetrics().density;
    private final IntConsumer turned;
    private float where, from, close = 1, x, y;   // where: 2.3 is page 3 with three tenths of it turned
    private boolean turning, pinched;
    private ValueAnimator move;
    private final GestureDetector fingers;
    private final ScaleGestureDetector pinch;

    BookView(Context c, IntConsumer turned) {
        super(c);
        this.turned = turned;
        edge.setColor(0x33000000);
        edge.setMaskFilter(new android.graphics.BlurMaskFilter(7 * d, android.graphics.BlurMaskFilter.Blur.NORMAL));
        fingers = new GestureDetector(c, new GestureDetector.SimpleOnGestureListener() {
            @Override public boolean onDown(MotionEvent e) { return true; }
            @Override public boolean onScroll(MotionEvent a, MotionEvent b, float dx, float dy) {
                if (close > 1.01f) { x -= dx; y -= dy; hold(); invalidate(); return true; }
                if (pinched || a == null || b.getPointerCount() > 1) return true;
                turning = true;
                if (move != null) move.cancel();
                where = limit(from + (a.getX() - b.getX()) / (getWidth() * .8f));
                invalidate();
                return true;
            }
            @Override public boolean onFling(MotionEvent a, MotionEvent b, float vx, float vy) {
                if (!turning || Math.abs(vx) < 500 * d) return false;
                turning = false;
                go(vx < 0 ? (int) Math.floor(from + .001f) + 1 : Math.round(from) - 1);
                return true;
            }
            @Override public boolean onSingleTapConfirmed(MotionEvent e) {
                if (close > 1.01f) return true;
                if (e.getX() > getWidth() * .75f) go(page() + 1);
                else if (e.getX() < getWidth() * .25f) go(page() - 1);
                return true;
            }
            @Override public boolean onDoubleTap(MotionEvent e) {
                float to = close > 1.01f ? 1 : 2.4f, before = close, sx = x, sy = y, px = e.getX() - getWidth() / 2f, py = e.getY() - getHeight() / 2f;
                ValueAnimator v = ValueAnimator.ofFloat(before, to).setDuration(230);
                v.addUpdateListener(a -> { close = (float) a.getAnimatedValue(); x = px - (px - sx) * close / before; y = py - (py - sy) * close / before; hold(); invalidate(); });
                v.start();
                return true;
            }
        });
        pinch = new ScaleGestureDetector(c, new ScaleGestureDetector.SimpleOnScaleGestureListener() {
            @Override public boolean onScaleBegin(ScaleGestureDetector g) { pinched = true; return true; }
            @Override public boolean onScale(ScaleGestureDetector g) {
                float before = close, px = g.getFocusX() - getWidth() / 2f, py = g.getFocusY() - getHeight() / 2f;
                close = Math.max(1, Math.min(5, close * g.getScaleFactor()));
                x = px - (px - x) * close / before;
                y = py - (py - y) * close / before;
                hold();
                invalidate();
                return true;
            }
        });
    }

    void show(java.util.Collection<File> files, int page) {
        pages.clear();
        pages.addAll(files);
        kept.evictAll();   // the same page may have been written again
        where = from = Math.max(0, Math.min(pages.size() - 1, page));
        invalidate();
        turned.accept(page());
    }

    int page() { return Math.round(from); }

    private float limit(float w) { return Math.max(0, Math.min(pages.size() - 1, w)); }

    void go(int page) {
        float to = limit(page);
        if (move != null) move.cancel();
        move = ValueAnimator.ofFloat(where, to).setDuration((long) Math.max(120, Math.min(420, 420 * Math.abs(to - where))));
        move.setInterpolator(new DecelerateInterpolator(1.4f));
        move.addUpdateListener(a -> { where = (float) a.getAnimatedValue(); invalidate(); });
        move.start();
        from = to;
        turned.accept(page());
    }

    private void hold() {
        float w = getWidth() * (close - 1) / 2, h = getHeight() * (close - 1) / 2;
        x = Math.max(-w, Math.min(w, x));
        y = Math.max(-h, Math.min(h, y));
    }

    @Override public boolean onTouchEvent(MotionEvent e) {
        if (e.getActionMasked() == MotionEvent.ACTION_DOWN) pinched = false;
        pinch.onTouchEvent(e);
        fingers.onTouchEvent(e);
        if (e.getActionMasked() == MotionEvent.ACTION_UP || e.getActionMasked() == MotionEvent.ACTION_CANCEL) {
            if (turning) { turning = false; go(where - from > .25f ? Math.round(from) + 1 : where - from < -.25f ? Math.round(from) - 1 : Math.round(from)); }
        }
        return true;
    }

    @Override public boolean onKeyDown(int key, android.view.KeyEvent e) {
        if (key == android.view.KeyEvent.KEYCODE_DPAD_RIGHT || key == android.view.KeyEvent.KEYCODE_PAGE_DOWN) { go(page() + 1); return true; }
        if (key == android.view.KeyEvent.KEYCODE_DPAD_LEFT || key == android.view.KeyEvent.KEYCODE_PAGE_UP) { go(page() - 1); return true; }
        return super.onKeyDown(key, e);
    }

    @Override protected void onDraw(Canvas c) {
        if (pages.isEmpty()) return;
        c.save();
        c.translate(getWidth() / 2f + x, getHeight() / 2f + y);
        c.scale(close, close);
        c.translate(-getWidth() / 2f, -getHeight() / 2f);
        int n = (int) Math.floor(where);
        float t = where - n;
        if (t > .001f && n + 1 < pages.size()) {
            sheet(c, n + 1, 0);
            shade.setShader(null);
            shade.setColor((int) (70 * (1 - t)) << 24);
            c.drawRect(at, shade);   // the page above still keeps the light away
        }
        sheet(c, n, t);
        c.restore();
        ahead(n + 1);
        ahead(n - 1);
    }

    private void sheet(Canvas c, int n, float t) {
        Bitmap b = get(n);
        float margin = 12 * d, w = getWidth() - 2 * margin, h = getHeight() - 2 * margin, ratio = b == null ? 1.36f : b.getHeight() / (float) b.getWidth(), k = Math.min(w, h / ratio);
        at.set((getWidth() - k) / 2, (getHeight() - k * ratio) / 2, (getWidth() + k) / 2, (getHeight() + k * ratio) / 2);
        if (t >= .999f) return;
        c.save();
        if (t > 0) {
            camera.save();
            camera.setLocation(0, 0, -34 * d);
            camera.rotateY(-88 * t);
            camera.getMatrix(m);
            camera.restore();
            m.preTranslate(-at.left, -at.centerY());
            m.postTranslate(at.left, at.centerY());
            c.concat(m);
        }
        c.drawRect(at.left + 2 * d, at.top + 4 * d, at.right + 2 * d, at.bottom + 5 * d, edge);
        paint.setColor(0xFFFFFFFF);
        c.drawRect(at, paint);
        if (b != null) c.drawBitmap(b, null, at, paint);
        shade.setShader(new LinearGradient(at.left, 0, at.left + 26 * d, 0, 0x30000000, 0, Shader.TileMode.CLAMP));   // where it is bound
        c.drawRect(at.left, at.top, at.left + 26 * d, at.bottom, shade);
        if (t > 0) { shade.setShader(null); shade.setColor((int) (110 * t) << 24); c.drawRect(at, shade); }
        c.restore();
    }

    private void ahead(int n) { if (n >= 0 && n < pages.size()) get(n); }

    private Bitmap get(int n) {
        String f = pages.get(n).getPath();
        Bitmap b = kept.get(f);
        if (b == null && !load.isShutdown()) load.execute(() -> {
            if (kept.get(f) != null) return;
            Bitmap now = BitmapFactory.decodeFile(f);
            if (now != null) { kept.put(f, now); postInvalidate(); }
        });
        return b;
    }

    @Override protected void onDetachedFromWindow() {
        super.onDetachedFromWindow();
        load.shutdown();
    }
}
