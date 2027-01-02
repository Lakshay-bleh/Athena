package in.grabthrow.helper;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.SystemClock;
import android.provider.Settings;
import android.service.quicksettings.TileService;
import android.util.Log;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONException;

/**
 * Athena rests while you pay. Payment apps don't open while another app may read the screen, and they are right: so Athena gives that up, really and
 * completely, and takes it back when the screen goes dark or when you ask for it. Files and links go on arriving meanwhile.
 * Taking it back by itself needs the permission that the laptop gives once, with "Allow the phone's screen". Without it, a switch in the settings is yours to press.
 */
public final class Rest extends TileService {
    static final int NOTE = 7301;
    private static final Pattern MONEY = Pattern.compile("(?i).*(\\bbank(ing)?\\b|\\bpay\\b|\\bpayments?\\b|\\bwallet\\b|\\bupi\\b).*");
    private static String front = "", left = "";   // the app in front, and the one that was told "not now"

    // when

    private static SharedPreferences notes(Context c) { return c.getSharedPreferences("rest", MODE_PRIVATE); }

    static boolean resting(Context c) { return Grabber.on == null && notes(c).getBoolean("on", false); }

    /** Whether it does this by itself when a payment app opens. */
    static boolean wanted(Context c) { return notes(c).getBoolean("wanted", true); }

    static void want(Context c, boolean yes) { notes(c).edit().putBoolean("wanted", yes).apply(); }

    /** Whether it can switch itself on again. */
    static boolean can(Context c) { return c.checkSelfPermission(Manifest.permission.WRITE_SECURE_SETTINGS) == PackageManager.PERMISSION_GRANTED; }

    /** known: what the list of apps says; a bank that isn't in it is known by its name. */
    static boolean money(boolean known, String label) { return known || label != null && MONEY.matcher(label).matches(); }

    /** Another app has come to the front. */
    static void seen(Grabber g, String app, String label) {
        if (app.equals(front)) return;
        front = app;
        if (!wanted(g) || Between.on != null || Catch.busy()) return;
        if (!money(listed(g).contains(app), label)) { left = ""; return; }
        if (can(g)) { begin(g); return; }
        if (app.equals(left)) return;
        Map<String, Runnable> rows = new LinkedHashMap<>();
        rows.put("Switch Athena off to pay", () -> begin(g));
        rows.put("Not now", () -> left = app);
        rows.put("Never ask", () -> want(g, false));
        Choose.ask(g, label + " may refuse while Athena is on", rows, () -> left = app, 12);
    }

    private static Set<String> listed;

    /** Read once: every change of apps asks. */
    private static synchronized Set<String> listed(Context c) {
        if (listed != null) return listed;
        Set<String> l = new HashSet<>();
        try (java.io.InputStream in = c.getAssets().open("apps.json")) {
            JSONArray all = new JSONArray(new String(in.readAllBytes(), StandardCharsets.UTF_8));
            for (int i = 0; i < all.length(); i++) {
                if (!all.getJSONObject(i).optBoolean("rest")) continue;
                JSONArray ids = all.getJSONObject(i).getJSONArray("android");
                for (int k = 0; k < ids.length(); k++) l.add(ids.getString(k));
            }
        } catch (IOException | JSONException e) {
            Log.w(Catch.TAG, "rest", e);
        }
        return listed = l;
    }

    // off and on

    static void begin(Context from) {
        Context c = from.getApplicationContext();
        Grabber g = Grabber.on;
        if (g == null) return;
        boolean wifi = can(c) && Settings.Global.getInt(c.getContentResolver(), "adb_wifi_enabled", 0) == 1;
        notes(c).edit().putBoolean("on", true).putBoolean("wireless", wifi).apply();
        if (wifi) Settings.Global.putInt(c.getContentResolver(), "adb_wifi_enabled", 0);   // some of them don't like that either
        g.disableSelf();
        Log.i(Catch.TAG, "rests");
        note(c);
        Start.say(c, "Athena rests while you pay. If the app still complains, open it once more.");
    }

    /** False when only you can do it, in the settings. */
    static boolean end(Context from) {
        Context c = from.getApplicationContext();
        if (!resting(c)) return true;
        if (!can(c)) return false;
        String me = new ComponentName(c, Grabber.class).flattenToString();
        var r = c.getContentResolver();
        Settings.Secure.putString(r, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES, with(Settings.Secure.getString(r, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES), me));
        Settings.Secure.putInt(r, Settings.Secure.ACCESSIBILITY_ENABLED, 1);
        if (notes(c).getBoolean("wireless", false)) Settings.Global.putInt(r, "adb_wifi_enabled", 1);
        Log.i(Catch.TAG, "wakes");
        return true;
    }

    /** The others that are switched on stay as they are. */
    static String with(String others, String me) {
        List<String> all = new ArrayList<>(others == null || others.isBlank() ? List.of() : Arrays.asList(others.split(":")));
        if (!all.contains(me)) all.add(me);
        return String.join(":", all);
    }

    /** It is back, whoever switched it on. */
    static void over(Context c) {
        front = "";
        notes(c).edit().putBoolean("on", false).apply();
        c.getSystemService(NotificationManager.class).cancel(NOTE);
    }

    /** Wakes it and waits until it is there. Not on the main thread. */
    static boolean woken(Context c) {
        if (Grabber.on != null) return true;
        if (!resting(c) || !end(c)) return false;
        for (int i = 0; i < 60 && Grabber.on == null; i++) SystemClock.sleep(50);
        return Grabber.on != null;
    }

    // what you see of it

    private static void note(Context c) {
        NotificationManager m = c.getSystemService(NotificationManager.class);
        if (!m.areNotificationsEnabled()) return;
        m.createNotificationChannel(new NotificationChannel("rest", "Resting while you pay", NotificationManager.IMPORTANCE_LOW));
        Intent go = can(c) ? new Intent(c, Wake.class) : null;
        PendingIntent tap = go != null ? PendingIntent.getBroadcast(c, NOTE, go, PendingIntent.FLAG_IMMUTABLE)
            : PendingIntent.getActivity(c, NOTE, new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE);
        m.notify(NOTE, new Notification.Builder(c, "rest").setSmallIcon(R.drawable.throwing).setContentTitle("Athena rests while you pay")
            .setContentText(can(c) ? "Tap when you are done. It also wakes when the screen goes dark." : "When you are done, tap and switch Athena on").setContentIntent(tap).setOngoing(true).build());
    }

    public static final class Wake extends BroadcastReceiver {
        @Override public void onReceive(Context c, Intent i) { end(c); }
    }

    /** The screen went dark: nobody is paying now. Opener listens for it, because it is there while this rests. */
    static final class Dark extends BroadcastReceiver {
        @Override public void onReceive(Context c, Intent i) { end(c); }
    }

    @Override public void onStartListening() {
        android.service.quicksettings.Tile t = getQsTile();
        if (t == null) return;
        t.setState(Grabber.on == null ? android.service.quicksettings.Tile.STATE_ACTIVE : android.service.quicksettings.Tile.STATE_INACTIVE);
        t.updateTile();
    }

    @Override public void onClick() {
        if (Grabber.on != null) begin(this);
        else if (!end(this)) Start.say(this, "Switch Athena on under Accessibility.");
        new android.os.Handler(getMainLooper()).postDelayed(this::onStartListening, 700);
    }
}
