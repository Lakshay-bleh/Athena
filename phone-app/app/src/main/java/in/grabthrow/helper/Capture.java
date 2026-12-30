package in.grabthrow.helper;
import android.content.Intent;
import android.graphics.*;
import android.os.*;
import android.util.Log;
import android.view.*;
import android.widget.*;
import androidx.activity.ComponentActivity;
import androidx.camera.core.*;
import androidx.camera.lifecycle.ProcessCameraProvider;
import com.google.mlkit.vision.common.InputImage;
import com.google.mlkit.vision.text.*;
import com.google.mlkit.vision.text.latin.TextRecognizerOptions;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

/** Takes a picture of a page on paper and reads its printed text, here on the phone. The page is then thrown like any other screen: shortcut, fist, open hand. The camera runs only until the picture is taken. */
public class Capture extends ComponentActivity {
    private static volatile Capture on;
    private final Handler ui = new Handler(Looper.getMainLooper()); private final ExecutorService work = Executors.newSingleThreadExecutor();
    private ProcessCameraProvider camera; private ImageCapture shutter; private androidx.camera.core.Camera now; private TextRecognizer reader; private boolean back = true, lamp, asText = true, reading;
    private Bitmap page; private List<Paper.Part> parts = new ArrayList<>(); private Sheet sheet; private FrameLayout all; private TextView hint; private LinearLayout bar, small, kind; private float d, sure; private int turn; private static final float SURE = .72f;   // the same as in bring.py on the laptop

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b); d = getResources().getDisplayMetrics().density; getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        all = new FrameLayout(this); all.setBackgroundColor(0xFF23211D); sheet = new Sheet(); all.addView(sheet, new FrameLayout.LayoutParams(-1, -1));
        LinearLayout low = new LinearLayout(this); low.setOrientation(LinearLayout.VERTICAL); low.setGravity(Gravity.CENTER_HORIZONTAL); hint = new TextView(this); hint.setTextColor(Color.WHITE); hint.setTextSize(16); hint.setGravity(Gravity.CENTER); hint.setPadding((int) (28 * d), 0, (int) (28 * d), (int) (14 * d)); low.addView(hint);
        kind = new LinearLayout(this); kind.setGravity(Gravity.CENTER); kind.setPadding(0, 0, 0, (int) (10 * d)); low.addView(kind);
        small = new LinearLayout(this); small.setGravity(Gravity.CENTER); small.setPadding(0, 0, 0, (int) (10 * d)); low.addView(small); bar = new LinearLayout(this); bar.setGravity(Gravity.CENTER); low.addView(bar); all.addView(low, new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM)); this.low = low;
        all.setOnApplyWindowInsetsListener((v, i) -> { boolean flat = Room.flat(this); low.setPadding(0, flat ? i.getSystemWindowInsetTop() : 0, flat ? i.getSystemWindowInsetRight() : 0, i.getSystemWindowInsetBottom() + (int) ((flat ? 0 : 18) * d)); sheet.top = i.getSystemWindowInsetTop() + 8 * d; low.post(this::fit); return i; });
        low.addOnLayoutChangeListener((v, l, t, r, x, a, e, f, g) -> fit());
        setContentView(all); place(); reader = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS);
        var old = getPreferences(MODE_PRIVATE); book = old.getString("book", ""); next = old.getInt("next", 1); last = old.getLong("last", 0);
        if (BuildConfig.DEBUG) Plane.slow = getIntent().getFloatExtra("slow", 1);
        String file = BuildConfig.DEBUG ? getIntent().getStringExtra("file") : null;
        if (file != null) { Bitmap p = BitmapFactory.decodeFile(file); if (p != null) took(p); return; }
        if (checkSelfPermission(android.Manifest.permission.CAMERA) == android.content.pm.PackageManager.PERMISSION_GRANTED) live(); else requestPermissions(new String[]{android.Manifest.permission.CAMERA}, 1);
    }
    private LinearLayout low; private ImageAnalysis eye;
    /** The buttons lie below the page, or beside it on a phone that is held on its side. */
    private void place() { boolean flat = Room.flat(this); low.setGravity(flat ? Gravity.CENTER : Gravity.CENTER_HORIZONTAL); low.setLayoutParams(new FrameLayout.LayoutParams(flat ? (int) (240 * d) : -1, flat ? -1 : -2, flat ? Gravity.END : Gravity.BOTTOM)); bar.setOrientation(flat ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL); buttons(); }
    private void fit() { boolean flat = Room.flat(this); sheet.low = flat ? 14 * d : low.getHeight() + 14 * d; sheet.side = flat ? low.getWidth() : 0; sheet.invalidate(); }
    @Override public void onConfigurationChanged(android.content.res.Configuration c) {
        super.onConfigurationChanged(c); d = getResources().getDisplayMetrics().density; place(); all.requestApplyInsets();
        int up = getWindowManager().getDefaultDisplay().getRotation(); if (eye != null) eye.setTargetRotation(up); if (shutter != null) shutter.setTargetRotation(up);   // else the page would lie on its side
    }
    @Override public void onRequestPermissionsResult(int n, String[] p, int[] got) { super.onRequestPermissionsResult(n, p, got); if (got.length > 0 && got[0] == 0) live(); else { hint.setText("Athena needs the camera to see the page."); buttons(); } }
    @Override protected void onResume() { super.onResume(); on = this; if (page == null && !reading && shutter != null && camera != null && !camera.isBound(shutter)) live(); }   // a throw took the camera for the hand
    @Override protected void onStop() { super.onStop(); if (on == this) on = null; }
    @Override protected void onDestroy() { super.onDestroy(); if (on == this) on = null; if (camera != null) camera.unbindAll(); ui.removeCallbacksAndMessages(null); land(); work.execute(() -> { reader.close(); }); work.shutdown(); }

    /** The camera sees the page. */
    private void live() {
        page = null; scanned = ""; parts = new ArrayList<>(); asText = true; reading = false; turn++; since = SystemClock.uptimeMillis(); sheet.pic = null; hold(); buttons(); sheet.invalidate(); int mine = turn;
        var ask = ProcessCameraProvider.getInstance(this);
        ask.addListener(() -> { try {
            if (isFinishing() || mine != turn) return; camera = ask.get(); camera.unbindAll();
            CameraSelector side = back ? CameraSelector.DEFAULT_BACK_CAMERA : CameraSelector.DEFAULT_FRONT_CAMERA; if (!camera.hasCamera(side)) { back = !back; side = back ? CameraSelector.DEFAULT_BACK_CAMERA : CameraSelector.DEFAULT_FRONT_CAMERA; }
            shutter = new ImageCapture.Builder().setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY).build();
            eye = new ImageAnalysis.Builder().setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).setResolutionSelector(new androidx.camera.core.resolutionselector.ResolutionSelector.Builder().setResolutionStrategy(new androidx.camera.core.resolutionselector.ResolutionStrategy(new android.util.Size(1280, 960), androidx.camera.core.resolutionselector.ResolutionStrategy.FALLBACK_RULE_CLOSEST_LOWER_THEN_HIGHER)).build()).build();
            eye.setAnalyzer(work, i -> { try (i) { Bitmap p = upright(i); ui.post(() -> { if (mine == turn && page == null) { if (told != mine) { told = mine; Log.i(Catch.TAG, "camera sees after " + (SystemClock.uptimeMillis() - since) + " ms, " + (SystemClock.uptimeMillis() - sent) + " since sending"); } sheet.pic = p; sheet.invalidate(); } }); } });
            now = camera.bindToLifecycle(this, side, shutter, eye); if (lamp && now.getCameraInfo().hasFlashUnit()) now.getCameraControl().enableTorch(true); buttons();
        } catch (Exception e) { Log.w(Catch.TAG, "camera", e); hint.setText("The camera didn't start. Close other camera apps and try again."); } }, getMainExecutor());
    }
    private void hold() { hint.setText(!scan.isEmpty() ? "Page " + (scan.size() + 1) + " for the laptop\nHold the phone over the page" : booklet() ? "Page " + next + " of your booklet\nHold the phone over the page" : "Hold the phone over the page"); }
    private static Bitmap upright(ImageProxy i) { Matrix m = new Matrix(); m.postRotate(i.getImageInfo().getRotationDegrees()); Bitmap b = i.toBitmap(); return Bitmap.createBitmap(b, 0, 0, b.getWidth(), b.getHeight(), m, true); }
    private void take() {
        if (shutter == null || reading) return; reading = true; hint.setText("Hold still"); buttons();
        shutter.takePicture(work, new ImageCapture.OnImageCapturedCallback() {
            @Override public void onCaptureSuccess(ImageProxy i) { try (i) { Bitmap b = upright(i); ui.post(() -> took(b)); } catch (RuntimeException | OutOfMemoryError e) { ui.post(Capture.this::missed); } }
            @Override public void onError(ImageCaptureException e) { Log.w(Catch.TAG, "picture", e); ui.post(Capture.this::missed); }
        });
    }
    private long since, sent; private int told;
    private void missed() { reading = false; hint.setText("That didn't work. Try again."); buttons(); }
    private void took(Bitmap b) {
        if (camera != null) camera.unbindAll(); now = null; float k = Math.min(1, 3000f / Math.max(b.getWidth(), b.getHeight())); page = k < 1 ? Bitmap.createScaledBitmap(b, Math.round(b.getWidth() * k), Math.round(b.getHeight() * k), true) : b;
        sheet.pic = page; reading = true; hint.setText("Reading"); buttons(); sheet.invalidate(); read(0, 0, null, 0, 0);
    }
    /** Held flat over a table, a phone doesn't know which way is up. So a page with hardly any text is tried the other ways round too, and the one with the most words stays. */
    private void read(int step, int most, List<Paper.Part> best, int way, float how) {
        int mine = turn; Bitmap b = turned(page, step * 90);
        reader.process(InputImage.fromBitmap(b, 0)).addOnCompleteListener(done -> {
            if (mine != turn || isFinishing()) return; List<Paper.Part> found = new ArrayList<>(); int words = 0; float sum = 0; int all = 0;
            if (done.isSuccessful()) for (Text.TextBlock t : done.getResult().getTextBlocks()) { Rect r = t.getBoundingBox(); if (r == null) continue; List<String> l = new ArrayList<>(); for (Text.Line x : t.getLines()) { l.add(x.getText()); int n = x.getText().length(); sum += x.getConfidence() * n; all += n; if (Math.abs(x.getAngle()) < 40) for (String w : x.getText().split("\\s+")) if (w.length() > 2) words++; } found.add(new Paper.Part(l, r.left, r.top, r.right, r.bottom)); }
            boolean more = words > most; List<Paper.Part> top = more || best == null ? found : best; int side = more ? step : way, high = Math.max(words, most); float is = more || best == null ? all == 0 ? 0 : sum / all : how;
            if (high < 12 && step < 3) { read(step + 1, high, top, side, is); return; }
            page = turned(page, side * 90); parts = high == 0 ? new ArrayList<>() : top; sheet.pic = page; reading = false; asText = !parts.isEmpty(); sure = is; Log.i(Catch.TAG, "page: " + high + " words, sure " + is); ready();
        });
    }
    private static Bitmap turned(Bitmap b, int by) { if (by == 0) return b; Matrix m = new Matrix(); m.postRotate(by); return Bitmap.createBitmap(b, 0, 0, b.getWidth(), b.getHeight(), m, true); }
    private void ready() { hint.setText(parts.isEmpty() ? "No text found, so it goes as a picture." : asText && !print() ? "Handwriting. The laptop reads it afterwards." : asText ? "Tap a paragraph to leave it out." : "The whole page goes as a picture."); buttons(); sheet.invalidate(); }

    private boolean print() { return sure >= SURE; }
    private void buttons() {
        bar.removeAllViews(); small.removeAllViews(); kind.removeAllViews(); if (sending) return;
        if (page == null) {
            if (reading) return; if (!scan.isEmpty()) { pill(small, "Start over", false, () -> { scan.clear(); live(); }); pill(small, scan.size() == 1 ? "Send 1 page" : "Send " + scan.size() + " pages", false, this::toLaptop); } else if (booklet()) pill(small, "New booklet", false, () -> { book = ""; next = 1; keep(); live(); });
            pill(back ? "Front camera" : "Back camera", false, () -> { back = !back; live(); }); if (now != null) pill("Take it", true, this::take);
            if (now != null && now.getCameraInfo().hasFlashUnit()) pill(lamp ? "Light off" : "Light", false, () -> { lamp = !lamp; now.getCameraControl().enableTorch(lamp); buttons(); });
        } else if (!reading) {
            if (!parts.isEmpty() && scan.isEmpty()) { pill(kind, "Text", asText, () -> { asText = true; ready(); }); pill(kind, "Picture", !asText, () -> { asText = false; ready(); }); }
            if (scan.size() + 1 < MOST) pill(small, "One more page", false, () -> { gather(); live(); }); if (scan.isEmpty()) pill(small, "To my notebook", false, this::send);
            pill("Again", false, this::live); pill("To the laptop", true, this::toLaptop);
        }
    }
    private void pill(String t, boolean main, Runnable go) { pill(bar, t, main, go); }
    private void pill(LinearLayout bar, String t, boolean main, Runnable go) {
        TextView v = new TextView(this); v.setText(t); v.setTextSize(17); v.setTextColor(main ? Color.WHITE : 0xFF23211D); v.setPadding((int) (20 * d), (int) (13 * d), (int) (20 * d), (int) (13 * d)); var g = new android.graphics.drawable.GradientDrawable(); g.setCornerRadius(26 * d); g.setColor(main ? 0xFF2546E8 : 0xFFF7F5F0); v.setBackground(g); v.setClickable(true); v.setFocusable(true);
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-2, -2); int above = bar.getOrientation() == LinearLayout.VERTICAL ? (int) (10 * d) : 0; p.setMargins((int) (6 * d), above, (int) (6 * d), 0); bar.addView(v, p); v.setOnClickListener(x -> go.run());
    }

    /** Pages for the window in front on the laptop. They are gathered here first and go there together, see scan.py. */
    private static final int MOST = 30; private final List<Future<byte[]>> scan = new ArrayList<>(); private String scanned = "";
    private void gather() { Bitmap p = page; scan.add(work.submit(() -> { var out = new java.io.ByteArrayOutputStream(); p.compress(Bitmap.CompressFormat.JPEG, 90, out); return out.toByteArray(); })); }
    private void toLaptop() {
        if (sending || reading) return; if (!Door.known(this)) { hint.setText("Scan the laptop's code first, so that the two know each other."); return; }
        boolean mine = page != null; if (mine) gather(); if (scan.isEmpty()) return;
        if (scanned.isEmpty()) scanned = String.format("%016x", new java.security.SecureRandom().nextLong()); String id = scanned; List<Future<byte[]>> all = new ArrayList<>(scan); sending = true; buttons(); hint.setText(all.size() == 1 ? "Sending the page" : "Sending " + all.size() + " pages");
        new Thread(() -> { JSONObject[] said = {null}; try { List<byte[]> pages = new ArrayList<>(); for (Future<byte[]> f : all) pages.add(f.get()); Door.bring(this, new JSONObject().put("t", "scan").put("id", id).put("pages", pages.size()), pages, (s, p) -> said[0] = s); } catch (Exception | OutOfMemoryError e) { Log.w(Catch.TAG, "scan", e); }
            boolean ok = said[0] != null && said[0].optBoolean("ok"); String text = said[0] == null || !said[0].has("ok") ? Door.AWAY : said[0].optString(ok ? "how" : "why");
            ui.post(() -> { sending = false; if (isFinishing()) return; if (ok) { scan.clear(); scanned = ""; Toast.makeText(this, text, Toast.LENGTH_LONG).show(); live(); } else { if (mine) scan.remove(scan.size() - 1); buttons(); hint.setText(text); } });   // nothing is lost: the pages stay here for another try
        }, "scan").start();
    }

    /** Pages sent one after the other belong together: one booklet, until "New booklet" or a quarter of an hour without a page. */
    private String book = ""; private int next = 1; private long last; private boolean sending;
    private boolean booklet() { if (System.currentTimeMillis() - last > 15 * 60_000L) { book = ""; next = 1; } return next > 1; }
    private void keep() { getPreferences(MODE_PRIVATE).edit().putString("book", book).putInt("next", next).putLong("last", last).apply(); }
    private void send() { send(0, 0); }
    /** The page becomes a paper plane and flies to the laptop. vx, vy: how it was flicked, in screen heights a second. Meanwhile the page is on its way, and the camera wakes up for the next one. */
    private void send(float vx, float vy) {
        if (sending || plane != null || page == null || reading) return; if (!scan.isEmpty()) { toLaptop(); return; }
        if (!Door.known(this)) { hint.setText("Scan the laptop's code first, so that the two know each other. Then send again."); return; }
        booklet(); if (book.isEmpty()) { book = String.format("%016x", new java.security.SecureRandom().nextLong()); last = System.currentTimeMillis(); }
        JSONObject w; try { w = about(page).put("book", book).put("page", next); } catch (JSONException e) { hint.setText("This page could not be sent. Try again."); return; }
        Sent it = new Sent(page, parts, asText, sure, next); next++; last = System.currentTimeMillis(); keep();   // the number is taken now: a second page, even from a screen opened anew, never replaces this one
        long t0 = sent = SystemClock.uptimeMillis(); sending = true; Door.Early early = null;
        if (android.animation.ValueAnimator.areAnimatorsEnabled() && sheet.at.width() > 1) {
            RectF at = new RectF(sheet.at); at.offset(0, sheet.up); Plane p = plane = Plane.of(this, page, at, vx, vy); it.flat = p.whole; all.addView(p, new FrameLayout.LayoutParams(-1, -1)); sheet.animate().cancel();
            p.fly(() -> { sheet.setAlpha(0); sheet.up = 0; live(); if (sending) hint.setText("Sending page " + it.n); }, () -> { Log.i(Catch.TAG, "plane: " + p.frames + " pictures, slowest " + p.slowest + " ms"); if (isFinishing()) return; buzz(); sheet.animate().alpha(1).setDuration(160); away = true; if (it.bad != null) comesBack(it); else if (!sending) land(); });
            early = () -> { float k = Math.min(1, 620f / it.flat.getWidth()); var o = new java.io.ByteArrayOutputStream(); Plane.small(it.flat, k).compress(Bitmap.CompressFormat.JPEG, 80, o);
                return new JSONObject().put("book", w.opt("book")).put("page", it.n).put("speed", -vy).put("side", vx).put("picture", android.util.Base64.encodeToString(o.toByteArray(), android.util.Base64.NO_WRAP)).put("in", Math.max(0, p.leaves() - SystemClock.uptimeMillis())); };
        }
        away = false; if (plane == null) { live(); sheet.setAlpha(1); } else buttons(); hint.setText("Sending page " + it.n); Door.Early e = early;
        new Thread(() -> { String why; try { why = Door.bring(this, e, w, () -> { var out = new java.io.ByteArrayOutputStream(); it.page.compress(Bitmap.CompressFormat.JPEG, 90, out); return out.toByteArray(); }); }
            catch (Exception | OutOfMemoryError x) { Log.w(Catch.TAG, "page", x); why = "This page could not be sent. Try again."; }
            String bad = why; ui.post(() -> { Log.i(Catch.TAG, "page " + it.n + (bad == null ? " arrived after " : " not sent after ") + (SystemClock.uptimeMillis() - t0) + " ms"); if (bad == null) arrived(it); else { it.bad = bad; if (next == it.n + 1 && getPreferences(MODE_PRIVATE).getInt("next", 0) == next && book.equals(getPreferences(MODE_PRIVATE).getString("book", ""))) { next = it.n; keep(); } if (away || plane == null) comesBack(it); } });
        }, "send").start();
    }
    /** A page on its way. It stays here until the laptop has it. */
    private static final class Sent { final Bitmap page; final List<Paper.Part> parts; final boolean asText; final float sure; final int n; String bad; Bitmap flat; Sent(Bitmap p, List<Paper.Part> l, boolean t, float s, int n) { page = p; parts = l; asText = t; sure = s; this.n = n; } }
    private Plane plane; private boolean away;
    private void arrived(Sent it) { sending = false; if (isFinishing()) return; Toast.makeText(this, "Page " + it.n + " is on the laptop", Toast.LENGTH_SHORT).show(); hold(); buttons(); if (away) land(); }
    private void land() { if (plane != null) { plane.stop(); plane = null; } }
    private void comesBack(Sent it) {
        if (isFinishing()) return; turn++; if (camera != null) camera.unbindAll(); now = null; page = it.page; parts = it.parts; asText = it.asText; sure = it.sure; reading = false;
        Runnable here = () -> { sending = false; sheet.animate().cancel(); sheet.setAlpha(1); sheet.pic = page; sheet.invalidate(); land(); hint.setText(it.bad); buttons(); };
        if (plane == null) { here.run(); return; } sheet.animate().cancel(); sheet.setAlpha(0); hint.setText(""); plane.comeBack(here);
    }
    private void buzz() { try { getSystemService(Vibrator.class).vibrate(VibrationEffect.createOneShot(22, 110)); } catch (Exception e) { /* silent */ } }
    /** What the laptop has to know about the page. */
    private JSONObject about(Bitmap p) throws JSONException {
        String t = asText ? Paper.text(parts, true) : ""; JSONObject w = new JSONObject().put("paper", t.isEmpty() ? "picture" : "text"); if (t.isEmpty()) return w;
        JSONArray on = new JSONArray(), every = new JSONArray(); float W = p.getWidth(), H = p.getHeight(); for (Paper.Part x : Paper.order(parts)) { JSONArray b = new JSONArray(List.of(x.l / W, x.t / H, x.r / W, x.b / H)); every.put(b); if (x.on) on.put(b); }
        return w.put("text", t.length() > 400_000 ? t.substring(0, 400_000) : t).put("sure", sure).put("boxes", on).put("texts", every);
    }

    /** The laptop pressed its shortcut while this is in front: the page is what gets thrown. False when this screen isn't open. */
    static boolean gives(Grabber.What w) {
        Capture c = on; if (c == null) return false;
        try {
            w.paper = true; w.read = true; w.said.put("app", c.getPackageName()).put("label", "Page"); Bitmap p = c.page;
            if (p == null || c.reading) { w.said.put("paper", p == null ? "none" : "reading"); w.shot = Bitmap.createBitmap(540, 720, Bitmap.Config.ARGB_8888); w.shot.eraseColor(0xFFF1EEE6); return true; }
            JSONObject a = c.about(p); for (Iterator<String> k = a.keys(); k.hasNext(); ) { String name = k.next(); w.said.put(name, a.get(name)); }
            w.shot = p;
        } catch (JSONException e) { return false; }
        return true;
    }
    private final class Sheet extends View {
        Bitmap pic; float top, low, side, up; private VelocityTracker speed; private float x0, y0; private final Paint in = new Paint(Paint.FILTER_BITMAP_FLAG), box = new Paint(Paint.ANTI_ALIAS_FLAG); private final RectF at = new RectF();
        Sheet() { super(Capture.this); setContentDescription("The page"); }
        @Override protected void onDraw(Canvas c) {
            if (pic == null) return; float w = getWidth() - side, h = Math.max(1, getHeight() - top - low), k = Math.min(w / pic.getWidth(), h / pic.getHeight()); at.set((w - pic.getWidth() * k) / 2, top + (h - pic.getHeight() * k) / 2, (w + pic.getWidth() * k) / 2, top + (h + pic.getHeight() * k) / 2); c.translate(0, up); c.drawBitmap(pic, null, at, in);
            if (page == null || !asText || !print()) return;
            for (Paper.Part p : parts) { RectF r = new RectF(at.left + p.l * k - 4 * d, at.top + p.t * k - 4 * d, at.left + p.r * k + 4 * d, at.top + p.b * k + 4 * d); box.setStyle(Paint.Style.FILL); box.setColor(p.on ? 0x302546E8 : 0xB023211D); c.drawRoundRect(r, 6 * d, 6 * d, box); if (p.on) { box.setStyle(Paint.Style.STROKE); box.setStrokeWidth(1.5f * d); box.setColor(0xFF2546E8); c.drawRoundRect(r, 6 * d, 6 * d, box); } }
        }
        @Override public boolean onTouchEvent(MotionEvent e) {
            boolean can = page != null && !reading && !sending;   // flicked upwards, the page flies off at once
            if (e.getAction() == MotionEvent.ACTION_DOWN) { x0 = e.getX(); y0 = e.getY(); if (speed != null) speed.recycle(); speed = VelocityTracker.obtain(); } if (speed == null) return true; speed.addMovement(e); float dy = e.getY() - y0;
            if (e.getAction() == MotionEvent.ACTION_MOVE) { if (can && dy < -10 * d) { up = dy * .75f; invalidate(); } return true; }
            if (e.getAction() == MotionEvent.ACTION_CANCEL) { rest(); return true; } if (e.getAction() != MotionEvent.ACTION_UP) return true;
            speed.computeCurrentVelocity(1000); float vx = speed.getXVelocity() / getHeight(), vy = speed.getYVelocity() / getHeight(); speed.recycle(); speed = null;
            float took = Math.max(1, e.getEventTime() - e.getDownTime()) / 1000f; if (took < .3f && vy > dy / took / getHeight()) { vx = (e.getX() - x0) / took / getHeight(); vy = dy / took / getHeight(); }   // a flick so short that Android has too few points for its speed
            if (can && dy < -44 * d && vy < -.55f && Math.abs(vx) < -vy * 1.3f) { send(vx, vy); if (plane == null) up = 0; return true; } if (Math.hypot(e.getX() - x0, dy) > 12 * d) { rest(); return true; }
            if (page == null || !asText || !print() || at.width() < 1) return true; float x = (e.getX() - at.left) * page.getWidth() / at.width(), y = (e.getY() - at.top) * page.getHeight() / at.height(); Paper.Part hit = null;
            for (Paper.Part p : parts) if (x >= p.l - 20 && x <= p.r + 20 && y >= p.t - 20 && y <= p.b + 20 && (hit == null || (p.r - p.l) * (p.b - p.t) < (hit.r - hit.l) * (hit.b - hit.t))) hit = p;
            if (hit == null) return true; int left = 0; for (Paper.Part p : parts) if (p.on) left++; if (hit.on && left == 1) for (Paper.Part p : parts) p.on = true; else hit.on = !hit.on;   // nothing left to throw makes no sense, so all come back
            performClick(); invalidate(); return true;
        }
        private void rest() { var a = android.animation.ValueAnimator.ofFloat(up, 0).setDuration(180); a.addUpdateListener(v -> { up = (float) v.getAnimatedValue(); invalidate(); }); a.start(); }
        @Override public boolean performClick() { return super.performClick(); }
    }
}
