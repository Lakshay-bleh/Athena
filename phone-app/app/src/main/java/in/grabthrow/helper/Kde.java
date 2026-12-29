package in.grabthrow.helper;

import android.content.*;
import android.net.Uri;
import java.util.ArrayList;

/** What KDE Connect already does well stays its job. Athena only opens the right door of it. */
final class Kde {
    private static final String APP = "org.kde.kdeconnect_tp";

    static boolean here(Context c) {
        return c.getPackageManager().getLaunchIntentForPackage(APP) != null;
    }

    static void open(Context c) {
        Intent i = c.getPackageManager().getLaunchIntentForPackage(APP);
        c.startActivity(i != null ? i : new Intent(Intent.ACTION_VIEW, Uri.parse("market://details?id=" + APP)));
    }

    static void send(Context c, ArrayList<Uri> files) {
        boolean one = files.size() == 1;
        Intent i = new Intent(one ? Intent.ACTION_SEND : Intent.ACTION_SEND_MULTIPLE).setType("*/*");
        if (one) i.putExtra(Intent.EXTRA_STREAM, files.get(0));
        else i.putParcelableArrayListExtra(Intent.EXTRA_STREAM, files);

        // The permission to read them travels in the clip, not in the extra
        ClipData clip = ClipData.newRawUri(null, files.get(0));
        for (Uri u : files.subList(1, files.size())) clip.addItem(new ClipData.Item(u));
        i.setClipData(clip);
        go(c, i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
    }

    static void send(Context c, String words) {
        go(c, new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, words));
    }

    private static void go(Context c, Intent i) {
        c.startActivity(i.setPackage(APP));
    }
}
