package in.grabthrow.helper;

import java.util.Locale;
import java.util.function.Consumer;

/** Another device's screen under the fingers here: where its picture lies, how large it is, and what each touch means over there. Knows nothing of Android.
 * A laptop gets a mouse: a tap clicks at that place, a held finger drags or clicks right, two fingers scroll. A phone gets the finger itself. On both, two fingers that part make it larger. */
final class Glass {
    static final long HOLD = 450, SOON = 180;   // ms until a still finger holds; until it is sure that no second one comes
    private static final long TWICE = 350;
    private static final float MOST = 6;
    private enum Is {NOTHING, WAITS, MOVES, SHIFTS, HELD, DRAGS, TWO, LARGER, TURNS}

    private final boolean phone;
    private final float slack, wheel;
    private final Consumer<String> say;
    private float wide = 1, high = 1, w = 16, h = 9, zoom = 1, left, top;
    private Is is = Is.NOTHING;
    private float atX, atY, x, y, apart, midX, midY;
    private long down, tapped = -TWICE;
    private float tapX, tapY;

    /** dot: how many pixels a point of this screen has. */
    Glass(boolean phone, float dot, Consumer<String> say) {
        this.phone = phone;
        this.say = say;
        slack = 8 * dot;
        wheel = 1.6f / dot;
    }

    // where the picture is

    /** The room here. Turned or beside a keyboard, it begins at its whole size again. */
    void room(float wide, float high) {
        if (wide == this.wide && high == this.high || wide < 1 || high < 1) return;
        this.wide = wide;
        this.high = high;
        whole();
    }

    void picture(float w, float h) {
        if (w == this.w && h == this.h || w < 1 || h < 1) return;
        this.w = w;
        this.h = h;
        whole();
    }

    void whole() {
        zoom = 1;
        put(0, 0);
    }

    float scale() { return Math.min(wide / w, high / h) * zoom; }
    float left() { return left; }
    float top() { return top; }
    boolean larger() { return zoom > 1.02f; }

    /** No edge comes further in than it must; a side with room to spare stays in the middle. */
    private void put(float l, float t) {
        float a = w * scale(), b = h * scale();
        left = a <= wide ? (wide - a) / 2 : Math.max(wide - a, Math.min(0, l));
        top = b <= high ? (high - b) / 2 : Math.max(high - b, Math.min(0, t));
    }

    private void zoom(float by, float x, float y) {
        float to = Math.max(1, Math.min(MOST, zoom * by)), k = to / zoom;
        zoom = to;
        put(x - (x - left) * k, y - (y - top) * k);   // what lies between the fingers stays there
    }

    private String at(float x, float y) {
        float a = (x - left) / (w * scale()), b = (y - top) / (h * scale());
        return String.format(Locale.ROOT, "[%.4f,%.4f]", Math.max(0, Math.min(1, a)), Math.max(0, Math.min(1, b)));
    }

    private void tell(String what, float x, float y) { say.accept("{\"" + what + "\":" + at(x, y) + "}"); }
    private void button(String which, String how) { say.accept("{\"button\":\"" + which + "\",\"is\":\"" + how + "\"}"); }

    // the fingers

    void down(float x, float y, long t) {
        is = Is.WAITS;
        this.x = atX = x;
        this.y = atY = y;
        down = t;
    }

    /** A second finger. What the first one began ends where it is. */
    void second(float x1, float y1, float x2, float y2) {
        if (is == Is.DRAGS) end(x, y);
        is = Is.TWO;
        apart = (float) Math.hypot(x1 - x2, y1 - y2);
        midX = (x1 + x2) / 2;
        midY = (y1 + y2) / 2;
    }

    /** Asked when a finger has stayed for SOON and for HOLD. True when the hand should feel that something happened. */
    boolean still(long t) {
        if (is != Is.WAITS) return false;
        if (phone && t - down >= SOON) {   // the phone over there finds out itself how long it stays
            is = Is.DRAGS;
            tell("down", atX, atY);
            return false;
        }
        if (phone || t - down < HOLD) return false;
        is = Is.HELD;
        return true;
    }

    void move(float x, float y) {
        boolean far = Math.hypot(x - atX, y - atY) >= slack;
        if (is == Is.WAITS && far) {
            is = phone ? Is.DRAGS : larger() ? Is.SHIFTS : Is.MOVES;
            if (phone) tell("down", atX, atY);
        } else if (is == Is.HELD && far) {
            is = Is.DRAGS;
            tell("at", atX, atY);
            button("left", "down");
        }
        if (is == Is.SHIFTS) put(left + x - this.x, top + y - this.y);
        else if (is == Is.MOVES || is == Is.DRAGS) tell(phone ? "m" : "at", x, y);
        this.x = x;
        this.y = y;
    }

    void move(float x1, float y1, float x2, float y2) {
        float now = (float) Math.hypot(x1 - x2, y1 - y2), mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
        if (is == Is.TWO) {
            if (Math.abs(now - apart) > 2.5f * slack) is = Is.LARGER;
            else if (Math.hypot(mx - midX, my - midY) > 1.5f * slack) is = phone ? Is.LARGER : Is.TURNS;
            else return;
        } else if (is == Is.LARGER) {
            put(left + mx - midX, top + my - midY);
            if (apart > 1) zoom(now / apart, mx, my);
        } else if (is == Is.TURNS) {
            say.accept(String.format(Locale.ROOT, "{\"scroll\":[%.2f,%.2f]}", (midX - mx) * wheel, (midY - my) * wheel));
        } else return;
        apart = now;
        midX = mx;
        midY = my;
    }

    /** One of two went up: the other one does nothing until it is up too. */
    void one() { is = Is.NOTHING; }

    void up(float x, float y, long t) {
        if (is == Is.DRAGS) end(x, y);
        else if (is == Is.WAITS) tap(x, y, t);
        else if (is == Is.HELD) {
            tell("at", atX, atY);
            button("right", "tap");
        }
        is = Is.NOTHING;
    }

    private void tap(float x, float y, long t) {
        if (phone) {
            tell("down", atX, atY);
            tell("up", atX, atY);
            return;
        }
        boolean again = t - tapped < TWICE && Math.hypot(x - tapX, y - tapY) < 3 * slack;   // the second of two clicks, at the very same place
        if (!again) tell("at", x, y);
        button("left", "tap");
        tapped = t;
        tapX = x;
        tapY = y;
    }

    private void end(float x, float y) {
        if (phone) tell("up", x, y);
        else button("left", "up");
    }

    /** Android took the fingers away. */
    void cancel() {
        if (is == Is.DRAGS) end(x, y);
        is = Is.NOTHING;
    }
}
