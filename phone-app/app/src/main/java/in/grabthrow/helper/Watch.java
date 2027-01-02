package in.grabthrow.helper;

import android.app.Activity;
import android.content.Context;
import android.graphics.SurfaceTexture;
import android.graphics.Typeface;
import android.os.Bundle;
import android.os.SystemClock;
import android.util.Log;
import android.view.*;
import android.widget.*;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import org.json.JSONException;
import org.json.JSONObject;

/** Another device's screen on this one, and the fingers on it. The line opens with this page and ends with it: what nobody sees is not sent. The other side is show.py on a laptop and {@link Showing} on a phone. */
public class Watch extends Activity {
    private static final int QUIET = 6000;
    private Typeface hand;
    private LinearLayout whole, keys;
    private Pane pane;
    private TextView says;
    private Button again, touch;
    private Screens.One far;
    private Look look;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        far = Screens.find(this, String.valueOf(getIntent().getStringExtra("mark")));
        if (far == null) { finish(); return; }
        setTitle(far.name());
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        hand = getResources().getFont(R.font.patrick_hand);
        whole = new LinearLayout(this);
        whole.setBackgroundColor(getColor(R.color.night));
        whole.setOnApplyWindowInsetsListener((v, i) -> {   // the keyboard takes its part, the clock doesn't
            WindowInsets in = i;
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                var s = in.getInsets(WindowInsets.Type.ime() | WindowInsets.Type.navigationBars() | WindowInsets.Type.displayCutout());
                v.setPadding(s.left, s.top, s.right, s.bottom);
            } else v.setPadding(in.getSystemWindowInsetLeft(), 0, in.getSystemWindowInsetRight(), in.getSystemWindowInsetBottom());
            return i;
        });
        FrameLayout middle = new FrameLayout(this);
        pane = new Pane(this);
        middle.addView(pane.film, new FrameLayout.LayoutParams(-1, -1));
        middle.addView(pane, new FrameLayout.LayoutParams(-1, -1));
        LinearLayout note = new LinearLayout(this);
        note.setOrientation(LinearLayout.VERTICAL);
        note.setGravity(Gravity.CENTER);
        says = new TextView(this);
        says.setTextSize(21);
        says.setTypeface(hand);
        says.setTextColor(getColor(R.color.ink));
        says.setGravity(Gravity.CENTER);
        says.setBackground(new Ink(this, Ink.Is.PANEL, R.color.butter));
        says.setPadding(dp(22), dp(12), dp(22), dp(16));
        says.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        note.addView(says, new LinearLayout.LayoutParams(-2, -2));
        again = button("Look again", v -> begin());
        note.addView(again, new LinearLayout.LayoutParams(-2, -2));
        FrameLayout.LayoutParams center = new FrameLayout.LayoutParams(-1, -2, Gravity.CENTER);
        center.leftMargin = center.rightMargin = dp(24);
        middle.addView(note, center);
        whole.addView(middle);
        keys = new LinearLayout(this);
        keys.setGravity(Gravity.CENTER);
        keys.setPadding(dp(6), dp(2), dp(6), dp(4));
        if (far.phone()) {
            keys.addView(button("Back", v -> tell("{\"do\":\"back\"}")));
            keys.addView(button("Home", v -> tell("{\"do\":\"home\"}")));
        } else keys.addView(button("Esc", v -> tell("{\"key\":\"Escape\"}")));
        keys.addView(button("Type", v -> pane.type()));
        touch = button("Ask to touch", v -> { tell("{\"t\":\"wish\"}"); say("Say yes on " + far.name()); });
        keys.addView(touch);
        whole.addView(keys);
        setContentView(whole);
        arrange();
        bars();
    }

    /** The buttons below the picture, or beside it when the phone lies on its side. */
    private void arrange() {
        boolean flat = getResources().getConfiguration().orientation == android.content.res.Configuration.ORIENTATION_LANDSCAPE;
        whole.setOrientation(flat ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
        keys.setOrientation(flat ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        whole.getChildAt(0).setLayoutParams(flat ? new LinearLayout.LayoutParams(0, -1, 1) : new LinearLayout.LayoutParams(-1, 0, 1));
        keys.setLayoutParams(flat ? new LinearLayout.LayoutParams(-2, -1) : new LinearLayout.LayoutParams(-1, -2));
    }

    @Override public void onConfigurationChanged(android.content.res.Configuration c) { super.onConfigurationChanged(c); if (whole != null) arrange(); }

    /** The whole glass for the picture. A swipe from the edge brings the clock back. */
    private void bars() {
        if (android.os.Build.VERSION.SDK_INT < 30) { getWindow().addFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN); return; }
        WindowInsetsController in = getWindow().getInsetsController();
        if (in == null) return;
        in.hide(WindowInsets.Type.statusBars());
        in.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
    }

    @Override protected void onStart() { super.onStart(); if (far != null) begin(); }

    @Override protected void onStop() {
        super.onStop();
        if (look != null) look.end();
        look = null;
    }

    private void begin() {
        if (look != null) look.end();
        say("Calling " + far.name() + "…");
        again.setVisibility(View.GONE);
        steers(true);
        if (pane.film.isAvailable()) pane.ready(pane.film.getSurfaceTexture());
    }

    /** words: null when there is nothing to say. */
    private void say(String words) {
        says.setVisibility(words == null ? View.GONE : View.VISIBLE);
        if (words != null) says.setText(words);
    }

    private void steers(boolean yes) { touch.setVisibility(yes ? View.GONE : View.VISIBLE); }

    private void tell(String m) { Look l = look; if (l != null) l.queue.offer(m); }

    /** One look, from the call until somebody ends it. */
    private final class Look {
        final BlockingQueue<String> queue = new LinkedBlockingQueue<>(500);   // when the Wi-Fi hangs, what is too much is dropped
        private final Surface to;
        private volatile boolean over;
        private volatile Wire w;
        private Decoder film;

        Look(Surface to) { this.to = to; }

        void start() { new Thread(this::run, "watch").start(); }

        void end() {
            over = true;
            queue.offer("{\"t\":\"over\"}");
            pane.postDelayed(() -> new Thread(this::close).start(), 300);   // also when that word is stuck
        }

        private void close() { Wire now = w; if (now != null) now.close(); }

        private void run() {
            String why;
            Context c = getApplicationContext();
            try {
                if (far.phone()) {
                    String[] said = {null};
                    String gone = Friends.call(c, far.friend(), line -> {
                        try { said[0] = with(line); }   // it was reached, so nobody calls again
                        catch (Exception e) { if (w == null) throw e; said[0] = broke(e); }
                    });
                    why = gone == null ? said[0] : gone;
                } else {
                    Wire line = Door.open(c, far.laptop(), 8_000);
                    why = line == null ? Door.AWAY : with(line);
                }
            } catch (java.io.EOFException | java.net.SocketException | java.net.SocketTimeoutException e) {
                why = w == null ? "Update Athena on " + far.name() + ", then its screen comes here" : broke(e);
            } catch (Exception e) { why = broke(e); }
            finally {
                if (film != null) film.close();
                to.release();
                close();
            }
            String last = why;
            boolean told = over;
            over = true;
            runOnUiThread(() -> { if (!told && look == this && !isDestroyed()) { say(last == null || last.isEmpty() ? "It ended" : last); again.setVisibility(View.VISIBLE); } });
        }

        private String broke(Exception e) {
            Log.i(Catch.TAG, "watch " + e.getClass().getSimpleName());
            return far.name() + " is out of reach";
        }

        /** Returns what to tell the person here. */
        private String with(Wire line) throws Exception {
            android.util.DisplayMetrics m = new android.util.DisplayMetrics();
            getWindowManager().getDefaultDisplay().getRealMetrics(m);
            line.send(new JSONObject().put(far.phone() ? "ask" : "t", "screen").put("w", m.widthPixels).put("h", m.heightPixels).toString());
            JSONObject a = line.hear();
            w = line;   // it knows the word
            line.patience(QUIET);
            while (a.optString("t").equals("asks")) {
                if (over) return null;
                runOnUiThread(() -> { if (!over) say("Say yes on " + far.name()); });
                a = line.hear();
            }
            if (!a.optBoolean("ok")) return a.optString("why", "Update Athena on " + far.name());
            boolean steer = a.optBoolean("steer"), able = a.optBoolean("able", true);
            int wide = a.optInt("w"), high = a.optInt("h");
            runOnUiThread(() -> { if (over) return; pane.size(wide, high); steers(steer || !able); });
            film = new Decoder(to);
            film.size(wide, high);
            new Thread(() -> send(line), "watch fingers").start();
            boolean first = true;
            long asked = 0;
            while (!over) {
                byte[] p = line.read();
                if (p[0] == Webcam.PICTURE && p.length > 2) {
                    queue.offer(OK);
                    if (!film.show(p[1] != 0, p, 2, p.length - 2) && SystemClock.uptimeMillis() - asked > 500) {
                        asked = SystemClock.uptimeMillis();
                        queue.offer("{\"t\":\"whole\"}");
                    }
                    if (first) runOnUiThread(() -> { if (!over) say(null); });
                    first = false;
                    continue;
                }
                JSONObject j = new JSONObject(new String(p, 1, p.length - 1, "UTF-8"));
                switch (j.optString("t")) {
                    case "size":
                        int x = j.optInt("w"), y = j.optInt("h");
                        if (x < 1 || y < 1) break;
                        film.size(x, y);
                        runOnUiThread(() -> { if (!over) pane.size(x, y); });
                        break;
                    case "over": return j.optString("why");
                    case "steer": runOnUiThread(() -> { if (over) return; steers(j.optBoolean("ok")); brief(j.optBoolean("ok") ? null : j.optString("why")); }); break;
                    case "why": runOnUiThread(() -> { if (!over) brief(j.optString("text")); }); break;
                    default: break;
                }
            }
            return null;
        }

        private static final String OK = "{\"t\":\"ok\"}";

        /** Fingers and answers on their way out. Of several moves in a row only the last one goes. */
        private void send(Wire line) {
            long here = 0;
            try {
                for (String m = null, next; !over || m != null; m = next) {
                    next = m == null ? null : queue.poll();
                    long now = SystemClock.uptimeMillis();
                    if (now - here > 1000) { here = now; line.send(new JSONObject().put("t", "here").put("shown", film.shown()).put("took", film.took()).toString()); }
                    if (m == null) { next = queue.poll(1, TimeUnit.SECONDS); continue; }
                    if (next != null && moves(m) && moves(next)) continue;
                    line.send(m);
                    if (m.equals("{\"t\":\"over\"}")) return;
                }
            } catch (Exception e) { line.close(); }   // the reader tells it
        }

        private boolean moves(String m) { return m.startsWith("{\"at\"") || m.startsWith("{\"m\""); }
    }

    /** A word for some seconds, over the picture. */
    private void brief(String words) {
        say(words);
        if (words != null) says.postDelayed(() -> { if (words.contentEquals(says.getText()) && again.getVisibility() != View.VISIBLE) say(null); }, 3000);
    }

    /** The picture, the fingers on it, and the place where the keyboard writes. */
    private final class Pane extends Typist implements TextureView.SurfaceTextureListener {
        final TextureView film;
        private final Glass glass = new Glass(far.phone(), getResources().getDisplayMetrics().density, Watch.this::tell);
        private final Runnable soon = () -> glass.still(SystemClock.uptimeMillis());
        private final Runnable held = () -> { if (glass.still(SystemClock.uptimeMillis())) performHapticFeedback(HapticFeedbackConstants.LONG_PRESS); };
        private float w = 16, h = 9;

        Pane(Context c) {
            super(c, Watch.this::tell);
            setContentDescription("The screen of " + far.name());
            film = new TextureView(c);
            film.setSurfaceTextureListener(this);
        }

        void size(int w, int h) {
            if (w < 1 || h < 1) return;
            this.w = w;
            this.h = h;
            glass.picture(w, h);
            place();
        }

        /** The film fills its view; here it gets its real shape and place. */
        private void place() {
            glass.room(getWidth(), getHeight());
            android.graphics.Matrix m = new android.graphics.Matrix();
            m.setScale(w * glass.scale() / Math.max(1, getWidth()), h * glass.scale() / Math.max(1, getHeight()));
            m.postTranslate(glass.left(), glass.top());
            film.setTransform(m);
            film.invalidate();
        }

        @Override protected void onSizeChanged(int a, int b, int c, int d) { super.onSizeChanged(a, b, c, d); place(); }

        void ready(SurfaceTexture t) { look = new Look(new Surface(t)); look.start(); }

        @Override public void onSurfaceTextureAvailable(SurfaceTexture t, int w, int h) { place(); if (look == null) ready(t); }
        @Override public void onSurfaceTextureSizeChanged(SurfaceTexture t, int w, int h) { place(); }
        @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture t) { return true; }
        @Override public void onSurfaceTextureUpdated(SurfaceTexture t) { /* it draws itself */ }

        @SuppressWarnings("ClickableViewAccessibility")   // it is a picture of another device; its buttons are there
        @Override public boolean onTouchEvent(MotionEvent e) {
            long t = e.getEventTime();
            boolean two = e.getPointerCount() > 1;
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_DOWN -> {
                    glass.down(e.getX(), e.getY(), t);
                    postDelayed(soon, Glass.SOON + 5);
                    postDelayed(held, Glass.HOLD + 5);
                }
                case MotionEvent.ACTION_POINTER_DOWN -> glass.second(e.getX(0), e.getY(0), e.getX(1), e.getY(1));
                case MotionEvent.ACTION_MOVE -> {
                    if (two) glass.move(e.getX(0), e.getY(0), e.getX(1), e.getY(1));
                    else glass.move(e.getX(), e.getY());
                    place();
                }
                case MotionEvent.ACTION_POINTER_UP -> glass.one();
                case MotionEvent.ACTION_UP -> { calm(); glass.up(e.getX(), e.getY(), t); }
                case MotionEvent.ACTION_CANCEL -> { calm(); glass.cancel(); }
                default -> { }
            }
            return true;
        }

        private void calm() { removeCallbacks(soon); removeCallbacks(held); }
    }

    // how it looks

    private Button button(String name, View.OnClickListener go) {
        Button b = new Button(this);
        b.setText(name);
        b.setAllCaps(false);
        b.setTextSize(18);
        b.setTypeface(hand);
        b.setTextColor(getColor(R.color.ink));
        b.setMinHeight(dp(50));
        b.setMinimumWidth(0);
        b.setMinWidth(0);
        b.setStateListAnimator(null);
        b.setBackground(new Ink(this, Ink.Is.PANEL, R.color.card));
        b.setPadding(dp(18), dp(3), dp(18), dp(7));
        b.setOnClickListener(go);
        return b;
    }

    private int dp(float v) { return Math.round(v * getResources().getDisplayMetrics().density); }
}
