package in.grabthrow.helper;

import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.PixelFormat;
import android.media.*;
import android.os.*;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Here I am! Rings as an alarm does, so also when the phone is silent, until somebody touches it. */
final class Ring {
    private static final int RATE = 22050, MOST = 120_000;
    private static final int[] TUNE = {1319, 1760, 2093, 2637, 0, 1319, 1760, 2093, 2637, 0}, LONG = {160, 160, 160, 300, 220, 160, 160, 160, 300, 600};
    private static final Handler ui = new Handler(Looper.getMainLooper());
    private static AudioTrack sound;
    private static LinearLayout sheet;
    private static PowerManager.WakeLock light;
    private static final Runnable enough = Ring::stop;

    static synchronized boolean on() { return sound != null; }

    /** False during a call: it would shout into an ear. */
    static synchronized boolean start(Grabber g) {
        AudioManager a = g.getSystemService(AudioManager.class);
        if (a.getMode() == AudioManager.MODE_IN_CALL || a.getMode() == AudioManager.MODE_IN_COMMUNICATION) return false;
        ui.removeCallbacks(enough);
        ui.postDelayed(enough, MOST);
        if (sound != null) return true;

        short[] s = tune();
        sound = new AudioTrack.Builder().setTransferMode(AudioTrack.MODE_STATIC).setBufferSizeInBytes(2 * s.length)
            .setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
            .setAudioFormat(new AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT).setSampleRate(RATE).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build()).build();
        sound.write(s, 0, s.length);
        sound.setLoopPoints(0, s.length, -1);
        loud(g, a);
        sound.play();
        try {
            g.getSystemService(Vibrator.class).vibrate(VibrationEffect.createWaveform(new long[]{0, 500, 300}, 0), new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM).build());
        } catch (RuntimeException e) { /* it has no motor */ }
        ui.post(() -> show(g));
        return true;
    }

    static void stop() {
        Grabber g = Grabber.on;
        synchronized (Ring.class) {
            ui.removeCallbacks(enough);
            if (sound == null) return;
            sound.release();
            sound = null;
        }
        if (g != null) {
            g.getSystemService(Vibrator.class).cancel();
            asBefore(g);
        }
        ui.post(() -> hide(g));
    }

    /** The alarm volume is noted first, so that it comes back even if the phone runs empty while ringing. */
    private static void loud(Context c, AudioManager a) {
        SharedPreferences n = notes(c);
        if (!n.contains("alarm")) n.edit().putInt("alarm", a.getStreamVolume(AudioManager.STREAM_ALARM)).commit();
        try {
            a.setStreamVolume(AudioManager.STREAM_ALARM, a.getStreamMaxVolume(AudioManager.STREAM_ALARM), 0);
        } catch (SecurityException e) { /* "Do not disturb" keeps it as it is */ }
    }

    static void asBefore(Context c) {
        SharedPreferences n = notes(c);
        if (!n.contains("alarm")) return;
        try {
            c.getSystemService(AudioManager.class).setStreamVolume(AudioManager.STREAM_ALARM, n.getInt("alarm", 5), 0);
        } catch (SecurityException e) { /* then it never became louder either */ }
        n.edit().remove("alarm").apply();
    }

    private static SharedPreferences notes(Context c) { return c.getSharedPreferences("ring", Context.MODE_PRIVATE); }

    private static short[] tune() {
        int n = 0, at = 0;
        for (int ms : LONG) n += RATE * ms / 1000;
        short[] s = new short[n];
        for (int k = 0; k < TUNE.length; k++) {
            int l = RATE * LONG[k] / 1000;
            for (int i = 0; i < l; i++) {
                double t = 2 * Math.PI * TUNE[k] * i / RATE, soft = Math.min(1, i / 110.0) * Math.min(1, (l - i) / 200.0);
                s[at++] = (short) (32000 * soft * (.72 * Math.sin(t) + .2 * Math.sin(2 * t) + .08 * Math.sin(3 * t)));
            }
        }
        return s;
    }

    /** The whole screen is the button, also over the lock screen. */
    @SuppressWarnings("deprecation") private static void show(Grabber g) {
        if (sheet != null || !on()) return;
        light = g.getSystemService(PowerManager.class).newWakeLock(PowerManager.SCREEN_BRIGHT_WAKE_LOCK | PowerManager.ACQUIRE_CAUSES_WAKEUP, "athena:here");
        light.acquire(MOST);

        float d = g.getResources().getDisplayMetrics().density;
        LinearLayout l = new LinearLayout(g);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setGravity(Gravity.CENTER);
        l.setBackground(new Ink(g, Ink.Is.CLOTH, R.color.check));
        l.addView(new Face(g), new LinearLayout.LayoutParams((int) (240 * d), (int) (250 * d)));
        TextView t = new TextView(g);
        t.setText("Here I am!");
        t.setTextSize(40);
        t.setGravity(Gravity.CENTER);
        t.setTextColor(g.getColor(R.color.ink));
        t.setTypeface(g.getResources().getFont(R.font.patrick_hand));
        l.addView(t);
        l.setContentDescription("Here I am! Touch to stop.");
        LinearLayout whole = new LinearLayout(g) {
            @Override public boolean dispatchTouchEvent(MotionEvent e) {
                if (e.getActionMasked() == MotionEvent.ACTION_DOWN) stop();
                return true;
            }
            @Override public boolean performClick() {
                stop();
                return super.performClick();
            }
        };
        whole.setBackgroundColor(g.getColor(R.color.paper));
        whole.addView(l, new LinearLayout.LayoutParams(-1, -1));

        WindowManager.LayoutParams p = new WindowManager.LayoutParams(-1, -1, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS | WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON, PixelFormat.OPAQUE);
        p.setTitle("Here I am");
        try {
            g.getSystemService(WindowManager.class).addView(whole, p);
            sheet = whole;
        } catch (RuntimeException e) {
            android.util.Log.w(Catch.TAG, "ring", e);   // the volume buttons still end it
        }
    }

    private static void hide(Grabber g) {
        if (light != null && light.isHeld()) light.release();
        light = null;
        LinearLayout l = sheet;
        sheet = null;
        if (l != null && g != null) try {
            g.getSystemService(WindowManager.class).removeView(l);
        } catch (RuntimeException e) { /* it went with the service */ }
    }
}
