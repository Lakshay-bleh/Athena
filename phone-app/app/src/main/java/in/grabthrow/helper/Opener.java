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
    static volatile Opener on;
    @Override public void onListenerConnected() { on = this; }
    @Override public void onListenerDisconnected() { on = null; }
    interface Words { void hear(CharSequence t) throws org.json.JSONException; }
    private static final String[] LINES = {Notification.EXTRA_TITLE, Notification.EXTRA_TEXT, Notification.EXTRA_SUB_TEXT, Notification.EXTRA_BIG_TEXT};
    private static final java.util.regex.Pattern TO = java.util.regex.Pattern.compile("(?i)^(?:navigating to|heading to|directions to|destination:?|arriving at) (.{2,80})$");
    /** What this app's own notification says while a call is on or it shows the way: whether there is one, and maybe the call's code or where the way leads. */
    static void now(android.content.Context c, String app, org.json.JSONObject said, boolean meets, Words w) {
        try {
            int mode = c.getSystemService(android.media.AudioManager.class).getMode(); boolean talks = (mode == android.media.AudioManager.MODE_IN_CALL || mode == android.media.AudioManager.MODE_IN_COMMUNICATION) && c.getPackageManager().checkPermission(android.Manifest.permission.RECORD_AUDIO, app) == android.content.pm.PackageManager.PERMISSION_GRANTED;
            if (mode == android.media.AudioManager.MODE_IN_CALL && app.equals(c.getSystemService(android.telecom.TelecomManager.class).getDefaultDialerPackage())) said.put("call", true).put("sim", true);
            if (on != null) for (StatusBarNotification n : on.getActiveNotifications()) if (app.equals(n.getPackageName())) {
                Notification m = n.getNotification(); Bundle x = m.extras; boolean lasts = n.isOngoing() || (m.flags & Notification.FLAG_FOREGROUND_SERVICE) != 0;
                if (lasts && (meets || talks && (m.category == null || Notification.CATEGORY_SERVICE.equals(m.category)) && !x.containsKey(Notification.EXTRA_MEDIA_SESSION) || Notification.CATEGORY_CALL.equals(m.category)) || String.valueOf(x.getString(Notification.EXTRA_TEMPLATE)).endsWith("$CallStyle")) { said.put("call", true); for (String k : LINES) w.hear(x.getCharSequence(k)); }
                if (lasts && Notification.CATEGORY_NAVIGATION.equals(m.category)) { said.put("route", true); for (String k : LINES) { CharSequence t = x.getCharSequence(k); var to = TO.matcher(t == null ? "" : t); if (to.matches()) said.put("title", to.group(1)); } }
            }
        } catch (Exception e) { android.util.Log.w(Catch.TAG, "now", e); }
    }
    /** A call that has shrunk into a small window can't move as it is: its own notification opens the whole screen again. */
    static void front(String app, android.content.Context c) {
        if (Grabber.on == null || !Grabber.on.small(app)) return;
        try {
            if (on != null) for (StatusBarNotification n : on.getActiveNotifications()) if (app.equals(n.getPackageName()) && n.getNotification().contentIntent != null && (n.isOngoing() || Notification.CATEGORY_CALL.equals(n.getNotification().category))) {
                var how = android.app.ActivityOptions.makeBasic(); if (android.os.Build.VERSION.SDK_INT >= 34) how.setPendingIntentBackgroundActivityStartMode(android.app.ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED);
                n.getNotification().contentIntent.send(on, 0, null, null, null, null, how.toBundle()); return;
            }
        } catch (Exception e) { android.util.Log.w(Catch.TAG, "front", e); }
    }
    static boolean is(String said) { return said.matches("GT1 \\d+\\.\\d+\\.\\d+\\.\\d+ \\d{4,5} [\\w=-]{43,44}( K)?"); }
    private static String heard = "";
    /** The laptop calls. The same call may come twice, by the direct line and by KDE Connect. Android can take "appear on top" away for a while, for example during a call; the accessibility service may start a screen all the same. */
    static void answer(android.content.Context c, String call) {
        synchronized (Opener.class) { if (call.equals(heard)) return; heard = call; }
        android.content.Context a = Grabber.on != null ? Grabber.on : c; if (Grabber.on == null && !Settings.canDrawOverlays(c)) return;
        new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> {
            if (!call.endsWith(" K") && !call.endsWith(" Q")) { Warm.up(a); androidx.camera.lifecycle.ProcessCameraProvider.getInstance(a); }   // both take a moment, so they start before anything else
            Runnable go = () -> { try { Catch.start(a, call); } catch (RuntimeException e) { android.util.Log.e(Catch.TAG, "start", e); } };
            Grabber.look(a, go); new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> { if (!Catch.up(call)) go.run(); }, 1300);
        });
    }
    @Override public void onNotificationRemoved(StatusBarNotification n) { News.gone(this, n); }
    @Override public void onNotificationPosted(StatusBarNotification n) {
        if (!"org.kde.kdeconnect_tp".equals(n.getPackageName())) { News.posted(this, n); return; }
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
