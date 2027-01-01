package in.grabthrow.helper;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.SocketTimeoutException;
import java.security.MessageDigest;
import java.util.*;
import java.util.function.BooleanSupplier;
import java.util.function.DoubleConsumer;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Files, links and words between this phone and its laptop, over the lines they have already. The same words as in post.py there: whoever receives says from which byte it wants to go on,
 * so a line that broke continues where it stopped, and "kept" comes only when everything adds up. Nothing of Android in here, so that a computer can test it. */
final class Post {
    private Post() { }

    static final int MOST = 1000, WORDS = 300_000, PART = 1 << 18, HEAD = 900_000;
    static final String OLD = "Athena on your laptop is too old for this. Update it, then send again.";
    static final String STRANGER = "Your laptop doesn't know this phone any more. Scan its code again in Athena, then send again.";
    static final String AWAY = "Your laptop didn't answer. It must be on and on the same Wi-Fi.";
    static final String CUT = "The Wi-Fi kept cutting out, so not all of it arrived. Move closer to the router and send it again.";

    /** It can't be done, and trying again won't help. Says why, for a person. */
    static final class No extends Exception {
        No(String why) { super(why); }
    }

    /** What a person is told when this phone itself stumbled, or null when only the line broke: then the laptop comes again and goes on where it stopped. */
    static String why(Exception e) {
        if (e instanceof java.net.SocketException || e instanceof SocketTimeoutException || e instanceof java.io.EOFException || e instanceof java.security.GeneralSecurityException) return null;
        String s = String.valueOf(e.getMessage());
        if (s.equals("closed") || s.equals("bad size")) return null;
        if (s.contains("ENOSPC")) return "The phone is full.";
        return "Athena couldn't put it into the phone's Downloads (" + e.getClass().getSimpleName() + ").";
    }

    // what goes out

    interface Source { InputStream open() throws IOException; }
    record One(String name, String in, long size, Source from) { }
    interface Way { Wire open() throws IOException; }

    /** Sends one thing and stays with it while the Wi-Fi comes and goes. Null when the laptop has it, else why not. what: {"link"} or {"text"}, or empty when files go. */
    static String go(Way way, JSONObject what, String folder, List<One> files, DoubleConsumer told, BooleanSupplier stop, long patience) {
        String id = number();
        long[] moved = {now()};
        double[] high = {0};
        int shut = 0, silent = 0;
        DoubleConsumer on = share -> {
            if (share > high[0]) {
                high[0] = share;
                moved[0] = now();
            }
            told.accept(share);
        };
        String head;
        try { head = head(id, what, folder, files); } catch (No e) { return e.getMessage(); } catch (JSONException e) { return "This can't be sent."; }
        while (!stop.getAsBoolean()) {
            boolean[] heard = {false};
            Wire w = null;
            try {
                w = way.open();
                if (w != null) {
                    w.patience(8_000);   // a laptop that knows this answers at once
                    give(w, head, files, on, stop, heard);
                    return null;
                }
            } catch (No e) {
                return e.getMessage();
            } catch (SocketTimeoutException e) {
                if (!heard[0] && ++silent >= 2) return OLD;   // once may be the Wi-Fi
            } catch (Exception e) {
                if (!heard[0] && ++shut >= 3) return STRANGER;   // it hangs up on who it doesn't know
            } finally {
                if (w != null) w.close();
            }
            if (heard[0]) shut = 0;
            if (now() - moved[0] > patience) return high[0] > 0 ? CUT : AWAY;
            try { Thread.sleep(500); } catch (InterruptedException e) { return "Stopped."; }
        }
        return "Stopped.";
    }

    static String head(String id, JSONObject what, String folder, List<One> files) throws No, JSONException {
        JSONObject j = new JSONObject(what.toString()).put("t", "post").put("id", id);
        if (!files.isEmpty()) {
            if (files.size() > MOST) throw new No("At most " + MOST + " files at once.");
            JSONArray l = new JSONArray();
            for (One f : files) l.put(new JSONObject().put("name", f.name).put("size", f.size).put("in", f.in));
            j.put("files", l).put("folder", folder);
        }
        String s = j.toString();
        if (s.length() > HEAD / 3 && s.getBytes(java.nio.charset.StandardCharsets.UTF_8).length > HEAD) throw new No(files.isEmpty() ? "That is too much text. Send it as a file." : "Too many files at once.");
        return s;
    }

    /** Everything the laptop asks for, until it has it all. */
    private static void give(Wire w, String head, List<One> files, DoubleConsumer told, BooleanSupplier stop, boolean[] heard) throws Exception {
        long whole = 0;
        for (One f : files) whole += f.size;
        long[] moved = {now()};
        Thread guard = new Thread(() -> {   // Android waits a quarter of an hour before it says that nobody takes what is written
            try {
                while (moved[0] > 0) {
                    Thread.sleep(500);
                    if (moved[0] > 0 && (now() - moved[0] > 40_000 || stop.getAsBoolean())) { w.close(); return; }
                }
            } catch (InterruptedException e) { /* it is over */ }
        }, "post guard");
        guard.setDaemon(true);
        guard.start();
        try {
            w.send(head);
            while (true) {
                JSONObject m = w.hear();
                if (!heard[0]) {
                    heard[0] = true;
                    w.patience(35_000);
                }
                moved[0] = now();
                String t = m.optString("t");
                if (t.equals("kept")) { told.accept(1); return; }
                if (t.equals("no")) throw new No(m.optString("why", "The laptop didn't take it."));
                if (!t.equals("from")) continue;
                int n = m.optInt("n", -1);
                long at = m.optLong("at", -1), before = 0;
                if (n < 0 || n >= files.size() || at < 0 || at > files.get(n).size) throw new No("The laptop asked for something that isn't there.");
                for (One f : files.subList(0, n)) before += f.size;
                String sum = file(w, files.get(n), at, before, Math.max(1, whole), told, moved);
                w.send(new JSONObject().put("t", "end").put("sha", sum).toString());
            }
        } finally {
            moved[0] = 0;
            guard.interrupt();
        }
    }

    /** One file from there on. Returns what the whole of it adds up to. */
    private static String file(Wire w, One f, long at, long before, long whole, DoubleConsumer told, long[] moved) throws Exception {
        MessageDigest sum = MessageDigest.getInstance("SHA-256");
        byte[] part = new byte[PART];
        long here = 0, said = now();
        InputStream open;
        try { open = f.from.open(); } catch (IOException | RuntimeException e) { throw new No("“" + f.name + "” can't be read any more."); }
        try (InputStream in = open) {
            while (here < f.size) {
                int want = (int) Math.min(PART, (here < at ? at : f.size) - here), n = 0;
                try { for (int k; n < want && (k = in.read(part, n, want - n)) > 0; ) n += k; } catch (IOException e) { throw new No("“" + f.name + "” can't be read any more."); }
                if (n < want) throw new No("“" + f.name + "” changed while it was on its way. Send it again.");
                sum.update(part, 0, n);
                here += n;
                if (here <= at) {   // the laptop has this already; it is only added up
                    moved[0] = now();
                    if (now() - said > 2000) {
                        said = now();
                        w.send("{\"t\":\"wait\"}");
                    }
                    continue;
                }
                w.send(Wire.DATA, n == PART ? part : Arrays.copyOf(part, n));
                moved[0] = now();
                told.accept((double) (before + here) / whole);
            }
        }
        return hex(sum.digest());
    }

    // what comes in

    /** Where the files go. Each keeps a name nobody sees until it is whole. */
    interface Room {
        /** How much of it is here. */
        long have(int n) throws IOException;
        boolean ready(int n);
        InputStream read(int n) throws IOException;
        /** Goes on writing at its end, or anew. */
        OutputStream write(int n, boolean anew) throws IOException;
        void ready(int n, boolean yes) throws IOException;
        /** All are whole: now they get their names. */
        void settle() throws IOException;
        long free();
        /** The half of it goes. */
        void clear();
    }

    record Coming(String name, String in, long size) { }

    /** The files it wants to send, with names that lead nowhere else. */
    static List<Coming> listed(JSONObject m) throws No {
        JSONArray l = m.optJSONArray("files");
        if (l == null || l.length() == 0) throw new No("There was no file in it.");
        if (l.length() > MOST) throw new No("At most " + MOST + " files at once.");
        List<Coming> all = new ArrayList<>();
        for (int i = 0; i < l.length(); i++) {
            JSONObject f = l.optJSONObject(i);
            Object size = f == null ? null : f.opt("size");
            if (!(size instanceof Integer || size instanceof Long) || ((Number) size).longValue() < 0 || ((Number) size).longValue() >= 1L << 44) throw new No("The phone could not read the list of files.");
            List<String> places = new ArrayList<>();
            for (String p : f.optString("in").split("/")) {
                if (p.equals("..")) throw new No("The phone could not read the list of files.");
                if (!p.isEmpty() && !p.equals(".")) places.add(name(p));
            }
            if (places.size() > 20) throw new No("The phone could not read the list of files.");
            all.add(new Coming(name(f.optString("name")), String.join("/", places), ((Number) size).longValue()));
        }
        return all;
    }

    /** Only a name: no folder in it, not hidden, and with its ending, however long it is. */
    static String name(String s) {
        String n = s.replaceAll("[/\\\\:*?\"<>|\\p{Cntrl}\\p{Cf}]", "_").replaceAll("^[.\\s]+", "").trim();
        if (n.isEmpty()) return "From the laptop";
        int dot = n.lastIndexOf('.');
        String end = dot > 0 && n.length() - dot < 12 ? n.substring(dot) : "", stem = n.substring(0, n.length() - end.length());
        while ((stem + end).getBytes(java.nio.charset.StandardCharsets.UTF_8).length > 180) stem = stem.substring(0, stem.offsetByCodePoints(stem.length(), -1));
        return stem + end;
    }

    private static final Map<String, Object> writing = new HashMap<>();   // the newest line for each sending; an older one that still hangs writes nothing more

    static void take(Wire w, String id, List<Coming> files, Room room, DoubleConsumer told) throws Exception {
        Object me = new Object();
        synchronized (writing) { writing.put(id, me); }
        try {
            long whole = 0, here = 0;
            for (int n = 0; n < files.size(); n++) {
                whole += files.get(n).size;
                here += room.have(n);
            }
            if (room.free() < whole - here + (50 << 20)) throw new No("The phone is full.");
            long before = 0;
            for (int n = 0; n < files.size(); n++) {
                for (int turn = 0; !room.ready(n); turn++) {
                    if (turn == 3) throw new No("“" + files.get(n).name + "” changed on the way. Send it again.");
                    one(w, id, me, n, files.get(n).size, room, before, Math.max(1, whole), told);
                }
                before += files.get(n).size;
            }
            synchronized (writing) {
                if (writing.get(id) != me) throw new IOException("closed");
                room.settle();
            }
        } catch (No e) {
            room.clear();
            throw e;
        } finally {
            synchronized (writing) { writing.remove(id, me); }
        }
    }

    private static void one(Wire w, String id, Object me, int n, long size, Room room, long before, long whole, DoubleConsumer told) throws Exception {
        long at = room.have(n), said = now();
        MessageDigest sum = MessageDigest.getInstance("SHA-256");
        if (at > size) at = 0;
        if (at > 0) try (InputStream in = room.read(n)) {
            byte[] b = new byte[PART];
            for (long left = at; left > 0; ) {
                int k = in.read(b, 0, (int) Math.min(PART, left));
                if (k <= 0) throw new IOException("short");
                sum.update(b, 0, k);
                left -= k;
                if (now() - said > 2000) {
                    said = now();
                    w.send("{\"t\":\"wait\"}");
                }
            }
        }
        w.send(new JSONObject().put("t", "from").put("n", n).put("at", at).toString());
        String theirs = null;
        try (OutputStream out = room.write(n, at == 0)) {
            while (theirs == null) {
                byte[] p = w.read();
                if (p[0] == Wire.DATA) {
                    at += p.length - 1;
                    if (at > size) throw new No("There was more in the file than it said.");
                    synchronized (writing) {
                        if (writing.get(id) != me) throw new IOException("closed");
                        out.write(p, 1, p.length - 1);
                    }
                    sum.update(p, 1, p.length - 1);
                    told.accept((double) (before + at) / whole);
                    continue;
                }
                JSONObject m = new JSONObject(new String(p, 1, p.length - 1, "UTF-8"));
                if (m.optString("t").equals("cancel")) throw new No("");
                if (m.optString("t").equals("end")) theirs = m.optString("sha");
            }
        }
        room.ready(n, at == size && MessageDigest.isEqual(hex(sum.digest()).getBytes(), theirs.getBytes()));
    }

    static boolean link(String s) { return s.length() < 8000 && s.matches("(?i)https?://[^\\s\\p{Cntrl}]+"); }

    static String number() {
        byte[] b = new byte[16];
        new java.security.SecureRandom().nextBytes(b);
        return hex(b);
    }

    static String hex(byte[] b) {
        StringBuilder s = new StringBuilder();
        for (byte x : b) s.append(Character.forDigit(x >> 4 & 15, 16)).append(Character.forDigit(x & 15, 16));
        return s.toString();
    }

    private static long now() { return System.nanoTime() / 1_000_000; }
}
