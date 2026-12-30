package in.grabthrow.helper;

import android.content.Context;
import android.graphics.*;
import android.graphics.drawable.Drawable;

/** Shapes drawn with a pen: the line is never quite straight, and the colour is printed a little beside it. */
final class Ink extends Drawable {
    enum Is {PANEL, BUBBLE, BUBBLE_UP, TICKET, NOTE, CLOTH, BOX, TICKED, ARROW, SQUIGGLE}

    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path shape = new Path(), line = new Path();
    private final Context c;
    private final Is is;
    private final int color;
    private final float d;

    Ink(Context c, Is is, int color) {
        this.c = c;
        this.is = is;
        this.color = c.getColor(color);
        d = c.getResources().getDisplayMetrics().density;
        p.setStrokeCap(Paint.Cap.ROUND);
        p.setStrokeJoin(Paint.Join.ROUND);
    }

    @Override protected void onBoundsChange(Rect b) {
        float l = 3 * d, t = 3 * d, r = b.width() - 4 * d, e = b.height() - 5 * d;
        shape.reset();
        switch (is) {
            case PANEL -> shape.addRoundRect(l, t, r, e, 20 * d, 20 * d, Path.Direction.CW);
            case NOTE -> shape.addRoundRect(l, t + 8 * d, r, e, 4 * d, 4 * d, Path.Direction.CW);
            case BUBBLE, BUBBLE_UP -> bubble(l, t, r, e);
            case TICKET -> ticket(l, t, r, e);
            case BOX, TICKED -> shape.addRoundRect(l, t, r, e, 4 * d, 4 * d, Path.Direction.CW);
            case CLOTH -> cloth(b.width(), b.height());
            case ARROW -> {
                float y = b.height() / 2f, right = b.width() - 3 * d;
                shape.moveTo(l, y + 3 * d);
                shape.quadTo(b.width() * .45f, y - 6 * d, right, y);
                shape.moveTo(right - 6 * d, y - 6 * d);
                shape.lineTo(right, y);
                shape.lineTo(right - 7 * d, y + 5 * d);
            }
            case SQUIGGLE -> {
                float y = b.height() / 2f, step = b.width() / 7f;
                shape.moveTo(2 * d, y);
                for (int i = 0; i < 6; i++) shape.quadTo((i + .5f) * step + 2 * d, y + (i % 2 == 0 ? -5 : 5) * d, (i + 1) * step + 2 * d, y);
            }
        }
        wobble();
    }

    /** The tail points at Athena: to the left, or up when she sits above. */
    private void bubble(float l, float t, float r, float e) {
        boolean up = is == Is.BUBBLE_UP;
        if (up) t += 11 * d;
        else l += 11 * d;
        shape.addRoundRect(l, t, r, e, 22 * d, 22 * d, Path.Direction.CW);
        Path tail = new Path();
        if (up) {
            float x = (l + r) / 2;
            tail.moveTo(x - 9 * d, t + d);
            tail.lineTo(x - 3 * d, t - 11 * d);
            tail.lineTo(x + 10 * d, t + d);
        } else {
            float y = (t + e) / 2;
            tail.moveTo(l + d, y - 8 * d);
            tail.lineTo(l - 11 * d, y + 5 * d);
            tail.lineTo(l + d, y + 10 * d);
        }
        tail.close();
        shape.op(tail, Path.Op.UNION);
    }

    private void ticket(float l, float t, float r, float e) {
        shape.addRoundRect(l, t, r, e, 8 * d, 8 * d, Path.Direction.CW);
        Path bites = new Path();
        bites.addCircle(l, (t + e) / 2, 9 * d, Path.Direction.CW);
        bites.addCircle(r, (t + e) / 2, 9 * d, Path.Direction.CW);
        shape.op(bites, Path.Op.DIFFERENCE);
    }

    /** A tablecloth that ends in scallops. */
    private void cloth(float w, float h) {
        int many = Math.max(6, Math.round(w / (34 * d)));
        float each = w / many, low = h - each / 2 - 4 * d;
        shape.moveTo(-8 * d, -8 * d);
        shape.lineTo(-8 * d, low);
        shape.lineTo(0, low);
        for (int i = 0; i < many; i++) shape.arcTo(i * each, low - each / 2, (i + 1) * each, low + each / 2, 180, -180, false);
        shape.lineTo(w + 8 * d, low);
        shape.lineTo(w + 8 * d, -8 * d);
        shape.close();
    }

    private void wobble() {
        line.reset();
        PathMeasure m = new PathMeasure(shape, false);
        float[] at = new float[2], way = new float[2];
        int part = 0;
        do {
            float all = m.getLength(), step = 5 * d, away = is == Is.PANEL || is == Is.TICKET || is == Is.NOTE ? 1.1f * d : .5f * d;
            for (float x = 0; x < all; x += step) {
                m.getPosTan(x, at, way);
                float off = away * (float) (Math.sin(x / d * .047f + 2 * part + is.ordinal()) + .6 * Math.sin(x / d * .121f + 1));
                if (m.isClosed()) off *= Math.min(1, Math.min(x, all - x) / (20 * d));   // the ends meet
                if (x == 0) line.moveTo(at[0], at[1]);
                else line.lineTo(at[0] - way[1] * off, at[1] + way[0] * off);
            }
            m.getPosTan(all, at, way);
            if (m.isClosed()) line.close();
            else line.lineTo(at[0], at[1]);
            part++;
        } while (m.nextContour());
    }

    @Override public void draw(Canvas k) {
        Rect b = getBounds();
        k.save();
        k.translate(b.left, b.top);
        p.setPathEffect(null);
        if (is == Is.ARROW || is == Is.SQUIGGLE) {
            pen(k, line, color, 2.6f);
        } else if (is == Is.CLOTH) {
            check(k, b);
            pen(k, line, c.getColor(R.color.line), 2.4f);
        } else {
            p.setStyle(Paint.Style.FILL);
            p.setColor(color);
            float beside = is == Is.BOX || is == Is.TICKED ? 0 : 2 * d;
            k.save();
            k.translate(beside, beside);
            k.drawPath(line, p);
            k.restore();
            boolean small = is == Is.BOX || is == Is.TICKED;
            pen(k, line, c.getColor(small ? R.color.ink : R.color.line), small ? 2 : 2.4f);
            if (is == Is.NOTE) tape(k, b);
            if (is == Is.TICKED) tick(k, b);
        }
        k.restore();
    }

    private void pen(Canvas k, Path path, int color, float wide) {
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(wide * d);
        p.setColor(color);
        k.drawPath(path, p);
    }

    private void check(Canvas k, Rect b) {
        k.save();
        k.clipPath(line);
        k.drawColor(c.getColor(R.color.cloth));
        int see = color & 0xFFFFFF | 0x80000000;
        p.setStyle(Paint.Style.FILL);
        p.setColor(see);
        float s = 17 * d;
        for (float x = 0; x < b.width(); x += 2 * s) k.drawRect(x, 0, x + s, b.height(), p);
        for (float y = 0; y < b.height(); y += 2 * s) k.drawRect(0, y, b.width(), y + s, p);
        k.restore();
    }

    private void tape(Canvas k, Rect b) {
        k.save();
        k.rotate(-3, b.width() / 2f, 10 * d);
        p.setStyle(Paint.Style.FILL);
        p.setColor(c.getColor(R.color.tape));
        k.drawRect(b.width() / 2f - 38 * d, d, b.width() / 2f + 38 * d, 20 * d, p);
        k.restore();
    }

    private void tick(Canvas k, Rect b) {
        Path t = new Path();
        t.moveTo(b.width() * .24f, b.height() * .48f);
        t.lineTo(b.width() * .44f, b.height() * .7f);
        t.quadTo(b.width() * .62f, b.height() * .3f, b.width() * 1.02f, 0);
        pen(k, t, c.getColor(R.color.tomato), 3.2f);
    }

    @Override public int getIntrinsicWidth() {
        return switch (is) {
            case BOX, TICKED -> Math.round(24 * d);
            case ARROW -> Math.round(26 * d);
            default -> -1;
        };
    }

    @Override public int getIntrinsicHeight() {
        return switch (is) {
            case BOX, TICKED -> Math.round(24 * d);
            case ARROW -> Math.round(20 * d);
            default -> -1;
        };
    }

    @Override public void setAlpha(int alpha) { }
    @Override public void setColorFilter(ColorFilter f) { }
    @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
}
