package in.grabthrow.helper;
import android.content.*;
/** Test builds only: stands in for the message from the laptop. */
public class Look extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) { String[] a = i.getStringExtra("call").split(" "); Context g = Grabber.on != null ? Grabber.on : c;
        Warm.up(g); Grabber.look(g, () -> Catch.show(g, new Intent(g, Catch.class).putExtra("host", a[1]).putExtra("port", Integer.parseInt(a[2])).putExtra("key", a[3]).putExtra("keys", a.length > 4).putExtra("demo", i.getStringExtra("demo")).putExtras(i.hasExtra("dark") ? i : new Intent()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK))); }
}
