package in.grabthrow.helper;

import android.app.Activity;
import android.content.Context;
import android.graphics.*;
import android.graphics.drawable.Drawable;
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
    private LinearLayout page, commands, off;
    private TextView says, song, why;
    private Button wish;
    private View play;
    private boolean playing;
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
        LinearLayout top = new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        ImageView laptop = new ImageView(this);
        laptop.setImageResource(R.drawable.laptop);
        laptop.setRotation(-5);
        top.addView(laptop, new LinearLayout.LayoutParams(dp(58), dp(54)));
        LinearLayout bubble = column();
        bubble.setBackground(new Ink(this, Ink.Is.BUBBLE, R.color.card));
        bubble.setPadding(dp(24), dp(9), dp(16), dp(13));
        TextView title = words(Door.name(this), 23);
        title.setAccessibilityHeading(true);
        title.setSingleLine();
        title.setEllipsize(android.text.TextUtils.TruncateAt.END);
        bubble.addView(title);
        says = words(HOW, 16);
        says.setTextColor(getColor(R.color.soft));
        says.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        bubble.addView(says);
        top.addView(bubble, new LinearLayout.LayoutParams(0, -2, 1));
        page.addView(top);

        FrameLayout desk = new FrameLayout(this);
        pad = new Keyboard(this);
        pad.setBackground(new Ink(this, Ink.Is.PANEL, R.color.lilac));
        pad.setContentDescription("Touchpad for the laptop");
        desk.addView(pad);
        desk.addView(off = off(), new FrameLayout.LayoutParams(-1, -1));
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, 0, 1);
        p.topMargin = p.bottomMargin = dp(10);
        page.addView(desk, p);

        LinearLayout keys = row(page);
        press(keys, "Click", v -> tell("{\"button\":\"left\",\"is\":\"tap\"}"));
        press(keys, "Right", "Right click", v -> tell("{\"button\":\"right\",\"is\":\"tap\"}"));
        press(keys, "Type", v -> pad.type());
        press(keys, "Esc", v -> tell("{\"key\":\"Escape\"}"));

        LinearLayout box = column();
        box.setBackground(new Ink(this, Ink.Is.PANEL, R.color.butter));
        box.setPadding(dp(16), dp(12), dp(16), dp(15));
        song = words("", 19);
        song.setSingleLine();
        song.setEllipsize(android.text.TextUtils.TruncateAt.END);
        box.addView(song);
        LinearLayout music = row(box);
        music.setGravity(Gravity.CENTER_VERTICAL);
        sign(music, Sign.Is.QUIETER, "Quieter", 46, v -> music("quieter"));
        sign(music, Sign.Is.BACK, "Previous song", 46, v -> music("previous"));
        play = sign(music, Sign.Is.PLAY, "Play or pause", 62, v -> music("play"));
        sign(music, Sign.Is.NEXT, "Next song", 46, v -> music("next"));
        sign(music, Sign.Is.LOUDER, "Louder", 46, v -> music("louder"));
        LinearLayout.LayoutParams under = new LinearLayout.LayoutParams(-1, -2);
        under.topMargin = dp(8);
        page.addView(box, under);
        commands = column();
        ScrollView all = new ScrollView(this) {
            @Override protected void onMeasure(int w, int h) { super.onMeasure(w, MeasureSpec.makeMeasureSpec(dp(150), MeasureSpec.AT_MOST)); }
        };
        all.addView(commands);
        page.addView(all, new LinearLayout.LayoutParams(-1, -2));
        setContentView(page);
    }

    private static final String HOW = "One finger moves, a tap clicks. Two fingers scroll or right-click.";

    /** What lies over the pad as long as the laptop hasn't allowed it. */
    private LinearLayout off() {
        LinearLayout l = column();
        l.setGravity(Gravity.CENTER);
        l.setPadding(dp(22), dp(14), dp(22), dp(18));
        l.setBackground(new Ink(this, Ink.Is.PANEL, R.color.lilac));
        l.setClickable(true);   // no touch gets through to the pad
        ImageView m = new ImageView(this);
        m.setImageResource(R.drawable.mouse);
        l.addView(m, new LinearLayout.LayoutParams(dp(104), dp(96)));
        why = words("", 19);
        why.setGravity(Gravity.CENTER);
        why.setPadding(0, dp(8), 0, dp(12));
        why.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        l.addView(why);
        wish = button("Ask my laptop", R.color.icon);
        wish.setOnClickListener(v -> wish());
        l.addView(wish, new LinearLayout.LayoutParams(-2, -2));
        l.setVisibility(View.GONE);
        return l;
    }

    /** words: why the pad doesn't work, or empty when it does. */
    private void shut(String words) {
        off.setVisibility(words.isEmpty() ? View.GONE : View.VISIBLE);
        says.setText(words.isEmpty() ? HOW : "Mouse, music & more");
        if (words.isEmpty()) return;
        boolean can = words.contains("Allow");   // else the laptop can't do it at all, and asking doesn't help
        why.setText(can ? "The touchpad is off" : words);
        wish.setVisibility(can ? View.VISIBLE : View.GONE);
        wish.setEnabled(true);
    }

    private void wish() {
        wish.setEnabled(false);
        why.setText("Now tap “Allow” on your laptop");
        ask(Side.question("pointer"), a -> { if (a.optBoolean("on")) shut(""); else wait(17); });
    }

    private void wait(int more) {
        page.postDelayed(() -> {
            if (isDestroyed() || one.isShutdown() || off.getVisibility() != View.VISIBLE) return;
            ask(Side.question("commands"), a -> {
                String now = a.optString("off");
                if (now.isEmpty()) { shut(""); page.performHapticFeedback(HapticFeedbackConstants.CONFIRM); }
                else if (more > 0) wait(more - 1);
                else shut(now);
            });
        }, 2000);
    }

    @Override protected void onStart() {
        super.onStart();
        ask(Side.question("commands"), a -> {
            commands.removeAllViews();
            shut(a.optString("off"));   // the laptop has the switch for the pointer, and it is off until somebody there wants it
            JSONArray l = a.optJSONArray("commands");
            for (int i = 0; l != null && i < l.length(); i++) {
                JSONObject c = l.optJSONObject(i);
                Button b = button(c.optString("name"), R.color.blush);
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
                if (a == null) { wish.setEnabled(true); says.setText("Your laptop didn't answer. It must be on, on the same Wi-Fi, and have the newest Athena."); }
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
            boolean now = first != null && first.optBoolean("playing");
            if (now != playing) { playing = now; play.setBackground(new Sign(now ? Sign.Is.PAUSE : Sign.Is.PLAY)); }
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

    private LinearLayout row(LinearLayout in) {
        LinearLayout l = new LinearLayout(this);
        in.addView(l, new LinearLayout.LayoutParams(-1, -2));
        return l;
    }

    private void press(LinearLayout in, String name, View.OnClickListener go) { press(in, name, name, go); }
    private void press(LinearLayout in, String name, String called, View.OnClickListener go) {
        Button b = button(name, R.color.card);
        b.setContentDescription(called);
        b.setOnClickListener(go);
        in.addView(b, new LinearLayout.LayoutParams(0, -2, 1));
    }

    private View sign(LinearLayout in, Sign.Is is, String called, int size, View.OnClickListener go) {
        FrameLayout room = new FrameLayout(this);
        Button b = new Button(this);
        b.setBackground(new Sign(is));
        b.setStateListAnimator(null);
        b.setContentDescription(called);
        b.setOnClickListener(v -> { sink(v); go.onClick(v); });
        room.addView(b, new FrameLayout.LayoutParams(dp(Math.max(48, size)), dp(Math.max(48, size)), Gravity.CENTER));
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, -2, 1);
        p.topMargin = dp(6);
        in.addView(room, p);
        return b;
    }

    private Button button(String name, int color) {
        Button b = new Button(this);
        b.setText(name);
        b.setAllCaps(false);
        b.setTextSize(19);
        b.setTypeface(hand);
        b.setTextColor(getColor(R.color.ink));
        b.setMinHeight(dp(54));
        b.setMinimumWidth(0);
        b.setMinWidth(0);
        b.setStateListAnimator(null);
        b.setBackground(new Ink(this, Ink.Is.PANEL, color));
        b.setPadding(dp(20), dp(4), dp(20), dp(8));
        b.setOnTouchListener((v, e) -> { if (e.getActionMasked() == MotionEvent.ACTION_DOWN) sink(v); return false; });
        return b;
    }

    /** A little press, like a rubber stamp. */
    private void sink(View v) { v.animate().scaleX(.93f).scaleY(.93f).setDuration(60).withEndAction(() -> v.animate().scaleX(1).scaleY(1).setDuration(120)); }

    /** The buttons for the music, drawn with the same pen as everything else. */
    private final class Sign extends Drawable {
        enum Is {BACK, PLAY, PAUSE, NEXT, QUIETER, LOUDER}
        private final Is is;
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        Sign(Is is) { this.is = is; p.setStrokeCap(Paint.Cap.ROUND); p.setStrokeJoin(Paint.Join.ROUND); }

        @Override public void draw(Canvas c) {
            Rect b = getBounds();
            float x = b.exactCenterX(), y = b.exactCenterY(), r = Math.min(b.width(), b.height()) / 2f - dp(3), u = r / 10;
            int ink = getColor(R.color.line);
            p.setStyle(Paint.Style.FILL);
            p.setColor(getColor(is == Is.PLAY || is == Is.PAUSE ? R.color.icon : R.color.card));
            c.drawOval(x - r, y - r * .97f, x + r, y + r * .97f, p);
            p.setColor(ink);
            p.setStrokeWidth(dp(2.4f));
            p.setStyle(Paint.Style.STROKE);
            c.drawOval(x - r, y - r * .97f, x + r, y + r * .97f, p);
            Path h = new Path();
            switch (is) {
                case PLAY -> triangle(h, x - 3 * u, x + 5 * u, y, 5 * u);
                case PAUSE -> { h.addRoundRect(x - 4.2f * u, y - 4.6f * u, x - 1.2f * u, y + 4.6f * u, u, u, Path.Direction.CW); h.addRoundRect(x + 1.2f * u, y - 4.6f * u, x + 4.2f * u, y + 4.6f * u, u, u, Path.Direction.CW); }
                case NEXT -> { triangle(h, x - 4 * u, x + 2.4f * u, y, 4.2f * u); c.drawLine(x + 4.4f * u, y - 4 * u, x + 4.4f * u, y + 4 * u, p); }
                case BACK -> { triangle(h, x + 4 * u, x - 2.4f * u, y, 4.2f * u); c.drawLine(x - 4.4f * u, y - 4 * u, x - 4.4f * u, y + 4 * u, p); }
                default -> {
                    c.drawLine(x - 4.4f * u, y, x + 4.4f * u, y, p);
                    if (is == Is.LOUDER) c.drawLine(x, y - 4.4f * u, x, y + 4.4f * u, p);
                }
            }
            p.setStyle(Paint.Style.FILL_AND_STROKE);
            p.setStrokeWidth(dp(1.5f));
            c.drawPath(h, p);
        }

        private void triangle(Path h, float from, float to, float y, float tall) { h.moveTo(from, y - tall); h.lineTo(to, y); h.lineTo(from, y + tall); h.close(); }
        @Override public void setAlpha(int a) { p.setAlpha(a); }
        @Override public void setColorFilter(ColorFilter f) { p.setColorFilter(f); }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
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
