package in.grabthrow.helper;

import android.content.Context;
import android.util.AtomicFile;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;
import java.util.TreeMap;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** The notebooks, kept on this phone too, so that they open without the laptop. What the laptop no longer has stays here. */
final class Shelf {
    record Book(String id, String name, String when, TreeMap<Integer, File> own, TreeMap<Integer, File> cute) {
        /** The rewritten pages; one that isn't rewritten yet is shown as it is. */
        TreeMap<Integer, File> shown(boolean rewritten) {
            TreeMap<Integer, File> all = new TreeMap<>(own);
            if (rewritten) all.putAll(cute);
            return all;
        }
    }

    private static File home(Context c) { return new File(c.getFilesDir(), "notes"); }
    private static AtomicFile list(Context c) { return new AtomicFile(new File(home(c), "notes.json")); }

    /** The name of a notebook can hold anything, so its folder here is only a number. */
    private static File page(Context c, String book, String kind, int n) {
        return new File(home(c), Integer.toHexString(book.hashCode()) + "-" + book.length() + "/" + (kind.equals("Cute") ? "cute" : "own") + "/" + n + ".jpg");
    }

    private static JSONObject notes(Context c) {
        try {
            return new JSONObject(new String(list(c).readFully(), StandardCharsets.UTF_8));
        } catch (Exception e) {
            return new JSONObject();   // nothing here yet
        }
    }

    private static void keep(Context c, JSONObject notes) throws java.io.IOException {
        AtomicFile f = list(c);
        FileOutputStream out = f.startWrite();
        out.write(notes.toString().getBytes(StandardCharsets.UTF_8));
        f.finishWrite(out);
    }

    static synchronized List<Book> books(Context c) {
        List<Book> all = new ArrayList<>();
        JSONArray a = notes(c).optJSONArray("books");
        for (int i = 0; a != null && i < a.length(); i++) {
            JSONObject b = a.optJSONObject(i);
            Book one = new Book(b.optString("id"), b.optString("name"), b.optString("when"), new TreeMap<>(), new TreeMap<>());
            for (String kind : new String[]{"Photo", "Cute"}) {
                JSONObject pages = b.optJSONObject("pages") == null ? null : b.optJSONObject("pages").optJSONObject(kind);
                for (Iterator<String> k = pages == null ? java.util.Collections.emptyIterator() : pages.keys(); k.hasNext(); ) {
                    int n = Integer.parseInt(k.next());
                    File f = page(c, one.id, kind, n);
                    if (f.exists()) (kind.equals("Cute") ? one.cute : one.own).put(n, f);
                }
            }
            if (!one.own.isEmpty()) all.add(one);
        }
        return all;
    }

    static Book find(Context c, String id) {
        for (Book b : books(c)) if (b.id.equals(id)) return b;
        return null;
    }

    private static final Object ONE = new Object();

    /** Fetches what is new on the laptop. Not on the main thread. Returns whether the laptop was there. news: after each page. */
    static boolean fetch(Context c, Runnable news) {
        synchronized (ONE) {
            JSONObject old = notes(c), have = old.optJSONObject("have") == null ? new JSONObject() : old.optJSONObject("have");
            try {
                for (Iterator<String> k = have.keys(); k.hasNext(); ) {
                    String[] p = parts(k.next());
                    if (!page(c, p[0], p[1], Integer.parseInt(p[2])).exists()) k.remove();
                }
                JSONObject[] coming = {null}, all = {old};
                return Door.fetch(c, new JSONObject().put("t", "notes").put("have", have), (s, picture) -> {
                    if (s.optString("t").equals("books")) {
                        all[0] = new JSONObject().put("books", together(s.getJSONArray("books"), old.optJSONArray("books"))).put("have", have);
                        store(c, all[0]);
                        news.run();
                    } else if (picture == null) {
                        coming[0] = s;
                    } else if (coming[0] != null) {
                        JSONObject l = coming[0];
                        File f = page(c, l.getString("book"), l.getString("kind"), l.getInt("page")), half = new File(f.getPath() + ".new");
                        f.getParentFile().mkdirs();
                        Files.write(half.toPath(), java.util.Arrays.copyOfRange(picture, 1, picture.length));
                        if (!half.renameTo(f)) return;
                        have.put(l.getString("book") + "/" + l.getString("kind") + "/" + l.getInt("page"), l.getString("mark"));
                        store(c, all[0].put("have", have));
                        news.run();
                    }
                });
            } catch (Exception e) {
                android.util.Log.w(Catch.TAG, "notes", e);
                return false;
            }
        }
    }

    private static synchronized void store(Context c, JSONObject notes) throws java.io.IOException {
        home(c).mkdirs();
        keep(c, notes);
    }

    private static String[] parts(String key) {
        int b = key.lastIndexOf('/'), a = key.lastIndexOf('/', b - 1);
        return new String[]{key.substring(0, a), key.substring(a + 1, b), key.substring(b + 1)};
    }

    /** The laptop's, and after them those only this phone still has. */
    private static JSONArray together(JSONArray now, JSONArray before) throws JSONException {
        java.util.Set<String> seen = new java.util.HashSet<>();
        for (int i = 0; i < now.length(); i++) seen.add(now.getJSONObject(i).getString("id"));
        for (int i = 0; before != null && i < before.length(); i++) if (seen.add(before.getJSONObject(i).getString("id"))) now.put(before.getJSONObject(i));
        return now;
    }
}
