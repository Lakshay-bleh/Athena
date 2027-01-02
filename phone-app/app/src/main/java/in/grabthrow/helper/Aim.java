package in.grabthrow.helper;

import java.util.ArrayList;
import java.util.List;

/**
 * Which device without a camera in the throw the hand means: a laptop or a TV can't see it. Their names stand below the card, moving the hand left or right goes
 * from one to the next, and an open hand throws to the one that is marked. The same rules as aim.py on the laptop. No Android in here, so it can be tested on a computer.
 */
final class Aim {
    static final String STAY = "Stay here", LAPTOP = "laptop";
    /** Seconds with the hand before the names show, so a quick throw never meets them; and how far the hand goes from one to the next. */
    private static final double SOON = .5, STEP = .12;

    private final List<String> ids = new ArrayList<>(List.of("")), names = new ArrayList<>(List.of(STAY));
    private int on;
    private double since = -1, from;
    private boolean seen;

    void add(String id, String name, String last) {
        if (id.equals(last)) on = ids.size();
        ids.add(id);
        names.add(name);
    }

    /** This one is meant unless the hand moves to another. */
    void mark(String id) { if (ids.contains(id)) on = ids.indexOf(id); }

    boolean empty() { return ids.size() < 2; }

    /** The card comes in from somewhere else, so the hand begins anew. */
    void fresh() {
        since = -1;
        seen = false;
    }

    /** True when the names on the screen have to change. */
    boolean hand(double x, double t) {
        if (empty()) return false;
        if (since < 0) since = t;
        if (!seen) {
            from = x;
            return seen = t - since >= SOON;
        }
        if (on == 0) from = Math.min(from, x);
        if (on == ids.size() - 1) from = Math.max(from, x);   // past the end of the row, the way back stays as short as any other
        double far = (x - from) / STEP;
        if (Math.abs(far) < 1) return false;
        int step = far > 0 ? 1 : -1;
        from += step * STEP;
        on += step;
        return true;
    }

    /** The device under the mark, "" for staying here. Only a name that could be read counts, so null before that. */
    String chosen() { return seen ? ids.get(on) : null; }

    List<String> names() { return names; }

    int on() { return on; }
}
