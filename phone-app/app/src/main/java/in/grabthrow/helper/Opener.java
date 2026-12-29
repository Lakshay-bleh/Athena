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
    /** What this app's own notification says while a call is on: whether there is one, and maybe its code. */
    static void call(String app, org.json.JSONObject said, Words w) {
        try { if (on != null) for (StatusBarNotification n : on.getActiveNotifications()) if (app.equals(n.getPackageName()) && n.isOngoing()) {
            said.put("call", true); Bundle x = n.getNotification().extras; for (String k : new String[]{Notification.EXTRA_TITLE, Notification.EXTRA_TEXT, Notification.EXTRA_SUB_TEXT, Notification.EXTRA_BIG_TEXT}) w.hear(x.getCharSequence(k)); }
        } catch (Exception e) { android.util.Log.w(Catch.TAG, "call", e); }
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
