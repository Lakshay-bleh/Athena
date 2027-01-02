package in.grabthrow.helper;

import android.Manifest;
import android.app.NotificationManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.SystemClock;
import android.provider.Settings;
import android.service.notification.NotificationListenerService;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** This phone looks after itself: what has fallen asleep is started again, and what only you can switch on is named. */
final class Care {
    /** Not on the main thread. Each thing is {state, text}, as in heal.py on the laptop. */
    static JSONArray look(Context c) throws JSONException {
        JSONArray all = new JSONArray();
        ComponentName ears = new ComponentName(c, Opener.class);
        if (!c.getSystemService(NotificationManager.class).isNotificationListenerAccessGranted(ears)) {
            add(all, "you", "In Athena on your phone, switch on \"Hear your notifications\"");
        } else if (Opener.on == null) {
            NotificationListenerService.requestRebind(ears);
            for (int n = 0; n < 30 && Opener.on == null; n++) SystemClock.sleep(100);
            if (Opener.on != null) add(all, "fixed", "Your phone hears the laptop again");
            else add(all, "you", "Switch \"Hear your notifications\" off and on again in Athena on your phone");
        }

        String on = Settings.Secure.getString(c.getContentResolver(), Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
        if (Rest.resting(c)) {
            add(all, "ok", "Athena rests on your phone while you pay");
        } else if (Grabber.on == null) {
            boolean asleep = on != null && on.contains(c.getPackageName() + "/");
            add(all, "you", asleep ? "Switch Athena off and on again under Accessibility on your phone" : "Switch Athena on under Accessibility on your phone");
        } else if (Line.port() == 0) {
            Line.start(c);
            if (Line.port() != 0) add(all, "fixed", "Your phone listens for the laptop again");
        }

        if (c.checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) add(all, "you", "Let Athena on your phone use the camera");
        if (!Settings.canDrawOverlays(c)) add(all, "you", "In Athena on your phone, switch on \"Float on top\"");
        if (Build.VERSION.SDK_INT >= 30 && !Shown.may()) add(all, "you", "In Athena on your phone, switch on \"Find the PDF you're reading\"");
        String wish = Headset.wish(c);
        if (wish != null) add(all, "you", wish);
        Setup.check(c, all);
        if (all.length() == 0) add(all, "ok", "Your phone is ready");
        return all;
    }

    /** Switches Wireless debugging on, because the laptop is about to close a thrown app here. You allowed it once; Android switches it off after every restart.
     *  Never in a plain check: Android shows a message each time, and that can interrupt what plays. */
    static boolean straight(Context c) {
        if (c.checkSelfPermission(Manifest.permission.WRITE_SECURE_SETTINGS) != PackageManager.PERMISSION_GRANTED) return false;
        if (Settings.Global.getInt(c.getContentResolver(), "adb_wifi_enabled", 0) == 1) return true;
        Settings.Global.putInt(c.getContentResolver(), "adb_wifi_enabled", 1);
        SystemClock.sleep(600);
        return Settings.Global.getInt(c.getContentResolver(), "adb_wifi_enabled", 0) == 1;
    }

    private static void add(JSONArray all, String state, String text) throws JSONException {
        all.put(new JSONObject().put("state", state).put("text", text));
    }
}
