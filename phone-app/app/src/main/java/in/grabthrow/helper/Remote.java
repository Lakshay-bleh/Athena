package in.grabthrow.helper;

import android.app.Activity;
import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.os.Bundle;
import android.os.SystemClock;
import android.text.InputType;
import android.view.*;
import android.view.inputmethod.*;
import android.widget.*;
import java.util.concurrent.*;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** The laptop from here: its pointer, its keys, its music, and the commands its person wrote down there. The line for the pointer opens with the first touch and closes when this screen goes. */
public class Remote extends Activity {
    private static final long QUIET = 180_000;
    private Typeface hand;
    private LinearLayout page, commands;
    private TextView says, song;
    private Keyboard pad;
    private volatile Mouse mouse;
    private final ExecutorService one = Executors.newSingleThreadExecutor();   // presses arrive in their order

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        hand = getResources().getFont(R.font.patrick_hand);
        page = column();
        page.setBackgroundColor(getColor(R.color.paper));
        page.setOnApplyWindowInsetsListener((v, i) -> {
            int side = Room.side(this, Room.LINE);
            v.setPadding(side + dp(18) + i.getSystemWindowInsetLeft(), dp(14) + i.getSystemWindowInsetTop(), side + dp(18) + i.getSystemWindowInsetRight(), dp(14) + i.getSystemWindowInsetBottom());
            return i;
        });
        TextView title = words(Door.name(this), 28);
        title.setAccessibilityHeading(true);
        page.addView(title);
        says = words("One finger moves, a tap clicks. Two fingers scroll or right-click.", 17);
        says.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        page.addView(says);
        pad = new Keyboard(this);
        pad.setBackground(new Ink(this, Ink.Is.PANEL, R.color.lilac));
        pad.setContentDescription("Touchpad for the laptop");
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, 0, 1);
        p.topMargin = p.bottomMargin = dp(10);
        page.addView(pad, p);

        LinearLayout keys = row();
        press(keys, "Click", v -> tell("{\"button\":\"left\",\"is\":\"tap\"}"));
        press(keys, "Right", v -> tell("{\"button\":\"right\",\"is\":\"tap\"}"));
        press(keys, "Type", v -> pad.type());
        press(keys, "Esc", v -> tell("{\"key\":\"Escape\"}"));
        song = words("", 17);
        song.setSingleLine();
        page.addView(song);
        LinearLayout music = row();
        press(music, "Back", v -> music("previous"));
        press(music, "Play", v -> music("play"));
        press(music, "Next", v -> music("next"));
        press(music, "−", "Quieter", v -> music("quieter"));
        press(music, "+", "Louder", v -> music("louder"));
        commands = column();
        ScrollView all = new ScrollView(this) {
            @Override protected void onMeasure(int w, int h) { super.onMeasure(w, MeasureSpec.makeMeasureSpec(dp(180), MeasureSpec.AT_MOST)); }
        };
        all.addView(commands);
        page.addView(all, new LinearLayout.LayoutParams(-1, -2));
        setContentView(page);
    }

    @Override protected void onStart() {
        super.onStart();
        ask(Side.question("commands"), a -> {
            commands.removeAllViews();
            String off = a.optString("off");   // the laptop has the switch for the pointer, and it is off until somebody there wants it
            if (!off.isEmpty()) says.setText(off);
            JSONArray l = a.optJSONArray("commands");
            for (int i = 0; l != null && i < l.length(); i++) {
                JSONObject c = l.optJSONObject(i);
                Button b = button(c.optString("name"));
                b.setOnClickListener(v -> ask(with("run", "id", c.optString("id")), r -> { if (r.optBoolean("ok")) says.setText("Started: " + c.optString("name")); }));
                commands.addView(b, new LinearLayout.LayoutParams(-1, -2));
            }
        });
        look();
    }

    @Override protected void onStop() {
        super.onStop();
        Mouse m = mouse;
        mouse = null;
        if (m != null) m.end();
    }

    @Override protected void onDestroy() {
        super.onDestroy();
        one.shutdown();
    }

    // music and commands: one question each

    private interface Then { void is(JSONObject a); }

    private void ask(JSONObject q, Then then) {
        Context c = getApplicationContext();
        one.execute(() -> {
            JSONObject a = Together.ask(c, q);
            runOnUiThread(() -> {
                if (isDestroyed()) return;
                if (a == null) says.setText("Your laptop didn't answer. It must be on, on the same Wi-Fi, and have the newest Athena.");
                else if (a.has("why") && !a.optString("why").isEmpty()) says.setText(a.optString("why"));
                else then.is(a);
            });
        });
    }

    private static JSONObject with(String t, String key, String value) {
        try { return Side.question(t).put(key, value); } catch (JSONException e) { throw new IllegalStateException(e); }
    }

    private void music(String press) { ask(with("media", "do", press), a -> { if (!press.endsWith("er")) page.postDelayed(this::look, 500); }); }

    private void look() {
        if (isDestroyed() || one.isShutdown()) return;
        ask(with("media", "do", "look"), a -> {
            JSONArray l = a.optJSONArray("players");
            JSONObject first = l == null ? null : l.optJSONObject(0);
            song.setText(first == null ? "Nothing plays there" : (first.optString("title").isEmpty() ? first.optString("name") : first.optString("title")) + (first.optBoolean("playing") ? "" : " (paused)"));
        });
    }

    // the pointer and the keys: a line that stays

    private void tell(String m) {
        Mouse now = mouse;
        if (now == null || now.over) (mouse = now = new Mouse()).start();
        now.queue.add(m);
    }

    private final class Mouse {
        final BlockingQueue<String> queue = new LinkedBlockingQueue<>(2000) {
            @Override public boolean add(String s) { return offer(s); }   // when the Wi-Fi hangs, what is too much is dropped
        };
        volatile boolean over;
        private volatile Wire w;

        void start() { new Thread(this::run, "mouse").start(); }
        void end() { over = true; queue.offer("{\"do\":\"over\"}"); }

        private void run() {
            String why = null;
            try {
                w = Door.open(getApplicationContext(), 8_000);
                if (w == null) { why = Post.AWAY; return; }
                w.send("{\"t\":\"touch\"}");
                JSONObject a;
                try { a = w.hear(); } catch (Exception e) { why = Post.OLD.replace(", then send again", ""); return; }
                if (!a.optString("t").equals("touch")) { why = a.optString("why", "The laptop couldn't do that."); return; }
                w.patience(0);
                Thread ears = new Thread(() -> {
                    try {
                        JSONObject m = w.hear();
                        if (!over) say(m.optString("why"));
                    } catch (Exception e) { /* it is over */ }
                    over = true;
                    w.close();
                }, "mouse ears");
                ears.setDaemon(true);
                ears.start();
                for (long used = SystemClock.uptimeMillis(); SystemClock.uptimeMillis() - used < QUIET; ) {
                    String m = queue.poll(5, TimeUnit.SECONDS);
                    if (m == null) { w.send("{\"do\":\"here\"}"); continue; }
                    used = SystemClock.uptimeMillis();
                    w.send(m);
                    if (m.contains("\"over\"")) return;
                }
                w.send("{\"do\":\"over\"}");
            } catch (Exception e) {
                if (!over) why = "The line to the laptop broke. Touch again.";
            } finally {
                boolean told = over;
                over = true;
                if (w != null) w.close();
                if (why != null && !told) say(why);
            }
        }

        private void say(String why) { runOnUiThread(() -> { if (!isDestroyed() && !why.isEmpty()) says.setText(why); }); }
    }

    /** The pad. It is also the place where the phone's keyboard writes: every letter goes on at once and none stays here. */
    private final class Keyboard extends View {
        private final Pad pad = new Pad(getResources().getDisplayMetrics().density, Remote.this::tell);
        Keyboard(Context c) {
            super(c);
            setFocusable(true);
            setFocusableInTouchMode(true);
        }

        void type() {
            requestFocus();
            getSystemService(InputMethodManager.class).showSoftInput(this, 0);
        }

        @SuppressWarnings("ClickableViewAccessibility")   // the buttons below do the same for who can't see it
        @Override public boolean onTouchEvent(MotionEvent e) {
            int n = e.getPointerCount();
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_DOWN, MotionEvent.ACTION_POINTER_DOWN -> pad.down(n, e.getX(), e.getY(), e.getEventTime());
                case MotionEvent.ACTION_MOVE -> pad.move(e.getX(), e.getY());
                case MotionEvent.ACTION_UP, MotionEvent.ACTION_POINTER_UP -> {
                    int stays = e.getActionIndex() == 0 && n > 1 ? 1 : 0;   // the pointer doesn't jump to the finger that is left
                    pad.up(n - 1, e.getX(stays), e.getY(stays), e.getEventTime());
                }
                case MotionEvent.ACTION_CANCEL -> pad.cancel();
                default -> { }
            }
            return true;
        }

        @Override public boolean onCheckIsTextEditor() { return true; }

        @Override public InputConnection onCreateInputConnection(EditorInfo i) {
            i.inputType = InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD;
            i.imeOptions = EditorInfo.IME_FLAG_NO_FULLSCREEN | EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING | EditorInfo.IME_ACTION_NONE;
            return new BaseInputConnection(this, false) {
                private String half = "";
                @Override public boolean commitText(CharSequence t, int at) { half = ""; return text(t); }
                @Override public boolean setComposingText(CharSequence t, int at) { half = t.toString(); return true; }
                @Override public boolean finishComposingText() { String t = half; half = ""; return text(t); }
                @Override public boolean deleteSurroundingText(int before, int after) {
                    for (int n = 0; n < Math.min(50, before); n++) key("BackSpace");
                    return true;
                }
                @Override public boolean sendKeyEvent(KeyEvent e) { return e.getAction() == KeyEvent.ACTION_DOWN ? onKeyDown(e.getKeyCode(), e) : true; }
            };
        }

        @Override public boolean onKeyDown(int code, KeyEvent e) {
            String k = switch (code) {
                case KeyEvent.KEYCODE_DEL -> "BackSpace";
                case KeyEvent.KEYCODE_FORWARD_DEL -> "Delete";
                case KeyEvent.KEYCODE_ENTER -> "Return";
                case KeyEvent.KEYCODE_TAB -> "Tab";
                case KeyEvent.KEYCODE_DPAD_LEFT -> "Left";
                case KeyEvent.KEYCODE_DPAD_RIGHT -> "Right";
                case KeyEvent.KEYCODE_DPAD_UP -> "Up";
                case KeyEvent.KEYCODE_DPAD_DOWN -> "Down";
                default -> null;
            };
            if (k != null) { key(k); return true; }
            return e.getUnicodeChar() > 31 ? text(new String(Character.toChars(e.getUnicodeChar()))) : super.onKeyDown(code, e);
        }

        private void key(String k) { tell("{\"key\":\"" + k + "\"}"); }
        private boolean text(CharSequence t) {
            String[] lines = t.toString().split("\n", -1);
            for (int n = 0; n < lines.length; n++) {
                if (n > 0) key("Return");
                for (int at = 0; at < lines[n].length(); at += 400) try { tell(new JSONObject().put("text", lines[n].substring(at, Math.min(lines[n].length(), at + 400))).toString()); } catch (JSONException e) { /* cannot be */ }
            }
            return true;
        }
    }

    // how it looks

    private LinearLayout column() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        return l;
    }

    private LinearLayout row() {
        LinearLayout l = new LinearLayout(this);
        page.addView(l, new LinearLayout.LayoutParams(-1, -2));
        return l;
    }

    private void press(LinearLayout in, String name, View.OnClickListener go) { press(in, name, name, go); }
    private void press(LinearLayout in, String name, String called, View.OnClickListener go) {
        Button b = button(name);
        b.setContentDescription(called);
        b.setOnClickListener(go);
        in.addView(b, new LinearLayout.LayoutParams(0, -2, name.length() == 1 ? .6f : 1));
    }

    private Button button(String name) {
        Button b = new Button(this);
        b.setText(name);
        b.setAllCaps(false);
        b.setTextSize(19);
        b.setTypeface(hand);
        b.setTextColor(0xFF3B1F33);
        b.setMinHeight(dp(50));
        b.setPadding(dp(6), 0, dp(6), 0);
        b.setBackgroundTintList(ColorStateList.valueOf(getColor(R.color.icon)));
        return b;
    }

    private TextView words(String s, int size) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(getColor(R.color.ink));
        t.setTypeface(hand);
        return t;
    }

    private int dp(float v) { return Math.round(v * getResources().getDisplayMetrics().density); }
}
