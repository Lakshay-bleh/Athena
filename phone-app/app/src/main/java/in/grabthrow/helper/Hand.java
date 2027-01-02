package in.grabthrow.helper;
import com.google.mediapipe.tasks.components.containers.*;
import java.util.*;

/** What the front camera sees: nothing, a fist, an open hand, and where it is. The same rules as on the laptop. */
final class Hand {
    static final int NONE = 0, BETWEEN = 1, FIST = 2, OPEN = 3;
    final int shape; final float x, y, size, facing;
    /** For the laptop, which decides whose hand it is: 1 right, -1 left, less when not sure; and the four knuckles, x and y after each other. */
    float side, show, wide = 1, tall = 1; float[] knuckles, points;   // points: all 21, in pixels
    List<Landmark> world;
    /** A fist whose finger tips aren't at their knuckles, such as a hand around a mug. It goes on holding what it has, but it takes nothing. */
    boolean loose;
    Boolean sure;   // a second, stricter look found an open hand in the same place, or did not; null: nobody looked twice
    /** A finger this far out is open, one no further out than the second is closed. Someone's own hand can have other limits, see teach.py. */
    static volatile double up = 1.15, down = 1.15;
    /** Palms between a finger's tip and its knuckle, on average, for a fist that takes something. The same number as TUCKED in hand.py, where it was measured. */
    static final double TUCKED = .5;
    static boolean tucked(List<Landmark> w) {
        double tips = 0;
        for (int[] j : new int[][]{{8, 5}, {12, 9}, {16, 13}, {20, 17}}) tips += apart(w, j[0], j[1]) / 4;
        return tips <= TUCKED * far(w, 9);
    }
    static double[] fingers(List<Landmark> w) { double[] f = new double[4]; int n = 0; for (int[] j : new int[][]{{8, 6}, {12, 10}, {16, 14}, {20, 18}}) f[n++] = far(w, j[0]) / Math.max(1e-6, far(w, j[1])); return f; }
    Hand(int shape, float x, float y, float size, float facing) { this.shape = shape; this.x = x; this.y = y; this.size = size; this.facing = facing; }
    static final Hand NOTHING = new Hand(NONE, .5f, .5f, 0, 0);
    static Hand of(List<List<Landmark>> world, List<List<NormalizedLandmark>> image, float wide, float tall, boolean pinch) {
        return world.isEmpty() ? NOTHING : of(world, image, 0, wide, tall, pinch);
    }
    static Hand of(List<List<Landmark>> world, List<List<NormalizedLandmark>> image, int which, float wide, float tall, boolean pinch) {
        List<Landmark> w = world.get(which); List<NormalizedLandmark> p = image.get(which); int out = 0; boolean shut = true;
        for (double f : fingers(w)) { if (f > up) out++; if (f > down) shut = false; }
        float x = 0, y = 0; for (int i : new int[]{0, 5, 9, 13, 17}) { x += p.get(i).x() / 5; y += p.get(i).y() / 5; }
        int shape = out >= 3 ? OPEN : shut ? FIST : BETWEEN;
        if (pinch) { double palm = far(w, 9), gap = apart(w, 4, 8) / (palm == 0 ? 1 : palm); shape = gap < .28 ? FIST : gap > .42 ? OPEN : BETWEEN; }   // thumb tip to finger tip, against the length of the palm
        Hand h = new Hand(shape, x, y, (float) Math.hypot((p.get(0).x() - p.get(9).x()) * wide, (p.get(0).y() - p.get(9).y()) * tall) / Math.max(wide, tall), facing(w));
        h.loose = !pinch && shape == FIST && !tucked(w);
        h.show = shown(w, p, tall / wide); h.world = w; h.wide = wide; h.tall = tall; h.points = new float[42]; for (int i = 0; i < 21; i++) { h.points[i * 2] = p.get(i).x() * wide; h.points[i * 2 + 1] = p.get(i).y() * tall; } h.knuckles = new float[8]; int n = 0; for (int i : new int[]{5, 9, 13, 17}) { h.knuckles[n++] = p.get(i).x(); h.knuckles[n++] = p.get(i).y(); }
        return h;
    }
    /** 0 to 1: how much a hand is held up to the camera, fingers above the wrist and its flat side to us. The same rule as shown() in eyes.py. tall: how high the picture is for its width. */
    static float shown(List<Landmark> w, List<NormalizedLandmark> p, float tall) {
        double up = (p.get(0).y() - p.get(9).y()) * tall, side = p.get(0).x() - p.get(9).x(), far = Math.hypot(up, side), lift = up / (far == 0 ? 1 : far);
        return (float) (Math.max(0, Math.min(1, (lift + .2) / .8)) * Math.max(0, Math.min(1, (facing(w) - .2) / .5)));
    }
    /** Which hand of a picture to follow, -1 for none of them. Before the grab the one that is held up best; once something is held the one it was, so another never takes over.
     *  x, y: where the followed hand was; known: it was seen there a moment ago. */
    static int pick(List<Hand> all, float x, float y, boolean known, boolean held) {
        int best = -1; double top = -1;
        for (int i = 0; i < all.size(); i++) {
            Hand h = all.get(i); double far = Math.hypot(h.x - x, h.y - y), v;
            if (held && known) v = far < .3 ? 10 - far : h.show > .5 ? h.show : -1;   // far from there only one that is clearly held up
            else v = Math.round(h.show * 3) * 10 + (known && far < .15 ? 5 : 0) + h.size;
            if (v > top) { top = v; best = i; }
        }
        return best;
    }
    /** 1: the palm or the back of the hand looks straight into the camera. 0: seen from the side. */
    private static float facing(List<Landmark> w) {
        Landmark o = w.get(0), a = w.get(5), b = w.get(17); double ax = a.x() - o.x(), ay = a.y() - o.y(), az = a.z() - o.z(), bx = b.x() - o.x(), by = b.y() - o.y(), bz = b.z() - o.z();
        double x = ay * bz - az * by, y = az * bx - ax * bz, z = ax * by - ay * bx, n = Math.sqrt(x * x + y * y + z * z); return n == 0 ? 0 : (float) (Math.abs(z) / n);
    }
    /** 1: the face looks straight here, with the nose halfway between the eyes. 0: turned away. In pixels. */
    static float face(float ax, float ay, float bx, float by, float nx, float ny) {
        float dx = bx - ax, dy = by - ay, d2 = dx * dx + dy * dy; if (d2 < 1) return 0;
        return Math.max(0, 1 - Math.abs(((nx - ax) * dx + (ny - ay) * dy) / d2 - .5f) * 2);
    }
    /** How directly the hand and the face look at this phone. The laptop compares it with its own, so hand.py there must have the same rules. */
    float score(float face) {
        float middle = 1 - .4f * Math.min(1, (float) Math.hypot(x - .5f, y - .5f) / .7f);
        return size * middle * (.3f + .7f * facing * facing) * (.85f + .3f * face);
    }

    /** From the camera picture to the screen. The range starts around the hand and slides along when the hand goes past its end, so turning back moves the card at once. */
    static final class Follow {
        private final float span; private float low = Float.NaN; Follow(float span) { this.span = span; }
        void again() { low = Float.NaN; }
        float to(float v) { if (Float.isNaN(low)) low = Math.min(Math.max(v - span / 2, .02f), .98f - span); low = Math.min(Math.max(low, v - span), v); return (v - low) / span; }
    }
    /** A hand cannot be on the other side of the picture a moment later: that is a wrong find, or the other hand. */
    static final class Real {
        private float x, y; private long t; private int odd;
        boolean is(Hand h, long now) { if (h.shape == NONE) return true; if (t > 0 && now - t < 300 && Math.hypot(h.x - x, h.y - y) > .22 && odd < 4) { odd++; return false; } x = h.x; y = h.y; t = now; odd = 0; return true; }
    }

    /** One Euro filter: calm when the hand is still, quick when it moves. */
    static final class Smooth {
        private float v, d, lead; private long t;
        /** ahead: seconds to look forward along the path, to make up for the camera's delay. */
        float add(float n, long ms, float ahead) {
            if (t == 0 || ms - t > 300) { v = n; d = lead = 0; t = ms; return n; }
            float dt = Math.max(1, ms - t) / 1000f; d += ((n - v) / dt - d) * a(3, dt); v += (n - v) * a(1.3f + 9 * Math.abs(d), dt); t = ms;
            if ((n - v) * lead < 0) lead *= .4f;   // it turned round: don't push on the old way
            lead += ((Math.abs(d) > .12f ? d : 0) * ahead - lead) * a(5, dt); return v + lead;
        }
        private static float a(float hz, float dt) { return 1 / (1 + 1 / (2 * (float) Math.PI * hz * dt)); }
    }
    private static double far(List<Landmark> w, int i) { return apart(w, 0, i); }
    private static double apart(List<Landmark> w, int j, int i) { double a = w.get(j).x() - w.get(i).x(), b = w.get(j).y() - w.get(i).y(), c = w.get(j).z() - w.get(i).z(); return Math.sqrt(a * a + b * b + c * c); }

    /** Two of the last three pictures must agree. */
    static final class Steady {
        private final int[] last = {NONE, NONE, NONE}; private int n; int gone, now = NONE;
        int add(int s) {
            last[n++ % 3] = s; gone = s == NONE ? gone + 1 : 0;
            for (int v = 0; v < 4; v++) { int k = 0; for (int l : last) if (l == v) k++; if (k >= 2) now = v; }
            return now;
        }
    }
}
