package in.grabthrow.helper;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.KeyguardManager;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import java.text.DateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import org.json.JSONObject;

/** Who may throw here. A friend is asked about each time, until you say that this one may always. */
final class Let {
    enum Said { ONCE, ALWAYS, NO, BLOCK, LOCKED, BUSY, GONE }

    /** Seconds the question stays; and how long someone who was turned away can't ask again. */
    static final int PATIENCE = 25, QUIET = 60;
    private static final Map<String, Long> refused = new HashMap<>();
    private static boolean asking;

    /** Tells the other phone every two seconds that the question is still open. Throws when it has gone. */
    interface Still { void here() throws Exception; }

    /** Waits for the answer. what: the thing itself when it is known already, or "". */
    static Said in(Context c, Friends.One f, String what, Still still) {
        Grabber g = Grabber.on;
        if (g == null) return Said.GONE;
        if (c.getSystemService(KeyguardManager.class).isKeyguardLocked()) return Said.LOCKED;
        synchronized (Let.class) {
            Long last = refused.get(f.id);
            if (last != null && SystemClock.elapsedRealtime() - last < QUIET * 1000L) return Said.NO;
            if (asking) return Said.BUSY;
            asking = true;
        }
        LinkedBlockingQueue<Said> answer = new LinkedBlockingQueue<>();
        Map<String, Runnable> rows = new LinkedHashMap<>();
        rows.put("Let it in", () -> answer.add(Said.ONCE));
        rows.put("Always", () -> answer.add(Said.ALWAYS));
        rows.put("Not now", () -> answer.add(Said.NO));
        rows.put("Block", () -> answer.add(Said.BLOCK));
        String title = f.name + (what.isEmpty() ? " wants to throw" : ": " + what);
        Handler ui = new Handler(Looper.getMainLooper());
        Said said = null;
        try {
            ui.post(() -> {
                if (!Choose.ask(g, title, rows, () -> answer.add(Said.NO), PATIENCE)) answer.add(Said.BUSY);
            });
            for (int i = 0; i <= PATIENCE / 2 + 1 && said == null; i++) {
                still.here();
                said = answer.poll(2, TimeUnit.SECONDS);
            }
        } catch (Exception e) {
            said = Said.GONE;
        } finally {
            if (said == null || said == Said.GONE) ui.post(() -> Choose.gone(g, title));
            synchronized (Let.class) {
                asking = false;
                if (said == Said.NO) refused.put(f.id, SystemClock.elapsedRealtime());
            }
        }
        if (said == Said.ALWAYS) Friends.change(c, f, o -> o.free = true);
        if (said == Said.BLOCK) Friends.block(c, f);
        return said == null ? Said.GONE : said;
    }

    /** What the other phone hears when it may not. Being blocked looks like any other no. */
    static String word(Said s) { return s == Said.LOCKED ? "locked" : s == Said.BUSY ? "busy" : s == Said.GONE ? "covered" : "no"; }

    /** The thing in a few words. A link names its site, because its title can say anything. */
    static String what(JSONObject item) {
        String label = Thing.brief(item.optString("label"), 40);
        switch (item.optString("send")) {
            case "link": return Thing.web(item.optString("url")) ? java.net.URI.create(item.optString("url")).getHost() : "a link";
            case "files": return Thing.brief(Thing.name(item.optString("name")), 40);
            case "text": return "some text";
            default: return label.isEmpty() ? "an app" : label;
        }
    }

    /** What you can change about a friend. */
    static void options(Activity a, Friends.One f, Runnable after) {
        List<String> names = new ArrayList<>();
        List<Runnable> does = new ArrayList<>();
        if (!f.tv) names.add(f.free ? "Ask me each time" : "Always let in");
        if (!f.tv) does.add(() -> Friends.change(a, f, o -> o.free = !f.free));
        names.add(f.until > 0 ? "Keep as a friend" : "Guest for an hour");
        does.add(() -> Friends.change(a, f, o -> o.guest(f.until > 0 ? 0 : System.currentTimeMillis())));
        names.add("Forget");
        does.add(() -> Friends.forget(a, f));
        names.add("Block");
        does.add(() -> Friends.block(a, f));
        list(a, f.name, names, does, after);
    }

    static void blocked(Activity a, Runnable after) {
        List<String> names = new ArrayList<>();
        List<Runnable> does = new ArrayList<>();
        for (String[] b : Friends.blocked(a)) {
            names.add("Unblock " + b[1]);
            does.add(() -> Friends.unblock(a, b[0]));
        }
        list(a, "Blocked", names, does, after);
    }

    private static void list(Activity a, String title, List<String> names, List<Runnable> does, Runnable after) {
        new AlertDialog.Builder(a, android.R.style.Theme_DeviceDefault_Light_Dialog_Alert).setTitle(title).setItems(names.toArray(new String[0]), (d, i) -> {
            does.get(i).run();
            after.run();
        }).show();
    }

    static String clock(long until) { return DateFormat.getTimeInstance(DateFormat.SHORT).format(new Date(until)); }
}
