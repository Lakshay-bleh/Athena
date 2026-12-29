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
    static final class One {
        String id = "", name = "", host = "", key = "";
        int port;

        byte[] key() { return Door.bytes(key); }
    }

    private static SharedPreferences notes(Context c) { return c.getSharedPreferences("friends", Context.MODE_PRIVATE); }

    static synchronized List<One> all(Context c) {
        List<One> l = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(notes(c).getString("all", "[]"));
            for (int i = 0; i < a.length(); i++) {
                JSONObject j = a.getJSONObject(i);
                One f = new One();
                f.id = j.getString("id");
                f.name = j.getString("name");
                f.host = j.getString("host");
                f.port = j.getInt("port");
                f.key = j.getString("key");
                l.add(f);
            }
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
        if (l.isEmpty()) Near.hide();
    }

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
            for (One f : l) a.put(new JSONObject().put("id", f.id).put("name", f.name).put("host", f.host).put("port", f.port).put("key", f.key));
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

    /** Where other phones on this Wi-Fi, or on this phone's hotspot, reach it. */
    static List<String> addresses() {
        List<String> l = new ArrayList<>();
        try {
            for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!n.isUp() || n.isLoopback() || n.getName().matches("(rmnet|ccmni|tun|ppp|v4-|dummy).*")) continue;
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
        Socket s = new Socket();
        try {
            s.connect(new InetSocketAddress(host, port), patience);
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
        String gone = f.name + " didn't answer. Athena must be switched on there, and both phones on the same Wi-Fi.";
        for (int turn = 0; turn < 2; turn++) {
            String host = f.host;
            int port = f.port;
            if (turn == 1) {
                Object[] found = Near.find(c, f.id, 3500);
                if (found == null) return gone;
                host = (String) found[0];
                port = (int) found[1];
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
                if (turn == 1) return f.name + " doesn't know this phone any more. Pair them again.";   // on the first try it may be another phone that got its address
            } catch (Exception e) {
                android.util.Log.w(Catch.TAG, "call " + e.getClass().getSimpleName());
                if (turn == 1) return gone;
            }
        }
        return gone;
    }
}
