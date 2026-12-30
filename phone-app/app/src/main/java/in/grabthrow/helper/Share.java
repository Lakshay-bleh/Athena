package in.grabthrow.helper;

import android.app.Activity;
import android.content.*;
import android.content.pm.ShortcutInfo;
import android.content.pm.ShortcutManager;
import android.graphics.drawable.Icon;
import android.net.Uri;
import android.os.Bundle;
import android.util.Log;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;

/** "Send to" your laptop, in every app's share menu. It shows nothing of its own. */
public class Share extends Activity {
    private static final String LAPTOP = "in.grabthrow.helper.LAPTOP";

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        if (b == null) take(getIntent());
        finish();
    }

    private void take(Intent i) {
        if (!Door.known(this)) {
            Start.say(getApplicationContext(), "Scan the code of your laptop first");
            startActivity(Pairing.laptop(this));
            return;
        }
        List<Uri> files = files(i);
        CharSequence text = i.getCharSequenceExtra(Intent.EXTRA_TEXT);
        if (!files.isEmpty()) Posting.files(this, files);
        else if (text != null && !text.toString().isBlank()) Posting.words(getApplicationContext(), text.toString());
        else Start.say(getApplicationContext(), "There was nothing in it");
    }

    @SuppressWarnings("deprecation")
    private static List<Uri> files(Intent i) {
        List<Uri> all = new ArrayList<>();
        try {
            if (Intent.ACTION_SEND_MULTIPLE.equals(i.getAction())) {
                ArrayList<Uri> l = i.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
                if (l != null) all.addAll(l);
            } else if (i.getParcelableExtra(Intent.EXTRA_STREAM) instanceof Uri u) all.add(u);
        } catch (RuntimeException e) { Log.w(Catch.TAG, "share " + e.getClass().getSimpleName()); }   // some app's own kind of thing
        all.removeIf(u -> u == null);
        return all;
    }

    /** The laptop by its name, in the first row of the share menu. */
    static void offer(Context c) {
        ShortcutManager m = c.getSystemService(ShortcutManager.class);
        if (m == null) return;
        try {
            if (!Door.known(c)) { m.removeDynamicShortcuts(List.of("laptop")); return; }
            String name = "Send to " + Door.name(c);
            m.addDynamicShortcuts(List.of(new ShortcutInfo.Builder(c, "laptop").setShortLabel(name).setIcon(Icon.createWithResource(c, R.drawable.laptop)).setCategories(Set.of(LAPTOP)).setLongLived(true)
                .setIntent(new Intent(Intent.ACTION_MAIN).setClass(c, Main.class)).build()));
        } catch (RuntimeException e) { Log.w(Catch.TAG, "offer " + e.getClass().getSimpleName()); }   // it stays in the list under its own name
    }
}
