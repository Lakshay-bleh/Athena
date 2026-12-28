package in.grabthrow.helper;
import android.accessibilityservice.AccessibilityService;
import android.content.*;
import android.graphics.*;
import android.media.MediaMetadata;
import android.media.session.*;
import android.os.*;
import android.util.Log;
import android.view.Display;
import android.view.accessibility.*;
import java.util.*;
import org.json.*;

/** Knows what this phone is showing. It looks only when the laptop's shortcut was pressed; the picture stays in memory and is sent only if a hand grabs it. */
public class Grabber extends AccessibilityService {
    static volatile Grabber on; static volatile What seen;
    static final class What { Bitmap shot; int window = -1; final JSONObject said = new JSONObject(); MediaController media; private boolean paused;
        private boolean own() { return media != null && media.getPackageName().equals(said.optString("app")); }
        void pause() { try { if (own() && media.getPlaybackState() != null && media.getPlaybackState().getState() == PlaybackState.STATE_PLAYING) { paused = true; media.getTransportControls().pause(); } } catch (RuntimeException e) { /* it ended */ } }
        void play() { try { if (paused) media.getTransportControls().play(); paused = false; } catch (RuntimeException e) { /* it ended */ } }
    }
    @Override protected void onServiceConnected() { on = this; }
    @Override public boolean onUnbind(Intent i) { on = null; return super.onUnbind(i); }
    @Override public void onDestroy() { on = null; super.onDestroy(); }
    @Override public void onAccessibilityEvent(AccessibilityEvent e) {}
    @Override public void onInterrupt() {}

    /** Looks before our own screen covers anything, then goes on. Never waits longer than half a second. */
    static void look(Context c, Runnable then) {
        What w = seen = new What(); Handler ui = new Handler(Looper.getMainLooper()); boolean[] went = {false};
        Runnable once = () -> { if (!went[0]) { went[0] = true; then.run(); } };
        Grabber g = on; if (g == null) { media(c, w, ""); once.run(); return; }
        String app = ""; try { app = g.read(w); } catch (Exception e) { Log.w(Catch.TAG, "read", e); }
        media(c, w, app); ui.postDelayed(once, 60);   // the picture of the screen is asked for first; what starts next is see-through and still empty
        if (Build.VERSION.SDK_INT < 30) { once.run(); return; }
        g.shoot(w, once, 0);
    }
    /** The phone sometimes refuses the picture when it is busy, and allows only three a second, so it asks again. What covers the screen meanwhile is see-through. */
    private void shoot(What w, Runnable once, int turn) {
        Handler ui = new Handler(Looper.getMainLooper()); Runnable again = () -> { once.run(); if (turn < 5) ui.postDelayed(() -> { if (seen == w && w.shot == null && on == this) shoot(w, once, turn + 1); }, 350); };
        TakeScreenshotCallback got = new TakeScreenshotCallback() {
            @Override public void onSuccess(ScreenshotResult r) { try (var b = r.getHardwareBuffer()) { w.shot = Bitmap.wrapHardwareBuffer(b, r.getColorSpace()); } catch (Exception e) { Log.w(Catch.TAG, "shot", e); } if (w.shot == null) again.run(); else once.run(); }
            @Override public void onFailure(int code) { Log.w(Catch.TAG, "no picture " + code + ", try " + turn); again.run(); }
        };
        try { if (turn % 2 == 1 && Build.VERSION.SDK_INT >= 34 && w.window >= 0) takeScreenshotOfWindow(w.window, getMainExecutor(), got);   // the other way: only the app's own window
            else takeScreenshot(Display.DEFAULT_DISPLAY, getMainExecutor(), got); } catch (RuntimeException e) { Log.w(Catch.TAG, "shot", e); again.run(); }
    }

    private static final Set<String> ADDRESS = Set.of("url_bar", "location_bar_edit_text", "mozac_browser_toolbar_url_view", "ADDRESSBAR_URL_VIEW", "url_field", "addressbarEdit", "omnibarTextInput", "url_bar_title");
    private static final Set<String> SUBJECT = Set.of("subject_and_folder_view", "conversation_subject", "subject");
    private String read(What w) throws JSONException {
        AccessibilityNodeInfo root = getRootInActiveWindow(); if (root == null || root.getPackageName() == null) return "";
        String app = root.getPackageName().toString(); w.said.put("app", app); w.window = root.getWindowId();
        for (AccessibilityWindowInfo i : getWindows()) if (i.isActive() && i.getTitle() != null) w.said.put("window", i.getTitle().toString());
        ArrayDeque<AccessibilityNodeInfo> line = new ArrayDeque<>(); line.add(root);
        for (AccessibilityWindowInfo i : getWindows()) { AccessibilityNodeInfo o = i.getRoot(); if (o != null && app.contentEquals(o.getPackageName() == null ? "" : o.getPackageName()) && !o.equals(root)) line.add(o); }   // a pop-up must not hide the page behind it
        int n = 0; long end = SystemClock.uptimeMillis() + 250;
        while (!line.isEmpty() && n++ < 1500 && SystemClock.uptimeMillis() < end) {
            AccessibilityNodeInfo o = line.poll(); if (o.isPassword()) continue;
            String id = o.getViewIdResourceName(); CharSequence t = o.getText() != null ? o.getText() : o.getContentDescription();
            if (id != null && t != null && t.length() > 0) { id = id.substring(id.lastIndexOf('/') + 1);
                if (ADDRESS.contains(id) && !w.said.has("url") && t.toString().matches("(?i)(https?://)?[\\w-]+(\\.[\\w-]+)+(:\\d+)?([/?#]\\S*)?")) w.said.put("url", t.toString());
                if (SUBJECT.contains(id) && !w.said.has("subject")) w.said.put("subject", t.toString().replaceAll("\\s+(Inbox|External)\\s*$", "").trim()); }
            for (int i = 0; i < o.getChildCount(); i++) { AccessibilityNodeInfo k = o.getChild(i); if (k != null && k.isVisibleToUser()) line.add(k); }
        }
        String title = w.said.optString("window"), own = label(app); w.said.put("label", own); if (!title.isEmpty() && !title.equals(own)) w.said.put("name", title);
        return app;
    }
    private String label(String app) { try { return getPackageManager().getApplicationLabel(getPackageManager().getApplicationInfo(app, 0)).toString(); } catch (Exception e) { return ""; } }

    /** What is playing: title, channel and the moment. */
    private static void media(Context c, What w, String app) {
        try {
            MediaController best = null;
            for (MediaController m : c.getSystemService(MediaSessionManager.class).getActiveSessions(new ComponentName(c, Opener.class)))
                if (m.getMetadata() != null && (best == null || m.getPackageName().equals(app))) best = m;
            if (best == null) return;
            if (app.isEmpty()) w.said.put("app", best.getPackageName());
            MediaMetadata d = best.getMetadata(); PlaybackState s = best.getPlaybackState(); JSONObject j = new JSONObject().put("app", best.getPackageName());
            put(j, "title", d, MediaMetadata.METADATA_KEY_TITLE); put(j, "artist", d, MediaMetadata.METADATA_KEY_ARTIST); put(j, "id", d, MediaMetadata.METADATA_KEY_MEDIA_ID); put(j, "uri", d, MediaMetadata.METADATA_KEY_MEDIA_URI);
            if (s != null) j.put("at", s.getPosition() + (s.getState() == PlaybackState.STATE_PLAYING ? (long) ((SystemClock.elapsedRealtime() - s.getLastPositionUpdateTime()) * s.getPlaybackSpeed()) : 0));
            w.said.put("media", j); w.media = best;
        } catch (Exception e) { Log.w(Catch.TAG, "media", e); }
    }
    private static void put(JSONObject j, String k, MediaMetadata d, String key) throws JSONException { CharSequence v = d.getText(key); if (v != null) j.put(k, v.toString()); }

    /** It is open on the laptop now, so here it stops and goes away. */
    static void left() {
        What w = seen; seen = null;
        if (w != null) w.pause();
        if (on != null) on.performGlobalAction(GLOBAL_ACTION_HOME);
    }
}
