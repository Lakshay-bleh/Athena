package in.grabthrow.helper;
import android.accessibilityservice.AccessibilityService;
import android.content.*;
import android.content.pm.*;
import android.graphics.*;
import android.media.MediaMetadata;
import android.media.session.*;
import android.os.*;
import android.util.Log;
import android.view.Display;
import android.view.accessibility.*;
import java.util.*;
import java.util.regex.*;
import org.json.*;

/** Knows what this phone is showing. It looks only when the laptop's shortcut was pressed; the picture stays in memory and is sent only if a hand grabs it. */
public class Grabber extends AccessibilityService {
    static volatile Grabber on; static volatile What seen;
    static final class What { Bitmap shot; int window = -1; boolean secret, read, mini, whole, paper; long copied; volatile boolean lifted; Rect at; volatile Shown file; volatile Several many; volatile Thread search; JSONObject said = new JSONObject(); MediaController media; private boolean paused;
        /** Without a picture of the screen, the card shows only the app's icon. A private screen (a sign-in, a bank) sends nothing it says, just which app it is. */
        void plain(Context c, int wide, int tall) {
            String app = said.optString("app"), own = said.optString("label");
            String[] real = secret && !app.isEmpty() ? hidden(app) : null; if (real != null) { app = real[0]; own = real[1]; }
            if (secret) try { said = new JSONObject().put("app", app).put("label", own).put("private", true); } catch (JSONException e) { said = new JSONObject(); }
            shot = Bitmap.createBitmap(wide, tall, Bitmap.Config.ARGB_8888); Canvas on = new Canvas(shot); on.drawColor(0xFFF1EEE6); int s = Math.min(wide, tall) / 3, x = (wide - s) / 2, y = (tall - s) / 2;
            try { var i = c.getPackageManager().getApplicationIcon(app); i.setBounds(x, y - s / 6, x + s, y + s - s / 6); i.draw(on); } catch (Exception e) { /* only its name */ }
            Paint p = new Paint(Paint.ANTI_ALIAS_FLAG); p.setColor(0xFF23211D); p.setTextAlign(Paint.Align.CENTER); p.setTextSize(s / 5f); on.drawText(own, wide / 2f, y + s + s / 5f, p);
        }
        private boolean own() { return media != null && media.getPackageName().equals(said.optString("app")); }
        boolean plays() { try { return own() && media.getPlaybackState() != null && media.getPlaybackState().getState() == PlaybackState.STATE_PLAYING; } catch (RuntimeException e) { return false; } }
        void pause() { try { if (own() && media.getPlaybackState() != null && media.getPlaybackState().getState() == PlaybackState.STATE_PLAYING) { paused = true; media.getTransportControls().pause(); } } catch (RuntimeException e) { /* it ended */ } }
        void play() { try { if (paused) media.getTransportControls().play(); paused = false; } catch (RuntimeException e) { /* it ended */ } }
    }
    @Override protected void onServiceConnected() { on = this; Rest.over(this); Board.listen(this); Ring.asBefore(this); Line.start(this); Later.go(this); new Thread(() -> Links.apps(this), "list").start(); }   // read once now, so no throw waits for it
    /** Whether this app is only a small window over the others now. */
    boolean small(String app) {
        try { for (var w : getWindows()) if (w.isInPictureInPictureMode()) { var r = w.getRoot(); if (r != null && app.contentEquals(r.getPackageName())) return true; } } catch (RuntimeException e) { Log.w(Catch.TAG, "small", e); }
        return false;
    }
    @Override protected boolean onKeyEvent(android.view.KeyEvent e) { if (Ring.on()) { Ring.stop(); return true; } Start.key(this, e); return false; }   // every key goes on to where it was meant
    @Override public void onConfigurationChanged(android.content.res.Configuration c) { super.onConfigurationChanged(c); Choose.turned(this); }
    @Override public boolean onUnbind(Intent i) { Ring.stop(); Keys.stop(); on = null; quiet(); return super.onUnbind(i); }
    @Override public void onDestroy() { Ring.stop(); Keys.stop(); on = null; quiet(); super.onDestroy(); }
    /** The laptop still reaches this phone while only the screen is out of bounds. */
    private static void quiet() { if (Opener.on == null) Line.stop(); }
    /** Only the name of the last app that came to the front. With a question of the system over it, Android no longer tells what is behind. */
    static volatile long pressed;   // when this throw was asked for, by the clock on the wall
    static volatile long since;   // when the app in front came there, by the clock on the wall
    private volatile String last, shown;   // who was heard from last, and whose window came up last: a home screen still stirs behind an app that hides itself
    /** The home screen is never private, so if it seems to be, an app that hides itself is in front. Its name, or nothing when that isn't known: better no name than a wrong one. */
    static String[] hidden(String app) { Grabber g = on; if (g == null || !g.home(app)) return null; String s = g.shown; return s == null || g.home(s) ? new String[]{"", ""} : new String[]{s, g.label(s)}; }
    @Override public void onAccessibilityEvent(AccessibilityEvent e) {
        if (Board.heard(this, e)) return;
        CharSequence p = e.getPackageName(); if (p == null || over(p) || getPackageName().contentEquals(p)) return;
        String keys = android.provider.Settings.Secure.getString(getContentResolver(), android.provider.Settings.Secure.DEFAULT_INPUT_METHOD); if (keys == null || !keys.startsWith(p + "/")) last = p.toString(); else return; if (e.getEventType() == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) { if (!last.equals(shown)) since = System.currentTimeMillis(); shown = last; Rest.seen(this, last, label(last)); if (on == null) return; }
        What w = seen; if (w == null || !w.read || w.lifted || w.said.has("app") || home(last)) return;   // it was still starting when the screen was read, so nothing was known
        try { w.said.put("app", last).put("label", label(last)); w.shot = null; shoot(w, () -> {}, 0); } catch (JSONException x) { /* cannot be */ }
    }
    @Override public void onInterrupt() {}

    /** Looks before our own screen covers anything, then goes on. Never waits longer than half a second. */
    static void look(Context c, Runnable then) {
        pressed = System.currentTimeMillis(); What w = seen = new What(); Handler ui = new Handler(Looper.getMainLooper()); boolean[] went = {false};
        Runnable once = () -> { if (!went[0]) { went[0] = true; then.run(); } };
        if (Capture.gives(w)) { once.run(); return; }   // a page on paper
        Grabber g = on; if (g == null) { media(c, w, ""); once.run(); return; }
        boolean[] pic = {Build.VERSION.SDK_INT < 30}; Runnable both = () -> { if (w.read && pic[0]) once.run(); }; ui.postDelayed(once, 500);
        ui.postDelayed(() -> { pic[0] = true; both.run(); }, 60);   // the picture of the screen is asked for first; what starts next is see-through and still empty
        new Thread(() -> {   // an app that is still starting answers late, or not at all the first time
            JSONObject said = new JSONObject(); int[] window = {-1, 0}; Rect at = new Rect(); long end = SystemClock.uptimeMillis() + 450;
            do { try { if (!g.read(said, window, at, end).isEmpty() && window[1] == 0) break; Thread.sleep(50); } catch (Exception e) { Log.w(Catch.TAG, "read", e); break; } } while (SystemClock.uptimeMillis() < end);
            ui.post(() -> { try { for (var k = said.keys(); k.hasNext(); ) { String n = k.next(); w.said.put(n, said.get(n)); } } catch (JSONException e) { /* cannot be */ }
                w.secret |= said.optBoolean("private"); w.window = window[0]; if (!at.isEmpty()) { w.at = at; cut(w); } w.mini = said.optBoolean("mini"); media(c, w, said.optString("app")); search(c, w); w.read = true; if (w.mini && on == g && Build.VERSION.SDK_INT >= 34) { w.shot = null; pic[0] = false; g.shoot(w, () -> { pic[0] = true; both.run(); }, 1); } else both.run(); });
        }, "look").start();
        if (Build.VERSION.SDK_INT >= 30) g.shoot(w, () -> { pic[0] = true; both.run(); }, 0);
    }
    /** The last look before anything is sent: a private app never leaves more than its name and icon, also when it was too slow to be read. */
    static void guard(Context c, What w) {
        if (w.paper) return; Grabber g = on; if (!w.read && g != null && g.last != null) try { if (!w.said.has("app")) w.said.put("app", g.last).put("label", g.label(g.last)); } catch (JSONException e) { /* cannot be */ }
        if (Links.closed(c, w.said.optString("app"))) w.secret = true; if (w.secret) w.shot = null;
    }
    /** Android can lose its line to this service, for example in the middle of an update. Then not a single window is known. */
    static boolean asleep() { Grabber g = on; try { return g == null || g.getWindows().isEmpty(); } catch (RuntimeException e) { return true; } }
    /** What only lies over an app for a moment: a question of the system, the share sheet, the notifications, Google asking for an account. The app behind is meant. */
    private static boolean over(CharSequence p) { return p != null && p.toString().matches("android|com\\.android\\.systemui|com\\.google\\.android\\.gms|.*\\.(permissioncontroller|packageinstaller|intentresolver)"); }
    /** The app in front. Our own see-through screen, the keyboard and the bars don't count. */
    private AccessibilityNodeInfo front() {
        AccessibilityNodeInfo r = getRootInActiveWindow(), top = null; int layer = -1; AccessibilityWindowInfo small = null; List<AccessibilityWindowInfo> all = getWindows();
        for (AccessibilityWindowInfo i : all) if (i.isInPictureInPictureMode() && theirs(i.getRoot())) small = i;
        if (small != null && (!theirs(r) || home(r) || r.getWindowId() == small.getId())) return small.getRoot();   // a video or call in a mini window over the home screen: that is what is meant
        if (theirs(r) && !over(r.getPackageName())) return r;
        for (AccessibilityWindowInfo i : all) if (!i.isInPictureInPictureMode() && i.getType() == AccessibilityWindowInfo.TYPE_APPLICATION && i.getLayer() > layer) { AccessibilityNodeInfo o = i.getRoot(); if (theirs(o) && !over(o.getPackageName())) { top = o; layer = i.getLayer(); } }
        return top != null ? top : theirs(r) ? r : null;
    }
    private boolean home(AccessibilityNodeInfo r) { return home(r.getPackageName()); }
    private boolean home(CharSequence p) { var h = getPackageManager().resolveActivity(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), 0); return h != null && h.activityInfo.packageName.contentEquals(p); }
    private static final Pattern MEETING = Pattern.compile("(?<![\\w-])[a-z]{3}-[a-z]{4}-[a-z]{3}(?![\\w-])"), ZOOM = Pattern.compile("(?<![\\d-])(?<!\\+\\d{1,3}[ -])(\\d{3}[ -]?\\d{4}[ -]?\\d{4}|\\d{3}[ -]?\\d{3}[ -]?\\d{4})(?![\\d-])"),
        INVITE = Pattern.compile("(?i)https://([\\w-]+\\.)*(zoom\\.us/(j|my|wc)/|teams\\.(microsoft|live)\\.com/(l/meetup-join|meet)/|webex\\.com/|meet\\.jit\\.si/)[^\\s<>\"]+");
    private static final Set<String> MEET = Set.of("com.google.android.apps.tachyon", "com.google.android.apps.meetings");
    /** Where others can join this very call: Meet's code, else a full address. */
    private static void meeting(JSONObject said, String app, CharSequence t) throws JSONException {
        if (t == null || said.has("meeting")) return; Matcher m;
        if (MEET.contains(app)) { if ((m = MEETING.matcher(t)).find()) said.put("meeting", m.group()); }
        else if ((m = INVITE.matcher(t)).find()) said.put("meeting", m.group());
        else if (app.startsWith("us.zoom.") && (m = ZOOM.matcher(t)).find()) said.put("meeting", "https://zoom.us/j/" + m.group().replaceAll("\\D", ""));
    }
    private boolean theirs(AccessibilityNodeInfo r) { return r != null && r.getPackageName() != null && !getPackageName().contentEquals(r.getPackageName()); }
    /** Some phones answer with a black picture where a screen is private. */
    private static boolean black(Bitmap b) {
        Bitmap s = Bitmap.createScaledBitmap(b.copy(Bitmap.Config.ARGB_8888, false), 24, 48, true); for (int y = 4; y < 44; y++) for (int x = 0; x < 24; x++) if ((s.getPixel(x, y) & 0xFFFFFF) != 0) return false; return true;
    }
    /** With two apps side by side, or one in a small window, only the one that is meant belongs in the picture. If its part is black, that one is private. */
    private static void cut(What w) {
        if (w.at == null || w.shot == null || !w.whole) return; Rect a = new Rect(w.at); if (!a.intersect(0, 0, w.shot.getWidth(), w.shot.getHeight())) return;
        w.shot = Bitmap.createBitmap(w.shot, a.left, a.top, a.width(), a.height()); w.whole = false; if (black(w.shot)) { w.shot = null; w.secret = true; }
    }
    /** The phone sometimes refuses the picture when it is busy, and allows only three a second, so it asks again. What covers the screen meanwhile is see-through. */
    private void shoot(What w, Runnable once, int turn) {
        if (Build.VERSION.SDK_INT < 30) { once.run(); return; }   // Android 10 gives no picture, so the card shows the app's icon
        Handler ui = new Handler(Looper.getMainLooper()); Runnable again = () -> { once.run(); if (turn < 5) ui.postDelayed(() -> { if (seen == w && w.shot == null && on == this) shoot(w, once, turn + 1); }, 350); };
        boolean alone = turn % 2 == 1 && Build.VERSION.SDK_INT >= 34 && w.window >= 0; TakeScreenshotCallback got = new TakeScreenshotCallback() {
            @Override public void onSuccess(ScreenshotResult r) { try (var b = r.getHardwareBuffer()) { if (turn == 0 && w.mini) return; w.shot = Bitmap.wrapHardwareBuffer(b, r.getColorSpace()); w.whole = !alone; cut(w); if (w.secret) { once.run(); return; } } catch (Exception e) { Log.w(Catch.TAG, "shot", e); } if (w.shot != null && black(w.shot)) { w.shot = null; w.secret = true; once.run(); if (!alone && Build.VERSION.SDK_INT >= 34) ui.postDelayed(() -> { if (seen == w && !w.lifted && w.window >= 0) shoot(w, () -> {}, 5); }, 400); return; }   // black is also how some apps start, so its own window is looked at once more
                if (alone && w.shot != null) w.secret = false; if (w.shot == null) again.run(); else once.run(); }
            @Override public void onFailure(int code) { Log.w(Catch.TAG, "no picture " + code + ", try " + turn); if (code == 6) { w.secret = true; once.run(); } else again.run(); }   // 6: this window is private
        };
        try { if (alone) takeScreenshotOfWindow(w.window, getMainExecutor(), got);   // the other way: only the app's own window
            else takeScreenshot(Display.DEFAULT_DISPLAY, getMainExecutor(), got); } catch (RuntimeException e) { Log.w(Catch.TAG, "shot", e); again.run(); }
    }

    private static final Set<String> ADDRESS = Set.of("url_bar", "location_bar_edit_text", "mozac_browser_toolbar_url_view", "ADDRESSBAR_URL_VIEW", "url_field", "addressbarEdit", "omnibarTextInput", "url_bar_title");
    /** Whether this is the address line of a browser. */
    static boolean address(AccessibilityNodeInfo o) { String id = o.getViewIdResourceName(); return id != null && ADDRESS.contains(id.substring(id.lastIndexOf('/') + 1)); }
    /** What the address line of this browser says, or null when it isn't in front or has none to read. */
    static String bar(String browser) {
        Grabber g = on;
        try {
            AccessibilityNodeInfo top = g == null ? null : g.getRootInActiveWindow();
            if (top == null || !browser.contentEquals(top.getPackageName())) return null;
            for (String id : ADDRESS) for (AccessibilityNodeInfo o : top.findAccessibilityNodeInfosByViewId(browser + ":id/" + id)) if (o.getText() != null) return o.getText().toString();
        } catch (RuntimeException e) { Log.w(Catch.TAG, "bar", e); }
        return null;
    }
    private static final Pattern WEB = Pattern.compile("(?i)(https?://)?[\\w-]+(\\.[\\w-]+)+(:\\d+)?([/?#]\\S*)?");
    private static final Set<String> SUBJECT = Set.of("subject_and_folder_view", "conversation_subject", "subject");
    /** window: gets its number, and 1 while a web page in it has nothing to tell yet, because it starts telling only when it is first asked. part: gets its place when another app is beside or behind it. */
    private String read(JSONObject said, int[] window, Rect part, long latest) throws JSONException {
        AccessibilityNodeInfo root = front(); boolean shut = false; if (root == null) for (AccessibilityWindowInfo i : getWindows()) shut |= i.getType() == AccessibilityWindowInfo.TYPE_APPLICATION && i.isActive();   // something is in front that no other app may read, such as the question for a permission
        if (root == null && !shut) return "";
        if ((shut || over(root.getPackageName())) && last != null) {   // only which app it is: what can be read here is the question, not the app
            said.put("app", last).put("label", label(last)); if (home(last)) said.put("home", true); if (Links.closed(this, last)) said.put("private", true); return last; }
        if (shut) return ""; String app = root.getPackageName().toString();
        said.put("app", app); if (Links.closed(this, app)) { said.put("label", label(app)).put("private", true); window[0] = root.getWindowId(); window[1] = 0; return app; }   // not even read
        window[0] = root.getWindowId(); List<AccessibilityWindowInfo> all = getWindows(); Page page = new Page(); page.dp = getResources().getDisplayMetrics().density; page.up = UP;
        ArrayDeque<AccessibilityNodeInfo> line = new ArrayDeque<>(); line.add(root); int main = window[0], most = 0; boolean others = false, shown = false; Rect at = new Rect();
        for (AccessibilityWindowInfo i : all) {
            if (i.getType() == AccessibilityWindowInfo.TYPE_INPUT_METHOD) page.typing = true;
            boolean it = i.getId() == window[0]; if (it) { if (i.getTitle() != null) said.put("window", i.getTitle().toString()); if (i.isInPictureInPictureMode()) said.put("mini", true); }
            AccessibilityNodeInfo o = it ? root : i.getRoot(); if (o == null || o.getPackageName() == null) continue;
            if (!app.contentEquals(o.getPackageName())) { others |= i.getType() == AccessibilityWindowInfo.TYPE_APPLICATION && !i.isInPictureInPictureMode() && theirs(o) && !over(o.getPackageName()); shown |= Links.closed(this, o.getPackageName()); continue; }
            if (!it) line.add(o);   // a pop-up must not hide the page behind it, but the other half of a divided screen is not that page
            i.getBoundsInScreen(at); int big = at.width() * at.height() * (it ? 3 : 2); if (big > most) { most = big; main = i.getId(); page.l = at.left; page.t = at.top; page.r = at.right; page.b = at.bottom; }
        }
        Point screen = new Point(); getSystemService(android.hardware.display.DisplayManager.class).getDisplay(Display.DEFAULT_DISPLAY).getRealSize(screen);
        if (most == 0) { page.r = screen.x; page.b = screen.y; }   // it is only just coming up
        if (others && !said.has("mini") && (page.r - page.l) * (page.b - page.t) < screen.x * screen.y * .8f) part.set(page.l, page.t, page.r, page.b); else if (shown) said.put("private", true);   // a private app would be in the picture too
        String own = label(app), title = said.optString("window"); said.put("label", own); page.label = own; page.window = title; if (!title.isEmpty() && !title.equals(own)) said.put("name", title);
        if (home(root)) { said.put("home", true); return app; }
        Opener.now(this, app, said, MEET.contains(app), t -> meeting(said, app, t));
        boolean down = false, call = said.optBoolean("call") || MEET.contains(app) || app.startsWith("us.zoom."); int n = 0; window[1] = 0; long start = SystemClock.uptimeMillis(); long end = Math.min(latest, SystemClock.uptimeMillis() + 250);
        while (!line.isEmpty() && n++ < 1500 && SystemClock.uptimeMillis() < end) {
            AccessibilityNodeInfo o = line.poll(); if (o.isPassword()) { page.login = true; continue; }
            Page.Bit x = bit(o, at); if (x.web && o.getChildCount() == 0 && o.isVisibleToUser()) window[1] = 1;
            if (call && !x.field) { meeting(said, app, o.getText()); meeting(said, app, o.getContentDescription()); }
            if (!x.text.isEmpty()) {
                if (ADDRESS.contains(x.id) && !said.has("url") && WEB.matcher(x.text).matches()) said.put("url", x.text);
                if (SUBJECT.contains(x.id) && !x.field && !said.has("subject")) said.put("subject", x.text.replaceAll("\\s+(Inbox|External)\\s*$", "").trim()); }
            if (x.web) down |= o.getActionList().contains(AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_BACKWARD);
            if (o.getWindowId() == main && (!x.text.isEmpty() || !x.id.isEmpty() || x.box || x.field)) page.bits.add(x);
            for (int i = 0; i < o.getChildCount(); i++) { AccessibilityNodeInfo k = o.getChild(i); if (k != null && k.isVisibleToUser()) line.add(k); }
        }
        String to = said.has("url") ? null : page.address(); if (to != null && browser(app)) said.put("url", to);
        Several.saw(app, title, page); page.judge(this::size); if (page.dialog()) said.remove("name"); if (page.link != null && !said.has("url")) said.put("link", page.link);
        if (!said.optBoolean("call")) { if (page.search != null && !said.has("url")) said.put("search", page.search); if (page.title != null && !said.has("title") && !settings(app)) said.put("title", page.title); } else said.remove("title");
        if (Spot.subject(page) != null && app.equals(GMAIL)) { said.put("writes", true); said.remove("title"); said.remove("name"); }   // what stands in it is read only when the hand takes it
        if (app.equals("com.google.android.apps.maps")) { JSONObject way = Spot.way(page); if (way != null) said.put("way", way).put("route", true).put("title", way.getString("to")); }
        if (!said.has("url") && !said.has("link")) { String it = Spot.number(page, app); if (it != null) said.put("link", it); }
        if (Spot.pays(page, Links.books(this, app))) { for (String k : new String[]{"name", "title", "search", "url", "link", "window", "subject", "way"}) said.remove(k); return said.put("private", true).optString("app"); }   // a card, or who travels: only which app it is
        if (down && browser(app)) { if (!said.has("url")) said.put("scrolled", true); String s = Spot.middle(page); if (s != null) said.put("words", s); }
        if (!said.optBoolean("call") && !said.optBoolean("private") && Links.chats(this, app)) { JSONObject chat = Chat.of(page, app); if (chat != null) said.put("chat", chat); }
        if (!said.has("url") && !said.optBoolean("private")) { String s = browser(app) ? Links.page(this, title) : Links.site(this, app); if (s != null) said.put("site", s); }
        if (BuildConfig.DEBUG) { Log.d("GrabPage", "SCREEN\t" + app + "\t" + own + "\t" + title + "\t" + page.l + "," + page.t + "," + page.r + "," + page.b + "\t" + page.dp + "\t" + page.login + "\t" + page.typing + "\tnodes " + n + " ms " + (SystemClock.uptimeMillis() - start)); for (Page.Bit x : page.bits) Log.d("GrabPage", Page.line(x)); Log.d("GrabPage", "SAID\t" + said); }
        return app;
    }
    static final String GMAIL = "com.google.android.gm";
    /** What can be read only now that the hand has it: what is half written in a mail or in the box of a chat, and the address of a page that is scrolled down. Drafts are kept nowhere. */
    JSONObject half(String app, boolean scrolled, boolean writes) throws JSONException {
        AccessibilityNodeInfo root = null; JSONObject out = new JSONObject();
        for (long end = SystemClock.uptimeMillis() + 700; root == null && SystemClock.uptimeMillis() < end; ) {
            for (AccessibilityWindowInfo i : getWindows()) { AccessibilityNodeInfo r = i.getType() == AccessibilityWindowInfo.TYPE_APPLICATION ? i.getRoot() : null; if (r != null && app.contentEquals(r.getPackageName())) { root = r; break; } }
            if (root == null) SystemClock.sleep(30);
        }
        if (root == null) return out;
        if (scrolled) return out.put("url", bar(root, app));
        if (!writes) return out;
        Page p = page(root); if (app.equals(GMAIL)) return out.put("mail", Spot.letter(p));
        String typed = Chat.of(p, app) == null ? null : Chat.draft(p, app); return typed == null ? out : out.put("typed", Spot.most(typed));
    }
    /** Browsers hide the bar with the address while you scroll down. A step up brings it back, and a step down puts the page where it was. */
    private String bar(AccessibilityNodeInfo root, String app) {
        AccessibilityNodeInfo web = null; ArrayDeque<AccessibilityNodeInfo> line = new ArrayDeque<>(); line.add(root);
        for (int n = 0; web == null && !line.isEmpty() && n < 200; n++) { AccessibilityNodeInfo o = line.poll(); if (String.valueOf(o.getClassName()).endsWith("WebView")) web = o; for (int i = 0; i < o.getChildCount(); i++) { AccessibilityNodeInfo k = o.getChild(i); if (k != null) line.add(k); } }
        if (web == null || !web.performAction(AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD)) return null;
        try {
            for (long end = SystemClock.uptimeMillis() + 900; SystemClock.uptimeMillis() < end; SystemClock.sleep(40))
                for (String k : ADDRESS) for (AccessibilityNodeInfo o : root.findAccessibilityNodeInfosByViewId(app + ":id/" + k)) if (o.getText() != null && WEB.matcher(o.getText()).matches()) return o.getText().toString();
            return null;
        } finally { web.performAction(AccessibilityNodeInfo.ACTION_SCROLL_FORWARD); }
    }
    static Grabber eyes() { return on; }
    /** Everything on one screen, judged. */
    Page page(AccessibilityNodeInfo root) {
        Page page = new Page(); Rect at = new Rect(); root.getBoundsInScreen(at); page.dp = getResources().getDisplayMetrics().density; page.up = UP; page.l = at.left; page.t = at.top; page.r = at.right; page.b = at.bottom; page.label = label(root.getPackageName().toString());
        for (AccessibilityWindowInfo i : getWindows()) if (i.getType() == AccessibilityWindowInfo.TYPE_INPUT_METHOD) page.typing = true;
        ArrayDeque<AccessibilityNodeInfo> line = new ArrayDeque<>(); line.add(root); long end = SystemClock.uptimeMillis() + 700;
        for (int n = 0; !line.isEmpty() && n < 1500 && SystemClock.uptimeMillis() < end; n++) {
            AccessibilityNodeInfo o = line.poll(); Page.Bit x = bit(o, at); if (!x.text.isEmpty() || !x.id.isEmpty() || x.box || x.field) page.bits.add(x);
            for (int i = 0; i < o.getChildCount(); i++) { AccessibilityNodeInfo k = o.getChild(i); if (k != null && k.isVisibleToUser()) line.add(k); }
        }
        page.judge(this::size); return page;
    }
    /** Looks for the file itself while the hand is still on its way. */
    private static void search(Context c, What w) {
        String app = w.said.optString("app"), name = "";
        for (String k : new String[]{"title", "name"}) if (name.isEmpty() && Shown.named(w.said.optString(k))) name = w.said.optString(k);
        boolean viewer = Shown.viewer(c, app);
        if (name.isEmpty() && viewer) name = w.said.optString("title", w.said.optString("name"));
        JSONObject m = w.said.optJSONObject("media"); if (name.isEmpty() && !w.secret && !w.said.has("url") && w.own() && m != null && Shown.plays(c, app)) { String song = m.optString("title"); long lasts = m.optLong("long"); w.search = new Thread(() -> w.file = Shown.song(c, song, lasts), "search"); w.search.start(); return; }
        if (!w.secret && Several.manager(app)) {   // the ticked files, or the folder that is open
            w.search = new Thread(() -> w.many = Several.find(app), "search");
            w.search.start();
            return;
        }
        if (w.secret || app.isEmpty() || w.said.has("url") || w.said.optBoolean("home") || !viewer && !Shown.named(name)) return;
        String called = name;
        w.search = new Thread(() -> {
            if (Shown.may()) {
                for (int i = 0; i < 20 && w.shot == null && !w.secret; i++) SystemClock.sleep(50);
                w.file = Shown.find(c, called, w.shot);
                if (w.file != null && w.file.page == 0 && w.shot != null && !w.secret && w.file.file.getName().toLowerCase(Locale.ROOT).endsWith(".pdf")) read(w);
            }
            try { if (w.file == null && Shown.named(called)) w.said.put("lost", Shown.may() ? "gone" : "ask"); } catch (JSONException e) { /* cannot be */ }
        }, "search");
        w.search.start();
    }
    /** The printed words on the screen, read on this phone. With them the laptop finds the page in a thick book. */
    private static void read(What w) {
        var reader = com.google.mlkit.vision.text.TextRecognition.getClient(com.google.mlkit.vision.text.latin.TextRecognizerOptions.DEFAULT_OPTIONS);
        try {
            String text = com.google.android.gms.tasks.Tasks.await(reader.process(com.google.mlkit.vision.common.InputImage.fromBitmap(w.shot.copy(Bitmap.Config.ARGB_8888, false), 0)), 1500, java.util.concurrent.TimeUnit.MILLISECONDS).getText();
            w.said.put("read", text.substring(0, Math.min(text.length(), 8000)));
        } catch (Exception | OutOfMemoryError e) { Log.i(Catch.TAG, "screen not read: " + e.getClass().getSimpleName()); }   // then the picture has to do
        finally { reader.close(); }
    }
    private static Page.Bit bit(AccessibilityNodeInfo o, Rect at) {
        Page.Bit x = new Page.Bit(); CharSequence t = o.getText(), d = o.getContentDescription(), h = o.getHintText(), c = o.getClassName(); String id = o.getViewIdResourceName(), k = c == null ? "" : c.toString();
        x.spoken = t == null || t.length() == 0; if (x.spoken) t = d; x.field = o.isEditable(); if (o.isShowingHintText()) { h = t; t = ""; } x.text = t == null ? "" : t.toString(); x.says = d == null ? "" : d.toString(); x.hint = h == null ? "" : h.toString();
        if (id != null) { x.system = id.startsWith("android:"); x.id = id.substring(id.lastIndexOf('/') + 1); }
        o.getBoundsInScreen(at); x.l = at.left; x.t = at.top; x.r = at.right; x.b = at.bottom; x.heading = o.isHeading() || "heading".equals(web(o)); x.tap = o.isClickable(); x.picked = o.isSelected(); x.box = o.isCheckable(); x.button = k.endsWith("Button"); x.web = k.endsWith("WebView"); x.from = o; return x;
    }
    /** What a piece of a web page is, in the web's own words. */
    private static String web(AccessibilityNodeInfo o) { Bundle b = o.getExtras(); return b == null ? "" : b.getString("AccessibilityNodeInfo.chromeRole", ""); }
    /** How tall the letters are. Only few are asked. */
    private float size(Page.Bit x) {
        if (Build.VERSION.SDK_INT < 30) return 0; AccessibilityNodeInfo o = (AccessibilityNodeInfo) x.from;
        try { if (!o.getAvailableExtraData().contains(AccessibilityNodeInfo.EXTRA_DATA_RENDERING_INFO_KEY) || !o.refreshWithExtraData(AccessibilityNodeInfo.EXTRA_DATA_RENDERING_INFO_KEY, new Bundle())) return 0; var e = o.getExtraRenderingInfo(); return e == null ? 0 : Math.max(0, e.getTextSizeInPx()); } catch (RuntimeException e) { return 0; }
    }
    /** Android's own word for the arrow that leads back, in the phone's language. */
    private static final String UP = system("action_bar_up_description");
    private static String system(String name) { try { var r = android.content.res.Resources.getSystem(); return r.getString(r.getIdentifier(name, "string", "android")); } catch (RuntimeException e) { return ""; } }
    private boolean browser(String app) { return !getPackageManager().queryIntentActivities(new Intent(Intent.ACTION_VIEW, android.net.Uri.parse("https://example.com/")).addCategory(Intent.CATEGORY_BROWSABLE).setPackage(app), PackageManager.MATCH_ALL).isEmpty(); }
    private String label(String app) {
        PackageManager m = getPackageManager(); try { return m.getApplicationLabel(m.getApplicationInfo(app, 0)).toString(); } catch (Exception e) { /* maybe an app of the work profile */ }
        try { LauncherApps l = getSystemService(LauncherApps.class); for (UserHandle u : l.getProfiles()) for (LauncherActivityInfo i : l.getActivityList(app, u)) return i.getLabel().toString(); } catch (RuntimeException e) { /* no name then */ } return "";
    }
    private boolean settings(String app) { var s = getPackageManager().resolveActivity(new Intent(android.provider.Settings.ACTION_SETTINGS), 0); return s == null ? app.equals("com.android.settings") : s.activityInfo.packageName.equals(app); }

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
            if (s != null) j.put("at", Tune.position(s)).put("runs", s.getState() == PlaybackState.STATE_PLAYING);
            if (d.getLong(MediaMetadata.METADATA_KEY_DURATION) > 0) j.put("long", d.getLong(MediaMetadata.METADATA_KEY_DURATION));
            w.said.put("media", j); w.media = best;
        } catch (Exception e) { Log.w(Catch.TAG, "media", e); }
    }
    /** The hand comes seconds after the shortcut: what plays now, and a title that was not there yet. Waits a moment only for a player that has no title. */
    static void again(Context c, What w) {
        String app = w.said.optString("app"); if (w.said.optBoolean("private") || w.media == null || !w.own()) return;
        for (int i = 0; i < 12; i++) { media(c, w, app); var m = w.said.optJSONObject("media"); if (m != null && !m.optString("title").isEmpty()) return; SystemClock.sleep(100); }
    }
    private static void put(JSONObject j, String k, MediaMetadata d, String key) throws JSONException { CharSequence v = d.getText(key); if (v != null) j.put(k, v.toString()); }

    /** It is open on the laptop now, so here it stops and goes away. */
    static void left() {
        What w = seen; seen = null;
        if (w != null) w.pause();
        if (on != null) on.performGlobalAction(GLOBAL_ACTION_HOME);
    }
}
