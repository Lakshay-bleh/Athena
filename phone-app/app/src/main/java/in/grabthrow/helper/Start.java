package in.grabthrow.helper;

import android.content.Context;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.service.quicksettings.Tile;
import android.service.quicksettings.TileService;
import android.view.KeyEvent;
import android.widget.Toast;

/** Starts a throw from this phone, the same as Super+G on the laptop: with "Throw" among the quick settings, or with both volume buttons. A second time cancels. */
public class Start extends TileService {
    @Override public void onStartListening() {
        Tile t = getQsTile();
        if (t == null) return;
        t.setState(Tile.STATE_INACTIVE);
        t.updateTile();
    }

    @Override public void onTileAdded() {
        getSharedPreferences("start", MODE_PRIVATE).edit().putBoolean("tile", true).apply();
    }

    @Override public void onTileRemoved() {
        getSharedPreferences("start", MODE_PRIVATE).edit().remove("tile").apply();
    }

    @Override public void onClick() {
        if (Grabber.on != null && Build.VERSION.SDK_INT >= 31) Grabber.on.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_DISMISS_NOTIFICATION_SHADE);
        go(getApplicationContext(), true);
    }

    private static long last;

    /** Asks the laptop to begin. It calls back at once, and both cameras look for the hand. With another phone paired, this phone leads the throw itself. */
    static void go(Context c) { go(c, false); }

    /** list: with more than one device the tile asks which. The volume buttons don't: they go to the one of the last time, and the names below the card lead to the others. */
    static synchronized void go(Context c, boolean list) {
        if (SystemClock.uptimeMillis() - last < 700) return;
        last = SystemClock.uptimeMillis();
        c.getSystemService(Vibrator.class).vibrate(VibrationEffect.createOneShot(25, VibrationEffect.DEFAULT_AMPLITUDE));
        if (Between.quit() || Catch.quit()) return;
        if (Grabber.on == null) {
            if (Rest.resting(c) && Rest.can(c)) new Thread(() -> { if (Rest.woken(c)) new Handler(Looper.getMainLooper()).post(() -> { last = 0; go(c, list); }); }, "wake").start();
            else say(c, "Switch Athena on under Accessibility first.");
            return;
        }
        java.util.List<Friends.One> phones = Friends.all(c);
        if (phones.isEmpty() || Catch.busy()) laptop(c);   // busy: with the laptop, and a second time cancels that
        else if (phones.size() == 1 && !Door.known(c)) Between.start(c, phones.get(0));
        else if (list) Choose.show(Grabber.on, phones);
        else {
            Friends.One f = aimed(phones, Between.last(c), Door.known(c));
            if (f == null) laptop(c);
            else Between.start(c, f);
        }
    }

    /** The phone whose camera looks for the hand too: the last one, else the first. Null: the laptop leads, as long as nothing else was chosen. */
    static Friends.One aimed(java.util.List<Friends.One> phones, String last, boolean laptop) {
        java.util.List<Friends.One> see = new java.util.ArrayList<>(phones);
        see.removeIf(f -> f.tv);
        for (Friends.One f : see) if (f.id.equals(last)) return f;
        boolean tv = phones.stream().anyMatch(f -> f.tv && f.id.equals(last));
        return laptop && !tv ? null : see.isEmpty() ? phones.get(0) : see.get(0);
    }

    static void laptop(Context c) {
        if (!Door.known(c)) {
            say(c, "Scan your laptop's code in the Athena app first. Or add another phone there.");
            return;
        }
        new Thread(() -> {
            String wrong = Door.begin(c);
            if (Door.AWAY.equals(wrong)) Later.keep(c, wrong);
            else if (wrong != null) say(c, wrong);
        }, "start").start();
    }

    static void say(Context c, String text) {
        new Handler(Looper.getMainLooper()).post(() -> Toast.makeText(c, text, Toast.LENGTH_LONG).show());
    }

    private static long up = -1000, down = -1000;

    /** Both volume buttons within a quarter of a second. They still do their own work: one step up and one down. */
    static void key(Context c, KeyEvent e) {
        if (e.getAction() != KeyEvent.ACTION_DOWN || e.getRepeatCount() > 0) return;
        if (e.getKeyCode() == KeyEvent.KEYCODE_VOLUME_UP) up = e.getEventTime();
        else if (e.getKeyCode() == KeyEvent.KEYCODE_VOLUME_DOWN) down = e.getEventTime();
        else return;
        if (Math.abs(up - down) > 250) return;
        up = down = -1000;
        go(c);
    }
}
