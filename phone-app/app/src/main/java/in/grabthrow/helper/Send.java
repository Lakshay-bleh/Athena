package in.grabthrow.helper;

import android.content.Context;
import android.util.Log;
import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.net.ServerSocket;
import java.net.Socket;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.List;
import org.json.JSONObject;

/** One throw to several friends: the hand carries it to the first, the others get the same thing without a hand. Each of them is asked first, unless they said "Always". */
final class Send {
    static final int MOST = 6;

    /** What was thrown. file or bytes: what goes along with it, if anything. */
    static final class What {
        JSONObject item;
        byte[] picture, bytes;
        File file;
    }

    static void all(Context c, List<Friends.One> to, What what) {
        List<Thread> each = new ArrayList<>();
        List<String> missed = new ArrayList<>();
        for (Friends.One f : to.subList(0, Math.min(MOST, to.size()))) {
            Thread t = new Thread(() -> {
                String wrong = one(c, f, what);
                if (wrong != null) synchronized (missed) { missed.add(wrong); }
            }, "send");
            each.add(t);
            t.start();
        }
        new Thread(() -> {
            try {
                for (Thread t : each) t.join();
            } catch (InterruptedException e) {
                return;
            }
            Start.say(c, missed.isEmpty() ? "All of them have it" : String.join("\n", missed));
        }, "sent").start();
    }

    /** Null when it has opened there, or why it didn't. */
    static String one(Context c, Friends.One f, What what) {
        byte[] key = Friends.fresh(32);
        String text = Base64.getUrlEncoder().withoutPadding().encodeToString(key);
        String[] no = {null};
        try (ServerSocket door = new ServerSocket(0)) {
            String gone = Friends.call(c, f, w -> {
                w.send(new JSONObject().put("call", "give").put("what", Let.what(what.item)).put("port", door.getLocalPort()).put("key", text).put("line", Line.port()).toString());
                String t = w.hear().optString("t");
                while (t.equals("asks") || t.equals("heard")) t = w.hear().optString("t");
                if (!t.equals("up")) no[0] = turned(f.name, t);
            });
            if (gone != null) return gone;
            if (no[0] != null) return no[0];
            door.setSoTimeout(6000);
            try (Socket s = door.accept()) {
                s.setTcpNoDelay(true);
                s.setSoTimeout(30_000);
                return give(new Wire(key, s, new DataInputStream(new BufferedInputStream(s.getInputStream())), 0), f.name, what);
            }
        } catch (Exception e) {
            Log.i(Catch.TAG, "send " + e.getClass().getSimpleName());
            return f.name + " didn't get it.";
        }
    }

    static String turned(String name, String t) {
        switch (t) {
            case "no": return name + " didn't let it in.";
            case "locked": return name + " is locked.";
            case "busy": return name + " is in the middle of another throw.";
            default: return name + " lets nothing in front right now.";
        }
    }

    static String give(Wire w, String name, What what) throws Exception {
        w.send("{\"t\":\"hello\",\"light\":false}");
        String t = w.hear().optString("t");
        if (!t.equals("ready")) return turned(name, t);
        long began = System.nanoTime(), size = what.file != null ? what.file.length() : what.bytes != null ? what.bytes.length : 0;
        JSONObject item = new JSONObject(what.item.toString());
        if (size > 0) item.put("size", size);
        w.send(item.toString());
        if (what.picture != null) w.send(Wire.CARD, what.picture);
        w.send("{\"t\":\"hold\",\"side\":\"left\"}");
        if (item.optString("send").equals("files")) {
            w.send(new JSONObject().put("t", "file").put("name", item.getString("name")).toString());
            if (what.file != null) try (FileInputStream in = new FileInputStream(what.file)) {
                byte[] part = new byte[1 << 18];
                for (int n; (n = in.read(part)) > 0; ) w.send(Wire.DATA, n == part.length ? part : Arrays.copyOf(part, n));
            }
            else for (int i = 0; i < size; i += 1 << 18) w.send(Wire.DATA, Arrays.copyOfRange(what.bytes, i, (int) Math.min(size, i + (1 << 18))));
            w.send("{\"t\":\"endfile\"}");
        }
        w.send("{\"t\":\"all\"}");
        Thread.sleep(Math.max(0, 900 - (System.nanoTime() - began) / 1_000_000));   // the card is seen coming in before it opens
        w.send("{\"t\":\"open\"}");
        while (true) {
            JSONObject j = w.hear();
            if (j.optString("t").equals("opened")) return j.optString("how").equals("missing") ? name + " doesn't have this app." : null;
            if (j.optString("t").equals("failed")) return name + ": " + Thing.brief(j.optString("why"), 200);
            if (j.optString("t").equals("left")) return name + " didn't get it.";
        }
    }
}
