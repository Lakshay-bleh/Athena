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
import java.util.Locale;
import java.util.TreeMap;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** The notebooks, kept on this phone too, so that they open and can be changed without the laptop. Both sides become the same again as soon as they meet. */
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
    interface Change { void to(JSONObject notes) throws Exception; }

    /** The list is read, changed and written in one go: you and the laptop can both be at it. */
    private static synchronized boolean change(Context c, Change what) throws Exception {
        home(c).mkdirs();
        JSONObject n = notes(c);
        for (String k : new String[]{"books", "todo"}) if (n.optJSONArray(k) == null) n.put(k, new JSONArray());
        if (n.optJSONObject("have") == null) n.put("have", new JSONObject());
        what.to(n);
        keep(c, n);
        return true;
    }

    private static boolean mine(Context c, Change what) {
        try { return change(c, what); } catch (Exception e) { android.util.Log.w(Catch.TAG, "notes", e); return false; }
    }

    private static int place(JSONArray a, String id) {
        for (int i = 0; i < a.length(); i++) if (a.optJSONObject(i).optString("id").equals(id)) return i;
        return -1;
    }

    private static void put(Context c, String id, String kind, int n, byte[] jpeg, int from) throws java.io.IOException {
        File f = page(c, id, kind, n), half = new File(f.getPath() + ".new");
        f.getParentFile().mkdirs();
        try (FileOutputStream out = new FileOutputStream(half)) { out.write(jpeg, from, jpeg.length - from); }
        if (!half.renameTo(f)) throw new java.io.IOException("not kept");
    }

    // Your changes are seen here at once. They wait in "todo" until the laptop has them.
    static boolean rename(Context c, String id, String name) {
        return mine(c, n -> {
            n.getJSONArray("books").getJSONObject(place(n.getJSONArray("books"), id)).put("name", name.isEmpty() ? "Notes" : name);
            n.getJSONArray("todo").put(new JSONObject().put("do", "rename").put("book", id).put("name", name));
        });
    }

    static boolean delete(Context c, String id) {
        return mine(c, n -> {
            drop(c, n, id);
            JSONArray rest = new JSONArray(), todo = n.getJSONArray("todo");
            for (int i = 0; i < todo.length(); i++) if (!todo.getJSONObject(i).optString("book").equals(id)) rest.put(todo.get(i)); else new File(home(c), todo.getJSONObject(i).optString("file", "-")).delete();
            n.put("todo", rest.put(new JSONObject().put("do", "delete").put("book", id)));
        });
    }

    /** Keeps a page you drew on. fresh: as a new page at the end. Returns its number, 0 when it could not be kept. */
    static int save(Context c, String id, String kind, int page, byte[] jpeg, boolean fresh) {
        int[] at = {0};
        mine(c, n -> {
            JSONObject pages = n.getJSONArray("books").getJSONObject(place(n.getJSONArray("books"), id)).getJSONObject("pages"), own = pages.getJSONObject("Photo");
            int to = page;
            if (fresh) for (Iterator<String> k = own.keys(); k.hasNext(); ) to = Math.max(to, Integer.parseInt(k.next()) + 1);
            String as = fresh ? "Photo" : kind;
            put(c, id, as, to, jpeg, 0);
            pages.getJSONObject(as).put(String.valueOf(to), "");
            wait(c, n, jpeg, new JSONObject().put("do", "page").put("book", id).put("page", to).put("kind", as).put("new", fresh));
            at[0] = to;
        });
        return at[0];
    }

    /** A new notebook with one empty page. Returns its id, or null. */
    static String begin(Context c, String name, byte[] jpeg) {
        String id = new java.text.SimpleDateFormat("'Notes' dd MMM HH.mm.ss", Locale.US).format(new java.util.Date());
        return mine(c, n -> {
            put(c, id, "Photo", 1, jpeg, 0);
            JSONArray books = new JSONArray().put(new JSONObject().put("id", id).put("name", name).put("when", "").put("pages", new JSONObject().put("Photo", new JSONObject().put("1", ""))));
            for (int i = 0; i < n.getJSONArray("books").length(); i++) books.put(n.getJSONArray("books").get(i));
            n.put("books", books);
            wait(c, n, jpeg, new JSONObject().put("do", "page").put("book", id).put("page", 1).put("kind", "Photo").put("begin", true).put("name", name));
        }) ? id : null;
    }

    private static void wait(Context c, JSONObject n, byte[] jpeg, JSONObject what) throws Exception {
        String f = "todo-" + java.util.UUID.randomUUID() + ".jpg";
        try (FileOutputStream out = new FileOutputStream(new File(home(c), f))) { out.write(jpeg); }
        n.getJSONArray("todo").put(what.put("file", f));
    }

    private static void drop(Context c, JSONObject n, String id) throws JSONException {
        int i = place(n.getJSONArray("books"), id);
        if (i >= 0) n.getJSONArray("books").remove(i);
        for (Iterator<String> k = n.getJSONObject("have").keys(); k.hasNext(); ) if (parts(k.next())[0].equals(id)) k.remove();
        File folder = page(c, id, "Photo", 1).getParentFile().getParentFile();
        for (String kind : new String[]{"own", "cute"}) {
            File[] all = new File(folder, kind).listFiles();
            if (all != null) for (File f : all) f.delete();
            new File(folder, kind).delete();
        }
        folder.delete();
    }

    /** Tells the laptop what you changed, in order. Returns false when it isn't there. */
    private static boolean tell(Context c) throws Exception {
        while (true) {
            JSONArray todo = notes(c).optJSONArray("todo");
            if (todo == null || todo.length() == 0) return true;
            JSONObject one = todo.getJSONObject(0), said[] = {null};
            String file = one.optString("file");
            File f = new File(home(c), file.isEmpty() ? "-" : file);
            byte[] jpeg = f.exists() ? Files.readAllBytes(f.toPath()) : null;
            if (file.isEmpty() || jpeg != null) {
                JSONObject q = new JSONObject(one.toString()).put("t", "edit").put("picture", jpeg != null);
                q.remove("file");
                if (!Door.fetch(c, q, jpeg, (s, p) -> said[0] = s) || said[0] == null) return false;
                if (!said[0].optBoolean("ok")) android.util.Log.w(Catch.TAG, "notes: " + said[0].optString("why"));
            }
            change(c, n -> {
                JSONArray left = n.getJSONArray("todo");
                if (left.length() > 0 && left.getJSONObject(0).toString().equals(one.toString())) left.remove(0);
                if (said[0] != null && said[0].has("mark") && said[0].optInt("page") == one.optInt("page")) n.getJSONObject("have").put(one.getString("book") + "/" + one.optString("kind", "Photo") + "/" + one.getInt("page"), said[0].getString("mark"));
            });
            f.delete();
        }
    }

    private static final class Again extends Exception {}

    /** Both sides the same: first what you did here, then what is new on the laptop. Not on the main thread. Returns whether the laptop was there. news: after each page. */
    static boolean fetch(Context c, Runnable news) {
        synchronized (ONE) {
            for (int n = 0; n < 3; n++) {
                try {
                    if (!tell(c)) return false;
                    return look(c, news);
                } catch (Again e) {
                    // you changed something just now: that goes first
                } catch (Exception e) {
                    android.util.Log.w(Catch.TAG, "notes", e);
                    return false;
                }
            }
            return false;
        }
    }

    private static boolean look(Context c, Runnable news) throws Exception {
        JSONObject have = notes(c).optJSONObject("have") == null ? new JSONObject() : notes(c).getJSONObject("have");
        for (Iterator<String> k = have.keys(); k.hasNext(); ) {
            String[] p = parts(k.next());
            if (!page(c, p[0], p[1], Integer.parseInt(p[2])).exists()) k.remove();
        }
        JSONObject[] coming = {null};
        boolean[] again = {false};
        boolean there = Door.fetch(c, new JSONObject().put("t", "notes").put("have", have), null, (s, picture) -> {
            if (s.optString("t").equals("books")) {
                boolean[] other = {false};
                change(c, n -> {
                    if (n.getJSONArray("todo").length() > 0) { again[0] = true; throw new Again(); }
                    JSONArray now = s.getJSONArray("books"), old = n.getJSONArray("books");
                    other[0] = !now.toString().equals(old.toString());
                    java.util.List<String> gone = new ArrayList<>();
                    for (int i = 0; i < old.length(); i++) if (place(now, old.getJSONObject(i).getString("id")) < 0) { if (s.optBoolean("all")) gone.add(old.getJSONObject(i).getString("id")); else now.put(old.get(i)); }
                    for (String id : gone) drop(c, n, id);   // deleted on the laptop, where it lies in the trash
                    n.put("books", now);
                });
                if (other[0]) news.run();
            } else if (picture == null) {
                coming[0] = s;
            } else if (coming[0] != null) {
                JSONObject l = coming[0];
                String book = l.getString("book"), kind = l.getString("kind");
                int n = l.getInt("page");
                change(c, all -> {
                    if (all.getJSONArray("todo").length() > 0) { again[0] = true; throw new Again(); }
                    put(c, book, kind, n, picture, 1);
                    all.getJSONObject("have").put(book + "/" + kind + "/" + n, l.getString("mark"));
                });
                news.run();
            }
        });
        if (again[0]) throw new Again();
        return there;
    }

    private static String[] parts(String key) {
        int b = key.lastIndexOf('/'), a = key.lastIndexOf('/', b - 1);
        return new String[]{key.substring(0, a), key.substring(a + 1, b), key.substring(b + 1)};
    }
}
