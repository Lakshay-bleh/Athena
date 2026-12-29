package in.grabthrow.helper;

import android.app.Activity;
import android.app.PictureInPictureParams;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.net.LocalServerSocket;
import android.net.LocalSocket;
import android.net.Uri;
import android.os.Bundle;
import android.util.Rational;
import android.view.*;
import android.widget.*;
import java.io.DataInputStream;
import java.io.IOException;

/** A call that runs on the laptop, here: its window is the picture, a tap there is a tap in it. The sound goes its own way, see Bridge. Closing this gives the call back to the laptop. */
public class Talk extends Activity {
    private static final int SHELL = 2000;   // Wireless debugging; no app on this phone can pretend to be it
    private ImageView picture; private TextView say; private LocalServerSocket door; private volatile LocalSocket line; private volatile boolean over; private boolean came;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b); getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); float d = getResources().getDisplayMetrics().density;
        LinearLayout all = new LinearLayout(this); all.setOrientation(LinearLayout.VERTICAL); all.setBackgroundColor(Color.BLACK);
        say = new TextView(this); say.setTextColor(Color.WHITE); say.setTextSize(16); say.setGravity(Gravity.CENTER); say.setPadding((int) (20 * d), (int) (14 * d), (int) (20 * d), (int) (14 * d)); say.setText("Bringing the call here\u2026");
        picture = new ImageView(this); picture.setScaleType(ImageView.ScaleType.FIT_CENTER); picture.setOnTouchListener((v, e) -> { if (e.getAction() == MotionEvent.ACTION_UP) { v.performClick(); tap(e.getX(), e.getY()); } return true; });
        all.addView(say, -1, -2); all.addView(picture, new LinearLayout.LayoutParams(-1, 0, 1)); all.setOnApplyWindowInsetsListener((v, i) -> { all.setPadding(0, i.getSystemWindowInsetTop(), 0, i.getSystemWindowInsetBottom()); return i; }); setContentView(all);
        new Thread(this::listen).start();
        picture.postDelayed(() -> { if (!came) end("The call stays on the laptop."); }, 25000);
    }

    private void listen() {
        try {
            door = new LocalServerSocket("athena-call");
            while (!over) {
                LocalSocket s = door.accept();
                if (s.getPeerCredentials().getUid() != SHELL && s.getPeerCredentials().getUid() != 0) { s.close(); continue; }
                line = s; read(s); return;
            }
        } catch (IOException e) { runOnUiThread(() -> end("The call goes on at the laptop.")); }
    }

    /** One letter, how long, then that much: a picture, or that the call is over. Every picture is answered, so none waits on the way. */
    private void read(LocalSocket s) throws IOException {
        tell("hello"); DataInputStream in = new DataInputStream(s.getInputStream());
        while (true) {
            int what = in.readUnsignedByte(), long_ = in.readInt();
            if (long_ < 0 || long_ > 8_000_000) throw new IOException("not the laptop");
            byte[] all = new byte[long_]; in.readFully(all);
            if (what == 'E') { runOnUiThread(() -> end("The call is over.")); return; }
            if (what == 'S') runOnUiThread(() -> { came = true; say.setText("Close this and the call goes on at the laptop"); });
            if (what == 'J') { Bitmap p = BitmapFactory.decodeByteArray(all, 0, long_); if (p != null) runOnUiThread(() -> picture.setImageBitmap(p)); }
            tell("ok");
        }
    }

    private synchronized void tell(String what) { try { line.getOutputStream().write((what + "\n").getBytes()); } catch (IOException | NullPointerException e) { /* it is gone; reading notices */ } }

    private void tap(float x, float y) {
        if (picture.getDrawable() == null || isInPictureInPictureMode()) return;
        float w = picture.getDrawable().getIntrinsicWidth(), h = picture.getDrawable().getIntrinsicHeight(), k = Math.min(picture.getWidth() / w, picture.getHeight() / h);
        float a = (x - (picture.getWidth() - w * k) / 2) / (w * k), b = (y - (picture.getHeight() - h * k) / 2) / (h * k);
        if (a >= 0 && a <= 1 && b >= 0 && b <= 1) new Thread(() -> tell(String.format(java.util.Locale.ROOT, "tap %.4f %.4f", a, b))).start();
    }

    private void end(String why) { if (over) return; over = true; Toast.makeText(getApplicationContext(), why, Toast.LENGTH_LONG).show(); finishAndRemoveTask(); }

    /** Going to another app makes the call small instead of leaving it. */
    @Override protected void onUserLeaveHint() { if (came && !over) try { enterPictureInPictureMode(new PictureInPictureParams.Builder().setAspectRatio(new Rational(4, 3)).build()); } catch (RuntimeException e) { /* switched off for this app */ } }
    @Override public void onPictureInPictureModeChanged(boolean small, android.content.res.Configuration c) { super.onPictureInPictureModeChanged(small, c); say.setVisibility(small ? View.GONE : View.VISIBLE); if (!small && !hasWindowFocus() && getWindow().getDecorView().getWindowVisibility() != View.VISIBLE) finishAndRemoveTask(); }
    @Override protected void onDestroy() { over = true; super.onDestroy(); try { if (door != null) door.close(); LocalSocket s = line; if (s != null) { s.shutdownInput(); s.shutdownOutput(); s.close(); } } catch (IOException e) { /* closed */ } }
}
