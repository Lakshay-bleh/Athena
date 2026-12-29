package in.grabthrow.helper;
import android.app.Notification;
import android.os.Bundle;
import android.provider.Settings;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;

/** Starts the catch screen, or opens a web link, the moment KDE Connect announces it. Every other notification is ignored. */
public class Opener extends NotificationListenerService {
    static String link(String pkg, CharSequence title) {
        if (!"org.kde.kdeconnect_tp".equals(pkg) || title == null) return null;
        String t = title.toString().trim();
        return t.length() < 1000 && t.matches("(?i)https?://\\S+") ? t : null;
    }
    private static volatile Opener on;
    @Override public void onListenerConnected() { on = this; }
    @Override public void onListenerDisconnected() { on = null; }
    interface Words { void hear(CharSequence t) throws org.json.JSONException; }
    private static final String[] LINES = {Notification.EXTRA_TITLE, Notification.EXTRA_TEXT, Notification.EXTRA_SUB_TEXT, Notification.EXTRA_BIG_TEXT};
    private static final java.util.regex.Pattern TO = java.util.regex.Pattern.compile("(?i)^(?:navigating to|heading to|directions to|destination:?|arriving at) (.{2,80})$");
    /** What this app's own notification says while a call is on or it shows the way: whether there is one, and maybe the call's code or where the way leads. */
    static void now(android.content.Context c, String app, org.json.JSONObject said, boolean meets, Words w) {
        try {
            int mode = c.getSystemService(android.media.AudioManager.class).getMode(); boolean talks = (mode == android.media.AudioManager.MODE_IN_CALL || mode == android.media.AudioManager.MODE_IN_COMMUNICATION) && c.getPackageManager().checkPermission(android.Manifest.permission.RECORD_AUDIO, app) == android.content.pm.PackageManager.PERMISSION_GRANTED;
            if (mode == android.media.AudioManager.MODE_IN_CALL && app.equals(c.getSystemService(android.telecom.TelecomManager.class).getDefaultDialerPackage())) said.put("call", true);
            if (on != null) for (StatusBarNotification n : on.getActiveNotifications()) if (app.equals(n.getPackageName())) {
                Notification m = n.getNotification(); Bundle x = m.extras; boolean lasts = n.isOngoing() || (m.flags & Notification.FLAG_FOREGROUND_SERVICE) != 0;
                if (lasts && (meets || talks && (m.category == null || Notification.CATEGORY_SERVICE.equals(m.category)) && !x.containsKey(Notification.EXTRA_MEDIA_SESSION) || Notification.CATEGORY_CALL.equals(m.category)) || String.valueOf(x.getString(Notification.EXTRA_TEMPLATE)).endsWith("$CallStyle")) { said.put("call", true); who(x, said); for (String k : LINES) w.hear(x.getCharSequence(k)); }
                if (lasts && Notification.CATEGORY_NAVIGATION.equals(m.category)) { said.put("route", true); for (String k : LINES) { CharSequence t = x.getCharSequence(k); var to = TO.matcher(t == null ? "" : t); if (to.matches()) said.put("title", to.group(1)); } }
            }
        } catch (Exception e) { android.util.Log.w(Catch.TAG, "now", e); }
    }
    /** The other person, as the app's own notification names them. */
    private static void who(Bundle x, org.json.JSONObject said) throws org.json.JSONException {
        android.app.Person p = x.getParcelable(Notification.EXTRA_CALL_PERSON); CharSequence n = p != null && p.getName() != null ? p.getName() : x.getCharSequence(Notification.EXTRA_TITLE);
        if (n != null && n.length() > 0 && n.length() < 100) said.put("caller", n.toString());
        CharSequence all = x.getCharSequence(Notification.EXTRA_TEXT); if (x.getBoolean(Notification.EXTRA_CALL_IS_VIDEO) || all != null && all.toString().toLowerCase(java.util.Locale.ROOT).contains("video")) said.put("video", true);
        if (all != null && all.toString().toLowerCase(java.util.Locale.ROOT).contains("group")) said.put("group", true);
    }
    /** Ends the running call of this app with the button on its own notification. */
    static boolean hangUp(String app) {
        try {
            if (on != null) for (StatusBarNotification n : on.getActiveNotifications()) if (app.equals(n.getPackageName())) {
                Notification m = n.getNotification(); if (!Notification.CATEGORY_CALL.equals(m.category) && !String.valueOf(m.extras.getString(Notification.EXTRA_TEMPLATE)).endsWith("$CallStyle")) continue;
                android.app.PendingIntent end = m.extras.getParcelable(Notification.EXTRA_HANG_UP_INTENT);
                if (end == null && m.actions != null) for (Notification.Action a : m.actions) if (a.title != null && a.title.toString().matches("(?i)(hang ?up|end( call)?|leave( call)?)")) end = a.actionIntent;
                if (end == null) continue;
                var how = android.app.ActivityOptions.makeBasic(); if (android.os.Build.VERSION.SDK_INT >= 34) how.setPendingIntentBackgroundActivityStartMode(android.app.ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED);
                end.send(on, 0, null, null, null, null, how.toBundle()); return true;
            }
        } catch (Exception e) { android.util.Log.w(Catch.TAG, "hang up", e); }
        return false;
    }
    /** Whether this app still has a call. */
    static boolean calling(android.content.Context c, String app) { var said = new org.json.JSONObject(); now(c, app, said, false, t -> {}); return said.optBoolean("call"); }
    static boolean is(String said) { return said.matches("GT1 \\d+\\.\\d+\\.\\d+\\.\\d+ \\d{4,5} [\\w=-]{43,44}( K)?"); }
    private static String heard = "";
    /** The laptop calls. The same call may come twice, by the direct line and by KDE Connect. Android can take "appear on top" away for a while, for example during a call; the accessibility service may start a screen all the same. */
    static void answer(android.content.Context c, String call) {
        synchronized (Opener.class) { if (call.equals(heard)) return; heard = call; }
        android.content.Context a = Grabber.on != null ? Grabber.on : c; if (Grabber.on == null && !Settings.canDrawOverlays(c)) return;
        new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> {
            if (!call.endsWith(" K")) { Warm.up(a); androidx.camera.lifecycle.ProcessCameraProvider.getInstance(a); }   // both take a moment, so they start before anything else
            Runnable go = () -> { try { Catch.start(a, call); } catch (RuntimeException e) { android.util.Log.e(Catch.TAG, "start", e); } };
            Grabber.look(a, go); new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> { if (!Catch.up(call)) go.run(); }, 1300);
        });
    }
    @Override public void onNotificationPosted(StatusBarNotification n) {
        if (!"org.kde.kdeconnect_tp".equals(n.getPackageName())) return;
        CharSequence said = n.getNotification().extras.getCharSequence(Notification.EXTRA_TEXT);
        if (said != null && is(said.toString())) {   // the laptop has grabbed something
            cancelNotification(n.getKey()); answer(this, said.toString()); return;
        }
        String url = link(n.getPackageName(), n.getNotification().extras.getCharSequence(Notification.EXTRA_TITLE));
        if (url == null || !Settings.canDrawOverlays(this)) return;
        try {
            Links.open(this, url);
            cancelNotification(n.getKey());
        } catch (RuntimeException e) { /* the notification stays, so it can still be tapped */ }
    }
}
