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
        go(getApplicationContext());
    }

    private static long last;

    /** Asks the laptop to begin. It calls back at once, and both cameras look for the hand. With another phone paired, this phone leads the throw itself. */
    static synchronized void go(Context c) {
        if (SystemClock.uptimeMillis() - last < 700) return;
        last = SystemClock.uptimeMillis();
        c.getSystemService(Vibrator.class).vibrate(VibrationEffect.createOneShot(25, VibrationEffect.DEFAULT_AMPLITUDE));
        if (Between.quit() || Catch.quit()) return;
        if (Grabber.on == null) {
            say(c, "Switch Athena on under Accessibility first.");
            return;
        }
        java.util.List<Friends.One> phones = Friends.all(c);
        if (phones.isEmpty() || Catch.busy()) laptop(c);   // busy: with the laptop, and a second time cancels that
        else if (phones.size() == 1 && !Door.known(c)) Between.start(c, phones.get(0));
        else Choose.show(Grabber.on, phones);
    }

    static void laptop(Context c) {
        if (!Door.known(c)) {
            say(c, "Press Super+G on your laptop once, so that it knows this phone. Or add another phone in the Athena app.");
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
