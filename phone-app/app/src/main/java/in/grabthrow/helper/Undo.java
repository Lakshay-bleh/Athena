package in.grabthrow.helper;

import android.accessibilityservice.AccessibilityService;
import android.content.Context;
import android.content.Intent;
import android.graphics.PixelFormat;
import android.os.*;
import android.view.Gravity;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.TextView;
import java.util.concurrent.*;
import org.json.JSONObject;

/** "Undo" for a moment after a throw, on both screens. Whichever is pressed, the laptop does it and asks this phone for its half. */
final class Undo {
    private static final Handler ui = new Handler(Looper.getMainLooper());
    private static final long KEPT = 40_000;
    private static TextView chip;
    private static volatile Grabber.What went;
    private static volatile String came = "";

    /** It is on the laptop now. Remembered for a moment only. */
    static void went(Grabber.What w) {
        went = w;
        ui.postDelayed(() -> {
            if (went == w) went = null;
        }, KEPT);
    }

    /** What is in front now, by name. Empty when nobody can tell. */
    private static String front(Grabber g) {
        AccessibilityNodeInfo r = g.getRootInActiveWindow();
        return r == null || r.getPackageName() == null ? "" : r.getPackageName().toString();
    }

    static void offer(Grabber g, int seconds) {
        ui.post(() -> {
            hide(g);
            came = front(g);
            float d = g.getResources().getDisplayMetrics().density;
            TextView t = chip = new TextView(g);
            t.setText("Undo");
            t.setTextSize(21);
            t.setTextColor(g.getColor(R.color.ink));
            t.setTypeface(g.getResources().getFont(R.font.patrick_hand));
            t.setGravity(Gravity.CENTER);
            t.setBackground(new Ink(g, Ink.Is.PANEL, R.color.butter));
            t.setContentDescription("Undo the throw");
            t.setOnClickListener(v -> {
                hide(g);
                Context c = g.getApplicationContext();
                new Thread(() -> {
                    JSONObject a = Together.ask(c, Side.question("undo"));
                    if (a == null || !a.optBoolean("ok")) Start.say(c, a == null ? "The laptop didn't answer." : a.optString("why", "That's too late now."));
                }, "undo").start();
            });
            WindowManager.LayoutParams p = new WindowManager.LayoutParams((int) (132 * d), (int) (60 * d), WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY, WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE, PixelFormat.TRANSLUCENT);
            p.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL;
            p.y = (int) (96 * d);
            p.setTitle("Undo");
            try {
                g.getSystemService(WindowManager.class).addView(t, p);
            } catch (RuntimeException e) {
                chip = null;
                return;
            }
            ui.postDelayed(() -> {
                if (chip == t) hide(g);
            }, Math.min(30, Math.max(3, seconds)) * 1000L);
        });
    }

    private static void hide(Grabber g) {
        TextView t = chip;
        chip = null;
        if (t != null) try {
            g.getSystemService(WindowManager.class).removeView(t);
        } catch (RuntimeException e) { /* it went with the service */ }
    }

    private static <T> T now(Callable<T> what, T otherwise) {
        FutureTask<T> f = new FutureTask<>(what);
        ui.post(f);
        try {
            return f.get(2, TimeUnit.SECONDS);
        } catch (ExecutionException | InterruptedException | TimeoutException e) {
            return otherwise;
        }
    }

    /** It is open on the laptop again, so here it is put away. If something else is in front by now, that stays. */
    static boolean away(Grabber g) {
        return now(() -> {
            hide(g);
            String is = front(g);
            if (is.isEmpty() || !came.isEmpty() && !came.equals(is)) return false;
            return g.performGlobalAction(AccessibilityService.GLOBAL_ACTION_HOME);
        }, false);
    }

    /** It was closed on the laptop, so here it comes back, and goes on playing if it did. */
    static boolean again(Context c, JSONObject asks) {
        return now(() -> {
            if (Grabber.on != null) hide(Grabber.on);
            if (asks.optBoolean("copied")) return true;   // the app was never put away
            Context from = Grabber.on != null ? Grabber.on : c;
            Grabber.What w = went;
            String app = w != null && !w.said.optString("app").isEmpty() ? w.said.optString("app") : asks.optString("app"), url = asks.optString("url");
            Intent i = app.isEmpty() ? null : c.getPackageManager().getLaunchIntentForPackage(app);
            if (asks.optBoolean("closed") && url.startsWith("https://")) Links.open(from, url);   // it was really closed, so it no longer knows its page
            else if (i != null) Catch.show(from, i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            else return false;
            if (w != null) w.play();
            went = null;
            return true;
        }, false);
    }
}
