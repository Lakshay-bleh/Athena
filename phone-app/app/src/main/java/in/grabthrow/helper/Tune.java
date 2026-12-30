package in.grabthrow.helper;

import android.content.ComponentName;
import android.content.Context;
import android.media.MediaMetadata;
import android.media.session.MediaController;
import android.media.session.MediaSessionManager;
import android.media.session.PlaybackState;
import android.os.SystemClock;
import android.util.Log;
import org.json.JSONObject;

/** Lets the song or film that was thrown go on at its second. Most apps have no address for a time, so this waits until that very title plays and moves it once. Nothing else is ever touched. */
final class Tune {
    private static final long PATIENCE = 90_000;   // some apps start only when somebody presses play
    private static final int NEAR = 3;
    private static volatile int turn;

    static void follow(Context c, JSONObject item) {
        int mine = ++turn, at = item.optInt("at");
        String song = item.optString("song");
        if (at <= Spot.EARLY || song.isEmpty()) return;
        Thread t = new Thread(() -> {
            long end = SystemClock.uptimeMillis() + PATIENCE;
            while (mine == turn && SystemClock.uptimeMillis() < end) {
                SystemClock.sleep(400);
                try {
                    if (moved(c, song, item.optLong("long"), at)) return;
                } catch (RuntimeException e) {   // no access to what plays, or the player just ended
                    Log.w(Catch.TAG, "tune " + e.getClass().getSimpleName());
                }
            }
        }, "tune");
        t.setDaemon(true);
        t.start();
    }

    private static boolean moved(Context c, String song, long lasts, int at) {
        for (MediaController m : c.getSystemService(MediaSessionManager.class).getActiveSessions(new ComponentName(c, Opener.class))) {
            MediaMetadata d = m.getMetadata();
            PlaybackState s = m.getPlaybackState();
            if (d == null || s == null || s.getState() != PlaybackState.STATE_PLAYING) continue;
            CharSequence title = d.getText(MediaMetadata.METADATA_KEY_TITLE);
            if (title == null || !Spot.same(song, title.toString(), lasts, d.getLong(MediaMetadata.METADATA_KEY_DURATION) / 1000)) continue;
            if (Math.abs(position(s) / 1000 - at) > NEAR) m.getTransportControls().seekTo(at * 1000L);
            return true;
        }
        return false;
    }

    /** Players tell their place only now and then; since then it went on. */
    static long position(PlaybackState s) {
        return s.getPosition() + (s.getState() == PlaybackState.STATE_PLAYING ? (long) ((SystemClock.elapsedRealtime() - s.getLastPositionUpdateTime()) * s.getPlaybackSpeed()) : 0);
    }
}
