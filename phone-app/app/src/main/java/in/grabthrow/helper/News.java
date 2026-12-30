package in.grabthrow.helper;

import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.os.Bundle;
import android.os.SystemClock;
import android.service.notification.StatusBarNotification;
import android.util.Log;
import android.view.*;
import android.widget.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.regex.Pattern;
import org.json.JSONException;
import org.json.JSONObject;

/** Notifications on the laptop too, only from the apps switched on here. None are at first, and apps for money, identity and passwords can't be. */
public class News extends Activity {
    private static final Pattern PRIVATE = Pattern.compile("(?i)(^|[^\\p{L}])(\\p{L}*bank\\p{L}*|pay|payments?|wallet|upi\\p{L}*|\\p{L}*authenticat\\p{L}*|passw\\p{L}*|vault|otp)([^\\p{L}]|$)");
    private static final int MOST = 600;
    private static final long REST = 60_000;   // when the laptop is away, not every message asks for it again

    private static final ExecutorService line = Executors.newSingleThreadExecutor();
    private static final Map<String, String> known = new LinkedHashMap<>();   // Android's key: {the number the laptop knows it by}
    private static final Map<String, String> last = new HashMap<>();   // what it said, so that the same isn't said twice
    private static int number = new Random().nextInt(1_000_000);
    private static volatile long away = -REST;

    private static SharedPreferences notes(Context c) { return c.getSharedPreferences("news", MODE_PRIVATE); }

    static boolean on(Context c, String app) { return notes(c).getBoolean(app, false) && !hidden(c, app); }

    static boolean secret(String app, String label) { return PRIVATE.matcher(label).find() || PRIVATE.matcher(app.replaceAll("[._]", " ")).find(); }

    private static boolean hidden(Context c, String app) { return Links.closed(c, app) || secret(app, label(c, app)); }

    private static String label(Context c, String app) {
        PackageManager m = c.getPackageManager();
        try {
            return m.getApplicationLabel(m.getApplicationInfo(app, 0)).toString();
        } catch (PackageManager.NameNotFoundException e) {
            return "";
        }
    }

    // from Opener, which hears them all

    static void posted(Opener from, StatusBarNotification n) {
        String app = n.getPackageName();
        if (app.equals(from.getPackageName()) && !BuildConfig.DEBUG || !on(from, app) || !Door.known(from)) return;
        Notification m = n.getNotification();
        String kind = String.valueOf(m.category);
        boolean rings = kind.equals("call") && from.getSystemService(android.media.AudioManager.class).getMode() == android.media.AudioManager.MODE_RINGTONE;
        if (kind.equals("call") && !rings) { gone(from, n); return; }   // taken, so it needn't ring there any more
        if (!rings && (n.isOngoing() || (m.flags & (Notification.FLAG_GROUP_SUMMARY | Notification.FLAG_FOREGROUND_SERVICE | Notification.FLAG_LOCAL_ONLY)) != 0 || m.visibility == Notification.VISIBILITY_SECRET
            || m.extras.containsKey(Notification.EXTRA_MEDIA_SESSION) || kind.matches("transport|service|progress|navigation"))) return;
        String title = words(m, Notification.EXTRA_TITLE), text = words(m, Notification.EXTRA_TEXT);
        if (title.isEmpty() && text.isEmpty()) return;
        String key = n.getKey(), id;
        synchronized (known) {
            if ((title + "\n" + text).equals(last.put(key, title + "\n" + text))) return;
            id = known.get(key);
            if (id == null) known.put(key, id = String.valueOf(++number));
            while (known.size() > 60) last.remove(first(known));
        }
        if (SystemClock.elapsedRealtime() - away < REST) return;
        Context c = from.getApplicationContext();
        String name = label(c, app), say = id;
        boolean reply = !rings && answer(m) != null;
        line.execute(() -> tell(c, Map.of("t", "news", "id", say, "app", name, "title", title, "text", text, "reply", reply, "call", rings)));
    }

    private static String first(Map<String, String> all) {
        Iterator<String> i = all.keySet().iterator();
        String k = i.next();
        i.remove();
        return k;
    }

    static void gone(Context from, StatusBarNotification n) {
        String id;
        synchronized (known) {
            id = known.remove(n.getKey());
            last.remove(n.getKey());
        }
        if (id == null || SystemClock.elapsedRealtime() - away < REST) return;
        Context c = from.getApplicationContext();
        line.execute(() -> tell(c, Map.of("t", "newsgone", "id", id)));
    }

    private static void tell(Context c, Map<String, Object> what) {
        away = Together.ask(c, new JSONObject(what)) == null ? SystemClock.elapsedRealtime() : -REST;
    }

    private static String words(Notification m, String key) {
        CharSequence s = m.extras.getCharSequence(key);
        return s == null ? "" : s.subSequence(0, Math.min(MOST, s.length())).toString();
    }

    private static Notification.Action answer(Notification m) {
        if (m.actions != null) for (Notification.Action a : m.actions) if (a.getRemoteInputs() != null) for (RemoteInput r : a.getRemoteInputs()) if (r.getAllowFreeFormInput()) return a;
        return null;
    }

    /** Swiped away on the laptop. */
    static boolean dismiss(String id) {
        String key = null;
        synchronized (known) {
            for (Map.Entry<String, String> e : known.entrySet()) if (e.getValue().equals(id)) key = e.getKey();
        }
        Opener o = Opener.on;
        if (key == null || o == null) return false;
        o.cancelNotification(key);
        return true;
    }

    /** Sent on the laptop by a tap of its own. The app here sends it, as if it were written in its notification. */
    static JSONObject reply(Context c, JSONObject asks) throws JSONException {
        String key = null, text = asks.optString("text");
        synchronized (known) {
            for (Map.Entry<String, String> e : known.entrySet()) if (e.getValue().equals(asks.optString("id"))) key = e.getKey();
        }
        JSONObject gone = new JSONObject().put("t", "gone");
        Opener o = Opener.on;
        if (key == null || o == null || text.isBlank()) return gone;
        StatusBarNotification[] now = o.getActiveNotifications(new String[]{key});
        if (now == null || now.length == 0 || !on(c, now[0].getPackageName())) return gone;
        Notification.Action a = answer(now[0].getNotification());
        if (a == null) return gone;
        Intent i = new Intent();
        Bundle b = new Bundle();
        for (RemoteInput r : a.getRemoteInputs()) if (r.getAllowFreeFormInput()) b.putCharSequence(r.getResultKey(), text);
        RemoteInput.addResultsToIntent(a.getRemoteInputs(), i, b);
        try {
            a.actionIntent.send(c, 0, i);
        } catch (PendingIntent.CanceledException e) {
            return gone;
        }
        return new JSONObject().put("t", "replied");
    }

    // which apps

    private record App(String name, String label, Drawable icon) {}
    private Typeface hand;
    private LinearLayout list;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        hand = getResources().getFont(R.font.patrick_hand);
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        margins();
        list.addView(words("Notifications", 30));
        ScrollView all = new ScrollView(this);
        all.setBackgroundColor(getColor(R.color.paper));
        all.setClipToPadding(false);
        all.addView(list);
        all.setOnApplyWindowInsetsListener((v, i) -> {
            v.setPadding(i.getSystemWindowInsetLeft(), i.getSystemWindowInsetTop(), i.getSystemWindowInsetRight(), i.getSystemWindowInsetBottom());
            return i;
        });
        setContentView(all);
        new Thread(() -> {
            List<App> apps = apps();
            runOnUiThread(() -> apps.forEach(this::row));
        }, "apps").start();
    }

    /** On a wide screen a switch stays near its name. */
    private void margins() {
        int side = Room.side(this, Room.LINE);
        list.setPadding(side + dp(18), dp(14), side + dp(18), dp(26));
    }

    @Override public void onConfigurationChanged(android.content.res.Configuration c) {
        super.onConfigurationChanged(c);
        margins();
    }

    private List<App> apps() {
        PackageManager m = getPackageManager();
        Map<String, App> found = new HashMap<>();
        for (var a : m.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)) {
            String name = a.activityInfo.packageName;
            if (!name.equals(getPackageName()) && !OldWay.its(name) && !found.containsKey(name) && !hidden(this, name)) found.put(name, new App(name, label(this, name), a.loadIcon(m)));
        }
        List<App> l = new ArrayList<>(found.values());
        l.sort(Comparator.comparing((App a) -> !on(this, a.name)).thenComparing(a -> a.label.toLowerCase(Locale.ROOT)));
        return l;
    }

    private void row(App a) {
        Switch s = new Switch(this);
        s.setText(a.label);
        s.setTextSize(20);
        s.setTextColor(getColor(R.color.ink));
        s.setTypeface(hand);
        s.setGravity(Gravity.CENTER_VERTICAL);
        s.setMinHeight(dp(60));
        a.icon.setBounds(0, 0, dp(36), dp(36));
        s.setCompoundDrawablesRelative(a.icon, null, null, null);
        s.setCompoundDrawablePadding(dp(14));
        s.setChecked(on(this, a.name));
        s.setOnCheckedChangeListener((v, is) -> {
            if (is) notes(this).edit().putBoolean(a.name, true).apply();
            else notes(this).edit().remove(a.name).apply();
        });
        list.addView(s, new LinearLayout.LayoutParams(-1, -2));
    }

    private TextView words(String s, int size) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(getColor(R.color.ink));
        t.setTypeface(hand);
        t.setAccessibilityHeading(true);
        return t;
    }

    private int dp(float v) { return Math.round(v * getResources().getDisplayMetrics().density); }
}
