package in.grabthrow.helper;

import android.content.Context;
import android.net.ConnectivityManager;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.util.AtomicFile;
import android.util.Log;
import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.UUID;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** A throw to a laptop that is asleep or away waits here and lands when it is back. It can be taken back, and is forgotten after a day. */
final class Later {
    private Later() { }

    private static final long DAY = 86_400_000, OFTEN = 30_000;
    private static final int MOST = 50;
    private static final class Main { static final Handler on = new Handler(Looper.getMainLooper()); }
    private static boolean busy;
    private static volatile String landing = "";

    /** Keeps what is on this screen. What can't wait stays, and the text says why the throw didn't work. */
    static void keep(Context c, String wrong) {
        Context all = c.getApplicationContext();
        if (Grabber.on == null) { Start.say(all, wrong); return; }
        Grabber.look(Grabber.on, () -> {
            Grabber.What w = Grabber.seen;
            if (w == null) { Start.say(all, wrong); return; }
            Grabber.guard(all, w);
            new Thread(() -> {
                boolean waits = false;
                try { waits = put(all, w); } catch (Thing.Stays e) { /* it isn't something that can move */ } catch (Exception e) { Log.w(Catch.TAG, "later", e); }
                if (Grabber.seen == w) Grabber.seen = null;
                Start.say(all, waits ? "Waiting for your laptop" : wrong);
                if (waits) go(all);
            }, "later").start();
        });
    }

    private static boolean put(Context c, Grabber.What w) throws Exception {
        if (w.search != null) w.search.join(4500);
        if (w.secret || w.paper || w.said.optBoolean("private") || w.said.optBoolean("call")) return false;
        JSONObject what = what(w);
        String send = Thing.of(what, Between.known(c, what.optString("app")), (title, who, at, lasts, music) -> "https://www.youtube.com/").optString("send");
        if (!send.equals("link") && !send.equals("files")) return false;   // a whole app is something you do now
        JSONObject line = Recent.made(c, w, what);
        return line != null && add(c, one(w, what, line));
    }

    /** What this screen shows, with its file. */
    static JSONObject what(Grabber.What w) throws JSONException {
        JSONObject what = new JSONObject(w.said.toString());
        return w.file == null ? what : what.put("file", w.file.file.getName()).put("size", w.file.file.length()).put("page", w.file.page);
    }

    static JSONObject one(Grabber.What w, JSONObject what, JSONObject line) throws JSONException {
        JSONObject one = new JSONObject().put("id", UUID.randomUUID().toString()).put("at", System.currentTimeMillis()).put("what", what).put("line", line);
        return w.file == null ? one : one.put("path", w.file.file.getPath());
    }

    // the list, the newest first

    private static AtomicFile file(Context c) { return new AtomicFile(new File(c.getFilesDir(), "waiting.json")); }

    static synchronized List<JSONObject> all(Context c) {
        List<JSONObject> l = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(new String(file(c).readFully(), StandardCharsets.UTF_8));
            for (int i = 0; i < a.length(); i++) if (a.optJSONObject(i) != null && a.getJSONObject(i).has("id")) l.add(a.getJSONObject(i));
        } catch (Exception e) { /* nothing waits */ }
        return l;
    }

    private static void write(Context c, List<JSONObject> l) throws IOException {
        AtomicFile f = file(c);
        FileOutputStream out = f.startWrite();
        try { out.write(new JSONArray(l).toString().getBytes(StandardCharsets.UTF_8)); f.finishWrite(out); } catch (IOException e) { f.failWrite(out); throw e; }
    }

    static synchronized boolean add(Context c, JSONObject one) throws IOException {
        List<JSONObject> l = all(c);
        l.removeIf(o -> same(o.optJSONObject("line"), one.optJSONObject("line")));   // the same thing twice waits once
        if (l.size() >= MOST) return false;
        l.add(0, one);
        write(c, l);
        return true;
    }

    private static boolean same(JSONObject a, JSONObject b) {
        for (String k : new String[]{"kind", "title", "open", "app"}) if (a == null || b == null || !a.optString(k).equals(b.optString(k))) return false;
        return true;
    }

    /** It has just gone by hand after all, so the same thing doesn't land a second time later. */
    static void done(Context c, Grabber.What w) {
        Context all = c.getApplicationContext();
        if (w == null || !file(all).getBaseFile().exists()) return;
        new Thread(() -> {
            try {
                JSONObject line = Recent.made(all, w, what(w));
                for (JSONObject o : all(all)) if (same(o.optJSONObject("line"), line)) back(all, o.optString("id"));
            } catch (JSONException e) { Log.w(Catch.TAG, "done", e); }
        }, "done").start();
    }

    /** Takes it back. False when it is just landing, or has. */
    static boolean back(Context c, String id) { return !landing.equals(id) && drop(c, id); }

    private static synchronized boolean drop(Context c, String id) {
        List<JSONObject> l = all(c);
        if (!l.removeIf(o -> o.optString("id").equals(id))) return false;
        try { write(c, l); } catch (IOException e) { Log.w(Catch.TAG, "waiting", e); return false; }
        return true;
    }

    /** As lines for the list of throws. */
    static List<JSONObject> lines(Context c) {
        List<JSONObject> l = new ArrayList<>();
        for (JSONObject o : all(c)) try { l.add(new JSONObject(o.getJSONObject("line").toString()).put("at", o.getLong("at")).put("n", 1).put("waits", o.getString("id"))); } catch (JSONException e) { /* cannot be */ }
        return l;
    }

    static List<JSONObject> old(List<JSONObject> l, long now) {
        List<JSONObject> gone = new ArrayList<>();
        for (JSONObject o : l) if (now - o.optLong("at") > DAY) gone.add(o);
        return gone;
    }

    // when the laptop is back

    /** Tries it now, and again and again as long as anything waits. */
    static void go(Context c) {
        Context all = c.getApplicationContext();
        Main.on.removeCallbacksAndMessages(null);
        Main.on.post(() -> tick(all));
    }

    private static void tick(Context c) {
        if (busy || Grabber.on == null || all(c).isEmpty()) return;
        busy = true;
        new Thread(() -> {
            try { round(c); } catch (RuntimeException e) { Log.w(Catch.TAG, "waiting", e); }
            Main.on.post(() -> { busy = false; if (!all(c).isEmpty()) Main.on.postDelayed(() -> tick(c), OFTEN); });
        }, "waiting").start();
    }

    private static void round(Context c) {
        for (JSONObject o : old(all(c), System.currentTimeMillis())) if (drop(c, o.optString("id"))) Start.say(c, name(o) + " waited a day for your laptop and is forgotten.");
        if (!c.getSystemService(PowerManager.class).isInteractive() || Catch.busy() || Between.on != null || !Door.known(c) || c.getSystemService(ConnectivityManager.class).getActiveNetwork() == null) return;
        List<JSONObject> l = all(c);
        for (int i = l.size() - 1; i >= 0; i--) {
            JSONObject o = l.get(i);
            String id = o.optString("id");
            landing = id;
            try {
                if (all(c).stream().anyMatch(x -> x.optString("id").equals(id)) && !land(c, o)) return;
            } finally { landing = ""; }
        }
    }

    private static String name(JSONObject o) { JSONObject l = o.optJSONObject("line"); return "“" + (l == null ? "" : l.optString("title")) + "”"; }

    /** False when the laptop isn't there. */
    private static boolean land(Context c, JSONObject o) {
        String id = o.optString("id"), path = o.optString("path");
        File f = path.isEmpty() ? null : new File(path);
        if (f != null && (!f.canRead() || f.length() != o.optJSONObject("what").optLong("size"))) {
            if (drop(c, id)) Start.say(c, name(o) + " has changed or is gone, so it didn't land.");
            return true;
        }
        JSONObject said = deliver(c, o);
        if (said == null || said.optBoolean("later")) return false;
        drop(c, id);
        if (said.optBoolean("ok")) {
            Recent.landed(c, o.optJSONObject("line"));
            leave(c, o.optJSONObject("what"));
        } else Start.say(c, name(o) + " didn't open on your laptop. " + said.optString("why"));
        return true;
    }

    /** Brings one thing to the laptop. Returns its answer, or null when it isn't there. The same number can be sent again: it never opens twice. */
    static JSONObject deliver(Context c, JSONObject o) {
        try (Wire w = Door.open(c, 20_000)) {
            if (w == null) return null;
            w.send(new JSONObject().put("t", "later").put("id", o.getString("id")).put("what", o.getJSONObject("what")).toString());
            JSONObject said = w.hear();
            if (said.optString("t").equals("send")) {
                try (FileInputStream in = new FileInputStream(o.getString("path"))) {
                    byte[] part = new byte[1 << 18];
                    for (int n; (n = in.read(part)) > 0; ) w.send(Wire.DATA, n == part.length ? part : Arrays.copyOf(part, n));
                }
                w.send("{\"t\":\"endfile\"}");
                said = w.hear();
            }
            return said;
        } catch (Exception e) {
            Log.i(Catch.TAG, "laptop " + e.getClass().getSimpleName());
            return null;
        }
    }

    /** It is on the laptop now. If this phone still shows that very page, it goes home; anything else on the screen, and what plays now, is left alone. */
    private static void leave(Context c, JSONObject what) {
        String url = what.optString("url", what.optString("link"));
        if (url.isEmpty()) return;
        Main.on.post(() -> {
            if (Grabber.on == null || Catch.busy()) return;
            Grabber.look(Grabber.on, () -> {
                Grabber.What w = Grabber.seen;
                if (w != null && w.said.optString("app").equals(what.optString("app")) && w.said.optString("url", w.said.optString("link")).equals(url) && !w.plays()) Grabber.left();
                else if (!Catch.busy()) Grabber.seen = null;
            });
        });
    }
}
