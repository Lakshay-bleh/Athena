package in.grabthrow.helper;
import android.app.KeyguardManager;
import android.content.*;
import android.graphics.*;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.util.*;
import android.view.WindowManager;
import android.webkit.MimeTypeMap;
import android.widget.Toast;
import androidx.activity.ComponentActivity;
import androidx.camera.camera2.interop.*;
import androidx.camera.core.*;
import androidx.camera.lifecycle.ProcessCameraProvider;
import com.google.mediapipe.framework.image.BitmapImageBuilder;
import com.google.mediapipe.tasks.core.BaseOptions;
import com.google.mediapipe.tasks.vision.core.RunningMode;
import com.google.mediapipe.tasks.vision.facedetector.FaceDetector;
import com.google.mediapipe.tasks.vision.handlandmarker.*;
import java.io.OutputStream;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

/** Catches what the laptop throws. See-through; the front camera runs only while this is on screen, 4 minutes at most, for walking to another room. */
public class Catch extends ComponentActivity {
    static final String TAG = "GrabCatch";
    private final ExecutorService eyes = Executors.newSingleThreadExecutor(), talk = Executors.newSingleThreadExecutor();
    private final Handler ui = new Handler(Looper.getMainLooper()); private final Hand.Steady steady = new Hand.Steady();
    private CardView card; private Wire wire; private HandLandmarker model; private FaceDetector faces; private float face; private int looks; private final Hand.Smooth sx = new Hand.Smooth(), sy = new Hand.Smooth(); private final Hand.Follow fx = new Hand.Follow(.52f), fy = new Hand.Follow(.42f); private final Hand.Real real = new Hand.Real(); private ProcessCameraProvider camera; private long clock;
    private volatile float hx = .5f, hy = .5f; private volatile boolean judged, have, opening, done; private JSONObject item; private final List<Uri> saved = new ArrayList<>(); private long want, arrived; private boolean ready;

    private static volatile String key = "";
    /** Whether the screen for this call has come up. */
    static boolean up(String call) { return !key.isEmpty() && call.contains(key); }
    /** Something is being thrown here right now. */
    static boolean busy() { return !key.isEmpty(); }
    /** From phone to phone: the other end is a phone, so what it says is looked through first. */
    static volatile String promised;   // what the person here said yes to, when it comes without a hand: anything else is turned away
    private boolean peer; private volatile boolean asks;   // asks: this friend isn't let in always, so what lands is asked about
    private volatile long closedAt, handAt; private static volatile Catch withPhone;
    /** The shortcut a second time, on the phone that was called: it lets go, and the other one puts everything back. False when no such throw is on. */
    static boolean quit() {
        Catch a = withPhone; if (a == null || a.done) return false;
        a.tell("{\"t\":\"left\",\"quit\":true}"); a.ui.postDelayed(a::end, 1500); return true;
    }
    /** The throw was over before this phone's own screen had joined it. */
    static void drop(String call) { Catch a = withPhone; if (a != null && call.equals(key)) a.ui.post(a::end); }
    static void start(Context c, String text) {
        String[] a = text.trim().split(" "); if (a.length < 4) return;
        show(c, new Intent(c, Catch.class).putExtra("host", a[1]).putExtra("port", Integer.parseInt(a[2])).putExtra("key", a[3]).putExtra("keys", a.length > 4 && a[4].matches("[KQ]")).putExtra("peer", a.length > 4 && a[4].matches("[PAQ]")).putExtra("asks", a.length > 4 && a[4].equals("A")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK));
    }
    /** Starts a screen without telling the app in front that its user is leaving, or a video or a call would shrink into a mini window. */
    static void show(Context c, Intent i) {
        Bundle b = android.app.ActivityOptions.makeCustomAnimation(c, 0, 0).toBundle(); b.putBoolean("android:activity.disallowEnterPictureInPictureWhileLaunching", true);   // for apps that ask Android to shrink them by itself
        c.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_NO_ANIMATION | Intent.FLAG_ACTIVITY_NO_USER_ACTION), b);
    }
    @Override protected void onCreate(Bundle b) {
        super.onCreate(b); getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS);
        WindowManager.LayoutParams fast = getWindow().getAttributes(); fast.preferredRefreshRate = 120; fast.layoutInDisplayCutoutMode = Build.VERSION.SDK_INT >= 30 ? WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS : WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES; getWindow().setAttributes(fast);
        setContentView(card = new CardView(this)); Intent i = getIntent(); SharedPreferences own = getSharedPreferences("hand", 0); limits(own.getFloat("up", 0), own.getFloat("down", 0)); if (i.hasExtra("key")) key = i.getStringExtra("key"); peer = i.getBooleanExtra("peer", false); asks = i.getBooleanExtra("asks", false); if (peer) withPhone = this;
        ui.postDelayed(() -> { if (!opening) end(); }, 240_000);
        Thread t = new Thread(() -> listen(i.getStringExtra("host"), i.getIntExtra("port", 0), i.getStringExtra("key"))); t.setDaemon(true); t.start();
        String demo = !BuildConfig.DEBUG ? null : i.hasExtra("demo") ? i.getStringExtra("demo") : made; made = null;
        boolean keys = i.getBooleanExtra("keys", false);
        if (BuildConfig.DEBUG && i.hasExtra("dark")) ui.postDelayed(() -> { lit = true; glow(); gloom(); }, 300);
        if (keys) { /* no hand this time, so no camera */ }
        else if (demo != null) { pretends = sees = true; pretend(demo); }
        else if (checkSelfPermission(android.Manifest.permission.CAMERA) == android.content.pm.PackageManager.PERMISSION_GRANTED) look();
    }
    static volatile String made;   // test builds only: the made-up hand for the next throw
    /** Once a day the laptop hears which apps this phone has, so it knows what it can be asked for. Only over this encrypted line, and in the background, so no throw waits for it. */
    private void apps() {
        SharedPreferences p = getSharedPreferences("apps", 0); long day = System.currentTimeMillis() / 86_400_000; if (p.getLong("day", 0) == day || getSystemService(KeyguardManager.class).isKeyguardLocked()) return;
        Thread t = new Thread(() -> { try {
            android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_BACKGROUND); Thread.sleep(700); JSONArray l = new JSONArray(); Set<String> seen = new HashSet<>(); var m = getPackageManager();
            for (var a : m.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)) { if (done) return; if (seen.add(a.activityInfo.packageName) && !a.activityInfo.packageName.equals(getPackageName())) l.put(new JSONObject().put("package", a.activityInfo.packageName).put("site", Links.site(this, a.activityInfo.packageName)).put("label", a.activityInfo.applicationInfo.loadLabel(m).toString())); }
            if (done || wire == null) return; wire.send(new JSONObject().put("t", "apps").put("list", l).toString()); p.edit().putLong("day", day).apply();
        } catch (Exception e) { Log.w(TAG, "apps", e); } }, "apps"); t.setDaemon(true); t.start();
    }
    private void tell(String json) { if (!talk.isShutdown()) talk.execute(() -> { try { if (wire != null) wire.send(json); } catch (Exception e) { Log.w(TAG, "send", e); } }); }

    private void listen(String host, int port, String key) {
        OutputStream out = null; Uri now = null; boolean drawn = false;
        try {
            wire = Wire.reach(android.util.Base64.decode(key, android.util.Base64.URL_SAFE | android.util.Base64.NO_WRAP), host, port, () -> done); Wire w = wire;
            boolean cam = getIntent().getBooleanExtra("keys", false) || (BuildConfig.DEBUG && (getIntent().hasExtra("demo") || pretends)) || checkSelfPermission(android.Manifest.permission.CAMERA) == android.content.pm.PackageManager.PERMISSION_GRANTED;
            tell("{\"t\":\"" + (getSystemService(KeyguardManager.class).isKeyguardLocked() ? "locked" : cam ? "ready" : "nocamera") + "\",\"tells\":1,\"many\":1,\"sure\":1,\"line\":" + Line.port() + "}"); online = true; looking(); gloom(); blind();
            while (!done) {
                byte[] m = w.read();
                if (m[0] == Wire.CARD) { drawn = true; Bitmap pic = BitmapFactory.decodeByteArray(m, 1, m.length - 1); ui.post(() -> card.set(pic, item == null ? "" : item.optString("label"))); continue; }
                if (m[0] == Wire.DATA) { if (peer && arrived + m.length - 1 > want) throw new java.io.IOException("more than it said"); if (out != null) out.write(m, 1, m.length - 1); arrived += m.length - 1; float v = want > 0 ? arrived / (float) want : 0; if (opening) ui.post(() -> card.progress(v)); continue; }
                JSONObject j = new JSONObject(new String(m, 1, m.length - 1, "UTF-8"));
                if (peer && item == null && j.getString("t").matches("file|endfile|all|open")) continue;   // nothing was let in, so nothing belongs to it
                switch (j.getString("t")) {
                    case "item": JSONObject it = peer ? Thing.safe(j) : j; if (it == null || peer && promised != null && getIntent().getBooleanExtra("keys", false) && !promised.equals(Let.what(it))) { wire.send("{\"t\":\"failed\",\"why\":\"This can't be opened there.\"}"); break; } item = it; if (!peer && it.has("folder")) folder = Several.room(it.optString("folder")); want = it.optLong("size"); if (!drawn) ui.post(() -> card.set(null, it.optString("label"))); break;
                    case "hold": boolean right = j.optString("side").equals("right"); ui.post(() -> { unchoice(); have = true; buzz(18); card.enter(right); card.hold(hx, hy); }); break;
                    case "names": if (peer) { JSONArray n = j.getJSONArray("names"); String[] all = new String[Math.min(12, n.length())]; for (int i = 0; i < all.length; i++) all[i] = Thing.brief(n.getString(i), 22); int on = j.optInt("on"); ui.post(() -> card.names(all, on)); } break;   // devices without a camera
                    case "drop": have = false; pace(); boolean back = j.optString("side").equals("right"); ui.post(() -> card.leave(back)); break;
                    case "open": if (peer && !getIntent().getBooleanExtra("keys", false) && (!have || handAt == 0)) break; pace(); ui.post(this::openHand); break;
                    case "hello": pinch = "pinch".equals(j.optString("grab")); light = j.optBoolean("light", true); whose = !peer && j.optBoolean("whose"); teach = !peer && j.optBoolean("teach"); judged = true; if (!peer) { Door.learn(this, j, host); Newer.learn(this, j); apps(); } break;
                    case "whose": if (peer) break; if (j.has("x")) { mainX = (float) j.optDouble("x", .5); mainY = (float) j.optDouble("y", .5); mainAt = SystemClock.uptimeMillis(); } boolean gave = "gave".equals(j.optString("say")); show(j.optString("text"), gave ? 60 : 25); if (gave) ui.postDelayed(() -> buzz(60), 160); break;   // it changed hands, or this wasn't the right one
                    case "words": if (teach) show(j.optString("text"), 20); break;
                    case "hand": if (!teach) break; getSharedPreferences("hand", 0).edit().putFloat("up", (float) j.optDouble("up", 0)).putFloat("down", (float) j.optDouble("down", 0)).commit(); limits(j.optDouble("up", 0), j.optDouble("down", 0)); break;
                    case "sure": if (peer) break; ui.post(() -> { if (done) return; if (sure != null) sure.stop(); sure = new Sure(this, (ok, why) -> { sure = null; tell("{\"t\":\"sure\",\"ok\":" + ok + ",\"why\":" + JSONObject.quote(why) + "}"); }); sure.ask(); }); break;
                    case "now": ui.post(() -> buzz(40)); break;   // both phones see: show your hand
                    case "grab": if (peer && SystemClock.uptimeMillis() - closedAt > 2500) { wire.send("{\"t\":\"failed\",\"why\":\"No hand was there.\"}"); break; } ui.post(this::lift); break;   // no other phone gets a look at this screen unless a fist is closed in front of it
                    case "stay": giving = false; pace(); why(j); if (!j.optBoolean("fault") && j.optString("why").isEmpty()) declined(); ui.post(() -> { have = false; stays = true; boolean wait = home; putBack(); card.open(() -> ui.postDelayed(this::end, wait ? 450 : 0)); }); break;
                    case "landed": pace(); done = true; if (!peer && j.optBoolean("webcam")) ui.postDelayed(() -> startActivity(new Intent(this, Lens.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)), 100); Recent.sent(this, Grabber.seen, peer); if (!peer) Later.done(this, Grabber.seen); ui.post(() -> { stopCamera(); Grabber.What held = Grabber.seen; boolean copy = held != null && held.copied > 0; if (!peer) Undo.went(held); if (copy) Copied.went(held.copied); if (home || copy) Grabber.seen = null; else Grabber.left(); ui.postDelayed(this::end, 120); }); break;
                    case "callscreen": if (!peer) Opener.front(Grabber.seen == null ? "" : Grabber.seen.said.optString("app"), this); break;
                    case "file": now = create(peer ? Thing.name(j.getString("name")) : j.getString("name"), folder == null ? "" : "/" + Several.inside(folder, j.optString("in"))); saved.add(now); out = getContentResolver().openOutputStream(now); break;
                    case "endfile": if (out != null) { out.close(); out = null; if (!asks) publish(now); } break;
                    case "all": ready = true; if (opening) ui.post(this::openNow); break;
                    case "cancel": giving = false; why(j); declined(); forget(); ui.post(this::end); return;
                }
            }
        } catch (Exception e) { if (!done) { Log.w(TAG, "line closed", e); if (!ready || peer && !opening) forget(); ui.post(() -> { if (peer && home) putBack(); ui.postDelayed(this::end, peer && home ? 450 : 0); }); } }
        finally { try { if (out != null) out.close(); } catch (Exception e) { /* closed */ } }
    }
    /** Between two phones both people are told why it didn't work. */
    private void why(JSONObject j) { String w = Thing.brief(j.optString("why"), 300); if (peer && !w.isEmpty()) { Context all = getApplicationContext(); ui.post(() -> Toast.makeText(all, w, Toast.LENGTH_LONG).show()); } }
    private void publish(Uri u) { ContentValues v = new ContentValues(); v.put(MediaStore.Downloads.IS_PENDING, 0); getContentResolver().update(u, v, null, null); }
    private String folder;   // where several things of one throw lie together
    private Uri create(String name, String in) {
        String safe = name.replaceAll("[/\\\\\\p{Cntrl}]", "_"), ext = safe.contains(".") ? safe.substring(safe.lastIndexOf('.') + 1).toLowerCase(Locale.ROOT) : "";
        String type = MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext); ContentValues v = new ContentValues();
        v.put(MediaStore.Downloads.DISPLAY_NAME, safe); v.put(MediaStore.Downloads.MIME_TYPE, type == null ? "application/octet-stream" : type);
        v.put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/Athena" + in); v.put(MediaStore.Downloads.IS_PENDING, 1);
        return getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
    }
    /** The window went back to the laptop, so nothing of it stays here. Only files made for this throw. */
    private void forget() { for (Uri u : saved) try { getContentResolver().delete(u, null, null); } catch (Exception e) { Log.w(TAG, "cleanup", e); } saved.clear(); if (folder != null) Several.clear(folder); }

    private void look() {
        eyes.execute(() -> { try { Warm w = Warm.get(this); model = w.hand; faces = w.face; warm = w; } catch (Exception e) { Log.e(TAG, "model", e); tell("{\"t\":\"nocamera\"}"); } });
        cameras = getSystemService(android.hardware.camera2.CameraManager.class); cameras.registerAvailabilityCallback(free, ui); ui.postDelayed(() -> { if (!bound) { taken = true; blind(); } }, 450);
    }
    /** A video call keeps its camera: two apps that both want it take it from each other again and again. The laptop hears about it and goes on with its own camera alone. */
    private android.hardware.camera2.CameraManager cameras; private final Set<String> inUse = new HashSet<>(); private boolean bound; private int tries; private volatile boolean taken, saidTaken;
    private final android.hardware.camera2.CameraManager.AvailabilityCallback free = new android.hardware.camera2.CameraManager.AvailabilityCallback() {
        @Override public void onCameraUnavailable(String id) { if (!bound) inUse.add(id); }
        @Override public void onCameraAvailable(String id) { inUse.remove(id); ui.removeCallbacks(bind); if (!bound) ui.postDelayed(bind, 15); }   // each camera is told at once at the start, so this waits for the last one
    };
    private final Runnable bind = this::bind;
    private synchronized void blind() { if (online && taken && !sees && !saidTaken) { saidTaken = true; tell("{\"t\":\"blindfold\"}"); } }
    private void lost() { if (!bound || done || opening) return; bound = false; sees = told = saidTaken = false; taken = true; if (camera != null) camera.unbindAll(); blind(); }
    @androidx.annotation.OptIn(markerClass = ExperimentalCamera2Interop.class) private void bind() {
        if (bound || done || opening || !inUse.isEmpty() || tries++ > 2) return; bound = true;
        var f = ProcessCameraProvider.getInstance(this);
        f.addListener(() -> { try {
            if (done) return; camera = f.get();
            ImageAnalysis a = new ImageAnalysis.Builder().setOutputImageFormat(ImageAnalysis.OUTPUT_IMAGE_FORMAT_RGBA_8888).setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).setTargetResolution(new Size(480, 640)).build();
            (sight = a).setAnalyzer(eyes, this::see); var c = camera.bindToLifecycle(this, CameraSelector.DEFAULT_FRONT_CAMERA, a);
            c.getCameraInfo().getCameraState().observe(this, n -> { if (n.getError() != null) lost(); });
            var z = c.getCameraInfo().getZoomState().getValue(); if (z != null) c.getCameraControl().setZoomRatio(z.getMinZoomRatio());   // as wide as it can see
        } catch (Exception e) { Log.e(TAG, "camera", e); tell("{\"t\":\"nocamera\"}"); } }, getMainExecutor());
    }
    private volatile boolean online, sees, told;
    /** The camera sees and the laptop hears: now it may beep. */
    private synchronized void looking() { if (online && sees && !told) { told = true; tell("{\"t\":\"looking\"}"); } }
    /** The laptop hears that this room is dark, so its camera's light can go on too. Said once, as soon as both are there. */
    private synchronized void gloom() { if (online && lit && light && !said) { said = true; tell("{\"t\":\"dark\"}"); } }
    private boolean said;
    /** For the diary, how quick this throw was: looks a second, ms a look, ms from the closed hand to the card in it. */
    private volatile int seen, inHand = -1; private volatile long first, last, busy, closed;
    private void pace() {
        int n = seen; if (n < 2 || first == last) return;
        tell("{\"t\":\"pace\",\"looks\":" + Math.round((n - 1) * 1000f / (last - first)) + ",\"look\":" + busy / n + (inHand < 0 ? "" : ",\"card\":" + inHand) + "}");
    }
    private void see(ImageProxy i) {
        try (i) {
            if (model == null || done || opening) return;
            if (!sees) { sees = true; looking(); }
            long began = SystemClock.uptimeMillis();
            Bitmap raw = i.toBitmap(); if (light && !lit && shots++ > 12 && shots % 6 == 0 && dark(raw)) { lit = true; ui.post(this::glow); gloom(); } Matrix m = new Matrix(); m.postRotate(i.getImageInfo().getRotationDegrees()); m.postScale(-1, 1);   // upright, and mirrored so right is right
            clock = Math.max(clock + 1, SystemClock.uptimeMillis());
            var pic = new BitmapImageBuilder(Bitmap.createBitmap(raw, 0, 0, raw.getWidth(), raw.getHeight(), m, true)).build(); int W = pic.getWidth(), H = pic.getHeight();
            HandLandmarkerResult r = find(pic);
            if (looks++ % 4 == 0) {   // a face turns slowly, so now and then is enough
                float best = 0, now = 0;
                for (var d : faces.detectForVideo(pic, clock).detections()) { var k = d.keypoints().orElse(null); if (k == null || k.size() < 3 || d.boundingBox().width() <= best) continue;
                    best = d.boundingBox().width(); now = Hand.face(k.get(0).x() * W, k.get(0).y() * H, k.get(1).x() * W, k.get(1).y() * H, k.get(2).x() * W, k.get(2).y() * H); }
                face += (now - face) * .5f;
            }
            List<Hand> all = hands(r, W, H); hand(all.isEmpty() ? Hand.NOTHING : all.get(0), all.isEmpty() ? null : also(all, W, H)); busy += SystemClock.uptimeMillis() - began;
        } catch (Exception e) { Log.w(TAG, "see", e); }
    }
    // Whose hand it is. The laptop decides; this phone tells which side it is and where its knuckles are, never a picture.

    private volatile boolean whose, teach; private Warm warm; private volatile float mainX = .5f, mainY = .5f; private volatile long mainAt; private int count; private float cost; private volatile Sure sure;
    private static String name(int shape) { return shape == Hand.FIST ? "fist" : shape == Hand.OPEN ? "open" : "between"; }
    private static final int DEAR = 32;   // ms for finding two hands; above this a whole look, with the face, takes more than about 40
    /** Two hands are looked for in every picture. On a slow phone only in every third, unless there are two or the one is lost; in between its own hand is followed. */
    private HandLandmarkerResult find(com.google.mediapipe.framework.image.MPImage pic) {
        HandLandmarker one = cost > DEAR ? warm.one() : null;
        if (one != null && count == 1 && looks % 3 != 0) {
            HandLandmarkerResult r = one.detectForVideo(pic, clock);
            if (!r.landmarks().isEmpty()) { var p = r.landmarks().get(0); float x = 0, y = 0; for (int i : new int[]{0, 5, 9, 13, 17}) { x += p.get(i).x() / 5; y += p.get(i).y() / 5; } if (Math.hypot(x - mainX, y - mainY) < .15) return r; }   // else it follows another one
        }
        long began = SystemClock.uptimeMillis(); HandLandmarkerResult r = model.detectForVideo(pic, clock); long took = SystemClock.uptimeMillis() - began;
        cost += (took - cost) * (cost == 0 ? 1 : .15f); count = r.landmarks().size(); if (cost > DEAR) warm.quick(this); return r;
    }
    /** All hands of this picture, the one that is followed first. None when none of them can be it. */
    private List<Hand> hands(HandLandmarkerResult r, int W, int H) {
        List<Hand> all = new ArrayList<>();
        for (int n = 0; n < r.landmarks().size(); n++) {
            Hand h = Hand.of(r.worldLandmarks(), r.landmarks(), n, W, H, pinch); var said = n < r.handedness().size() ? r.handedness().get(n) : null;
            if (said != null && !said.isEmpty()) h.side = said.get(0).score() * ("Right".equals(said.get(0).categoryName()) ? -1 : 1);   // this picture is a mirror's, and the finder names the hand as if it were not
            all.add(h);
        }
        long t = SystemClock.uptimeMillis(); int n = Hand.pick(all, mainX, mainY, t - mainAt < 1500, have); if (n < 0) return List.of();
        Collections.swap(all, 0, n); mainX = all.get(0).x; mainY = all.get(0).y; mainAt = t; return all;
    }
    private JSONObject also(List<Hand> all, int W, int H) throws JSONException {
        JSONObject o = new JSONObject(); Hand h = all.get(0);
        if (teach) { JSONArray f = new JSONArray(); for (double v : Hand.fingers(h.world)) f.put(Math.round(v * 1000) / 1000.0); o.put("fingers", f); }
        if (!whose) return o;
        about(o, h); o.remove("x"); o.put("tall", Math.round(H * 1000f / W) / 1000.0); JSONArray more = new JSONArray();
        for (Hand q : all.subList(1, all.size())) { JSONObject m = new JSONObject().put("shape", name(q.shape)); about(m, q); more.put(m); }
        return more.length() == 0 ? o : o.put("more", more);
    }
    private static double three(double v) { return Math.round(v * 1000) / 1000.0; }
    private void about(JSONObject o, Hand h) throws JSONException {
        JSONArray k = new JSONArray();
        for (float v : h.knuckles) k.put(three(v));
        o.put("x", three(h.x)).put("y", three(h.y)).put("size", three(h.size)).put("side", three(h.side)).put("k", k);
    }
    private Toast words;
    private void show(String text, int buzz) { ui.post(() -> { if (done) return; if (words != null) words.cancel(); words = Toast.makeText(getApplicationContext(), Thing.brief(text, 160), Toast.LENGTH_SHORT); words.show(); if (buzz > 0) buzz(buzz); }); }
    private void limits(double up, double down) {
        boolean good = up >= .9 && down >= .9 && down <= up && up <= 1.6; Hand.up = good ? up : 1.15; Hand.down = good ? down : 1.15;
    }

    /** The front camera has no flash, so in a dark room the screen itself lights the hand: full brightness and a bright frame. */
    private volatile boolean light = true, lit; private int shots, gloomy;
    private boolean dark(Bitmap b) {
        Bitmap s = Bitmap.createScaledBitmap(b, 16, 16, true); long sum = 0; for (int y = 0; y < 16; y++) for (int x = 0; x < 16; x++) { int c = s.getPixel(x, y); sum += (Color.red(c) * 3 + Color.green(c) * 6 + Color.blue(c)) / 10; }
        gloomy = sum / 256 < 32 ? gloomy + 1 : 0; return gloomy >= 3;
    }
    private void glow() { if (done) return; WindowManager.LayoutParams a = getWindow().getAttributes(); a.screenBrightness = 1; getWindow().setAttributes(a); card.glow(); }
    /** One look at the hand. A fist takes the card, an open hand opens it. */
    void hand(Hand h) { hand(h, null); }
    /** also: what else the laptop hears of it, and of the other hands, to know whose hand it is. */
    private void hand(Hand h, JSONObject also) {
        long t = SystemClock.uptimeMillis(); last = t; if (seen++ == 0) first = t; if (!real.is(h, t)) h = Hand.NOTHING;
        int s = steady.add(h.shape); if (h.shape != Hand.NONE) { if (!have && s != Hand.FIST) { fx.again(); fy.again(); } hx = fx.to(sx.add(h.x, t, .06f)); hy = fy.to(sy.add(h.y, t, .06f)); }
        if (h.shape != Hand.NONE) { handAt = t; if (s == Hand.FIST) closedAt = t; }
        if (!have) closed = s == Hand.FIST || h.shape == Hand.FIST ? closed == 0 ? t : closed : h.shape == Hand.OPEN ? 0 : closed;   // when this fist was first seen
        if (!judged) return;   // the laptop compares both cameras and decides who has it
        if (h.shape != Hand.NONE && s != Hand.NONE) tell("{\"t\":\"see\",\"shape\":\"" + name(s) + "\",\"score\":" + h.score(face) + ",\"x\":" + h.x + (also == null || also.length() == 0 ? "" : "," + also.toString().substring(1, also.toString().length() - 1)) + "}");
        if (have && h.shape != Hand.NONE) ui.post(() -> { if (have) card.hold(hx, hy); });
    }
    /** The hand took this phone's own screen: its picture shrinks into the hand, and the laptop hears what it is. */
    private long asked; private volatile boolean pinch;
    private long copy; private boolean asking, looked;
    /** Android shows what was copied only to the app in front, which is this one now. */
    @Override public void onWindowFocusChanged(boolean front) { super.onWindowFocusChanged(front); if (front && !looked) { looked = true; copy = Copied.fresh(this); if (copy > 0) choice(); } }
    private android.view.View choice;
    /** Says before the grab that the copy goes, and lets you take the app instead. */
    private void choice() {
        float d = getResources().getDisplayMetrics().density;
        var row = new android.widget.LinearLayout(this); row.setGravity(android.view.Gravity.CENTER_VERTICAL); row.setPadding((int) (20 * d), (int) (6 * d), (int) (6 * d), (int) (6 * d)); row.setElevation(10 * d);
        var back = new android.graphics.drawable.GradientDrawable(); back.setColor(0xFFF7F5F0); back.setCornerRadius(30 * d); row.setBackground(back);
        var t = new android.widget.TextView(this); t.setText(Copied.kind(this)); t.setTextSize(16); t.setTextColor(0xFF23211D); t.setPadding(0, 0, (int) (16 * d), 0); row.addView(t);
        var b = new android.widget.TextView(this); b.setText("App instead"); b.setTextSize(16); b.setTextColor(0xFFFFFFFF); b.setGravity(android.view.Gravity.CENTER); b.setMinHeight((int) (48 * d)); b.setPadding((int) (20 * d), 0, (int) (20 * d), 0); b.setClickable(true); b.setFocusable(true);
        var blue = new android.graphics.drawable.GradientDrawable(); blue.setColor(0xFF2546E8); blue.setCornerRadius(24 * d); b.setBackground(blue); row.addView(b);
        b.setOnClickListener(v -> { if (asking) return; Copied.went(copy); copy = 0; unchoice(); });
        var at = new android.widget.FrameLayout.LayoutParams(-2, -2, android.view.Gravity.BOTTOM | android.view.Gravity.CENTER_HORIZONTAL); at.bottomMargin = (int) (190 * d); addContentView(choice = row, at);
    }
    private void unchoice() { if (choice != null) { choice.setVisibility(android.view.View.GONE); choice = null; } }
    /** The hand let go of the copy at the phone, so it wasn't what was meant. */
    private void declined() { Grabber.What w = Grabber.seen; if (w != null && w.copied > 0) Copied.went(w.copied); }
    private void lift() {
        unchoice();
        if (copy > 0) { if (!asking) { asking = true; int wide = Math.max(540, card.getWidth() / 2), tall = Math.max(960, card.getHeight() / 2); new Thread(() -> { Grabber.What c = Copied.take(this, copy, wide, tall); ui.post(() -> { if (done) return; copy = 0; if (c != null) Grabber.seen = c; lift(); }); }, "copied").start(); } return; }
        Grabber.What w = Grabber.seen;
        if (w != null && (w.shot == null && !w.secret || !w.read || !w.said.has("app")) && Grabber.on != null && SystemClock.uptimeMillis() - (asked == 0 ? asked = SystemClock.uptimeMillis() : asked) < 1500) { ui.postDelayed(this::lift, 40); return; }   // the hand was quicker than the picture
        if (w != null) Grabber.guard(this, w);
        if (w != null && w.shot == null && Grabber.on != null && w.said.has("app")) { var m = card.getWidth() > 0 ? new android.util.Size(card.getWidth(), card.getHeight()) : new android.util.Size(1080, 2340); w.plain(this, m.getWidth() / 2, m.getHeight() / 2); }
        if (w == null || w.shot == null) { tell("{\"t\":\"" + (Grabber.on == null ? "blind" : Grabber.asleep() ? "asleep" : "failed") + "\",\"why\":\"This screen can't be copied.\"}"); if (Grabber.on != null) tell("{\"t\":\"left\"}"); return; }
        w.lifted = have = true; stays = false; if (closed > 0) inHand = (int) (SystemClock.uptimeMillis() - closed); buzz(18); Grabber g = Grabber.on; Runnable off = () -> under(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME)); boolean more = more(w); half = null; reads = more ? new CountDownLatch(1) : null; card.lift(w.shot, more ? () -> read(w, g, off) : off); card.hold(hx, hy);
        talk.execute(() -> { try {
            if (wire == null) return; Grabber.again(this, w); boolean late = w.search != null && w.search.isAlive(); if (!late) what(w);   // the picture needn't wait for the file
            var out = new java.io.ByteArrayOutputStream(); Bitmap soft = w.shot.copy(Bitmap.Config.ARGB_8888, false); int wide = w.paper ? 2400 : 1080; float k = Math.min(1, wide / (float) soft.getWidth());
            (k < 1 ? Bitmap.createScaledBitmap(soft, wide, Math.round(soft.getHeight() * k), true) : soft).compress(Bitmap.CompressFormat.JPEG, 88, out); wire.send(Wire.CARD, out.toByteArray()); if (late) what(w);
        } catch (Exception e) { Log.w(TAG, "what", e); } });
    }
    /** What is being written goes along to one's own laptop, never to another phone. */
    private volatile JSONObject half; private volatile CountDownLatch reads; private boolean stays;
    private boolean more(Grabber.What w) { return Grabber.on != null && !w.secret && !w.paper && w.copied == 0 && (w.said.has("scrolled") || !peer && (w.said.has("chat") || w.said.has("writes"))); }
    /** Android tells nothing about an app that is covered by something to touch. The card covers it now, so for this moment touches go through; behind the home screen it would be too late. */
    private void read(Grabber.What w, Grabber g, Runnable then) {
        CountDownLatch end = reads; getWindow().addFlags(WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE); String app = w.said.optString("app"); boolean scrolled = w.said.has("scrolled");
        new Thread(() -> {
            try { half = g.half(app, scrolled, !peer); } catch (JSONException | RuntimeException e) { Log.w(TAG, "half " + e.getClass().getSimpleName()); }
            end.countDown(); ui.post(() -> { getWindow().clearFlags(WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE); if (!done && !stays) then.run(); });   // let go again while it was read: the app stays in front
        }, "half").start();
    }
    private void what(Grabber.What w) throws Exception {
        if (w.search != null) { w.search.join(peer ? 9000 : w.copied > 0 ? 8000 : 4500); if (peer && w.search.isAlive()) w.said.put("lost", "slow"); }   // without this, only the app would open there
        Shown got = w.secret ? null : w.file; java.io.File f = got == null ? null : got.file;
        if (f != null) w.said.put("file", f.getName()).put("size", f.length()).put("page", got.page);
        List<java.io.File> files = f == null ? List.of() : List.of(f); Several many = w.secret ? null : w.many;
        if (many != null && !peer) { many.tell(w.said); files = many.all.stream().map(Several.One::file).toList(); }
        JSONObject says = new JSONObject(w.said.toString()), more = null; if (reads != null && reads.await(3, TimeUnit.SECONDS)) more = half; half = null; if (more != null) for (var k = more.keys(); k.hasNext(); ) { String n = k.next(); says.put(n, more.get(n)); if (n.equals("url")) w.said.put(n, more.get(n)); }   // only in this message: what the phone keeps doesn't have it
        if (!peer && w.copied == 0 && !w.paper && !w.secret && !Webcam.running() && Links.camera(this, w.said.optString("app"))) says.put("webcam", true);   // a thrown camera app: this phone becomes the laptop's webcam, if the laptop can take that
        wire.send(says.put("t", "what").toString());
        if (files.isEmpty()) return;
        giving = true;
        List<java.io.File> go = files; Thread t = new Thread(() -> { for (java.io.File one : go) if (!give(one)) break; }, "give");
        t.setDaemon(true);
        t.start();
    }
    private volatile boolean giving;
    /** On its own, so that the hand is still heard while a big file travels. */
    private boolean give(java.io.File f) {
        try (var in = new java.io.FileInputStream(f)) {
            byte[] part = new byte[1 << 18];
            for (int n; giving && !done && (n = in.read(part)) > 0; ) wire.send(Wire.DATA, n == part.length ? part : Arrays.copyOf(part, n));
            if (giving && !done) { wire.send("{\"t\":\"endfile\"}"); return true; }
        } catch (Exception e) {
            Log.w(TAG, "give " + e.getClass().getSimpleName());
            tell("{\"t\":\"nofile\"}");
        }
        return false;
    }
    /** Puts another screen right behind this see-through one, while the card still covers everything. */
    private boolean home; private long moving;
    private void under(Intent i) {
        Grabber.What w = Grabber.seen; if (i == null || w == null || w.paper || getPackageManager().getLaunchIntentForPackage(w.said.optString("app")) == null) return;   // an app that could not be brought back stays where it is
        home = i.hasCategory(Intent.CATEGORY_HOME); moving = SystemClock.uptimeMillis(); if (home) w.pause();   // before home, so a video does not turn into a small player
        try { show(this, i.addFlags(Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED)); show(this, new Intent(this, Catch.class)); }
        catch (RuntimeException e) { home = false; Log.w(TAG, "under", e); }
        card.bare(home);
    }
    private void putBack() { Grabber.What w = Grabber.seen; if (w == null) return; if (home) under(getPackageManager().getLaunchIntentForPackage(w.said.optString("app"))); w.play(); }
    private void openHand() { if (opening || done) return; opening = true; buzz(30); stopCamera(); if (ready) openNow(); else card.progress(0); }
    /** Test builds only: plays a made-up hand, like N30,F60,O5 (30 pictures of nothing, 60 of a fist, 5 of an open hand). */
    private volatile boolean pretends;
    private void pretend(String demo) { new Thread(() -> { int n = 0; for (String part : demo.split(",")) for (int k = Integer.parseInt(part.substring(1)); k > 0 && !done && !opening; k--) {
        int shape = "NBFO".indexOf(part.charAt(0)); hand(shape == 0 ? Hand.NOTHING : new Hand(shape, .5f + .3f * (float) Math.sin(n++ / 12f), .5f, .35f, 1)); SystemClock.sleep(33); } }).start(); }
    private void buzz(int ms) { try { getSystemService(Vibrator.class).vibrate(VibrationEffect.createOneShot(ms, 120)); } catch (Exception e) { /* silent */ } }

    private void view() { if (saved.isEmpty()) throw new ActivityNotFoundException(); if (folder != null) { Several.show(this, folder); return; } Uri u = saved.get(0); String type = getContentResolver().getType(u);
        Intent i = new Intent(Intent.ACTION_VIEW).setDataAndType(u, type).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION);
        if ("application/pdf".equals(type) && item.optInt("page") > 1) { startActivity(new Intent(this, Pages.class).setData(u).putExtra("page", item.optInt("page")).putExtra("name", item.optString("label")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION)); return; }   // other readers always start at page 1
        if (item.optInt("at") > 5 && type != null && type.matches("(video|audio)/.*")) { startActivity(new Intent(this, Film.class).setData(u).putExtra("at", item.optInt("at")).putExtra("type", type).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION)); return; }
        if (peer && "application/vnd.android.package-archive".equals(type)) { Toast.makeText(this, "This is an app. It waits in Downloads/Athena until you install it yourself.", Toast.LENGTH_LONG).show(); return; }
        try { startActivity(i); } catch (ActivityNotFoundException e) { startActivity(i.setDataAndType(u, "text/plain".equals(type) ? "text/html" : "*/*")); } }   // e.g. code files, which no app names as its own
    /** Before anything of it opens or shows up among the downloads. No answer is a no. */
    private void wanted() {
        tell("{\"t\":\"asking\"}"); Map<String, Runnable> rows = new LinkedHashMap<>();
        Runnable no = () -> { if (done) return; tell("{\"t\":\"failed\",\"why\":\"It wasn't let in.\"}"); done = true; forget(); ui.postDelayed(this::end, 350); };
        rows.put("Open", () -> { if (done) return; asks = false; for (Uri u : saved) publish(u); openNow(); }); rows.put("Not now", no);
        if (Grabber.on == null || !Choose.ask(Grabber.on, "Open " + Let.what(item) + "?", rows, no, Let.PATIENCE)) no.run();
    }
    private void openNow() { if (asks) { wanted(); return; } card.progress(-1); card.open(() -> {
        String kind = item.optString("send"), why = null, how = "itself";
        try {
            boolean writes = !peer && item.optJSONObject("mail") != null && Links.write(this, item.getJSONObject("mail"), item.optString("url"));
            if (!writes && item.has("mail")) stays();
            String[] gone = !writes && kind.equals("link") && !item.getString("url").startsWith("athena:") ? Links.missing(this, item.getString("url")) : null;
            if (writes) { /* it is open */ }
            else if (kind.equals("link") && item.getString("url").startsWith("athena:notes/")) { String[] at = item.getString("url").split("/"); startActivity(Notes.at(this, Uri.decode(at[1]), Integer.parseInt(at[2]), at[3].equals("Cute"))); }
            else if (kind.equals("link") && item.getString("url").startsWith("athena:call")) startActivity(new Intent(this, Talk.class).setData(Uri.parse(item.getString("url"))).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            else if (gone != null) { how = "missing"; ask(gone[0], gone[1], item.getString("url")); }
            else if (kind.equals("link")) { String url = item.getString("url"), to = item.has("chat") || Links.tells(this, url) ? Links.chat(this, url) : null; JSONObject chat = item.has("chat") ? item.getJSONObject("chat") : new JSONObject(); String at = to != null && Chat.exact(to, chat.optString("id")) != null ? "" : Links.open(this, url, item.optString("title"), item.optString("words")); if (to != null && !"same place".equals(at)) chat(to, chat); else said(Links.only(this, at, url)); }
            else if (kind.equals("app")) { Intent app = getPackageManager().getLaunchIntentForPackage(Links.app(this, item.optString("app"), item.optString("name")));
                if (app != null) { startActivity(app); talk.execute(this::forget); if (item.has("chat") && Links.chats(this, app.getComponent().getPackageName())) chat(app.getComponent().getPackageName(), item.getJSONObject("chat")); else said(Links.only(this, "app home " + app.getComponent().getPackageName(), null)); } else { how = "missing"; ask(item.optString("name"), item.optBoolean("store", true) ? item.optString("app").split(" ")[0] : "", null); } }
            else if (kind.equals("text")) { getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("Thrown", item.getString("text"))); Typed.into(this, item.getString("text")); }
            else if (kind.equals("tabs")) { Tabs.open(this, item.optJSONArray("urls"), item.optInt("front"), ok -> landed(ok ? null : "Not every tab opened there.", "itself")); return; }
            else view();
        } catch (ActivityNotFoundException e) { why = kind.equals("files") ? "No app on this phone opens this. It is saved in Downloads." : "This phone doesn't have this app."; } catch (Exception e) { Log.e(TAG, "open " + e.getClass().getSimpleName()); why = "This phone could not open it."; }
        landed(why, how);
    }); }
    /** Tells the other side, which only then lets go of it, and leaves. */
    private void landed(String why, String how) {
        tell(why == null ? "{\"t\":\"opened\",\"how\":\"" + how + "\"}" : "{\"t\":\"failed\",\"why\":" + JSONObject.quote(why) + "}"); if (why == null && how.equals("itself")) { if (!item.optString("send").equals("files")) Tune.follow(getApplicationContext(), item); Recent.received(this, item, saved, peer); } done = true; if (!how.equals("missing")) ui.postDelayed(this::end, 350);
        if (!peer && why == null && item.optBoolean("all") && !item.optString("url").startsWith("athena:")) Everyone.pass(this, item, saved);
    }

    /** The app is not on this phone. Nothing is installed by itself: this only leads to the store. */
    /** The very chat in the app. Without its own number the app stays where it opened: several chats can have the same name, so nobody looks for one. */
    private void chat(String app, JSONObject what) {
        Context all = getApplicationContext(); String typed = peer || item.optString("typed").trim().isEmpty() ? null : item.optString("typed");
        Intent exact = Chat.exact(app, what.optString("id"));
        if (exact != null) try { startActivity(exact.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP)); if (typed != null) Chat.write(app, what.optString("name").trim(), typed, () -> stays(all)); return; } catch (RuntimeException e) { Log.w(TAG, "no chat by number"); Intent home = getPackageManager().getLaunchIntentForPackage(app); if (home != null) startActivity(home); }
        Toast.makeText(all, "The app is open, but it couldn't be told exactly which chat it was.", Toast.LENGTH_LONG).show();
        if (typed != null) stays();
    }
    private void stays() { stays(getApplicationContext()); }
    private void said(String what) { if (what != null) Toast.makeText(getApplicationContext(), what, Toast.LENGTH_LONG).show(); }
    private static void stays(Context c) { new Handler(Looper.getMainLooper()).post(() -> Toast.makeText(c, "What you wrote couldn't be put in here. It is still on the laptop.", Toast.LENGTH_LONG).show()); }
    private void ask(String name, String app, String page) {
        float d = getResources().getDisplayMetrics().density; int pad = (int) (22 * d);
        var sheet = new android.widget.LinearLayout(this); sheet.setOrientation(android.widget.LinearLayout.VERTICAL); sheet.setPadding(pad, pad, pad, (int) (34 * d));
        var paper = new android.graphics.drawable.GradientDrawable(); paper.setColor(0xFFF7F5F0); float R = 28 * d; paper.setCornerRadii(new float[]{R, R, R, R, 0, 0, 0, 0});
        var t = new android.widget.TextView(this); t.setText(name + (getResources().getConfiguration().smallestScreenWidthDp >= 600 ? " isn't on this device" : " isn't on this phone")); t.setTextSize(20); t.setTextColor(0xFF23211D); t.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL)); t.setPadding(0, 0, 0, (int) (14 * d)); sheet.addView(t);
        if (!app.isEmpty() || saved.isEmpty()) button(sheet, app.isEmpty() ? "Find it in the store" : "Install", true, () -> Links.store(this, app, name));
        if (page != null) button(sheet, "Open the website", false, () -> Links.open(this, page));
        if (!saved.isEmpty()) button(sheet, "See the picture", app.isEmpty(), this::view);
        if (app.isEmpty() && !saved.isEmpty()) button(sheet, "Find it in the store", false, () -> Links.store(this, app, name));   // most likely an app only laptops have
        button(sheet, "Not now", false, () -> {});
        var all = foot = new android.widget.ScrollView(this); all.addView(sheet); all.setBackground(paper); all.setElevation(24 * d);   // it scrolls on a phone that lies on its side
        addContentView(all, new android.widget.FrameLayout.LayoutParams(wide(), -2, android.view.Gravity.BOTTOM | android.view.Gravity.CENTER_HORIZONTAL)); all.setTranslationY(400 * d); all.animate().translationY(0).setDuration(280).setInterpolator(new android.view.animation.DecelerateInterpolator(2)).start();
        ui.postDelayed(this::end, 120_000);
    }
    private android.widget.ScrollView foot; private ImageAnalysis sight;
    private int wide() { return Room.px(this, Math.min(getResources().getConfiguration().screenWidthDp, 520)); }
    /** Unfolded in the middle of a throw: the card, the line and the question stay, and the camera learns which way is up. */
    @Override public void onConfigurationChanged(android.content.res.Configuration c) {
        super.onConfigurationChanged(c); if (foot != null) { var p = foot.getLayoutParams(); p.width = wide(); foot.setLayoutParams(p); }
        if (sight != null) sight.setTargetRotation(getWindowManager().getDefaultDisplay().getRotation());
    }
    private void button(android.widget.LinearLayout in, String text, boolean main, Runnable go) {
        float d = getResources().getDisplayMetrics().density; var b = new android.widget.TextView(this); b.setText(text); b.setTextSize(17); b.setGravity(android.view.Gravity.CENTER); b.setTextColor(main ? 0xFFFFFFFF : 0xFF23211D); b.setClickable(true); b.setFocusable(true);
        var g = new android.graphics.drawable.GradientDrawable(); g.setCornerRadius(16 * d); g.setColor(main ? 0xFF2546E8 : 0xFFE9E5DB); b.setBackground(g); var p = new android.widget.LinearLayout.LayoutParams(-1, (int) (52 * d)); p.topMargin = (int) (8 * d); in.addView(b, p);
        b.setOnClickListener(v -> { try { go.run(); } catch (RuntimeException e) { Toast.makeText(this, "That didn't open", Toast.LENGTH_SHORT).show(); } end(); });
    }
    private void stopCamera() { if (cameras != null) { cameras.unregisterAvailabilityCallback(free); cameras = null; } if (camera != null) { camera.unbindAll(); camera = null; } }
    private void end() { if (isFinishing()) return; done = true; if (sure != null) { sure.stop(); sure = null; } Grabber.seen = null; stopCamera(); finish(); overridePendingTransition(0, 0); }
    private boolean away;
    @Override protected void onStart() { super.onStart(); away = false; }
    @Override protected void onStop() { super.onStop(); away = true; if (SystemClock.uptimeMillis() - moving < 4000) ui.postDelayed(this::gone, 2500); else gone(); }   // while the home screen slides in behind, it may be out of sight for a moment
    private void gone() { if (!away || opening || sure != null) return; if (!done) tell("{\"t\":\"left\"}"); ui.postDelayed(this::end, 100); }
    @Override protected void onDestroy() {
        done = true; if (!isChangingConfigurations()) key = ""; if (withPhone == this) withPhone = null; stopCamera(); ui.removeCallbacksAndMessages(null); talk.execute(() -> { if (wire != null) wire.close(); }); talk.shutdown();
        eyes.execute(Warm::rest); eyes.shutdown(); super.onDestroy();
    }
}
