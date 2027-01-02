package in.grabthrow.helper;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.List;

/** The page "Screens" of Athena's home: every connected device, a tap shows its screen; and who may see this one. */
final class Screens {
    /** A connected device. friend or laptop, never both. */
    record One(String mark, String name, Friends.One friend, Laptops.One laptop) {
        boolean phone() { return friend != null; }
    }

    static List<One> all(Context c) {
        List<One> l = new ArrayList<>();
        for (Laptops.One o : Laptops.all(c)) l.add(new One(Lookers.mark(Door.bytes(o.key())), o.called(), null, o));
        for (Friends.One f : Friends.all(c)) if (!f.tv) l.add(new One(Lookers.mark(f.key()), f.name, f, null));
        return l;
    }

    static One find(Context c, String mark) {
        for (One o : all(c)) if (o.mark.equals(mark)) return o;
        return null;
    }

    private final Activity a;
    private final Typeface hand;
    Screens(Activity a) { this.a = a; hand = a.getResources().getFont(R.font.patrick_hand); }

    /** The devices, each with a picture of what it is. */
    View devices() {
        LinearLayout box = panel(R.color.lilac);
        box.addView(words("Screens", 26));
        List<One> all = all(a);
        if (all.isEmpty()) box.addView(words("Connect a device first", 17));
        for (One o : all) {
            LinearLayout row = new LinearLayout(a);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setPadding(0, dp(6), 0, dp(6));
            ImageView p = new ImageView(a);
            p.setImageResource(o.phone() ? R.drawable.phone : R.drawable.laptop);
            row.addView(p, new LinearLayout.LayoutParams(dp(64), dp(60)));
            TextView name = words(o.name, 21);
            name.setPadding(dp(12), 0, dp(8), 0);
            row.addView(name, new LinearLayout.LayoutParams(0, -2, 1));
            ImageView go = new ImageView(a);
            go.setImageDrawable(new Ink(a, Ink.Is.ARROW, R.color.tomato));
            row.addView(go, new LinearLayout.LayoutParams(dp(24), dp(22)));
            press(row, "See the screen of " + o.name, v -> a.startActivity(new Intent(a, Watch.class).putExtra("mark", o.mark)));
            box.addView(row, new LinearLayout.LayoutParams(-1, -2));
        }
        return box;
    }

    /** Who may see this one. Null while nobody may. */
    View lookers(Runnable changed) {
        var all = Lookers.all(a);
        if (all.isEmpty()) return null;
        LinearLayout box = panel(R.color.butter);
        box.addView(words("May see this phone", 23));
        for (Lookers.One o : all.values()) {
            LinearLayout row = new LinearLayout(a);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.addView(words(o.name() + (o.touches() ? ", and touch" : ""), 19), new LinearLayout.LayoutParams(0, -2, 1));
            TextView no = words("Take back", 17);
            no.setTextColor(a.getColor(R.color.tomato));
            no.setGravity(Gravity.CENTER);
            no.setMinHeight(dp(48));
            no.setPadding(dp(14), 0, dp(6), 0);
            press(no, "Take back from " + o.name(), v -> { Lookers.take(a, o.mark()); changed.run(); });
            row.addView(no);
            box.addView(row, new LinearLayout.LayoutParams(-1, -2));
        }
        return box;
    }

    private void press(View v, String says, View.OnClickListener go) {
        v.setContentDescription(says);
        v.setOnClickListener(go);
        v.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View v, android.view.accessibility.AccessibilityNodeInfo i) {
                super.onInitializeAccessibilityNodeInfo(v, i);
                i.setClassName(Button.class.getName());
            }
        });
        GradientDrawable edge = new GradientDrawable();
        edge.setColor(-1);
        edge.setCornerRadius(dp(10));
        v.setBackground(new RippleDrawable(ColorStateList.valueOf(0x33F0503C), null, edge));
    }

    private LinearLayout panel(int color) {
        LinearLayout l = new LinearLayout(a);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setBackground(new Ink(a, Ink.Is.PANEL, color));
        l.setPadding(dp(18), dp(14), dp(18), dp(16));
        return l;
    }

    private TextView words(String s, int size) {
        TextView t = new TextView(a);
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(a.getColor(R.color.ink));
        t.setTypeface(hand);
        return t;
    }

    private int dp(float v) { return Math.round(v * a.getResources().getDisplayMetrics().density); }
}
