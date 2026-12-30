package in.grabthrow.helper;

import android.content.Context;
import android.database.Cursor;
import android.net.Uri;
import android.provider.OpenableColumns;
import android.util.Log;
import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.ServerSocket;
import java.net.Socket;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.TimeUnit;
import org.json.JSONException;
import org.json.JSONObject;

/** One throw to every paired device that is there. */
final class Everyone {
    private Everyone() { }

    private static volatile boolean on;

    /** What is open on this phone goes to the laptop and to all paired phones. */
    static void start(Context c) { start(c, null); }

    /** only: just these paired ones. Null: every device there is. */
    static void start(Context c, List<Friends.One> only) {
        Context all = c.getApplicationContext();
        if (Grabber.on == null) { Start.say(all, "Switch Athena on under Accessibility first."); return; }
        if (on || Catch.busy() || Between.on != null) return;
        on = true;
        Grabber.look(Grabber.on, () -> {
            Grabber.What w = Grabber.seen;
            new Thread(() -> {
                try { send(all, w, only); } catch (Thing.Stays e) { Start.say(all, e.getMessage().replace("{from}", "this phone")); }
                catch (Exception e) { Log.w(Catch.TAG, "everyone", e); Start.say(all, "This can't go to all of them."); }
                finally { if (Grabber.seen == w) Grabber.seen = null; on = false; }
            }, "everyone").start();
        });
    }

    private static void send(Context c, Grabber.What w, List<Friends.One> only) throws Exception {
        if (w == null) return;
        Grabber.guard(c, w);
        if (w.search != null) w.search.join(4500);
        if (w.secret || w.paper) { Start.say(c, "This screen stays on this phone."); return; }
        JSONObject what = Later.what(w), item = Thing.of(what, Between.known(c, what.optString("app")), Between::video);
        List<Uri> files = w.file == null ? List.of() : List.of(Uri.fromFile(w.file.file));
        JSONObject line = Recent.made(c, w, what);
        List<String> came = Collections.synchronizedList(new ArrayList<>()), not = Collections.synchronizedList(new ArrayList<>());
        List<Runnable> jobs = new ArrayList<>();
        if (only == null && Door.known(c)) jobs.add(() -> {
            JSONObject said = null;
            try { said = Later.deliver(c, Later.one(w, what, line)); } catch (JSONException e) { Log.w(Catch.TAG, "laptop", e); }
            (said != null && said.optBoolean("ok") ? came : not).add("your laptop");
        });
        for (Friends.One f : only == null ? Friends.all(c) : only) jobs.add(() -> (give(c, f, item, files) ? came : not).add(f.name));
        together(jobs);
        Start.say(c, words(came, not));
        if (came.isEmpty()) return;
        if (line != null) Recent.landed(c, line);
        if (!Catch.busy() && Grabber.seen == w) Grabber.left();
    }

    /** It came from the laptop for everybody, so it goes on to the other phones. */
    static void pass(Context c, JSONObject item, List<Uri> files) {
        Context all = c.getApplicationContext();
        List<Friends.One> phones = Friends.all(all);
        List<Uri> saved = new ArrayList<>(files);
        if (phones.isEmpty()) return;
        new Thread(() -> {
            List<String> came = Collections.synchronizedList(new ArrayList<>()), not = Collections.synchronizedList(new ArrayList<>());
            List<Runnable> jobs = new ArrayList<>();
            for (Friends.One f : phones) jobs.add(() -> (give(all, f, item, saved) ? came : not).add(f.name));
            together(jobs);
            Start.say(all, words(came, not));
        }, "everyone").start();
    }

    static String words(List<String> came, List<String> not) {
        List<String> a = new ArrayList<>(came), b = new ArrayList<>(not);
        Collections.sort(a);
        Collections.sort(b);
        String s = a.isEmpty() ? "It stays here. " : "It is on " + join(a) + ". ";
        return (s + (b.isEmpty() ? "" : join(b).substring(0, 1).toUpperCase() + join(b).substring(1) + " didn't take it.")).trim();
    }

    private static String join(List<String> l) { return l.size() < 2 ? String.join("", l) : String.join(", ", l.subList(0, l.size() - 1)) + " and " + l.get(l.size() - 1); }

    private static void together(List<Runnable> jobs) {
        List<Thread> all = new ArrayList<>();
        for (Runnable r : jobs) { Thread t = new Thread(r, "one of all"); t.start(); all.add(t); }
        for (Thread t : all) try { t.join(); } catch (InterruptedException e) { return; }
    }

    /** One thing to one phone, without a hand. Its person is asked first, unless this phone may always throw there. True when it has opened. */
    private static boolean give(Context c, Friends.One f, JSONObject item, List<Uri> files) {
        byte[] key = Friends.fresh(32);
        try (ServerSocket door = new ServerSocket(0)) {
            door.setSoTimeout((Let.PATIENCE + 9) * 1000);
            JSONObject it = ready(c, item, files);
            boolean[] no = {false};
            Thread bell = new Thread(() -> {
                String gone = Friends.call(c, f, w -> {
                    w.send(new JSONObject().put("call", "give").put("what", Let.what(it)).put("port", door.getLocalPort()).put("key", Base64.getUrlEncoder().withoutPadding().encodeToString(key)).put("line", Line.port()).toString());
                    String t = w.hear().optString("t");
                    while (t.equals("asks") || t.equals("heard")) t = w.hear().optString("t");
                    no[0] = !t.equals("up");
                });
                if (gone != null || no[0]) try { door.close(); } catch (IOException e) { /* closed */ }
            }, "ring");
            bell.start();
            try (Wire w = guest(door, key)) { return carry(c, w, it, files); }
        } catch (Exception e) {
            Log.i(Catch.TAG, "all " + e.getClass().getSimpleName());
            return false;
        }
    }

    private static Wire guest(ServerSocket door, byte[] key) throws Exception {
        while (true) {
            Socket s = door.accept();
            s.setSoTimeout(4000);
            s.setTcpNoDelay(true);
            try { return Wire.first(List.of(key), s, new DataInputStream(new BufferedInputStream(s.getInputStream())), 0); }
            catch (Exception e) { s.close(); }   // somebody who doesn't know the key
        }
    }

    /** Without what was half written: that is only for one's own laptop and phone. */
    static JSONObject bare(JSONObject item) throws JSONException {
        JSONObject it = new JSONObject(item.toString()).put("t", "item");
        for (String k : new String[]{"all", "typed", "mail"}) it.remove(k);
        return it;
    }

    /** What the other phone hears about it: the question there names the very same thing. */
    private static JSONObject ready(Context c, JSONObject item, List<Uri> files) throws Exception {
        JSONObject it = bare(item);
        if (!item.optString("send").equals("files") || files.isEmpty()) return it.put("size", 0);
        long size = 0;
        for (Uri u : files) size += (long) about(c, u)[1];
        return it.put("size", size).put("name", (String) about(c, files.get(0))[0]);
    }

    private static boolean carry(Context c, Wire w, JSONObject it, List<Uri> files) throws Exception {
        String t = w.hear().optString("t");
        if (!t.equals("ready")) return false;
        w.patience(45_000);
        w.send("{\"t\":\"hello\",\"grab\":\"fist\",\"light\":false}");
        w.send(it.toString());
        List<String> names = new ArrayList<>();
        if (it.optString("send").equals("files")) for (Uri u : files) names.add((String) about(c, u)[0]);
        for (int i = 0; i < names.size(); i++) {
            w.send(new JSONObject().put("t", "file").put("name", names.get(i)).toString());
            byte[] part = new byte[1 << 18];
            try (InputStream in = c.getContentResolver().openInputStream(files.get(i))) {
                for (int n; (n = in.read(part)) > 0; ) w.send(Wire.DATA, n == part.length ? part : Arrays.copyOf(part, n));
            }
            w.send("{\"t\":\"endfile\"}");
        }
        w.send("{\"t\":\"all\"}");
        w.send("{\"t\":\"hold\",\"side\":\"left\"}");
        TimeUnit.MILLISECONDS.sleep(500);
        w.send("{\"t\":\"open\"}");
        while (true) {
            JSONObject said = w.hear();
            if (said.optString("t").equals("opened")) return true;
            if (said.optString("t").matches("failed|left|locked")) return false;
        }
    }

    /** Its name and how big it is. */
    private static Object[] about(Context c, Uri u) throws IOException {
        if ("file".equals(u.getScheme())) { java.io.File f = new java.io.File(u.getPath()); return new Object[]{f.getName(), f.length()}; }
        try (Cursor q = c.getContentResolver().query(u, new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE}, null, null, null)) {
            if (q == null || !q.moveToFirst()) throw new IOException("gone");
            return new Object[]{q.getString(0), q.getLong(1)};
        }
    }
}
