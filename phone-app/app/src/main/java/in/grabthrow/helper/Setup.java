package in.grabthrow.helper;

import android.Manifest;
import android.accessibilityservice.AccessibilityService;
import android.app.Activity;
import android.app.ActivityManager;
import android.app.NotificationManager;
import android.content.*;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.*;
import android.net.Uri;
import android.os.*;
import android.provider.Settings;
import android.util.Log;
import android.view.*;
import android.widget.*;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Gets Athena ready, one thing after the other, and only what this very phone still needs. A thing ticks itself as soon as it is done. */
public class Setup extends Activity {
    /** One switch, and where it is. */
    private static final class Step {
        final String id, name, how, stops;
        final int picture;
        final boolean done;
        final List<Intent> pages;

        Step(String id, String name, String how, String stops, int picture, boolean done, List<Intent> pages) {
            this.id = id;
            this.name = name;
            this.how = how;
            this.stops = stops;
            this.picture = picture;
            this.done = done;
            this.pages = pages;
        }
    }

    private static SharedPreferences notes(Context c) {
        return c.getSharedPreferences("setup", MODE_PRIVATE);
    }

    /** Everything this phone needs, done or not, in the order in which it is easiest. */
    private static List<Step> steps(Context c) {
        List<Step> l = new ArrayList<>();
        Brand b = Brand.of(c);
        ComponentName eyes = new ComponentName(c, Grabber.class), ears = new ComponentName(c, Opener.class);
        Uri me = Uri.parse("package:" + c.getPackageName());

        must(l, "laptop", "Meet your laptop", "Open \"Athena: Set up phone\" there and scan its code", null, R.drawable.laptop, Door.known(c) || !Friends.all(c).isEmpty(), List.of());
        must(l, "eyes", "Grab from this screen", b.apps(), null, R.drawable.hand_grab, Grabber.on != null, List.of(lit(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS), eyes)));
        Intent all = lit(new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS), ears);
        must(l, "ears", "Hear the laptop calling", "Switch Athena on", null, R.drawable.laptop, c.getSystemService(NotificationManager.class).isNotificationListenerAccessGranted(ears),
            Build.VERSION.SDK_INT >= 30 ? List.of(new Intent(Settings.ACTION_NOTIFICATION_LISTENER_DETAIL_SETTINGS).putExtra(Settings.EXTRA_NOTIFICATION_LISTENER_COMPONENT_NAME, ears.flattenToString()), all) : List.of(all));
        // The small Android of phones with little memory has no such switch. There the screen service opens everything
        if (!c.getSystemService(ActivityManager.class).isLowRamDevice() || Settings.canDrawOverlays(c))
            must(l, "over", "Float on top", Build.VERSION.SDK_INT >= 30 ? "Find Athena, then on" : "Switch it on", null, R.drawable.hand_let_go, Settings.canDrawOverlays(c), List.of(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, me)));
        must(l, "camera", "See your hand", "", null, R.drawable.hand_open, c.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED, List.of());
        if (Build.VERSION.SDK_INT >= 30)
            must(l, "files", "Find the PDF you're reading", "Switch it on", null, R.drawable.folder, Shown.may(), List.of(new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, me), new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION)));

        if (b.jumps()) {
            Boolean may = b.mayJump(c);
            add(l, c, "jump", "Jump in front", b.jumpSwitch(), b.name + (may == null ? " may not let" : " doesn't let") + " Athena open on her own, and then nothing happens when you throw", R.drawable.photo, may, b.jumpPages(c));
        }
        PowerManager power = c.getSystemService(PowerManager.class);
        boolean held = c.getSystemService(ActivityManager.class).isBackgroundRestricted(), free = power.isIgnoringBatteryOptimizations(c.getPackageName());
        if (b.strict() || held) must(l, "awake", "Stay awake", held ? "Battery, then Unrestricted" : "Tap Allow", b.name + (held ? " puts" : " can put") + " Athena to sleep to save battery, and then she misses the throw", R.drawable.athena, free && !held,
            held ? List.of() : List.of(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, me), new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)));
        if (b.starts()) add(l, c, "start", "Start by herself", b.startSwitch(), b.name + " can keep Athena from starting again after a restart", R.drawable.icon_face, b.mayStart(c), b.startPages());
        if (b.clears()) add(l, c, "lock", "Stay when you clear all", b.lockSwitch(), "Clearing all recent apps can stop Athena on this phone", R.drawable.letter, null, List.of());
        must(l, "kde", "Get KDE Connect", "It carries your files", null, R.drawable.mouse, Kde.here(c), List.of());
        if (Kde.here(c) && Door.known(c)) must(l, "pair", "Pair KDE Connect", "Tap your laptop there, then Pair", null, R.drawable.letter, notes(c).getBoolean("linked", true), List.of());
        return l;
    }

    private static void must(List<Step> l, String id, String name, String how, String stops, int picture, boolean done, List<Intent> pages) {
        l.add(new Step(id, name, how, stops, picture, done, pages));
    }

    /** A switch of the maker's own. Many phones don't tell how it stands, so after you were there it asks you. */
    private static void add(List<Step> l, Context c, String id, String name, String how, String stops, int picture, Boolean on, List<Intent> pages) {
        boolean said = notes(c).getBoolean(id, false);
        l.add(new Step(id, name, how, stops, picture, said || on != null && on, pages));
    }

    private static Intent lit(Intent i, ComponentName row) {
        String key = row.flattenToString();
        Bundle b = new Bundle();
        b.putString(":settings:fragment_args_key", key);   // most phones scroll there and let the row light up
        return i.putExtra(":settings:fragment_args_key", key).putExtra(":settings:show_fragment_args", b);
    }

    private static List<Step> left(Context c) {
        List<Step> l = steps(c);
        l.removeIf(s -> s.done);
        return l;
    }

    /** Only the laptop knows whether KDE Connect is paired there. One that is too old to say it is left alone. Not on the main thread. */
    static void ask(Context c) {
        JSONObject a = Together.ask(c, Side.question("linked"));
        if (a != null && a.has("linked")) notes(c).edit().putBoolean("linked", a.optBoolean("linked")).apply();
    }

    static boolean needs(Context c) { return !left(c).isEmpty(); }

    // for the other screens

    /** The very first time, this comes before everything else. */
    static void first(Activity a) {
        if (notes(a).getBoolean("met", false)) return;
        notes(a).edit().putBoolean("met", true).apply();
        if (Grabber.on == null) a.startActivity(new Intent(a, Setup.class));
    }

    /** What is still missing, for the start screen. Null when nothing is. */
    static View card(Activity a) {
        List<Step> left = left(a);
        if (left.isEmpty()) return null;
        Look l = new Look(a);
        LinearLayout card = l.column();
        card.setBackground(new Ink(a, Ink.Is.NOTE, R.color.card));
        card.setPadding(l.dp(18), l.dp(28), l.dp(18), l.dp(18));
        card.addView(l.words(left.size() == 1 ? "One last thing" : left.size() + " little things first", 23, R.color.ink));
        for (Step s : left) card.addView(l.row(s.name, false, v -> a.startActivity(new Intent(a, Setup.class).putExtra("step", s.id))));
        return card;
    }

    /** What this maker's own rules stop, in plain words. Not on the main thread. */
    static void check(Context c, JSONArray all) throws JSONException {
        List<String> wrong = new ArrayList<>();
        for (Step s : left(c)) if (s.stops != null) wrong.add(s.stops + ". In Athena on your phone, tap \"" + s.name + "\"");
        for (String s : wrong) say(all, s);

        if (!c.getPackageManager().hasSystemFeature(PackageManager.FEATURE_CAMERA_FRONT)) say(all, "This phone has no front camera, so only the laptop sees your hand");
        if (Brand.of(c).strict() && c.getSystemService(PowerManager.class).isPowerSaveMode()) say(all, "Your phone is saving battery. If a throw doesn't arrive, switch that off");
        if (notes(c).getBoolean("covered", false) && wrong.isEmpty()) say(all, "The last throw could not open on your phone. Close what is on its screen and try again");
    }

    private static void say(JSONArray all, String text) throws JSONException {
        all.put(new JSONObject().put("state", "you").put("text", text));
    }

    /** Whether the last call of the laptop brought the screen up. When it didn't, the check says why. */
    static void came(Context c, boolean up) {
        if (notes(c).getBoolean("covered", false) == up) notes(c).edit().putBoolean("covered", !up).apply();
    }

    // the screen

    private static final int CAMERA = 1;
    private Look l;
    private LinearLayout page;
    private ScrollView whole;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private String now = "", drawn = "", went = "";
    private boolean stuck;
    private volatile boolean asks;
    private int turn;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        l = new Look(this);
        if (b != null) {
            now = b.getString("now", "");
            went = b.getString("went", "");
            stuck = b.getBoolean("stuck");
        } else if (getIntent().hasExtra("step")) now = getIntent().getStringExtra("step");
        page = l.column();
        page.setClipChildren(false);
        ScrollView all = whole = new ScrollView(this);
        all.setFillViewport(true);
        all.setBackgroundColor(getColor(R.color.paper));
        all.setVerticalScrollBarEnabled(false);
        all.addView(page);
        all.setOnApplyWindowInsetsListener((v, i) -> {
            int side = Room.side(this, Room.two(this) ? Room.BOTH : Room.LINE);
            v.setPadding(Math.max(side, i.getSystemWindowInsetLeft()), i.getSystemWindowInsetTop(), Math.max(side, i.getSystemWindowInsetRight()), l.dp(20) + i.getSystemWindowInsetBottom());
            return i;
        });
        setContentView(all);
    }

    @Override protected void onSaveInstanceState(Bundle b) {
        super.onSaveInstanceState(b);
        b.putString("now", now);
        b.putString("went", went);
        b.putBoolean("stuck", stuck);
    }

    @Override protected void onResume() {
        super.onResume();
        drawn = "";
        String back = went;
        went = "";
        for (Step s : steps(this)) if (s.id.equals(back) && !s.done) stuck = true;
        look.run();
    }

    @Override protected void onPause() {
        super.onPause();
        ui.removeCallbacks(look);
    }

    @Override public void onConfigurationChanged(android.content.res.Configuration c) {
        super.onConfigurationChanged(c);
        whole.requestApplyInsets();
        List<Step> all = steps(this);
        for (Step s : all) if (s.id.equals(now)) { draw(all, s); return; }
        draw(all, null);
    }

    /** Some switches need a moment until they work, so it keeps looking while this is open. */
    private final Runnable look = new Runnable() {
        @Override public void run() {
            List<Step> all = steps(Setup.this);
            Step next = null;
            for (Step s : all) if (s.id.equals("pair") && !s.done && !asks && turn++ % 5 == 0) {   // only while this screen is open
                asks = true;
                new Thread(() -> { ask(getApplicationContext()); asks = false; }, "linked").start();
            }
            for (Step s : all) if (!s.done && (next == null || s.id.equals(now))) next = s;
            if (next == null || !next.id.equals(now)) stuck = false;
            now = next == null ? "" : next.id;
            StringBuilder is = new StringBuilder(now).append(stuck);
            for (Step s : all) is.append(s.id).append(s.done);
            if (!drawn.contentEquals(is)) {
                draw(all, next);
                drawn = is.toString();
            }
            ui.postDelayed(this, 700);
        }
    };

    private void draw(List<Step> all, Step next) {
        page.removeAllViews();
        boolean two = Room.two(this);
        LinearLayout left = two ? l.column() : page;   // where there is room, what is left stands next to the step
        int done = 0;
        for (Step s : all) if (s.done) done++;

        LinearLayout top = new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        top.setPadding(l.dp(10), l.dp(6), l.dp(16), 0);
        top.addView(new Face(this), new LinearLayout.LayoutParams(l.dp(104), l.dp(110)));
        LinearLayout says = l.column();
        says.setBackground(new Ink(this, Ink.Is.BUBBLE, R.color.card));
        says.setPadding(l.dp(28), l.dp(12), l.dp(16), l.dp(14));
        says.addView(l.words(next == null ? "All ready!" : done == 0 ? "Hi, I'm Athena!" : done == all.size() - 1 ? "Last one!" : "Nice!", 24, R.color.ink));
        if (next != null) says.addView(l.words(done + 1 + " of " + all.size(), 17, R.color.soft));
        top.addView(says, new LinearLayout.LayoutParams(0, -2, 1));
        left.addView(top);

        LinearLayout card = l.column();
        card.setBackground(new Ink(this, Ink.Is.PANEL, next == null ? R.color.butter : R.color.blush));
        card.setPadding(l.dp(20), l.dp(18), l.dp(20), l.dp(22));
        card.setGravity(Gravity.CENTER_HORIZONTAL);
        ImageView picture = new ImageView(this);
        picture.setImageResource(next == null ? R.drawable.hand_let_go : next.picture);
        card.addView(picture, new LinearLayout.LayoutParams(-1, l.dp(120)));
        TextView name = l.words(next == null ? "Let's throw" : next.name, 27, R.color.ink);
        name.setGravity(Gravity.CENTER);
        card.addView(name);
        if (next == null) {
            card.addView(l.button("Start", v -> home()), l.gap(14));
        } else {
            if (!next.how.isEmpty()) {
                TextView how = l.words(next.how, 18, R.color.ink);
                how.setGravity(Gravity.CENTER);
                card.addView(how, l.gap(4));
            }
            Step s = next;
            card.addView(l.button(s.id.equals("camera") ? "Allow" : s.id.equals("kde") ? "Get it" : s.id.equals("lock") ? "Show me" : s.id.equals("laptop") ? "Scan the laptop's code" : "Open", v -> go(s)), l.gap(14));
            if (stuck && locked(s)) {
                TextView grey = l.words("Greyed out? Three dots at the top, then \"Allow restricted settings\"", 18, R.color.ink);
                grey.setGravity(Gravity.CENTER);
                card.addView(grey, l.gap(16));
                card.addView(l.button("App info", v -> open(List.of())), l.gap(8));
            } else if (stuck && own(s)) {
                card.addView(l.button("It's on", v -> {
                    notes(this).edit().putBoolean(s.id, true).apply();
                    ui.removeCallbacks(look);
                    look.run();
                }), l.gap(8));
            }
        }
        LinearLayout.LayoutParams p = l.gap(10);
        p.leftMargin = p.rightMargin = l.dp(16);
        left.addView(card, p);

        LinearLayout list = l.column();
        for (Step s : all) if (s != next) list.addView(l.row(s.name, s.done, v -> {
            now = s.id;
            stuck = false;
            ui.removeCallbacks(look);
            look.run();
        }));
        p = l.gap(two ? 40 : 14);
        p.leftMargin = p.rightMargin = l.dp(28);
        if (!two) { page.addView(list, p); return; }
        LinearLayout both = new LinearLayout(this);
        both.setBaselineAligned(false);
        both.addView(left, new LinearLayout.LayoutParams(0, -2, 1));
        p.width = 0;
        p.weight = 1;
        both.addView(list, p);
        page.addView(both);
    }

    /** Android 13 and newer lock some switches for an app that came as a file, until you allow them on its own page. That entry appears only after you tried once. */
    private boolean locked(Step s) {
        return Build.VERSION.SDK_INT >= 33 && (s.id.equals("eyes") || s.id.equals("ears") || s.id.equals("over"));
    }

    private static boolean own(Step s) {
        return s.id.equals("jump") || s.id.equals("start") || s.id.equals("lock");
    }

    private void go(Step s) {
        went = s.id;
        switch (s.id) {
            case "camera" -> camera();
            case "laptop" -> startActivity(Pairing.laptop(this));
            case "pair" -> Kde.open(this);
            case "kde" -> open(List.of(new Intent(Intent.ACTION_VIEW, Uri.parse("market://details?id=org.kde.kdeconnect_tp")), new Intent(Intent.ACTION_VIEW, Uri.parse("https://f-droid.org/packages/org.kde.kdeconnect_tp/")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)));
            case "lock" -> {
                Toast.makeText(this, s.how, Toast.LENGTH_LONG).show();
                if (Grabber.on == null || !Grabber.on.performGlobalAction(AccessibilityService.GLOBAL_ACTION_RECENTS)) onResume();
            }
            default -> open(s.pages);
        }
    }

    private long asked;

    private void camera() {
        went = "";
        asked = SystemClock.uptimeMillis();
        requestPermissions(new String[]{Manifest.permission.CAMERA}, CAMERA);
    }

    /** After two times no, Android says no by itself and shows nothing. Then the switch is on the app's own page. */
    @Override public void onRequestPermissionsResult(int what, String[] names, int[] said) {
        if (what != CAMERA || said.length == 0 || said[0] == PackageManager.PERMISSION_GRANTED) return;
        if (shouldShowRequestPermissionRationale(names[0]) || SystemClock.uptimeMillis() - asked > 600) return;
        Toast.makeText(this, "Permissions, then Camera", Toast.LENGTH_LONG).show();
        open(List.of());
    }

    /** The first page this phone has. A maker may have hidden or closed one, and then the next is tried. */
    private void open(List<Intent> pages) {
        List<Intent> all = new ArrayList<>(pages);
        Intent info = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName()));
        all.add(info);
        all.add(new Intent(Settings.ACTION_SETTINGS));
        for (Intent i : all) try {
            startActivity(i);
            Log.i(Catch.TAG, "setup opened " + (i.getComponent() != null ? i.getComponent().flattenToShortString() : i.getAction()));
            return;
        } catch (ActivityNotFoundException | SecurityException e) {
            Log.i(Catch.TAG, "setup, not here: " + (i.getComponent() != null ? i.getComponent().flattenToShortString() : i.getAction()));
        }
        went = "";
    }

    private void home() {
        if (isTaskRoot()) startActivity(new Intent(this, Main.class));
        finish();
    }

    /** The pen, the letters and the buttons of the start screen. */
    private static final class Look {
        private final Activity a;
        private final Typeface hand;

        Look(Activity a) {
            this.a = a;
            hand = a.getResources().getFont(R.font.patrick_hand);
        }

        int dp(float v) {
            return Math.round(v * a.getResources().getDisplayMetrics().density);
        }

        LinearLayout column() {
            LinearLayout c = new LinearLayout(a);
            c.setOrientation(LinearLayout.VERTICAL);
            return c;
        }

        LinearLayout.LayoutParams gap(int above) {
            LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
            p.topMargin = dp(above);
            return p;
        }

        TextView words(String s, int size, int color) {
            TextView t = new TextView(a);
            t.setText(s);
            t.setTextSize(size);
            t.setTextColor(a.getColor(color));
            t.setTypeface(hand);
            return t;
        }

        TextView button(String s, View.OnClickListener go) {
            TextView t = words(s, 22, R.color.ink);
            t.setGravity(Gravity.CENTER);
            t.setMinHeight(dp(54));
            t.setPadding(dp(14), dp(6), dp(14), dp(8));
            t.setBackground(new RippleDrawable(ColorStateList.valueOf(0x33F0503C), new Ink(a, Ink.Is.PANEL, R.color.card), null));
            t.setOnClickListener(go);
            t.setAccessibilityDelegate(new View.AccessibilityDelegate() {
                @Override public void onInitializeAccessibilityNodeInfo(View v, android.view.accessibility.AccessibilityNodeInfo i) {
                    super.onInitializeAccessibilityNodeInfo(v, i);
                    i.setClassName(Button.class.getName());
                }
            });
            return t;
        }

        TextView row(String name, boolean done, View.OnClickListener go) {
            TextView t = words(name, 19, done ? R.color.soft : R.color.ink);
            t.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
            t.setMinHeight(dp(48));
            t.setCompoundDrawablePadding(dp(12));
            t.setCompoundDrawablesRelativeWithIntrinsicBounds(new Ink(a, done ? Ink.Is.TICKED : Ink.Is.BOX, R.color.card), null, done ? null : new Ink(a, Ink.Is.ARROW, R.color.tomato), null);
            t.setContentDescription(name + (done ? ", done" : ""));
            if (done) return t;
            GradientDrawable edge = new GradientDrawable();
            edge.setColor(-1);
            edge.setCornerRadius(dp(10));
            t.setBackground(new RippleDrawable(ColorStateList.valueOf(0x33F0503C), null, edge));
            t.setOnClickListener(go);
            return t;
        }
    }
}
