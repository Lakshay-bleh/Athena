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

/** Makes two phones friends: one shows a code, the other scans it. Both then keep a key of their own, so this is needed only once. */
public class Pairing extends ComponentActivity {
    static volatile Pairing open;

    private final ExecutorService eye = Executors.newSingleThreadExecutor();
    private Invite mine;
    private ImageView picture;
    private TextView title, says, other, guest;
    private ProcessCameraProvider camera;
    private LinearLayout page, words;
    private ImageAnalysis eyes;
    private boolean scanning, laptop;
    private volatile boolean busy, done;

    /** For the laptop: it shows the code, so this screen begins with the camera. */
    static android.content.Intent laptop(android.content.Context c) { return new android.content.Intent(c, Pairing.class).putExtra("laptop", true); }

    /** Good for one phone, as long as the code is on the screen. */
    synchronized byte[] secret() { return mine.secret; }

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        laptop = scanning = getIntent().getBooleanExtra("laptop", false);
        page = new LinearLayout(this);
        page.setGravity(Gravity.CENTER);
        LinearLayout l = words = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setGravity(Gravity.CENTER);
        title = words("Pair a phone", 30, R.color.ink);
        says = words("", 18, R.color.soft);
        picture = new ImageView(this);
        picture.setAdjustViewBounds(true);
        other = words("", 21, R.color.ink);
        other.setBackground(new Ink(this, Ink.Is.PANEL, R.color.butter));
        other.setPadding(dp(18), dp(16), dp(18), dp(16));
        other.setOnClickListener(v -> next());
        l.addView(title, across(0));
        l.addView(says, across(6));

        l.addView(other, across(18));
        guest = words("Only for an hour", 19, R.color.ink);
        guest.setPadding(dp(18), dp(14), dp(18), dp(14));
        guest.setVisibility(android.view.View.GONE);
        l.addView(guest, across(6));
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
        if (flat) page.addView(picture, 0, p); else words.addView(picture, 2, p);
        page.setPadding(side + dp(22), dp(flat ? 8 : 22), side + dp(22), dp(flat ? 8 : 22));
    }

    @Override protected void onStart() {
        super.onStart();
        if (done) return;
        Line.start(getApplicationContext());
        mine = new Invite();
        mine.secret = Friends.fresh(32);
        mine.id = Friends.me(this);
        mine.name = Friends.name(this);
        mine.port = Line.port();
        mine.hosts.addAll(Friends.addresses());
        open = this;
        if (scanning) scan(); else show();
    }

    @Override protected void onStop() {
        super.onStop();
        if (open == this) open = null;
        if (camera != null) camera.unbindAll();
        if (Grabber.on == null) Line.stop();
        if (done) finish();   // next time it is for another phone
    }

    @Override protected void onDestroy() {
        super.onDestroy();
        eye.shutdown();
    }

    private void show() {
        scanning = false;
        if (camera != null) camera.unbindAll();
        title.setText("Pair a phone");
        other.setText("Scan the other phone instead");
        if (mine.hosts.isEmpty() || mine.port == 0) {
            says.setText("Join a Wi-Fi first, the same one on both phones.");
            picture.setImageDrawable(null);
            return;
        }
        says.setText("On the other phone, open Athena, tap Phone to phone, then Scan, and point it here.");
        try {
            picture.setImageBitmap(drawn(mine.text()));
            picture.setContentDescription("Code for the other phone");
            if (BuildConfig.DEBUG) Log.d("GrabPair", mine.text());
        } catch (IllegalStateException e) {
            says.setText("The code couldn't be drawn. Use the other phone's code instead.");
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
        if (done && laptop && Setup.needs(this)) startActivity(new android.content.Intent(this, Setup.class));
        if (done || laptop) finish();
        else if (scanning) show();
        else scan();
    }

    private void scan() {
        scanning = true;
        title.setText(laptop ? "Scan the laptop's code" : "Scan the other phone");
        says.setText(laptop ? "On the laptop, open Athena, choose \"Connect a device\" and point the camera at the code there." : "Point the camera at the code on the other phone.");
        other.setText(laptop ? "Not now" : "Show my code instead");
        picture.setImageDrawable(null);
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.CAMERA}, 1);
            return;
        }
        var f = ProcessCameraProvider.getInstance(this);
        f.addListener(() -> {
            try {
                camera = f.get();
                if (!scanning || isFinishing() || open != this) return;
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
        else says.setText(laptop ? "Athena needs the camera to scan the code." : "Athena needs the camera to scan. Or show this phone's code instead.");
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
            say(i != null ? "That's this phone's own code." : laptop ? "That's another kind of code. Open Athena on the laptop and choose \"Connect a device\"." : "That's another kind of code. Open Phone to phone in Athena on the other phone.");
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
                if (said.optString("t").equals("other")) {   // the laptop has another phone; its person decides there, and then this one reads the next code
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
            say("Couldn't reach " + i.name + ". Both must be on the same Wi-Fi, and its code still on the screen.");
            busy = false;
        }, "pair").start();
    }

    /** The other phone has scanned this one's code. */
    void met(Wire w, JSONObject asks, String host) throws Exception {
        String id = asks.optString("pair");
        int port = asks.optInt("line");
        byte[] key;
        synchronized (this) {
            if (done || !Invite.id(id) || id.equals(mine.id) || !Invite.port(port) || !Invite.address(host) || Friends.isBlocked(this, id)) return;
            key = mine.lasting(id);
            mine.secret = Friends.fresh(32);   // this code is used up
        }
        w.send("{\"t\":\"paired\"}");
        keep(id, Invite.name(asks.optString("name")), host, port, key, false);
    }

    private void laptop(JSONObject said, String name, String host) {
        Door.learn(getApplicationContext(), said, host);
        laptop = true;
        ready(name);
        Share.offer(getApplicationContext());
        boolean more = Setup.needs(this);
        runOnUiThread(() -> {
            says.setText(more ? "This phone and " + name + " know each other. Android wants a few switches from you now." : "This phone and " + name + " know each other. Press Super + G there, or both volume buttons here.");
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
            title.setText("You're friends now!");
            says.setText("Paired with " + name + ". Open something, press both volume buttons, grab it here and let go there.");
            says.announceForAccessibility(says.getText());
            picture.setImageResource(R.drawable.athena);
            other.setText("Done");
        });
    }

    private void say(String s) { runOnUiThread(() -> says.setText(s)); }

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
