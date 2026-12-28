package in.grabthrow.helper;
import android.app.Activity;
import android.app.NotificationManager;
import android.content.ComponentName;
import android.content.Intent;
import android.net.Uri;
import android.provider.Settings;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

public class Main extends Activity {
    @Override protected void onResume() {
        super.onResume();
        boolean a = getSystemService(NotificationManager.class).isNotificationListenerAccessGranted(new ComponentName(this, Opener.class));
        boolean b = Settings.canDrawOverlays(this);
        LinearLayout l = new LinearLayout(this); l.setOrientation(LinearLayout.VERTICAL); l.setPadding(60, 260, 60, 60);
        TextView t = new TextView(this); t.setTextSize(22); boolean cam = checkSelfPermission(android.Manifest.permission.CAMERA) == android.content.pm.PackageManager.PERMISSION_GRANTED;
        boolean own = Grabber.on != null; t.setText(a && b && cam && own ? "Ready. Press Win+G on the laptop, then grab on either screen." : "Turn on all four:"); l.addView(t);
        l.addView(step("1. Notification access", a, new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)));
        l.addView(step("2. Appear on top", b, new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:" + getPackageName()))));
        Button k = step("3. Camera, to see your hand", cam, null); k.setOnClickListener(v -> requestPermissions(new String[]{android.Manifest.permission.CAMERA}, 1)); l.addView(k);
        l.addView(step("4. Read this screen, to throw to the laptop", own, new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)));
        if (!own) { TextView h = new TextView(this); h.setTextSize(15); h.setPadding(0, 30, 0, 0); h.setText("For step 4: Installed apps, Grab and Throw, turn on. If it is greyed out: hold the app icon, tap the i, the three dots at the top, Allow restricted settings."); l.addView(h); }
        setContentView(l);
    }
    private Button step(String name, boolean on, Intent go) {
        Button b = new Button(this); b.setAllCaps(false); b.setTextSize(18); b.setText(name + (on ? "  - ON" : "  - tap to turn on")); b.setOnClickListener(v -> startActivity(go)); return b;
    }
}
