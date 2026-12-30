package in.grabthrow.helper;

import android.content.ComponentName;
import android.content.Context;
import android.media.MediaMetadata;
import android.media.session.*;
import android.os.BatteryManager;
import android.os.SystemClock;
import java.util.List;
import org.json.JSONException;
import org.json.JSONObject;

/** The battery and the music of this phone, for the laptop's window. A button of the music is pressed only when somebody pressed it there; asking how it stands presses nothing. */
final class Playing {
    private Playing() { }

    static JSONObject battery(Context c) throws JSONException {
        BatteryManager b = c.getSystemService(BatteryManager.class);
        return new JSONObject().put("t", "battery").put("percent", b.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)).put("charging", b.isCharging());
    }

    static JSONObject media(Context c, String press) throws JSONException {
        JSONObject said = new JSONObject().put("t", "media");
        MediaController m;
        try { m = front(c); } catch (SecurityException e) { return said.put("why", "Switch on “Hear your notifications” in Athena on the phone first."); }
        if (m == null) return press.equals("look") ? said : said.put("why", "Nothing plays on the phone.");
        if (!press.equals("look")) {
            MediaController.TransportControls t = m.getTransportControls();
            switch (press) {
                case "play" -> { if (plays(m)) t.pause(); else t.play(); }
                case "next" -> t.skipToNext();
                case "previous" -> t.skipToPrevious();
                default -> { return said.put("why", "Update Athena on the phone."); }
            }
            SystemClock.sleep(400);   // the player needs a moment until it says how it stands now
        }
        MediaMetadata d = m.getMetadata();
        String title = d == null || d.getDescription().getTitle() == null ? "" : d.getDescription().getTitle().toString();
        return said.put("app", Recent.called(c, m.getPackageName(), "A player")).put("title", title.substring(0, Math.min(120, title.length()))).put("playing", plays(m));
    }

    /** What plays now, else what played last. */
    private static MediaController front(Context c) {
        List<MediaController> all = c.getSystemService(MediaSessionManager.class).getActiveSessions(new ComponentName(c, Opener.class));
        MediaController first = null;
        for (MediaController m : all) {
            if (OldWay.its(m.getPackageName())) continue;   // it lists the laptop's own players here
            if (plays(m)) return m;
            if (first == null) first = m;
        }
        return first;
    }

    private static boolean plays(MediaController m) { return m.getPlaybackState() != null && m.getPlaybackState().getState() == PlaybackState.STATE_PLAYING; }
}
