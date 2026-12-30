package in.grabthrow.helper;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothHeadset;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothProfile;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Rect;
import android.graphics.drawable.Icon;
import android.media.*;
import android.os.*;
import android.service.notification.StatusBarNotification;
import android.util.Log;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import java.io.ByteArrayOutputStream;
import java.util.*;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import java.util.regex.Pattern;
import org.json.*;

/**
 * Calls on the laptop. For this phone the laptop is a hands-free headset, so Android itself moves the sound of a running call there.
 * Here is the rest: pairing it once, telling the laptop who is on the line, and doing here what is pressed there.
 */
final class Headset {
    // ---- Setting up, from the button on the home page. Kept here, because Android's own question covers the page and draws it anew.
    static final List<JSONObject> steps = new ArrayList<>();
    static volatile String busy;
    private static volatile Runnable changed;
    private static final int PHONE_NOTE_SECONDS = 9;

    static void watch(Runnable r) { changed = r; }
    private static void tell() { Runnable r = changed; if (r != null) new Handler(Looper.getMainLooper()).post(r); }
    private static void step(String state, String text) {
        try { synchronized (steps) { steps.add(new JSONObject().put("state", state).put("text", text)); } } catch (JSONException e) { /* cannot be */ }
        tell();
    }

    static boolean may(Context c) { return Build.VERSION.SDK_INT < 31 || c.checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) == PackageManager.PERMISSION_GRANTED; }
    private static BluetoothAdapter radio(Context c) { BluetoothManager m = c.getSystemService(BluetoothManager.class); return m == null ? null : m.getAdapter(); }
    static boolean lit(Context c) { BluetoothAdapter a = radio(c); return a != null && a.isEnabled(); }
    private static String address(Context c) { return c.getSharedPreferences("headset", Context.MODE_PRIVATE).getString("laptop", ""); }
    private static boolean bonded(Context c, String address) {
        try { return !address.isEmpty() && lit(c) && radio(c).getRemoteDevice(address).getBondState() == BluetoothDevice.BOND_BONDED; }
        catch (SecurityException | IllegalArgumentException e) { return false; }
    }
    /** It was set up, and as far as can be seen it still is. */
    static boolean ready(Context c) { return !address(c).isEmpty() && may(c) && (!lit(c) || bonded(c, address(c))); }
    /** What Check &amp; fix has to say about it: null when nothing. */
    static String wish(Context c) {
        if (address(c).isEmpty()) return null;
        if (!may(c)) return "Tap \"Calls on the laptop\" in Athena on your phone once more";
        return lit(c) ? null : "Switch Bluetooth on on your phone, or calls can't move to the laptop";
    }

    /** Pairs when that is still needed, then tries the whole way without a call. */
    static synchronized void begin(Context c) {
        if (busy != null) return;
        busy = ready(c) ? "Trying it…" : "Finding your laptop…";
        synchronized (steps) { steps.clear(); }
        tell();
        new Thread(() -> {
            try { if (!ready(c) && !pair(c)) return;
                busy = "Trying it…"; tell();
                if (test(c)) return;   // else the laptop knows nothing of this phone any more
                busy = "Finding your laptop…"; tell();
                if (pair(c)) { busy = "Trying it…"; tell(); test(c); } }
            catch (Exception e) { Log.w(Catch.TAG, "headset", e); step("you", "That didn't work. Tap once more"); }
            finally { busy = null; tell(); }
        }, "headset").start();
    }

    private static final String SILENT = "Your laptop didn't answer. Wake it and join the same Wi-Fi";
    private static boolean pair(Context c) throws Exception {
        if (!Door.known(c)) { step("you", "Scan your laptop's code in the Athena app first, so that it knows this phone"); return false; }
        String[] at = {address(c)};
        String[] why = {null};
        boolean[] good = {false}, stuck = {false};
        boolean here = Door.fetch(c, ask("pair").put("bonded", bonded(c, at[0])), null, (s, p) -> {
            switch (s.optString("t")) {
                case "headset":
                    at[0] = s.optString("address");
                    if (!s.optBoolean("paired") && !forget(c, at[0])) { stuck[0] = true; throw new java.io.IOException("still paired here"); }
                    if (!bonded(c, at[0])) { busy = "Tap Pair when your phone asks"; tell(); radio(c).getRemoteDevice(at[0]).createBond(); }
                    break;
                case "begun":
                    good[0] = s.optBoolean("ok");
                    why[0] = s.optString("why");
            }
        });
        if (stuck[0]) { step("you", "In your phone's Bluetooth settings, remove the laptop. Then tap once more"); return false; }
        if (!here) { step("you", SILENT); return false; }
        if (!good[0]) { step("you", why[0]); return false; }
        for (int n = 0; n < 50 && !bonded(c, at[0]); n++) SystemClock.sleep(100);
        if (!bonded(c, at[0])) {   // another phone was quicker
            Door.fetch(c, ask("undo"), null, (s, p) -> {});
            step("you", "The laptop paired with another phone. Tap once more");
            return false;
        }
        c.getSharedPreferences("headset", Context.MODE_PRIVATE).edit().putString("laptop", at[0]).apply();
        step("ok", "Paired. It stays that way");
        return true;
    }
    /** The laptop has lost its half of the pairing, so this half is worth nothing. Android may refuse; then it takes a hand. */
    private static boolean forget(Context c, String address) {
        if (!bonded(c, address)) return true;
        try { BluetoothDevice d = radio(c).getRemoteDevice(address); BluetoothDevice.class.getMethod("removeBond").invoke(d); }
        catch (ReflectiveOperationException | RuntimeException e) { Log.w(Catch.TAG, "forget", e); }
        for (int n = 0; n < 30 && bonded(c, address); n++) SystemClock.sleep(100);
        return !bonded(c, address);
    }
    private static JSONObject ask(String what) throws JSONException { return new JSONObject().put("t", "headset").put("do", what); }

    // ---- The try-out: a note goes to the laptop as a call's sound would, and one comes back
    /** False when it has to be paired once more first. */
    private static boolean test(Context c) throws Exception {
        AudioManager m = c.getSystemService(AudioManager.class);
        if (m.getMode() != AudioManager.MODE_NORMAL) { step("you", "A call is on. Try this after it"); return true; }
        boolean[] trouble = {false}, again = {false}, over = {false}, heard = {false};
        CountDownLatch end = new CountDownLatch(1);
        Thread[] sound = {null};
        try {
            boolean here = Door.fetch(c, ask("test"), null, (s, p) -> {
                String t = s.optString("t");
                if (t.equals("again")) again[0] = true;
                else if (again[0]) return;
                else if (t.equals("step")) { trouble[0] |= !s.optString("state").equals("ok"); step(s.optString("state"), s.optString("text")); }
                else if (t.equals("tone")) { sound[0] = new Thread(() -> play(c, m, s.optInt("note"), over), "note"); sound[0].start(); }
                else if (t.equals("sing")) { over[0] = true; new Thread(() -> { heard[0] = listen(c, 1250); end.countDown(); }, "ear").start(); }
            });
            if (!here) { step("you", SILENT); return true; }
            if (again[0]) return false;
            if (trouble[0]) return true;
            end.await(4, TimeUnit.SECONDS);
            if (heard[0]) step("ok", "The laptop's microphone line works");
            else if (c.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) step("tip", "The way back wasn't tried: Athena may not use the microphone");
            else step("you", "Your phone didn't hear the laptop. Tap once more");
            return true;
        } finally {
            over[0] = true;
            if (sound[0] != null) sound[0].join(2000);
            if (Build.VERSION.SDK_INT >= 31) m.clearCommunicationDevice(); else { m.stopBluetoothSco(); m.setBluetoothScoOn(false); }
            m.setMode(AudioManager.MODE_NORMAL);
        }
    }
    /** Opens the call line to the laptop, exactly as a calling app does, and plays one note into it. If the line can't be opened nothing is played, or it would come out of this phone. */
    private static void play(Context c, AudioManager m, int note, boolean[] over) {
        m.setMode(AudioManager.MODE_IN_COMMUNICATION);
        boolean open = false;
        for (int n = 0; n < 40 && !open && !over[0]; n++) {
            if (Build.VERSION.SDK_INT >= 31) {
                for (AudioDeviceInfo d : m.getAvailableCommunicationDevices()) if (d.getType() == AudioDeviceInfo.TYPE_BLUETOOTH_SCO && (d.getAddress().equals(address(c)) || d.getAddress().isEmpty())) { open = m.setCommunicationDevice(d); break; }
            } else if (m.isBluetoothScoAvailableOffCall()) { m.startBluetoothSco(); m.setBluetoothScoOn(true); open = true; }
            if (!open) SystemClock.sleep(100);
        }
        if (!open) return;
        int rate = 16000;
        AudioTrack t = new AudioTrack.Builder().setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            .setAudioFormat(new AudioFormat.Builder().setSampleRate(rate).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build()).setBufferSizeInBytes(rate / 2).build();
        try {
            t.play();
            short[] part = new short[rate / 10];
            for (int i = 0; !over[0] && i < rate * PHONE_NOTE_SECONDS; ) {
                for (int k = 0; k < part.length; k++, i++) part[k] = (short) (8000 * Math.sin(2 * Math.PI * note * i / rate));
                t.write(part, 0, part.length);
            }
        } finally { t.release(); }
    }
    private static boolean listen(Context c, int note) {
        if (c.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) return false;
        int rate = 16000;
        AudioRecord r = null;
        try {
            r = new AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, rate * 2);
            r.startRecording();
            short[] part = new short[rate / 4];
            for (int n = 0; n < 10; n++) {
                int got = 0;
                while (got < part.length) { int k = r.read(part, got, part.length - got); if (k <= 0) return false; got += k; }
                if (share(part, note, rate) > .35) return true;
            }
        } catch (SecurityException | IllegalStateException | IllegalArgumentException e) { Log.w(Catch.TAG, "ear", e); }
        finally { if (r != null) r.release(); }
        return false;
    }
    /** How much of the sound is this one note, 0 to 1. */
    static double share(short[] x, int note, int rate) {
        double whole = 0, a = 0, b = 0;
        for (int i = 0; i < x.length; i++) { double w = 2 * Math.PI * note * i / rate; whole += (double) x[i] * x[i]; a += x[i] * Math.cos(w); b += x[i] * Math.sin(w); }
        return whole / x.length < 100 ? 0 : 2 * (a * a + b * b) / (x.length * whole);
    }

    // ---- A call that is on the laptop now
    private static final Pattern END = Pattern.compile("(?i)(.*\\b(hang ?up|end|leave|disconnect)\\b.*|.*(काटें|समाप्त|कॉल खत्म|रखें).*)");
    private static final Pattern SOUND = Pattern.compile("(?i).*(speaker|audio (output|route|device)|sound output|bluetooth|स्पीकर|ब्लूटूथ|ऑडियो).*");
    private static final Pattern BLUE = Pattern.compile("(?i).*(bluetooth|ब्लूटूथ).*");
    static boolean ends(CharSequence t) { return t != null && END.matcher(t).matches(); }

    private static StatusBarNotification note(String app) {
        try {
            if (Opener.on != null) for (StatusBarNotification n : Opener.on.getActiveNotifications()) if (app.equals(n.getPackageName())) {
                Notification m = n.getNotification();
                boolean lasts = n.isOngoing() || (m.flags & Notification.FLAG_FOREGROUND_SERVICE) != 0, style = String.valueOf(m.extras.getString(Notification.EXTRA_TEMPLATE)).endsWith("$CallStyle");
                if (style || lasts && Notification.CATEGORY_CALL.equals(m.category)) return n;
                if (lasts && m.actions != null) for (Notification.Action a : m.actions) if (ends(a.title)) return n;
            }
        } catch (RuntimeException e) { Log.w(Catch.TAG, "note", e); }
        return null;
    }
    private static boolean talks(Context c) { int m = c.getSystemService(AudioManager.class).getMode(); return m == AudioManager.MODE_IN_COMMUNICATION || m == AudioManager.MODE_IN_CALL; }

    /** Whether the notice is there. The laptop opens a broken line anew, so an old line that ends late must leave the notice of the new one alone. */
    static final class Notice {
        private Object of;

        /** 1: put it there, -1: take it away, 0: it is right as it is. here: this line's call sounds on the laptop. */
        synchronized int next(Object line, boolean here) {
            if (here) { boolean fresh = of == null; of = line; return fresh ? 1 : 0; }
            if (of != line) return 0;
            of = null;
            return -1;
        }
    }
    private static final Notice NOTICE = new Notice();
    private static final int ON_LAPTOP = 7;
    /** "Bring it back" was pressed. The newest line listens. */
    private static volatile Semaphore pressed = new Semaphore(0);

    public static class Back extends BroadcastReceiver {
        @Override public void onReceive(Context c, Intent i) { pressed.release(); }
    }

    private static void notice(Context c, Object line, boolean here) {
        int next = NOTICE.next(line, here);
        if (next < 0) clear(c);
        if (next <= 0) return;
        NotificationManager m = c.getSystemService(NotificationManager.class);
        m.createNotificationChannel(new NotificationChannel("onlaptop", "A call on the laptop", NotificationManager.IMPORTANCE_LOW));   // low: no sound, nothing pops up
        String how = "It runs over Bluetooth. Switching Bluetooth off brings it back to the phone.";
        PendingIntent back = PendingIntent.getBroadcast(c, 0, new Intent(c, Back.class), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        m.notify(ON_LAPTOP, new Notification.Builder(c, "onlaptop").setSmallIcon(R.drawable.throwing).setContentTitle("This call is on your laptop").setContentText(how).setStyle(new Notification.BigTextStyle().bigText(how))
            .setOngoing(true).setShowWhen(false).addAction(new Notification.Action.Builder(null, "Bring it back", back).build()).build());
    }
    /** Also when the app starts, in case Android ended it in the middle of a call. */
    static void clear(Context c) { c.getSystemService(NotificationManager.class).cancel(ON_LAPTOP); }

    /** The call's sound goes to the laptop right now, not only the line is open. */
    private static boolean sounds(Context c, BluetoothHeadset h) {
        try { return h != null && !address(c).isEmpty() && h.isAudioConnected(radio(c).getRemoteDevice(address(c))); }
        catch (SecurityException | IllegalArgumentException e) { return false; }
    }

    /** Tells the laptop each second how the call is, until it ends or the laptop goes away. */
    static void serve(Context c, Wire w, String app) {
        boolean[] over = {false}, look = {false};
        Thread ear = new Thread(() -> {
            try { while (true) { byte[] b = w.read(); hear(c, app, new JSONObject(new String(b, 1, b.length - 1, "UTF-8")), look); } }
            catch (Exception e) { over[0] = true; }
        }, "call ear");
        ear.start();
        Thread eye = new Thread(() -> { while (!over[0]) { if (look[0]) shoot(app, w); SystemClock.sleep(look[0] ? 60 : 300); } }, "call eye");
        eye.start();
        Semaphore back = pressed = new Semaphore(0);
        BluetoothHeadset[] ears = {null};
        if (may(c) && radio(c) != null) radio(c).getProfileProxy(c, new BluetoothProfile.ServiceListener() {
            @Override public void onServiceConnected(int which, BluetoothProfile p) { ears[0] = (BluetoothHeadset) p; if (over[0]) radio(c).closeProfileProxy(which, p); }
            @Override public void onServiceDisconnected(int which) { ears[0] = null; }
        }, BluetoothProfile.HEADSET);
        try {
            boolean face = false, given = false;
            for (int gone = 0; !over[0]; given = back.tryAcquire(1, TimeUnit.SECONDS)) {
                StatusBarNotification n = note(app);
                gone = n == null && !talks(c) ? gone + 1 : 0;
                boolean on = gone < 2 && !given;   // given back: for the laptop the call is over, so it lets go of the sound, and here it goes on
                w.send(say(c, n, on).toString());
                if (!on) break;
                notice(c, back, sounds(c, ears[0]));
                if (!face && n != null) { byte[] p = face(c, n.getNotification()); if (p != null) { w.send(Wire.CARD, p); face = true; } }
            }
        } catch (Exception e) { Log.w(Catch.TAG, "call line " + e.getClass().getSimpleName()); }
        over[0] = true;
        notice(c, back, false);
        if (ears[0] != null) radio(c).closeProfileProxy(BluetoothProfile.HEADSET, ears[0]);
        w.close();
    }
    private static JSONObject say(Context c, StatusBarNotification n, boolean on) throws JSONException {
        JSONObject j = new JSONObject().put("t", "call").put("on", on);
        if (n == null) return j;
        Bundle x = n.getNotification().extras;
        CharSequence name = x.getCharSequence(Notification.EXTRA_TITLE), text = x.getCharSequence(Notification.EXTRA_TEXT);
        if (Build.VERSION.SDK_INT >= 31) { android.app.Person p = x.getParcelable("android.callPerson"); if (p != null && p.getName() != null) name = p.getName(); }
        if (name != null) j.put("name", name.toString());
        long since = System.currentTimeMillis() - n.getNotification().when;
        if (x.getBoolean(Notification.EXTRA_SHOW_CHRONOMETER) && since > 0 && since < 86_400_000) j.put("for", since);
        return j.put("video", x.getBoolean("android.callIsVideo") || (text + " " + name).toLowerCase(Locale.ROOT).matches(".*(video|वीडियो).*"));
    }
    private static byte[] face(Context c, Notification n) {
        try {
            Icon i = n.getLargeIcon();
            var d = i == null ? null : i.loadDrawable(c);
            if (d == null) return null;
            Bitmap b = Bitmap.createBitmap(256, 256, Bitmap.Config.ARGB_8888);
            Canvas on = new Canvas(b);
            on.drawColor(0xFFFFFFFF);
            d.setBounds(0, 0, 256, 256);
            d.draw(on);
            return jpeg(b, 85);
        } catch (RuntimeException e) { return null; }
    }
    private static byte[] jpeg(Bitmap b, int how) { ByteArrayOutputStream o = new ByteArrayOutputStream(); b.compress(Bitmap.CompressFormat.JPEG, how, o); return o.toByteArray(); }

    private static void hear(Context c, String app, JSONObject m, boolean[] look) {
        switch (m.optString("do")) {
            case "hangup": hangUp(app); break;
            case "radio": light(c); break;
            case "route": route(app, m.optString("name")); break;
            case "watch": look[0] = m.optBoolean("on"); if (look[0]) { SystemClock.sleep(900); open(app); } break;   // the throw has just put it away
            case "tap": tap(app, m.optDouble("x"), m.optDouble("y")); break;
        }
    }

    /** Bluetooth is off, and the call needs it: Android's own question, so one tap switches it on. */
    private static void light(Context c) {
        Context from = Grabber.on != null ? Grabber.on : c;
        if (!may(c) || lit(c)) return;
        try { from.startActivity(new Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); }
        catch (RuntimeException e) { Log.w(Catch.TAG, "light", e); }
    }

    private static boolean send(PendingIntent p) {
        try {
            var how = android.app.ActivityOptions.makeBasic();
            if (Build.VERSION.SDK_INT >= 34) how.setPendingIntentBackgroundActivityStartMode(android.app.ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED);
            p.send(Opener.on, 0, null, null, null, null, how.toBundle());
            return true;
        } catch (PendingIntent.CanceledException | RuntimeException e) { Log.w(Catch.TAG, "send", e); return false; }
    }
    private static boolean open(String app) {
        if (window(app) != null) return true;
        StatusBarNotification n = note(app);
        if (n == null || n.getNotification().contentIntent == null || !send(n.getNotification().contentIntent)) return false;
        for (int i = 0; i < 25; i++) { if (window(app) != null) { SystemClock.sleep(250); return true; } SystemClock.sleep(80); }
        return false;
    }
    static void hangUp(String app) {
        StatusBarNotification n = note(app);
        if (n != null) {
            PendingIntent end = n.getNotification().extras.getParcelable("android.hangUpIntent");
            if (end == null && n.getNotification().actions != null) for (Notification.Action a : n.getNotification().actions) if (ends(a.title)) { end = a.actionIntent; break; }
            if (end != null && send(end)) return;
        }
        if (open(app)) press(app, END);
    }
    /** The app kept the sound here, so this laptop is picked in the call's own sound menu. */
    private static void route(String app, String laptop) {
        if (Grabber.on == null || !open(app)) return;
        Pattern mine = laptop.isEmpty() ? BLUE : Pattern.compile("(?i).*(" + Pattern.quote(laptop) + "|bluetooth|ब्लूटूथ).*");
        if (press(app, mine) || !press(app, SOUND)) return;   // some show it at once, others behind the loudspeaker
        for (int i = 0; i < 12; i++) { SystemClock.sleep(120); if (press(null, mine)) return; }
    }

    // ---- The call's own screen, through the accessibility service
    private static AccessibilityWindowInfo window(String app) {
        Grabber g = Grabber.on;
        if (g == null) return null;
        try {
            for (AccessibilityWindowInfo w : g.getWindows()) if (w.getType() == AccessibilityWindowInfo.TYPE_APPLICATION && !w.isInPictureInPictureMode()) { var r = w.getRoot(); if (r != null && app.contentEquals(String.valueOf(r.getPackageName()))) return w; }
        } catch (RuntimeException e) { Log.w(Catch.TAG, "window", e); }
        return null;
    }
    /** Presses the first thing with such a name; app null: in whatever is in front. */
    private static boolean press(String app, Pattern name) {
        Grabber g = Grabber.on;
        if (g == null) return false;
        try {
            AccessibilityWindowInfo w = app == null ? null : window(app);
            AccessibilityNodeInfo root = app == null ? g.getRootInActiveWindow() : w == null ? null : w.getRoot();
            ArrayDeque<AccessibilityNodeInfo> line = new ArrayDeque<>();
            if (root != null) line.add(root);
            for (int n = 0; !line.isEmpty() && n < 600; n++) {
                AccessibilityNodeInfo i = line.poll();
                CharSequence a = i.getContentDescription(), b = i.getText();
                if (i.isVisibleToUser() && (a != null && a.length() < 60 && name.matcher(a).matches() || b != null && b.length() < 60 && name.matcher(b).matches()) && click(i)) return true;
                for (int k = 0; k < i.getChildCount(); k++) { var d = i.getChild(k); if (d != null) line.add(d); }
            }
        } catch (RuntimeException e) { Log.w(Catch.TAG, "press", e); }
        return false;
    }
    private static boolean click(AccessibilityNodeInfo i) { for (int up = 0; i != null && up < 4; up++, i = i.getParent()) if (i.isClickable()) return i.performAction(AccessibilityNodeInfo.ACTION_CLICK); return false; }
    private static void tap(String app, double x, double y) {
        AccessibilityWindowInfo w = window(app);
        if (w == null || !(x >= 0 && x <= 1 && y >= 0 && y <= 1)) return;
        try {
            Rect at = new Rect(), r = new Rect();
            w.getBoundsInScreen(at);
            int px = at.left + (int) (x * at.width()), py = at.top + (int) (y * at.height());
            AccessibilityNodeInfo best = null;
            ArrayDeque<AccessibilityNodeInfo> line = new ArrayDeque<>();
            line.add(w.getRoot());
            for (int n = 0; !line.isEmpty() && n < 600; n++) {
                AccessibilityNodeInfo i = line.poll();
                i.getBoundsInScreen(r);
                if (!r.contains(px, py)) continue;
                if (i.isClickable() && i.isVisibleToUser()) best = i;   // the deepest one wins
                for (int k = 0; k < i.getChildCount(); k++) { var d = i.getChild(k); if (d != null) line.add(d); }
            }
            if (best != null) best.performAction(AccessibilityNodeInfo.ACTION_CLICK);
        } catch (RuntimeException e) { Log.w(Catch.TAG, "tap", e); }
    }
    /** One picture of the call's own window. Without that window nothing is sent, so no other screen of this phone ever leaves it. Android allows about three a second. */
    private static void shoot(String app, Wire w) {
        Grabber g = Grabber.on;
        AccessibilityWindowInfo at = window(app);
        if (g == null || at == null || Build.VERSION.SDK_INT < 34) { SystemClock.sleep(400); return; }
        long began = SystemClock.uptimeMillis();
        CountDownLatch done = new CountDownLatch(1);
        try {
            g.takeScreenshotOfWindow(at.getId(), Runnable::run, new android.accessibilityservice.AccessibilityService.TakeScreenshotCallback() {
                @Override public void onSuccess(android.accessibilityservice.AccessibilityService.ScreenshotResult r) {
                    try (var h = r.getHardwareBuffer()) {
                        Bitmap hard = Bitmap.wrapHardwareBuffer(h, r.getColorSpace()), b = hard.copy(Bitmap.Config.ARGB_8888, false);
                        w.send(Wire.DATA, jpeg(Bitmap.createScaledBitmap(b, 540, 540 * b.getHeight() / b.getWidth(), true), 70));
                    } catch (Exception e) { Log.w(Catch.TAG, "call picture " + e.getClass().getSimpleName()); }
                    done.countDown();
                }
                @Override public void onFailure(int code) { done.countDown(); }
            });
            done.await(1500, TimeUnit.MILLISECONDS);
        } catch (InterruptedException | RuntimeException e) { Log.w(Catch.TAG, "call picture", e); }
        SystemClock.sleep(Math.max(0, 335 - (SystemClock.uptimeMillis() - began)));
    }
}
