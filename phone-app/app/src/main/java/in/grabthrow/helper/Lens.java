package in.grabthrow.helper;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.*;
import java.util.ArrayList;
import java.util.List;

/** "Use as webcam": says what happens, and has the buttons. The camera itself is {@link Webcam} and goes on when this is closed. */
public class Lens extends Activity implements Webcam.Face {
    private TextView says;
    private Button side, mute, stop;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        int d = Math.round(getResources().getDisplayMetrics().density);
        LinearLayout all = new LinearLayout(this);
        all.setOrientation(LinearLayout.VERTICAL);
        all.setGravity(Gravity.CENTER);
        all.setBackgroundColor(getColor(R.color.paper));
        all.setPadding(24 * d, 24 * d, 24 * d, 24 * d);
        ImageView picture = new ImageView(this);
        picture.setImageResource(R.drawable.camera);
        all.addView(picture, 190 * d, 170 * d);
        says = new TextView(this);
        says.setTextSize(22);
        says.setTypeface(getResources().getFont(R.font.patrick_hand));
        says.setTextColor(getColor(R.color.ink));
        says.setGravity(Gravity.CENTER);
        says.setPadding(0, 16 * d, 0, 20 * d);
        says.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        all.addView(says);
        side = button(all, v -> { Webcam.turnAround(); names(); });
        mute = button(all, v -> { startService(new Intent(this, Webcam.class).setAction(Webcam.MUTE)); });
        stop = button(all, v -> { if (Webcam.running()) Webcam.stop(); else begin(true); });
        ScrollView whole = new ScrollView(this);
        whole.setFillViewport(true);
        whole.addView(all);
        whole.setBackgroundColor(getColor(R.color.paper));
        whole.setOnApplyWindowInsetsListener((v, i) -> { v.setPadding(i.getSystemWindowInsetLeft(), i.getSystemWindowInsetTop(), i.getSystemWindowInsetRight(), i.getSystemWindowInsetBottom()); return i; });
        setContentView(whole);
        if (!Webcam.running()) { now("One moment…", false); if (b == null) begin(true); }
    }

    @Override protected void onResume() { super.onResume(); if (Webcam.running()) Webcam.show(this); }
    @Override protected void onDestroy() { super.onDestroy(); Webcam.show(null); }

    private void begin(boolean ask) {
        if (!Door.known(this)) { now("Scan your laptop's code in Athena first.", false); return; }
        List<String> want = new ArrayList<>();
        for (String p : new String[]{Manifest.permission.CAMERA, Manifest.permission.RECORD_AUDIO, Build.VERSION.SDK_INT >= 33 ? Manifest.permission.POST_NOTIFICATIONS : Manifest.permission.CAMERA})
            if (checkSelfPermission(p) != PackageManager.PERMISSION_GRANTED && !want.contains(p)) want.add(p);
        if (ask && !want.isEmpty()) { requestPermissions(want.toArray(new String[0]), 1); return; }
        if (!Webcam.may(this)) {   // refused before, so Android asks no more
            now("Athena needs the camera for this. Allow it under Permissions, then try again.", false);
            if (!shouldShowRequestPermissionRationale(Manifest.permission.CAMERA)) startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
            return;
        }
        try { Webcam.start(this); Webcam.show(this); }
        catch (RuntimeException e) { now("Android didn't let the camera start. Try again.", false); }
    }

    @Override public void onRequestPermissionsResult(int which, String[] names, int[] said) { super.onRequestPermissionsResult(which, names, said); if (names.length > 0) begin(false); }

    @Override public void now(String words, boolean running) {
        if (!words.isEmpty()) says.setText(words);
        side.setVisibility(running ? View.VISIBLE : View.GONE);
        mute.setVisibility(running ? View.VISIBLE : View.GONE);
        stop.setText(running ? "Stop" : "Start again");
        names();
    }

    private void names() {
        side.setText(Webcam.front ? "Use the back camera" : "Use the front camera");
        mute.setText(Webcam.muted ? "Microphone on" : "Microphone off");
    }

    private Button button(LinearLayout all, View.OnClickListener go) {
        Button b = new Button(this);
        b.setAllCaps(false);
        b.setTextSize(18);
        b.setOnClickListener(go);
        all.addView(b, new LinearLayout.LayoutParams(-1, -2));
        return b;
    }
}
