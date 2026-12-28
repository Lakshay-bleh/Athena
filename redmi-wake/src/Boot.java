package in.grabthrow.wake;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
/** Starts the wireless debugging keeper after a restart or an app update. */
public class Boot extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) { Keep.plan(c); }
}
