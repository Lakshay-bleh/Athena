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
    static final class What { Bitmap shot; int window = -1; boolean secret, read, mini; JSONObject said = new JSONObject(); MediaController media; private boolean paused;
        /** Without a picture of the screen, the card shows only the app's icon. A private screen (a sign-in, a bank) sends nothing it says, just which app it is. */
        void plain(Context c, int wide, int tall) {
            String app = said.optString("app"), own = said.optString("label");
            if (secret) try { said = new JSONObject().put("app", app).put("label", own).put("private", true); } catch (JSONException e) { said = new JSONObject(); }
            shot = Bitmap.createBitmap(wide, tall, Bitmap.Config.ARGB_8888); Canvas on = new Canvas(shot); on.drawColor(0xFFF1EEE6); int s = Math.min(wide, tall) / 3, x = (wide - s) / 2, y = (tall - s) / 2;
            try { var i = c.getPackageManager().getApplicationIcon(app); i.setBounds(x, y - s / 6, x + s, y + s - s / 6); i.draw(on); } catch (Exception e) { /* only its name */ }
            Paint p = new Paint(Paint.ANTI_ALIAS_FLAG); p.setColor(0xFF23211D); p.setTextAlign(Paint.Align.CENTER); p.setTextSize(s / 5f); on.drawText(own, wide / 2f, y + s + s / 5f, p);
        }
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
        boolean[] pic = {Build.VERSION.SDK_INT < 30}; Runnable both = () -> { if (w.read && pic[0]) once.run(); }; ui.postDelayed(once, 500);
        ui.postDelayed(() -> { pic[0] = true; both.run(); }, 60);   // the picture of the screen is asked for first; what starts next is see-through and still empty
        new Thread(() -> {   // an app that is still starting answers late, or not at all the first time
            JSONObject said = new JSONObject(); int[] window = {-1}; long end = SystemClock.uptimeMillis() + 450;
            do { try { if (!g.read(said, window).isEmpty()) break; Thread.sleep(50); } catch (Exception e) { Log.w(Catch.TAG, "read", e); break; } } while (SystemClock.uptimeMillis() < end);
            ui.post(() -> { try { for (var k = said.keys(); k.hasNext(); ) { String n = k.next(); w.said.put(n, said.get(n)); } } catch (JSONException e) { /* cannot be */ }
                w.window = window[0]; w.mini = said.optBoolean("mini"); media(c, w, said.optString("app")); w.read = true; if (w.mini && on == g && Build.VERSION.SDK_INT >= 34) { w.shot = null; pic[0] = false; g.shoot(w, () -> { pic[0] = true; both.run(); }, 1); } else both.run(); });
        }, "look").start();
        if (Build.VERSION.SDK_INT >= 30) g.shoot(w, () -> { pic[0] = true; both.run(); }, 0);
    }
    /** Android can lose its line to this service, for example in the middle of an update. Then not a single window is known. */
    static boolean asleep() { Grabber g = on; try { return g == null || g.getWindows().isEmpty(); } catch (RuntimeException e) { return true; } }
    /** The app in front. Our own see-through screen, the keyboard and the bars don't count. */
    private AccessibilityNodeInfo front() {
        AccessibilityNodeInfo r = getRootInActiveWindow(); AccessibilityWindowInfo best = null, small = null;
        for (AccessibilityWindowInfo i : getWindows()) if (i.isInPictureInPictureMode() && theirs(i.getRoot())) small = i;
        if (small != null && (!theirs(r) || home(r) || r.getWindowId() == small.getId())) return small.getRoot();   // a video or call in a mini window over the home screen: that is what is meant
        if (theirs(r)) return r;
        for (AccessibilityWindowInfo i : getWindows()) if (!i.isInPictureInPictureMode() && i.getType() == AccessibilityWindowInfo.TYPE_APPLICATION && theirs(i.getRoot()) && (best == null || i.getLayer() > best.getLayer())) best = i;
        return best == null ? null : best.getRoot();
    }
    private boolean home(AccessibilityNodeInfo r) { var h = getPackageManager().resolveActivity(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), 0); return h != null && h.activityInfo.packageName.contentEquals(r.getPackageName()); }
    private static final java.util.regex.Pattern MEETING = java.util.regex.Pattern.compile("(?<![\\w-])[a-z]{3}-[a-z]{4}-[a-z]{3}(?![\\w-])");
    private static final Set<String> MEET = Set.of("com.google.android.apps.tachyon", "com.google.android.apps.meetings");
    private static void meeting(JSONObject said, CharSequence t) throws JSONException { if (t == null || said.has("meeting")) return; var m = MEETING.matcher(t); if (m.find()) said.put("meeting", m.group()); }
    private boolean theirs(AccessibilityNodeInfo r) { return r != null && r.getPackageName() != null && !getPackageName().contentEquals(r.getPackageName()); }
    /** Some phones answer with a black picture where a screen is private. */
    private static boolean black(Bitmap b) {
        Bitmap s = Bitmap.createScaledBitmap(b.copy(Bitmap.Config.ARGB_8888, false), 24, 48, true); for (int y = 4; y < 44; y++) for (int x = 0; x < 24; x++) if ((s.getPixel(x, y) & 0xFFFFFF) != 0) return false; return true;
    }
    /** The phone sometimes refuses the picture when it is busy, and allows only three a second, so it asks again. What covers the screen meanwhile is see-through. */
    private void shoot(What w, Runnable once, int turn) {
        Handler ui = new Handler(Looper.getMainLooper()); Runnable again = () -> { once.run(); if (turn < 5) ui.postDelayed(() -> { if (seen == w && w.shot == null && on == this) shoot(w, once, turn + 1); }, 350); };
        TakeScreenshotCallback got = new TakeScreenshotCallback() {
            @Override public void onSuccess(ScreenshotResult r) { try (var b = r.getHardwareBuffer()) { if (turn == 0 && w.mini) return; w.shot = Bitmap.wrapHardwareBuffer(b, r.getColorSpace()); } catch (Exception e) { Log.w(Catch.TAG, "shot", e); } if (w.shot != null && black(w.shot)) { w.shot = null; w.secret = true; once.run(); return; } if (w.shot == null) again.run(); else once.run(); }
            @Override public void onFailure(int code) { Log.w(Catch.TAG, "no picture " + code + ", try " + turn); if (code == 6) { w.secret = true; once.run(); } else again.run(); }   // 6: this window is private
        };
        try { if (turn % 2 == 1 && Build.VERSION.SDK_INT >= 34 && w.window >= 0) takeScreenshotOfWindow(w.window, getMainExecutor(), got);   // the other way: only the app's own window
            else takeScreenshot(Display.DEFAULT_DISPLAY, getMainExecutor(), got); } catch (RuntimeException e) { Log.w(Catch.TAG, "shot", e); again.run(); }
    }

    private static final Set<String> ADDRESS = Set.of("url_bar", "location_bar_edit_text", "mozac_browser_toolbar_url_view", "ADDRESSBAR_URL_VIEW", "url_field", "addressbarEdit", "omnibarTextInput", "url_bar_title");
    private static final Set<String> SUBJECT = Set.of("subject_and_folder_view", "conversation_subject", "subject");
    private String read(JSONObject said, int[] window) throws JSONException {
        AccessibilityNodeInfo root = front(); if (root == null) return "";
        String app = root.getPackageName().toString(); said.put("app", app); window[0] = root.getWindowId();
        for (AccessibilityWindowInfo i : getWindows()) if (i.getId() == root.getWindowId()) { if (i.getTitle() != null) said.put("window", i.getTitle().toString()); if (i.isInPictureInPictureMode()) said.put("mini", true); }
        if (home(root)) said.put("home", true);
        boolean meet = MEET.contains(app); if (meet) Opener.call(app, said, t -> meeting(said, t));
        ArrayDeque<AccessibilityNodeInfo> line = new ArrayDeque<>(); line.add(root);
        for (AccessibilityWindowInfo i : getWindows()) { AccessibilityNodeInfo o = i.getRoot(); if (o != null && app.contentEquals(o.getPackageName() == null ? "" : o.getPackageName()) && !o.equals(root)) line.add(o); }   // a pop-up must not hide the page behind it
        int n = 0; long end = SystemClock.uptimeMillis() + 250;
        while (!line.isEmpty() && n++ < 1500 && SystemClock.uptimeMillis() < end) {
            AccessibilityNodeInfo o = line.poll(); if (o.isPassword()) continue;
            String id = o.getViewIdResourceName(); CharSequence t = o.getText() != null ? o.getText() : o.getContentDescription();
            if (meet) { meeting(said, o.getText()); meeting(said, o.getContentDescription()); }
            if (id != null && t != null && t.length() > 0) { id = id.substring(id.lastIndexOf('/') + 1);
                if (ADDRESS.contains(id) && !said.has("url") && t.toString().matches("(?i)(https?://)?[\\w-]+(\\.[\\w-]+)+(:\\d+)?([/?#]\\S*)?")) said.put("url", t.toString());
                if (SUBJECT.contains(id) && !said.has("subject")) said.put("subject", t.toString().replaceAll("\\s+(Inbox|External)\\s*$", "").trim()); }
            for (int i = 0; i < o.getChildCount(); i++) { AccessibilityNodeInfo k = o.getChild(i); if (k != null && k.isVisibleToUser()) line.add(k); }
        }
        String title = said.optString("window"), own = label(app); said.put("label", own); if (!title.isEmpty() && !title.equals(own)) said.put("name", title);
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
