package in.grabthrow.helper;

import android.graphics.*;
import android.graphics.drawable.Drawable;

/** The little characters on the buttons: all the same face, each in another costume. */
final class Buddy extends Drawable {
    enum Is {CAMERA, FILE, PHOTO, LETTER, MOUSE}

    private static final int FACE = 0xFF5A2340;
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();
    private final Is is;

    Buddy(Is is) {
        this.is = is;
    }

    @Override public void draw(Canvas c) {
        Rect b = getBounds();
        c.save();
        c.translate(b.left, b.top);
        c.scale(b.width() / 64f, b.height() / 64f);
        switch (is) {
            case CAMERA -> {
                box(c, 0xFFF2578A, 22, 10, 42, 24, 5);
                box(c, 0xFFFF8FB3, 5, 16, 59, 56, 13);
                dot(c, Color.WHITE, 32, 37, 15);
                dot(c, 0xFFFFE1EB, 32, 37, 12);
                dot(c, 0xFFFFF0CC, 51, 24, 3);
                face(c, 32, 36, .72f);
            }
            case FILE -> {
                box(c, 0xFFF2B134, 7, 12, 34, 30, 6);
                box(c, 0xFFFFF8E8, 13, 15, 51, 40, 4);
                box(c, 0xFFFFC94F, 5, 22, 59, 55, 9);
                face(c, 32, 38, 1);
            }
            case PHOTO -> {
                c.save();
                c.rotate(-7, 32, 32);
                box(c, Color.WHITE, 8, 7, 56, 57, 6);
                box(c, 0xFF8DB4FF, 13, 12, 51, 45, 4);
                dot(c, 0xFFFFE27A, 43, 20, 5);
                path.reset();
                path.moveTo(13, 41);
                path.quadTo(24, 24, 34, 34);
                path.quadTo(42, 28, 51, 40);
                path.lineTo(51, 45);
                path.lineTo(13, 45);
                path.close();
                p.setColor(0xFF7DD3A0);
                c.drawPath(path, p);
                face(c, 31, 33, .85f);
                c.restore();
            }
            case LETTER -> {
                box(c, 0xFF8FDDB0, 5, 14, 59, 53, 9);
                path.reset();
                path.moveTo(7, 18);
                path.quadTo(32, 46, 57, 18);
                path.quadTo(55, 14, 50, 14);
                path.lineTo(14, 14);
                path.quadTo(9, 14, 7, 18);
                p.setColor(0xFFC4F0D6);
                c.drawPath(path, p);
                c.save();
                c.translate(32, 30);
                p.setColor(0xFFF2578A);
                c.drawPath(Parcel.heart(path, 5.5f), p);
                c.restore();
                face(c, 32, 42, .85f);
            }
            case MOUSE -> {
                p.setStyle(Paint.Style.STROKE);
                p.setStrokeWidth(3.5f);
                p.setStrokeCap(Paint.Cap.ROUND);
                p.setColor(0xFF9A7BE0);
                path.reset();
                path.moveTo(32, 16);
                path.cubicTo(32, 4, 46, 12, 50, 4);
                c.drawPath(path, p);
                p.setStyle(Paint.Style.FILL);
                box(c, 0xFFC3A9FF, 13, 13, 51, 60, 19);
                box(c, Color.WHITE, 29.5f, 18, 34.5f, 28, 2.5f);
                face(c, 32, 42, .95f);
            }
        }
        c.restore();
    }

    private void box(Canvas c, int color, float l, float t, float r, float b, float round) {
        p.setColor(color);
        c.drawRoundRect(l, t, r, b, round, round, p);
    }

    private void dot(Canvas c, int color, float x, float y, float r) {
        p.setColor(color);
        c.drawCircle(x, y, r, p);
    }

    private void face(Canvas c, float x, float y, float s) {
        c.save();
        c.translate(x, y);
        c.scale(s, s);
        p.setColor(0x73F2578A);
        c.drawOval(-15, 2, -9, 6, p);
        c.drawOval(9, 2, 15, 6, p);
        p.setColor(FACE);
        c.drawOval(-9.5f, -4, -5.5f, 1.5f, p);
        c.drawOval(5.5f, -4, 9.5f, 1.5f, p);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(1.9f);
        p.setStrokeCap(Paint.Cap.ROUND);
        c.drawArc(-3.6f, -2, 3.6f, 5, 25, 130, false, p);
        p.setStyle(Paint.Style.FILL);
        c.restore();
    }

    @Override public void setAlpha(int alpha) { }
    @Override public void setColorFilter(ColorFilter f) { }
    @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
}
