package in.grabthrow.helper;

import java.nio.ByteBuffer;

/** Keeps the webcam's picture from falling behind: which pictures go to the laptop, how fine they are, and which way is up. */
final class Pace {
    static final int BEST = 8_000_000, LEAST = 1_000_000;   // bits a second
    static final int MOST = 9;   // pictures on their way, a seventh of a second
    private static final int CALM = 300;   // pictures without trouble, five seconds
    private int waiting, rate = BEST, told = BEST, calm;
    private boolean lost = true, asked;

    /** May this one go? Each builds on the one before, so after a gap only a whole one helps. */
    synchronized boolean may(boolean whole) {
        if (waiting >= MOST) {
            if (!lost) { rate = Math.max(LEAST, rate * 2 / 3); calm = 0; }
            lost = true;
            asked = false;
            return false;
        }
        if (lost && !whole) return false;
        lost = asked = false;
        waiting++;
        if (++calm >= CALM) { calm = 0; rate = Math.min(BEST, rate * 5 / 4); }
        return true;
    }

    synchronized void arrived() { if (waiting > 0) waiting--; }
    synchronized void lost() { lost = true; asked = false; }
    synchronized int waiting() { return waiting; }
    synchronized int rate() { return told = rate; }
    /** The new rate, once after each change; else 0. */
    synchronized int change() { return rate == told ? 0 : (told = rate); }
    /** Whether the encoder should be asked for a whole picture now. Once for each gap, and only when there is room for it. */
    synchronized boolean wants() { return lost && !asked && waiting < MOST / 2 && (asked = true); }

    /** The nearest quarter of a circle. Between two of them, and lying flat (-1), it stays as it was. */
    static int quarter(int degrees, int was) {
        if (degrees < 0) return was;
        int off = Math.abs(((degrees - was) % 360 + 540) % 360 - 180);
        return off < 60 ? was : (degrees + 45) / 90 * 90 % 360;
    }

    /** Clockwise. The same sum as in Android's guide for the orientation of a photo. */
    static int upright(int sensor, int held, boolean front) { return ((sensor + (front ? -held : held)) % 360 + 360) % 360; }

    /** can: slowest and quickest of each. least: nanoseconds one picture takes at this size. Of those up to 60 the quickest, and of these the steadiest that may still slow down to 30 in the dark. */
    static int[] speed(int[][] can, long least) {
        int[] best = null;
        for (int[] r : can) {
            if (r[1] > 60 || r[1] > 30 && least * r[1] > 1_010_000_000L) continue;
            if (best == null || r[1] > best[1] || r[1] == best[1] && fit(r) > fit(best)) best = r;
        }
        return best;
    }
    private static int fit(int[] r) { return r[0] <= 30 ? r[0] : 30 - r[0]; }

    /** 1280 by 720, else the largest of that shape below it, else the largest that isn't bigger. */
    static int[] size(int[][] can) {
        int[] best = null;
        for (int[] s : can) {
            if (s[0] > 1280 || s[1] > 960) continue;
            if (best == null || worth(s) > worth(best)) best = s;
        }
        return best == null ? new int[]{1280, 720} : best;
    }
    private static long worth(int[] s) { return (long) s[0] * s[1] + (s[0] * 9 == s[1] * 16 ? 10_000_000L : 0); }

    /** One message: whether it stands alone, then the picture, with what a decoder must know first. */
    static byte[] pack(boolean whole, byte[] head, ByteBuffer from) {
        int h = whole ? head.length : 0, n = from.remaining();
        byte[] p = new byte[1 + h + n];
        p[0] = (byte) (whole ? 1 : 0);
        System.arraycopy(head, 0, p, 1, h);
        from.get(p, 1 + h, n);
        return p;
    }
}
