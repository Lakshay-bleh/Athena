package in.grabthrow.helper;

import java.util.function.Consumer;

/** What fingers on the pad mean: one moves the pointer, a tap clicks, two scroll or press the right button, and a tap followed by a held finger drags. Knows nothing of Android. */
final class Pad {
    private static final long TAP = 220, AGAIN = 260;
    private final float slack, speed;
    private final Consumer<String> say;
    private float x, y, atX, atY;
    private long down, tapped = -AGAIN;
    private int fingers, most;
    private boolean moved, drags;

    /** dot: how many pixels a point of this screen has. */
    Pad(float dot, Consumer<String> say) {
        slack = 8 * dot;
        speed = 1.6f / dot;
        this.say = say;
    }

    void down(int now, float x, float y, long t) {
        if (now == 1) {
            down = t;
            moved = false;
            most = 0;
            drags = t - tapped < AGAIN;
            if (drags) say.accept("{\"button\":\"left\",\"is\":\"down\"}");
        }
        fingers = now;
        most = Math.max(most, now);
        this.x = atX = x;
        this.y = atY = y;
    }

    /** Where the first finger is. */
    void move(float x, float y) {
        if (!moved && Math.hypot(x - atX, y - atY) < slack) return;
        if (!moved) {   // the first bit only told that it isn't a tap
            moved = true;
            this.x = x;
            this.y = y;
            return;
        }
        float dx = x - this.x, dy = y - this.y, k = fingers > 1 ? speed : speed * (float) Math.min(2.2, 1 + Math.hypot(dx, dy) * speed / 60);   // a quick finger goes further
        this.x = x;
        this.y = y;
        if (dx != 0 || dy != 0) say.accept("{\"" + (fingers > 1 ? "scroll" : "move") + "\":[" + (fingers > 1 ? -dx * k : dx * k) + "," + (fingers > 1 ? -dy * k : dy * k) + "]}");
    }

    /** left: the fingers that stay. */
    void up(int left, float x, float y, long t) {
        this.x = x;
        this.y = y;
        fingers = left;
        if (left > 0) return;
        boolean tap = !moved && t - down < TAP;
        if (drags) say.accept("{\"button\":\"left\",\"is\":\"up\"}");
        else if (tap) say.accept("{\"button\":\"" + (most == 1 ? "left" : most == 2 ? "right" : "middle") + "\",\"is\":\"tap\"}");
        tapped = tap && most == 1 && !drags ? t : -AGAIN;
        drags = false;
    }

    /** Android took the fingers away. */
    void cancel() {
        if (drags) say.accept("{\"button\":\"left\",\"is\":\"up\"}");
        drags = false;
        fingers = 0;
    }
}
