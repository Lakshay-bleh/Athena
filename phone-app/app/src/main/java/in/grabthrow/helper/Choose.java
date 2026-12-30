package in.grabthrow.helper;

import android.graphics.PixelFormat;
import android.graphics.Typeface;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.List;

/** Asks which device to throw with. It lies over the app in front without stopping it, and is gone before the screen is looked at. */
final class Choose {
    private static LinearLayout sheet;

    static void show(Grabber g, List<Friends.One> phones) {
        if (sheet != null) {   // the shortcut a second time
            hide(g);
            return;
        }
        float d = g.getResources().getDisplayMetrics().density;
        LinearLayout l = sheet = new LinearLayout(g);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setPadding((int) (22 * d), (int) (18 * d), (int) (22 * d), (int) (22 * d));
        l.setBackground(new Ink(g, Ink.Is.PANEL, R.color.butter));
        l.addView(words(g, "Throw with", 26));
        if (Door.known(g)) row(g, "The laptop", () -> Start.laptop(g.getApplicationContext()));
        for (Friends.One f : phones) row(g, f.name, () -> Between.start(g, f));
        if (phones.size() + (Door.known(g) ? 1 : 0) > 1) row(g, "All of them", () -> Everyone.start(g));
        l.setOnTouchListener((v, e) -> {
            if (e.getActionMasked() == MotionEvent.ACTION_OUTSIDE) hide(g);
            return false;
        });

        WindowManager.LayoutParams p = new WindowManager.LayoutParams(Math.min(g.getResources().getDisplayMetrics().widthPixels - (int) (32 * d), (int) (420 * d)), -2, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_WATCH_OUTSIDE_TOUCH, PixelFormat.TRANSLUCENT);
        p.gravity = Gravity.BOTTOM;
        p.y = (int) (40 * d);
        p.setTitle("Throw with");
        try {
            g.getSystemService(WindowManager.class).addView(l, p);
        } catch (RuntimeException e) {
            sheet = null;
            return;
        }
        new Handler(Looper.getMainLooper()).postDelayed(() -> {
            if (sheet == l) hide(g);
        }, 15_000);
    }

    private static TextView words(Grabber g, String s, int size) {
        TextView t = new TextView(g);
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(g.getColor(R.color.ink));
        t.setTypeface(g.getResources().getFont(R.font.patrick_hand), Typeface.NORMAL);
        return t;
    }

    private static void row(Grabber g, String name, Runnable go) {
        float d = g.getResources().getDisplayMetrics().density;
        TextView t = words(g, name, 21);
        t.setGravity(Gravity.CENTER_VERTICAL);
        t.setMinHeight((int) (54 * d));
        t.setCompoundDrawablesRelativeWithIntrinsicBounds(null, null, new Ink(g, Ink.Is.ARROW, R.color.tomato), null);
        t.setOnClickListener((View v) -> {
            hide(g);
            new Handler(Looper.getMainLooper()).postDelayed(go, 120);
        });
        sheet.addView(t, new LinearLayout.LayoutParams(-1, -2));
    }

    private static void hide(Grabber g) {
        LinearLayout l = sheet;
        sheet = null;
        if (l != null) g.getSystemService(WindowManager.class).removeView(l);
    }
}
