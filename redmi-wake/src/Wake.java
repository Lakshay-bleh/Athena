package in.grabthrow.wake;
import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.WindowManager;
/** Turns the screen on for a while. Only the connected computer can start it. */
public class Wake extends Activity {
    private final Handler h = new Handler(Looper.getMainLooper());
    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        WindowManager.LayoutParams p = getWindow().getAttributes(); p.screenBrightness = 0.01f; getWindow().setAttributes(p);
        Keep.plan(this); arm(getIntent());
    }
    @Override protected void onNewIntent(Intent i) { super.onNewIntent(i); arm(i); }
    private void arm(Intent i) { h.removeCallbacksAndMessages(null); h.postDelayed(this::finish, 1000L * Math.max(1, Math.min(14400, i.getIntExtra("secs", 15)))); }
    @Override protected void onDestroy() { h.removeCallbacksAndMessages(null); super.onDestroy(); }
}
