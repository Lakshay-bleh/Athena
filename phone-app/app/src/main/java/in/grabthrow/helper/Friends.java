package in.grabthrow.helper;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.Build;
import android.provider.Settings;
import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.NetworkInterface;
import java.net.Socket;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** The other phones this one was paired with. Each has its own key, which never leaves the two of them. */
final class Friends {
    static final long GUEST = 3_600_000;

    static final class One {
        String id = "", name = "", host = "", key = "";
        int port;
        /** What comes from this one opens without a question. Only you can say so. */
        boolean free;
        /** A TV with Athena open. It only catches, and without a hand. */
        boolean tv;
        /** A guest: from when until when, in ms. 0: stays. */
        long since, until;

        byte[] key() { return Door.bytes(key); }

        void guest(long now) {
            since = now;
            until = now == 0 ? 0 : now + GUEST;
        }

        /** The hour is over. Setting the clock back doesn't make it longer. */
        boolean over(long now) { return until > 0 && (now >= until || now < since - 60_000); }

        static One of(JSONObject j) throws JSONException {
            One f = new One();
            f.id = j.getString("id");
            f.name = j.getString("name");
            f.host = j.getString("host");
            f.port = j.getInt("port");
            f.key = j.getString("key");
            f.free = j.optBoolean("free");   // phones paired before this was asked start with a question
            f.tv = j.optBoolean("tv");
            f.since = j.optLong("since");
            f.until = j.optLong("until");
            return f;
        }

        JSONObject json() throws JSONException {
            return new JSONObject().put("id", id).put("name", name).put("host", host).put("port", port).put("key", key).put("free", free).put("tv", tv).put("since", since).put("until", until);
        }
    }

    private static SharedPreferences notes(Context c) { return c.getSharedPreferences("friends", Context.MODE_PRIVATE); }

    static synchronized List<One> all(Context c) {
        List<One> l = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(notes(c).getString("all", "[]"));
            for (int i = 0; i < a.length(); i++) l.add(One.of(a.getJSONObject(i)));
            if (l.removeIf(f -> f.over(System.currentTimeMillis()))) save(c, l);   // the key of a guest goes with the guest
        } catch (JSONException e) {
            android.util.Log.w(Catch.TAG, "friends", e);
        }
        return l;
    }

    /** Pairing the same phone again replaces the old key. The newest comes first. */
    static synchronized void keep(Context c, One f) {
        List<One> l = all(c);
        l.removeIf(o -> o.id.equals(f.id));
        l.add(0, f);
        save(c, l);
    }

    static synchronized void forget(Context c, One f) {
        List<One> l = all(c);
        l.removeIf(o -> o.id.equals(f.id));
        save(c, l);
        if (l.isEmpty() && !Door.known(c)) Near.hide();   // the laptop looks for it too
    }

    static synchronized void change(Context c, One f, java.util.function.Consumer<One> how) {
        List<One> l = all(c);
        for (One o : l) if (o.id.equals(f.id) && o.key.equals(f.key)) how.accept(o);
        save(c, l);
    }

    /** Its key is thrown away, so it can't even call any more. The name stays, to be able to take it back. */
    static synchronized void block(Context c, One f) {
        forget(c, f);
        List<String[]> l = blocked(c);
        l.removeIf(b -> b[0].equals(f.id));
        l.add(new String[]{f.id, f.name});
        blocked(c, l);
    }

    static synchronized void unblock(Context c, String id) {
        List<String[]> l = blocked(c);
        l.removeIf(b -> b[0].equals(id));
        blocked(c, l);
    }

    /** {number, name} of each. */
    static synchronized List<String[]> blocked(Context c) {
        List<String[]> l = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(notes(c).getString("blocked", "[]"));
            for (int i = 0; i < a.length(); i++) l.add(new String[]{a.getJSONArray(i).getString(0), a.getJSONArray(i).getString(1)});
        } catch (JSONException e) {
            android.util.Log.w(Catch.TAG, "blocked", e);
        }
        return l;
    }

    private static void blocked(Context c, List<String[]> l) {
        JSONArray a = new JSONArray();
        for (String[] b : l) a.put(new JSONArray(java.util.Arrays.asList(b)));
        notes(c).edit().putString("blocked", a.toString()).apply();
    }

    static boolean isBlocked(Context c, String id) { return blocked(c).stream().anyMatch(b -> b[0].equals(id)); }

    /** It just spoke to this phone, so this is where it can be found now. A forgotten phone stays forgotten. */
    static synchronized void met(Context c, One f, String host, int port) {
        List<One> l = all(c);
        for (One o : l) if (o.id.equals(f.id) && o.key.equals(f.key)) {
            if (o.host.equals(host) && o.port == port) return;
            o.host = host;
            if (Invite.port(port)) o.port = port;
        }
        save(c, l);
    }

    private static void save(Context c, List<One> l) {
        JSONArray a = new JSONArray();
        try {
            for (One f : l) a.put(f.json());
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        notes(c).edit().putString("all", a.toString()).apply();
    }

    /** This phone's own number, made up once. It says nothing about the phone. */
    static synchronized String me(Context c) {
        String id = notes(c).getString("me", "");
        if (id.isEmpty()) {
            id = hex(fresh(8));
            notes(c).edit().putString("me", id).apply();
        }
        return id;
    }

    static String name(Context c) {
        String n = Settings.Global.getString(c.getContentResolver(), Settings.Global.DEVICE_NAME);
        return Invite.name(n == null || n.isEmpty() ? Build.MODEL : n);
    }

    static byte[] fresh(int n) {
        byte[] b = new byte[n];
        new SecureRandom().nextBytes(b);
        return b;
    }

    static String hex(byte[] b) {
        StringBuilder s = new StringBuilder();
        for (byte x : b) s.append(String.format("%02x", x));
        return s.toString();
    }

    /** Mobile data and tunnels: nobody near is in there. */
    static boolean far(String face) { return face.matches("(rmnet|ccmni|tun|ppp|v4-|dummy).*"); }

    /** Where other phones on this Wi-Fi, or on this phone's hotspot, reach it. */
    static List<String> addresses() {
        List<String> l = new ArrayList<>();
        try {
            for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!n.isUp() || n.isLoopback() || far(n.getName())) continue;
                for (InetAddress a : Collections.list(n.getInetAddresses())) if (a instanceof Inet4Address && Invite.address(a.getHostAddress())) l.add(seen(a.getHostAddress()));
            }
        } catch (IOException e) {
            android.util.Log.w(Catch.TAG, "addresses", e);
        }
        return l;
    }

    /** Two emulators only meet through the computer they run on. */
    static String seen(String host) {
        return BuildConfig.DEBUG && (host.equals("127.0.0.1") || host.equals("10.0.2.15")) ? "10.0.2.2" : host;
    }

    /** A private line to another phone's {@link Line}. Whether it really is that phone shows with its first answer. */
    static Wire dial(byte[] key, String host, int port, int patience) throws IOException {
        InetAddress a = InetAddress.getByName(host);
        Socket s = Around.socket(a);
        try {
            s.connect(new InetSocketAddress(a, port), patience);
            s.setSoTimeout(5000);
            s.setTcpNoDelay(true);
            DataInputStream in = new DataInputStream(new BufferedInputStream(s.getInputStream()));
            byte[] theirs = new byte[16], mine = fresh(16);
            in.readFully(theirs);
            s.getOutputStream().write(mine);
            return new Wire(Invite.mac(key, "athena line", theirs, mine), s, in, 0);
        } catch (IOException e) {
            s.close();
            throw e;
        }
    }

    interface Talk { void with(Wire w) throws Exception; }

    /** Reaches this phone where it was last, else looks for it on the Wi-Fi. Returns null, or what went wrong for a person. */
    static String call(Context c, One f, Talk talk) {
        String gone = f.name + " didn't answer. Switch Athena on there, on the same Wi-Fi.";
        for (int turn = 0; turn < 2; turn++) {
            String host = f.host;
            int port = f.port;
            boolean sure = turn == 1;
            if (turn == 1) {
                Object[] found = Near.find(c, f.id, 3500);
                if (found == null) {   // some networks, and older phones on a hotspot, let nobody announce himself
                    sure = false;
                    host = Around.friend(c, port);
                    if (host == null) return gone;
                } else {
                    host = (String) found[0];
                    port = (int) found[1];
                }
            }
            Wire w;
            try {
                w = dial(f.key(), host, port, 1500);
            } catch (IOException e) {
                android.util.Log.i(Catch.TAG, "dial " + e.getClass().getSimpleName());
                continue;
            }
            try (w) {
                talk.with(w);
                met(c, f, host, port);
                return null;
            } catch (java.io.EOFException | java.net.SocketException e) {
                if (sure) return f.name + " doesn't know this phone any more. Pair them again.";   // on the first try it may be another phone that got its address
            } catch (Exception e) {
                android.util.Log.w(Catch.TAG, "call " + e.getClass().getSimpleName());
                if (turn == 1) return gone;
            }
        }
        return gone;
    }
}
