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
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import org.json.JSONException;
import org.json.JSONObject;

/** One throw to every paired device that is there. */
final class Everyone {
    private Everyone() { }

    private static volatile boolean on;

    /** What is open on this phone goes to the laptop and to all paired phones. */
    static void start(Context c) {
        Context all = c.getApplicationContext();
        if (Grabber.on == null) { Start.say(all, "Switch Athena on under Accessibility first."); return; }
        if (on || Catch.busy() || Between.on != null) return;
        on = true;
        Grabber.look(Grabber.on, () -> {
            Grabber.What w = Grabber.seen;
            new Thread(() -> {
                try { send(all, w); } catch (Thing.Stays e) { Start.say(all, e.getMessage().replace("{from}", "this phone")); }
                catch (Exception e) { Log.w(Catch.TAG, "everyone", e); Start.say(all, "This can't go to all of them."); }
                finally { if (Grabber.seen == w) Grabber.seen = null; on = false; }
            }, "everyone").start();
        });
    }

    private static void send(Context c, Grabber.What w) throws Exception {
        if (w == null) return;
        Grabber.guard(c, w);
        if (w.search != null) w.search.join(4500);
        if (w.secret || w.paper) { Start.say(c, "This screen stays on this phone."); return; }
        JSONObject what = Later.what(w), item = Thing.of(what, Between.known(c, what.optString("app")), Between::video);
        List<Uri> files = w.file == null ? List.of() : List.of(Uri.fromFile(w.file.file));
        JSONObject line = Recent.made(c, w, what);
        List<String> came = Collections.synchronizedList(new ArrayList<>()), not = Collections.synchronizedList(new ArrayList<>());
        List<Runnable> jobs = new ArrayList<>();
        if (Door.known(c)) jobs.add(() -> {
            JSONObject said = null;
            try { said = Later.deliver(c, Later.one(w, what, line)); } catch (JSONException e) { Log.w(Catch.TAG, "laptop", e); }
            (said != null && said.optBoolean("ok") ? came : not).add("your laptop");
        });
        for (Friends.One f : Friends.all(c)) jobs.add(() -> (give(c, f, item, files) ? came : not).add(f.name));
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

    /** One thing to one phone, without a hand. True when it has opened there. */
    private static boolean give(Context c, Friends.One f, JSONObject item, List<Uri> files) {
        byte[] key = Friends.fresh(32);
        try (ServerSocket door = new ServerSocket(0)) {
            door.setSoTimeout(9000);
            CountDownLatch rung = new CountDownLatch(1);
            boolean[] no = {false};
            Thread bell = new Thread(() -> {
                String gone = Friends.call(c, f, w -> {
                    w.send(new JSONObject().put("call", "throw").put("all", true).put("port", door.getLocalPort()).put("key", Base64.getUrlEncoder().withoutPadding().encodeToString(key)).put("line", Line.port()).toString());
                    String t = w.hear().optString("t");
                    if (t.equals("heard")) { rung.countDown(); t = w.hear().optString("t"); }
                    no[0] = !t.equals("up");
                });
                if (gone != null || no[0]) try { door.close(); } catch (IOException e) { /* closed */ }
            }, "ring");
            bell.start();
            try (Wire w = guest(door, key)) { return carry(c, w, item, files); }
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

    private static boolean carry(Context c, Wire w, JSONObject item, List<Uri> files) throws Exception {
        String t = w.hear().optString("t");
        if (!t.equals("ready")) return false;
        w.patience(45_000);
        w.send("{\"t\":\"hello\",\"grab\":\"fist\",\"light\":false}");
        JSONObject it = new JSONObject(item.toString()).put("t", "item");
        it.remove("all");
        long size = 0;
        List<String> names = new ArrayList<>();
        if (item.optString("send").equals("files")) for (Uri u : files) { Object[] a = about(c, u); names.add((String) a[0]); size += (long) a[1]; }
        w.send(it.put("size", size).put("name", names.isEmpty() ? item.optString("name") : names.get(0)).toString());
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
