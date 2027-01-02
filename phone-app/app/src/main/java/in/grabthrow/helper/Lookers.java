package in.grabthrow.helper;

import android.content.Context;
import android.content.SharedPreferences;
import java.util.LinkedHashMap;
import java.util.Map;
import org.json.JSONException;
import org.json.JSONObject;

/** Who may see this phone's screen. Nobody, until somebody here said so, once for each device; the list on the page "Screens" takes it back. It goes by the key of the device, so one that was connected anew is asked about anew. */
final class Lookers {
    record One(String mark, String name, boolean touches) { }

    private static SharedPreferences notes(Context c) { return c.getSharedPreferences("lookers", Context.MODE_PRIVATE); }

    /** A number for the device that has this key, the same as on the laptop. It doesn't tell the key. */
    static String mark(byte[] key) {
        try {
            java.security.MessageDigest d = java.security.MessageDigest.getInstance("SHA-256");
            d.update("athena screen".getBytes("UTF-8"));
            return Friends.hex(d.digest(key)).substring(0, 16);
        } catch (Exception e) { throw new IllegalStateException(e); }
    }

    static synchronized Map<String, One> all(Context c) {
        Map<String, One> m = new LinkedHashMap<>();
        for (Map.Entry<String, ?> e : notes(c).getAll().entrySet()) try {
            JSONObject j = new JSONObject(String.valueOf(e.getValue()));
            m.put(e.getKey(), new One(e.getKey(), j.optString("name"), j.optBoolean("touch")));
        } catch (JSONException x) { /* not one of them */ }
        return m;
    }

    static boolean may(Context c, String mark) { return all(c).containsKey(mark); }

    static boolean touches(Context c, String mark) {
        One o = all(c).get(mark);
        return o != null && o.touches;
    }

    static synchronized void let(Context c, String mark, String name, boolean touches) {
        try { notes(c).edit().putString(mark, new JSONObject().put("name", name).put("touch", touches).toString()).apply(); }
        catch (JSONException e) { throw new IllegalStateException(e); }
    }

    static synchronized void take(Context c, String mark) { notes(c).edit().remove(mark).apply(); }
}
