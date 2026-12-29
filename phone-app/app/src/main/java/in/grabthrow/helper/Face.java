package in.grabthrow.helper;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.*;
import android.graphics.drawable.Drawable;
import android.os.SystemClock;
import android.view.View;

/** Athena herself. She breathes, blinks, and likes being tapped. */
final class Face extends View {
    private static final int LINE = 0xFF3B1F33, HEART = 0xFFF0503C;
    private static final long HAPPY = 1400;

    private final Drawable head;
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path heart = Parcel.heart(new Path(), 1);
    private final RectF arc = new RectF();
    private long tapped = -HAPPY;
    private int taps;

    Face(Context c) {
        super(c);
        head = c.getDrawable(R.drawable.athena);
        p.setStrokeCap(Paint.Cap.ROUND);
        setContentDescription("Athena");
        setOnClickListener(v -> {
            tapped = SystemClock.uptimeMillis();
            taps++;
            performHapticFeedback(android.view.HapticFeedbackConstants.KEYBOARD_TAP);
            invalidate();
        });
    }

    @Override protected void onDraw(Canvas c) {
        long now = SystemClock.uptimeMillis();
        boolean moves = ValueAnimator.areAnimatorsEnabled();
        float t = moves ? now / 1000f : 1, u = Math.min(getWidth(), getHeight()) / 600f, happy = (now - tapped) / (float) HAPPY;

        c.save();
        c.translate(getWidth() / 2f, getHeight() / 2f + 5 * u * (float) Math.sin(t * 1.8f));
        c.scale(u, u);
        c.rotate(-3 + (happy < 1 ? 6 * (float) Math.sin(happy * 19) * (1 - happy) : 0), 0, 180);
        head.setBounds(-300, -300, 300, 300);
        head.draw(c);
        eyes(c, happy < 1, t % 3.7f > 3.55f);
        c.restore();

        if (happy < 1) hearts(c, u, happy);
        if (moves || happy < 1) postInvalidateOnAnimation();
    }

    private void eyes(Canvas c, boolean happy, boolean blink) {
        for (int side = -1; side <= 1; side += 2) {
            c.save();
            c.translate(side * 56, side < 0 ? 71 : 72);
            p.setColor(LINE);
            if (happy || blink) {
                p.setStyle(Paint.Style.STROKE);
                p.setStrokeWidth(8);
                if (happy) arc.set(-17, -10, 17, 22);
                else arc.set(-16, -14, 16, 10);
                c.drawArc(arc, happy ? 195 : 15, 150, false, p);
            } else {
                c.drawOval(-14, -18.3f, 14, 18.3f, p);
                p.setColor(Color.WHITE);
                c.drawCircle(4.3f, -6.5f, 5.2f, p);
                p.setColor(LINE);
            }
            if (!happy) {   // two lashes
                p.setStyle(Paint.Style.STROKE);
                p.setStrokeWidth(5);
                c.drawLine(side * 16, -4, side * 32, -11, p);
                c.drawLine(side * 15, 7, side * 31, 8, p);
            }
            p.setStyle(Paint.Style.FILL);
            c.restore();
        }
    }

    /** One more heart with every tap, up to a point. She has her pride. */
    private void hearts(Canvas c, float u, float at) {
        p.setColor(HEART);
        int many = Math.min(9, 2 + taps);
        for (int i = 0; i < many; i++) {
            float late = Math.max(0, Math.min(1, at * 1.5f - i * .06f)), side = i % 2 == 0 ? 1 : -1;
            if (late <= 0 || late >= 1) continue;
            float x = getWidth() / 2f + side * u * (170 + 26 * (i % 3) + 40 * late), y = getHeight() / 2f + u * (40 - 250 * late - 20 * (i % 4)), r = u * (20 + 5 * (i % 3)) * Math.min(1, late * 5);
            c.save();
            c.translate(x, y);
            c.rotate(side * 14);
            c.scale(r, r);
            p.setAlpha((int) (255 * (1 - late * late)));
            c.drawPath(heart, p);
            c.restore();
        }
        p.setAlpha(255);
    }
}
