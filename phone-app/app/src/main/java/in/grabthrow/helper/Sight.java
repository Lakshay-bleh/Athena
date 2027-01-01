package in.grabthrow.helper;

import android.graphics.*;
import android.util.Log;
import com.google.mediapipe.framework.image.BitmapImageBuilder;
import com.google.mediapipe.tasks.vision.handlandmarker.HandLandmarker;
import com.google.mediapipe.tasks.vision.handlandmarker.HandLandmarkerResult;
import java.util.*;
import java.util.concurrent.*;
import java.util.function.Supplier;

/**
 * Finds the hands in a camera picture, the one that is followed first. The same way as eyes.py on the laptop.
 * While something is held, its own hand is followed in every picture by a finder that knows only one hand. Beside that, the other finder looks for a second hand
 * in a picture where the first is painted over: two fists that touch look like one hand, and either of them could be named.
 */
final class Sight {
    private static final int DEAR = 32;   // ms for finding two hands; above this a whole look, with the face, takes more than about 40
    private static final int MET = 500, GREY = 0xFF6E6E6E;   // ms the second hand is still known after it was last found
    private final HandLandmarker two;
    private final Supplier<HandLandmarker> one, strict;
    private final Runnable load;   // brings the finder for one hand
    private final ExecutorService beside = Executors.newSingleThreadExecutor();
    private Future<List<Hand>> job;
    private Hand mine, other;
    private float x = .5f, y = .5f, cost;
    private long at = -10_000, met = -10_000, clockOne, clockTwo;
    private int looks, count;
    private boolean on;   // the finder for one hand is on the right one

    /** Something moved right beside the hand that carries in this picture: a second fist, perhaps, that is too blurred to be found. */
    boolean brushed;
    private int[] was;       // the last picture, small and grey; where the hand itself is, below 0
    private static final int SMALL = 120, CHANGED = 25;
    private static final double AROUND = 1.5, SHARE = .06;   // palms around the hand; and how much of that must change. The same as in eyes.py

    Sight(HandLandmarker two, Supplier<HandLandmarker> one, Supplier<HandLandmarker> strict, Runnable load) { this.two = two; this.one = one; this.strict = strict; this.load = load; }

    /** t: milliseconds, always growing. held: something is in the hand, and it matters whose hand that is. All hands of this picture, the followed one first; none when none can be it. */
    synchronized List<Hand> look(Bitmap pic, long t, boolean held, boolean matters, boolean pinch) {
        looks++;
        if (matters && one.get() == null) load.run();
        if (held && matters && one.get() != null && mine != null && t - at < 300) {
            List<Hand> l = follow(pic, t, pinch);
            if (l != null) return l;
        }
        on = brushed = false;
        was = null;
        HandLandmarker quick = cost > DEAR && !held ? one.get() : null;   // on a slow phone the second hand is looked for only in every third picture
        List<Hand> all = null;
        if (quick != null && count == 1 && looks % 3 != 0) {
            all = hands(quick, pic, clockOne = Math.max(clockOne + 1, t), pinch);
            if (all.isEmpty() || Math.hypot(all.get(0).x - x, all.get(0).y - y) >= .15) all = null;   // it follows another one
        }
        if (all == null) {
            result();
            long began = System.nanoTime();
            all = hands(two, pic, clockTwo = Math.max(clockTwo + 1, t), pinch);
            float took = (System.nanoTime() - began) / 1e6f;
            cost += (took - cost) * (cost == 0 ? 1 : .15f);
            count = all.size();
            if (cost > DEAR) load.run();
        }
        int n = Hand.pick(all, x, y, t - at < 1500, held);
        if (n < 0) return List.of();
        Collections.swap(all, 0, n);
        is(all.get(0), t);
        return all;
    }

    private List<Hand> follow(Bitmap pic, long t, boolean pinch) {
        Hand o = other != null && t - met < MET ? other : null, f = null;
        for (Hand h : hands(one.get(), on ? pic : around(pic, mine, o), clockOne = Math.max(clockOne + 1, t), pinch)) if (near(h, o)) f = h;
        on = f != null;
        if (f == null && o != null) {   // it slipped over to the other hand, or lost this one in front of it
            result();
            for (Hand h : hands(two, without(pic, o, false), clockTwo = Math.max(clockTwo + 1, t), pinch)) if (near(h, o) && (f == null || far(h) < far(f))) f = h;
        }
        if (f == null) return null;
        List<Hand> all = new ArrayList<>(List.of(f));
        if (job != null && job.isDone()) {
            Hand best = null;
            for (Hand h : result()) if (apart(h, f) > .55) { all.add(h); if (best == null || h.size > best.size) best = h; }   // it saw the carrying hand too, where it was a moment ago
            if (best != null) { other = best; met = t; }
        }
        if (job == null) {
            Bitmap b = without(pic, f, true);
            long when = clockTwo = Math.max(clockTwo + 1, t);
            job = beside.submit(() -> {
                List<Hand> l = hands(two, b, when, pinch);
                HandLandmarker s = strict.get();
                if (s != null && !pinch) for (Hand h : l) if (h.shape == Hand.OPEN) h.sure = twice(s, b, h);
                return l;
            });
        }
        brush(pic, f);
        is(f, t);
        return all;
    }

    /** The thing went to the hand at this place: from now on that one is followed. */
    synchronized void give(float x, float y, long t) {
        this.x = x; this.y = y; at = t; on = false;
        if (other != null && Math.hypot(other.x - x, other.y - y) < .2) { Hand was = mine; mine = other; other = was; met = t; }
        else mine = null;   // the next picture finds it by its place
    }

    /** Waits for what still looks, so that the finders may be closed. */
    synchronized void close() { result(); beside.shutdown(); }

    private void is(Hand h, long t) { mine = h; x = h.x; y = h.y; at = t; }
    private double far(Hand h) { return Math.hypot(h.x - x, h.y - y); }
    private boolean near(Hand h, Hand o) { return far(h) < .25 && (o == null || Math.hypot(h.x - o.x, h.y - o.y) >= far(h) * .7); }
    /** How far two hands are from each other, in palms. */
    static double apart(Hand a, Hand b) { float s = Math.max(a.size, b.size); return s == 0 ? 9 : Math.hypot((a.x - b.x) * a.wide, (a.y - b.y) * a.tall) / Math.max(a.wide, a.tall) / s; }

    private List<Hand> result() {
        if (job == null) return List.of();
        try { return job.get(); }
        catch (InterruptedException | ExecutionException e) { Log.w(Catch.TAG, "second hand", e); return List.of(); }
        finally { job = null; }
    }

    private static List<Hand> hands(HandLandmarker finder, Bitmap b, long t, boolean pinch) {
        HandLandmarkerResult r = finder.detectForVideo(new BitmapImageBuilder(b).build(), t);
        List<Hand> all = new ArrayList<>();
        for (int n = 0; n < r.landmarks().size(); n++) {
            Hand h = Hand.of(r.worldLandmarks(), r.landmarks(), n, b.getWidth(), b.getHeight(), pinch);
            var said = n < r.handedness().size() ? r.handedness().get(n) : null;
            if (said != null && !said.isEmpty()) h.side = said.get(0).score() * ("Right".equals(said.get(0).categoryName()) ? -1 : 1);   // this picture is a mirror's, and the finder names the hand as if it were not
            all.add(h);
        }
        return all;
    }

    /** Is this open hand real? Asked again, strictly and close up, the finder sees an open hand in the middle, or it was an arm, a neck or cloth. */
    private static boolean twice(HandLandmarker strict, Bitmap pic, Hand h) {
        float s = Math.max(90, h.size * Math.max(h.wide, h.tall) * 4.4f);
        Bitmap b = Bitmap.createBitmap(256, 256, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(b);
        c.drawColor(GREY);
        c.scale(256 / s, 256 / s);
        c.translate(s / 2 - h.x * h.wide, s / 2 - h.y * h.tall);
        c.drawBitmap(pic, 0, 0, new Paint(Paint.FILTER_BITMAP_FLAG));
        HandLandmarkerResult r = strict.detect(new BitmapImageBuilder(b).build());
        for (int n = 0; n < r.landmarks().size(); n++) {
            Hand q = Hand.of(r.worldLandmarks(), r.landmarks(), n, 256, 256, false);
            if (q.shape == Hand.OPEN && Math.hypot(q.x - .5, q.y - .5) < .15) return true;
        }
        return false;
    }

    private void brush(Bitmap pic, Hand h) {
        int W = SMALL, H = Math.max(1, Math.round(SMALL * h.tall / h.wide));
        float k = W / h.wide, size = h.size * Math.max(h.wide, h.tall) * k;
        float[] p = h.points;
        Bitmap small = Bitmap.createScaledBitmap(pic, W, H, true), mask = Bitmap.createBitmap(W, H, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(mask);
        c.scale(k, k);
        paint(c, h, .6f, 1.4f, 4);
        int[] a = new int[W * H], m = new int[W * H];
        small.getPixels(a, 0, W, 0, 0, W, H);
        mask.getPixels(m, 0, W, 0, 0, W, H);
        float mx = (p[10] + p[18] + p[26] + p[34]) / 4 * k, my = (p[11] + p[19] + p[27] + p[35]) / 4 * k;
        int look = 0, changed = 0;
        for (int i = 0; i < a.length; i++) {
            a[i] = m[i] != 0 ? -1 : (((a[i] >> 16) & 255) * 3 + ((a[i] >> 8) & 255) * 6 + (a[i] & 255)) / 10;
            if (a[i] < 0 || was == null || was.length != a.length || was[i] < 0 || Math.hypot(i % W - mx, i / W - my) > size * AROUND) continue;
            look++;
            if (Math.abs(a[i] - was[i]) > CHANGED) changed++;
        }
        was = a;
        brushed = look > 30 && changed > look * SHARE;
    }

    // pictures with something painted over

    /** Only the place where this hand was. */
    private static Bitmap around(Bitmap pic, Hand h, Hand other) {
        Bitmap b = Bitmap.createBitmap(pic.getWidth(), pic.getHeight(), Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(b);
        c.drawColor(GREY);
        float r = h.size * Math.max(h.wide, h.tall) * 2.4f, x = h.x * h.wide, y = h.y * h.tall;
        c.save();
        c.clipRect(x - r, y - r, x + r, y + r);
        c.drawBitmap(pic, 0, 0, null);
        c.restore();
        if (other != null) paint(c, other, false);
        return b;
    }

    private static Bitmap without(Bitmap pic, Hand h, boolean arm) {
        Bitmap b = pic.copy(Bitmap.Config.ARGB_8888, true);
        paint(new Canvas(b), h, arm);
        return b;
    }

    /** arm: the arm it hangs on as well, which is taken for one more hand otherwise. */
    private static void paint(Canvas c, Hand h, boolean arm) { paint(c, h, .16f, arm ? .95f : 0, 2.5f); }
    private static void paint(Canvas c, Hand h, float edge, float arm, float far) {
        float[] p = h.points;
        float size = h.size * Math.max(h.wide, h.tall);
        Paint grey = new Paint();
        grey.setColor(GREY);
        grey.setStyle(Paint.Style.FILL_AND_STROKE);
        grey.setStrokeJoin(Paint.Join.ROUND);
        grey.setStrokeWidth(size * edge);
        Path shape = new Path();
        float[] hull = hull(p);
        for (int i = 0; i < hull.length; i += 2) { if (i == 0) shape.moveTo(hull[0], hull[1]); else shape.lineTo(hull[i], hull[i + 1]); }
        shape.close();
        c.drawPath(shape, grey);
        if (arm == 0) return;
        float mx = (p[10] + p[18] + p[26] + p[34]) / 4, my = (p[11] + p[19] + p[27] + p[35]) / 4;
        grey.setStrokeWidth(size * arm);
        c.drawLine(p[0], p[1], p[0] + (p[0] - mx) * far, p[1] + (p[1] - my) * far, grey);
    }

    /** The outline around these points, x and y after each other. */
    static float[] hull(float[] p) {
        int n = p.length / 2, k = 0;
        Integer[] by = new Integer[n];
        for (int i = 0; i < n; i++) by[i] = i;
        Arrays.sort(by, (a, b) -> p[a * 2] != p[b * 2] ? Float.compare(p[a * 2], p[b * 2]) : Float.compare(p[a * 2 + 1], p[b * 2 + 1]));
        int[] h = new int[n * 2 + 1];
        for (int i = 0; i < n; i++) { while (k > 1 && turn(p, h[k - 2], h[k - 1], by[i]) <= 0) k--; h[k++] = by[i]; }
        for (int i = n - 2, low = k + 1; i >= 0; i--) { while (k >= low && turn(p, h[k - 2], h[k - 1], by[i]) <= 0) k--; h[k++] = by[i]; }
        float[] out = new float[Math.max(1, k - 1) * 2];
        for (int i = 0; i < out.length / 2; i++) { out[i * 2] = p[h[i] * 2]; out[i * 2 + 1] = p[h[i] * 2 + 1]; }
        return out;
    }
    private static float turn(float[] p, int a, int b, int c) { return (p[b * 2] - p[a * 2]) * (p[c * 2 + 1] - p[a * 2 + 1]) - (p[b * 2 + 1] - p[a * 2 + 1]) * (p[c * 2] - p[a * 2]); }
}
