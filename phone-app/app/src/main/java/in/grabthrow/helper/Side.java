package in.grabthrow.helper;

import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import org.json.JSONException;
import org.json.JSONObject;

/** The part of Athena's home for what phone and laptop share between throws. */
final class Side extends LinearLayout {
    private final Typeface hand = getResources().getFont(R.font.patrick_hand);
    private final java.util.Map<String, java.util.function.Consumer<Boolean>> toggles = new java.util.LinkedHashMap<>();
    private boolean rings;

    Side(Context c) {
        super(c);
        setOrientation(VERTICAL);
        setBackground(new Ink(c, Ink.Is.PANEL, R.color.butter));
        setPadding(dp(18), dp(14), dp(18), dp(16));
        TextView title = words("Phone & laptop", 26);
        title.setAccessibilityHeading(true);
        addView(title);

        TextView ring = row("Ring my laptop", Ink.Is.ARROW);
        Runnable over = () -> {
            rings = false;
            ring.setText("Ring my laptop");
        };
        ring.setOnClickListener(v -> ask(question(rings ? "hush" : "ring"), a -> {
            rings = a.optBoolean("ringing");
            ring.setText(rings ? "Stop ringing" : "Ring my laptop");
            v.removeCallbacks(over);
            if (rings) v.postDelayed(over, 60_000);
        }));
        row("Notifications", Ink.Is.ARROW).setOnClickListener(v -> c.startActivity(new android.content.Intent(c, News.class)));
        row("Scan the laptop's code again", Ink.Is.ARROW).setOnClickListener(v -> c.startActivity(Pairing.laptop(c)));
        toggle("One clipboard", "clip");
        toggle("Lock when I leave", "leave");
        new Thread(() -> {
            JSONObject a = Together.ask(c.getApplicationContext(), question("switches"));
            if (a != null && a.optBoolean("ok")) post(() -> switched(a));
        }, "side").start();
    }

    static JSONObject question(String t) {
        try {
            return new JSONObject().put("t", t);
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    interface Answer { void of(JSONObject a); }

    /** Says in words when it didn't work. */
    private void ask(JSONObject question, Answer then) {
        Context c = getContext().getApplicationContext();
        new Thread(() -> {
            JSONObject a = Together.ask(c, question);
            post(() -> {
                if (a == null) say("The laptop didn't answer. It is off, asleep or on another Wi-Fi.");
                else if (!a.optBoolean("ok")) say(a.optString("why", "The laptop couldn't do that."));
                else then.of(a);
            });
        }, "side").start();
    }

    /** The laptop has the last word on how it stands; until it answers, nothing is ticked that may not be. */
    private void toggle(String name, String key) {
        TextView t = row(name, Ink.Is.BOX);
        boolean[] is = {false};
        java.util.function.Consumer<Boolean> show = on -> {
            is[0] = on;
            t.setCompoundDrawablesRelativeWithIntrinsicBounds(null, null, new Ink(getContext(), on ? Ink.Is.TICKED : Ink.Is.BOX, R.color.card), null);
            t.setContentDescription(name + (on ? ", on" : ", off"));
        };
        toggles.put(key, show);
        t.setOnClickListener(v -> {
            try {
                ask(question("switches").put("set", new JSONObject().put(key, !is[0])), this::switched);
            } catch (JSONException e) { /* cannot be */ }
        });
    }

    private void switched(JSONObject a) {
        toggles.forEach((key, show) -> show.accept(a.optBoolean(key)));
        if (a.has("clip")) Board.set(getContext(), a.optBoolean("clip"));
    }

    private void say(String s) { Toast.makeText(getContext(), s, Toast.LENGTH_LONG).show(); }

    private TextView words(String s, int size) {
        TextView t = new TextView(getContext());
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(getContext().getColor(R.color.ink));
        t.setTypeface(hand);
        return t;
    }

    private TextView row(String name, Ink.Is end) {
        TextView t = words(name, 19);
        t.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        t.setMinHeight(dp(48));
        t.setCompoundDrawablesRelativeWithIntrinsicBounds(null, null, new Ink(getContext(), end, end == Ink.Is.BOX ? R.color.card : R.color.tomato), null);
        GradientDrawable edge = new GradientDrawable();
        edge.setColor(-1);
        edge.setCornerRadius(dp(10));
        t.setBackground(new RippleDrawable(ColorStateList.valueOf(0x33F0503C), null, edge));
        t.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View v, android.view.accessibility.AccessibilityNodeInfo i) {
                super.onInitializeAccessibilityNodeInfo(v, i);
                i.setClassName(Button.class.getName());
            }
        });
        addView(t, new LayoutParams(-1, -2));
        return t;
    }

    private int dp(float v) { return Math.round(v * getResources().getDisplayMetrics().density); }
}
