package in.grabthrow.helper;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.accessibilityservice.GestureDescription;
import android.accessibilityservice.InputMethod;
import android.app.KeyguardManager;
import android.content.Context;
import android.graphics.*;
import android.os.*;
import android.util.Log;
import android.view.*;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityNodeInfo.AccessibilityAction;
import android.widget.TextView;
import java.util.*;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** The laptop's keyboard and mouse on this phone, while its person wants it (keys.py there). Only the paired laptop gets here, only while the phone is unlocked, and never into a password or a private app.
 * A sign stays on the screen the whole time, and a tap on it ends everything. What is typed goes into the box and nowhere else. */
final class Keys {
    private static final long QUIET = 180_000, HELD = 500;
    private static volatile Keys on;

    private final Context c;
    private final Wire w;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private volatile boolean over;
    private long told;
    private Keys(Context c, Wire w) { this.c = c; this.w = w; }

    // coming and going

    /** The answer to the laptop: whether it may, and the shape of this screen. */
    static JSONObject may(Context c) throws JSONException {
        String why = Grabber.on == null ? "Switch on “Grab from this screen” in Athena on the phone first" : Catch.busy() || Between.on != null ? "A throw is running" : shut(c) ? "Unlock the phone first" : "";
        JSONObject j = new JSONObject().put("t", "keys").put("ok", why.isEmpty());
        if (!why.isEmpty()) return j.put("why", why);
        Point p = size(Grabber.on);
        return j.put("w", p.x).put("h", p.y);
    }

    private static boolean shut(Context c) { return !c.getSystemService(PowerManager.class).isInteractive() || c.getSystemService(KeyguardManager.class).isKeyguardLocked(); }

    static void stop() { Keys k = on; if (k != null) k.end("The phone stopped it"); }

    /** Runs until one side ends it. On its own thread. */
    static void serve(Context c, Wire w) {
        stop();
        Keys k = on = new Keys(c, w);
        k.show();
        try {
            long used = SystemClock.uptimeMillis();
            while (!k.over) {
                JSONObject m = w.hear();   // the laptop is heard every few seconds even when nothing is typed, so silence means it is gone
                if (m.optString("do").equals("over")) break;
                boolean real = !m.has("t");
                long now = SystemClock.uptimeMillis();
                if (real) used = now;
                if (!m.has("m") && shut(c)) k.end("The phone was locked");
                else if (Grabber.on == null) k.end("Athena was switched off on the phone");
                else if (now - used > QUIET) k.end("The keyboard is back: it wasn't used for some minutes");
                else if (real) k.take(m);
            }
        } catch (Exception e) { if (!k.over) Log.i(Catch.TAG, "keys " + e.getClass().getSimpleName()); }   // never what was typed
        k.over = true;
        w.close();
        if (on == k) on = null;
        k.hide();
    }

    private void end(String why) {
        if (over) return;
        over = true;
        new Thread(() -> {
            try { w.send(new JSONObject().put("t", "over").put("why", why).toString()); } catch (Exception e) { /* it is gone already */ }
            w.close();
        }, "keys end").start();
    }

    private void why(String text) {
        long now = SystemClock.uptimeMillis();
        if (now - told < 1500) return;
        told = now;
        try { w.send(new JSONObject().put("t", "why").put("text", text).toString()); } catch (Exception e) { /* the loop sees it */ }
    }

    private void take(JSONObject m) {
        Grabber g = Grabber.on;
        if (g == null) return;
        if (m.has("text") || m.has("key") || m.has("edit")) { type(g, m); return; }
        ui.post(() -> { if (!over) point(g, m); });
    }

    // the pointer, all on the main thread

    private final Finger finger = new Finger();
    private final ArrayDeque<Stroke> waiting = new ArrayDeque<>();
    private boolean moving;
    private float turnX, turnY;

    private void point(Grabber g, JSONObject m) {
        String todo = m.optString("do");
        if (todo.equals("back")) { g.performGlobalAction(AccessibilityService.GLOBAL_ACTION_BACK); return; }
        if (todo.equals("home")) { g.performGlobalAction(AccessibilityService.GLOBAL_ACTION_HOME); return; }
        String is = m.has("m") ? "m" : m.has("down") ? "down" : m.has("up") ? "up" : "scroll";
        JSONArray a = m.optJSONArray(is);
        if (a == null || a.length() < 2) return;
        Point s = size(g);
        float x = within(a.optDouble(0), s.x), y = within(a.optDouble(1), s.y), d = g.getResources().getDisplayMetrics().density;
        long now = SystemClock.uptimeMillis();
        move(x, y);
        switch (is) {
            case "m" -> finger.move(x, y, now);
            case "down" -> {
                finger.down(x, y, now, 10 * d);
                int n = finger.turn;
                ui.postDelayed(() -> { Stroke k = over ? null : finger.held(n); if (k != null) press(k); }, HELD);
            }
            case "up" -> { Stroke k = finger.up(x, y, now); if (k != null) press(k); }
            default -> {
                turnX += (float) a.optDouble(2, 0);
                turnY += (float) a.optDouble(3, 0);
                if (!moving && waiting.isEmpty()) turn(x, y, s, d);
            }
        }
    }

    private static float within(double part, int all) { return (float) Math.min(all - 1, Math.max(0, (Double.isNaN(part) ? 0 : part) * all)); }

    private void turn(float x, float y, Point s, float d) {
        Stroke k = wheel(x, y, turnX, turnY, s.x, s.y, 24 * d);
        if (k == null) return;   // too little yet, the next turn adds to it
        turnX = turnY = 0;
        press(k);
    }

    /** One after the other: Android drops a touch when the next begins. */
    private void press(Stroke k) {
        if (waiting.size() < 8) waiting.add(k);
        if (!moving) next();
    }

    private void next() {
        Stroke k = waiting.poll();
        Grabber g = Grabber.on;
        moving = k != null && g != null && !over;
        if (!moving) return;
        Path p = new Path();
        p.moveTo(k.way.get(0)[0], k.way.get(0)[1]);
        for (float[] at : k.way.subList(1, k.way.size())) p.lineTo(at[0], at[1]);
        try {
            moving = g.dispatchGesture(new GestureDescription.Builder().addStroke(new GestureDescription.StrokeDescription(p, 0, k.ms)).build(), new AccessibilityService.GestureResultCallback() {
                @Override public void onCompleted(GestureDescription x) { next(); }
                @Override public void onCancelled(GestureDescription x) { next(); }
            }, ui);
        } catch (RuntimeException e) { moving = false; }
    }

    /** One touch: where it goes and how long it takes. */
    static final class Stroke {
        final List<float[]> way;
        final long ms;
        Stroke(List<float[]> way, long ms) { this.way = way; this.ms = ms; }
    }

    /** The left button as a finger: a click is a tap, held still it is a long press, moved it is a swipe. */
    static final class Finger {
        private final List<float[]> way = new ArrayList<>();
        private long since;
        private float slop;
        private boolean moved;
        int turn;

        void down(float x, float y, long now, float slop) {
            way.clear();
            way.add(new float[]{x, y});
            since = now;
            this.slop = slop;
            moved = false;
            turn++;
        }

        void move(float x, float y, long now) {
            if (way.isEmpty()) return;
            float[] from = way.get(0);
            moved |= Math.hypot(x - from[0], y - from[1]) > slop;
            if (moved && way.size() < 400) way.add(new float[]{x, y});
        }

        /** Still the same touch, and it stayed where it was: it presses now, not when the button is let go. */
        Stroke held(int which) {
            if (which != turn || way.isEmpty() || moved) return null;
            Stroke k = new Stroke(List.of(way.get(0)), 700);
            way.clear();
            return k;
        }

        Stroke up(float x, float y, long now) {
            if (way.isEmpty()) return null;
            move(x, y, now);
            Stroke k = moved ? new Stroke(new ArrayList<>(way), Math.min(3000, Math.max(80, now - since))) : new Stroke(List.of(way.get(0)), 50);
            way.clear();
            return k;
        }
    }

    /** Turns of the wheel as a swipe that begins at the pointer, away from the edges where Android has gestures of its own. Null when it would be too short to count as one. */
    static Stroke wheel(float x, float y, float dx, float dy, int wide, int high, float least) {
        boolean down = Math.abs(dy) >= Math.abs(dx);
        float all = down ? high : wide, len = Math.max(-.4f, Math.min(.4f, -(down ? dy : dx) * .07f)) * all, low = .1f * all, top = .88f * all;
        if (Math.abs(len) < least) return null;
        float from = Math.max(low, Math.min(top, down ? y : x)), to = from + len;
        if (to < low) { from += low - to; to = low; }
        if (to > top) { from -= to - top; to = top; }
        return new Stroke(down ? List.of(new float[]{x, from}, new float[]{x, to}) : List.of(new float[]{from, y}, new float[]{to, y}), 160);
    }

    // the keyboard

    private void type(Grabber g, JSONObject m) {
        try {
            AccessibilityNodeInfo top = g.getRootInActiveWindow(), box = top == null ? null : top.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
            if (top != null && Links.closed(c, top.getPackageName())) { why("This app is private, so nothing is typed there"); return; }
            if (box == null || !box.isEditable() || !box.isEnabled()) { why("Click a text box first"); return; }
            String about = box.getHintText() + " " + box.getContentDescription() + " " + box.getViewIdResourceName();
            InputMethod.AccessibilityInputConnection line = null;
            boolean secret = !Typed.takes("x", true, box.isPassword(), box.getInputType(), true, about);
            if (Build.VERSION.SDK_INT >= 33 && g.getInputMethod() != null && g.getInputMethod().getCurrentInputStarted()) {
                line = g.getInputMethod().getCurrentInputConnection();
                var info = g.getInputMethod().getCurrentInputEditorInfo();
                secret |= info != null && Typed.secret(info.inputType);
            }
            if (secret) { why("Passwords are typed on the phone itself"); return; }
            if (line != null && Build.VERSION.SDK_INT >= 33) direct(line, m);
            else byBox(box, m);
        } catch (RuntimeException e) { Log.i(Catch.TAG, "keys " + e.getClass().getSimpleName()); }
    }

    private static final Map<String, Integer> KEY = Map.ofEntries(Map.entry("BackSpace", KeyEvent.KEYCODE_DEL), Map.entry("Delete", KeyEvent.KEYCODE_FORWARD_DEL), Map.entry("Return", KeyEvent.KEYCODE_ENTER), Map.entry("Left", KeyEvent.KEYCODE_DPAD_LEFT),
        Map.entry("Right", KeyEvent.KEYCODE_DPAD_RIGHT), Map.entry("Up", KeyEvent.KEYCODE_DPAD_UP), Map.entry("Down", KeyEvent.KEYCODE_DPAD_DOWN), Map.entry("Home", KeyEvent.KEYCODE_MOVE_HOME), Map.entry("End", KeyEvent.KEYCODE_MOVE_END),
        Map.entry("Tab", KeyEvent.KEYCODE_TAB), Map.entry("Page_Up", KeyEvent.KEYCODE_PAGE_UP), Map.entry("Page_Down", KeyEvent.KEYCODE_PAGE_DOWN));

    /** Since Android 13 the box can be written to the way a keyboard does it. */
    @androidx.annotation.RequiresApi(33)
    private static void direct(InputMethod.AccessibilityInputConnection line, JSONObject m) {
        if (m.has("text")) { line.commitText(m.optString("text"), 1, null); return; }
        Integer key = KEY.get(m.optString("key"));
        if (key != null) { line.sendKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN, key)); line.sendKeyEvent(new KeyEvent(KeyEvent.ACTION_UP, key)); return; }
        Integer edit = Map.of("all", android.R.id.selectAll, "copy", android.R.id.copy, "cut", android.R.id.cut, "paste", android.R.id.paste, "undo", android.R.id.undo).get(m.optString("edit"));
        if (edit != null) line.performContextMenuAction(edit);
    }

    /** Before that, the whole text is put in again with the change in it. */
    private void byBox(AccessibilityNodeInfo box, JSONObject m) {
        box.refresh();
        String old = box.isShowingHintText() || box.getText() == null ? "" : box.getText().toString(), key = m.optString("key"), edit = m.optString("edit");
        int from = box.getTextSelectionStart(), to = box.getTextSelectionEnd();
        if (key.equals("Return") && !box.isMultiLine()) { if (Build.VERSION.SDK_INT >= 30) box.performAction(AccessibilityAction.ACTION_IME_ENTER.getId()); return; }
        switch (edit) {
            case "all" -> { select(box, 0, old.length()); return; }
            case "copy" -> { box.performAction(AccessibilityNodeInfo.ACTION_COPY); return; }
            case "cut" -> { box.performAction(AccessibilityNodeInfo.ACTION_CUT); return; }
            case "paste" -> { box.performAction(AccessibilityNodeInfo.ACTION_PASTE); return; }
            default -> { }
        }
        Change n = change(old, from, to, m.has("text") ? m.optString("text") : null, key);
        if (n == null) return;
        if (!n.text.equals(old)) {
            Bundle b = new Bundle();
            b.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, n.text);
            if (!box.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, b)) { why("This box doesn't take text from outside"); return; }
        }
        select(box, n.at, n.at);
    }

    private static void select(AccessibilityNodeInfo box, int from, int to) {
        Bundle b = new Bundle();
        b.putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_START_INT, from);
        b.putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_END_INT, to);
        box.performAction(AccessibilityNodeInfo.ACTION_SET_SELECTION, b);
    }

    /** What stands in the box after a key, and where the cursor is. */
    static final class Change {
        final String text;
        final int at;
        Change(String text, int at) { this.text = text; this.at = at; }
    }

    /** typed: letters, or null for one of the named keys. Null when that key does nothing here. */
    static Change change(String old, int from, int to, String typed, String key) {
        if (from < 0 || to < 0 || from > old.length() || to > old.length()) from = to = old.length();
        int a = Math.min(from, to), b = Math.max(from, to);
        if (typed == null && key.equals("Return")) typed = "\n";
        if (typed != null) return new Change(old.substring(0, a) + typed + old.substring(b), a + typed.length());
        int before = a == 0 ? 0 : old.offsetByCodePoints(a, -1), after = b == old.length() ? b : old.offsetByCodePoints(b, 1);   // an emoji is one step, not two
        return switch (key) {
            case "BackSpace" -> a < b ? new Change(old.substring(0, a) + old.substring(b), a) : new Change(old.substring(0, before) + old.substring(a), before);
            case "Delete" -> a < b ? new Change(old.substring(0, a) + old.substring(b), a) : new Change(old.substring(0, a) + old.substring(after), a);
            case "Left" -> new Change(old, a < b ? a : before);
            case "Right" -> new Change(old, a < b ? b : after);
            case "Home" -> new Change(old, old.lastIndexOf('\n', a - 1) + 1);
            case "End" -> new Change(old, old.indexOf('\n', b) < 0 ? old.length() : old.indexOf('\n', b));
            default -> null;
        };
    }

    // what is seen of it

    private TextView sign;
    private View dot;
    private WindowManager.LayoutParams at;

    static Point size(Context c) {
        Point p = new Point();
        c.getSystemService(WindowManager.class).getDefaultDisplay().getRealSize(p);
        return p;
    }

    /** Lets the text go in like from a keyboard. Only while this runs. */
    private static void asKeyboard(Grabber g, boolean yes) {
        if (Build.VERSION.SDK_INT < 33) return;
        try {
            AccessibilityServiceInfo i = g.getServiceInfo();
            if (i == null) return;
            i.flags = yes ? i.flags | AccessibilityServiceInfo.FLAG_INPUT_METHOD_EDITOR : i.flags & ~AccessibilityServiceInfo.FLAG_INPUT_METHOD_EDITOR;
            g.setServiceInfo(i);
        } catch (RuntimeException e) { Log.i(Catch.TAG, "keys, no keyboard line"); }
    }

    private void show() {
        ui.post(() -> {
            Grabber g = Grabber.on;
            if (g == null || over) return;
            asKeyboard(g, true);
            float d = g.getResources().getDisplayMetrics().density;
            WindowManager m = g.getSystemService(WindowManager.class);
            sign = new TextView(g);
            sign.setText("The laptop types here. Tap to stop");
            sign.setTextSize(18);
            sign.setTextColor(g.getColor(R.color.ink));
            sign.setTypeface(g.getResources().getFont(R.font.patrick_hand));
            sign.setGravity(Gravity.CENTER);
            sign.setPadding((int) (20 * d), (int) (8 * d), (int) (20 * d), (int) (10 * d));
            sign.setBackground(new Ink(g, Ink.Is.PANEL, R.color.butter));
            sign.setOnClickListener(v -> end("It was stopped on the phone"));
            WindowManager.LayoutParams p = new WindowManager.LayoutParams(-2, -2, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY, WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE, PixelFormat.TRANSLUCENT);
            p.gravity = Gravity.TOP | Gravity.CENTER_HORIZONTAL;
            p.y = (int) (6 * d);
            p.setTitle("Laptop keyboard");
            int wide = (int) (26 * d);
            dot = new View(g) {
                private final Paint in = new Paint(Paint.ANTI_ALIAS_FLAG);
                @Override protected void onDraw(Canvas c) {
                    float r = getWidth() / 2f;
                    in.setStyle(Paint.Style.FILL);
                    in.setColor(getContext().getColor(R.color.tomato));
                    c.drawCircle(r, r, r - 3 * d, in);
                    in.setStyle(Paint.Style.STROKE);
                    in.setStrokeWidth(2 * d);
                    in.setColor(getContext().getColor(R.color.ink));
                    c.drawCircle(r, r, r - 2 * d, in);
                }
            };
            at = new WindowManager.LayoutParams(wide, wide, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY, WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS, PixelFormat.TRANSLUCENT);
            at.gravity = Gravity.TOP | Gravity.LEFT;
            if (Build.VERSION.SDK_INT >= 30) at.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS;
            Point s = size(g);
            at.x = s.x / 2 - wide / 2;
            at.y = s.y / 2 - wide / 2;
            at.setTitle("Laptop pointer");
            try { m.addView(dot, at); m.addView(sign, p); }
            catch (RuntimeException e) { end("The phone can't show that it is on"); }   // never without the sign
        });
    }

    private void move(float x, float y) {
        if (dot == null || !dot.isAttachedToWindow()) return;
        at.x = Math.round(x - at.width / 2f);
        at.y = Math.round(y - at.height / 2f);
        try { dot.getContext().getSystemService(WindowManager.class).updateViewLayout(dot, at); } catch (RuntimeException e) { /* it goes with the service */ }
    }

    private void hide() {
        ui.post(() -> {
            waiting.clear();
            for (View v : new View[]{sign, dot}) if (v != null) try { v.getContext().getSystemService(WindowManager.class).removeView(v); } catch (RuntimeException e) { /* it went with the service */ }
            sign = null;
            dot = null;
            Grabber g = Grabber.on;
            if (g != null && on == null) asKeyboard(g, false);
        });
    }
}
