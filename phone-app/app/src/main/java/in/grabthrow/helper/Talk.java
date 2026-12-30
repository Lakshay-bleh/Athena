package in.grabthrow.helper;

import android.Manifest;
import android.app.Activity;
import android.app.PictureInPictureParams;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.util.Rational;
import android.view.*;
import android.widget.*;

/** A call that runs on the laptop, here: its window is the picture, a tap there is a tap in it. The sound is {@link Voice}. Closing this gives the call back to the laptop. */
public class Talk extends Activity implements Voice.Face {
    private ImageView picture; private TextView say; private boolean came, over;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b); getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); float d = getResources().getDisplayMetrics().density;
        LinearLayout all = new LinearLayout(this); all.setOrientation(LinearLayout.VERTICAL); all.setBackgroundColor(Color.BLACK);
        say = new TextView(this); say.setTextColor(Color.WHITE); say.setTextSize(16); say.setGravity(Gravity.CENTER); say.setPadding((int) (20 * d), (int) (14 * d), (int) (20 * d), (int) (14 * d)); say.setText("Bringing the call here\u2026");
        picture = new ImageView(this); picture.setScaleType(ImageView.ScaleType.FIT_CENTER); picture.setOnTouchListener((v, e) -> { if (e.getAction() == MotionEvent.ACTION_UP) { v.performClick(); tap(e.getX(), e.getY()); } return true; });
        all.addView(say, -1, -2); all.addView(picture, new LinearLayout.LayoutParams(-1, 0, 1)); all.setOnApplyWindowInsetsListener((v, i) -> { all.setPadding(0, i.getSystemWindowInsetTop(), 0, i.getSystemWindowInsetBottom()); return i; }); setContentView(all);
        Voice.show(this); if (Voice.running()) return;
        if (getIntent().getData() == null) { over("The call is on the laptop."); return; }
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) go(); else requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 1);
    }

    private void go() { try { startForegroundService(new Intent(this, Voice.class).setData(getIntent().getData())); } catch (RuntimeException e) { over("The call stays on the laptop."); } }

    @Override public void onRequestPermissionsResult(int code, String[] what, int[] how) {
        if (how.length > 0 && how[0] == PackageManager.PERMISSION_GRANTED) { go(); return; }
        Uri u = getIntent().getData(); new Thread(() -> { try (Wire w = Voice.reach(u, () -> false)) { w.send("{\"t\":\"no\",\"why\":\"Athena may not use the phone's microphone.\"}"); } catch (Exception e) { /* the laptop notices by itself */ } }).start();
        over("Without the microphone the call stays on the laptop.");
    }

    private void tap(float x, float y) {
        if (picture.getDrawable() == null || isInPictureInPictureMode()) return;
        float w = picture.getDrawable().getIntrinsicWidth(), h = picture.getDrawable().getIntrinsicHeight(), k = Math.min(picture.getWidth() / w, picture.getHeight() / h);
        float a = (x - (picture.getWidth() - w * k) / 2) / (w * k), b = (y - (picture.getHeight() - h * k) / 2) / (h * k);
        if (a >= 0 && a <= 1 && b >= 0 && b <= 1) Voice.tap(a, b);
    }

    @Override public void started() { came = true; say.setText("Close this and the call goes on at the laptop"); }
    @Override public void picture(Bitmap p) { picture.setImageBitmap(p); }
    @Override public void over(String why) { if (over) return; over = true; Toast.makeText(getApplicationContext(), why, Toast.LENGTH_LONG).show(); finishAndRemoveTask(); }

    /** Going to another app makes the call small instead of leaving it. */
    @Override protected void onUserLeaveHint() { if (came && !over) try { enterPictureInPictureMode(new PictureInPictureParams.Builder().setAspectRatio(new Rational(4, 3)).build()); } catch (RuntimeException e) { /* switched off for this app: the call goes on, and its notification leads back here */ } }
    @Override public void onPictureInPictureModeChanged(boolean small, android.content.res.Configuration c) { super.onPictureInPictureModeChanged(small, c); say.setVisibility(small ? View.GONE : View.VISIBLE); if (!small) picture.postDelayed(() -> { if (!hasWindowFocus() && !over) finishAndRemoveTask(); }, 900); }   // the small picture was closed, not opened
    @Override protected void onDestroy() { super.onDestroy(); Voice.show(null); if (isFinishing()) Voice.give(); }
}
