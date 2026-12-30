package in.grabthrow.helper;
import com.google.mediapipe.tasks.components.containers.*;
import java.util.List;

/**
 * What the laptop needs to tell one hand from another: ten numbers, never a picture. whose.py there has the same rules in look() and places(), and decides.
 * Nothing of it is kept here. A test compares both on the hands in hands-test/hands.json.
 */
final class Whose {
    private static final int[][] FINGERS = {{5, 6, 7, 8}, {9, 10, 11, 12}, {13, 14, 15, 16}, {17, 18, 19, 20}};
    private static final int BRIGHT = 22;   // of 255: a darker patch has no colour worth comparing

    /** NaN for what can't be known from this picture. Lengths are only read from an open hand, against its own palm; colours (red, green, blue) only against others in the same picture. */
    static double[] look(List<Landmark> w, boolean open, float[] hand, float[] sleeve, float[] room) {
        double[] out = new double[10];
        java.util.Arrays.fill(out, Double.NaN);
        double palm = apart(w, 0, 9);
        if (open && palm > 0) {
            for (int i = 0; i < 4; i++) {
                double long_ = 0;
                for (int j = 0; j < 3; j++) long_ += apart(w, FINGERS[i][j], FINGERS[i][j + 1]);
                out[i] = Math.log(Math.max(.05, long_ / palm));
            }
            out[4] = Math.log(Math.max(.05, apart(w, 5, 17) / palm));
        }
        if (!lit(hand)) return out;
        if (lit(room)) {
            out[5] = tint(hand, 0) - tint(room, 0);
            out[6] = tint(hand, 2) - tint(room, 2);
        }
        if (sleeve != null) {
            out[7] = tint(sleeve, 0) - tint(hand, 0);
            out[8] = tint(sleeve, 2) - tint(hand, 2);
            out[9] = Math.log((sum(sleeve) + 24) / (sum(hand) + 24));
        }
        return out;
    }

    /** Where to look for the colours: the middle of the palm, and the sleeve, a little behind the wrist. */
    static float[][] places(List<NormalizedLandmark> p) {
        float x = 0, y = 0;
        for (int i : new int[]{0, 5, 9, 13, 17}) {
            x += p.get(i).x() / 5;
            y += p.get(i).y() / 5;
        }
        NormalizedLandmark a = p.get(0), b = p.get(9);
        return new float[][]{{x, y}, {a.x() + (a.x() - b.x()) * .7f, a.y() + (a.y() - b.y()) * .7f}};
    }

    /** From the upright mirrored picture back to the one the camera gave, which has to be turned this many degrees to stand upright. */
    static float[] raw(float x, float y, int turned) {
        float u = 1 - x;
        return switch (turned) {
            case 90 -> new float[]{y, 1 - u};
            case 180 -> new float[]{1 - u, 1 - y};
            case 270 -> new float[]{1 - y, u};
            default -> new float[]{u, y};
        };
    }

    private static boolean lit(float[] c) { return c != null && Math.max(c[0], Math.max(c[1], c[2])) >= BRIGHT; }
    private static double tint(float[] c, int i) { return Math.log((c[i] + 8) / (c[1] + 8)); }
    private static double sum(float[] c) { return c[0] + c[1] + c[2]; }
    private static double apart(List<Landmark> w, int i, int j) {
        double a = w.get(i).x() - w.get(j).x(), b = w.get(i).y() - w.get(j).y(), c = w.get(i).z() - w.get(j).z();
        return Math.sqrt(a * a + b * b + c * c);
    }
}
