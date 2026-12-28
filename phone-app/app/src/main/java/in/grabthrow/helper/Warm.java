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
    private Warm(Context c) {
        hand = HandLandmarker.createFromOptions(c, HandLandmarker.HandLandmarkerOptions.builder().setBaseOptions(BaseOptions.builder().setModelAssetPath("hand_landmarker.task").build())
            .setRunningMode(RunningMode.VIDEO).setNumHands(1).setMinHandDetectionConfidence(.4f).setMinHandPresenceConfidence(.4f).setMinTrackingConfidence(.4f).build());
        face = FaceDetector.createFromOptions(c, FaceDetector.FaceDetectorOptions.builder().setBaseOptions(BaseOptions.builder().setModelAssetPath("face.tflite").build()).setRunningMode(RunningMode.VIDEO).build());
    }
    /** Starts loading without waiting. */
    static void up(Context c) { Context a = c.getApplicationContext(); new Thread(() -> { try { load(a); later(); } catch (Exception e) { android.util.Log.w(Catch.TAG, "warm", e); } }).start(); }
    static synchronized Warm get(Context c) { users++; return load(c.getApplicationContext()); }
    static synchronized void rest() { users = Math.max(0, users - 1); later(); }
    private static synchronized Warm load(Context c) { if (now == null) now = new Warm(c); return now; }
    private static void later() { ui.removeCallbacksAndMessages(null); ui.postDelayed(() -> new Thread(Warm::free).start(), STAY); }
    private static synchronized void free() { if (users > 0 || now == null) return; now.hand.close(); now.face.close(); now = null; }
}
