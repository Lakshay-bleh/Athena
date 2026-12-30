package in.grabthrow.helper;

import android.graphics.PixelFormat;
import android.graphics.Typeface;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Asks which device to throw with. It lies over the app in front without stopping it, and is gone before the screen is looked at. */
final class Choose {
    private static LinearLayout sheet;
    private static ScrollView whole;   // around it, for a phone on its side

    static void show(Grabber g, List<Friends.One> phones) {
        Map<String, Runnable> rows = new LinkedHashMap<>();
        if (Door.known(g)) rows.put("The laptop", () -> { Between.last(g, Aim.LAPTOP); Start.laptop(g.getApplicationContext()); });
        for (Friends.One f : phones) rows.put(rows.containsKey(f.name) ? f.name + " " + f.id.substring(0, 4) : f.name, () -> { Between.last(g, f.id); Between.start(g, f); });
        if (phones.size() > 1) rows.put("Several phones", () -> several(g, phones, new ArrayList<>()));
        if (rows.size() > 1) rows.put("All of them", () -> Everyone.start(g));
        ask(g, "Throw with", rows, null, 15);
    }

    /** Ticks them one after the other. The first is the one the hand carries it to. */
    static void several(Grabber g, List<Friends.One> phones, List<Friends.One> picked) {
        Map<String, Runnable> rows = new LinkedHashMap<>();
        for (Friends.One f : phones) {
            String name = rows.containsKey(f.name) || rows.containsKey("✓ " + f.name) ? f.name + " " + f.id.substring(0, 4) : f.name;
            rows.put(picked.contains(f) ? "✓ " + name : name, () -> {
                if (!picked.remove(f) && picked.size() <= Send.MOST) picked.add(f);
                several(g, phones, picked);
            });
        }
        if (picked.size() > 1) rows.put("Throw, first to " + picked.get(0).name, () -> Between.start(g, picked.get(0), picked.subList(1, picked.size())));
        ask(g, "Throw with", rows, null, 20);
    }

    /** One question with its answers. none: nobody answered. False when there is a question already. */
    static boolean ask(Grabber g, String title, Map<String, Runnable> rows, Runnable none, int seconds) {
        if (sheet != null) {
            if (none == null) hide(g);   // the shortcut a second time
            return false;
        }
        float d = g.getResources().getDisplayMetrics().density;
        LinearLayout l = sheet = new LinearLayout(g);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setPadding((int) (22 * d), (int) (18 * d), (int) (22 * d), (int) (22 * d));
        ScrollView all = new ScrollView(g);
        all.setVerticalScrollBarEnabled(false);
        all.setBackground(new Ink(g, Ink.Is.PANEL, R.color.butter));
        all.addView(l);
        TextView head = words(g, title, 26);
        head.setMaxLines(2);
        head.setEllipsize(android.text.TextUtils.TruncateAt.END);
        l.addView(head);
        l.setTag(title);
        long since = SystemClock.uptimeMillis();
        rows.forEach((name, go) -> row(g, name, () -> SystemClock.uptimeMillis() - since > (none == null ? 0 : 600), go));   // a tap that was meant for the app below is no answer
        if (none == null) all.setOnTouchListener((v, e) -> {
            if (e.getActionMasked() == MotionEvent.ACTION_OUTSIDE) hide(g);
            return false;
        });

        WindowManager.LayoutParams p = new WindowManager.LayoutParams(wide(g), -2, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_WATCH_OUTSIDE_TOUCH, PixelFormat.TRANSLUCENT);
        p.gravity = Gravity.BOTTOM;
        p.y = (int) (40 * d);
        p.setTitle(title);
        try {
            g.getSystemService(WindowManager.class).addView(all, p);
            whole = all;
        } catch (RuntimeException e) {
            sheet = null;
            return false;
        }
        new Handler(Looper.getMainLooper()).postDelayed(() -> {
            if (sheet != l) return;
            hide(g);
            if (none != null) none.run();
        }, seconds * 1000L);
        return true;
    }

    private static int wide(Grabber g) {
        android.content.res.Configuration c = g.getResources().getConfiguration();
        return Room.px(g, Math.min(c.screenWidthDp - 32, 420));
    }

    /** The phone was turned or unfolded: the question stays, and keeps fitting. */
    static void turned(Grabber g) {
        if (sheet == null || whole == null || !whole.isAttachedToWindow()) return;
        WindowManager.LayoutParams p = (WindowManager.LayoutParams) whole.getLayoutParams();
        p.width = wide(g);
        g.getSystemService(WindowManager.class).updateViewLayout(whole, p);
    }

    /** The question isn't needed any more. */
    static void gone(Grabber g, String title) {
        if (sheet != null && title.equals(sheet.getTag())) hide(g);
    }

    private static TextView words(Grabber g, String s, int size) {
        TextView t = new TextView(g);
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(g.getColor(R.color.ink));
        t.setTypeface(g.getResources().getFont(R.font.patrick_hand), Typeface.NORMAL);
        return t;
    }

    private static void row(Grabber g, String name, java.util.function.BooleanSupplier may, Runnable go) {
        float d = g.getResources().getDisplayMetrics().density;
        TextView t = words(g, name, 21);
        t.setGravity(Gravity.CENTER_VERTICAL);
        t.setMinHeight((int) (54 * d));
        t.setCompoundDrawablesRelativeWithIntrinsicBounds(null, null, new Ink(g, Ink.Is.ARROW, R.color.tomato), null);
        t.setOnClickListener((View v) -> {
            if (!may.getAsBoolean()) return;
            hide(g);
            new Handler(Looper.getMainLooper()).postDelayed(go, 120);
        });
        sheet.addView(t, new LinearLayout.LayoutParams(-1, -2));
    }

    private static void hide(Grabber g) {
        ScrollView l = whole;
        sheet = null;
        whole = null;
        if (l != null) g.getSystemService(WindowManager.class).removeView(l);
    }
}
