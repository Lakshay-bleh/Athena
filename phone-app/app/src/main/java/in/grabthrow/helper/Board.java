package in.grabthrow.helper;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.content.*;
import android.graphics.PixelFormat;
import android.os.*;
import android.util.Log;
import android.view.View;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import org.json.JSONException;
import org.json.JSONObject;

/** One clipboard, when switched on: text copied here can be pasted on the laptop, and the other way round. Android shows a copy only to the app in front, so after a tap on "Copy" Athena is that for a blink. */
final class Board {
    private static final int LONGEST = 30_000;
    private static final Handler ui = new Handler(Looper.getMainLooper());
    private static View blink;
    private static long done;   // when the copy was made that went over last

    /** What a button for copying is called, in the phone's language or in English. */
    static final class Button {
        private static final String COPY = system("copy"), CUT = system("cut"), LINK = system("copyUrl");

        private static String system(String name) {
            try {
                var r = android.content.res.Resources.getSystem();
                return r.getString(r.getIdentifier(name, "string", "android"));
            } catch (RuntimeException e) {
                return "";
            }
        }

        static boolean copies(CharSequence s) {
            String t = s == null ? "" : s.toString().trim();
            return !t.isEmpty() && t.length() < 40 && (t.equalsIgnoreCase(COPY) || t.equalsIgnoreCase(CUT) || t.equalsIgnoreCase(LINK) || t.matches("(?i)(copy|cut)( (link|text|url|address|message|to clipboard))?"));
        }
    }

    private static SharedPreferences notes(Context c) { return c.getSharedPreferences("board", Context.MODE_PRIVATE); }

    static boolean on(Context c) { return notes(c).getBoolean("on", false); }

    static void set(Context c, boolean on) {
        notes(c).edit().putBoolean("on", on).apply();
        Grabber g = Grabber.on;
        if (g != null) ui.post(() -> listen(g));
    }

    /** Only while it is on does Android tell of taps, and only the one on "Copy" is looked at. */
    static void listen(Grabber g) {
        AccessibilityServiceInfo i = g.getServiceInfo();
        if (i == null) return;
        int more = AccessibilityEvent.TYPE_VIEW_CLICKED, want = on(g) ? i.eventTypes | more : i.eventTypes & ~more;
        if (want == i.eventTypes) return;
        i.eventTypes = want;
        g.setServiceInfo(i);
    }

    /** True for what only this wanted to hear. */
    static boolean heard(Grabber g, AccessibilityEvent e) {
        if (e.getEventType() != AccessibilityEvent.TYPE_VIEW_CLICKED) return false;
        if (!on(g) || Links.closed(g, e.getPackageName())) return true;
        boolean it = Button.copies(e.getContentDescription());
        for (CharSequence s : e.getText()) it |= Button.copies(s);
        if (it) ui.postDelayed(() -> look(g), 350);
        return true;
    }

    private static void look(Grabber g) {
        if (blink != null || Catch.busy()) return;
        View v = blink = new View(g) {
            @Override public void onWindowFocusChanged(boolean front) {
                super.onWindowFocusChanged(front);
                if (front && blink == this) {
                    read(g);
                    end(g, this);
                }
            }
        };
        WindowManager.LayoutParams p = new WindowManager.LayoutParams(1, 1, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY, WindowManager.LayoutParams.FLAG_ALT_FOCUSABLE_IM | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL, PixelFormat.TRANSLUCENT);
        p.setTitle("Copy");
        try {
            g.getSystemService(WindowManager.class).addView(v, p);
        } catch (RuntimeException e) {
            blink = null;
            return;
        }
        ui.postDelayed(() -> end(g, v), 600);
    }

    private static void end(Grabber g, View v) {
        if (blink != v) return;
        blink = null;
        ui.post(() -> {
            try {
                g.getSystemService(WindowManager.class).removeView(v);
            } catch (RuntimeException e) { /* it went with the service */ }
        });
    }

    /** Never a password, never what came from the laptop, and the same copy only once. */
    private static void read(Context g) {
        try {
            ClipboardManager m = g.getSystemService(ClipboardManager.class);
            ClipDescription d = m.getPrimaryClipDescription();
            if (d == null || "Thrown".contentEquals(d.getLabel() == null ? "" : d.getLabel()) || d.getTimestamp() == done || !d.hasMimeType("text/*")) return;
            PersistableBundle more = d.getExtras();
            if (more != null && more.getBoolean("android.content.extra.IS_SENSITIVE")) return;
            ClipData clip = m.getPrimaryClip();
            CharSequence text = clip == null || clip.getItemCount() == 0 ? null : clip.getItemAt(0).getText();
            if (text == null || text.toString().isBlank() || text.length() > LONGEST) return;
            done = d.getTimestamp();
            Context c = g.getApplicationContext();
            JSONObject say = Side.question("clip").put("text", text.toString());
            new Thread(() -> {
                JSONObject a = Together.ask(c, say);
                if (a != null && a.optBoolean("off")) set(c, false);   // switched off on the laptop meanwhile
            }, "clip").start();
        } catch (RuntimeException | JSONException e) {
            Log.w(Catch.TAG, "board " + e.getClass().getSimpleName());
        }
    }

    /** Copied on the laptop. The name on it says where it came from, so a throw never takes it for a fresh copy of this phone. */
    static void paste(Context c, String text) {
        if (text.isBlank() || text.length() > LONGEST) return;
        ui.post(() -> c.getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("Thrown", text)));
    }
}
