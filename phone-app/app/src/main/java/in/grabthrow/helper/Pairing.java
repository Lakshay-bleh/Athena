package in.grabthrow.helper;

import android.Manifest;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Matrix;
import android.os.Bundle;
import android.util.Log;
import android.util.Size;
import android.view.Gravity;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import androidx.activity.ComponentActivity;
import androidx.camera.core.CameraSelector;
import androidx.camera.core.ImageAnalysis;
import androidx.camera.core.ImageProxy;
import androidx.camera.lifecycle.ProcessCameraProvider;
import com.google.zxing.BarcodeFormat;
import com.google.zxing.BinaryBitmap;
import com.google.zxing.RGBLuminanceSource;
import com.google.zxing.ReaderException;
import com.google.zxing.WriterException;
import com.google.zxing.common.BitMatrix;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import com.google.zxing.qrcode.QRCodeWriter;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONObject;

/** Connects this phone with a laptop, another phone or a TV: one shows its code, the other scans it, and it doesn't matter which. Both then keep a key of their own, so this is needed only once.
 * Below the two stands everything that is connected. */
public class Pairing extends ComponentActivity {
    static volatile Pairing open;
    /** A code is replaced after so many ms, and after so many wrong secrets. */
    private static final int LIFE = 300_000, TRIES = 5;

    private final ExecutorService eye = Executors.newSingleThreadExecutor();
    private Invite mine;
    private ImageView picture;
    private TextView title, says, other, guest, show, scan, letters;
    private LinearLayout list, tabs;
    private final java.util.Map<String, Boolean> there = new java.util.HashMap<>();
    private final Runnable old = this::renew;
    private boolean seen;
    private int wrong;
    private ProcessCameraProvider camera;
    private LinearLayout page, words;
    private ImageAnalysis eyes;
    private boolean scanning;
    private volatile boolean busy, done;

    /** For a laptop that shows its code already, so this screen begins with the camera. */
    static android.content.Intent laptop(android.content.Context c) { return new android.content.Intent(c, Pairing.class).putExtra("laptop", true); }

    /** Good for one phone, as long as the code is on the screen. */
    synchronized byte[] secret() { return mine.secret; }

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        scanning = b == null ? getIntent().getBooleanExtra("laptop", false) : b.getBoolean("scanning");
        page = new LinearLayout(this);
        page.setGravity(Gravity.CENTER);
        LinearLayout l = words = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setGravity(Gravity.CENTER);
        title = words("Connect a device", 30, R.color.ink);
        title.setAccessibilityHeading(true);
        says = words("", 18, R.color.soft);
        picture = new ImageView(this);
        picture.setAdjustViewBounds(true);
        other = words("", 21, R.color.ink);
        other.setBackground(new Ink(this, Ink.Is.PANEL, R.color.butter));
        other.setPadding(dp(18), dp(16), dp(18), dp(16));
        other.setOnClickListener(v -> next());
        letters = words("", 19, R.color.ink);
        letters.setTypeface(android.graphics.Typeface.MONOSPACE);
        tabs = new LinearLayout(this);
        show = tab("Show my code", v -> { if (scanning) show(); });
        scan = tab("Scan a code", v -> { if (!scanning) scan(); });
        tabs.addView(show, new LinearLayout.LayoutParams(0, -1, 1));
        LinearLayout.LayoutParams second = new LinearLayout.LayoutParams(0, -1, 1);
        second.setMarginStart(dp(10));
        tabs.addView(scan, second);
        l.addView(title, across(0));
        l.addView(tabs, across(12));
        l.addView(says, across(10));
        l.addView(letters, across(8));
        l.addView(other, across(18));
        guest = words("Only for an hour", 19, R.color.ink);
        guest.setPadding(dp(18), dp(14), dp(18), dp(14));
        guest.setVisibility(android.view.View.GONE);
        l.addView(guest, across(6));
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        l.addView(list, across(24));
        page.addView(l, new LinearLayout.LayoutParams(0, -2, 1));
        arrange();
        ScrollView all = new ScrollView(this);
        all.setBackgroundColor(getColor(R.color.paper));
        all.setFillViewport(true);
        all.addView(page);
        all.setOnApplyWindowInsetsListener((v, i) -> {
            v.setPadding(i.getSystemWindowInsetLeft(), i.getSystemWindowInsetTop(), i.getSystemWindowInsetRight(), i.getSystemWindowInsetBottom());
            return i;
        });
        setContentView(all);
        getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON | android.view.WindowManager.LayoutParams.FLAG_SECURE);   // no picture of the code leaves this phone
    }

    /** The code, the camera and a friend just made stay when the phone turns or unfolds; only their places change. */
    @Override public void onConfigurationChanged(android.content.res.Configuration c) {
        super.onConfigurationChanged(c);
        arrange();
        if (eyes != null) eyes.setTargetRotation(getWindowManager().getDefaultDisplay().getRotation());
    }

    /** The picture sits below the words, or beside them on a phone that lies on its side. */
    private void arrange() {
        boolean flat = Room.flat(this);
        int size = Room.square(this), side = Room.side(this, flat ? Room.BOTH : Room.LINE);
        if (picture.getParent() instanceof LinearLayout old) old.removeView(picture);
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(size, size);
        if (flat) p.setMarginEnd(dp(22)); else p.topMargin = dp(18);
        if (flat) page.addView(picture, 0, p); else words.addView(picture, 3, p);
        page.setPadding(side + dp(22), dp(flat ? 8 : 22), side + dp(22), dp(flat ? 8 : 22));
    }

    @Override protected void onSaveInstanceState(Bundle b) {
        super.onSaveInstanceState(b);
        b.putBoolean("scanning", scanning);
    }

    @Override protected void onStart() {
        super.onStart();
        seen = true;
        listed();
        look();
        if (done) return;
        Line.start(getApplicationContext());
        renew();
        if (scanning) scan(); else show();
    }

    /** A new code. Stretching the secret takes a moment, so it isn't done on the screen's thread. */
    private void renew() {
        says.removeCallbacks(old);
        if (!seen || done) return;
        says.postDelayed(old, LIFE);
        new Thread(() -> {
            Invite i = new Invite();
            i.kind = "phone";
            i.id = Friends.me(this);
            i.name = Friends.name(this);
            i.port = Line.port();
            i.hosts.addAll(Friends.addresses());
            if (i.hosts.isEmpty() || i.port == 0) i.secret = Friends.fresh(32);
            else i.typed();
            synchronized (this) {
                mine = i;
                wrong = 0;
            }
            runOnUiThread(() -> {
                if (!seen || done) return;
                open = this;
                if (!scanning) show();
            });
        }, "code").start();
    }

    /** Somebody called with a wrong secret while this was open. After a few of them the code is a new one. */
    void missed() {
        synchronized (this) {
            if (++wrong < TRIES) return;
            mine.secret = Friends.fresh(32);   // at once; the new code follows
            wrong = 0;
        }
        runOnUiThread(this::renew);
    }

    @Override protected void onStop() {
        super.onStop();
        seen = false;
        says.removeCallbacks(old);
        if (open == this) open = null;
        if (camera != null) camera.unbindAll();
        if (Grabber.on == null) Line.stop();
        if (done) finish();   // next time it is for another phone
    }

    @Override protected void onDestroy() {
        super.onDestroy();
        eye.shutdown();
    }

    private void chosen() {
        show.setSelected(!scanning);
        scan.setSelected(scanning);
        show.setBackground(new Ink(this, Ink.Is.PANEL, scanning ? R.color.card : R.color.blush));
        scan.setBackground(new Ink(this, Ink.Is.PANEL, scanning ? R.color.blush : R.color.card));
        other.setVisibility(android.view.View.GONE);
    }

    private void show() {
        scanning = false;
        if (camera != null) camera.unbindAll();
        chosen();
        letters.setText("");
        Invite i = mine;
        if (i == null) {
            says.setText("One moment…");
            picture.setImageDrawable(null);
            return;
        }
        if (i.hosts.isEmpty() || i.port == 0) {
            says.setText("Join a Wi-Fi first, the same one on both devices.");
            picture.setImageDrawable(null);
            return;
        }
        says.setText("On the other phone or the laptop, open Athena, choose Connect a device, then Scan a code. On the laptop you can also type this:");
        letters.setText(i.shown());
        letters.setContentDescription("Code for typing: " + i.letters.replaceAll("(.)", "$1 ").trim());
        try {
            picture.setImageBitmap(drawn(i.text()));
            picture.setContentDescription("This phone's code");
            if (BuildConfig.DEBUG) Log.d("GrabPair", i.text());
        } catch (IllegalStateException e) {
            says.setText("The code couldn't be drawn. Scan the other device's code instead.");
        }
    }

    static Bitmap drawn(String text) {
        try {
            BitMatrix m = new QRCodeWriter().encode(text, BarcodeFormat.QR_CODE, 640, 640);
            int[] dots = new int[640 * 640];
            for (int i = 0; i < dots.length; i++) dots[i] = m.get(i % 640, i / 640) ? 0xFF000000 : 0xFFFFFFFF;
            return Bitmap.createBitmap(dots, 640, 640, Bitmap.Config.ARGB_8888);
        } catch (WriterException e) {
            throw new IllegalStateException(e);
        }
    }

    private void next() {
        if (done && Door.known(this) && Setup.needs(this)) startActivity(new android.content.Intent(this, Setup.class));
        if (done) finish();
    }

    private void scan() {
        scanning = true;
        chosen();
        letters.setText("");
        says.setText("On the laptop, the other phone or the TV, open Athena and choose Connect a device. Point this camera at the code there.");
        picture.setImageDrawable(null);
        picture.setContentDescription("What the camera sees");
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.CAMERA}, 1);
            return;
        }
        var f = ProcessCameraProvider.getInstance(this);
        f.addListener(() -> {
            try {
                camera = f.get();
                if (!scanning || isFinishing() || !seen) return;
                camera.unbindAll();
                ImageAnalysis a = new ImageAnalysis.Builder().setOutputImageFormat(ImageAnalysis.OUTPUT_IMAGE_FORMAT_RGBA_8888).setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).setTargetResolution(new Size(720, 960)).build();
                (eyes = a).setAnalyzer(eye, this::see);
                camera.bindToLifecycle(this, camera.hasCamera(CameraSelector.DEFAULT_BACK_CAMERA) ? CameraSelector.DEFAULT_BACK_CAMERA : CameraSelector.DEFAULT_FRONT_CAMERA, a);
            } catch (Exception e) {
                Log.w(Catch.TAG, "scan", e);
                says.setText("The camera didn't start. Close other camera apps, or show this phone's code instead.");
            }
        }, getMainExecutor());
    }

    @Override public void onRequestPermissionsResult(int n, String[] p, int[] got) {
        super.onRequestPermissionsResult(n, p, got);
        if (got.length > 0 && got[0] == PackageManager.PERMISSION_GRANTED) scan();
        else says.setText("Athena needs the camera to scan. Or show this phone's code and let the other device scan it.");
    }

    private void see(ImageProxy i) {
        try (i) {
            Bitmap raw = i.toBitmap();
            Matrix turn = new Matrix();
            turn.postRotate(i.getImageInfo().getRotationDegrees());
            Bitmap up = Bitmap.createBitmap(raw, 0, 0, raw.getWidth(), raw.getHeight(), turn, true);
            runOnUiThread(() -> {
                if (scanning && !done) picture.setImageBitmap(up);
            });
            if (busy || done) return;
            int[] dots = new int[up.getWidth() * up.getHeight()];
            up.getPixels(dots, 0, up.getWidth(), 0, 0, up.getWidth(), up.getHeight());
            String text = read(up.getWidth(), up.getHeight(), dots);
            if (text != null) scanned(text);
        }
    }

    /** What the code in this picture says, or null when there is none. */
    static String read(int wide, int tall, int[] dots) {
        try {
            return new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(new RGBLuminanceSource(wide, tall, dots)))).getText();
        } catch (ReaderException e) {
            return null;
        }
    }

    static void scanned(String text) {
        Pairing p = open;
        if (p != null && !p.busy && !p.done) p.join(text);
    }

    private void join(String text) {
        Invite i = Invite.read(text);
        if (i == null || i.id.equals(mine.id)) {
            say(i != null ? "That's this phone's own code." : Invite.wrong(text));
            return;
        }
        if (Friends.isBlocked(this, i.id)) {
            say("You blocked " + i.name + ".");
            return;
        }
        busy = true;
        say("Found " + i.name + "…");
        new Thread(() -> {
            for (String host : i.hosts) try (Wire w = Friends.dial(i.secret, host, i.port, 1500)) {
                JSONObject hello = new JSONObject().put("pair", mine.id).put("name", mine.name).put("line", mine.port);
                if (Door.known(this)) hello.put("again", Friends.hex(Door.again(this, i.secret)));
                w.send(hello.toString());
                JSONObject said = w.hear();
                if (said.optString("t").equals("other")) {   // a laptop with an older Athena has room for one phone; its person decides there, and then this one reads the next code
                    say(said.optString("why"));
                    android.os.SystemClock.sleep(4000);
                    busy = false;
                    return;
                }
                if (!said.optString("t").equals("paired")) continue;
                if (said.has("door")) laptop(said, i.name, host);   // a computer shows the same kind of code
                else keep(i.id, i.name, host, i.port, i.lasting(mine.id), said.optBoolean("tv"));
                return;
            } catch (Exception e) {
                Log.i(Catch.TAG, "pair " + e.getClass().getSimpleName());
            }
            say("Couldn't connect with " + i.name + ". Both must be on the same Wi-Fi, and its code still on the screen. Each code works once and for five minutes.");
            busy = false;
        }, "pair").start();
    }

    /** The other phone has scanned this one's code. */
    void met(Wire w, JSONObject asks, String host) throws Exception {
        String id = asks.optString("pair");
        int port = asks.optInt("line");
        if (asks.has("laptop")) { reader(w, asks, id, host); return; }
        byte[] key;
        synchronized (this) {
            if (done || !Invite.id(id) || id.equals(mine.id) || !Invite.port(port) || !Invite.address(host) || Friends.isBlocked(this, id)) return;
            key = mine.lasting(id);
            mine.secret = Friends.fresh(32);   // this code is used up
        }
        w.send("{\"t\":\"paired\"}");
        keep(id, Invite.name(asks.optString("name")), host, port, key, false);
    }

    /** A laptop has read this phone's code. It hears who this is, and answers with the key for its door. */
    private void reader(Wire w, JSONObject asks, String id, String host) throws Exception {
        byte[] secret;
        synchronized (this) {
            if (done || busy || !Invite.id(id) || !Invite.address(host)) return;
            busy = true;
            secret = mine.secret;
            mine.secret = Friends.fresh(32);   // this code is used up
        }
        try {
            w.patience(6000);
            JSONObject me = new JSONObject().put("t", "phone").put("pair", mine.id).put("name", mine.name).put("line", mine.port);
            if (Door.known(this)) me.put("again", Friends.hex(Door.again(this, secret)));
            w.send(me.toString());
            JSONObject said = w.hear();
            JSONObject door = said.optJSONObject("door");
            if (door == null || !door.optString("key").matches("[0-9a-f]{64}") || door.optInt("port") < 1) throw new java.io.IOException("no key");
            laptop(said, Invite.name(asks.optString("laptop")), host);
            w.send("{\"t\":\"ready\"}");
        } catch (Exception e) {
            Log.i(Catch.TAG, "laptop " + e.getClass().getSimpleName());
            if (!done) runOnUiThread(() -> {
                renew();
                says.setText("That didn't work. Try again with the new code.");
            });
        } finally {
            busy = false;
        }
    }

    private void laptop(JSONObject said, String name, String host) {
        Laptops.learn(getApplicationContext(), said, host);
        ready(name);
        Share.offer(getApplicationContext());
        boolean more = Setup.needs(this);
        String throwsTo = said.optString("throws");   // the laptop has another phone for that
        runOnUiThread(() -> {
            says.setText(more ? "This phone and " + name + " know each other. Android wants a few switches from you now."
                : !throwsTo.isEmpty() ? "You can send things to " + name + ". It throws to " + throwsTo + " for now; choose this phone there to change that."
                : "This phone and " + name + " know each other. Press Super + G there, or both volume buttons here.");
            other.setText(more ? "Next" : "Done");
        });
    }

    private void keep(String id, String name, String host, int port, byte[] key, boolean tv) {
        Friends.One f = new Friends.One();
        f.id = id;
        f.name = name;
        f.host = host;
        f.port = port;
        f.key = Friends.hex(key);
        f.tv = tv;
        Friends.keep(getApplicationContext(), f);
        ready(name);
        runOnUiThread(() -> {
            if (tv) { title.setText("The TV is ready!"); says.setText("Open something, press both volume buttons and choose " + name + "."); }
            guest.setVisibility(android.view.View.VISIBLE);
            guest.setOnClickListener(v -> {
                long now = System.currentTimeMillis();
                Friends.change(getApplicationContext(), f, o -> o.guest(now));
                guest.setVisibility(android.view.View.GONE);
                says.setText(name + " is a guest until " + Let.clock(now + Friends.GUEST) + ".");
                says.announceForAccessibility(says.getText());
            });
        });
    }

    private void ready(String name) {
        done = true;
        if (BuildConfig.DEBUG) Log.d("GrabPair", "paired with " + name);
        Near.show(getApplicationContext());
        runOnUiThread(() -> {
            if (camera != null) camera.unbindAll();
            title.setText("Connected!");
            tabs.setVisibility(android.view.View.GONE);
            letters.setText("");
            says.removeCallbacks(old);
            says.setText("This phone and " + name + " know each other. Open something, press both volume buttons, grab it here and let go there.");
            says.announceForAccessibility(says.getText());
            picture.setImageResource(R.drawable.athena);
            picture.setContentDescription(null);
            other.setText("Done");
            other.setVisibility(android.view.View.VISIBLE);
            listed();
        });
    }

    private void say(String s) {
        runOnUiThread(() -> {
            if (s.contentEquals(says.getText())) return;   // the camera sees the same code many times
            says.setText(s);
            says.announceForAccessibility(s);
        });
    }

    // what is connected

    private void listed() {
        list.removeAllViews();
        java.util.List<Laptops.One> laptops = Laptops.all(this);
        java.util.List<Friends.One> friends = Friends.all(this);
        if (laptops.isEmpty() && friends.isEmpty()) return;
        TextView head = words("Connected", 24, R.color.ink);
        head.setAccessibilityHeading(true);
        list.addView(head);
        String now = Door.key(this);
        for (Laptops.One o : laptops) {
            boolean used = o.key().equals(now);
            row(o.called(), state(o.key()) + (used ? laptops.size() > 1 ? ", in use" : "" : ". Tap to use it"), used ? null : v -> {
                Laptops.use(this, o);
                Share.offer(getApplicationContext());
                listed();
            }, () -> {
                Laptops.forget(this, o);
                Share.offer(getApplicationContext());
            });
        }
        for (Friends.One f : friends) row(f.name, state(f.key), null, () -> Friends.forget(this, f));
        if (laptops.size() > 1) list.addView(words("This phone works with one laptop at a time. The others stay connected.", 16, R.color.soft), across(8));
    }

    private String state(String key) {
        Boolean here = there.get(key);
        return here == null ? "Looking…" : here ? "Here now" : "Not reached";
    }

    private void row(String name, String state, android.view.View.OnClickListener use, Runnable remove) {
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setBackground(new Ink(this, Ink.Is.PANEL, R.color.card));
        row.setPadding(dp(16), dp(8), dp(8), dp(10));
        TextView what = words(name + "\n" + state, 18, R.color.ink);
        what.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        what.setMinHeight(dp(48));
        if (use != null) what.setOnClickListener(use);
        row.addView(what, new LinearLayout.LayoutParams(0, -2, 1));
        TextView no = words("Remove", 17, R.color.ink);
        no.setMinHeight(dp(48));
        no.setPadding(dp(12), 0, dp(12), 0);
        no.setContentDescription("Remove " + name);
        no.setOnClickListener(v -> new android.app.AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Light_Dialog_Alert).setTitle("Remove " + name + "?")
            .setMessage("To use it again, connect it again. Remove this phone there too.").setNegativeButton("Keep", null).setPositiveButton("Remove", (d, i) -> {
                remove.run();
                listed();
            }).show());
        row.addView(no);
        list.addView(row, across(8));
    }

    /** Knocks at each of them. It says nothing and hangs up. */
    private void look() {
        java.util.List<Laptops.One> laptops = Laptops.all(this);
        java.util.List<Friends.One> friends = Friends.all(this);
        new Thread(() -> {
            for (Laptops.One o : laptops) answers(o.key(), o.host(), o.port());
            for (Friends.One f : friends) answers(f.key, f.host, f.port);
        }, "who").start();
    }

    private void answers(String key, String host, int port) {
        boolean here = false;
        if (Invite.address(host) || BuildConfig.DEBUG) try {
            java.net.InetAddress a = java.net.InetAddress.getByName(host);
            try (java.net.Socket s = Around.socket(a)) {
                s.connect(new java.net.InetSocketAddress(a, port), 1500);
                here = true;
            }
        } catch (Exception e) {
            Log.i(Catch.TAG, "who " + e.getClass().getSimpleName());
        }
        boolean is = here;
        runOnUiThread(() -> {
            there.put(key, is);
            if (seen) listed();
        });
    }

    private TextView tab(String name, android.view.View.OnClickListener go) {
        TextView t = words(name, 20, R.color.ink);
        t.setMinHeight(dp(56));
        t.setPadding(dp(8), dp(8), dp(8), dp(10));
        t.setOnClickListener(go);
        t.setAccessibilityDelegate(new android.view.View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(android.view.View v, android.view.accessibility.AccessibilityNodeInfo i) {
                super.onInitializeAccessibilityNodeInfo(v, i);
                i.setClassName(android.widget.Button.class.getName());
            }
        });
        return t;
    }

    private TextView words(String s, int size, int color) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(getColor(color));
        t.setTypeface(getResources().getFont(R.font.patrick_hand));
        t.setGravity(Gravity.CENTER);
        return t;
    }

    private LinearLayout.LayoutParams across(int gap) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
        p.topMargin = dp(gap);
        return p;
    }

    private int dp(float v) { return Math.round(v * getResources().getDisplayMetrics().density); }
}
