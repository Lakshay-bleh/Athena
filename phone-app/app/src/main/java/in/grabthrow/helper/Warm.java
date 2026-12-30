package in.grabthrow.helper;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import com.google.mediapipe.tasks.core.BaseOptions;
import com.google.mediapipe.tasks.vision.core.RunningMode;
import com.google.mediapipe.tasks.vision.facedetector.FaceDetector;
import com.google.mediapipe.tasks.vision.handlandmarker.HandLandmarker;

/** The hand and face finders take a moment to load. Loading starts the instant the laptop calls, and they stay for a few minutes, so the next throw starts at once. */
final class Warm {
    private static final long STAY = 5 * 60_000; private static Warm now; private static int users; private static final Handler ui = new Handler(Looper.getMainLooper());
    final HandLandmarker hand; final FaceDetector face;
    /** Follows two hands, for a fist bump. It costs more, so it is only there while something is held here, and looks now and then until there is a second hand. */
    private volatile HandLandmarker both; private boolean loading;
    HandLandmarker both() { return both; }
    synchronized void pair(Context c) {
        if (both != null || loading) return; loading = true; Context a = c.getApplicationContext();
        new Thread(() -> { try { HandLandmarker two = finder(a, 2); synchronized (Warm.class) { if (now == this) both = two; else two.close(); } } catch (Exception e) { android.util.Log.w(Catch.TAG, "two hands", e); } synchronized (this) { loading = false; } }, "two hands").start();
    }
    private static HandLandmarker finder(Context c, int hands) {
        return HandLandmarker.createFromOptions(c, HandLandmarker.HandLandmarkerOptions.builder().setBaseOptions(BaseOptions.builder().setModelAssetPath("hand_landmarker.task").build())
            .setRunningMode(RunningMode.VIDEO).setNumHands(hands).setMinHandDetectionConfidence(.4f).setMinHandPresenceConfidence(.4f).setMinTrackingConfidence(.4f).build());
    }
    private Warm(Context c) {
        hand = finder(c, 1);
        face = FaceDetector.createFromOptions(c, FaceDetector.FaceDetectorOptions.builder().setBaseOptions(BaseOptions.builder().setModelAssetPath("face.tflite").build()).setRunningMode(RunningMode.VIDEO).build());
    }
    /** Starts loading without waiting. */
    static void up(Context c) { Context a = c.getApplicationContext(); new Thread(() -> { try { load(a); later(); } catch (Exception e) { android.util.Log.w(Catch.TAG, "warm", e); } }).start(); }
    static synchronized Warm get(Context c) { users++; return load(c.getApplicationContext()); }
    static synchronized void rest() { users = Math.max(0, users - 1); later(); }
    private static synchronized Warm load(Context c) { if (now == null) now = new Warm(c); return now; }
    private static void later() { ui.removeCallbacksAndMessages(null); ui.postDelayed(() -> new Thread(Warm::free).start(), STAY); }
    private static synchronized void free() { if (users > 0 || now == null) return; now.hand.close(); if (now.both != null) now.both.close(); now.face.close(); now = null; }
}
