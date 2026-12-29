package in.grabthrow.helper;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.*;
import android.graphics.drawable.Drawable;
import android.os.SystemClock;
import android.view.View;

/** Athena herself. She breathes, blinks, and likes being tapped. */
final class Face extends View {
    private static final int EYES = 0xFF1B1E3C, HEART = 0xFFF2578A;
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
        float t = moves ? now / 1000f : 1, u = getHeight() / 580f, happy = (now - tapped) / (float) HAPPY;

        c.save();
        c.translate(getWidth() / 2f, 60 * u + 5 * u * (float) Math.sin(t * 1.8f));
        c.scale(u, u);
        if (happy < 1) c.rotate(5 * (float) Math.sin(happy * 19) * (1 - happy), 0, 420);
        c.translate(-256, 0);
        head.setBounds(0, 0, 512, 512);
        head.draw(c);
        eyes(c, happy < 1, t % 3.7f > 3.55f);
        c.restore();

        if (happy < 1) hearts(c, u, happy);
        if (moves || happy < 1) postInvalidateOnAnimation();
    }

    private void eyes(Canvas c, boolean happy, boolean blink) {
        p.setColor(EYES);
        for (float x : new float[]{208, 304}) {
            if (happy) {
                p.setStyle(Paint.Style.STROKE);
                p.setStrokeWidth(8);
                arc.set(x - 14, 324, x + 14, 350);
                c.drawArc(arc, 200, 140, false, p);
                p.setStyle(Paint.Style.FILL);
            } else {
                c.drawOval(x - 11.5f, blink ? 332 : 319, x + 11.5f, blink ? 337 : 349, p);
            }
        }
    }

    /** One more heart with every tap, up to a point. She has her pride. */
    private void hearts(Canvas c, float u, float at) {
        p.setColor(HEART);
        int many = Math.min(9, 2 + taps);
        for (int i = 0; i < many; i++) {
            float late = Math.max(0, Math.min(1, at * 1.5f - i * .06f)), side = i % 2 == 0 ? 1 : -1;
            if (late <= 0 || late >= 1) continue;
            float x = getWidth() / 2f + side * u * (190 + 26 * (i % 3) + 40 * late), y = u * (330 - 250 * late - 20 * (i % 4)), r = u * (20 + 5 * (i % 3)) * Math.min(1, late * 5);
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
