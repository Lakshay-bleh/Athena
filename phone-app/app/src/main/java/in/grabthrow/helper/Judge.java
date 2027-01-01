package in.grabthrow.helper;

/** Which of two phones the hand is really facing. The same rules as Judge in carry.py. Times are in seconds. No Android in here, so it can be tested on a computer. */
final class Judge {
    enum Shape {NONE, BETWEEN, FIST, OPEN}

    /** The other side takes over after this long: normally, when it sees the hand much worse, and when it sees it well. */
    private static final double AWAY = .5, FAR = 1.2, LEFT = .12;
    private static final double LOST = .3, BETTER = 1.15, SURE = .08;
    private static final double FIST = .15, OPEN = .2, PLAIN = .45, RUSH = .8;
    private static final double WEAK = .4, WAIT = .4, BRIEF = .15, FRESH = .5;
    /** What a phone's camera usually scores for a hand in front of it. */
    private static final double USUAL = .14;

    private static final class Side {
        double t, since, born, closed = -1, score, clear, proof, rush, x;
        Shape shape;
        boolean armed;
    }

    private final Side[] sides = new Side[2];
    private int now = -1;
    private double lead = -1, moved;

    static Shape shape(String s) {
        return s.equals("fist") ? Shape.FIST : s.equals("open") ? Shape.OPEN : s.equals("between") ? Shape.BETWEEN : Shape.NONE;
    }

    void feed(int side, Shape shape, double score, double t, double x) {
        if (shape == Shape.NONE) return;
        score /= USUAL;
        Side o = sides[side];
        if (o == null || t - o.t > LOST) {
            Side again = o != null && t - o.t < 1.5 ? o : null;   // it was only out of view for a moment
            o = sides[side] = new Side();
            o.t = o.since = o.born = t;
            o.shape = shape;
            o.score = o.clear = score;
            o.x = x;
            o.closed = again != null && again.closed >= 0 ? again.closed : t;
            o.armed = again != null && again.armed;
        }
        if (shape != o.shape) o.since = t;
        double dt = Math.min(.1, t - o.t), k = 1 - Math.exp(-(t - o.t) / .1);
        if (dt > .005) o.rush += (Math.abs(x - o.x) / dt - o.rush) * .4;
        o.x = x;
        o.clear += (score - o.clear) * k;
        if (shape == Shape.OPEN) {
            if (o.rush < RUSH) o.proof += dt;
            o.closed = -1;
        } else if (o.closed < 0) o.closed = t;
        else if (t - o.closed >= .6) o.armed = true;   // closed for long, though blurred by the movement
        if (shape == Shape.FIST) {
            o.proof = Math.max(0, o.proof - 2 * dt);
            o.score += (score - o.score) * k;   // an opening hand looks bigger, so only a fist counts
            if (t - o.since >= FIST) o.armed = true;
        }
        o.t = t;
        o.shape = shape;
    }

    /** May this fist take what is on this screen? 1: now. -1: the hand is really at the other one. 0: not sure yet. */
    int grab(int side, double t) {
        Side o = sides[side], p = sides[1 - side];
        if (shape(side, t) != Shape.FIST) return 0;
        if (p != null && t - p.t > FRESH) p = null;
        if (p != null && p.clear > BETTER * o.clear) return p.t - p.born >= BRIEF ? -1 : 0;
        if ((p == null || o.clear >= p.clear && o.t - o.born >= BRIEF) && o.clear >= WEAK) return 1;
        return t - o.since >= WAIT ? 1 : 0;
    }

    void begin(int side) { now = side; }

    /** Something is being carried here. A moving fist is often blurred, so it need not be a perfect one. */
    boolean holds(int side, double t) {
        Side o = sides[side];
        Shape s = shape(side, t);
        if (s != Shape.FIST && s != Shape.BETWEEN) return false;
        return o.armed || o.closed >= 0 && t - o.closed >= .2 || !seen(1 - side, t, .35);
    }

    /** A hand that comes into view half seen can look open for a moment, so it must stay open. */
    boolean opened(int side, double t) {
        return shape(side, t) == Shape.OPEN && sides[side].proof >= (sides[side].armed ? OPEN : PLAIN);
    }

    boolean seen(int side, double t, double ago) { return sides[side] != null && t - sides[side].t <= ago; }

    Shape shape(int side, double t) { return seen(side, t, LOST) ? sides[side].shape : Shape.NONE; }

    /** Where the hand was last seen across this phone's picture, 0 to 1. */
    double x(int side) { return sides[side] == null ? .5 : sides[side].x; }

    /** Who has the hand now, or -1 when nobody sees it. */
    int owner(double t) {
        boolean[] in = {shape(0, t) != Shape.NONE, shape(1, t) != Shape.NONE};
        if (in[0] && in[1] && now >= 0) {
            Side o = sides[now], p = sides[1 - now];
            if (t - o.t > LEFT && t - p.t < .1 && p.score >= .6 * o.score && p.shape != Shape.OPEN) in[now] = false;
        }
        if (!in[0] || !in[1]) {
            lead = -1;
            if (!in[0] && !in[1]) return -1;
            int only = in[0] ? 0 : 1;
            Side o = now >= 0 && now != only ? sides[now] : null;
            if (o != null) {
                double well = sides[only].score / (o.score == 0 ? 1 : o.score);
                if (t - o.t < (well < .3 ? FAR : well < .6 ? AWAY : 0)) return now;
            }
            return now = only;
        }
        if (now < 0) now = sides[0].score >= sides[1].score ? 0 : 1;
        Side o = sides[now], p = sides[1 - now];
        if (p.shape == Shape.OPEN || o.shape == Shape.OPEN || p.score < BETTER * o.score) lead = -1;
        else if (lead < 0) lead = t;
        else if (t - lead >= SURE && (t - moved > .35 || p.score > 2 * o.score)) {
            now = 1 - now;
            lead = -1;
            moved = t;
        }
        return now;
    }
}
