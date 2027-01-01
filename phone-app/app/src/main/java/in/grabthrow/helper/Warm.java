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
    /** hand looks for two hands, so the one that is held up can be told from one that rests. Where that takes long, this one follows a single hand in between, in less than half the time. */
    private volatile HandLandmarker one; private boolean loading;
    HandLandmarker one() { return one; }
    private volatile HandLandmarker strict;   // hardly ever imagines a hand, and is asked only about single close-ups
    HandLandmarker strict() { return strict; }
    synchronized void quick(Context c) {
        if (one != null || loading) return; loading = true; Context a = c.getApplicationContext();
        new Thread(() -> { try { HandLandmarker h = finder(a, 1); synchronized (Warm.class) { if (now == this) one = h; else h.close(); }
            HandLandmarker s = strictOne(a); synchronized (Warm.class) { if (now == this) strict = s; else s.close(); } } catch (Exception e) { android.util.Log.w(Catch.TAG, "one hand", e); } }, "one hand").start();
    }
    private static HandLandmarker finder(Context c, int hands) {
        return HandLandmarker.createFromOptions(c, HandLandmarker.HandLandmarkerOptions.builder().setBaseOptions(BaseOptions.builder().setModelAssetPath("hand_landmarker.task").build())
            .setRunningMode(RunningMode.VIDEO).setNumHands(hands).setMinHandDetectionConfidence(.4f).setMinHandPresenceConfidence(.4f).setMinTrackingConfidence(.4f).build());
    }
    private static HandLandmarker strictOne(Context c) {
        return HandLandmarker.createFromOptions(c, HandLandmarker.HandLandmarkerOptions.builder().setBaseOptions(BaseOptions.builder().setModelAssetPath("hand_landmarker.task").build())
            .setRunningMode(RunningMode.IMAGE).setNumHands(1).setMinHandDetectionConfidence(.5f).setMinHandPresenceConfidence(.5f).setMinTrackingConfidence(.5f).build());
    }
    private Warm(Context c) {
        hand = finder(c, 2);
        face = FaceDetector.createFromOptions(c, FaceDetector.FaceDetectorOptions.builder().setBaseOptions(BaseOptions.builder().setModelAssetPath("face.tflite").build()).setRunningMode(RunningMode.VIDEO).build());
    }
    /** Starts loading without waiting. */
    static void up(Context c) { Context a = c.getApplicationContext(); new Thread(() -> { try { load(a); later(); } catch (Exception e) { android.util.Log.w(Catch.TAG, "warm", e); } }).start(); }
    static synchronized Warm get(Context c) { users++; return load(c.getApplicationContext()); }
    static synchronized void rest() { users = Math.max(0, users - 1); later(); }
    private static synchronized Warm load(Context c) { if (now == null) now = new Warm(c); return now; }
    private static void later() { ui.removeCallbacksAndMessages(null); ui.postDelayed(() -> new Thread(Warm::free).start(), STAY); }
    private static synchronized void free() { if (users > 0 || now == null) return; now.hand.close(); if (now.one != null) now.one.close(); if (now.strict != null) now.strict.close(); now.face.close(); now = null; }
}
