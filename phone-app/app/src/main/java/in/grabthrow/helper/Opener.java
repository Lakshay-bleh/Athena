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
                if (lasts && (meets || talks && (m.category == null || Notification.CATEGORY_SERVICE.equals(m.category)) && !x.containsKey(Notification.EXTRA_MEDIA_SESSION) || Notification.CATEGORY_CALL.equals(m.category)) || String.valueOf(x.getString(Notification.EXTRA_TEMPLATE)).endsWith("$CallStyle")) { said.put("call", true); for (String k : LINES) w.hear(x.getCharSequence(k)); }
                if (lasts && Notification.CATEGORY_NAVIGATION.equals(m.category)) { said.put("route", true); for (String k : LINES) { CharSequence t = x.getCharSequence(k); var to = TO.matcher(t == null ? "" : t); if (to.matches()) said.put("title", to.group(1)); } }
            }
        } catch (Exception e) { android.util.Log.w(Catch.TAG, "now", e); }
    }
    @Override public void onNotificationPosted(StatusBarNotification n) {
        if (!"org.kde.kdeconnect_tp".equals(n.getPackageName())) return;
        CharSequence said = n.getNotification().extras.getCharSequence(Notification.EXTRA_TEXT);
        if (said != null && said.toString().matches("GT1 \\d+\\.\\d+\\.\\d+\\.\\d+ \\d{4,5} [\\w=-]{43,44}( K)?") && Settings.canDrawOverlays(this)) {   // the laptop has grabbed something
            cancelNotification(n.getKey());
            String call = said.toString();
            if (!call.endsWith(" K")) { Warm.up(this); androidx.camera.lifecycle.ProcessCameraProvider.getInstance(this); }   // both take a moment, so they start before anything else
            Grabber.look(this, () -> { try { Catch.start(this, call); } catch (RuntimeException e) { android.util.Log.e(Catch.TAG, "start", e); } });
            return;
        }
        String url = link(n.getPackageName(), n.getNotification().extras.getCharSequence(Notification.EXTRA_TITLE));
        if (url == null || !Settings.canDrawOverlays(this)) return;
        try {
            Links.open(this, url);
            cancelNotification(n.getKey());
        } catch (RuntimeException e) { /* the notification stays, so it can still be tapped */ }
    }
}
