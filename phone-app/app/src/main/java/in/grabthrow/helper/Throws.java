package in.grabthrow.helper;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.text.TextUtils;
import android.text.format.DateFormat;
import android.view.Gravity;
import android.view.Menu;
import android.view.MenuItem;
import android.view.View;
import android.view.ViewGroup;
import android.widget.AbsListView;
import android.widget.BaseAdapter;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.PopupMenu;
import android.widget.TextView;
import android.widget.Toast;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.json.JSONObject;

/** The recent throws, a part at a time. A tap opens one again. */
public class Throws extends Activity {
    private static final int PART = 20;
    private static final String[] PICKS = {"All", "Sent", "Received"};
    private static final int[] DOTS = {R.color.blush, R.color.butter, R.color.lilac};

    private final List<Object> rows = new ArrayList<>();   // a day, or one throw
    private final Map<String, Drawable> icons = new HashMap<>();
    private final Rows list = new Rows();
    private Typeface hand;
    private List<JSONObject> all = List.of(), wanted = List.of();
    private int pick, shown;
    private LocalDate last;
    private ListView view;
    private TextView none;
    private final TextView[] picks = new TextView[PICKS.length];

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        hand = getResources().getFont(R.font.patrick_hand);
        pick = b == null ? 0 : b.getInt("pick");
        LinearLayout page = new LinearLayout(this), top = new LinearLayout(this), row = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setBackgroundColor(getColor(R.color.paper));
        top.setGravity(Gravity.CENTER_VERTICAL);
        top.setPadding(dp(18), dp(14), dp(14), dp(6));
        top.addView(words("Recent throws", 30, R.color.ink), new LinearLayout.LayoutParams(0, -2, 1));
        top.addView(pill("More", R.color.card, this::more));
        page.addView(top);
        row.setPadding(dp(18), dp(4), dp(14), dp(6));
        for (int i = 0; i < PICKS.length; i++) {
            int n = i;
            picks[i] = pill(PICKS[i], R.color.card, v -> { pick = n; fill(PART); view.setSelection(0); });
            LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-2, -2);
            p.setMarginEnd(dp(8));
            row.addView(picks[i], p);
        }
        page.addView(row);
        view = new ListView(this);
        view.setDivider(null);
        view.setSelector(new ColorDrawable(0));
        view.setVerticalScrollBarEnabled(false);
        view.setClipToPadding(false);
        view.setAdapter(list);
        view.setOnItemClickListener((l, v, i, id) -> open((JSONObject) rows.get(i)));
        view.setOnItemLongClickListener((l, v, i, id) -> { menu(v, (JSONObject) rows.get(i)); return true; });
        view.setOnScrollListener(new AbsListView.OnScrollListener() {
            @Override public void onScrollStateChanged(AbsListView v, int state) { }
            @Override public void onScroll(AbsListView v, int first, int seen, int count) { if (seen > 0 && first + seen > rows.size() - 8 && shown < wanted.size()) v.post(() -> next(PART)); }
        });
        none = words("", 28, R.color.soft);
        none.setGravity(Gravity.CENTER);
        FrameLayout body = new FrameLayout(this);
        body.addView(view);
        body.addView(none, new FrameLayout.LayoutParams(-1, -1));
        page.addView(body, new LinearLayout.LayoutParams(-1, 0, 1));
        page.setOnApplyWindowInsetsListener((v, i) -> {
            int side = Room.side(this, Room.LINE);   // on a wide screen the time stays near its name
            v.setPadding(Math.max(side, i.getSystemWindowInsetLeft()), i.getSystemWindowInsetTop(), Math.max(side, i.getSystemWindowInsetRight()), 0);
            view.setPadding(dp(8), 0, dp(8), dp(16) + i.getSystemWindowInsetBottom());
            return i;
        });
        setContentView(page);
    }

    @Override protected void onSaveInstanceState(Bundle b) { super.onSaveInstanceState(b); b.putInt("pick", pick); }
    @Override public void onConfigurationChanged(android.content.res.Configuration c) { super.onConfigurationChanged(c); getWindow().getDecorView().requestApplyInsets(); }
    @Override protected void onResume() { super.onResume(); read(); }

    private void read() { all = Later.lines(this); all.addAll(Recent.all(this)); fill(Math.max(PART, shown)); }

    private void fill(int many) {
        wanted = new ArrayList<>();
        for (JSONObject o : all) if (pick == 0 || o.optString("way").equals(pick == 1 ? Recent.SENT : Recent.RECEIVED)) wanted.add(o);
        for (int i = 0; i < picks.length; i++) { paint(picks[i], i == pick ? R.color.icon : R.color.card); picks[i].setSelected(i == pick); }
        rows.clear();
        shown = 0;
        last = null;
        next(many);
        none.setVisibility(wanted.isEmpty() ? View.VISIBLE : View.GONE);
        none.setText(Recent.on(this) ? "No throws yet" : "This list is off");
    }

    private void next(int many) {
        for (int end = Math.min(wanted.size(), shown + many); shown < end; shown++) {
            JSONObject o = wanted.get(shown);
            LocalDate d = Recent.day(o);
            if (!d.equals(last)) rows.add(last = d);
            rows.add(o);
        }
        list.notifyDataSetChanged();
    }

    private String day(LocalDate d) {
        long ago = java.time.temporal.ChronoUnit.DAYS.between(d, LocalDate.now());
        return ago <= 0 ? "Today" : ago == 1 ? "Yesterday" : d.format(DateTimeFormatter.ofPattern(ago < 7 ? "EEEE" : d.getYear() == LocalDate.now().getYear() ? "d MMMM" : "d MMMM yyyy"));
    }

    private final class Rows extends BaseAdapter {
        @Override public int getCount() { return rows.size(); }
        @Override public Object getItem(int i) { return rows.get(i); }
        @Override public long getItemId(int i) { return i; }
        @Override public int getViewTypeCount() { return 2; }
        @Override public int getItemViewType(int i) { return rows.get(i) instanceof LocalDate ? 0 : 1; }
        @Override public boolean areAllItemsEnabled() { return false; }
        @Override public boolean isEnabled(int i) { return getItemViewType(i) == 1; }
        @Override public View getView(int i, View old, ViewGroup in) {
            if (rows.get(i) instanceof LocalDate d) {
                TextView t = old != null ? (TextView) old : words("", 21, R.color.ink);
                t.setPadding(dp(12), dp(18), dp(12), dp(2));
                t.setText(day(d));
                return t;
            }
            Line l = old != null ? (Line) old : new Line();
            l.show((JSONObject) rows.get(i));
            return l;
        }
    }

    /** One line. It is used again for the next throw that scrolls into sight. */
    private final class Line extends LinearLayout {
        final ImageView icon = new ImageView(Throws.this);
        final TextView letter = words("", 21, R.color.ink), what = words("", 19, R.color.ink), way = words("", 15, R.color.soft), at = words("", 15, R.color.soft);
        final GradientDrawable dot = new GradientDrawable();

        Line() {
            super(Throws.this);
            setGravity(Gravity.CENTER_VERTICAL);
            setPadding(dp(12), dp(7), dp(12), dp(7));
            GradientDrawable edge = new GradientDrawable();
            edge.setColor(-1);
            edge.setCornerRadius(dp(14));
            setBackground(new RippleDrawable(ColorStateList.valueOf(0x33FF7FA0), null, edge));
            dot.setShape(GradientDrawable.OVAL);
            letter.setGravity(Gravity.CENTER);
            letter.setBackground(dot);
            FrameLayout sign = new FrameLayout(Throws.this);
            sign.addView(letter, new FrameLayout.LayoutParams(-1, -1));
            sign.addView(icon, new FrameLayout.LayoutParams(-1, -1));
            addView(sign, new LayoutParams(dp(42), dp(42)));
            LinearLayout says = new LinearLayout(Throws.this);
            says.setOrientation(VERTICAL);
            says.setPadding(dp(14), 0, dp(10), 0);
            for (TextView t : new TextView[]{what, way}) { t.setSingleLine(); t.setEllipsize(TextUtils.TruncateAt.END); says.addView(t); }
            addView(says, new LayoutParams(0, -2, 1));
            addView(at);
        }

        void show(JSONObject o) {
            String name = title(o), way = o.optBoolean("phone") ? o.optString("way").equals(Recent.SENT) ? "To the other phone" : "From the other phone" : o.optString("way").equals(Recent.SENT) ? "Phone to laptop" : "Laptop to phone";
            int n = o.optInt("n", 1);
            what.setText(name);
            if (o.has("waits")) way = "Waiting for your laptop";
            this.way.setText(n > 1 ? way + " · " + n + " times" : way);
            at.setText(DateFormat.getTimeFormat(Throws.this).format(o.optLong("at")));
            Drawable d = icon(o);
            icon.setImageDrawable(d);
            letter.setVisibility(d == null ? VISIBLE : INVISIBLE);
            letter.setText(name.codePoints().filter(Character::isLetterOrDigit).mapToObj(Character::toString).findFirst().orElse("•").toUpperCase());
            dot.setColor(getColor(DOTS[Math.floorMod(name.hashCode(), DOTS.length)]));
            setContentDescription(name + ", " + this.way.getText() + ", " + at.getText());
        }
    }

    private static String title(JSONObject o) { return o.optString("title", "Something") + (o.optString("chat").isEmpty() ? "" : " · " + o.optString("chat")); }

    /** The app's own icon, or a sticker. Null: the first letter does. */
    private Drawable icon(JSONObject o) {
        String kind = o.optString("kind"), key = switch (kind) { case "file", "picture", "text" -> kind; default -> o.optString("app"); };
        if (key.isEmpty() || kind.equals("notebook")) return null;
        if (!icons.containsKey(key)) {
            Drawable d = null;
            try { d = switch (key) { case "file" -> getDrawable(R.drawable.folder); case "picture" -> getDrawable(R.drawable.photo); case "text" -> getDrawable(R.drawable.letter); default -> getPackageManager().getApplicationIcon(key); }; } catch (Exception e) { /* the app is gone */ }
            icons.put(key, d);
        }
        return icons.get(key);
    }

    private void open(JSONObject o) {
        String to = o.optString("open"), app = o.optString("app");
        try {
            if (to.startsWith("athena:notes/")) { String[] at = to.split("/"); startActivity(Notes.at(this, Uri.decode(at[1]), Integer.parseInt(at[2]), at[3].equals("Cute"))); return; }
            if (to.startsWith("content:")) { file(Uri.parse(to)); return; }
            if (to.matches("https?://.*")) { Links.open(this, to, o.optString("title"), ""); return; }
            Intent i = app.isEmpty() ? null : getPackageManager().getLaunchIntentForPackage(app);
            if (i != null) { startActivity(i); return; }
        } catch (RuntimeException e) {
            android.util.Log.w(Catch.TAG, "again " + e.getClass().getSimpleName());
        }
        say(to.startsWith("content:") ? "It isn't here any more" : "There is nothing to open");
    }

    private void file(Uri u) {
        String type = getContentResolver().getType(u);
        if (type == null) throw new IllegalStateException("gone");
        Intent i = new Intent(Intent.ACTION_VIEW).setDataAndType(u, type).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION);
        try { startActivity(i); } catch (ActivityNotFoundException e) { startActivity(i.setDataAndType(u, "*/*")); }
    }

    private void menu(View at, JSONObject o) {
        PopupMenu m = new PopupMenu(this, at, Gravity.END);
        if (o.has("waits")) {
            m.getMenu().add("Open");
            m.getMenu().add("Take back");
            m.setOnMenuItemClickListener(i -> {
                if (i.getTitle().toString().equals("Open")) open(o);
                else { say(Later.back(this, o.optString("waits")) ? "Taken back" : "It is on your laptop already"); read(); }
                return true;
            });
            m.show();
            return;
        }
        String to = o.optString("open");
        boolean can = Kde.here(this) && (to.matches("https?://.*") || to.startsWith("content:"));
        for (String s : can ? new String[]{"Open", "Throw to laptop", "Remove"} : new String[]{"Open", "Remove"}) m.getMenu().add(s);
        m.setOnMenuItemClickListener(i -> {
            switch (i.getTitle().toString()) {
                case "Open" -> open(o);
                case "Remove" -> { Recent.remove(this, o); read(); }
                default -> {
                    try { if (to.startsWith("content:")) Kde.send(this, new ArrayList<>(List.of(Uri.parse(to)))); else Kde.send(this, to); }
                    catch (RuntimeException e) { say("This phone has nothing to open that with"); }
                }
            }
            return true;
        });
        m.show();
    }

    private void more(View at) {
        PopupMenu p = new PopupMenu(this, at);
        Menu m = p.getMenu();
        MenuItem keep = m.add("Keep this list").setCheckable(true).setChecked(Recent.on(this)), names = m.add("Show chat names").setCheckable(true).setChecked(Recent.names(this)), clear = m.add("Clear all").setEnabled(!all.isEmpty());
        p.setOnMenuItemClickListener(i -> {
            if (i == keep) {
                Recent.on(this, !Recent.on(this));
                if (!Recent.on(this) && !all.isEmpty()) ask("Clear what is already here?", "Leave it");
            } else if (i == names) Recent.names(this, !Recent.names(this));
            else if (i == clear) ask("Clear the whole list?", "Cancel");
            read();
            return true;
        });
        p.show();
    }

    private void ask(String what, String no) {
        new AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Light_Dialog_Alert).setTitle(what).setNegativeButton(no, null).setPositiveButton("Clear all", (d, w) -> { Recent.clear(this); read(); }).show();
    }

    private void say(String s) { Toast.makeText(this, s, Toast.LENGTH_SHORT).show(); }

    private TextView pill(String s, int color, View.OnClickListener tap) {
        TextView t = words(s, 18, R.color.ink);
        t.setGravity(Gravity.CENTER);
        t.setMinHeight(dp(44));
        t.setPadding(dp(16), 0, dp(16), 0);
        t.setOnClickListener(tap);
        paint(t, color);
        return t;
    }

    private void paint(TextView t, int color) {
        GradientDrawable g = new GradientDrawable();
        g.setCornerRadius(dp(22));
        g.setColor(getColor(color));
        t.setBackground(g);
        t.setTextColor(color == R.color.icon ? 0xFF3B1F33 : getColor(R.color.ink));
    }

    private TextView words(String s, int size, int color) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(size);
        t.setTypeface(hand);
        t.setTextColor(getColor(color));
        return t;
    }

    private int dp(float n) { return Math.round(n * getResources().getDisplayMetrics().density); }
}
