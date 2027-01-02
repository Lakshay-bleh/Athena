package in.grabthrow.helper;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;

/** Which camera looks for the hand. A phone that stands on the desk as the laptop's camera has its back to the screen, so there it is the one on the back. */
final class Eye {
    private Eye() { }

    private static SharedPreferences notes(Context c) { return c.getSharedPreferences("eye", Context.MODE_PRIVATE); }

    static boolean back(Context c) { return notes(c).getBoolean("back", stands(c)); }

    static void turn(Context c) { notes(c).edit().putBoolean("back", !back(c)).apply(); }

    /** The small helper that only the laptop's camera phone has. */
    private static boolean stands(Context c) {
        try {
            c.getPackageManager().getPackageInfo("in.grabthrow.wake", 0);
            return true;
        } catch (PackageManager.NameNotFoundException e) {
            return false;
        }
    }
}
