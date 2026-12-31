package in.grabthrow.helper;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.*;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.graphics.SurfaceTexture;
import android.hardware.camera2.*;
import android.hardware.camera2.params.OutputConfiguration;
import android.hardware.camera2.params.SessionConfiguration;
import android.media.*;
import android.net.wifi.WifiManager;
import android.os.*;
import android.util.Log;
import android.util.Range;
import android.util.Size;
import android.view.OrientationEventListener;
import android.view.Surface;
import java.nio.ByteBuffer;
import java.util.List;
import org.json.JSONObject;

/** This phone as the laptop's webcam and microphone, over the sealed line of {@link Door}. A notification stays as long as the camera is on, and when the laptop ends it, or is gone, everything here goes off. The laptop's side is webcam.py. */
public class Webcam extends Service {
    interface Face { void now(String words, boolean running); }
    static final int SOUND = 3, PICTURE = 4;   // the same numbers as in webcam.py
    static final String SWITCH = "switch", STOP = "stop", MUTE = "mute";
    private static final int QUIET = 6000, RATE = 48000, PART = 960;   // 10 ms, 16 bit
    private static volatile Webcam on;
    private static volatile Face face;
    private static volatile String words = "";
    static volatile boolean front, muted;

    private final Handler ui = new Handler(Looper.getMainLooper());
    private final Pace pace = new Pace();
    private HandlerThread hands;
    private Handler camera;
    private volatile Wire wire;
    private volatile boolean over;
    private volatile int held;   // how the phone is held, in quarters of a circle
    private volatile int sensor = 90;
    private CameraDevice open;
    private MediaCodec coder;
    private Surface into;
    private int turnOfCamera, tries;   // a camera that was asked for before the last switch no longer counts
    private OrientationEventListener level;
    private PowerManager.WakeLock awake;
    private WifiManager.WifiLock quick;
    private final java.util.Queue<Long> sent = new java.util.concurrent.ConcurrentLinkedQueue<>();
    private volatile float made, way;   // milliseconds from the lens until a picture is encoded, and there and back over the Wi-Fi

    static boolean running() { return on != null; }
    static void show(Face f) { face = f; if (f != null) f.now(words, running()); }
    /** Only while a screen of Athena is in front: Android gives the camera to nobody else. */
    static void start(Context c) { c.startForegroundService(new Intent(c, Webcam.class)); }
    static void stop() { Webcam w = on; if (w != null) w.end("The webcam is off."); }
    static void turnAround() { Webcam w = on; front = !front; if (w != null && w.camera != null) w.camera.post(w::openCamera); if (w != null) w.note(); }
    static boolean may(Context c) { return c.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED; }
    private static boolean mayHear(Context c) { return c.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED; }

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public int onStartCommand(Intent i, int flags, int id) {
        String what = i == null ? null : i.getAction();
        if (on != null) {
            if (STOP.equals(what)) stop();
            else if (SWITCH.equals(what)) turnAround();
            else if (MUTE.equals(what)) { muted = !muted; note(); say(words); }
            return START_NOT_STICKY;
        }
        if (what != null) { stopSelf(); return START_NOT_STICKY; }   // a button of a notification that is only just going
        on = this;
        muted = false;
        getSystemService(NotificationManager.class).createNotificationChannel(new NotificationChannel("webcam", "This phone is the laptop's webcam", NotificationManager.IMPORTANCE_LOW));
        try {
            if (Build.VERSION.SDK_INT >= 30) startForeground(9, notification(), ServiceInfo.FOREGROUND_SERVICE_TYPE_CAMERA | (mayHear(this) ? ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE : 0));
            else startForeground(9, notification());
        } catch (RuntimeException e) {
            Log.e("Webcam", "not allowed", e);
            end("Android didn't let the camera start. Open Athena and tap “Use as webcam”.");
            return START_NOT_STICKY;
        }
        say("Calling the laptop…");
        hands = new HandlerThread("camera");
        hands.start();
        camera = new Handler(hands.getLooper());
        level = new OrientationEventListener(this) {
            @Override public void onOrientationChanged(int d) {
                int now = Pace.quarter(d, held);
                if (now != held) { held = now; turned(); }
            }
        };
        if (level.canDetectOrientation()) level.enable();
        thread("webcam", this::run);
        return START_NOT_STICKY;
    }

    private Notification notification() {
        PendingIntent back = PendingIntent.getActivity(this, 0, new Intent(this, Lens.class), PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, "webcam").setSmallIcon(R.drawable.throwing).setContentTitle("This phone is the laptop's webcam").setContentText((front ? "Front camera" : "Back camera") + (muted ? ", microphone off" : "")).setContentIntent(back).setOngoing(true)
            .addAction(act("Stop", STOP)).addAction(act(front ? "Back camera" : "Front camera", SWITCH)).addAction(act(muted ? "Microphone on" : "Microphone off", MUTE)).build();
    }

    private Notification.Action act(String name, String what) {
        return new Notification.Action.Builder(null, name, PendingIntent.getService(this, what.hashCode(), new Intent(this, Webcam.class).setAction(what), PendingIntent.FLAG_IMMUTABLE)).build();
    }

    private void note() { if (on == this && !over) getSystemService(NotificationManager.class).notify(9, notification()); }
    private void say(String s) { words = s; ui.post(() -> { Face f = face; if (f != null) f.now(s, on != null); }); }

    /** The line to the laptop. It answers each picture, so this side knows how far behind it is. */
    private void run() throws Exception {
        Wire w = Door.open(this, 20_000);
        if (w == null) { end(Door.AWAY); return; }
        wire = w;
        if (over) { w.close(); return; }
        w.send(new JSONObject().put("t", "webcam").put("mic", mayHear(this)).toString());
        JSONObject a;
        try { a = w.hear(); }
        catch (java.net.SocketTimeoutException e) { end("Update Athena on the laptop, then it can use this phone as its webcam."); return; }   // it doesn't know the word
        if (!a.optBoolean("ok")) { end(a.optString("why", "The laptop can't use a webcam.")); return; }
        String name = a.optString("name", "Athena");
        w.patience(QUIET);
        awake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "athena:webcam");
        awake.acquire(6 * 3600_000L);
        quick = getSystemService(WifiManager.class).createWifiLock(WifiManager.WIFI_MODE_FULL_LOW_LATENCY, "athena:webcam");
        quick.acquire();
        turned();
        camera.post(this::openCamera);
        ui.postDelayed(this::pulse, 1000);
        if (a.optBoolean("mic")) thread("microphone", () -> listen(w));
        say("Choose “" + name + "” as the camera on the laptop" + (a.optBoolean("driver", true) ? "." : ". Apps that don't list it need one more part there, see docs/webcam.md."));
        while (!over) {
            JSONObject m = w.hear();
            switch (m.optString("t")) {
                case "ok": pace.arrived(); Long at = sent.poll(); if (at != null) way += (SystemClock.uptimeMillis() - at - way) * .1f; break;
                case "whole": pace.lost(); whole(); break;
                case "over": end(m.optString("why", "The laptop ended it.")); return;
                default: break;
            }
        }
    }

    /** Once a second: the laptop hears that this phone is there, also while its camera is just opening. It answers, so silence on the line means that it is gone. */
    private void pulse() {
        if (over) return;
        turned();
        ui.postDelayed(this::pulse, 1000);
    }

    /** How far the picture has to be turned to stand upright. The laptop does it, so nothing here starts again. */
    private void turned() {
        Wire w = wire;
        int by = Pace.upright(sensor, held, front);
        if (w != null && camera != null) camera.post(() -> tell(w, "{\"t\":\"turn\",\"by\":" + by + ",\"made\":" + Math.round(made) + ",\"way\":" + Math.round(way) + "}"));
    }

    private void tell(Wire w, String m) {
        try { if (!over) w.send(m); } catch (Exception e) { gone(e); }
    }

    // the microphone

    @SuppressLint("MissingPermission")
    private void listen(Wire w) throws Exception {
        AudioRecord ear = new AudioRecord.Builder().setAudioSource(MediaRecorder.AudioSource.CAMCORDER)
            .setAudioFormat(new AudioFormat.Builder().setSampleRate(RATE).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_IN_MONO).build())
            .setBufferSizeInBytes(Math.max(PART * 8, AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT))).build();
        try {
            ear.startRecording();
            android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_URGENT_AUDIO);
            byte[] b = new byte[PART];
            int have = 0;
            while (!over) {
                int n = ear.read(b, have, PART - have);
                if (n < 0) { say("The microphone could not be used. The picture goes on."); return; }
                have += n;
                if (have < PART) continue;
                have = 0;
                if (!muted) w.send(SOUND, b);
            }
        } finally { ear.release(); }
    }

    // the camera, all on its own thread

    private void openCamera() {
        closeCamera();
        if (over) return;
        int turn = turnOfCamera;
        CameraManager all = getSystemService(CameraManager.class);
        try {
            String id = null;
            for (String c : all.getCameraIdList()) {
                Integer side = all.getCameraCharacteristics(c).get(CameraCharacteristics.LENS_FACING);
                if (side != null && side == (front ? CameraCharacteristics.LENS_FACING_FRONT : CameraCharacteristics.LENS_FACING_BACK)) { id = c; break; }
            }
            if (id == null && all.getCameraIdList().length > 0) {   // a tablet or an old phone may have only one
                id = all.getCameraIdList()[0];
                Integer side = all.getCameraCharacteristics(id).get(CameraCharacteristics.LENS_FACING);
                front = side != null && side == CameraCharacteristics.LENS_FACING_FRONT;
                note();
            }
            if (id == null) { end("This phone has no such camera."); return; }
            CameraCharacteristics about = all.getCameraCharacteristics(id);
            Integer by = about.get(CameraCharacteristics.SENSOR_ORIENTATION);
            sensor = by == null ? 90 : by;
            turned();
            all.openCamera(id, new CameraDevice.StateCallback() {
                @Override public void onOpened(CameraDevice d) { if (turn != turnOfCamera || over) { d.close(); return; } open = d; tries = 0; film(d, about); }
                @Override public void onDisconnected(CameraDevice d) { d.close(); again(turn); }
                @Override public void onError(CameraDevice d, int e) { d.close(); again(turn); }
            }, camera);
        } catch (CameraAccessException | IllegalArgumentException e) { again(turn);
        } catch (SecurityException e) { end("Allow Athena the camera, then try again."); }
    }

    /** The camera app that was just thrown may still be letting go of it. */
    private void again(int turn) {
        if (turn != turnOfCamera || over) return;
        closeCamera();
        if (tries++ > 9) { end("Another app on this phone is using the camera."); return; }
        camera.postDelayed(this::openCamera, 600);
    }

    private void film(CameraDevice d, CameraCharacteristics about) {
        int turn = turnOfCamera;
        try {
            var sizes = about.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP).getOutputSizes(SurfaceTexture.class);
            int[][] can = new int[sizes.length][];
            for (int i = 0; i < can.length; i++) can[i] = new int[]{sizes[i].getWidth(), sizes[i].getHeight()};
            int[] best = Pace.size(can);
            Size size = new Size(best[0], best[1]);
            MediaFormat f = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, size.getWidth(), size.getHeight());
            f.setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface);
            f.setInteger(MediaFormat.KEY_BIT_RATE, pace.rate());
            Range<Integer> speed = speed(about, size, 60), calm = speed(about, size, 30);
            f.setInteger(MediaFormat.KEY_FRAME_RATE, speed == null ? 30 : speed.getUpper());
            f.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 4);   // the laptop asks for a whole picture when it needs one
            f.setInteger(MediaFormat.KEY_PRIORITY, 0);
            f.setInteger(MediaFormat.KEY_MAX_B_FRAMES, 0);   // one that builds on a later picture would have to wait for it
            coder = encoder(f);
            into = coder.createInputSurface();
            coder.start();
            pace.lost();
            CaptureRequest.Builder ask = d.createCaptureRequest(CameraDevice.TEMPLATE_RECORD);
            ask.addTarget(into);
            if (speed != null) ask.set(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE, speed);
            ask.set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_VIDEO);
            ask.set(CaptureRequest.CONTROL_VIDEO_STABILIZATION_MODE, CaptureRequest.CONTROL_VIDEO_STABILIZATION_MODE_OFF);   // it keeps pictures back to compare them
            ask.set(CaptureRequest.NOISE_REDUCTION_MODE, CaptureRequest.NOISE_REDUCTION_MODE_FAST);
            ask.set(CaptureRequest.EDGE_MODE, CaptureRequest.EDGE_MODE_FAST);
            d.createCaptureSession(new SessionConfiguration(SessionConfiguration.SESSION_REGULAR, List.of(new OutputConfiguration(into)), camera::post, new CameraCaptureSession.StateCallback() {
                @Override public void onConfigured(CameraCaptureSession s) {
                    if (turn != turnOfCamera || over) return;
                    try { s.setRepeatingRequest(ask.build(), speed == null || speed.equals(calm) ? null : new CameraCaptureSession.CaptureCallback() {
                        private int dark;
                        @Override public void onCaptureCompleted(CameraCaptureSession s, CaptureRequest r, TotalCaptureResult got) {
                            Integer light = got.get(CaptureResult.CONTROL_AE_STATE);
                            dark = light != null && light == CaptureResult.CONTROL_AE_STATE_FLASH_REQUIRED ? dark + 1 : 0;
                            if (dark < 45 || turn != turnOfCamera || over) return;   // most of a second
                            ask.set(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE, calm);
                            try { s.setRepeatingRequest(ask.build(), null, camera); } catch (CameraAccessException | IllegalStateException e) { again(turn); }
                        }
                    }, camera); } catch (CameraAccessException | IllegalStateException e) { again(turn); }
                }
                @Override public void onConfigureFailed(CameraCaptureSession s) { again(turn); }
            }));
        } catch (Exception e) { Log.w("Webcam", "film", e); again(turn); }
    }

    /** 60 pictures a second where the camera can, because each is on its way sooner then; else 30, also in a room too dark for 60. */
    private static Range<Integer> speed(CameraCharacteristics about, Size size, int most) {
        Range<Integer>[] all = about.get(CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES);
        if (all == null) return null;
        long least = about.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP).getOutputMinFrameDuration(SurfaceTexture.class, size);
        int[][] can = new int[all.length][];
        for (int i = 0; i < can.length; i++) can[i] = new int[]{all[i].getLower(), all[i].getUpper()};
        int[] best = Pace.speed(can, least, most);
        return best == null ? null : new Range<>(best[0], best[1]);
    }

    /** Asked to hold no picture back. An encoder that refuses that is asked the plain way. */
    private MediaCodec encoder(MediaFormat f) throws java.io.IOException {
        for (boolean quickly : new boolean[]{true, false}) {
            MediaCodec c = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_VIDEO_AVC);
            if (quickly) { f.setInteger(MediaFormat.KEY_LATENCY, 1); f.setInteger(MediaFormat.KEY_OPERATING_RATE, 120); }
            else { f.removeKey(MediaFormat.KEY_LATENCY); f.removeKey(MediaFormat.KEY_OPERATING_RATE); }
            c.setCallback(new Coded(), camera);
            try { c.configure(f, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE); return c; }
            catch (IllegalStateException | IllegalArgumentException e) { c.release(); if (!quickly) throw e; Log.i("Webcam", "plain encoder"); }
        }
        throw new IllegalStateException();
    }

    /** What the encoder made goes out at once. While the laptop is behind, pictures are left out instead of waiting in a line. */
    private final class Coded extends MediaCodec.Callback {
        private byte[] head = new byte[0];   // what a decoder must know first. It goes along with every whole picture

        @Override public void onInputBufferAvailable(MediaCodec c, int i) { /* the camera draws into it directly */ }
        @Override public void onOutputFormatChanged(MediaCodec c, MediaFormat f) { /* the head says it */ }
        @Override public void onError(MediaCodec c, MediaCodec.CodecException e) { if (c == coder) { Log.w("Webcam", "encoder", e); again(turnOfCamera); } }
        @Override public void onOutputBufferAvailable(MediaCodec c, int i, MediaCodec.BufferInfo b) {
            if (c != coder) return;
            boolean whole = (b.flags & MediaCodec.BUFFER_FLAG_KEY_FRAME) != 0;
            byte[] p = null;
            ByteBuffer from = c.getOutputBuffer(i);
            if (from != null && b.size > 0) {
                from.position(b.offset).limit(b.offset + b.size);
                if ((b.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) != 0) { head = new byte[b.size]; from.get(head); }
                else if (pace.may(whole)) p = Pace.pack(whole, head, from);
            }
            c.releaseOutputBuffer(i, false);
            Bundle change = new Bundle();
            int rate = pace.change();
            if (rate > 0) change.putInt(MediaCodec.PARAMETER_KEY_VIDEO_BITRATE, rate);
            if (pace.wants()) change.putInt(MediaCodec.PARAMETER_KEY_REQUEST_SYNC_FRAME, 0);
            if (!change.isEmpty()) c.setParameters(change);
            Wire w = wire;
            if (p != null && w != null && !over) try { float old = (System.nanoTime() / 1000 - b.presentationTimeUs) / 1e3f; if (old > 0 && old < 5000) made += (old - made) * .1f; sent.add(SystemClock.uptimeMillis()); w.send(PICTURE, p); } catch (Exception e) { gone(e); }
        }
    }

    /** The laptop lost its thread and needs a picture that stands alone. */
    private void whole() {
        camera.post(() -> { if (coder != null && pace.wants()) { Bundle b = new Bundle(); b.putInt(MediaCodec.PARAMETER_KEY_REQUEST_SYNC_FRAME, 0); coder.setParameters(b); } });
    }

    private void closeCamera() {
        turnOfCamera++;
        CameraDevice d = open;
        MediaCodec c = coder;
        open = null;
        coder = null;
        if (d != null) d.close();
        if (c != null) { try { c.stop(); } catch (IllegalStateException e) { /* it had failed */ } c.release(); }
        if (into != null) into.release();
        into = null;
    }

    // the end

    private interface Work { void go() throws Exception; }
    private void thread(String name, Work w) { new Thread(() -> { try { w.go(); } catch (Exception e) { gone(e); } }, name).start(); }
    private void gone(Exception e) { if (!over) { Log.w("Webcam", "line", e); end("The laptop is out of reach, so the camera is off."); } }

    private void end(String why) {
        ui.post(() -> {
            if (on != this) return;
            over = true;
            on = null;
            if (level != null) level.disable();
            Wire w = wire;
            if (w != null) {
                new Thread(() -> { try { w.send("{\"t\":\"over\"}"); } catch (Exception e) { /* it is gone */ } }).start();
                ui.postDelayed(() -> new Thread(w::close).start(), 400);   // also when that word is stuck behind a picture
            }
            if (camera != null) camera.post(() -> { closeCamera(); hands.quitSafely(); });
            if (awake != null && awake.isHeld()) awake.release();
            if (quick != null && quick.isHeld()) quick.release();
            say(why);
            if (face == null) android.widget.Toast.makeText(getApplicationContext(), why, android.widget.Toast.LENGTH_LONG).show();
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf();
        });
    }

    @Override public void onDestroy() { super.onDestroy(); if (on == this) end("The webcam is off."); }
}
