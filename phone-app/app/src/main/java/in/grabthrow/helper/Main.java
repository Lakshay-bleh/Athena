package in.grabthrow.helper;

import android.Manifest;
import android.app.Activity;
import android.app.NotificationManager;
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

/** Home. Everything Athena can do, one tap away, and whatever is still missing before she can. */
public class Main extends Activity {
    private static final int CAMERA = 1, FILES = 2;
    private static final int LEFT = Gravity.START | Gravity.CENTER_VERTICAL;

    private Typeface hand;
    private LinearLayout page;
    private TextView laptop;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        hand = getResources().getFont(R.font.patrick_hand);

        page = column();
        ScrollView all = new ScrollView(this);
        all.setBackgroundColor(getColor(R.color.paper));
        all.setClipToPadding(false);
        all.setVerticalScrollBarEnabled(false);
        all.addView(page);
        all.setOnApplyWindowInsetsListener((v, i) -> {
            v.setPadding(dp(18) + i.getSystemWindowInsetLeft(), dp(10) + i.getSystemWindowInsetTop(), dp(18) + i.getSystemWindowInsetRight(), dp(24) + i.getSystemWindowInsetBottom());
            return i;
        });
        setContentView(all);
    }

    @Override protected void onResume() {
        super.onResume();
        page.removeAllViews();
        page.addView(new Face(this), size(-1, 168));

        TextView hello = words("Hi, I'm Athena!", 34, R.color.ink);
        hello.setGravity(Gravity.CENTER);
        page.addView(hello);

        laptop = words("", 17, R.color.soft);
        laptop.setGravity(Gravity.CENTER);
        page.addView(laptop, below(2));
        lookForLaptop();

        getReady();
        page.addView(moves(), below(18));

        page.addView(pair(
            tile("Snap a page", Buddy.Is.CAMERA, R.color.blush, v -> startActivity(new Intent(this, Capture.class))),
            tile("Send a file", Buddy.Is.FILE, R.color.butter, v -> pick(false))), below(12));
        page.addView(pair(
            tile("Send photos", Buddy.Is.PHOTO, R.color.sky, v -> pick(true)),
            tile("Send what I copied", Buddy.Is.LETTER, R.color.mint, v -> copied())), below(12));
        page.addView(more(), below(12));
    }

    /** The permissions, until they are all there. After that this card is never seen again. */
    private void getReady() {
        boolean news = getSystemService(NotificationManager.class).isNotificationListenerAccessGranted(new ComponentName(this, Opener.class));
        boolean top = Settings.canDrawOverlays(this);
        boolean camera = checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED;
        boolean screen = Grabber.on != null;
        boolean files = Shown.may() || Build.VERSION.SDK_INT < 30;
        int left = (files ? 0 : 1) + (news ? 0 : 1) + (top ? 0 : 1) + (camera ? 0 : 1) + (screen ? 0 : 1);
        if (left == 0) return;

        LinearLayout card = card(R.color.card);
        card.addView(words(left == 1 ? "One last thing" : left + " little things first", 23, R.color.ink));
        card.addView(step("Hear the laptop calling", news, v -> startActivity(new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))));
        card.addView(step("Float on top", top, v -> startActivity(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:" + getPackageName())))));
        card.addView(step("See your hand", camera, v -> requestPermissions(new String[]{Manifest.permission.CAMERA}, CAMERA)));
        card.addView(step("Grab from this screen", screen, v -> startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))));
        card.addView(step("Find the PDF you're reading", files, v -> startActivity(new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, Uri.parse("package:" + getPackageName())))));
        if (!screen) {
            TextView how = words("Installed apps › Athena › on.\nGreyed out? Hold Athena's icon › ⓘ › ⋮ › Allow restricted settings.", 15, R.color.soft);
            how.setPadding(dp(38), 0, 0, 0);
            card.addView(how);
        }
        page.addView(card, below(18));
    }

    private View step(String name, boolean done, View.OnClickListener go) {
        TextView t = words((done ? "♥  " : "♡  ") + name + (done ? "" : "  ›"), 19, done ? R.color.soft : R.color.rose);
        t.setPadding(dp(4), dp(9), dp(4), dp(9));
        if (!done) {
            t.setOnClickListener(go);
            t.setBackground(ripple(new ColorDrawable(0), 14));
        }
        return t;
    }

    private View moves() {
        LinearLayout card = card(R.color.card), row = new LinearLayout(this);
        TextView t = words("Grab & throw", 23, R.color.ink);
        card.addView(t);
        String[][] all = {{"⌨️", "Super + G"}, {"✋", "Open hand"}, {"✊", "Grab"}, {"🖐️", "Let go"}};
        for (String[] m : all) {
            LinearLayout one = column();
            TextView sign = words(m[0], 30, R.color.ink), name = words(m[1], 15, R.color.soft);
            sign.setGravity(Gravity.CENTER);
            name.setGravity(Gravity.CENTER);
            one.addView(sign);
            one.addView(name);
            row.addView(one, new LinearLayout.LayoutParams(0, -2, 1));
        }
        card.addView(row, below(8));
        return card;
    }

    private View tile(String name, Buddy.Is who, int color, View.OnClickListener go) {
        LinearLayout t = card(color);
        ImageView i = new ImageView(this);
        i.setImageDrawable(new Buddy(who));
        t.addView(i, size(64, 64));
        t.addView(words(name, 20, R.color.ink), below(10));
        return button(t, color, name, go);
    }

    private View more() {
        String name = Kde.here(this) ? "Mouse, music & more" : "Get KDE Connect";
        LinearLayout t = card(R.color.lilac), side = column();
        t.setOrientation(LinearLayout.HORIZONTAL);
        t.setGravity(LEFT);
        ImageView i = new ImageView(this);
        i.setImageDrawable(new Buddy(Buddy.Is.MOUSE));
        t.addView(i, size(56, 56));
        side.setPadding(dp(14), 0, 0, 0);
        side.addView(words(name, 20, R.color.ink));
        if (Kde.here(this)) side.addView(words("KDE Connect", 15, R.color.soft));
        t.addView(side);
        return button(t, R.color.lilac, name, v -> tryTo(() -> Kde.open(this)));
    }

    private void pick(boolean photos) {
        if (!Kde.here(this)) {
            tryTo(() -> Kde.open(this));
            return;
        }
        Intent i;
        if (photos && Build.VERSION.SDK_INT >= 33) i = new Intent(MediaStore.ACTION_PICK_IMAGES).putExtra(MediaStore.EXTRA_PICK_IMAGES_MAX, Math.min(50, MediaStore.getPickImagesMaxLimit()));
        else i = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType(photos ? "image/*" : "*/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        tryTo(() -> startActivityForResult(i, FILES));
    }

    @Override protected void onActivityResult(int what, int result, Intent got) {
        if (what != FILES || result != RESULT_OK || got == null) return;
        ArrayList<Uri> files = new ArrayList<>();
        ClipData many = got.getClipData();
        if (many != null) for (int i = 0; i < many.getItemCount(); i++) files.add(many.getItemAt(i).getUri());
        else if (got.getData() != null) files.add(got.getData());
        if (!files.isEmpty()) tryTo(() -> Kde.send(this, files));
    }

    private void copied() {
        ClipData c = getSystemService(ClipboardManager.class).getPrimaryClip();
        CharSequence t = c == null || c.getItemCount() == 0 ? null : c.getItemAt(0).coerceToText(this);
        if (t == null || t.toString().isBlank()) say("Nothing copied yet");
        else if (!Kde.here(this)) tryTo(() -> Kde.open(this));
        else tryTo(() -> Kde.send(this, t.toString()));
    }

    /** A knock on the laptop's door. It says nothing and hangs up. */
    private void lookForLaptop() {
        SharedPreferences n = getSharedPreferences("door", MODE_PRIVATE);
        if (!n.contains("key")) {
            laptop.setText("Press Super + G on your laptop to meet it");
            return;
        }
        TextView line = laptop;
        line.setText("Looking for your laptop…");
        new Thread(() -> {
            boolean found = false;
            for (String host : new String[]{n.getString("host", ""), n.getString("name", "")}) {
                if (host.isEmpty() || found) continue;
                try (Socket s = new Socket()) {
                    s.connect(new InetSocketAddress(host, n.getInt("port", 0)), 1500);
                    found = true;
                } catch (Exception e) {
                    android.util.Log.i(Catch.TAG, "home: " + e.getClass().getSimpleName());
                }
            }
            String now = found ? "♥ Your laptop is here" : "Your laptop is away or asleep";
            runOnUiThread(() -> line.setText(now));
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

    private LinearLayout card(int color) {
        LinearLayout l = column();
        l.setBackground(round(color));
        l.setPadding(dp(18), dp(16), dp(18), dp(16));
        return l;
    }

    private View pair(View a, View b) {
        LinearLayout l = new LinearLayout(this);
        LinearLayout.LayoutParams left = new LinearLayout.LayoutParams(0, -1, 1), right = new LinearLayout.LayoutParams(0, -1, 1);
        right.leftMargin = dp(12);
        l.addView(a, left);
        l.addView(b, right);
        return l;
    }

    private View button(LinearLayout l, int color, String name, View.OnClickListener go) {
        l.setBackground(ripple(round(color), 26));
        l.setContentDescription(name);
        l.setOnClickListener(go);
        l.setOnTouchListener((v, e) -> {   // a soft squish under the finger
            int a = e.getActionMasked();
            if (a == MotionEvent.ACTION_DOWN) v.animate().scaleX(.95f).scaleY(.95f).setDuration(90);
            else if (a == MotionEvent.ACTION_UP || a == MotionEvent.ACTION_CANCEL) v.animate().scaleX(1).scaleY(1).setDuration(260).setInterpolator(new android.view.animation.OvershootInterpolator(3));
            return false;
        });
        return l;
    }

    private GradientDrawable round(int color) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(getColor(color));
        g.setCornerRadius(dp(26));
        return g;
    }

    private Drawable ripple(Drawable on, int corner) {
        GradientDrawable edge = new GradientDrawable();
        edge.setColor(-1);
        edge.setCornerRadius(dp(corner));
        return new RippleDrawable(ColorStateList.valueOf(0x33F2578A), on, edge);
    }

    private LinearLayout.LayoutParams below(int gap) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
        p.topMargin = dp(gap);
        return p;
    }

    private LinearLayout.LayoutParams size(int w, int h) {
        return new LinearLayout.LayoutParams(w < 0 ? w : dp(w), dp(h));
    }

    private int dp(float v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }
}
