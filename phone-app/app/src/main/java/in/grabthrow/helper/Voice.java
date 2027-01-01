package in.grabthrow.helper;

import android.app.*;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.media.*;
import android.net.Uri;
import android.net.wifi.WifiManager;
import android.os.*;
import android.util.Base64;
import android.util.Log;
import java.util.ArrayDeque;
import java.util.List;
import org.json.JSONObject;

/** The sound of a call that runs on the laptop: this phone is its microphone and loudspeaker, over Athena's own private line. The call itself never leaves the laptop, so when this ends, for whatever reason, it simply goes on there. */
public class Voice extends Service {
    interface Face { void started(); void picture(Bitmap p); void over(String why); }
    static final int SOUND = 3, RATE = 48000, PART = 960;   // 10 ms, 16 bit
    private static final int QUIET = 6000;   // the laptop always sends sound, even silence
    private static volatile Voice on; private static volatile Face face; private static volatile boolean began;
    private final Handler ui = new Handler(Looper.getMainLooper()); private final ArrayDeque<byte[]> waiting = new ArrayDeque<>();
    private volatile Wire wire; private volatile boolean over; private volatile long heard; private boolean moded; private AudioFocusRequest focus; private PowerManager.WakeLock awake; private WifiManager.WifiLock quick;

    static void show(Face f) { face = f; if (f != null && began && on != null) f.started(); }
    static boolean running() { return on != null; }
    static void give() { Voice v = on; if (v != null) v.end("The call goes on at the laptop."); }
    static void tap(float x, float y) { Voice v = on; if (v != null) new Thread(() -> v.tell(String.format(java.util.Locale.ROOT, "{\"t\":\"tap\",\"x\":%.4f,\"y\":%.4f}", x, y))).start(); }
    /** athena:call/its name/laptop's address/port/key of this one call */
    static Wire reach(Uri u, java.util.function.BooleanSupplier over) throws Exception { List<String> p = java.util.Arrays.asList(u.getSchemeSpecificPart().split("/")); return Wire.reach(Base64.decode(p.get(4), Base64.URL_SAFE), p.get(2), Integer.parseInt(p.get(3)), over); }

    @Override public IBinder onBind(Intent i) { return null; }
    @Override public int onStartCommand(Intent i, int flags, int id) {
        if (on != null) return START_NOT_STICKY;
        on = this; began = false;
        NotificationManager all = getSystemService(NotificationManager.class); all.createNotificationChannel(new NotificationChannel("call", "A call from the laptop", NotificationManager.IMPORTANCE_LOW));
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, Talk.class), PendingIntent.FLAG_IMMUTABLE);
        Notification n = new Notification.Builder(this, "call").setSmallIcon(R.drawable.throwing).setContentTitle("The laptop's call is here").setContentText("Tap to see it, or to give it back").setContentIntent(open).setOngoing(true).build();
        try { if (Build.VERSION.SDK_INT >= 30) startForeground(7, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE); else startForeground(7, n); }
        catch (RuntimeException e) { Log.e("Voice", "not allowed", e); end("The call stays on the laptop."); return START_NOT_STICKY; }
        Uri u = i.getData(); thread("call", () -> run(u)); return START_NOT_STICKY;
    }

    @android.annotation.SuppressLint("MissingPermission")
    private void run(Uri u) throws Exception {
        Wire w = reach(u, () -> over); wire = w; if (over) { w.close(); return; }
        AudioManager sound = getSystemService(AudioManager.class);
        if (sound.getMode() != AudioManager.MODE_NORMAL) { w.send("{\"t\":\"no\",\"why\":\"The phone is in a call already.\"}"); end("The call stays on the laptop."); return; }
        AudioFormat.Builder f = new AudioFormat.Builder().setSampleRate(RATE).setEncoding(AudioFormat.ENCODING_PCM_16BIT);
        AudioAttributes talk = new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build();
        AudioRecord ear = new AudioRecord.Builder().setAudioSource(MediaRecorder.AudioSource.VOICE_COMMUNICATION).setAudioFormat(f.setChannelMask(AudioFormat.CHANNEL_IN_MONO).build()).setBufferSizeInBytes(Math.max(PART * 8, AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT))).build();   // with the phone's own echo canceller, as in any call
        AudioTrack mouth = new AudioTrack.Builder().setAudioAttributes(talk).setAudioFormat(new AudioFormat.Builder().setSampleRate(RATE).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build()).setPerformanceMode(AudioTrack.PERFORMANCE_MODE_LOW_LATENCY).build();
        mouth.setBufferSizeInFrames(RATE / 25);   // it would always be full, and twice as late
        try {
            moded = true; focus = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT).setAudioAttributes(talk).build(); sound.requestAudioFocus(focus); sound.setMode(AudioManager.MODE_IN_COMMUNICATION); loud(sound);
            awake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "athena:call"); awake.acquire(4 * 3600_000L);
            quick = getSystemService(WifiManager.class).createWifiLock(Build.VERSION.SDK_INT >= 29 ? WifiManager.WIFI_MODE_FULL_LOW_LATENCY : WifiManager.WIFI_MODE_FULL_HIGH_PERF, "athena:call"); quick.acquire();
            ear.startRecording(); mouth.play();
            if (ear.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING) { w.send("{\"t\":\"no\",\"why\":\"The phone's microphone could not be used.\"}"); end("The call stays on the laptop."); return; }
            w.send("{\"t\":\"ready\"}"); heard = SystemClock.elapsedRealtime(); ui.postDelayed(this::watch, 1000);
            thread("ear", () -> { android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_URGENT_AUDIO); byte[] b = new byte[PART]; int have = 0; while (!over) { int n = ear.read(b, have, PART - have); if (n < 0) throw new java.io.IOException("microphone " + n); have += n; if (have == PART) { w.send(SOUND, b); have = 0; } } });
            thread("mouth", () -> { android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_URGENT_AUDIO); while (!over) { byte[] b; synchronized (waiting) { while (waiting.isEmpty() && !over) waiting.wait(500); b = waiting.poll(); } if (b != null) mouth.write(b, 0, b.length); } });
            int least = 99, looks = 0;
            while (!over) {
                byte[] m = w.read(); heard = SystemClock.elapsedRealtime();
                if (m[0] == SOUND) synchronized (waiting) {
                    waiting.add(java.util.Arrays.copyOfRange(m, 1, m.length)); while (waiting.size() > 20) waiting.poll(); waiting.notify();
                    least = Math.min(least, waiting.size());
                    if (++looks == 30) { for (int k = 1; k < least; k++) waiting.poll(); least = 99; looks = 0; }   // what never got shorter only makes everything late, as after a hiccup of the Wi-Fi
                }
                else if (m[0] == Wire.CARD) { w.send("{\"t\":\"ok\"}"); Bitmap p = BitmapFactory.decodeByteArray(m, 1, m.length - 1); if (p != null) ui.post(() -> { Face at = face; if (at != null) at.picture(p); }); }
                else { String t = new JSONObject(new String(m, 1, m.length - 1, "UTF-8")).optString("t"); if (t.equals("on")) { began = true; ui.post(() -> { Face at = face; if (at != null) at.started(); }); } if (t.equals("over")) end("The call is over."); }
            }
        } finally { over = true; try { ear.release(); } catch (RuntimeException e) { /* gone */ } try { mouth.release(); } catch (RuntimeException e) { /* gone */ } }
    }

    /** Out loud, unless headphones are there. */
    private static void loud(AudioManager sound) {
        if (Build.VERSION.SDK_INT < 31) { sound.setSpeakerphoneOn(!sound.isWiredHeadsetOn() && !sound.isBluetoothA2dpOn()); return; }
        AudioDeviceInfo loud = null;
        for (AudioDeviceInfo d : sound.getAvailableCommunicationDevices()) { if (d.getType() == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER) loud = d; else if (d.getType() != AudioDeviceInfo.TYPE_BUILTIN_EARPIECE) return; }
        if (loud != null) sound.setCommunicationDevice(loud);
    }

    private void watch() { if (over) return; if (SystemClock.elapsedRealtime() - heard > QUIET) end("The laptop is out of reach. The call goes on there."); else ui.postDelayed(this::watch, 1000); }
    private void tell(String m) { Wire w = wire; if (w != null) try { w.send(m); } catch (Exception e) { /* reading notices */ } }
    private interface Work { void go() throws Exception; }
    private void thread(String name, Work w) { new Thread(() -> { try { w.go(); } catch (Exception e) { if (!over) { Log.w("Voice", name, e); end(began ? "The line broke. The call goes on at the laptop." : "The call stays on the laptop."); } } }, name).start(); }

    private void end(String why) { ui.post(() -> {
        if (on != this) return;
        over = true; on = null; began = false; Wire w = wire; if (w != null) new Thread(w::close).start(); synchronized (waiting) { waiting.notify(); }
        AudioManager sound = getSystemService(AudioManager.class);
        if (moded) { if (Build.VERSION.SDK_INT >= 31) sound.clearCommunicationDevice(); else sound.setSpeakerphoneOn(false); sound.setMode(AudioManager.MODE_NORMAL); if (focus != null) sound.abandonAudioFocusRequest(focus); }
        if (awake != null && awake.isHeld()) awake.release(); if (quick != null && quick.isHeld()) quick.release();
        Face at = face; if (at != null) at.over(why); stopForeground(STOP_FOREGROUND_REMOVE); stopSelf();
    }); }
    @Override public void onDestroy() { super.onDestroy(); if (on == this) end("The call goes on at the laptop."); }
}
