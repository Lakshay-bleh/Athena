package in.grabthrow.helper;

import android.content.Context;
import android.content.SharedPreferences;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** All laptops this phone is connected with. The one in {@link Door} is the one it works with now; the others keep their keys here, and a tap brings one back. */
final class Laptops {
    record One(String id, String key, int port, String name, String host) {
        static One of(JSONObject j) throws JSONException { return new One(j.optString("id"), j.getString("key"), j.getInt("port"), j.optString("name"), j.optString("host")); }

        JSONObject json() throws JSONException { return new JSONObject().put("id", id).put("key", key).put("port", port).put("name", name).put("host", host); }

        /** What it calls itself. */
        String called() {
            String s = name.replaceFirst("\\.local$", "");
            return s.isBlank() ? "Your laptop" : s;
        }
    }

    private static SharedPreferences door(Context c) { return c.getSharedPreferences("door", Context.MODE_PRIVATE); }

    private static SharedPreferences notes(Context c) { return c.getSharedPreferences("laptops", Context.MODE_PRIVATE); }

    /** The one in use as it stands now, first in the list. It may come from before there was a list, or from a throw. */
    static List<One> joined(List<One> kept, One now) {
        List<One> l = new ArrayList<>(kept);
        if (now == null) return l;
        String id = now.id;
        for (One o : kept) if (o.key.equals(now.key) && id.isEmpty()) id = o.id;
        String is = id;
        l.removeIf(o -> o.key.equals(now.key) || !is.isEmpty() && o.id.equals(is));
        l.add(0, new One(is, now.key, now.port, now.name, now.host));
        return l;
    }

    static synchronized List<One> all(Context c) {
        List<One> l = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(notes(c).getString("all", "[]"));
            for (int i = 0; i < a.length(); i++) l.add(One.of(a.getJSONObject(i)));
        } catch (JSONException e) {
            android.util.Log.w(Catch.TAG, "laptops", e);
        }
        List<One> now = joined(l, now(c, ""));
        if (!now.equals(l)) save(c, now);
        return now;
    }

    private static One now(Context c, String id) {
        SharedPreferences n = door(c);
        return Door.known(c) ? new One(id, n.getString("key", ""), n.getInt("port", 0), n.getString("name", ""), n.getString("host", "")) : null;
    }

    private static void save(Context c, List<One> l) {
        JSONArray a = new JSONArray();
        try {
            for (One o : l) a.put(o.json());
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        notes(c).edit().putString("all", a.toString()).apply();
    }

    /** A laptop was just connected, and is the one in use from now on. The one before stays in the list. */
    static synchronized void learn(Context c, JSONObject said, String host) {
        List<One> l = all(c);
        Door.learn(c, said, host);
        save(c, joined(l, now(c, said.optString("id"))));
    }

    static synchronized void use(Context c, One o) {
        all(c);   // the one in use is kept first
        door(c).edit().putString("key", o.key).putInt("port", o.port).putString("name", o.name).putString("host", o.host).apply();
    }

    static synchronized void forget(Context c, One o) {
        List<One> l = all(c);
        boolean used = Door.key(c).equals(o.key);
        l.removeIf(x -> x.key.equals(o.key));
        save(c, l);
        if (!used) return;
        if (l.isEmpty()) {
            door(c).edit().clear().apply();
            if (Friends.all(c).isEmpty()) Near.hide();
        } else use(c, l.get(0));
    }

    /** The keys of those that are not in use now. */
    static List<byte[]> others(Context c) {
        List<byte[]> l = new ArrayList<>();
        String now = Door.key(c);
        for (One o : all(c)) if (!o.key.equals(now)) l.add(Door.bytes(o.key));
        return l;
    }
}
