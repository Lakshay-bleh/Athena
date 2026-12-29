package in.grabthrow.helper;

import android.animation.ValueAnimator;
import android.graphics.*;
import android.os.SystemClock;

/** The small window that keeps you company while a file is on its way: a parcel, and a heart that carries the bar along. */
final class Parcel {
    private static final int BLUSH = 0xFFFFE6EE, ROSE = 0xFFFF8FB3, DEEP = 0xFFF2578A, PLUM = 0xFF8A2F55, CREAM = 0xFFFFF8FA;
    private static final long PATIENCE = 200;   // most files are there sooner, and a flash of pink would only be noise

    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();
    private long since;
    private float shown;

    void reset() {
        since = 0;
        shown = 0;
    }

    /** done: 0 to 1, or 0 while nothing has arrived yet. The middle of the card is at 0, 0. */
    void draw(Canvas c, float cardWidth, float cardHeight, float done, float d) {
        long now = SystemClock.uptimeMillis();
        if (since == 0) since = now;
        float in = Math.min(1, (now - since - PATIENCE) / 260f);
        if (in <= 0) return;

        shown += (done - shown) * .14f;   // files arrive in gulps, the heart should not
        boolean moves = ValueAnimator.areAnimatorsEnabled();
        float t = moves ? (now - since) / 1000f : 0;
        float pop = moves ? 1 + .35f * (float) (Math.exp(-6 * in) * Math.cos(9 * in)) * (1 - in) : 1;

        float w = Math.min(cardWidth - 20 * d, 236 * d), k = w / (236 * d), u = d * k;
        c.save();
        c.translate(0, Math.min(cardHeight / 2 - 82 * u, cardHeight * .16f));
        c.scale(pop, pop);
        int layer = c.saveLayerAlpha(-w, -110 * u, w, 110 * u, (int) (255 * in));

        window(c, u);
        sparkles(c, u, t);
        parcel(c, u, t);
        bar(c, u, t);
        words(c, u, done);

        c.restoreToCount(layer);
        c.restore();
    }

    private void window(Canvas c, float u) {
        p.setShadowLayer(14 * u, 0, 5 * u, 0x38C2185B);
        p.setColor(BLUSH);
        c.drawRoundRect(-118 * u, -72 * u, 118 * u, 72 * u, 26 * u, 26 * u, p);
        p.clearShadowLayer();
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(2.5f * u);
        p.setColor(Color.WHITE);
        c.drawRoundRect(-114 * u, -68 * u, 114 * u, 68 * u, 23 * u, 23 * u, p);
        p.setStyle(Paint.Style.FILL);
    }

    private void sparkles(Canvas c, float u, float t) {
        float[][] at = {{-84, -40, 5}, {-62, -8, 3.5f}, {80, -44, 4}, {60, -14, 5.5f}, {92, -2, 3}};
        for (int i = 0; i < at.length; i++) {
            float glow = .35f + .65f * (float) Math.pow(Math.sin(t * 2.1f + i * 1.7f), 2), r = at[i][2] * u * (.7f + .5f * glow), x = at[i][0] * u, y = at[i][1] * u;
            path.reset();
            path.moveTo(x, y - r);
            path.quadTo(x, y, x + r, y);
            path.quadTo(x, y, x, y + r);
            path.quadTo(x, y, x - r, y);
            path.quadTo(x, y, x, y - r);
            p.setColor(i % 2 == 0 ? ROSE : Color.WHITE);
            p.setAlpha((int) (255 * glow));
            c.drawPath(path, p);
        }
        p.setAlpha(255);
    }

    private void parcel(Canvas c, float u, float t) {
        float hop = (float) Math.abs(Math.sin(t * 3.4f)), squash = 1 - .07f * (1 - hop) * (t > 0 ? 1 : 0);
        p.setColor(0x26B0305F);
        float shadow = 24 - 7 * hop;
        c.drawOval(-shadow * u, 5 * u, shadow * u, 10 * u, p);

        c.save();
        c.translate(0, 7 * u - 9 * u * hop);
        c.rotate(3 * (float) Math.sin(t * 3.4f));
        c.scale(2 - squash, squash);
        p.setColor(ROSE);
        c.drawRoundRect(-25 * u, -40 * u, 25 * u, 0, 9 * u, 9 * u, p);
        p.setColor(0xFFFFA9C4);
        c.drawRoundRect(-28 * u, -45 * u, 28 * u, -32 * u, 6 * u, 6 * u, p);
        p.setColor(CREAM);
        c.drawRect(-3.5f * u, -45 * u, 3.5f * u, -32 * u, p);

        // the bow
        for (int side = -1; side <= 1; side += 2) {
            path.reset();
            path.moveTo(0, -45 * u);
            path.cubicTo(side * 6 * u, -62 * u, side * 24 * u, -60 * u, side * 19 * u, -49 * u);
            path.cubicTo(side * 16 * u, -43 * u, side * 7 * u, -43 * u, 0, -45 * u);
            p.setColor(CREAM);
            c.drawPath(path, p);
        }
        p.setColor(DEEP);
        c.drawCircle(0, -46 * u, 4.2f * u, p);

        // the face, which blinks now and then
        boolean blink = t % 2.8f > 2.65f;
        p.setColor(PLUM);
        for (int side = -1; side <= 1; side += 2)
            c.drawOval(side * 9.5f * u - 2.6f * u, (blink ? -18.6f : -21) * u, side * 9.5f * u + 2.6f * u, (blink ? -17.4f : -14.6f) * u, p);
        p.setColor(0x66F2578A);
        c.drawOval(-20 * u, -14 * u, -12.5f * u, -9.5f * u, p);
        c.drawOval(12.5f * u, -14 * u, 20 * u, -9.5f * u, p);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(2 * u);
        p.setStrokeCap(Paint.Cap.ROUND);
        p.setColor(PLUM);
        c.drawArc(-4.5f * u, -17 * u, 4.5f * u, -9.5f * u, 25, 130, false, p);
        p.setStyle(Paint.Style.FILL);
        c.restore();
    }

    private void bar(Canvas c, float u, float t) {
        float left = -92 * u, right = 92 * u, y = 27 * u, half = 7 * u, end = left + (right - left) * Math.max(.02f, shown);
        p.setColor(Color.WHITE);
        c.drawRoundRect(left - half, y - half, right + half, y + half, half, half, p);
        p.setShader(new LinearGradient(left, 0, right, 0, 0xFFFFB3CB, DEEP, Shader.TileMode.CLAMP));
        c.drawRoundRect(left - half + 2 * u, y - half + 2 * u, end + half - 2 * u, y + half - 2 * u, half, half, p);
        p.setShader(null);

        float beat = 1 + .1f * (float) Math.sin(t * 7);
        c.save();
        c.translate(end, y);
        c.scale(beat * u, beat * u);
        heart(c, 13.5f, Color.WHITE);
        heart(c, 10.5f, DEEP);
        c.restore();
    }

    private void heart(Canvas c, float r, int color) {
        p.setColor(color);
        c.drawPath(heart(path, r), p);
    }

    static Path heart(Path path, float r) {
        path.reset();
        path.moveTo(0, r * .95f);
        path.cubicTo(-r * 1.65f, -r * .1f, -r * .85f, -r * 1.25f, 0, -r * .42f);
        path.cubicTo(r * .85f, -r * 1.25f, r * 1.65f, -r * .1f, 0, r * .95f);
        return path;
    }

    private void words(Canvas c, float u, float done) {
        p.setColor(PLUM);
        p.setTextAlign(Paint.Align.CENTER);
        p.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        p.setTextSize(13.5f * u);
        String s = done <= 0 ? "Packing it up…" : done < .9f ? "On its way… " + Math.round(shown * 100) + "%" : "Almost there!";
        c.drawText(s, 0, 56 * u, p);
    }
}
