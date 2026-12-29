package in.grabthrow.helper;
import android.app.PendingIntent;
import android.content.Intent;
import android.os.Build;
import android.service.quicksettings.TileService;

/** "Capture a page" among the quick settings. */
public class Tile extends TileService {
    @Override public void onStartListening() { var t = getQsTile(); if (t != null) { t.setState(android.service.quicksettings.Tile.STATE_INACTIVE); t.updateTile(); } }
    @SuppressWarnings("deprecation") @Override public void onClick() {
        Intent i = new Intent(this, Capture.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        if (Build.VERSION.SDK_INT >= 34) startActivityAndCollapse(PendingIntent.getActivity(this, 0, i, PendingIntent.FLAG_IMMUTABLE)); else startActivityAndCollapse(i);
    }
}
