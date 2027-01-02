package in.grabthrow.helper;

import android.media.MediaCodec;
import android.media.MediaFormat;
import android.os.SystemClock;
import android.util.Log;
import android.view.Surface;
import java.nio.ByteBuffer;
import java.util.concurrent.ConcurrentHashMap;

/** H.264 on its way to this screen. What the decoder has ready is shown at once; nothing waits for its turn. */
final class Decoder {
    interface Size { void is(int wide, int high); }

    private final Surface to;
    private final Size size;
    private final ConcurrentHashMap<Long, Long> came = new ConcurrentHashMap<>();
    private MediaCodec coder;
    private boolean lost = true;
    private long number;
    private volatile int shown;
    private volatile float took;   // milliseconds from a picture's arrival until it is on the screen

    Decoder(Surface to, Size size) { this.to = to; this.size = size; }

    int shown() { return shown; }
    int took() { return Math.round(took); }

    /** One picture. False when one that stands alone is needed first. */
    boolean show(boolean whole, byte[] from, int at, int long_) {
        if (lost && !whole) return false;
        try {
            if (coder == null) open();
            int i = coder.dequeueInputBuffer(40_000);
            ByteBuffer b = i < 0 ? null : coder.getInputBuffer(i);
            if (b == null || b.capacity() < long_) {   // too slow for this one, and the next builds on it
                if (i >= 0) coder.queueInputBuffer(i, 0, 0, 0, 0);
                lost = true;
                return false;
            }
            b.put(from, at, long_);
            long n = ++number;
            if (came.size() > 60) came.clear();
            came.put(n, SystemClock.uptimeMillis());
            coder.queueInputBuffer(i, 0, long_, n, 0);
            lost = false;
            return true;
        } catch (RuntimeException | java.io.IOException e) {
            Log.w(Catch.TAG, "decoder", e);
            close();
            return false;
        }
    }

    private void open() throws java.io.IOException {
        MediaFormat f = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, 1920, 1200);   // it finds the real size in the pictures
        f.setInteger(MediaFormat.KEY_MAX_INPUT_SIZE, 1 << 21);
        f.setInteger(MediaFormat.KEY_PRIORITY, 0);
        f.setInteger(MediaFormat.KEY_OPERATING_RATE, 120);
        if (android.os.Build.VERSION.SDK_INT >= 30) f.setInteger(MediaFormat.KEY_LOW_LATENCY, 1);
        MediaCodec c = MediaCodec.createDecoderByType(MediaFormat.MIMETYPE_VIDEO_AVC);
        try {
            c.configure(f, to, null, 0);
            c.start();
        } catch (RuntimeException e) {
            c.release();
            throw e;
        }
        coder = c;
        new Thread(() -> out(c), "decoder").start();
    }

    private void out(MediaCodec c) {
        MediaCodec.BufferInfo about = new MediaCodec.BufferInfo();
        try {
            while (true) {
                int i = c.dequeueOutputBuffer(about, 100_000);
                if (i == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    MediaFormat f = c.getOutputFormat();
                    boolean cut = f.containsKey("crop-right") && f.containsKey("crop-bottom");   // the picture can be smaller than what the decoder keeps
                    size.is(cut ? f.getInteger("crop-right") - f.getInteger("crop-left") + 1 : f.getInteger(MediaFormat.KEY_WIDTH), cut ? f.getInteger("crop-bottom") - f.getInteger("crop-top") + 1 : f.getInteger(MediaFormat.KEY_HEIGHT));
                }
                if (i < 0) continue;
                c.releaseOutputBuffer(i, about.size > 0);
                Long at = came.remove(about.presentationTimeUs);
                if (at == null) continue;
                shown++;
                took += (SystemClock.uptimeMillis() - at - took) * .1f;
            }
        } catch (IllegalStateException e) { /* it was closed */ }
    }

    /** Only from the thread that shows. */
    void close() {
        MediaCodec c = coder;
        coder = null;
        lost = true;
        came.clear();
        if (c == null) return;
        try { c.stop(); } catch (IllegalStateException e) { /* it had failed */ }
        c.release();
    }
}
