package in.grabthrow.helper;

import android.Manifest;
import android.app.Activity;
import android.content.*;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.*;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.MediaStore;
import android.provider.Settings;
import android.view.*;
import android.widget.*;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.util.ArrayList;

/** Home: five pages with a bar below. Each of them fits a phone's screen without scrolling. */
public class Main extends Activity {
    private static final int FILES = 2, CALLS = 3;
    private static final int LEFT = Gravity.START | Gravity.CENTER_VERTICAL;

    private Typeface hand;
    private LinearLayout page;
    private TextView laptop;
    private ImageView pc;
    private LinearLayout cloth;
    private ScrollView all;
    private int top;

    private static final int THROW = 0, LAPTOP = 1, SCREENS = 2, NOTES = 3, HELP = 4;
    private static final String[] TABS = {"Throw", "Laptop", "Screens", "Notes", "Help"};
    private static final int[] SIGNS = {R.drawable.hand_grab, R.drawable.laptop, R.drawable.screen, R.drawable.camera, R.drawable.icon_face};
    private final View[] tabs = new View[TABS.length];
    private int tab = THROW;

    /** One box: on which page, how far below the last one, and on which side when there are two. */
    private record Piece(int tab, View view, int gap, boolean right) { }
    private final java.util.List<Piece> pieces = new ArrayList<>();

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        hand = getResources().getFont(R.font.patrick_hand);

        page = column();
        page.setClipChildren(false);
        all = new ScrollView(this);
        all.setId(1);   // with a number, it comes back to where you were
        all.setBackgroundColor(getColor(R.color.paper));
        all.setClipToPadding(false);
        all.setVerticalScrollBarEnabled(false);
        all.addView(page);
        all.setOnApplyWindowInsetsListener((v, i) -> {
            top = i.getSystemWindowInsetTop();
            if (cloth != null) lay();
            v.setPadding(i.getSystemWindowInsetLeft(), 0, i.getSystemWindowInsetRight(), dp(16));
            return i;
        });
        if (b != null) tab = b.getInt("tab");
        FrameLayout whole = new FrameLayout(this);
        View bar = new View(this);   // so that the clock stays readable over what scrolls below it
        bar.setAlpha(0);
        whole.addView(all);
        whole.addView(bar, new FrameLayout.LayoutParams(-1, 0));
        all.setOnScrollChangeListener((v, x, y, a, b2) -> {
            if (bar.getLayoutParams().height != top) {
                bar.getLayoutParams().height = top;
                bar.requestLayout();
            }
            bar.setBackgroundColor(getColor(y > cloth.getHeight() - top - dp(16) ? R.color.paper : R.color.cloth));
            bar.setAlpha(y > dp(6) ? .94f : 0);
        });
        LinearLayout both = column();
        both.addView(whole, new LinearLayout.LayoutParams(-1, 0, 1));
        both.addView(bar(), new LinearLayout.LayoutParams(-1, -2));
        setContentView(both);
        if (b == null) Setup.first(this);
    }

    @Override protected void onSaveInstanceState(Bundle b) {
        super.onSaveInstanceState(b);
        b.putInt("tab", tab);
    }

    /** Back leads to the first page before it leads out. */
    @Override public void onBackPressed() {
        if (tab == THROW) super.onBackPressed();
        else turn(THROW);
    }

    /** The five pages, always in reach of the thumb. */
    private View bar() {
        LinearLayout row = new LinearLayout(this);
        row.setBackgroundColor(getColor(R.color.cloth));
        row.setOnApplyWindowInsetsListener((v, i) -> {
            int side = Room.side(this, Room.LINE);
            v.setPadding(side + dp(8) + i.getSystemWindowInsetLeft(), dp(6), side + dp(8) + i.getSystemWindowInsetRight(), dp(6) + i.getSystemWindowInsetBottom());
            return i;
        });
        for (int n = 0; n < TABS.length; n++) {
            int to = n;
            LinearLayout one = column();
            one.setPadding(0, dp(6), 0, dp(9));
            one.addView(sticker(SIGNS[n], 0), size(-1, 34));
            TextView name = words(TABS[n], 16, R.color.ink);
            name.setGravity(Gravity.CENTER);
            name.setMaxLines(1);
            one.addView(name);
            tabs[n] = button(one, TABS[n], v -> turn(to));
            row.addView(one, third());
        }
        return row;
    }

    private void turn(int to) {
        boolean other = tab != to;
        tab = to;
        if (other) arrange();
        all.scrollTo(0, 0);
    }

    @Override protected void onPause() { super.onPause(); Headset.watch(null); Newer.watch(null); }

    @Override protected void onResume() {
        super.onResume();
        Share.offer(getApplicationContext());
        if (Rest.resting(this) && Rest.end(this)) all.postDelayed(() -> { if (!isFinishing() && Grabber.on != null) onResume(); }, 900);   // you are here, so nobody is paying now
        pieces.clear();
        put(THROW, Setup.card(this), 14, false);   // what this phone still needs. Once it is all there, never seen again
        if (Newer.name(this) != null) put(THROW, newer(), 14, false);
        put(THROW, moves(), 16, false);
        put(THROW, phones(), 16, true);
        put(LAPTOP, sending(), 12, false);
        put(LAPTOP, webcam(), 16, true);
        put(LAPTOP, more(), 26, true);
        put(LAPTOP, calls(), 16, true);
        put(SCREENS, new Screens(this).devices(), 14, false);
        put(SCREENS, new Screens(this).lookers(this::recreate), 18, true);
        put(NOTES, snap(), 40, false);
        put(NOTES, notebooks(), 18, true);
        put(NOTES, recent(), 18, true);
        put(HELP, care(), 14, false);
        put(HELP, paying(), 18, true);
        if (Door.known(this)) put(HELP, new Side(this), 18, true);
        arrange();
    }

    private void put(int tab, View v, int gap, boolean right) { if (v != null) pieces.add(new Piece(tab, v, gap, right)); }

    /** Turned, unfolded, or next to another app: the same boxes are laid out anew, so what stands on them stays. */
    @Override public void onConfigurationChanged(android.content.res.Configuration c) {
        super.onConfigurationChanged(c);
        arrange();
        all.requestApplyInsets();
    }

    private void arrange() {
        page.removeAllViews();
        page.addView(hello());
        lookForLaptop();
        for (int n = 0; n < tabs.length; n++) {
            tabs[n].setSelected(n == tab);
            tabs[n].setBackground(n == tab ? new Ink(this, Ink.Is.PANEL, R.color.blush) : null);
        }
        boolean two = Room.two(this);
        LinearLayout left = two ? column() : page, right = two ? column() : page;
        for (Piece p : pieces) {
            if (p.view.getParent() instanceof ViewGroup old) old.removeView(p.view);
            if (p.tab != tab) continue;
            (p.right ? right : left).addView(p.view, below(p.gap));
        }
        if (two) {
            LinearLayout both = new LinearLayout(this);
            both.setBaselineAligned(false);
            for (LinearLayout l : new LinearLayout[]{left, right}) {
                l.setClipChildren(false);
                both.addView(l, third());
            }
            both.setClipChildren(false);
            LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
            p.leftMargin = p.rightMargin = Room.side(this, Room.BOTH);
            page.addView(both, p);
        }
    }

    /** The cloth goes from edge to edge, and she sits in its middle. */
    private void lay() {
        int side = Room.side(this, Room.LINE);
        cloth.setPadding(side + dp(10), top + dp(6), side + dp(16), dp(small() ? 26 : 34));
    }

    /** Athena on her tablecloth, telling how the laptop is. */
    private View hello() {
        boolean small = small(), tight = tight() && !small;
        cloth = tight ? column() : new LinearLayout(this);
        cloth.setGravity(tight ? Gravity.CENTER_HORIZONTAL : Gravity.CENTER_VERTICAL);
        cloth.setBackground(new Ink(this, Ink.Is.CLOTH, R.color.check));
        lay();
        cloth.addView(new Face(this), small ? size(84, 88) : size(164, 172));

        LinearLayout says = column();
        says.setBackground(new Ink(this, tight ? Ink.Is.BUBBLE_UP : Ink.Is.BUBBLE, R.color.card));
        says.setPadding(dp(tight ? 20 : 30), dp(tight ? 26 : small ? 6 : 14), dp(18), dp(small ? 8 : 16));
        if (!small) says.addView(words("Hi, I'm Athena!", 25, R.color.ink));
        LinearLayout row = new LinearLayout(this);
        row.setGravity(LEFT);
        pc = sticker(R.drawable.laptop, 0);
        row.addView(pc, size(46, 46));
        laptop = words("", 16, R.color.soft);
        laptop.setPadding(dp(6), 0, 0, 0);
        row.addView(laptop, new LinearLayout.LayoutParams(0, -2, 1));
        says.addView(row, new LinearLayout.LayoutParams(-1, -2));
        TextView connect = step("Connect a device", false, v -> startActivity(new Intent(this, Pairing.class)));   // here on each of the five pages, whatever is connected already
        connect.setCompoundDrawablesRelative(null, null, connect.getCompoundDrawablesRelative()[2], null);
        says.addView(connect, new LinearLayout.LayoutParams(-1, -2));
        cloth.addView(says, tight ? new LinearLayout.LayoutParams(-1, -2) : new LinearLayout.LayoutParams(0, -2, 1));
        return cloth;
    }

    /** She makes room where there is more to show: on the other pages, and while this phone still needs something. */
    private boolean small() { return tab != THROW || Room.flat(this) || Setup.needs(this); }

    /** Large letters or a narrow phone: things go below each other. */
    private boolean tight() {
        android.content.res.Configuration c = getResources().getConfiguration();
        return c.screenWidthDp / c.fontScale < 345;
    }

    /** Only while the laptop has a newer app than this one. */
    private View newer() {
        LinearLayout all = panel(Ink.Is.NOTE, R.color.butter);
        all.setPadding(dp(18), dp(26), dp(18), dp(16));
        all.addView(words("Athena " + Newer.name(this) + " is on your laptop", 23, R.color.ink));
        TextView says = words("", 17, R.color.ink);
        all.addView(says);
        Runnable draw = () -> says.setText(Newer.says == null ? "Tap to get it. Android asks before it installs anything." : Newer.says);
        Newer.watch(draw);
        draw.run();
        return button(all, "Get Athena " + Newer.name(this) + " from your laptop", v -> Newer.tap(this));
    }


    private TextView step(String name, boolean done, View.OnClickListener go) {
        TextView t = words(name, 19, done ? R.color.soft : R.color.ink);
        t.setGravity(LEFT);
        t.setMinHeight(dp(48));
        t.setCompoundDrawablePadding(dp(12));
        t.setCompoundDrawablesRelativeWithIntrinsicBounds(new Ink(this, done ? Ink.Is.TICKED : Ink.Is.BOX, R.color.card), null, done ? null : new Ink(this, Ink.Is.ARROW, R.color.tomato), null);
        t.setContentDescription(name + (done ? ", done" : ""));
        if (!done) {
            t.setOnClickListener(go);
            t.setBackground(ripple());
        }
        return t;
    }

    /** The whole trick in three pictures. A tap plays it. */
    private View moves() {
        LinearLayout all = panel(Ink.Is.PANEL, R.color.butter), row = new LinearLayout(this);
        all.addView(words("Grab & throw", 26, R.color.ink));
        all.addView(words("Press both volume buttons here, or Super + G on the laptop. Then:", 16, R.color.ink));

        int[] pictures = {R.drawable.hand_open, R.drawable.hand_grab, R.drawable.hand_let_go};
        String[] names = {"Open", "Grab", "Let go"};
        View[] hands = new View[3];
        row.setGravity(Gravity.CENTER_VERTICAL);
        for (int i = 0; i < 3; i++) {
            if (i > 0) {
                ImageView a = new ImageView(this);
                a.setImageDrawable(new Ink(this, Ink.Is.ARROW, R.color.tomato));
                row.addView(a, size(20, 20));
            }
            LinearLayout one = column();
            hands[i] = sticker(pictures[i], 0);
            one.addView(hands[i], size(-1, 112));
            TextView name = words(names[i], 18, R.color.ink);
            name.setGravity(Gravity.CENTER);
            one.addView(name);
            row.addView(one, new LinearLayout.LayoutParams(0, -2, 1));
        }
        all.addView(row, new LinearLayout.LayoutParams(-1, -2));
        if (Build.VERSION.SDK_INT >= 33 && !getSharedPreferences("start", MODE_PRIVATE).getBoolean("tile", false)) {
            TextView add = step("Add a Throw button to quick settings", false, v -> getSystemService(android.app.StatusBarManager.class).requestAddTileService(new ComponentName(this, Start.class), "Throw", android.graphics.drawable.Icon.createWithResource(this, R.drawable.throwing), getMainExecutor(), r -> {
                if (r == android.app.StatusBarManager.TILE_ADD_REQUEST_RESULT_TILE_ALREADY_ADDED) getSharedPreferences("start", MODE_PRIVATE).edit().putBoolean("tile", true).apply();
            }));
            all.addView(add);
        }
        return button(all, "Grab and throw. Press both volume buttons here, or Super and G on the laptop, open your hand, close it to grab, open it to let go.", v -> {
            for (int i = 0; i < 3; i++) hop(hands[i], 420 * i);
        });
    }

    private void hop(View v, long after) {
        v.animate().translationY(-dp(12)).rotation(-6).setStartDelay(after).setDuration(150).withEndAction(() ->
            v.animate().translationY(0).rotation(0).setStartDelay(0).setDuration(320).setInterpolator(new android.view.animation.BounceInterpolator()));
    }

    /** The other phones. A tap starts a throw with that one; what lies behind this app is what gets thrown. */
    private View phones() {
        java.util.List<Friends.One> all = Friends.all(this);
        LinearLayout box = panel(Ink.Is.PANEL, R.color.lilac);
        box.addView(words("Phone to phone", 26, R.color.ink));
        Runnable pair = () -> startActivity(new Intent(this, Pairing.class));
        if (all.isEmpty()) {
            box.addView(words("Throw to another phone with Athena. Connect them once.", 16, R.color.ink));
            blocked(box);
            return button(box, "Phone to phone. Connect another phone.", v -> pair.run());
        }
        box.addView(words("Open what you want to throw, come back here and tap:", 16, R.color.ink));
        for (Friends.One f : all) {
            LinearLayout row = new LinearLayout(this);
            row.setGravity(Gravity.CENTER_VERTICAL);
            TextView go = step("Throw with " + f.name, false, v -> {
                if (Between.quit()) return;
                moveTaskToBack(true);
                Context c = getApplicationContext();
                v.postDelayed(() -> Between.start(c, f), 450);
            });
            go.setCompoundDrawablesRelative(null, null, go.getCompoundDrawablesRelative()[2], null);
            row.addView(go, new LinearLayout.LayoutParams(0, -2, 1));
            TextView off = words(f.until > 0 ? "until " + Let.clock(f.until) : f.tv ? "TV" : f.free ? "Always" : "Asks", 15, R.color.soft);
            off.setGravity(Gravity.CENTER);
            off.setBackground(ripple());
            off.setContentDescription("Change " + f.name);
            off.setOnClickListener(v -> Let.options(this, f, this::recreate));
            row.addView(off, size(96, 48));
            box.addView(row, new LinearLayout.LayoutParams(-1, -2));
        }
        TextView eye = step(Eye.back(this) ? "Looks with the back camera" : "Looks with the front camera", false, v -> { Eye.turn(this); onResume(); });
        eye.setCompoundDrawablesRelative(null, null, eye.getCompoundDrawablesRelative()[2], null);
        box.addView(eye);
        TextView add = step("Add another phone", false, v -> pair.run());
        add.setCompoundDrawablesRelative(null, null, add.getCompoundDrawablesRelative()[2], null);
        box.addView(add);
        blocked(box);
        return box;
    }

    private void blocked(LinearLayout box) {
        if (Friends.blocked(this).isEmpty()) return;
        TextView no = step("Blocked", false, v -> Let.blocked(this, this::recreate));
        no.setCompoundDrawablesRelative(null, null, no.getCompoundDrawablesRelative()[2], null);
        box.addView(no);
    }

    private View snap() {
        LinearLayout all = panel(Ink.Is.PANEL, R.color.blush), side = column();
        all.setOrientation(LinearLayout.HORIZONTAL);
        all.setGravity(LEFT);
        all.setClipToPadding(false);
        all.setClipChildren(false);
        all.setPadding(dp(10), dp(6), dp(16), dp(8));
        LinearLayout.LayoutParams big = size(148, 136);
        big.topMargin = -dp(30);
        big.bottomMargin = -dp(8);   // it sticks out of its box
        all.addView(sticker(R.drawable.camera, -6), big);
        side.setPadding(dp(8), 0, 0, 0);
        side.addView(words("Snap a page", 27, R.color.ink));
        ImageView under = new ImageView(this);
        under.setImageDrawable(new Ink(this, Ink.Is.SQUIGGLE, R.color.tomato));
        side.addView(under, size(112, 12));
        side.addView(words("Your notes, flown to the laptop", 16, R.color.ink));
        all.addView(side, new LinearLayout.LayoutParams(0, -2, 1));
        return button(all, "Snap a page", v -> startActivity(new Intent(this, Capture.class)));
    }

    /** This phone's camera and microphone, in the laptop's meeting. */
    private View webcam() {
        LinearLayout all = panel(Ink.Is.PANEL, R.color.butter);
        all.addView(words("Use as webcam", 26, R.color.ink));
        all.addView(words(Webcam.running() ? "It is on. Tap to see it or to stop." : "This phone's camera and microphone, in your laptop's meeting", 16, R.color.ink));
        return button(all, "Use as webcam", v -> startActivity(new Intent(this, Lens.class)));
    }

    /** Three stickers lying on the page. */
    private View sending() {
        LinearLayout all = column(), row = new LinearLayout(this);
        all.setClipChildren(false);
        row.setClipChildren(false);
        TextView title = words("Send to the laptop", 26, R.color.ink);
        title.setPadding(dp(8), 0, 0, 0);
        all.addView(title);
        row.addView(loose(R.drawable.folder, "A file", "Send a file", 124, 2, -4, v -> pick(false)), third());
        row.addView(loose(R.drawable.photo, "Photos", "Send photos", 126, 0, 3, v -> pick(true)), third());
        row.addView(loose(R.drawable.letter, "What I copied", "Send what I copied", 120, 6, 5, v -> copied()), third());
        all.addView(row, new LinearLayout.LayoutParams(-1, -2));
        return all;
    }

    /** What you snapped, as notebooks to turn the pages of. */
    private View notebooks() {
        LinearLayout all = panel(Ink.Is.TICKET, R.color.lilac);
        all.setPadding(dp(26), dp(14), dp(18), dp(16));
        all.addView(words("My notebooks", 26, R.color.ink));
        java.util.List<Shelf.Book> books = Shelf.books(this);
        int n = books.size();
        all.addView(words(n == 0 ? "Snap a page, and it lands here" : n + (n == 1 ? " notebook to flip through" : " notebooks to flip through"), 16, R.color.ink));
        return button(all, "My notebooks", v -> startActivity(new Intent(this, Notes.class)));
    }

    /** The way to the list of throws, no more than one line. */
    private View recent() {
        LinearLayout all = panel(Ink.Is.PANEL, R.color.card);
        all.setOrientation(LinearLayout.HORIZONTAL);
        all.setGravity(LEFT);
        all.setPadding(dp(20), dp(12), dp(20), dp(14));
        all.addView(words("Recent throws", 22, R.color.ink), new LinearLayout.LayoutParams(0, -2, 1));
        long last = Recent.last(this);
        if (last > 0) {
            TextView when = words(android.text.format.DateUtils.isToday(last) ? android.text.format.DateFormat.getTimeFormat(this).format(last) : android.text.format.DateUtils.formatDateTime(this, last, android.text.format.DateUtils.FORMAT_SHOW_DATE | android.text.format.DateUtils.FORMAT_ABBREV_MONTH), 16, R.color.soft);
            when.setPadding(0, 0, dp(12), 0);
            all.addView(when);
        }
        ImageView go = new ImageView(this);
        go.setImageDrawable(new Ink(this, Ink.Is.ARROW, R.color.tomato));
        all.addView(go, size(22, 22));
        return button(all, "Recent throws", v -> startActivity(new Intent(this, Throws.class)));
    }

    private View loose(int picture, String name, String all, int tall, int down, float turn, View.OnClickListener go) {
        LinearLayout l = column();
        LinearLayout.LayoutParams p = size(-1, tall);
        p.topMargin = dp(down);
        l.addView(sticker(picture, turn), p);
        TextView t = words(name, 18, R.color.ink);
        t.setGravity(Gravity.CENTER);
        l.addView(t);
        return button(l, all, go);
    }

    /** Once, and calls move for ever. Later the same button tries the whole way without a call. */
    private View calls() {
        LinearLayout all = panel(Ink.Is.NOTE, R.color.butter), found = column();
        all.setPadding(dp(18), dp(26), dp(18), dp(16));
        TextView says = words("", 17, R.color.ink);
        all.addView(words("Calls on the laptop", 26, R.color.ink));
        all.addView(says);
        all.addView(found);
        Runnable draw = () -> {
            boolean trouble = false;
            found.removeAllViews();
            synchronized (Headset.steps) {
                for (org.json.JSONObject s : Headset.steps) {
                    trouble |= s.optString("state").equals("you");
                    found.addView(result(s.optString("state"), s.optString("text")), new LinearLayout.LayoutParams(-1, -2));
                }
                says.setText(Headset.busy != null ? Headset.busy : trouble ? "One thing needs you:" : !Headset.steps.isEmpty() ? "Works! Just throw a call." : Headset.ready(this) ? "Ready. Tap to try it without a call." : "Pair once, then just throw a call.");
            }
        };
        Headset.watch(draw);
        draw.run();
        return button(all, "Calls on the laptop. Pairs once, then tries it.", v -> startCalls(true));
    }
    private void startCalls(boolean ask) {
        java.util.List<String> want = new ArrayList<>();
        if (!Headset.may(this)) want.add(Manifest.permission.BLUETOOTH_CONNECT);
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) want.add(Manifest.permission.RECORD_AUDIO);
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) want.add(Manifest.permission.POST_NOTIFICATIONS);   // for "This call is on your laptop"
        if (ask && !want.isEmpty()) { requestPermissions(want.toArray(new String[0]), CALLS); return; }
        if (!Headset.may(this)) { startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName()))); return; }   // refused before, so Android asks no more
        if (!Headset.lit(this)) { startActivityForResult(new Intent(android.bluetooth.BluetoothAdapter.ACTION_REQUEST_ENABLE), CALLS); return; }
        Headset.begin(getApplicationContext());
    }
    @Override public void onRequestPermissionsResult(int which, String[] names, int[] said) { super.onRequestPermissionsResult(which, names, said); if (which == CALLS) startCalls(false); }

    private View paying() {
        LinearLayout all = panel(Ink.Is.PANEL, R.color.card);
        boolean on = Rest.wanted(this);
        all.addView(words("Rest while I pay", 26, R.color.ink));
        all.addView(words(!on ? "Off. Payment apps may refuse to open." : Rest.can(this) ? "On. Athena switches itself off for payment apps, and on again after." : "On. Athena asks when a payment app opens.", 16, R.color.ink));
        return button(all, "Rest while I pay. " + (on ? "On" : "Off"), v -> { Rest.want(this, !on); onResume(); });
    }

    private boolean checking;

    /** One button that looks at this phone, the laptop and the camera, and repairs what it can. */
    private View care() {
        LinearLayout all = panel(Ink.Is.NOTE, R.color.blush), found = column();
        all.setPadding(dp(18), dp(26), dp(18), dp(16));
        TextView title = words("Check & fix", 26, R.color.ink), says = words("Something not working? Tap me.", 17, R.color.ink);
        all.addView(title);
        all.addView(says);
        all.addView(found);
        return button(all, "Check and fix. Looks at both phones and the laptop, and repairs what it can.", v -> {
            if (checking) return;
            checking = true;
            found.removeAllViews();
            says.setText("Looking at everything…");
            new Thread(() -> {
                int[] count = new int[2];   // repaired, for you
                java.util.Set<String> seen = new java.util.HashSet<>();
                Door.Heard heard = s -> {
                    String state = s.optString("state"), text = s.optString("text");
                    if (text.isEmpty() || !seen.add(text) || state.equals("ok") && text.equals("No throw is stuck")) return;
                    if (state.equals("fixed")) count[0]++;
                    if (state.equals("you")) count[1]++;
                    runOnUiThread(() -> found.addView(result(state, text), new LinearLayout.LayoutParams(-1, -2)));
                };
                try {
                    org.json.JSONArray mine = Care.look(getApplicationContext());
                    for (int i = 0; i < mine.length(); i++) heard.step(mine.getJSONObject(i));
                    if (!Door.known(this)) heard.step(new org.json.JSONObject().put("state", "you").put("text", "Tap \"Connect a device\" here and on your laptop, and scan the code"));
                    else if (!Door.check(this, heard)) heard.step(new org.json.JSONObject().put("state", "you").put("text", "Your laptop didn't answer. Wake it and join the same Wi-Fi"));
                } catch (Exception e) {
                    android.util.Log.w(Catch.TAG, "care", e);
                }
                runOnUiThread(() -> {
                    checking = false;
                    says.setText(count[1] > 0 ? (count[1] == 1 ? "One thing needs you:" : count[1] + " things need you:") : count[0] > 0 ? "All fixed!" : "Everything works!");
                    says.announceForAccessibility(says.getText());
                    lookForLaptop();
                });
            }).start();
        });
    }

    private View result(String state, String text) {
        boolean good = state.equals("ok") || state.equals("fixed");
        TextView t = words(state.equals("fixed") ? "Fixed: " + text : text, 17, R.color.ink);
        t.setGravity(LEFT);
        t.setPadding(0, dp(7), 0, dp(3));
        t.setCompoundDrawablePadding(dp(10));
        t.setCompoundDrawablesRelativeWithIntrinsicBounds(new Ink(this, good ? Ink.Is.TICKED : Ink.Is.BOX, R.color.card), null, null, null);
        return t;
    }

    private View more() {
        String name = "Mouse, music & more";
        LinearLayout all = panel(Ink.Is.TICKET, R.color.lilac), side = column();
        all.setOrientation(LinearLayout.HORIZONTAL);
        all.setGravity(LEFT);
        all.setClipToPadding(false);
        all.setClipChildren(false);
        all.setPadding(dp(26), dp(8), dp(18), dp(10));
        side.addView(words(name, 21, R.color.ink));
        side.addView(words("Your laptop from here", 16, R.color.ink));
        all.addView(side, new LinearLayout.LayoutParams(0, -2, 1));
        LinearLayout.LayoutParams p = size(96, 104);
        p.topMargin = -dp(22);
        p.bottomMargin = -dp(6);
        all.addView(sticker(R.drawable.mouse, 9), p);
        return button(all, name, v -> startActivity(new Intent(this, Remote.class)));
    }

    private void pick(boolean photos) {
        if (!Door.known(this)) {
            say("Scan the code of your laptop first");
            startActivity(Pairing.laptop(this));
            return;
        }
        Intent i;
        if (photos && Build.VERSION.SDK_INT >= 33) i = new Intent(MediaStore.ACTION_PICK_IMAGES).putExtra(MediaStore.EXTRA_PICK_IMAGES_MAX, Math.min(50, MediaStore.getPickImagesMaxLimit()));
        else i = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType(photos ? "image/*" : "*/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        tryTo(() -> startActivityForResult(i, FILES));
    }

    @Override protected void onActivityResult(int what, int result, Intent got) {
        if (what == CALLS && result == RESULT_OK) Headset.begin(getApplicationContext());
        if (what != FILES || result != RESULT_OK || got == null) return;
        ArrayList<Uri> files = new ArrayList<>();
        ClipData many = got.getClipData();
        if (many != null) for (int i = 0; i < many.getItemCount(); i++) files.add(many.getItemAt(i).getUri());
        else if (got.getData() != null) files.add(got.getData());
        if (!files.isEmpty()) Posting.files(this, files);
    }

    private void copied() {
        ClipData c = getSystemService(ClipboardManager.class).getPrimaryClip();
        CharSequence t = c == null || c.getItemCount() == 0 ? null : c.getItemAt(0).coerceToText(this);
        if (t == null || t.toString().isBlank()) say("Nothing copied yet");
        else if (!Door.known(this)) startActivity(Pairing.laptop(this));
        else Posting.words(getApplicationContext(), t.toString());
    }

    /** A knock on the laptop's door. It says nothing and hangs up. */
    private void lookForLaptop() {
        SharedPreferences n = getSharedPreferences("door", MODE_PRIVATE);
        if (!n.contains("key")) {
            java.util.List<Friends.One> phones = Friends.all(this);
            laptop.setText(phones.isEmpty() ? "No laptop yet" : "Friends with " + phones.get(0).name);
            return;
        }
        TextView line = laptop;
        ImageView picture = pc;
        line.setText("Looking for your laptop…");
        new Thread(() -> {
            boolean found = false;
            for (String host : Around.laptop(this)) {
                try {
                    java.net.InetAddress a = java.net.InetAddress.getByName(host);
                    try (Socket s = Around.socket(a)) { s.connect(new InetSocketAddress(a, n.getInt("port", 0)), 1500); }
                    found = true;
                    break;
                } catch (Exception e) {
                    android.util.Log.i(Catch.TAG, "home: " + e.getClass().getSimpleName());
                }
            }
            boolean here = found, stranger = found && Door.stranger(this);
            runOnUiThread(() -> {
                line.setText(stranger ? "Your laptop doesn't know this phone any more.\nTap here to scan its code again" : here ? "Your laptop is here" : "Your laptop is away or asleep");
                line.setOnClickListener(stranger ? v -> startActivity(Pairing.laptop(this)) : null);
                line.setClickable(stranger);
                picture.setImageResource(here ? R.drawable.laptop : R.drawable.laptop_asleep);
            });
        }).start();
    }

    private void tryTo(Runnable r) {
        try {
            r.run();
        } catch (ActivityNotFoundException | SecurityException e) {
            say("This phone has nothing to open that with");
        }
    }

    private void say(String s) {
        Toast.makeText(this, s, Toast.LENGTH_SHORT).show();
    }

    // the building blocks

    private TextView words(String s, int size, int color) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(getColor(color));
        t.setTypeface(hand);
        return t;
    }

    private LinearLayout column() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        return l;
    }

    private LinearLayout panel(Ink.Is is, int color) {
        LinearLayout l = column();
        l.setBackground(new Ink(this, is, color));
        l.setPadding(dp(18), dp(14), dp(18), dp(16));
        return l;
    }

    private ImageView sticker(int picture, float turn) {
        ImageView i = new ImageView(this);
        i.setImageResource(picture);
        i.setRotation(turn);
        return i;
    }

    private View button(View l, String name, View.OnClickListener go) {
        l.setContentDescription(name);
        l.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View v, android.view.accessibility.AccessibilityNodeInfo i) {
                super.onInitializeAccessibilityNodeInfo(v, i);
                i.setClassName(Button.class.getName());
            }
        });
        l.setOnClickListener(go);
        l.setOnTouchListener((v, e) -> {   // a soft squish under the finger
            int a = e.getActionMasked();
            if (a == MotionEvent.ACTION_DOWN) v.animate().scaleX(.95f).scaleY(.95f).setDuration(90);
            else if (a == MotionEvent.ACTION_UP || a == MotionEvent.ACTION_CANCEL) v.animate().scaleX(1).scaleY(1).setDuration(260).setInterpolator(new android.view.animation.OvershootInterpolator(3));
            return false;
        });
        return l;
    }

    private Drawable ripple() {
        GradientDrawable edge = new GradientDrawable();
        edge.setColor(-1);
        edge.setCornerRadius(dp(10));
        return new RippleDrawable(ColorStateList.valueOf(0x33F0503C), null, edge);
    }

    private LinearLayout.LayoutParams third() {
        return new LinearLayout.LayoutParams(0, -2, 1);
    }

    private LinearLayout.LayoutParams below(int gap) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
        p.topMargin = dp(gap);
        p.leftMargin = p.rightMargin = dp(16);
        return p;
    }

    private LinearLayout.LayoutParams size(int w, int h) {
        return new LinearLayout.LayoutParams(w < 0 ? w : dp(w), dp(h));
    }

    private int dp(float v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }
}
